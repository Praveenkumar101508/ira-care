"""Two-step sign-in is required of care managers (safety audit R34, D-159).

Before this module a second factor was optional for every account: an enrolled account was
asked for its code, an unenrolled one signed in on a password alone, and nothing said which
accounts had to enrol. A care manager sees every person in the workspace, so a stolen
password was enough to read all of them.

The rule, read on every care route:

  * It applies to the roles in `IRA_CARE_TWO_STEP_ROLES` (care managers, `workspace_admin`,
    and deployment administrators, `owner`, by default). A family member or a carer is not
    required to use two steps; a care organisation may add `member` or `viewer`.
  * A session that showed a second factor (the token's `amr` holds "otp" or "recovery") is
    satisfied. An enrolled account cannot sign in without its code (security/totp.py), so
    "no second factor shown" means "not enrolled", or a session from before the claim.
  * The first time a required account uses the care routes without a second factor, the
    moment is written to `care_two_step_state` (one row per tenant and account, never
    updated). For `IRA_CARE_TWO_STEP_GRACE_DAYS` (7 by default, 0 to 90) from that moment
    the account works and is told the date. After it every care route refuses with
    `two_step_required` (403) until the account enrols (`POST /auth/totp/enroll` and
    `/verify`, which are outside the care routes and stay reachable) and signs in again.
  * When the state cannot be read or written, the request is refused (503), never let
    through: "I could not tell whether this account is within its grace" must not read as
    "it is".

`require_care_principal` is the dependency every care route uses in place of
`require_workspace_principal`; the watch's own routes authenticate with a device token and
are not touched.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends

from api.middleware.workspace import require_workspace_principal
from core.identity.db_context import workspace_connection
from core.identity.principal import Principal
from core.runtime.errors import DEPENDENCY_UNAVAILABLE, TWO_STEP_REQUIRED, IRAError
from security.stepup import SECOND_FACTOR_METHODS

logger = logging.getLogger("ira.care.twostep")

ROLES_DEFAULT = "workspace_admin,owner"
GRACE_DAYS_DEFAULT = 7
GRACE_DAYS_MAX = 90
KNOWN_ROLES = frozenset({"workspace_admin", "member", "viewer", "owner"})

#: Where a refused account goes next (`safe_details.how`).
HOW = "POST /auth/totp/enroll, then POST /auth/totp/verify, then sign in again with the code"


class TwoStepUnavailable(Exception):
    """The two-step state could not be read or written; the caller refuses."""


def required_roles() -> frozenset[str]:
    """The roles that must use two-step sign-in, from `IRA_CARE_TWO_STEP_ROLES`.
    Unknown words are ignored; an empty setting means the default, not "nobody"."""
    raw = (os.getenv("IRA_CARE_TWO_STEP_ROLES") or ROLES_DEFAULT).lower()
    roles = frozenset(w.strip() for w in raw.split(",") if w.strip()) & KNOWN_ROLES
    return roles or frozenset(ROLES_DEFAULT.split(","))


def grace_days() -> int:
    """`IRA_CARE_TWO_STEP_GRACE_DAYS`, 0 to 90; the default, 7, when unset or unreadable."""
    raw = (os.getenv("IRA_CARE_TWO_STEP_GRACE_DAYS") or "").strip()
    try:
        days = int(raw) if raw else GRACE_DAYS_DEFAULT
    except ValueError:
        return GRACE_DAYS_DEFAULT
    return max(0, min(GRACE_DAYS_MAX, days))


def role_of(principal: Principal) -> str:
    return "owner" if principal.is_owner else (principal.workspace_role or "")


def applies(principal: Principal) -> bool:
    return role_of(principal) in required_roles()


def has_second_factor(principal: Principal) -> bool:
    return bool(SECOND_FACTOR_METHODS & set(principal.amr or ()))


@dataclass(frozen=True)
class Verdict:
    #: not_required | satisfied | grace | enrol_required
    status: str
    role: str
    first_required_at: Optional[dt.datetime] = None
    enrol_by: Optional[dt.datetime] = None

    @property
    def ok(self) -> bool:
        return self.status != "enrol_required"

    def public(self) -> dict:
        return {
            "required": self.status != "not_required",
            "satisfied": self.status in ("satisfied", "not_required"),
            "status": self.status,
            "role": self.role or None,
            "enrol_by": self.enrol_by.isoformat() if self.enrol_by else None,
            "grace_days": grace_days(),
            "how": HOW if self.status in ("grace", "enrol_required") else None,
        }


async def first_required_at(conn, now: dt.datetime) -> dt.datetime:
    """When this account (the connection's tenant and user, under row-level security) first
    needed a second factor; written now if there is no row yet. Idempotent under a race:
    the first row wins and is read back."""
    found = await conn.fetchval("SELECT first_required_at FROM care_two_step_state")
    if found is not None:
        return found
    await conn.execute(
        "INSERT INTO care_two_step_state (first_required_at) VALUES ($1) ON CONFLICT DO NOTHING", now)
    found = await conn.fetchval("SELECT first_required_at FROM care_two_step_state")
    if found is None:
        raise TwoStepUnavailable("the two-step state row was not written")
    return found


async def assess(principal: Principal, now: Optional[dt.datetime] = None) -> Verdict:
    """The verdict for this request. Raises `TwoStepUnavailable` when the state cannot be
    read or written; the caller must refuse, not proceed."""
    role = role_of(principal)
    if role not in required_roles():
        return Verdict("not_required", role)
    if has_second_factor(principal):
        return Verdict("satisfied", role)
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        async with workspace_connection(principal) as conn:
            first = await first_required_at(conn, now)
    except TwoStepUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 — never log the token or the account
        logger.warning("two-step state unavailable: %s", type(exc).__name__)
        raise TwoStepUnavailable("the two-step state could not be read") from exc
    enrol_by = first + dt.timedelta(days=grace_days())
    status = "grace" if now < enrol_by else "enrol_required"
    return Verdict(status, role, first_required_at=first, enrol_by=enrol_by)


def refusal(verdict: Verdict) -> IRAError:
    return IRAError(TWO_STEP_REQUIRED, safe_details={
        "how": HOW, "role": verdict.role,
        "enrol_by": verdict.enrol_by.isoformat() if verdict.enrol_by else None})


async def require_care_principal(p: Principal = Depends(require_workspace_principal)) -> Principal:
    """The care routes' principal: a verified workspace principal whose two-step state allows
    the request. Refuses with `two_step_required` after the grace, and with
    `dependency_unavailable` when the state cannot be determined."""
    try:
        verdict = await assess(p)
    except TwoStepUnavailable as exc:
        raise IRAError(DEPENDENCY_UNAVAILABLE, safe_details={"dependency": "two_step_state"},
                       log_message=str(exc)) from exc
    if not verdict.ok:
        raise refusal(verdict)
    return p


__all__ = [
    "GRACE_DAYS_DEFAULT", "GRACE_DAYS_MAX", "HOW", "ROLES_DEFAULT", "TwoStepUnavailable", "Verdict",
    "applies", "assess", "first_required_at", "grace_days", "has_second_factor", "refusal",
    "require_care_principal", "required_roles", "role_of",
]
