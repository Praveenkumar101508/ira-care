"""Every look at health data or a transcript is written down, and so is every manager's write.

`care_access_log` is append-only (migration 099). Rows name the actor, the
person, what kind of thing was read or changed and how, and never the content itself.

Since migration 132 (safety audit R39, D-159) the log is tamper-evident: a BEFORE INSERT
trigger links each row to the one before it in the same tenant and workspace with
`chain_seq`, `prev_hash` and `row_hash = sha256(prev_hash | the row's fields)`. A row
changed, removed or inserted out of order by anyone, including the database roles the
append-only trigger lets through and a restored backup, no longer matches the row after it.
`verify_chain` recomputes the chain in Python from the stored fields (the database renders
`detail` and `at` the way the trigger saw them; nothing else is trusted), and the daily job
`care_access_log_verify` records the answer in `job_runs`, which the operations status shows
and pages on.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Optional

from core.identity.principal import Principal

logger = logging.getLogger("ira.care.audit")

RESOURCE_KINDS = frozenset({
    "vitals", "transcript", "checkins", "alerts", "medication", "report", "person", "consent", "access_notes",
    "care_plan",
    # 132: a manager's writes are logged like reads.
    "settings", "circle", "device", "routine", "staff",
})

VERIFY_JOB = "care_access_log_verify"


async def record_access(
    conn,
    principal: Principal,
    *,
    person_id: Optional[uuid.UUID],
    resource_kind: str,
    resource_id: Optional[uuid.UUID] = None,
    action: str = "view",
    detail: Optional[dict] = None,
) -> uuid.UUID:
    if resource_kind not in RESOURCE_KINDS:
        raise ValueError(f"unknown resource kind {resource_kind!r}")
    label = principal.workspace_role or ("owner" if principal.is_owner else "")
    return await conn.fetchval(
        """
        INSERT INTO care_access_log
            (actor_user_id, actor_label, person_id, resource_kind, resource_id, action, detail)
        VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb)
        RETURNING id
        """,
        principal.user_id, label[:80], person_id, resource_kind, resource_id, action,
        json.dumps(detail or {}),
    )


async def record_refused(conn, principal: Principal, *, person_id: uuid.UUID, resource_kind: str,
                         resource_id: Optional[uuid.UUID], method: str, route: str) -> uuid.UUID:
    """A look at a person this account may not see, written down before it is refused (R35, D-166):
    who asked, which person, which kind of thing, which route. The row is the person's circle's to
    read like any other; the asking account is answered "not found" and learns nothing from it."""
    kind = resource_kind if resource_kind in RESOURCE_KINDS else "person"
    return await record_access(conn, principal, person_id=person_id, resource_kind=kind, resource_id=resource_id,
                               action="refused", detail={"event": "refused", "method": method, "route": route})
def _uuid(value) -> Optional[uuid.UUID]:
    if value is None or isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


async def record_write(principal: Principal, *, person_id, resource_kind: str, resource_id=None,
                       detail: Optional[dict] = None) -> uuid.UUID:
    """A manager's write (settings, circle, medication, routine, staff), on its own connection.
    `detail` names the change and the fields, never a value: a medication's name is health data
    and a member's name is personal data; both stay out of the log."""
    from core.identity.db_context import workspace_connection

    async with workspace_connection(principal) as conn:
        return await record_access(conn, principal, person_id=_uuid(person_id), resource_kind=resource_kind,
                                   resource_id=_uuid(resource_id), action="write", detail=detail)


# ── The hash chain (132) ─────────────────────────────────────────────────────

#: The columns, in the order the trigger's `care_access_log_hash_input` concatenates them. The
#: database renders `detail` (jsonb text) and `at` (UTC, microseconds) so the bytes are the ones
#: the trigger hashed; everything else is a UUID or a short string.
CHAIN_QUERY = """
    SELECT id, tenant_id, workspace_id, actor_user_id, actor_label, person_id, resource_kind, resource_id,
           action, detail::text AS detail_text,
           to_char(at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') AS at_text,
           chain_seq, prev_hash, row_hash
      FROM care_access_log
     WHERE chain_seq IS NOT NULL
     ORDER BY chain_seq
"""


def hash_input(prev_hash: str, row: dict) -> str:
    """The exact text the trigger hashes for `row` (see migration 132)."""
    def _s(v) -> str:
        return "" if v is None else str(v)
    return "|".join([
        prev_hash or "", _s(row["id"]), _s(row["tenant_id"]), _s(row["workspace_id"]), _s(row["actor_user_id"]),
        row["actor_label"], _s(row["person_id"]), row["resource_kind"], _s(row["resource_id"]), row["action"],
        row["detail_text"], row["at_text"],
    ])


def row_hash(prev_hash: str, row: dict) -> str:
    return hashlib.sha256(hash_input(prev_hash, row).encode("utf-8")).hexdigest()


@dataclass
class ChainReport:
    ok: bool = True
    checked: int = 0
    before_chain: int = 0
    problems: list[str] = field(default_factory=list)

    def public(self) -> dict:
        return {"ok": self.ok, "checked": self.checked, "before_chain": self.before_chain,
                "problems": self.problems[:10]}


async def verify_chain(conn) -> ChainReport:
    """Recompute the chain of the connection's workspace (row-level security scopes the rows).
    Every linked row must carry the sequence number after the previous one, the previous row's
    hash, and a hash equal to sha256 of its own fields. A problem names the sequence number and
    what is wrong, never a row's content."""
    out = ChainReport()
    out.before_chain = await conn.fetchval("SELECT count(*) FROM care_access_log WHERE chain_seq IS NULL")
    prev_seq, prev_hash = 0, ""
    for r in await conn.fetch(CHAIN_QUERY):
        row = dict(r)
        seq = row["chain_seq"]
        if seq != prev_seq + 1:
            out.problems.append(f"row {seq}: expected sequence {prev_seq + 1} (a row is missing or added)")
        if (row["prev_hash"] or "") != prev_hash:
            out.problems.append(f"row {seq}: does not point at the row before it")
        if row_hash(row["prev_hash"] or "", row) != row["row_hash"]:
            out.problems.append(f"row {seq}: its contents no longer match its hash (changed after writing)")
        out.checked += 1
        prev_seq, prev_hash = seq, row["row_hash"]
    out.ok = not out.problems
    return out


async def verify_all_once(now: Optional[dt.datetime] = None) -> dict:
    """The daily job: every active workspace's chain, one `job_runs` row with the answer
    (`ok`, how many chains, which failed). A workspace that cannot be read counts as failed."""
    from core.identity.db_context import scheduler_connection
    from utils.db import get_pool

    from . import ops
    from .checkin_cycle import job_principal

    now = now or dt.datetime.now(dt.timezone.utc)
    summary = {"ok": True, "chains": 0, "checked": 0, "before_chain": 0, "failed": [], "at": now.isoformat()}
    async with get_pool().acquire() as conn:
        tenant_ids = [r["id"] for r in await conn.fetch("SELECT id FROM tenants WHERE status = 'active' ORDER BY id")]
    for tenant_id in tenant_ids:
        try:
            async with scheduler_connection(tenant_id) as conn:
                workspaces = [r["id"] for r in await conn.fetch(
                    "SELECT id FROM workspaces WHERE tenant_id = $1 AND status = 'active'", tenant_id)]
        except Exception:  # noqa: BLE001
            logger.exception("access log verify: tenant pass failed")
            summary["ok"] = False
            summary["failed"].append({"tenant_id": str(tenant_id), "problems": ["workspaces could not be listed"]})
            continue
        for ws in workspaces:
            summary["chains"] += 1
            try:
                from core.identity.db_context import workspace_connection
                async with workspace_connection(job_principal(tenant_id, ws)) as conn:
                    report = await verify_chain(conn)
            except Exception as exc:  # noqa: BLE001
                logger.exception("access log verify: workspace pass failed")
                report = ChainReport(ok=False, problems=[f"could not be verified: {type(exc).__name__}"])
            summary["checked"] += report.checked
            summary["before_chain"] += report.before_chain
            if not report.ok:
                summary["ok"] = False
                summary["failed"].append({"workspace_id": str(ws), "problems": report.problems[:10]})
    async with get_pool().acquire() as conn:
        await ops.heartbeat(conn, VERIFY_JOB, summary)
    return summary
