"""`/api/v1/care`: the care API.

Two kinds of caller:

* **People**, authenticated by the existing login and bound to a verified
  workspace through `require_workspace_principal`. Their workspace role decides
  read / act / manage (`care.authz`).
* **Watches**, authenticated by a device token in the `X-Device-Token` header
  (`care.devices`). A watch may report readings and state, answer check-ins and
  ask for help, and nothing else.

Every read of readings, check-in answers, medication or transcripts writes a
row to `care_access_log` in the same transaction as the read.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder

from api.middleware.auth import require_auth
from app.middleware import limiter
from api.middleware.workspace import require_tenant_principal, require_workspace_principal
from core.identity.db_context import workspace_connection
from core.identity.principal import Principal
from core.runtime.errors import DEPENDENCY_UNAVAILABLE, IRAError

from . import staff as care_staff
from . import search as care_search
from . import activity, authz, audit, twostep, checkin_cycle, consent, contacts, continuous, health, history, onboarding, ops, personal, plans, push, reports, repository as repo, schemas, sos, visits, watch_codes
from .authz import ensure_can_act, ensure_can_manage, ensure_can_read
from .twostep import require_care_principal

# The two care routes anyone can call without signing in (the Twilio callback is the third,
# and is refused unless its signature is valid). Per client address (P2-03 key).
PAIR_LIMIT = "10/minute"
# Pairing by the code the watch shows (watch_codes). A watch asks for a code rarely, and
# checks every few seconds while it shows one (20 a minute); typing a code is rationed like
# guessing a pairing code.
WATCH_CODE_START_LIMIT = "6/minute"
WATCH_CODE_CHECK_LIMIT = "40/minute"
WATCH_CODE_CLAIM_LIMIT = "10/minute"
SIGNUP_LIMIT = "3/minute"
# Workspace-wide search reads across everyone the caller may see: rationed per address.
SEARCH_LIMIT = "30/minute"
# The research pipeline is CPU work (about 10-20 ms a window, up to 297 windows a call).
RESEARCH_LIMIT = "10/minute"

router = APIRouter(prefix="/care", tags=["care"])
logger = logging.getLogger("ira.care.routes")

DEVICE_TOKEN_HEADER = "X-Device-Token"

# ── Which people a caller may see (D-076) ────────────────────────────────────

def _route_path(request: Request) -> str:
    """The route as declared (`/people/{person_id}/status`), never the ids the caller sent."""
    route = request.scope.get("route")
    return getattr(route, "path", None) or request.url.path


async def person_guard(person_id: uuid.UUID, request: Request, p: Principal = Depends(require_care_principal)) -> None:
    """Every /people/{person_id}/... route: a manager sees everyone in the workspace; anyone
    else only the people whose circle they belong to. Others are "not found", and the refused
    look is on the person's access log (R35, D-166), written before the refusal is raised so the
    transaction that holds it is not the one the refusal rolls back."""
    async with workspace_connection(p) as conn:
        allowed = await authz.may_see_person(conn, p, person_id)
        if not allowed:
            await audit.record_refused(conn, p, person_id=person_id, resource_kind="person", resource_id=None,
                                       method=request.method, route=_route_path(request))
    if not allowed:
        raise _not_found("Person not found.")


_GUARD_KINDS = {"alert_id": "alerts", "medication_id": "medication", "report_id": "report", "consent_id": "consent"}


def resource_guard(table: str, param: str, label: str):
    """The same rule for a route named by one of a person's things (an alert, a visit...):
    whose it is is looked up first. A thing that does not exist is left to the route. A refused
    look is written to the person's access log under the thing's kind (R35, D-166)."""
    async def guard(request: Request, p: Principal = Depends(require_care_principal)) -> None:
        try:
            rid = uuid.UUID(str(request.path_params[param]))
        except (KeyError, ValueError):
            return
        refused = False
        async with workspace_connection(p) as conn:
            person_id = await conn.fetchval(f"SELECT person_id FROM {table} WHERE id = $1", rid)  # noqa: S608 - fixed names
            if person_id is not None and not await authz.may_see_person(conn, p, person_id):
                refused = True
                await audit.record_refused(conn, p, person_id=person_id, resource_kind=_GUARD_KINDS.get(param, "person"),
                                           resource_id=rid, method=request.method, route=_route_path(request))
        if refused:
            raise _not_found(f"{label} not found.")
    return guard


_RESOURCE_GUARDS = {
    "member_id": resource_guard("care_circle_members", "member_id", "Circle member"),
    "device_id": resource_guard("care_devices", "device_id", "Device"),
    "reminder_id": resource_guard("care_reminders", "reminder_id", "Reminder"),
    "visit_id": resource_guard("care_visits", "visit_id", "Visit"),
    "alert_id": resource_guard("care_alerts", "alert_id", "Alert"),
    "routine_id": resource_guard("care_routines", "routine_id", "Routine"),
    "medication_id": resource_guard("care_medications", "medication_id", "Medication"),
    "consent_id": resource_guard("care_consents", "consent_id", "Consent"),
    "report_id": resource_guard("care_reports", "report_id", "Report"),
}


def _not_found(what: str = "Not found") -> HTTPException:
    return HTTPException(status_code=404, detail=what)


def _refused_activation(exc: consent.ActivationRefused) -> HTTPException:
    """The repository refused to activate a watch (no current monitoring consent, or an archived
    person; R42, D-157): a 409 with the reason in plain words, and nothing was created."""
    return HTTPException(status_code=409, detail=exc.message)


async def require_device(
    x_device_token: Optional[str] = Header(default=None, alias=DEVICE_TOKEN_HEADER),
) -> tuple[Principal, dict]:
    if not x_device_token:
        raise HTTPException(status_code=401, detail="Device token required.")
    found = await repo.authenticate_device(x_device_token)
    if found is None:
        raise HTTPException(status_code=401, detail="Device token not recognised.")
    return found


@router.get("/capabilities")
async def list_capabilities(p: Principal = Depends(require_care_principal)):  # noqa: ARG001
    """What IRA CARE measures and what it does not, with the reason (care/capabilities.py)."""
    from . import capabilities
    return capabilities.public()


@router.get("/two-step")
async def two_step_status(p: Principal = Depends(require_workspace_principal)):
    """Whether this account must use two-step sign-in, whether this session showed a second
    factor, and by when the account must enrol (D-159). Deliberately not behind the gate the
    other care routes stand behind, so an account past its grace can still learn why it is
    refused and what to do; the enrolment routes are /auth/totp/enroll and /auth/totp/verify."""
    try:
        verdict = await twostep.assess(p)
    except twostep.TwoStepUnavailable as exc:
        raise IRAError(DEPENDENCY_UNAVAILABLE, safe_details={"dependency": "two_step_state"},
                       log_message=str(exc)) from exc
    return verdict.public()


# ── People ───────────────────────────────────────────────────────────────────

def _refused(exc: onboarding.OnboardingRefused) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


# ── Onboarding: sign-up, the organisation, invitations, the plan ─────────────

@router.post("/signup", status_code=202)
@limiter.limit(SIGNUP_LIMIT)   # unauthenticated and it creates rows: the same budget as /auth/register
async def care_signup(request: Request, body: schemas.Signup):
    """A care organisation's founder creates an account. Unauthenticated; the
    answer never says whether the address existed; a confirmation link goes by
    mail (log-only unless SMTP is configured). 404 when sign-up is not enabled."""
    try:
        return await onboarding.signup(body.email, body.password)
    except onboarding.OnboardingRefused as exc:
        raise _refused(exc)


@router.post("/organisations", status_code=201)
async def care_create_organisation(body: schemas.OrganisationCreate, subject: str = Depends(require_auth)):
    """The verified founder creates the organisation: tenant, care team workspace,
    memberships, and a 30-day trial of the chosen care plan so its limits apply."""
    try:
        made = await onboarding.create_organisation(subject, body.name)
    except onboarding.OnboardingRefused as exc:
        raise _refused(exc)
    from core.editions import EDITION_CLOUD
    principal = Principal(user_id=uuid.UUID(int=0), tenant_id=uuid.UUID(made["tenant_id"]), session_id=uuid.uuid4(),
                          edition=EDITION_CLOUD, workspace_id=uuid.UUID(made["workspace_id"]), workspace_role="workspace_admin")
    try:
        trial = await onboarding.seed_trial(principal, body.plan_id)
        made["trial"] = {"plan_id": trial["plan_id"], "status": trial["status"], "ends": trial["current_period_end"]}
    except Exception as exc:  # noqa: BLE001 - a missing plan row never blocks the organisation
        made["trial"] = None
        made["trial_note"] = f"no trial recorded ({type(exc).__name__})"
    return made


@router.post("/people/{person_id}/invitations", status_code=201, dependencies=[Depends(person_guard)])
async def invite_to_circle(person_id: uuid.UUID, body: schemas.InvitationCreate,
                           p: Principal = Depends(require_care_principal)):
    """Invite family or a carer by link, recording the consents given for their
    role at the same time. The link is mailed (log-only by default) and returned
    so it can be shared another way."""
    ensure_can_manage(p)
    try:
        out = await onboarding.invite(p, person_id, body.model_dump())
    except onboarding.OnboardingRefused as exc:
        raise _refused(exc)
    if out is None:
        raise _not_found("Person not found.")
    async with workspace_connection(p) as conn:
        await audit.record_access(conn, p, person_id=person_id, resource_kind="consent", resource_id=uuid.UUID(out["invitation_id"]),
                                  action="export", detail={"event": "invitation", "consents": out["consents_recorded"]})
    return out


@router.get("/people/{person_id}/invitations", dependencies=[Depends(person_guard)])
async def list_circle_invitations(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    rows = await onboarding.list_invitations(p, person_id)
    if rows is None:
        raise _not_found("Person not found.")
    return {"invitations": rows, "count": len(rows)}


@router.post("/invitations/accept")
async def accept_circle_invitation(body: schemas.InvitationAccept, subject: str = Depends(require_auth)):
    """The invitee, signed in as themselves (same email as the invitation),
    redeems the link and joins the circle. No tenant or workspace is named."""
    user_id = await onboarding.user_id_for_subject(subject)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Sign in with the invited email address first.")
    try:
        return await onboarding.accept(body.token, user_id)
    except onboarding.OnboardingRefused as exc:
        raise _refused(exc)


@router.get("/plan")
async def care_plan(p: Principal = Depends(require_care_principal)):
    """The organisation's plan, limits and usage. Prices and payment are the
    billing routes' business (/api/v1/billing)."""
    ensure_can_manage(p)
    return await onboarding.plan_summary(p)


@router.post("/people", status_code=201)
async def create_person(body: schemas.PersonCreate, p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    _notes_need_a_key(body.access_notes)
    try:
        await onboarding.enforce_person_limit(p)
    except onboarding.OnboardingRefused as exc:
        raise _refused(exc)
    return await repo.create_person(p, body.model_dump())


def _notes_need_a_key(access_notes) -> None:
    """Access notes are sealed at rest; without the key they cannot be stored, and
    we say so rather than store them in the clear."""
    from . import accessnotes
    if access_notes and not accessnotes.configured():
        raise HTTPException(status_code=503, detail="Access notes cannot be stored: the encryption key "
                            "(IRA_CONNECTOR_ENCRYPTION_KEY) is not configured on the server.")


@router.get("/people")
async def list_people(include_archived: bool = False, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    people = await repo.list_people(p, include_archived=include_archived)
    async with workspace_connection(p) as conn:
        visible = await authz.visible_people(conn, p)
    if visible is not None:  # only the people whose circle the caller belongs to (D-076)
        people = [x for x in people if uuid.UUID(str(x["id"])) in visible]
    return {"people": people, "count": len(people)}


@router.get("/people/{person_id}", dependencies=[Depends(person_guard)])
async def get_person(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    person = await repo.get_person(p, person_id)
    if person is None:
        raise _not_found("Person not found.")
    return person


@router.patch("/people/{person_id}", dependencies=[Depends(person_guard)])
async def update_person(person_id: uuid.UUID, body: schemas.PersonUpdate,
                        p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    _notes_need_a_key(body.access_notes)
    try:
        person = await repo.update_person(p, person_id, body.model_dump(exclude_unset=True))
    except consent.ActivationRefused as exc:
        raise _refused_activation(exc)
    if person is None:
        raise _not_found("Person not found.")
    return person


@router.delete("/people/{person_id}", status_code=204, dependencies=[Depends(person_guard)])
async def erase_person(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """Delete the person and everything recorded about them (the access log stays)."""
    ensure_can_manage(p)
    async with workspace_connection(p) as conn:
        await audit.record_access(conn, p, person_id=person_id, resource_kind="person",
                                  resource_id=person_id, action="export",
                                  detail={"event": "erasure requested"})
    if not await repo.erase_person(p, person_id):
        raise _not_found("Person not found.")
    return None


@router.get("/people/{person_id}/status", dependencies=[Depends(person_guard)])
async def person_status(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """Live status for the family app: device state, latest readings, open alerts."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        status = await repo.person_status(conn, person_id)
        if status is None:
            raise _not_found("Person not found.")
        await audit.record_access(conn, p, person_id=person_id, resource_kind="vitals",
                                  detail={"view": "status"})
    return status


# ── Care circle ──────────────────────────────────────────────────────────────

@router.get("/people/{person_id}/circle", dependencies=[Depends(person_guard)])
async def list_members(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    members = await repo.list_members(p, person_id)
    return {"members": members, "count": len(members)}


@router.post("/people/{person_id}/circle", status_code=201, dependencies=[Depends(person_guard)])
async def add_member(person_id: uuid.UUID, body: schemas.CircleMemberCreate,
                     p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    member = await repo.add_member(p, person_id, body.model_dump())
    if member is None:
        raise _not_found("Person not found.")
    await audit.record_write(p, person_id=person_id, resource_kind="circle", resource_id=member.get("id"),
                             detail={"change": "member_added", "role": body.role, "relationship": body.relationship})
    return member


@router.patch("/circle/{member_id}", dependencies=[Depends(_RESOURCE_GUARDS["member_id"])])
async def update_member(member_id: uuid.UUID, body: schemas.CircleMemberUpdate,
                        p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    member = await repo.update_member(p, member_id, body.model_dump(exclude_unset=True))
    if member is None:
        raise _not_found("Member not found.")
    await audit.record_write(p, person_id=member.get("person_id"), resource_kind="circle", resource_id=member_id,
                             detail={"change": "member_updated", "fields": sorted(body.model_dump(exclude_unset=True))})
    return member


@router.delete("/circle/{member_id}", status_code=204, dependencies=[Depends(_RESOURCE_GUARDS["member_id"])])
async def remove_member(member_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    if not await repo.remove_member(p, member_id):
        raise _not_found("Member not found.")
    return None


# ── Proving a contact works (safety audit R26, D-156) ────────────────────────
#
# A verification code and a test message travel through the same outbox and providers as an
# alert message (care/contacts.py, care/delivery.py). A manager sends; the member themselves
# (or a manager typing what the member read back) confirms. The code is never returned by a
# route and never stored in clear; the circle shows `verified_at`, `last_test_alert_at`,
# `consecutive_failures` and `flagged_reason`, never the hash.

async def _member_for(conn, p: Principal, member_id: uuid.UUID, *, self_or_manager: bool) -> dict:
    row = await conn.fetchrow("SELECT * FROM care_circle_members WHERE id = $1", member_id)
    if row is None:
        raise _not_found("Member not found.")
    row = dict(row)
    if self_or_manager:
        is_self = p.user_id is not None and row.get("user_id") == p.user_id
        if not (is_self or authz.can_manage(p)):
            raise HTTPException(status_code=403, detail="Only this member, or a care manager, can confirm for them.")
    else:
        ensure_can_manage(p)
    return row


@router.post("/circle/{member_id}/verify/send", status_code=202, dependencies=[Depends(_RESOURCE_GUARDS["member_id"])])
async def send_verification(member_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """Text (or, with a mail server and no number, email) a six-digit code to this member. Managers only."""
    now = dt.datetime.now(dt.timezone.utc)
    async with workspace_connection(p) as conn:
        member = await _member_for(conn, p, member_id, self_or_manager=False)
        email_on = bool(getattr(providers_email(), "configured", False))
        try:
            queued, _code = await contacts.queue_verification(conn, member, now, email_on=email_on)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await audit.record_access(conn, p, person_id=member["person_id"], resource_kind="person", action="change",
                                  detail={"what": "verification code sent to a circle member",
                                          "member_id": str(member_id), "channel": queued["channel"]})
    return {"member_id": str(member_id), "channel": queued["channel"], "sent_at": now.isoformat(),
            "good_for_minutes": contacts.verify_code_minutes()}


def providers_email():
    from . import providers
    return providers.email_from_env()


@router.post("/circle/{member_id}/verify", dependencies=[Depends(_RESOURCE_GUARDS["member_id"])])
async def verify_member(member_id: uuid.UUID, body: schemas.VerifyCode,
                        p: Principal = Depends(require_care_principal)):
    """The member types the code they were sent. A wrong, old or spent code is refused."""
    now = dt.datetime.now(dt.timezone.utc)
    async with workspace_connection(p) as conn:
        member = await _member_for(conn, p, member_id, self_or_manager=True)
        if not await contacts.verify(conn, member, body.code, now):
            raise HTTPException(status_code=400, detail="That code is not right, has expired, or was already used. "
                                                        "Ask a care manager to send a new one.")
        row = contacts.sanitise(dict(await conn.fetchrow("SELECT * FROM care_circle_members WHERE id = $1", member_id)))
    return row


@router.post("/circle/{member_id}/test-alert/send", status_code=202, dependencies=[Depends(_RESOURCE_GUARDS["member_id"])])
async def send_test_message(member_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """A clearly worded test to this member now, whatever the schedule. Managers only. Opens no alert."""
    now = dt.datetime.now(dt.timezone.utc)
    async with workspace_connection(p) as conn:
        member = await _member_for(conn, p, member_id, self_or_manager=False)
        email_on = bool(getattr(providers_email(), "configured", False))
        rows = await contacts.queue_test_message(conn, member, now, email_on=email_on)
        if not rows:
            raise HTTPException(status_code=400, detail="This member has no way to be reached: no push, text or email is set up for them.")
    return {"member_id": str(member_id), "channels": [r["channel"] for r in rows], "sent_at": now.isoformat()}


@router.post("/circle/{member_id}/test-alert/confirm", dependencies=[Depends(_RESOURCE_GUARDS["member_id"])])
async def confirm_test_message(member_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """The member says the test reached them: recorded on the message and as a fresh verification."""
    now = dt.datetime.now(dt.timezone.utc)
    async with workspace_connection(p) as conn:
        member = await _member_for(conn, p, member_id, self_or_manager=True)
        await contacts.confirm_test(conn, member, now)
        row = contacts.sanitise(dict(await conn.fetchrow("SELECT * FROM care_circle_members WHERE id = $1", member_id)))
    return row


# ── Safety settings ──────────────────────────────────────────────────────────

@router.get("/people/{person_id}/settings", dependencies=[Depends(person_guard)])
async def get_settings(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    settings = await repo.get_settings(p, person_id)
    if settings is None:
        raise _not_found("Person not found.")
    return continuous.without_locked_range(settings)


@router.put("/people/{person_id}/settings", dependencies=[Depends(person_guard)])
async def put_settings(person_id: uuid.UUID, body: schemas.SafetySettings,
                       p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    refusal = continuous.range_refusal(body.model_dump())
    if refusal:
        # D-148: a pilot build with the heart-rate rule locked takes no range from anyone.
        raise HTTPException(status_code=422, detail=refusal)
    values = body.model_dump()
    if continuous.heart_rate_rule_locked():
        # D-149: the API hides a stored range while locked, so a screen saves "no range" back. Keep what is
        # stored, so unlocking after the adviser's decision does not find a carer's range silently erased.
        stored = await repo.get_settings(p, person_id)
        if stored is not None:
            values["heart_rate_min"] = stored.get("heart_rate_min")
            values["heart_rate_max"] = stored.get("heart_rate_max")
    settings = await repo.put_settings(p, person_id, values)
    if settings is None:
        raise _not_found("Person not found.")
    # R39 (D-159): the safety settings decide when IRA worries and whom it calls; a change is logged
    # with the field names, never the values (the values are on the settings row, with who set them).
    await audit.record_write(p, person_id=person_id, resource_kind="settings",
                             detail={"change": "safety_settings", "fields": sorted(values)})
    return continuous.without_locked_range(settings)


# ── Devices (family side) ────────────────────────────────────────────────────

@router.post("/people/{person_id}/devices", status_code=201, dependencies=[Depends(person_guard)])
async def create_device(person_id: uuid.UUID, body: schemas.DeviceCreate,
                        p: Principal = Depends(require_care_principal)):
    """Register a watch and get its one-time pairing code (shown once; valid 15 minutes).
    409 without a current monitoring consent for the person (R42, D-157)."""
    ensure_can_manage(p)
    try:
        device = await repo.create_device(p, person_id, body.model_dump())
    except consent.ActivationRefused as exc:
        raise _refused_activation(exc)
    if device is None:
        raise _not_found("Person not found.")
    return device


@router.post("/people/{person_id}/devices/claim", status_code=201, dependencies=[Depends(person_guard)])
@limiter.limit(WATCH_CODE_CLAIM_LIMIT)   # a typed code names a waiting watch: tries are rationed
async def claim_watch_code(request: Request, person_id: uuid.UUID, body: schemas.WatchCodeClaim,
                           p: Principal = Depends(require_care_principal)):
    """Pair the watch that shows this code with this person (watch_codes). Answers with the
    new watch; the watch itself collects what pairs it, so nothing that pairs is returned."""
    ensure_can_manage(p)
    waiting = await watch_codes.take(body.code)
    if waiting is None:
        raise _not_found("No watch is showing that code. Check it, or open IRA CARE on the watch for a new one.")
    try:
        wanted = schemas.DeviceCreate(platform="wearos", model=(waiting.get("model") or "")[:80])
        device = await repo.create_device(p, person_id, wanted.model_dump())
    except consent.ActivationRefused as exc:
        # No consent on file: nothing is created, and the watch keeps showing its code (R42, D-157).
        await watch_codes.put_back(body.code, waiting)
        raise _refused_activation(exc)
    except Exception:
        await watch_codes.put_back(body.code, waiting)
        raise
    if device is None:
        await watch_codes.put_back(body.code, waiting)
        raise _not_found("Person not found.")
    pairing_code = device.pop("pairing_code")
    if not await watch_codes.hand_over(waiting, pairing_code):
        raise HTTPException(status_code=410, detail="The watch stopped waiting. Open IRA CARE on the watch for a new code.")
    return device


@router.get("/people/{person_id}/devices", dependencies=[Depends(person_guard)])
async def list_devices(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    devices = await repo.list_devices(p, person_id)
    return {"devices": devices, "count": len(devices)}


@router.post("/devices/{device_id}/revoke", dependencies=[Depends(_RESOURCE_GUARDS["device_id"])])
async def revoke_device(device_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    device = await repo.revoke_device(p, device_id)
    if device is None:
        raise _not_found("Device not found.")
    return device


# ── Devices (watch side) ─────────────────────────────────────────────────────

@router.post("/devices/pair/start", status_code=201)
@limiter.limit(WATCH_CODE_START_LIMIT)   # unauthenticated: each call holds a code for ten minutes
async def start_watch_code(request: Request, body: schemas.WatchCodeStart):
    """A short code for the watch to show, and the secret it checks with (watch_codes)."""
    return await watch_codes.start(model=body.model, app_version=body.app_version)


@router.post("/devices/pair/check")
@limiter.limit(WATCH_CODE_CHECK_LIMIT)   # unauthenticated: the secret is the credential
async def check_watch_code(request: Request, body: schemas.WatchCodeCheck):
    """Waiting, or the pairing code once someone has typed the watch's code (handed over once)."""
    state = await watch_codes.check(body.check_secret)
    if state is None:
        raise HTTPException(status_code=404, detail="This code has expired. Ask for a new one.")
    return state


@router.post("/devices/pair")
@limiter.limit(PAIR_LIMIT)   # unauthenticated: the code is the credential, so guesses are rationed per address
async def pair_device(request: Request, body: schemas.PairRequest):
    """Exchange a pairing code for a device token. No login: the code is the credential.
    409 when the person's monitoring consent was withdrawn since the code was made (R42, D-157)."""
    try:
        device = await repo.pair_device(body.pairing_code, app_version=body.app_version)
    except consent.ActivationRefused as exc:
        raise _refused_activation(exc)
    if device is None:
        raise HTTPException(status_code=404, detail="Pairing code not recognised or expired.")
    return device


async def _idempotent(principal: Principal, device: dict, key: Optional[str], kind: str, status_code: int, work):
    """Run `work()` once per idempotency key. A repeat of a key the server has
    already answered gets the stored answer back and changes nothing; the watch's
    outbox re-sends until it hears one of these."""
    from fastapi.responses import JSONResponse
    if key is not None and not (8 <= len(key) <= 120):
        # Refused before anything happens: a key the server cannot store would otherwise open the alert
        # and then fail (500), and the watch would send it again and open another (care_device_events
        # stores keys of 8 to 120 characters; the watch sends UUIDs).
        raise HTTPException(status_code=422, detail="X-Idempotency-Key must be 8 to 120 characters.")
    replayed = await sos.replay(principal, device, key)
    if replayed is not None:
        code, body = replayed
        return JSONResponse(status_code=code, content=body, headers={"X-Idempotent-Replay": "true"})
    try:
        body = await work()
    except HTTPException as exc:
        # A refusal is an answer too: the watch must not retry it forever.
        await sos.remember(principal, device, key, kind, exc.status_code, {"detail": exc.detail})
        raise
    payload = jsonable_encoder(body)
    await sos.remember(principal, device, key, kind, status_code, payload)
    return JSONResponse(status_code=status_code, content=payload)


@router.get("/devices/me")
async def device_me(d: tuple[Principal, dict] = Depends(require_device)):
    """The watch's own record, with the carer's fall settings so the detector
    runs with the person's thresholds (or not at all), the heart-rate range the
    watch checks each sample against, and how often ordinary readings go up."""
    principal, device = d
    from . import falls, sostest
    async with workspace_connection(principal) as conn:
        settings = await conn.fetchrow("SELECT * FROM care_safety_settings WHERE person_id = $1", device["person_id"])
        state = await sos.current(conn, device["person_id"])
        profile = await personal.get_profile(conn, device["person_id"])
        activity_sharing = await activity.sharing_for_person(conn, device["person_id"])
    out = dict(device)
    out["fall"] = falls.watch_settings(dict(settings) if settings else {})
    out["readings"] = sos.watch_settings(dict(settings) if settings else {})
    out["help"] = sostest.watch_settings(dict(settings) if settings else {})
    out["fallback"] = sos.watch_fallback(dict(settings) if settings else {})
    out["sos"] = state
    out["profile"] = personal.watch_profile(profile)
    out["activity"] = activity.device_settings(activity_sharing)
    return out


@router.post("/devices/me/visits/{visit_id}/acknowledge")
async def device_visit_acknowledge(visit_id: uuid.UUID, d: tuple[Principal, dict] = Depends(require_device)):
    """The watch showed "[Name] is here" and the person saw it."""
    principal, device = d
    row = await visits.acknowledge_from_device(principal, device, visit_id)
    if row is None:
        raise _not_found("No visit in progress with that id.")
    return {"visit_id": row["id"], "acknowledged_at": row["acknowledged_at"]}


@router.get("/devices/me/sos")
async def device_sos(d: tuple[Principal, dict] = Depends(require_device)):
    """The true state of the person's SOS, for the wrist: received, on the way
    (with the responder's name), arrived, closed, or idle."""
    principal, device = d
    return await sos.current_for_device(principal, device)


@router.post("/devices/me/sos/seen")
async def device_sos_seen(body: schemas.SosSeen, d: tuple[Principal, dict] = Depends(require_device)):
    """The watch's SOS screen drew this state ("Sravani is on the way"): kept, first time only, for the
    dashboard's "Seen on the watch 16:07" (G1)."""
    principal, device = d
    seen = await sos.mark_seen(principal, device, body.alert_id, body.state)
    if seen is None:
        raise _not_found("No help request with that id for this watch.")
    return {"alert_id": str(body.alert_id), "seen_on_watch": seen}


@router.get("/devices/me/sos/stream")
async def device_sos_stream(d: tuple[Principal, dict] = Depends(require_device)):
    """The same state, pushed: one JSON line now and one on every change, the
    connection held open (the watch reconnects when it closes)."""
    from fastapi.responses import StreamingResponse
    from . import talk
    principal, device = d
    return StreamingResponse(talk.ndjson(sos.stream(principal, device)), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.post("/devices/me/talk")
async def device_talk(body: schemas.Talk, d: tuple[Principal, dict] = Depends(require_device)):
    """Talk to IRA from the watch. Streams one JSON object per line: each
    sentence as it is ready, then `done` with any action for the watch."""
    from fastapi.responses import StreamingResponse
    from . import talk
    principal, device = d
    return StreamingResponse(talk.ndjson(talk.exchange(principal, device["person_id"], body.text, source="watch")),
                             media_type="application/x-ndjson")


VOICE_LIMIT = "60/minute"   # each line costs a second of CPU: rationed per address (D-141)
VOICE_OFF = "IRA's own voice is not set up on this server. The device uses its own voice."


async def _say(body: schemas.Say) -> Response:
    """IRA's line as a WAV in IRA's voice, or 503 in words when the voice is not set up here."""
    from starlette.concurrency import run_in_threadpool
    from . import voice
    v = voice.get_voice()
    if v is None:
        raise HTTPException(status_code=503, detail=VOICE_OFF)
    try:
        audio = await run_in_threadpool(v.speak, body.text, body.speed)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:  # noqa: BLE001 - the device falls back to its own voice; say why in words
        logger.warning("voice failed: %s", type(e).__name__)
        raise HTTPException(status_code=503, detail="IRA's voice could not speak just now. The device uses its own voice.")
    # IRA's lines can hold a name or a question: never kept by a cache between here and the device.
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/devices/me/speech")
@limiter.limit(VOICE_LIMIT)
async def device_voice(request: Request, body: schemas.Say, d: tuple[Principal, dict] = Depends(require_device)):
    """The watch asks for one of IRA's lines in IRA's voice (Kokoro, D-141). The watch falls back to
    its own voice when this is slow or refused, and always for help and fall lines."""
    return await _say(body)


@router.post("/speech")
@limiter.limit(VOICE_LIMIT)
async def app_voice(request: Request, body: schemas.Say, p: Principal = Depends(require_care_principal)):
    """The family app's Talk screen reads IRA's reply in the same voice as the watch (D-141)."""
    ensure_can_read(p)
    return await _say(body)


LISTEN_LIMIT = VOICE_LIMIT   # a recording costs seconds of CPU: rationed the same way


@router.post("/devices/me/listen")
@limiter.limit(LISTEN_LIMIT)
async def device_listen(request: Request, d: tuple[Principal, dict] = Depends(require_device),
                        context: Optional[str] = Query(None, pattern=r"^(talk|answer)$"),
                        checkin_id: Optional[uuid.UUID] = Query(None),
                        key: Optional[str] = Header(default=None, alias=sos.IDEMPOTENCY_HEADER)):
    """A watch with no recogniser of its own sends one short recording (16 kHz mono 16-bit PCM WAV,
    at most 15 s and 1,000,000 bytes) and gets the words back (D-146).

    Without `context`: `{"text", "language", "duration_s"}`. With `context=answer` and a
    `checkin_id`, the words answer that check-in through the same `record_answer` as typed words
    (via "voice"): only a clear yes counts as a dose taken, only a clear OK ends a help check, and
    nothing heard is no answer at all (`"answer": null`, the check-in stays open). With
    `context=talk` the words go to IRA as from the watch's Talk button, streamed as NDJSON: first
    what was heard, then each sentence, then `done`. The recording is never stored or logged.
    """
    from fastapi.responses import StreamingResponse
    from . import listen, talk
    principal, device = d
    if context == "answer" and checkin_id is None:
        raise HTTPException(status_code=422, detail="context=answer needs a checkin_id.")
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit():
        try:
            listen.check_size(int(declared))
        except listen.TooBig as exc:
            raise HTTPException(status_code=413, detail=str(exc))
    if not listen.available():
        raise HTTPException(status_code=503, detail=listen.LISTEN_OFF)
    blob = await request.body()
    try:
        heard = await listen.hear(blob)
    except listen.TooBig as exc:
        raise HTTPException(status_code=413, detail=str(exc))
    except listen.TooLong as exc:
        raise HTTPException(status_code=413, detail=str(exc))
    except listen.NotWav as exc:
        raise HTTPException(status_code=415, detail=str(exc))
    except listen.NotSetUp:
        raise HTTPException(status_code=503, detail=listen.LISTEN_OFF)
    except Exception as exc:  # noqa: BLE001 - say so in words; the type only, never the audio
        logger.warning("listen failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Speech recognition could not run just now. Try again.")
    del blob   # held only while it was recognised
    if context == "talk":
        async def lines():
            yield heard.as_dict()
            if not heard.text:
                yield {"sentence": listen.NOTHING_HEARD}
                yield {"done": True, "action": None, "source": "rules", "needs_help": False, "heard": False}
                return
            async for item in talk.exchange(principal, device["person_id"], heard.text, source="watch"):
                yield item
        return StreamingResponse(talk.ndjson(lines()), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store"})
    if context == "answer":
        async def work():
            if not heard.text:
                # Silence or nothing the recogniser could make out is no answer: never a yes, never an OK.
                return {**heard.as_dict(), "answer": None}
            row = await checkin_cycle.record_answer(principal, device, checkin_id, heard.text, via="voice")
            if row is None:
                raise _not_found("No open check-in with that id.")
            return {**heard.as_dict(), "answer": row}
        return await _idempotent(principal, device, key, "listen_answer", 200, work)
    return heard.as_dict()


@router.post("/devices/me/fall", status_code=201)
async def device_fall_started(body: schemas.FallStart, d: tuple[Principal, dict] = Depends(require_device),
                              key: Optional[str] = Header(default=None, alias=sos.IDEMPOTENCY_HEADER)):
    """The watch suspects a fall and has started its countdown: the server opens
    an asking alert and keeps its own deadline. A detection while a fall alert is
    unresolved is attached to it (`attached: true`), its deadline unchanged (D-092).
    409 when fall detection is off."""
    from . import falls
    principal, device = d

    async def work():
        try:
            alert = await falls.start(principal, device, body.model_dump())
        except falls.FallDetectionOff as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        if alert is None:
            raise HTTPException(status_code=409, detail="No fall alert can be opened for this person.")
        return alert
    return await _idempotent(principal, device, key, "fall_started", 201, work)


@router.post("/devices/me/fall/ok")
async def device_fall_ok(body: Optional[schemas.FallOk] = None, d: tuple[Principal, dict] = Depends(require_device),
                         key: Optional[str] = Header(default=None, alias=sos.IDEMPOTENCY_HEADER)):
    """The person tapped I'm OK during the fall countdown. With the incident id, only an OK for
    the latest detection attached to the alert resolves it (409 otherwise; D-092)."""
    from . import falls
    principal, device = d

    async def work():
        try:
            alert = await falls.answered_ok(principal, device, incident_id=body.incident_id if body else None)
        except falls.StaleAnswer as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        if alert is None:
            raise _not_found("No fall alert is asking for this person.")
        return alert
    return await _idempotent(principal, device, key, "fall_ok", 200, work)


@router.post("/devices/me/impact-off-wrist", status_code=201)
async def device_impact_off_wrist(body: schemas.ImpactOffWrist, d: tuple[Principal, dict] = Depends(require_device),
                                  key: Optional[str] = Header(default=None, alias=sos.IDEMPOTENCY_HEADER)):
    """The watch took a hard knock while it was OFF the wrist (D-155): a `watch_knock` notice to
    the circle that the watch may be damaged, never a fall alert. A knock while that notice is
    still open is recorded on it (`attached: true`). Idempotent like the other device events."""
    from . import falls
    principal, device = d

    async def work():
        alert = await falls.impact_off_wrist(principal, device, body.model_dump())
        if alert is None:
            raise HTTPException(status_code=409, detail="No notice can be opened for this watch's person.")
        return alert
    return await _idempotent(principal, device, key, "impact_off_wrist", 201, work)


@router.post("/devices/me/report")
async def device_report(body: schemas.DeviceReport, d: tuple[Principal, dict] = Depends(require_device)):
    principal, device = d
    return await repo.record_report(principal, device, body.model_dump())


@router.post("/devices/me/activity")
async def device_activity(body: schemas.ActivityReport, d: tuple[Principal, dict] = Depends(require_device)):
    """Hourly IRA Care Activity summaries from the watch (care/activity.py, D-084). Stored only
    while the person's `activity_sharing` consent is granted; otherwise nothing is stored and the
    answer says `sharing: false`. A summary that breaks the contract refuses the whole batch (422).
    Never an alert: no safety rule runs here and none reads what is stored."""
    principal, device = d
    async with workspace_connection(principal) as conn:
        try:
            return await activity.record_periods(conn, device, [p.model_dump() for p in body.periods])
        except activity.PeriodRefused as exc:
            raise HTTPException(status_code=422, detail=str(exc))


@router.post("/devices/me/health")
async def device_health(body: schemas.HealthReport, d: tuple[Principal, dict] = Depends(require_device)):
    """Wellness readings from the watch (blood oxygen from a Galaxy Watch, D-142). Stored only for
    the kinds the person shares; the answer names what was not shared. Never an alert: no safety
    rule runs here and none reads what is stored."""
    principal, device = d
    async with workspace_connection(principal) as conn:
        try:
            return await health.record(conn, device["person_id"], [r.model_dump() for r in body.readings],
                                       origin="ira_watch", device_id=device["id"])
        except health.ReadingRefused as exc:
            raise HTTPException(status_code=422, detail=str(exc))


@router.post("/devices/me/os-update")
async def device_os_update(body: schemas.OsUpdateRequest, d: tuple[Principal, dict] = Depends(require_device)):
    """IRA CARE OS over-the-air update check (care/ota.py, E4.d). A paired watch only; never an
    image with a lower rollback index than the watch's own; staged rollout fixed per device;
    the answer is a signed manifest, and with no signing key configured there is no answer."""
    from . import ota
    principal, device = d
    try:
        key = ota.load_signing_key()
    except ota.SigningNotConfigured:
        raise HTTPException(status_code=503, detail="Updates are not configured on this server.")
    async with workspace_connection(principal) as conn:
        signed = await ota.offer(conn, device_id=str(device["id"]), build_fingerprint=body.build_fingerprint,
                                 rollback_index=body.rollback_index, key=key)
    return {"update": signed}


@router.post("/devices/me/admin-instructions")
async def device_admin_instructions(d: tuple[Principal, dict] = Depends(require_device)):
    """A paired watch collects the signed deployment-administrator instructions meant for it, and
    the nonces it must no longer honour (care/deviceadmin.py, E2.o). The watch verifies each one
    itself (DevicePolicy.kt) before acting; this route only hands over what was signed."""
    from . import deviceadmin
    principal, device = d
    async with workspace_connection(principal) as conn:
        return await deviceadmin.for_device(conn, device["id"])


@router.post("/devices/me/admin-instructions/{instruction_id}/outcome")
async def device_admin_instruction_outcome(instruction_id: uuid.UUID, body: schemas.DeviceInstructionOutcome,
                                           d: tuple[Principal, dict] = Depends(require_device)):
    """The watch reports what it did with one of its own instructions: applied, refused, restored."""
    from . import deviceadmin
    principal, device = d
    try:
        async with workspace_connection(principal) as conn:
            return await deviceadmin.record_outcome(conn, device["id"], instruction_id, body.outcome, body.reason)
    except deviceadmin.NotFound as exc:
        raise _not_found(str(exc))
    except deviceadmin.Conflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))


# ── Deployment administrators (D-085): never a care workspace role ──────────────


async def _deployment_admin(p: Principal = Depends(require_tenant_principal)) -> uuid.UUID:
    """The caller's account id if it holds a live deployment-administrator grant; 403 otherwise.
    Reading only (the history)."""
    from . import deviceadmin
    try:
        return await deviceadmin.require_deployment_admin(p)
    except deviceadmin.NotDeploymentAdmin:
        raise HTTPException(status_code=403, detail=deviceadmin.REFUSED)


async def _deployment_admin_recent(p: Principal = Depends(require_tenant_principal)) -> uuid.UUID:
    """A deployment administrator who proved who they are recently (D-095, security/stepup.py):
    for issuing, approving and revoking instructions. The grant is checked FIRST, so an account
    without one gets the same 403 as before and learns nothing about step-up; then the session
    must carry an `auth_time` within the window and, when the account has a second factor, show
    it (403 `step_up_required`, with `max_age_seconds` and `auth_age_seconds`)."""
    from security import stepup
    admin_id = await _deployment_admin(p)
    await stepup.assert_recent_authentication(p)
    return admin_id


def _device_policy_key():
    from . import devicepolicy
    try:
        return devicepolicy.load_key()
    except devicepolicy.KeyNotConfigured:
        raise HTTPException(status_code=503, detail="Device instructions are not configured on this server.")


@router.get("/deployment-admin/me")
async def deployment_admin_me(p: Principal = Depends(require_tenant_principal)):
    """What the dashboard needs before it offers the administrator's controls: whether this
    account is a deployment administrator and, if so, whether its session is recent enough to
    act (D-095). An account without a grant gets `deployment_admin: false` and nothing else."""
    from security import stepup

    from . import deviceadmin
    try:
        await deviceadmin.require_deployment_admin(p)
    except deviceadmin.NotDeploymentAdmin:
        return {"deployment_admin": False}
    verdict = await stepup.check(p)
    return {"deployment_admin": True, "auth_age_seconds": verdict.auth_age_seconds,
            "step_up_required": not verdict.ok, "max_age_seconds": verdict.max_age_seconds,
            "mfa_enrolled": verdict.mfa_enrolled}


@router.post("/deployment-admin/device-instructions", status_code=201)
async def issue_device_instruction(body: schemas.DeviceInstructionCreate, response: Response,
                                   admin_id: uuid.UUID = Depends(_deployment_admin_recent)):
    """Issue one signed instruction from the closed list to one paired watch (E2.o). A deployment
    administrator only, with a recent sign-in (D-095); at most 15 minutes; audited. No
    device-policy key configured means 503. A FACTORY_RESET is not signed yet: it is a request
    (202, `state: pending_approval`) that a second deployment administrator must approve within
    30 minutes (D-089)."""
    from . import deviceadmin
    key = _device_policy_key()
    try:
        out = await deviceadmin.issue(admin_id=admin_id, tenant_id=body.tenant_id, workspace_id=body.workspace_id,
                                      device_id=body.device_id, action=body.action, minutes=body.minutes,
                                      reason=body.reason, key=key)
    except deviceadmin.NotFound as exc:
        raise _not_found(str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if out["state"] == "pending_approval":
        response.status_code = 202
    return out


@router.post("/deployment-admin/device-instructions/{instruction_id}/approve")
async def approve_device_instruction(instruction_id: uuid.UUID, body: schemas.DeviceTarget,
                                     admin_id: uuid.UUID = Depends(_deployment_admin_recent)):
    """A second, different deployment administrator, recently signed in (D-095), approves a
    factory-reset request, which is signed only now (D-089). The requester (403), a lapsed,
    withdrawn or already signed request, or one whose requester has since been revoked (409)
    are refused; each refusal is audited."""
    from . import deviceadmin
    key = _device_policy_key()
    try:
        return await deviceadmin.approve(admin_id=admin_id, tenant_id=body.tenant_id,
                                         workspace_id=body.workspace_id, instruction_id=instruction_id, key=key)
    except deviceadmin.NotFound as exc:
        raise _not_found(str(exc))
    except deviceadmin.ApprovalRefused as exc:
        raise HTTPException(status_code=403 if exc.forbidden else 409, detail=str(exc))
    except deviceadmin.Conflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/deployment-admin/device-instructions/{instruction_id}/revoke")
async def revoke_device_instruction(instruction_id: uuid.UUID, body: schemas.DeviceInstructionRevoke,
                                    admin_id: uuid.UUID = Depends(_deployment_admin_recent)):
    from . import deviceadmin
    try:
        return await deviceadmin.revoke(admin_id=admin_id, tenant_id=body.tenant_id, workspace_id=body.workspace_id,
                                        instruction_id=instruction_id, reason=body.reason)
    except deviceadmin.NotFound as exc:
        raise _not_found(str(exc))
    except deviceadmin.Conflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/deployment-admin/device-instructions")
async def device_instruction_history(tenant_id: uuid.UUID, workspace_id: uuid.UUID, device_id: uuid.UUID,
                                     admin_id: uuid.UUID = Depends(_deployment_admin)):  # noqa: ARG001
    """Every instruction for one watch with its audit trail (who issued or revoked it, when it
    was delivered, what the watch did)."""
    from . import deviceadmin
    try:
        return {"instructions": await deviceadmin.history(tenant_id=tenant_id, workspace_id=workspace_id,
                                                          device_id=device_id)}
    except deviceadmin.NotFound as exc:
        raise _not_found(str(exc))


@router.post("/devices/me/unpair")
async def device_unpair(d: tuple[Principal, dict] = Depends(require_device)):
    """The wearer unpaired this watch from the wrist, after its warning. The token stops
    working at once and the care circle is told that monitoring has stopped. The watch
    clears its pairing only after this answers, so the token is never left live."""
    principal, device = d
    out = await repo.unpair_by_wearer(principal, device)
    if out is None:
        raise HTTPException(status_code=401, detail="Device token not recognised.")
    return out


@router.post("/devices/me/help", status_code=201)
async def device_help(body: schemas.HelpRequest, d: tuple[Principal, dict] = Depends(require_device),
                      key: Optional[str] = Header(default=None, alias=sos.IDEMPOTENCY_HEADER)):
    """The Help button or the spoken word: opens an SOS alert at once. The
    answer carries the SOS state the wrist shows ("Help request received")."""
    principal, device = d

    async def work():
        alert = await repo.record_help_request(principal, device, body.model_dump())
        alert["sos"] = await sos.current_for_device(principal, device)
        return alert
    return await _idempotent(principal, device, key, "help", 201, work)


@router.post("/devices/me/help/cancelled", status_code=201)
async def device_help_cancelled(body: schemas.HelpCancelled, d: tuple[Principal, dict] = Depends(require_device),
                                key: Optional[str] = Header(default=None, alias=sos.IDEMPOTENCY_HEADER)):
    """The person pressed Help and answered No ("I'm fine") to "Do you need help?" on the watch (R10,
    D-169): recorded as a `help_cancelled` alert, already resolved, with who cancelled and when. No SOS
    was sent and nobody is messaged. Idempotent like the other device events."""
    from . import sostest
    principal, device = d

    async def work():
        alert = await sostest.help_cancelled(principal, device, body.model_dump())
        if alert is None:
            raise HTTPException(status_code=409, detail="No record can be made for this watch's person.")
        return alert
    return await _idempotent(principal, device, key, "help_cancelled", 201, work)


@router.post("/devices/me/help/location")
async def device_help_location(body: schemas.LocationFix, d: tuple[Principal, dict] = Depends(require_device)):
    """The watch's position, when it had none at the moment Help was sent: attached to the person's
    newest open SOS that has no position yet. `attached` false when there is none (closed, too old,
    or already located): the watch then stops trying, nothing else changes."""
    principal, device = d
    alert = await repo.attach_late_location(principal, device, body.model_dump())
    return {"attached": alert is not None, "alert_id": str(alert["id"]) if alert else None}


# ── The operator console (SupraCloud staff; care/operator.py, docs/design/ADMIN_CONSOLE.md) ──

OPERATOR_LOOKUP_LIMIT = "30/minute"   # a lookup names organisations by text; tries are rationed


async def _operator(p: Principal = Depends(require_tenant_principal)) -> Principal:
    """The caller, when the account holds a live deployment-administrator grant; 403 otherwise,
    the same answer the Deployment page gives, so nothing else is learned."""
    from . import deviceadmin, operator
    try:
        await operator.require_operator(p)
    except deviceadmin.NotDeploymentAdmin:
        raise HTTPException(status_code=403, detail=deviceadmin.REFUSED)
    return p


@router.get("/operator/organisations")
async def operator_organisations(p: Principal = Depends(_operator)):
    """Every organisation with its plan, care teams and counts; no person's name (D-136)."""
    from . import operator
    out = await operator.organisations(p)
    await operator.record(p, page="organisations", tenant_ids=[uuid.UUID(o["tenant_id"]) for o in out["organisations"]],
                          detail={"organisations": out["totals"]["organisations"], "care_teams": out["totals"]["care_teams"]})
    return out


@router.get("/operator/fleet")
async def operator_fleet(p: Principal = Depends(_operator)):
    """Every watch with its care team's name and state; no person."""
    from . import operator
    out = await operator.fleet(p)
    await operator.record(p, page="fleet", detail={"watches": out["summary"]["watches"]})
    return out


@router.get("/operator/health")
async def operator_health(p: Principal = Depends(_operator)):
    """The database, the message store, the jobs, open help alerts by age, delivery, providers."""
    from . import operator
    out = await operator.health(p)
    await operator.record(p, page="health", detail={"organisations": out["organisations"], "care_teams": out["care_teams_read"]})
    return out


@router.get("/operator/updates")
async def operator_updates(p: Principal = Depends(_operator)):
    """App versions in use and the watch OS releases with their rollout state (care/ota.py)."""
    from . import operator
    out = await operator.updates(p)
    await operator.record(p, page="updates", detail={"releases": len(out["os_releases"]), "versions": len(out["versions_in_use"])})
    return out


@router.get("/operator/audit")
async def operator_audit(limit: int = Query(200, ge=1, le=200), p: Principal = Depends(_operator)):
    """What every operator looked at, latest first. Looking at the audit is itself audited."""
    from . import operator
    rows = await operator.audit(p, limit)
    await operator.record(p, page="audit", detail={"rows": len(rows)})
    return {"entries": rows, "count": len(rows)}


@router.post("/operator/support/lookups", status_code=201)
@limiter.limit(OPERATOR_LOOKUP_LIMIT)
async def operator_support_lookup(request: Request, body: schemas.SupportLookup, p: Principal = Depends(_operator)):
    """Find an organisation by name or a member's e-mail address, with a recorded reason. View-only:
    the same aggregates as the Organisations page, filtered. The text is never stored, only its hash."""
    from . import operator
    out = await operator.support_lookup(p, body.query)
    await operator.record(p, page="support", action="lookup", reason=body.reason, query=body.query,
                          tenant_ids=[uuid.UUID(o["tenant_id"]) for o in out["matches"]], detail={"matches": out["count"]})
    return out


# ── Push registration for the family and carer apps ──────────────────────────

@router.post("/push/register", status_code=201)
async def register_push(body: schemas.PushRegistration, p: Principal = Depends(require_care_principal)):
    """Tie this phone's push token to the signed-in account's circle memberships
    here. A care alert is pushed only to the tokens of the members it is for."""
    if not push.is_valid_token(body.token):
        raise HTTPException(status_code=422, detail="That is not a push token this service accepts.")
    async with workspace_connection(p) as conn:
        reg = await push.register(conn, p, body.token, body.platform, body.person_id)
    if reg.memberships == 0:
        raise HTTPException(status_code=404, detail="This account is not a member of any care circle here.")
    return {"memberships": reg.memberships, "tokens": reg.tokens, "handed_over": reg.handed_over}


@router.delete("/push/register")
async def unregister_push(body: schemas.PushUnregistration, p: Principal = Depends(require_care_principal)):
    """The phone signed out or turned push off: the token is revoked for this account."""
    async with workspace_connection(p) as conn:
        n = await push.unregister(conn, p, body.token)
    return {"revoked": n}


@router.get("/push/registrations")
async def list_push_registrations(p: Principal = Depends(require_care_principal)):
    """The signed-in account's own registrations (no token values)."""
    async with workspace_connection(p) as conn:
        return {"registrations": await push.registrations(conn, p)}


# ── Check-ins (the watch's side) ─────────────────────────────────────────────

@router.get("/devices/me/checkins/due")
async def device_due_checkin(d: tuple[Principal, dict] = Depends(require_device)):
    """The check-in to ask now, with its words, or `null`. Asking marks it asked."""
    principal, device = d
    return {"checkin": await checkin_cycle.due_checkin(principal, device)}


@router.post("/devices/me/checkins/{checkin_id}/repeated")
async def device_checkin_repeated(checkin_id: uuid.UUID, d: tuple[Principal, dict] = Depends(require_device)):
    """The watch repeated the question, louder and with vibration."""
    principal, device = d
    row = await checkin_cycle.mark_repeated(principal, device, checkin_id)
    if row is None:
        raise _not_found("No open check-in with that id.")
    return row


@router.post("/devices/me/checkins/{checkin_id}/answer")
async def device_checkin_answer(checkin_id: uuid.UUID, body: schemas.CheckinAnswer,
                                d: tuple[Principal, dict] = Depends(require_device),
                                key: Optional[str] = Header(default=None, alias=sos.IDEMPOTENCY_HEADER)):
    """What the person said, or which button they pressed."""
    principal, device = d

    async def work():
        try:
            row = await checkin_cycle.record_answer(principal, device, checkin_id, body.text, via=body.via,
                                                    choice=body.choice)
        except checkin_cycle.ChoiceNotAllowed:
            raise HTTPException(status_code=422, detail="Only a reminder can be answered with Done, Later or Not today, "
                                                        "and only the Help-button test with Help.")
        if row is None:
            raise _not_found("No open check-in with that id.")
        return row
    return await _idempotent(principal, device, key, "checkin_answer", 200, work)


@router.post("/devices/me/checkins/{checkin_id}/missed")
async def device_checkin_missed(checkin_id: uuid.UUID, d: tuple[Principal, dict] = Depends(require_device),
                                key: Optional[str] = Header(default=None, alias=sos.IDEMPOTENCY_HEADER)):
    """Nobody answered, after the repeat."""
    principal, device = d

    async def work():
        row = await checkin_cycle.mark_missed(principal, device, checkin_id)
        if row is None:
            raise _not_found("No open check-in with that id.")
        return row
    return await _idempotent(principal, device, key, "checkin_missed", 200, work)


@router.post("/people/{person_id}/checkins/ask-now", status_code=201, dependencies=[Depends(person_guard)])
async def ask_now(person_id: uuid.UUID, body: schemas.AskNow, p: Principal = Depends(require_care_principal)):
    """A family member or carer asks IRA to check in straight away."""
    ensure_can_act(p)
    try:
        row = await checkin_cycle.ask_now(p, person_id, kind=body.kind, custom_text=body.text)
    except checkin_cycle.QuietHours as exc:
        from core.runtime.errors import QUIET_HOURS
        raise IRAError(QUIET_HOURS, safe_details={"quiet_start": exc.quiet_start.strftime("%H:%M"),
                                                  "quiet_end": exc.quiet_end.strftime("%H:%M")}) from exc
    if row is None:
        raise _not_found("Person not found.")
    return row


# ── One app: who you are to the people here, and how it looks for you (111) ──

EXPERIENCES = ("wearer", "family", "carer")


def experience_for(memberships: list[dict], manage: bool) -> str:
    """wearer: a circle member whose relationship is 'self'; carer: a carer, clinician,
    care-organisation member or a workspace administrator; otherwise family."""
    if any(str(m.get("relationship", "")).strip().lower() == "self" for m in memberships):
        return "wearer"
    if manage or any(m.get("role") in ("carer", "clinician", "care_organisation") for m in memberships):
        return "carer"
    return "family"


@router.get("/me/experience")
async def my_experience(p: Principal = Depends(require_care_principal)):
    """Which of the app's three experiences this account gets, and for whom."""
    async with workspace_connection(p) as conn:
        rows = [dict(r) for r in await conn.fetch(
            "SELECT m.id, m.person_id, m.role, m.relationship, m.display_name, m.tier, "
            "coalesce(nullif(pp.preferred_name, ''), pp.display_name) AS person_name "
            "FROM care_circle_members m JOIN care_people pp ON pp.id = m.person_id "
            "WHERE m.user_id = $1 AND m.active AND pp.status <> 'archived' ORDER BY pp.display_name", p.user_id)]
    manage = authz.can_manage(p)
    return {"experience": experience_for(rows, manage), "can_manage": manage,
            "memberships": [{k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in r.items()} for r in rows]}


@router.get("/me/preferences")
async def my_preferences(p: Principal = Depends(require_care_principal)):
    """How the app looks for this account, the same on every device."""
    async with workspace_connection(p) as conn:
        row = await conn.fetchrow("SELECT appearance, updated_at FROM care_user_preferences WHERE user_id = $1", p.user_id)
    appearance = row["appearance"] if row else {}
    if isinstance(appearance, str):
        appearance = json.loads(appearance)
    return {"appearance": appearance, "updated_at": row["updated_at"] if row else None}


@router.put("/me/preferences")
async def put_my_preferences(body: schemas.Preferences, p: Principal = Depends(require_care_principal)):
    appearance = body.model_dump(exclude_none=True)
    text = json.dumps(appearance)
    if len(text) > 500_000:
        raise HTTPException(status_code=413, detail="The appearance (a photo wallpaper, probably) is too large: at most 500 KB.")
    async with workspace_connection(p) as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO care_user_preferences (user_id, appearance) VALUES ($1, $2::jsonb)
            ON CONFLICT (workspace_id, user_id) DO UPDATE SET appearance = EXCLUDED.appearance, updated_at = NOW()
            RETURNING appearance, updated_at
            """, p.user_id, text)
    appearance = row["appearance"]
    if isinstance(appearance, str):
        appearance = json.loads(appearance)
    return {"appearance": appearance, "updated_at": row["updated_at"]}


@router.get("/me/permissions")
async def my_permissions(p: Principal = Depends(require_care_principal)):
    """This account's staff role and the actions it may take (authz.STAFF_ROLES, ACTIONS), so
    the dashboard shows only what will work. Every route still checks for itself."""
    async with workspace_connection(p) as conn:
        coordinator = await authz.is_coordinator(conn, p)
    return authz.permissions_for(p, coordinator=coordinator)


# ── The care team: search, caseloads, the visit plan, coordinators (D-081) ───

@router.get("/search")
@limiter.limit(SEARCH_LIMIT)
async def search_workspace(request: Request, q: str = Query(..., min_length=care_search.MIN_QUERY, max_length=200),
                           limit: int = Query(care_search.MAX_RESULTS, ge=1, le=care_search.MAX_RESULTS),
                           p: Principal = Depends(require_care_principal)):
    """People by name, visits by purpose or carer, alerts by kind, across the people this
    caller may see. Never what anyone said. Audited without the words typed."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        return await care_search.search(conn, p, q, limit=limit)


@router.get("/caseload")
async def caseload(p: Principal = Depends(require_care_principal)):
    """Which people each carer covers and their next visit. Every carer's for a care manager
    or coordinator; only the caller's own for anyone else."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        return await care_staff.caseload(conn, p)


@router.get("/visits")
async def visit_plan(since: Optional[dt.datetime] = Query(None), until: Optional[dt.datetime] = Query(None),
                     limit: int = Query(200, ge=1, le=1000), p: Principal = Depends(require_care_principal)):
    """Every visit in a window (default: from now to seven days ahead) for the people this
    caller may see: the coordinator's planning view."""
    ensure_can_read(p)
    now = dt.datetime.now(dt.timezone.utc)
    since = since or now - dt.timedelta(hours=12)
    until = until or now + dt.timedelta(days=7)
    if until <= since or until - since > dt.timedelta(days=62):
        raise HTTPException(status_code=422, detail="The window must be positive and at most 62 days.")
    async with workspace_connection(p) as conn:
        return await care_staff.visit_plan(conn, p, since=since, until=until, limit=limit)


# ── Research mode: heart rate from raw PPG, never a person's reading (D-086) ──

@router.get("/research/heart/samples")
async def research_heart_samples(p: Principal = Depends(require_care_principal)):
    """The built-in research recordings and simulations. Care managers only, private edition only (D-144)."""
    if not authz.research_mode_available():
        raise _not_found("Research mode is not part of this edition.")
    ensure_can_manage(p)
    from . import heart_research
    return {"notice": heart_research.NOTICE, "samples": heart_research.list_samples()}


@router.post("/research/heart/run")
@limiter.limit(RESEARCH_LIMIT)
async def research_heart_run(request: Request, body: schemas.ResearchHeartRun,
                             p: Principal = Depends(require_care_principal)):
    """Run the research heart-rate pipeline on a built-in sample or an uploaded recording, and
    return the result. Care managers only. It takes no person, opens no database connection
    and stores nothing: a research result is never a reading and never reaches an alert rule."""
    if not authz.research_mode_available():
        raise _not_found("Research mode is not part of this edition.")
    ensure_can_manage(p)
    from starlette.concurrency import run_in_threadpool

    from . import heart_research
    try:
        rec = (heart_research.load_sample(body.sample) if body.sample is not None
               else heart_research.validate_recording(body.recording.model_dump(exclude_none=True)))
    except KeyError:
        raise _not_found("No research sample by that name.") from None
    except heart_research.ContractError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    result = await run_in_threadpool(heart_research.run, rec, use_learned=body.use_learned)
    logger.info("heart research run: workspace=%s source=%s windows=%d", p.workspace_id, result.source,
                len(result.windows))
    return result.to_dict()


@router.get("/staff")
async def list_staff(p: Principal = Depends(require_care_principal)):
    """The care team (everyone with an account in a circle) and who is coordinator. Managers only."""
    ensure_can_manage(p)
    async with workspace_connection(p) as conn:
        return await care_staff.staff(conn)


@router.put("/staff/{user_id}/coordinator")
async def set_coordinator(user_id: uuid.UUID, body: schemas.CoordinatorDesignation,
                          p: Principal = Depends(require_care_principal)):
    """Name a carer coordinator, or stop. Managers only. Somebody in no circle is "not found"."""
    ensure_can_manage(p)
    async with workspace_connection(p) as conn:
        out = await care_staff.set_coordinator(conn, p, user_id, body.coordinator)
    if out is None:
        raise _not_found("Nobody on the care team has that account.")
    return out


# ── The care plan (116) ──────────────────────────────────────────────────────

async def _person_exists(conn, person_id: uuid.UUID) -> None:
    if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
        raise _not_found("Person not found.")


@router.get("/people/{person_id}/plan", dependencies=[Depends(person_guard)])
async def get_plan(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """The current care plan, or `plan: null` when none has been written yet."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        await _person_exists(conn, person_id)
        return {"plan": await plans.current(conn, p, person_id)}


@router.get("/people/{person_id}/plan/history", dependencies=[Depends(person_guard)])
async def get_plan_history(person_id: uuid.UUID, limit: int = Query(50, ge=1, le=200),
                           p: Principal = Depends(require_care_principal)):
    """Every version of the plan, newest first, each with who changed it and why."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        await _person_exists(conn, person_id)
        versions = await plans.history(conn, p, person_id, limit=limit)
    return {"versions": versions, "count": len(versions)}


@router.post("/people/{person_id}/plan", status_code=201, dependencies=[Depends(person_guard)])
async def save_plan(person_id: uuid.UUID, body: schemas.CarePlanVersion, p: Principal = Depends(require_care_principal)):
    """A care manager saves a new version of the plan. The old one is kept."""
    ensure_can_manage(p)
    async with workspace_connection(p) as conn:
        await _person_exists(conn, person_id)
        try:
            return await plans.save(conn, p, person_id, body.model_dump(), author_name=p.username or "")
        except plans.PlanConflict as c:
            raise HTTPException(status_code=409, detail=(
                f"Someone else saved the plan first (it is now version {c.args[0]}). "
                "Reload it, then make your change again.")) from c


@router.post("/people/{person_id}/help", status_code=201, dependencies=[Depends(person_guard)])
async def help_from_phone(person_id: uuid.UUID, body: schemas.PhoneHelp, p: Principal = Depends(require_care_principal)):
    """Help from the phone: the person themselves (the wearer experience) or a family
    member who is with them. Opens the same SOS the watch would, marked 'phone'. Works while
    check-ins are paused (D-161): pausing never pauses Help."""
    ensure_can_act(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1 AND status IN ('active', 'paused')", person_id):
            raise _not_found("Person not found.")
        member = await conn.fetchrow(
            "SELECT display_name, relationship FROM care_circle_members WHERE person_id = $1 AND user_id = $2 AND active",
            person_id, p.user_id)
        who = "the person" if member and str(member["relationship"]).lower() == "self" else (member["display_name"] if member else "a member of the circle")
        alert = await repo.open_alert(conn, person_id, kind="help_requested", severity="sos",
                                      details={"via": "phone", "note": body.note, "raised_by": who,
                                               "summary": f"Help was asked for from the phone by {who}."})
    return alert


# ── IRA, personal to the person (110) ────────────────────────────────────────

async def _editor_role(conn, p: Principal, person_id: uuid.UUID) -> str:
    members = [dict(r) for r in await conn.fetch(
        "SELECT user_id, role, relationship FROM care_circle_members WHERE person_id = $1 AND active", person_id)]
    return personal.role_for(p, members)


# Who may change or clear what IRA remembers: the person, their representative (family in the
# circle) or an administrator outside the circle. A carer in the circle reads, never changes.
# The memory list says so (may_change), so the dashboard offers Change and Clear only to them.
MEMORY_EDITOR_ROLES = ("person", "representative", "admin")


@router.get("/people/{person_id}/profile", dependencies=[Depends(person_guard)])
async def get_profile(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """How IRA speaks to this person, and the topic lists (with consent)."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        return await personal.get_profile(conn, person_id)


@router.put("/people/{person_id}/profile", dependencies=[Depends(person_guard)])
async def put_profile(person_id: uuid.UUID, body: schemas.CommunicationProfile, p: Principal = Depends(require_care_principal)):
    """The person or their representative changes how IRA speaks to them."""
    ensure_can_act(p)
    async with workspace_connection(p) as conn:
        role = await _editor_role(conn, p, person_id)
    row = await personal.put_profile(p, person_id, body.model_dump(), role=role)
    if row is None:
        raise _not_found("Person or circle member not found.")
    return row


@router.get("/people/{person_id}/reminders", dependencies=[Depends(person_guard)])
async def list_reminders(person_id: uuid.UUID, open_only: bool = False, limit: int = Query(100, ge=1, le=1000),
                         p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
    rows = await personal.list_reminders(p, person_id, limit=limit, open_only=open_only)
    return {"reminders": rows, "count": len(rows)}


@router.post("/people/{person_id}/reminders", status_code=201, dependencies=[Depends(person_guard)])
async def create_reminder(person_id: uuid.UUID, body: schemas.ReminderCreate, request: Request,
                          p: Principal = Depends(require_care_principal)):
    """A carer or family member sets a reminder the watch will ask about at its time.

    Idempotent (safety audit R6): an `Idempotency-Key` header (or the watch's
    `X-Idempotency-Key`), 8 to 120 characters, names the request; the same key from the
    same account returns the first reminder with `X-Idempotent-Replay: true` and makes no
    second one. Without a key, the same reminder (person, kind, words, time) again within
    a minute is refused with 409, and so is a medication reminder for a dose the schedule
    already holds: one dose, one reminder."""
    from fastapi.responses import JSONResponse
    ensure_can_act(p)
    key = request.headers.get("Idempotency-Key") or request.headers.get(sos.IDEMPOTENCY_HEADER)
    if key is not None and not (8 <= len(key.strip()) <= 120):
        raise HTTPException(status_code=422, detail="Idempotency-Key must be 8 to 120 characters.")
    async with workspace_connection(p) as conn:
        role = await _editor_role(conn, p, person_id)
    try:
        made = await personal.create_reminder(p, person_id, body.model_dump(), idempotency_key=key,
                                              source="family" if role in ("person", "representative") else "carer")
    except personal.DuplicateReminder as exc:
        raise HTTPException(status_code=409, detail=exc.why)
    if made is None:
        raise _not_found("Person not found.")
    row, replayed = made
    if replayed:
        return JSONResponse(status_code=201, content=jsonable_encoder(row), headers={"X-Idempotent-Replay": "true"})
    return row


@router.post("/reminders/{reminder_id}/act", dependencies=[Depends(_RESOURCE_GUARDS["reminder_id"])])
async def act_on_reminder(reminder_id: uuid.UUID, body: schemas.ReminderAction, p: Principal = Depends(require_care_principal)):
    """Confirm, snooze, skip or cancel a reminder from the phone or the dashboard."""
    ensure_can_act(p)
    row = await personal.act_on_reminder(p, reminder_id, body.action, minutes=body.minutes)
    if row is None:
        raise _not_found("Reminder not found.")
    return row


@router.put("/people/{person_id}/memory/{day}", dependencies=[Depends(person_guard)])
async def edit_memory(person_id: uuid.UUID, day: dt.date, body: schemas.MemoryEdit, p: Principal = Depends(require_care_principal)):
    """The person or their representative changes what IRA remembers about a day."""
    ensure_can_act(p)
    async with workspace_connection(p) as conn:
        role = await _editor_role(conn, p, person_id)
        if role not in MEMORY_EDITOR_ROLES:
            raise HTTPException(status_code=403, detail="Only the person, their representative or an administrator may change what IRA remembers.")
    row = await personal.edit_memory(p, person_id, day, body.summary, role="person" if role == "person" else "representative")
    if row is None:
        raise _not_found("Person not found.")
    return row


@router.delete("/people/{person_id}/memory/{day}", status_code=204, dependencies=[Depends(person_guard)])
async def forget_memory(person_id: uuid.UUID, day: dt.date, p: Principal = Depends(require_care_principal)):
    ensure_can_act(p)
    async with workspace_connection(p) as conn:
        role = await _editor_role(conn, p, person_id)
        if role not in MEMORY_EDITOR_ROLES:
            raise HTTPException(status_code=403, detail="Only the person, their representative or an administrator may clear what IRA remembers.")
    if not await personal.forget_day(p, person_id, day):
        raise _not_found("Nothing remembered for that day.")


# ── Scheduled visits (109) ───────────────────────────────────────────────────

@router.post("/people/{person_id}/visits", status_code=201, dependencies=[Depends(person_guard)])
async def create_visit(person_id: uuid.UUID, body: schemas.VisitCreate, p: Principal = Depends(require_care_principal)):
    """Plan a visit: who, when, what for, which tasks."""
    ensure_can_act(p)
    row = await visits.create(p, person_id, body.model_dump())
    if row is None:
        raise _not_found("Person or circle member not found.")
    return row


@router.get("/people/{person_id}/visits", dependencies=[Depends(person_guard)])
async def list_visits(person_id: uuid.UUID, since: Optional[dt.datetime] = Query(None),
                      until: Optional[dt.datetime] = Query(None), limit: int = Query(100, ge=1, le=1000),
                      p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
    rows = await visits.list_for_person(p, person_id, since=since, until=until, limit=limit)
    return {"visits": rows, "count": len(rows)}


@router.get("/visits/{visit_id}", dependencies=[Depends(_RESOURCE_GUARDS["visit_id"])])
async def get_visit(visit_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    row = await visits.get(p, visit_id)
    if row is None:
        raise _not_found("Visit not found.")
    return row


@router.patch("/visits/{visit_id}", dependencies=[Depends(_RESOURCE_GUARDS["visit_id"])])
async def update_visit(visit_id: uuid.UUID, body: schemas.VisitUpdate, p: Principal = Depends(require_care_principal)):
    """Move or re-describe a planned visit. A visit that has started does not move."""
    ensure_can_act(p)
    changes = body.model_dump(exclude_none=True)
    if "planned_start" in changes and "planned_end" in changes and changes["planned_end"] <= changes["planned_start"]:
        raise HTTPException(status_code=422, detail="planned_end must be after planned_start")
    row = await visits.update(p, visit_id, changes)
    if row is None:
        raise _not_found("Visit not found.")
    return row


@router.post("/visits/{visit_id}/arrive", dependencies=[Depends(_RESOURCE_GUARDS["visit_id"])])
async def arrive_visit(visit_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """The carer is with the person: the watch says so, check-ins pause, any
    late or missed alert for this visit closes."""
    ensure_can_act(p)
    row = await visits.arrive(p, visit_id)
    if row is None:
        raise _not_found("Visit not found.")
    return row


@router.post("/visits/{visit_id}/depart", dependencies=[Depends(_RESOURCE_GUARDS["visit_id"])])
async def depart_visit(visit_id: uuid.UUID, body: schemas.VisitDepart, p: Principal = Depends(require_care_principal)):
    """The carer leaves: outcome, notes, handover and the tasks done."""
    ensure_can_act(p)
    row = await visits.depart(p, visit_id, body.model_dump())
    if row is None:
        raise _not_found("Visit not found.")
    if row["status"] != "departed":
        raise HTTPException(status_code=409, detail="Only a visit with a recorded arrival can be departed.")
    return row


@router.post("/visits/{visit_id}/cancel", dependencies=[Depends(_RESOURCE_GUARDS["visit_id"])])
async def cancel_visit(visit_id: uuid.UUID, body: schemas.VisitCancel, p: Principal = Depends(require_care_principal)):
    ensure_can_act(p)
    row = await visits.cancel(p, visit_id, body.note)
    if row is None:
        raise _not_found("Visit not found.")
    return row


@router.post("/visits/{visit_id}/tasks", status_code=201, dependencies=[Depends(_RESOURCE_GUARDS["visit_id"])])
async def add_visit_task(visit_id: uuid.UUID, body: schemas.VisitTaskCreate, p: Principal = Depends(require_care_principal)):
    ensure_can_act(p)
    row = await visits.add_task(p, visit_id, body.title)
    if row is None:
        raise _not_found("Visit not found or already finished.")
    return row


@router.patch("/visits/{visit_id}/tasks/{task_id}", dependencies=[Depends(_RESOURCE_GUARDS["visit_id"])])
async def set_visit_task(visit_id: uuid.UUID, task_id: uuid.UUID, body: schemas.VisitTaskUpdate,
                         p: Principal = Depends(require_care_principal)):
    ensure_can_act(p)
    row = await visits.set_task(p, visit_id, task_id, done=body.done, note=body.note)
    if row is None:
        raise _not_found("Task not found.")
    return row


# ── Vitals and check-ins ─────────────────────────────────────────────────────

@router.get("/people/{person_id}/vitals", dependencies=[Depends(person_guard)])
async def get_vitals(
    person_id: uuid.UUID,
    kind: Optional[str] = Query(None),
    since: Optional[dt.datetime] = Query(None),
    until: Optional[dt.datetime] = Query(None),
    limit: int = Query(200, ge=1, le=5000),
    p: Principal = Depends(require_care_principal),
):
    ensure_can_read(p)
    if kind is not None and kind not in schemas.VITAL_KINDS:
        raise HTTPException(status_code=422, detail=f"kind must be one of {schemas.VITAL_KINDS}")
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        rows = await repo.fetch_vitals(conn, person_id, kind=kind, since=since, until=until, limit=limit)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="vitals",
                                  detail={"kind": kind, "rows": len(rows)})
    return {"vitals": rows, "count": len(rows)}


@router.get("/people/{person_id}/activity", dependencies=[Depends(person_guard)])
async def get_activity(person_id: uuid.UUID, days: int = Query(7, ge=1, le=31), weeks: int = Query(4, ge=1, le=8),
                       p: Principal = Depends(require_care_principal)):
    """Daily and weekly activity trend, estimated from the watch's motion sensor; not a
    measurement of health. Minutes active, still, other arm movement, and unknown or unavailable.
    Only while the person's `activity_sharing` consent is granted; the read is logged."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        person = await conn.fetchrow("SELECT id, timezone FROM care_people WHERE id = $1", person_id)
        if person is None:
            raise _not_found("Person not found.")
        out = await activity.summary_for(conn, dict(person), days=days, weeks=weeks)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="vitals",
                                  detail={"activity": True, "days": days, "weeks": weeks, "sharing": out["sharing"]})
    return out


@router.get("/people/{person_id}/health", dependencies=[Depends(person_guard)])
async def get_health(person_id: uuid.UUID, days: int = Query(30, ge=1, le=92),
                     p: Principal = Depends(require_care_principal)):
    """The wellness readings the person shares (D-142): a value per day and the latest reading of
    each shared kind, with where it came from. Blood oxygen is a wellness reading, not for medical
    use. A kind the person does not share is not in the answer. The read is logged."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        person = await conn.fetchrow("SELECT id, timezone FROM care_people WHERE id = $1", person_id)
        if person is None:
            raise _not_found("Person not found.")
        out = await health.summary_for(conn, dict(person), days=days)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="vitals",
                                  detail={"health": True, "days": days, "shared": out["shared"]})
    return out


@router.post("/people/{person_id}/health", dependencies=[Depends(person_guard)])
async def post_health(person_id: uuid.UUID, body: schemas.PhoneHealthReport,
                      p: Principal = Depends(require_care_principal)):
    """Readings from the person's own phone (Health Connect on Android). Only the person themself
    sends them, and only the kinds they share are stored; the answer names the rest."""
    ensure_can_act(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        if not await repo.is_wearer(conn, person_id, p.user_id):
            raise HTTPException(status_code=403, detail="Only the person themself can send their health readings.")
        try:
            return await health.record(conn, person_id, [r.model_dump() for r in body.readings],
                                       origin=body.origin, origin_app=body.origin_app)
        except health.ReadingRefused as exc:
            raise HTTPException(status_code=422, detail=str(exc))


@router.get("/people/{person_id}/health/sharing", dependencies=[Depends(person_guard)])
async def get_health_sharing(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """Which wellness readings the person shares with their circle."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        shared = await health.shared_for_person(conn, person_id)
    return {"shared": sorted(shared), "kinds": {k: v[4] for k, v in health.KINDS.items()}}


@router.put("/people/{person_id}/health/sharing", dependencies=[Depends(person_guard)])
async def put_health_sharing(person_id: uuid.UUID, body: schemas.HealthSharing,
                             p: Principal = Depends(require_care_principal)):
    """The person chooses what is shared: the kinds named are shared, every other kind is not.
    The person themself, or a manager recording the person's own choice. Each change is a consent
    record (care_consents 'health_share_<kind>'), so the history stays."""
    unknown = sorted(set(body.kinds) - set(health.KINDS))
    if unknown:
        raise HTTPException(status_code=422, detail=f"unknown kinds: {unknown}")
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        wearer = await repo.is_wearer(conn, person_id, p.user_id)
        if not wearer:
            ensure_can_manage(p)
        before = await health.shared_for_person(conn, person_id)
        after = set(body.kinds)
        for kind in sorted(before ^ after):
            await conn.execute(
                "INSERT INTO care_consents (person_id, kind, granted, granted_by, granted_by_name, note, recorded_by) "
                "VALUES ($1, $2, $3, 'person', '', $4, $5)",
                person_id, health.consent_kind(kind), kind in after,
                "Chosen by the person in the IRA CARE app." if wearer else "Recorded by a manager for the person.",
                p.user_id)
    return {"shared": sorted(after)}


@router.get("/people/{person_id}/checkins", dependencies=[Depends(person_guard)])
async def get_checkins(person_id: uuid.UUID, limit: int = Query(50, ge=1, le=1000),
                       p: Principal = Depends(require_care_principal)):
    """Check-in history. Summaries always; the person's own words only under consent."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        role = await repo.circle_role_of(conn, person_id, p.user_id)
        if role is None and p.is_owner:
            role = "carer"
        consents = await repo.fetch_consents(conn, person_id)
        with_answers = consent.may_read_transcripts(role, consents)
        rows = await repo.fetch_checkins(conn, person_id, limit=limit, with_answers=with_answers)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="checkins",
                                  detail={"rows": len(rows), "answers_included": with_answers})
    return {"checkins": rows, "count": len(rows), "answers_included": with_answers}


# ── Alerts ───────────────────────────────────────────────────────────────────

@router.get("/alerts")
async def list_alerts(request: Request, person_id: Optional[uuid.UUID] = None, open_only: bool = True,
                      limit: int = Query(100, ge=1, le=1000),
                      p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        visible = await authz.visible_people(conn, p)
        if visible is not None and person_id is not None and person_id not in visible:
            # Asked for one person's alerts and may not see that person: empty, and written down (R35, D-166).
            await audit.record_refused(conn, p, person_id=person_id, resource_kind="alerts", resource_id=None,
                                       method="GET", route=_route_path(request))
    if visible is not None and person_id is not None and person_id not in visible:
        return {"alerts": [], "count": 0}
    alerts = await repo.list_alerts(p, person_id=person_id, open_only=open_only, limit=limit,
                                    only_people=visible)
    # Alert reads are on the access log like every other look at a person's data (R35, D-166): one
    # row per person whose alerts were listed, never the alerts themselves.
    people = sorted({uuid.UUID(str(a["person_id"])) for a in alerts}, key=str)
    if people:
        async with workspace_connection(p) as conn:
            for pid in people:
                await audit.record_access(conn, p, person_id=pid, resource_kind="alerts",
                                          detail={"event": "alerts listed", "alerts": sum(1 for a in alerts if str(a["person_id"]) == str(pid)),
                                                  "open_only": open_only})
    else:
        # Nothing came back: the look is still written down, against the person asked for if one was
        # (D-159, D-166).
        async with workspace_connection(p) as conn:
            await audit.record_access(conn, p, person_id=person_id, resource_kind="alerts",
                                      detail={"event": "alerts listed", "alerts": 0, "open_only": open_only})
    return {"alerts": alerts, "count": len(alerts)}


@router.get("/alerts/{alert_id}", dependencies=[Depends(_RESOURCE_GUARDS["alert_id"])])
async def get_alert(alert_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    alert = await repo.get_alert(p, alert_id)
    if alert is None:
        raise _not_found("Alert not found.")
    async with workspace_connection(p) as conn:   # the read is on the access log (R35, D-166)
        await audit.record_access(conn, p, person_id=uuid.UUID(str(alert["person_id"])), resource_kind="alerts",
                                  resource_id=alert_id, detail={"event": "alert viewed", "kind": alert.get("kind")})
    return alert


@router.get("/people/{person_id}/access-notes", dependencies=[Depends(person_guard)])
async def person_access_notes(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """The profile's entry instructions, for a manager only, every reading logged."""
    ensure_can_read(p)
    out = await repo.read_access_notes(p, person_id)
    if out is None:
        raise _not_found("Person not found.")
    if not out.get("allowed"):
        raise HTTPException(status_code=403, detail="Entry instructions on the profile are shown to managers only; during an alert, tier 1 and 2 recipients see them on the alert.")
    return out


@router.get("/alerts/{alert_id}/incident-report", dependencies=[Depends(_RESOURCE_GUARDS["alert_id"])])
async def alert_incident_report(alert_id: uuid.UUID, p: Principal = Depends(require_workspace_principal),
                                format: str = Query("json", pattern="^(json|html)$")):
    """One chronological account of the alert from its records (care/incident.py, D-164): what happened,
    who was told, what they reported, who answered, who closed it. `format=html` is the printable page.
    Read-only; every export is on the access log."""
    from fastapi.responses import HTMLResponse

    from . import incident
    ensure_can_read(p)
    report = await repo.incident_report(p, alert_id, fmt=format)
    if report is None:
        raise _not_found("Alert not found.")
    if format == "html":
        return HTMLResponse(incident.render_html([report]),
                            headers={"Content-Disposition": f'inline; filename="incident-report-{alert_id}.html"',
                                     "Cache-Control": "no-store"})
    return report


@router.get("/people/{person_id}/incident-reports", dependencies=[Depends(person_guard)])
async def person_incident_reports(person_id: uuid.UUID, p: Principal = Depends(require_workspace_principal),
                                  start: dt.date = Query(..., alias="from"), end: dt.date = Query(..., alias="to"),
                                  format: str = Query("json", pattern="^(json|html)$")):
    """The incident reports of every closed alert of the person opened from `from` to `to` inclusive (dates in
    the person's time zone are taken as UTC calendar days here, so a care home's "last month" is one request).
    Read-only; one access-log row for the export."""
    from fastapi.responses import HTMLResponse

    from . import incident
    ensure_can_read(p)
    if end < start or (end - start).days > 366:
        raise HTTPException(status_code=422, detail="The period must run forwards and cover at most a year.")
    start_at = dt.datetime.combine(start, dt.time.min, tzinfo=dt.timezone.utc)
    end_at = dt.datetime.combine(end + dt.timedelta(days=1), dt.time.min, tzinfo=dt.timezone.utc)
    reports = await repo.incident_reports_for_period(p, person_id, start_at, end_at, fmt=format)
    if reports is None:
        raise _not_found("Person not found.")
    if format == "html":
        return HTMLResponse(incident.render_html(reports, period=(start, end)),
                            headers={"Content-Disposition": f'inline; filename="incident-reports-{start}-{end}.html"',
                                     "Cache-Control": "no-store"})
    return {"from": start.isoformat(), "to": end.isoformat(), "count": len(reports), "reports": reports}


@router.get("/alerts/{alert_id}/access-notes", dependencies=[Depends(_RESOURCE_GUARDS["alert_id"])])
async def alert_access_notes(alert_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """Key safe, door, pets: for tier 1 and 2 recipients while the alert is open.
    Every opening is written to the access log."""
    ensure_can_read(p)
    out = await repo.open_access_notes(p, alert_id)
    if out is None:
        raise _not_found("Alert not found.")
    if not out["allowed"]:
        raise HTTPException(status_code=403, detail="Access notes are shown only to tier 1 and tier 2 "
                            "recipients while an alert is open.")
    return out


@router.post("/alerts/{alert_id}/acknowledge", dependencies=[Depends(_RESOURCE_GUARDS["alert_id"])])
async def acknowledge_alert(alert_id: uuid.UUID, body: schemas.Acknowledge,
                            p: Principal = Depends(require_care_principal)):
    """"I'm on my way": stops the escalation and tells everyone who is going."""
    ensure_can_act(p)
    alert = await repo.acknowledge_alert(p, alert_id, body.model_dump())
    if alert is None:
        raise _not_found("Alert not found.")
    return alert


@router.post("/alerts/{alert_id}/resolve", dependencies=[Depends(_RESOURCE_GUARDS["alert_id"])])
async def resolve_alert(alert_id: uuid.UUID, body: schemas.Resolve,
                        p: Principal = Depends(require_care_principal)):
    ensure_can_act(p)
    alert = await repo.resolve_alert(p, alert_id, body.resolution, outcome=body.outcome)
    if alert is None:
        raise _not_found("Alert not found or already resolved.")
    return alert


# ── Routines ─────────────────────────────────────────────────────────────────

@router.get("/people/{person_id}/routines", dependencies=[Depends(person_guard)])
async def list_routines(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    routines = await repo.list_routines(p, person_id)
    return {"routines": routines, "count": len(routines)}


@router.post("/people/{person_id}/routines", status_code=201, dependencies=[Depends(person_guard)])
async def add_routine(person_id: uuid.UUID, body: schemas.RoutineCreate,
                      p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    routine = await repo.add_routine(p, person_id, body.model_dump())
    if routine is None:
        raise _not_found("Person not found.")
    await audit.record_write(p, person_id=person_id, resource_kind="routine", resource_id=routine.get("id"),
                             detail={"change": "routine_added", "kind": body.kind})
    return routine


@router.patch("/routines/{routine_id}", dependencies=[Depends(_RESOURCE_GUARDS["routine_id"])])
async def update_routine(routine_id: uuid.UUID, body: schemas.RoutineUpdate,
                         p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    routine = await repo.update_routine(p, routine_id, body.model_dump(exclude_unset=True))
    if routine is None:
        raise _not_found("Routine not found.")
    return routine


@router.delete("/routines/{routine_id}", status_code=204, dependencies=[Depends(_RESOURCE_GUARDS["routine_id"])])
async def delete_routine(routine_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    if not await repo.delete_routine(p, routine_id):
        raise _not_found("Routine not found.")
    return None


# ── Medication ───────────────────────────────────────────────────────────────

@router.get("/people/{person_id}/medications", dependencies=[Depends(person_guard)])
async def list_medications(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        meds = await repo.list_medications(conn, person_id)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="medication",
                                  detail={"rows": len(meds)})
    return {"medications": meds, "count": len(meds)}


@router.post("/people/{person_id}/medications", status_code=201, dependencies=[Depends(person_guard)])
async def add_medication(person_id: uuid.UUID, body: schemas.MedicationCreate,
                         p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    med = await repo.add_medication(p, person_id, body.model_dump())
    if med is None:
        raise _not_found("Person not found.")
    await audit.record_write(p, person_id=person_id, resource_kind="medication", resource_id=med.get("id"),
                             detail={"change": "medication_added", "times": len(body.times or [])})
    return med


@router.patch("/medications/{medication_id}", dependencies=[Depends(_RESOURCE_GUARDS["medication_id"])])
async def update_medication(medication_id: uuid.UUID, body: schemas.MedicationUpdate,
                            p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    med = await repo.update_medication(p, medication_id, body.model_dump(exclude_unset=True))
    if med is None:
        raise _not_found("Medication not found.")
    await audit.record_write(p, person_id=med.get("person_id"), resource_kind="medication", resource_id=medication_id,
                             detail={"change": "medication_updated", "fields": sorted(body.model_dump(exclude_unset=True))})
    return med


@router.delete("/medications/{medication_id}", status_code=204, dependencies=[Depends(_RESOURCE_GUARDS["medication_id"])])
async def delete_medication(medication_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    if not await repo.delete_medication(p, medication_id):
        raise _not_found("Medication not found.")
    return None


@router.get("/people/{person_id}/medication-events", dependencies=[Depends(person_guard)])
async def list_medication_events(person_id: uuid.UUID, limit: int = Query(100, ge=1, le=1000),
                                 p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        events = await repo.list_medication_events(conn, person_id, limit=limit)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="medication",
                                  detail={"view": "events", "rows": len(events)})
    return {"events": events, "count": len(events)}


@router.post("/people/{person_id}/medication-events", status_code=201, dependencies=[Depends(person_guard)])
async def record_medication_event(person_id: uuid.UUID, body: schemas.MedicationEventRecord,
                                  p: Principal = Depends(require_care_principal)):
    """A family member or carer confirming a dose was taken (or missed). Who
    recorded it is taken from the signed-in caller, not from the request."""
    ensure_can_act(p)
    try:
        event = await repo.record_medication_event(p, person_id, body.model_dump())
    except repo.DoseConflict:
        raise HTTPException(
            status_code=409,
            detail="This dose is already recorded differently. It is not overwritten. "
                   "To correct it, send the change again with a correction_reason; the old record is kept.")
    if event is None:
        raise _not_found("Medication not found for this person.")
    return event


@router.get("/people/{person_id}/medication-corrections", dependencies=[Depends(person_guard)])
async def list_medication_corrections(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """Every change made to a dose already recorded: what it was, what it became, who changed it and why."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        rows = await repo.list_medication_corrections(conn, person_id)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="medication",
                                  detail={"view": "corrections", "rows": len(rows)})
    return {"corrections": rows, "count": len(rows)}


# ── Provider status callbacks ────────────────────────────────────────────────

#: Fields Twilio sends on a status callback; anything else is dropped before
#: the signature is checked against what was actually received.
_TWILIO_FIELD_LIMIT = 64


@router.post("/providers/twilio/status/{tenant_id}/{workspace_id}/{attempt_id}", status_code=204)
async def twilio_status(tenant_id: uuid.UUID, workspace_id: uuid.UUID, attempt_id: uuid.UUID, request: Request,
                        t: str = Query("", max_length=80),
                        x_twilio_signature: Optional[str] = Header(default=None, alias="X-Twilio-Signature")):
    """How far an SMS or a call got, from Twilio. Refused with nothing written
    unless BOTH our token in the URL and Twilio's signature over the full URL
    and the form verify. States only move forward, so a repeat or a late
    callback changes nothing. The message's words are never logged."""
    import os

    from fastapi import Response

    from . import delivery
    from .checkin_cycle import job_principal
    form = await request.form()
    if len(form) > _TWILIO_FIELD_LIMIT:
        raise HTTPException(status_code=400, detail="Too many fields.")
    params = {k: str(v)[:500] for k, v in form.items()}
    url = delivery.status_callback_url(tenant_id, workspace_id, attempt_id)
    if url is None or not delivery.verify_token(tenant_id, workspace_id, attempt_id, t) or not delivery.verify_twilio(
            url, params, x_twilio_signature or "", (os.getenv("IRA_CARE_TWILIO_AUTH_TOKEN") or "").strip()):
        raise HTTPException(status_code=403, detail="Signature not valid.")
    status = (params.get("MessageStatus") or params.get("CallStatus") or "").strip().lower()
    sid = (params.get("MessageSid") or params.get("CallSid") or "").strip()[:200]
    outcome = delivery.TWILIO_STATUS.get(status)
    if outcome is None:
        logger.info("care twilio callback: status %r not used (attempt %s)", status[:20], attempt_id)
        return Response(status_code=204)
    principal = job_principal(tenant_id, workspace_id)
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow("SELECT id, channel FROM care_alert_attempts WHERE id = $1", attempt_id)
        known = (await delivery.current_states(conn, [attempt_id])).get(attempt_id) if row else None
        if row is None or row["channel"] not in ("sms", "call") or (known["provider_ref"] and sid and known["provider_ref"] != sid):
            logger.warning("care twilio callback: no matching attempt %s", attempt_id)
            return Response(status_code=204)
        await delivery.record_state(conn, attempt_id, outcome, source="callback", provider_status=status,
                                    provider_ref=sid)
    return Response(status_code=204)


@router.post("/providers/arc/status/{tenant_id}/{workspace_id}/{alert_id}")
async def arc_status(tenant_id: uuid.UUID, workspace_id: uuid.UUID, alert_id: uuid.UUID, request: Request,
                     t: str = Query("", max_length=80),
                     x_ira_timestamp: Optional[str] = Header(default=None, alias="X-IRA-Timestamp"),
                     x_ira_signature: Optional[str] = Header(default=None, alias="X-IRA-Signature")):
    """How far a monitoring centre got with an alarm. Refused with nothing written
    unless BOTH our token in the URL and the centre's signature over the timestamp
    and body verify, and the timestamp is recent. It moves the state of this alert's
    monitoring-centre attempt forward only: never acknowledges the alert itself,
    which only a person in the circle or the centre's operator through the
    dashboard does."""
    import json
    import os

    from fastapi import Response

    from . import delivery, providers
    from .checkin_cycle import job_principal
    body = await request.body()
    if len(body) > _ARC_BODY_LIMIT:
        raise HTTPException(status_code=400, detail="Too large.")
    secret = (os.getenv("IRA_CARE_ARC_SECRET") or "").strip()
    if not delivery.verify_token(tenant_id, workspace_id, alert_id, t) or not providers.verify_arc(
            secret, x_ira_timestamp or "", body, x_ira_signature or ""):
        raise HTTPException(status_code=403, detail="Signature not valid.")
    try:
        payload = json.loads(body or b"{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="Not JSON.")
    status = str(payload.get("status", "")).strip().lower()[:40]
    outcome = delivery.ARC_STATUS.get(status)
    if outcome is None:
        return Response(status_code=204)
    principal = job_principal(tenant_id, workspace_id)
    async with workspace_connection(principal) as conn:
        # Every hand-over of this alert is the same alarm (one idempotency key), so the
        # centre's word about the alarm is recorded on each of them.
        attempt_ids = [r["id"] for r in await conn.fetch(
            "SELECT id FROM care_alert_attempts WHERE alert_id = $1 AND channel = 'monitoring_centre' "
            "AND outcome <> 'skipped'", alert_id)]
        if not attempt_ids:
            logger.warning("care monitoring centre callback: no attempt for alert %s", alert_id)
            return Response(status_code=204)
        for attempt_id in attempt_ids:
            await delivery.record_state(conn, attempt_id, outcome, source="callback", provider_status=status,
                                        provider_ref=str(payload.get("alarm_id", ""))[:200])
    return Response(status_code=204)


_ARC_BODY_LIMIT = 4096


# ── Transcripts and consents ─────────────────────────────────────────────────

@router.post("/people/{person_id}/talk", dependencies=[Depends(person_guard)])
async def person_talk(person_id: uuid.UUID, body: schemas.Talk, p: Principal = Depends(require_care_principal)):
    """Talk to IRA from the person's own phone (the family app, signed in as a
    member). The same stream as the watch; a call action shows the contact and
    the phone dials as the person's own action."""
    from fastapi.responses import StreamingResponse
    from . import talk
    ensure_can_act(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        # Only the person themself may talk AS the person: an active member of
        # THIS person's circle whose relationship is 'self'. A family member, a
        # carer, a workspace admin or another wearer would otherwise put words in
        # the person's mouth: transcripts, memory, reminders and alerts. Checked
        # before the stream starts, so a refusal writes nothing.
        if not await repo.is_wearer(conn, person_id, p.user_id):
            raise HTTPException(status_code=403,
                                detail="Only the person themself can talk to IRA as this person.")
    return StreamingResponse(talk.ndjson(talk.exchange(p, person_id, body.text, source="phone")),
                             media_type="application/x-ndjson")


@router.get("/people/{person_id}/memory", dependencies=[Depends(person_guard)])
async def person_memory(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """What IRA remembers: the rolling summaries of the last week. Summaries,
    never the person's words; still health-adjacent, so the read is logged.
    may_change says whether this caller may change or clear a day, so the dashboard
    offers those only where the server would not refuse them."""
    from . import talk
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        await audit.record_access(conn, p, person_id=person_id, resource_kind="checkins", detail={"memory": True})
        role = await _editor_role(conn, p, person_id)
    return {"memory": await talk.memory_for(p, person_id), "may_change": authz.can_act(p) and role in MEMORY_EDITOR_ROLES}


@router.get("/people/{person_id}/transcripts", dependencies=[Depends(person_guard)])
async def get_transcripts(person_id: uuid.UUID, limit: int = Query(100, ge=1, le=1000),
                          review: bool = Query(False, description="Only IRA's replies that carry a reason to look again: "
                                               "a sentence the guard refused, a refused promise, an urgent reading by the "
                                               "emergency judge, or unclear speech that was asked about (D-160)."),
                          p: Principal = Depends(require_care_principal)):
    """What the person said, and why IRA answered as it did. Only with a recorded
    consent that covers the caller's role in the care circle; refused otherwise,
    and every read is logged."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        role = await repo.circle_role_of(conn, person_id, p.user_id)
        if role is None and p.is_owner:
            role = "carer"
        consents = await repo.fetch_consents(conn, person_id)
        if not consent.may_read_transcripts(role, consents):
            raise HTTPException(
                status_code=403,
                detail="Transcripts are private. They can be read only with the person's "
                       "recorded consent for your role in their care circle.")
        rows = await repo.fetch_transcripts(conn, person_id, limit=limit, review=review)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="transcript",
                                  detail={"rows": len(rows), "circle_role": role, "review": review})
    return {"transcripts": rows, "count": len(rows), "review": review}


@router.get("/people/{person_id}/consents", dependencies=[Depends(person_guard)])
async def list_consents(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        rows = await repo.fetch_consents(conn, person_id)
    effective = consent.effective_consents(rows)
    return {
        "consents": rows,
        "effective": {k: (bool(v["granted"]) and v["revoked_at"] is None) for k, v in effective.items()},
        "retention_months": consent.retention_months(rows),
    }


@router.post("/people/{person_id}/consents", status_code=201, dependencies=[Depends(person_guard)])
async def record_consent(person_id: uuid.UUID, body: schemas.ConsentRecord,
                         p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    row = await repo.record_consent(p, person_id, body.model_dump())
    if row is None:
        raise _not_found("Person not found.")
    return row


@router.post("/consents/{consent_id}/revoke", dependencies=[Depends(_RESOURCE_GUARDS["consent_id"])])
async def revoke_consent(consent_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    row = await repo.revoke_consent(p, consent_id)
    if row is None:
        raise _not_found("Consent not found or already revoked.")
    return row


# ── Access log ───────────────────────────────────────────────────────────────

@router.get("/people/{person_id}/access-summary", dependencies=[Depends(person_guard)])
async def get_access_summary(person_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    """Who can see this person, in plain words, for a representative to show them (R33, D-157): the
    circle with roles and access state, the staff roles that see the whole workspace, and the
    monitoring consent. Any reader of the person; the look is written to the access log."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        summary = await repo.access_summary(conn, person_id)
        if summary is None:
            raise _not_found("Person not found.")
        await audit.record_access(conn, p, person_id=person_id, resource_kind="person",
                                  detail={"view": "access_summary"})
    return summary


@router.get("/people/{person_id}/access-log", dependencies=[Depends(person_guard)])
async def get_access_log(person_id: uuid.UUID, limit: int = Query(200, ge=1, le=5000),
                         p: Principal = Depends(require_care_principal)):
    ensure_can_manage(p)
    rows = await repo.fetch_access_log(p, person_id, limit=limit)
    if rows is None:
        raise _not_found("Person not found.")
    return {"entries": rows, "count": len(rows)}


# ── Reports and history ──────────────────────────────────────────────────────

@router.get("/people/{person_id}/reports", dependencies=[Depends(person_guard)])
async def list_reports(person_id: uuid.UUID, kind: Optional[str] = Query(None), limit: int = Query(30, ge=1, le=200),
                       p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    if kind is not None and kind not in (reports.DAILY, reports.WEEKLY):
        raise HTTPException(status_code=422, detail=f"kind must be {reports.DAILY} or {reports.WEEKLY}")
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        rows = await reports.list_reports(conn, person_id, kind=kind, limit=limit)
        await audit.record_access(conn, p, person_id=person_id, resource_kind="report", detail={"rows": len(rows), "kind": kind})
    return {"reports": rows, "count": len(rows)}


@router.post("/people/{person_id}/reports/generate", status_code=201, dependencies=[Depends(person_guard)])
async def generate_report(person_id: uuid.UUID, body: schemas.GenerateReport, p: Principal = Depends(require_care_principal)):
    """Generate (or fetch, if it exists) the report for a day or the week containing it."""
    ensure_can_act(p)
    async with workspace_connection(p) as conn:
        person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", person_id)
        if person is None:
            raise _not_found("Person not found.")
        row = await reports.generate(conn, dict(person), body.kind, body.date)
        if row is None:
            start = body.date if body.kind == reports.DAILY else body.date - dt.timedelta(days=body.date.weekday())
            row = (await conn.fetchrow("SELECT * FROM care_reports WHERE person_id = $1 AND kind = $2 AND period_start = $3",
                                       person_id, body.kind, start))
            row = reports._public(row) if row else None
        await audit.record_access(conn, p, person_id=person_id, resource_kind="report", resource_id=row["id"] if row else None,
                                  action="view", detail={"generated": True, "kind": body.kind})
    return row


@router.get("/reports/{report_id}", dependencies=[Depends(_RESOURCE_GUARDS["report_id"])])
async def get_report(report_id: uuid.UUID, p: Principal = Depends(require_care_principal)):
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        row = await reports.get_report(conn, report_id)
        if row is None:
            raise _not_found("Report not found.")
        await audit.record_access(conn, p, person_id=row["person_id"], resource_kind="report", resource_id=report_id)
    return row


@router.get("/people/{person_id}/history/search", dependencies=[Depends(person_guard)])
async def search_history(person_id: uuid.UUID, q: str = Query(..., min_length=1, max_length=200),
                         since: Optional[dt.datetime] = Query(None), until: Optional[dt.datetime] = Query(None),
                         limit: int = Query(50, ge=1, le=500), p: Principal = Depends(require_care_principal)):
    """One search across check-in summaries, alerts and (under consent) transcripts. Audited."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            raise _not_found("Person not found.")
        return await history.search(conn, p, person_id, q, since=since, until=until, limit=limit)


# ── Operations ───────────────────────────────────────────────────────────────

@router.get("/overview")
async def overview(p: Principal = Depends(require_care_principal)):
    """The live overview for the care team: who needs attention, visits due or
    overdue, alerts awaiting a response, stale watches (care/overview.py)."""
    ensure_can_read(p)
    from . import overview as ov
    async with workspace_connection(p) as conn:
        return await ov.build(conn, visible=await authz.visible_people(conn, p))


@router.get("/ops/status")
async def ops_status(p: Principal = Depends(require_care_principal)):
    """Whether the care jobs are alive. The dashboard shows "monitoring paused" when not."""
    ensure_can_read(p)
    async with workspace_connection(p) as conn:
        return await ops.status(conn)
