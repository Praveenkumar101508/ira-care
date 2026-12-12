"""Every look at health data or a transcript is written down.

`care_access_log` is append-only (migration 099). Rows name the actor, the
person, what kind of thing was read and how, and never the content itself.
"""
from __future__ import annotations

import json
import uuid
from typing import Optional

from core.identity.principal import Principal

RESOURCE_KINDS = frozenset({
    "vitals", "transcript", "checkins", "alerts", "medication", "report", "person", "consent", "access_notes",
    "care_plan",
})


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
