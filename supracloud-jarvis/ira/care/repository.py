"""Reads and writes for the care tables.

Every function takes the caller's verified `Principal` and opens
`workspace_connection(principal)`, so the connection carries the tenant and
workspace that row-level security checks. No query here names a tenant or a
workspace in a WHERE clause: the boundary is the connection's, not the SQL's.

Functions that READ health data or transcripts take the connection from the
route instead, so the route can write the access-log row in the same
transaction as the read.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import uuid
from dataclasses import replace
from typing import Any, Mapping, Optional

from core.identity.background import background_principal
from core.identity.db_context import workspace_connection
from core.identity.principal import Principal

from . import audit as _audit, consent as _consent, devices as _devices, sample_data

logger = logging.getLogger("ira.care")


def _d(row) -> Optional[dict]:
    return dict(row) if row is not None else None


def _alert(row) -> Optional[dict]:
    """An alert row with its JSON details decoded (asyncpg hands jsonb back as text)."""
    d = _d(row)
    if d is not None and isinstance(d.get("details"), str):
        try:
            d["details"] = json.loads(d["details"])
        except ValueError:
            d["details"] = {}
    return d


def _ds(rows) -> list[dict]:
    return [dict(r) for r in rows]


def _mark_sample(alerts: list, sample_people: set) -> list:
    """`sample` on every alert of a sample-only person (care/sample_data.py): shown with a label, never
    as someone in danger."""
    for a in alerts:
        a["sample"] = a.get("person_id") in sample_people
    return alerts


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# ── People ───────────────────────────────────────────────────────────────────

#: Columns never returned to a client: the sealed access notes.
_SEALED_COLUMNS = ("access_notes_ciphertext", "access_notes_nonce", "access_notes_wrapped_dek",
                   "access_notes_wrap_nonce", "access_notes_kek_id", "access_notes_key_version")


def _person(row) -> Optional[dict]:
    """A person row for a client: the sealed notes are replaced by a flag."""
    d = _d(row)
    if d is None:
        return None
    d["has_access_notes"] = d.get("access_notes_ciphertext") is not None
    for c in _SEALED_COLUMNS:
        d.pop(c, None)
    return d


async def create_person(principal: Principal, body: dict) -> dict:
    from . import accessnotes
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO care_people
                (display_name, preferred_name, date_of_birth, timezone, language, notes, created_by,
                 home_address, home_latitude, home_longitude, home_radius_m, emergency_summary, room)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
            RETURNING *
            """,
            body["display_name"], body.get("preferred_name", ""), body.get("date_of_birth"),
            body.get("timezone", "Europe/London"), body.get("language", "en"),
            body.get("notes", ""), principal.user_id,
            body.get("home_address") or "", body.get("home_latitude"), body.get("home_longitude"),
            body.get("home_radius_m") or 150, body.get("emergency_summary") or "", (body.get("room") or "").strip(),
        )
        if body.get("access_notes"):
            cols = accessnotes.seal(body["access_notes"], tenant_id=principal.tenant_id, person_id=row["id"])
            sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(accessnotes.COLUMNS))
            row = await conn.fetchrow(f"UPDATE care_people SET {sets} WHERE id = $1 RETURNING *",
                                      row["id"], *[cols[c] for c in accessnotes.COLUMNS])
        # Settings exist from the first moment, at the documented defaults, so a
        # person is never monitored against settings that do not exist.
        await conn.execute(
            "INSERT INTO care_safety_settings (person_id, set_by) VALUES ($1, $2)",
            row["id"], principal.user_id,
        )
        return _person(row)


async def list_people(principal: Principal, *, include_archived: bool = False) -> list[dict]:
    async with workspace_connection(principal) as conn:
        if include_archived:
            rows = await conn.fetch("SELECT * FROM care_people ORDER BY display_name")
        else:
            rows = await conn.fetch(
                "SELECT * FROM care_people WHERE status <> 'archived' ORDER BY display_name")
        return [_person(r) for r in rows]


async def get_person(principal: Principal, person_id: uuid.UUID) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        return _person(await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", person_id))


_PERSON_FIELDS = ("display_name", "preferred_name", "date_of_birth", "timezone",
                  "language", "notes", "status", "home_address", "home_latitude", "home_longitude",
                  "home_radius_m", "emergency_summary", "room", "paused_reason", "paused_until")


async def update_person(principal: Principal, person_id: uuid.UUID, changes: dict) -> Optional[dict]:
    """Change what the body names. `status` 'paused' (R29, D-161) also records who paused the
    person and when, with the reason and the end time the body gave; 'active' clears all four,
    whether set by hand or by the pass that resumes check-ins at `paused_until`."""
    changes = dict(changes)
    if changes.get("status") == "active":
        changes.update(paused_reason="", paused_until=None)
    elif changes.get("status") == "paused":
        # A new pause starts clean: no end time unless this body gives one, no reason unless it says.
        changes.setdefault("paused_until", None)
        changes.setdefault("paused_reason", "")
        if changes["paused_reason"] is None:
            changes["paused_reason"] = ""
    sets, args = [], []
    for field in _PERSON_FIELDS:
        if field in changes and (changes[field] is not None or field == "paused_until" and "paused_until" in changes):
            args.append(changes[field])
            sets.append(f"{field} = ${len(args)}")
    if changes.get("status") == "paused":
        args.append((await _display_name(principal))[:80])
        sets.append(f"paused_by = ${len(args)}")
        sets.append("paused_at = NOW()")
    elif changes.get("status") == "active":
        sets.append("paused_by = ''")
        sets.append("paused_at = NULL")
    notes = changes.get("access_notes")
    if notes is not None:
        from . import accessnotes
        cols = accessnotes.seal(notes, tenant_id=principal.tenant_id, person_id=person_id)
        for col in accessnotes.COLUMNS:
            args.append(cols[col])
            sets.append(f"{col} = ${len(args)}")
    if not sets:
        return await get_person(principal, person_id)
    args.append(person_id)
    async with workspace_connection(principal) as conn:
        if changes.get("status") == "active":
            # Setting a paused or archived person back to active starts the watch again (check-ins and
            # the monitoring pass run for active people only), so it needs the same consent as pairing.
            current = await conn.fetchval("SELECT status FROM care_people WHERE id = $1", person_id)
            if current is None:
                return None
            if current != "active" and not await monitoring_consent_current(conn, person_id):
                raise _consent.ActivationRefused(
                    _consent.NO_MONITORING_CONSENT + " Record it before setting them back to active.")
        return _person(await conn.fetchrow(
            f"UPDATE care_people SET {', '.join(sets)}, updated_at = NOW() "
            f"WHERE id = ${len(args)} RETURNING *", *args))


async def _display_name(principal: Principal) -> str:
    """The caller's name for "paused by {who}": the account's display name, else its email, else "a manager"."""
    try:
        from utils.db import get_pool
        async with get_pool().acquire() as conn:
            row = await conn.fetchrow("SELECT display_name, email FROM users WHERE id = $1", principal.user_id)
    except Exception:  # noqa: BLE001 - the name is a courtesy; the pause must still be recorded
        row = None
    if row and (row["display_name"] or "").strip():
        return row["display_name"].strip()
    if row and (row["email"] or "").strip():
        return row["email"].strip()
    return "a manager"


async def resume_due(conn, now: dt.datetime) -> int:
    """Check-ins resume by themselves at `paused_until` (R29, D-161): every person paused until a
    time that has passed is active again, with the pause record cleared. Called at the start of
    the check-in and monitoring passes for a workspace. Returns how many were resumed.

    Resuming starts the watch again, so it needs the same consent as pairing (D-157): a person
    whose monitoring consent was withdrawn during the pause stays paused, with the pause record
    standing, until a current consent is recorded; the pass then resumes them. Setting them
    active by hand is refused for the same reason (`update_person`)."""
    rows = await conn.fetch(
        f"""
        UPDATE care_people SET status = 'active', paused_reason = '', paused_until = NULL, paused_by = '',
               paused_at = NULL, updated_at = NOW()
         WHERE status = 'paused' AND paused_until IS NOT NULL AND paused_until <= $1
           AND {_monitoring_consent_sql('care_people.id')}
        RETURNING id""", now)
    if rows:
        logger.info("care: check-ins resumed for %d person(s) at the end of their pause", len(rows))
    return len(rows)


async def open_access_notes(principal: Principal, alert_id: uuid.UUID) -> Optional[dict]:
    """The access notes behind an alert, for a tier 1 or 2 recipient while it is
    open; None when the alert does not exist; {"allowed": False} when the
    caller may not see them. Every successful opening is written to the access
    log with the alert it was for."""
    from . import accessnotes, audit, authz
    async with workspace_connection(principal) as conn:
        alert = await conn.fetchrow("SELECT id, person_id, status FROM care_alerts WHERE id = $1", alert_id)
        if alert is None:
            return None
        circle = _ds(await conn.fetch(
            "SELECT user_id, tier, active FROM care_circle_members WHERE person_id = $1", alert["person_id"]))
        if not accessnotes.can_view(alert["status"], viewer_user_id=principal.user_id, circle=circle,
                                   is_manager=authz.can_manage(principal)):
            return {"allowed": False, "alert_id": alert_id, "status": alert["status"]}
        person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", alert["person_id"])
        text = accessnotes.use_notes(dict(person), lambda t: t, tenant_id=principal.tenant_id)
        await audit.record_access(conn, principal, person_id=alert["person_id"], resource_kind="access_notes",
                                  resource_id=alert_id, action="view",
                                  detail={"alert_status": alert["status"], "characters": len(text)})
        return {"allowed": True, "alert_id": alert_id, "status": alert["status"], "access_notes": text,
                "emergency_summary": person["emergency_summary"], "home_address": person["home_address"]}


async def read_access_notes(principal: Principal, person_id: uuid.UUID) -> Optional[dict]:
    """The access notes (key safe, door, pets) on the person's profile, for a
    manager of the care organisation only, outside any alert. Every reading is
    written to the access log; None when the person does not exist."""
    from . import accessnotes, audit, authz
    async with workspace_connection(principal) as conn:
        person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", person_id)
        if person is None:
            return None
        if not authz.can_manage(principal):
            return {"allowed": False}
        text = accessnotes.use_notes(dict(person), lambda t: t, tenant_id=principal.tenant_id)
        await audit.record_access(conn, principal, person_id=person_id, resource_kind="access_notes",
                                  resource_id=person_id, action="view", detail={"from": "profile", "characters": len(text)})
        return {"allowed": True, "access_notes": text, "home_address": person["home_address"], "emergency_summary": person["emergency_summary"]}


async def erase_person(principal: Principal, person_id: uuid.UUID) -> bool:
    """Delete the person and, by cascade, everything recorded about them.

    The access log is the one thing that stays: it has no foreign key to the
    person, and it is the record that the data existed and who looked at it.
    """
    async with workspace_connection(principal) as conn:
        tag = await conn.execute("DELETE FROM care_people WHERE id = $1", person_id)
        return tag.endswith(" 1")


# ── Care circle ──────────────────────────────────────────────────────────────

async def add_member(principal: Principal, person_id: uuid.UUID, body: dict) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            return None
        row = await conn.fetchrow(
            """
            INSERT INTO care_circle_members
                (person_id, user_id, display_name, relationship, role, tier, priority,
                 phone, email, push_enabled, sms_enabled, call_enabled)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
            RETURNING *
            """,
            person_id, body.get("user_id"), body["display_name"], body.get("relationship", ""),
            body["role"], body.get("tier", 1), body.get("priority", 100), body.get("phone", ""),
            body.get("email", ""), body.get("push_enabled", True), body.get("sms_enabled", True),
            body.get("call_enabled", True),
        )
        return _member(dict(row))


def _member(row: Optional[dict]) -> Optional[dict]:
    """A circle member for a client: never the verification code's hash (care/contacts.py)."""
    from . import contacts
    return contacts.sanitise(row)


async def list_members(principal: Principal, person_id: uuid.UUID) -> list[dict]:
    async with workspace_connection(principal) as conn:
        return [_member(m) for m in _ds(await conn.fetch(
            "SELECT * FROM care_circle_members WHERE person_id = $1 "
            "ORDER BY active DESC, tier, priority, display_name", person_id))]


_MEMBER_FIELDS = ("display_name", "relationship", "role", "tier", "priority", "phone", "email",
                  "push_enabled", "sms_enabled", "call_enabled", "active")


async def update_member(principal: Principal, member_id: uuid.UUID, changes: dict) -> Optional[dict]:
    sets, args = [], []
    for field in _MEMBER_FIELDS:
        if field in changes and changes[field] is not None:
            args.append(changes[field])
            sets.append(f"{field} = ${len(args)}")
    async with workspace_connection(principal) as conn:
        if not sets:
            return _member(_d(await conn.fetchrow("SELECT * FROM care_circle_members WHERE id = $1", member_id)))
        args.append(member_id)
        was_active = await conn.fetchval("SELECT active FROM care_circle_members WHERE id = $1", member_id)
        row = _member(_d(await conn.fetchrow(
            f"UPDATE care_circle_members SET {', '.join(sets)}, updated_at = NOW() "
            f"WHERE id = ${len(args)} RETURNING *", *args)))
        if row is not None and (changes.get("active") is False or changes.get("push_enabled") is False):
            # A member who left the circle, or turned push off, is pushed to no more.
            from . import push as _push
            await _push.revoke_for_member(conn, member_id, "member left the circle" if changes.get("active") is False
                                          else "push turned off for this member")
        if row is not None and changes.get("active") is False and was_active:
            # Taking somebody's access away is written down like every read (131, D-157).
            await _audit.record_access(conn, principal, person_id=row["person_id"], resource_kind="person",
                                       resource_id=member_id, action="revoke",
                                       detail={"what": "circle_member_deactivated", "role": row["role"]})
        return row


async def remove_member(principal: Principal, member_id: uuid.UUID) -> bool:
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            "DELETE FROM care_circle_members WHERE id = $1 RETURNING person_id, role, active", member_id)
        if row is None:
            return False
        # Written down before the transaction commits, so a removal is never silent (131, D-157).
        await _audit.record_access(conn, principal, person_id=row["person_id"], resource_kind="person",
                                   resource_id=member_id, action="revoke",
                                   detail={"what": "circle_member_removed", "role": row["role"], "was_active": row["active"]})
        return True


async def circle_role_of(conn, person_id: uuid.UUID, user_id: uuid.UUID) -> Optional[str]:
    """The caller's role in this person's circle, or None if not a member."""
    return await conn.fetchval(
        "SELECT role FROM care_circle_members WHERE person_id = $1 AND user_id = $2 AND active "
        "ORDER BY tier, priority LIMIT 1", person_id, user_id)


async def is_wearer(conn, person_id: uuid.UUID, user_id: Optional[uuid.UUID]) -> bool:
    """True only for an ACTIVE member of this person's own circle whose
    relationship is 'self'. Never inferred from a workspace role or the app's
    wearer experience."""
    if user_id is None:
        return False
    return bool(await conn.fetchval(
        "SELECT 1 FROM care_circle_members WHERE person_id = $1 AND user_id = $2 AND active "
        "AND lower(btrim(relationship)) = 'self' LIMIT 1", person_id, user_id))


# ── Safety settings ──────────────────────────────────────────────────────────

async def get_settings(principal: Principal, person_id: uuid.UUID) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        return _d(await conn.fetchrow(
            "SELECT * FROM care_safety_settings WHERE person_id = $1", person_id))


_SETTINGS_FIELDS = (
    "quiet_start", "quiet_end", "checkin_min_minutes", "checkin_max_minutes", "repeat_after_s",
    "sensor_check_after_s", "heart_rate_min", "heart_rate_max", "no_movement_window_s",
    "movement_floor_steps", "off_wrist_alert_minutes", "battery_alert_percent",
    "sync_alert_minutes", "missed_checkins_before_escalation", "ack_wait_minutes",
    "ask_first_wait_s", "heart_rate_confirm_readings", "heart_rate_confirm_seconds",
    "night_off_wrist_minutes", "usual_wake_time", "wake_grace_minutes",
    "fall_detection_enabled", "fall_countdown_s", "fall_impact_g", "fall_still_seconds", "fall_still_threshold_g",
    "reading_upload_interval_s", "follow_up_minutes", "follow_up_grace_minutes", "visit_late_minutes",
    "hydration_every_minutes", "medication_missed_after_minutes",
    "offline_alert_minutes", "offline_alert_severity", "auto_resolve_offline", "battery_warn_percent",
    "battery_alert_severity", "connectivity_alert_minutes",
    "fall_follow_up_minutes", "inactivity_alert_minutes", "night_inactivity_alert_minutes",
    "ack_wait_tier2_minutes", "ack_wait_tier3_minutes", "test_alert_every_days",
    "help_confirm_s", "sos_test_every_days", "fallback_after_s",
)


async def put_settings(principal: Principal, person_id: uuid.UUID, body: dict) -> Optional[dict]:
    cols = list(_SETTINGS_FIELDS)
    values = [body.get(c) for c in cols]
    placeholders = ", ".join(f"${i + 3}" for i in range(len(cols)))
    assignments = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols)
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            return None
        return _d(await conn.fetchrow(
            f"""
            INSERT INTO care_safety_settings (person_id, set_by, {', '.join(cols)})
            VALUES ($1, $2, {placeholders})
            ON CONFLICT (person_id) DO UPDATE
               SET {assignments}, set_by = EXCLUDED.set_by, updated_at = NOW()
            RETURNING *
            """,
            person_id, principal.user_id, *values))


# ── Devices ──────────────────────────────────────────────────────────────────

#: SQL for "this person's latest `monitoring` consent is granted and not revoked" (131, D-157); the
#: person's id is the given placeholder. Used inside UPDATE ... WHERE too, so a pairing cannot slip
#: through between a check and a write.
def _monitoring_consent_sql(person_ref: str) -> str:
    return f"""EXISTS (
        SELECT 1 FROM care_consents c
         WHERE c.person_id = {person_ref} AND c.kind = 'monitoring' AND c.granted AND c.revoked_at IS NULL
           AND c.recorded_at = (SELECT max(c2.recorded_at) FROM care_consents c2
                                 WHERE c2.person_id = c.person_id AND c2.kind = 'monitoring'))"""


async def monitoring_consent_current(conn, person_id: uuid.UUID) -> bool:
    """Whether a current (granted, not revoked) `monitoring` consent is recorded for this person."""
    return bool(await conn.fetchval(f"SELECT {_monitoring_consent_sql('$1')}", person_id))


PERSON_ARCHIVED = "This person's record is archived, so a watch cannot be paired for them."


async def _require_activation_allowed(conn, person_id: uuid.UUID) -> None:
    """Raise `consent.ActivationRefused` unless a watch may be activated for this person: the record is
    not archived, and a current monitoring consent is on file. Called by every path that makes a
    watch able to monitor somebody, so no route can reach the tables another way."""
    status = await conn.fetchval("SELECT status FROM care_people WHERE id = $1", person_id)
    if status == "archived":
        raise _consent.ActivationRefused(PERSON_ARCHIVED)
    if not await monitoring_consent_current(conn, person_id):
        raise _consent.ActivationRefused(
            _consent.NO_MONITORING_CONSENT + " Record the person's (or their representative's) consent "
            "to being looked after by the watch before a watch is paired.")


async def create_device(principal: Principal, person_id: uuid.UUID, body: dict) -> Optional[dict]:
    """A pending device and its one-time pairing code (returned once, in clear).

    Refused (`consent.ActivationRefused`) without a current `monitoring` consent, or for an
    archived person: no code is made, so nothing can pair (R42, D-157)."""
    code = _devices.new_pairing_code(principal.tenant_id, principal.require_workspace())
    encoded = code.encode()
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            return None
        await _require_activation_allowed(conn, person_id)
        row = await conn.fetchrow(
            """
            INSERT INTO care_devices
                (person_id, platform, model, status, pairing_code_hash, pairing_expires_at,
                 expected_report_interval_s)
            VALUES ($1, $2, $3, 'pending', $4, $5, $6)
            RETURNING *
            """,
            person_id, body.get("platform", "wearos"), body.get("model", ""),
            _devices.digest(encoded), _now() + _devices.PAIRING_CODE_TTL,
            body.get("expected_report_interval_s", 300),
        )
    out = _public_device(dict(row))
    out["pairing_code"] = encoded
    return out


def _public_device(row: dict) -> dict:
    row.pop("pairing_code_hash", None)
    row.pop("token_hash", None)
    return row


async def list_devices(principal: Principal, person_id: uuid.UUID) -> list[dict]:
    async with workspace_connection(principal) as conn:
        rows = await conn.fetch(
            "SELECT * FROM care_devices WHERE person_id = $1 ORDER BY created_at DESC", person_id)
        return [_public_device(dict(r)) for r in rows]


async def revoke_device(principal: Principal, device_id: uuid.UUID) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            "UPDATE care_devices SET status = 'revoked', token_hash = NULL, pairing_code_hash = NULL "
            "WHERE id = $1 RETURNING *", device_id)
        return _public_device(dict(row)) if row else None


WATCH_UNPAIRED_SUMMARY = ("The watch was unpaired on the wrist, so IRA is not watching over this person "
                          "until a watch is paired again.")


async def unpair_by_wearer(principal: Principal, device: dict) -> Optional[dict]:
    """The person wearing the watch unpaired it, after the watch's warning.

    One transaction: the token stops working, and the care circle is told (a `notice` alert,
    sent once, like a switched-off sensor permission). Unpairing stops the monitoring, so it
    never happens in silence. None if the watch was no longer paired.
    """
    from .monitoring import NOTICE
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            "UPDATE care_devices SET status = 'revoked', token_hash = NULL, pairing_code_hash = NULL "
            "WHERE id = $1 AND status = 'paired' RETURNING id, person_id", device["id"])
        if row is None:
            return None
        alert = await open_alert(conn, row["person_id"], kind="watch_unpaired", severity=NOTICE,
                                 details={"summary": WATCH_UNPAIRED_SUMMARY, "device_id": str(row["id"]),
                                          "by": "wearer"})
        return {"unpaired": True, "device_id": str(row["id"]), "alert_id": str(alert["id"])}


def device_principal(tenant_id: uuid.UUID, workspace_id: uuid.UUID) -> Principal:
    """A principal for a watch: no roles, no scopes, bound to the credential's
    tenant and workspace. It can reach exactly the rows the watch's own family
    can, and nothing of anyone else's."""
    return replace(background_principal(tenant_id, job="care-device"), workspace_id=workspace_id)


async def pair_device(pairing_code: str, *, app_version: str = "") -> Optional[dict]:
    """Exchange a pairing code for a device token. None if the code is unknown,
    expired, already used or malformed. The token is returned once, in clear."""
    cred = _devices.parse(pairing_code)
    if cred is None or cred.kind != "pairing":
        return None
    principal = device_principal(cred.tenant_id, cred.workspace_id)
    token = _devices.new_device_token(cred.tenant_id, cred.workspace_id)
    encoded = token.encode()
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            f"""
            UPDATE care_devices
               SET status = 'paired', token_hash = $2, pairing_code_hash = NULL,
                   pairing_expires_at = NULL, paired_at = NOW(), last_seen_at = NOW(),
                   app_version = $3
             WHERE pairing_code_hash = $1 AND status = 'pending' AND pairing_expires_at > NOW()
               AND {_monitoring_consent_sql('care_devices.person_id')}
               AND EXISTS (SELECT 1 FROM care_people p WHERE p.id = care_devices.person_id AND p.status <> 'archived')
            RETURNING *
            """,
            _devices.digest(pairing_code), _devices.digest(encoded), app_version[:40])
        if row is None:
            # A good code whose person may no longer be monitored (consent withdrawn, or the record
            # archived, since the code was made) is refused for that reason, and stays pending.
            waiting = await conn.fetchval(
                "SELECT person_id FROM care_devices WHERE pairing_code_hash = $1 AND status = 'pending' "
                "AND pairing_expires_at > NOW()", _devices.digest(pairing_code))
            if waiting is not None:
                await _require_activation_allowed(conn, waiting)
    if row is None:
        return None
    out = _public_device(dict(row))
    out["device_token"] = encoded
    return out


async def authenticate_device(token: str) -> Optional[tuple[Principal, dict]]:
    """The device a token belongs to, inside the token's own scope, or None."""
    cred = _devices.parse(token)
    if cred is None or cred.kind != "token":
        return None
    principal = device_principal(cred.tenant_id, cred.workspace_id)
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            "UPDATE care_devices SET last_seen_at = NOW() "
            "WHERE token_hash = $1 AND status = 'paired' RETURNING *", _devices.digest(token))
    if row is None:
        return None
    return principal, _public_device(dict(row))


#: Where a reading came from (care_vitals.source). The watch route always records "watch";
#: "simulator" marks sample data (the demo seed), which every screen labels "Sample reading".
READING_SOURCES = ("watch", "phone", "manual", "simulator")


async def record_report(principal: Principal, device: dict, report: dict, *, source: str = "watch") -> dict:
    """Store a watch's readings and state. Re-sent readings are ignored, not
    duplicated (unique on device, kind, recorded_at). ``source`` is "watch" for
    anything a device sends; only the demo seed records "simulator" (sample data)."""
    if source not in READING_SOURCES:
        raise ValueError(f"unknown reading source {source!r}")
    from . import continuous
    # D-163 (R14): a heart-rate reading the sensor itself marked as poor signal must never reach the heart-rate
    # rule, which reads care_vitals back. care_vitals has no column for the quality yet (that needs a
    # migration, recorded as open in D-163), so a poor heart-rate reading is counted and not stored rather than
    # stored indistinguishably from a good one. The other kinds are stored whatever their quality says.
    readings = [r for r in (report.get("readings") or [])
                if not (r.get("kind") == "heart_rate" and continuous.poor_signal(r))]
    poor_signal = len(report.get("readings") or []) - len(readings)
    async with workspace_connection(principal) as conn:
        inserted = 0
        if readings:
            rows = await conn.fetch(
                """
                INSERT INTO care_vitals (person_id, device_id, kind, value, unit, recorded_at, source)
                SELECT $1, $2, r.kind, r.value, r.unit, r.recorded_at, $4
                  FROM jsonb_to_recordset($3::jsonb)
                       AS r(kind text, value double precision, unit text, recorded_at timestamptz)
                ON CONFLICT (device_id, kind, recorded_at) WHERE device_id IS NOT NULL DO NOTHING
                RETURNING id
                """,
                device["person_id"], device["id"],
                json.dumps([{
                    "kind": r["kind"], "value": r["value"], "unit": r.get("unit", ""),
                    "recorded_at": r["recorded_at"].isoformat(),
                } for r in readings]),
                source,
            )
            inserted = len(rows)
        await conn.execute(
            """
            UPDATE care_devices
               SET last_sync_at = NOW(), last_seen_at = NOW(),
                   battery_percent = COALESCE($2, battery_percent),
                   on_wrist = COALESCE($3, on_wrist),
                   background_sensor_permission = COALESCE($4, background_sensor_permission),
                   app_version = COALESCE($5, app_version),
                   outbox_pending = COALESCE($6, outbox_pending),
                   microphone_permission = COALESCE($7, microphone_permission),
                   talk_last_error = COALESCE($8, talk_last_error),
                   talk_last_error_at = CASE WHEN $8::text IS NULL THEN talk_last_error_at
                                             WHEN $8::text = '' THEN NULL ELSE COALESCE($9, NOW()) END,
                   charging = COALESCE($10, charging),
                   network = COALESCE($11, network),
                   sim_state = COALESCE($12, sim_state),
                   -- R17: when the watch first said it had no network or no SIM; cleared when it
                   -- says otherwise; untouched when this report says nothing about either.
                   connectivity_lost_at = CASE
                       WHEN $11::text IS NULL AND $12::text IS NULL THEN connectivity_lost_at
                       WHEN COALESCE($11, network) = 'none' OR COALESCE($12, sim_state) = 'absent'
                            THEN COALESCE(connectivity_lost_at, $13)
                       ELSE NULL END,
                   -- R1, watch side (138): the last crash and the battery saver; kept when unsaid.
                   last_crash_at = CASE WHEN $14::text IS NULL THEN last_crash_at ELSE COALESCE($15, NOW()) END,
                   last_crash_kind = COALESCE($14, last_crash_kind),
                   battery_optimisation_ignored = COALESCE($16, battery_optimisation_ignored)
             WHERE id = $1
            """,
            device["id"], report.get("battery_percent"), report.get("on_wrist"),
            report.get("background_sensor_permission"), report.get("app_version"),
            report.get("outbox_pending"), report.get("microphone_permission"),
            report.get("talk_last_error"), report.get("talk_last_error_at"),
            report.get("charging"), report.get("network"), report.get("sim_state"), report.get("now") or _now(),
            report.get("last_crash_kind"), report.get("last_crash_at"), report.get("battery_optimisation_ignored"))
        # R1: the watch is back. An open "IRA is offline" alert is told so on its record; a
        # person closes it, unless this person's settings say to resolve it automatically.
        await note_watch_back_online(conn, device["person_id"], report.get("now") or _now())
        # Every batch is checked as it arrives, day and night (care/continuous.py).
        asked = await evaluate_arrivals(conn, device["person_id"], now=report.get("now"))
    out = {"accepted": len(readings) + poor_signal, "stored": inserted}
    if poor_signal:
        out["poor_signal"] = poor_signal
    if asked is not None:
        out["safety_check"] = {"alert_id": str(asked["id"]), "kind": asked["kind"]}
    return out


async def note_watch_back_online(conn, person_id, now: dt.datetime) -> int:
    """Every open `watch_offline` alert for the person gets `details.back_online_at` and a
    "watch back online" note, once. With `auto_resolve_offline` set for the person the alert is
    resolved with the outcome written down; otherwise it stays for a person to close, so the
    outage is looked at rather than disappearing because it ended. Returns the rows touched."""
    auto = await conn.fetchval("SELECT auto_resolve_offline FROM care_safety_settings WHERE person_id = $1", person_id)
    note = json.dumps({"back_online_at": now.isoformat(), "note": "watch back online",
                       "auto_resolved": bool(auto)})
    if auto:
        rows = await conn.fetch(
            """
            UPDATE care_alerts SET details = details || $3::jsonb, status = 'resolved', resolved_at = $2,
                   next_action_at = NULL,
                   resolution = 'The watch reported again; resolved automatically (auto_resolve_offline is on for this person).'
             WHERE person_id = $1 AND kind = 'watch_offline' AND status IN ('open', 'escalating', 'acknowledged')
               AND NOT (details ? 'back_online_at') RETURNING id
            """, person_id, now, note)
    else:
        rows = await conn.fetch(
            """
            UPDATE care_alerts SET details = details || $2::jsonb
             WHERE person_id = $1 AND kind = 'watch_offline' AND status IN ('open', 'escalating', 'acknowledged')
               AND NOT (details ? 'back_online_at') RETURNING id
            """, person_id, note)
    return len(rows)


async def evaluate_arrivals(conn, person_id, *, now: Optional[dt.datetime] = None) -> Optional[dict]:
    """Run the arrival-time rules for one person on the readings just stored.
    Opens an `asking` alert (ask first) when a heart rate is confirmed outside
    the carer's range. Returns the alert opened, or None."""
    from . import askfirst, continuous
    from .monitoring import Observation
    now = now or _now()
    person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1 AND status = 'active'", person_id)
    settings = await conn.fetchrow("SELECT * FROM care_safety_settings WHERE person_id = $1", person_id)
    if person is None or settings is None:
        return None
    window = max(int(settings["heart_rate_confirm_seconds"]) * 3, 600)
    readings = [dict(r) for r in await conn.fetch(
        "SELECT kind, value, recorded_at FROM care_vitals WHERE person_id = $1 AND kind = 'heart_rate' "
        "AND recorded_at >= $2 ORDER BY recorded_at", person_id, now - dt.timedelta(seconds=window))]
    breach = continuous.confirmed_outside_range(readings, dict(settings))
    if breach is None:
        return None
    obs = Observation("heart_rate_outside_range", "sos", breach.summary,
                      {"values": list(breach.values), "range": [breach.low, breach.high],
                       "first_at": breach.first_at.isoformat(), "last_at": breach.last_at.isoformat()})
    return await askfirst.start(conn, dict(person), dict(settings), obs, now)


# ── Vitals ───────────────────────────────────────────────────────────────────

async def fetch_vitals(conn, person_id: uuid.UUID, *, kind: Optional[str], since: Optional[dt.datetime],
                       until: Optional[dt.datetime], limit: int) -> list[dict]:
    return _ds(await conn.fetch(
        """
        SELECT id, device_id, kind, value, unit, recorded_at, received_at, source
          FROM care_vitals
         WHERE person_id = $1
           AND ($2::text IS NULL OR kind = $2)
           AND ($3::timestamptz IS NULL OR recorded_at >= $3)
           AND ($4::timestamptz IS NULL OR recorded_at <= $4)
         ORDER BY recorded_at DESC
         LIMIT $5
        """, person_id, kind, since, until, limit))


async def latest_vitals(conn, person_id: uuid.UUID) -> list[dict]:
    return _ds(await conn.fetch(
        """
        SELECT DISTINCT ON (kind) kind, value, unit, recorded_at, received_at, source
          FROM care_vitals WHERE person_id = $1
         ORDER BY kind, recorded_at DESC
        """, person_id))


# ── Check-ins (read side; the engine that writes them is phase 3) ────────────

async def fetch_checkins(conn, person_id: uuid.UUID, *, limit: int, with_answers: bool) -> list[dict]:
    rows = await conn.fetch(
        "SELECT * FROM care_checkins WHERE person_id = $1 ORDER BY scheduled_at DESC LIMIT $2",
        person_id, limit)
    out = []
    for r in rows:
        d = dict(r)
        if not with_answers:
            d["answer_text"] = ""
        out.append(d)
    return out


# ── Alerts ───────────────────────────────────────────────────────────────────

async def open_alert(conn, person_id: uuid.UUID, *, kind: str, severity: str,
                     details: Optional[dict] = None, checkin_id: Optional[uuid.UUID] = None) -> dict:
    return _alert(await conn.fetchrow(
        """
        INSERT INTO care_alerts (person_id, checkin_id, kind, severity, status, details, next_action_at)
        VALUES ($1, $2, $3, $4, 'open', $5::jsonb, NOW())
        RETURNING *
        """, person_id, checkin_id, kind, severity, json.dumps(details or {})))


async def record_help_request(principal: Principal, device: dict, body: dict) -> dict:
    from . import askfirst, falls, location
    loc = location.from_body(body.get("location"))
    now = _now()
    async with workspace_connection(principal) as conn:
        # One fall SOS per person at a time, even with concurrent events (D-092).
        await falls.lock_person(conn, device["person_id"])
        # A fall countdown that ended, or Help during one, opens the fall alert itself.
        fall = await falls.confirmed(conn, device, body, now)
        if fall is not None:
            return fall
        promoted = await askfirst.promote_on_help(conn, device["person_id"], now)
        if promoted is not None:
            return await attach_location(conn, promoted["id"], loc) or _alert(promoted)
        if body.get("via") == "fall":
            # The watch could not reach us when its countdown started: the SOS still says what it was.
            alert = await open_alert(
                conn, device["person_id"], kind=falls.KIND, severity="sos",
                details={"via": "fall", "summary": falls.summary(None, None).replace(
                    " The person is being asked if they are OK.", " Nobody answered the watch's question."),
                         "outcome": "no_answer", "device_id": str(device["id"])})
        else:
            alert = await open_alert(
                conn, device["person_id"], kind="help_requested", severity="sos",
                details={"via": body.get("via", "button"), "note": body.get("note", ""),
                         "device_id": str(device["id"])})
        return await attach_location(conn, alert["id"], loc) or alert


#: How old an open SOS may be for a position that arrives after it to be attached.
LATE_LOCATION_WINDOW = dt.timedelta(minutes=30)


async def attach_late_location(principal: Principal, device: dict, body: dict) -> Optional[dict]:
    """A position the watch got only after its Help request went (a GPS fix can take a minute; Help is
    never held back for one). Attached to the person's newest open SOS alert from the last half hour
    that has no position yet; an alert that already has one keeps it. None when there is no such alert."""
    from . import location
    from .sos import SOS_KINDS
    loc = location.from_body(body)
    if loc is None:
        return None
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            """
            SELECT id FROM care_alerts
             WHERE person_id = $1 AND kind = ANY($2::text[]) AND severity = 'sos'
               AND status IN ('asking', 'open', 'escalating', 'acknowledged')
               AND location_latitude IS NULL AND opened_at > $3
             ORDER BY opened_at DESC LIMIT 1
            """, device["person_id"], list(SOS_KINDS), _now() - LATE_LOCATION_WINDOW)
        if row is None:
            return None
        return await attach_location(conn, row["id"], loc)


async def attach_location(conn, alert_id: uuid.UUID, loc) -> Optional[dict]:
    """Store the watch's one-off location on the alert and decide at-home from
    the person's home coordinates. None when there is no location to store."""
    from . import location
    if loc is None:
        return None
    person = await conn.fetchrow(
        "SELECT p.* FROM care_people p JOIN care_alerts a ON a.person_id = p.id WHERE a.id = $1", alert_id)
    home = location.at_home(loc, dict(person)) if person else None
    return _alert(await conn.fetchrow(
        """
        UPDATE care_alerts SET location_latitude = $2, location_longitude = $3, location_accuracy_m = $4,
               location_at = COALESCE($5, NOW()), at_home = $6
         WHERE id = $1 RETURNING *
        """, alert_id, loc.latitude, loc.longitude, loc.accuracy_m, loc.recorded_at, home))


async def list_alerts(principal: Principal, *, person_id: Optional[uuid.UUID], open_only: bool,
                      limit: int, only_people: Optional[set] = None) -> list[dict]:
    """`only_people`: limit to these people (care/authz.visible_people); None for everyone.

    Every unresolved alert carries its messages as they stand (`attempts`, each with the
    provider's word on delivery) and `my_delivery`: whether the alert reached one of the
    caller's own phones (safety audit R27, D-156). Resolved alerts are listed light; the
    detail route has their whole record."""
    async with workspace_connection(principal) as conn:
        rows = [_alert(r) for r in await conn.fetch(
            """
            SELECT * FROM care_alerts
             WHERE ($1::uuid IS NULL OR person_id = $1)
               AND (NOT $2 OR status IN ('open', 'escalating', 'acknowledged'))
               AND ($4::uuid[] IS NULL OR person_id = ANY($4::uuid[]))
             ORDER BY opened_at DESC LIMIT $3
            """, person_id, open_only, limit, list(only_people) if only_people is not None else None)]
        live = [a for a in rows if a["status"] in ("open", "escalating", "acknowledged")]
        if live:
            attempts = await attempts_as_they_stand(conn, [uuid.UUID(str(a["id"])) for a in live])
            mine = set()
            if principal.user_id is not None:
                mine = {r["id"] for r in await conn.fetch(
                    "SELECT id FROM care_circle_members WHERE user_id = $1 AND active AND person_id = ANY($2::uuid[])",
                    principal.user_id, [uuid.UUID(str(a["person_id"])) for a in live])}
            for a in live:
                a["attempts"] = attempts.get(uuid.UUID(str(a["id"])), [])
                a["my_delivery"] = my_delivery(a["attempts"], mine)
        return _mark_sample(rows, await sample_data.sample_only_people(conn))


async def attempts_as_they_stand(conn, alert_ids: list) -> dict:
    """{alert id: its messages}, each as it stands now: the furthest state its provider
    reported (care/delivery.py; `queued_as` keeps what was written when it was queued) and,
    for a push, delivery as the push service reported it from its tickets."""
    if not alert_ids:
        return {}
    from . import delivery as _delivery
    from . import push as _push
    attempts = _ds(await conn.fetch(
        "SELECT * FROM care_alert_attempts WHERE alert_id = ANY($1::uuid[]) ORDER BY attempted_at", alert_ids))
    states = await _delivery.current_states(conn, [uuid.UUID(str(a["id"])) for a in attempts])
    tickets = _ds(await conn.fetch(
        "SELECT attempt_id, status, detail, receipt_at FROM care_push_tickets WHERE alert_id = ANY($1::uuid[]) "
        "ORDER BY created_at", alert_ids))
    out: dict = {}
    for a in attempts:
        st = states.get(uuid.UUID(str(a["id"])))
        if st:
            a["queued_as"] = a["outcome"]
            a["outcome"], a["detail"] = st["outcome"], st["detail"]
            a["provider_ref"], a["provider_status"] = st["provider_ref"], st["provider_status"]
            a["status_at"] = st["status_at"].isoformat() if st["status_at"] else None
        if a["channel"] == "push":
            own = [t for t in tickets if t["attempt_id"] == a["id"]]
            a["delivery"] = _push.delivery_state(own)
            a["delivered_at"] = max((t["receipt_at"] for t in own if t["status"] == "delivered" and t["receipt_at"]), default=None)
        else:
            a["delivery"] = _delivery_words(a["outcome"])
            a["delivered_at"] = a.get("status_at") if a["outcome"] == "delivered" else None
        out.setdefault(uuid.UUID(str(a["alert_id"])), []).append(a)
    return out


#: One phrase per recorded state of a text, call or email, for a screen (care/delivery.py RANK).
_DELIVERY_WORDS = {
    "queued": "waiting to be sent", "accepted": "sent, delivery not yet confirmed",
    "sent": "sent, delivery not yet confirmed", "unknown": "sent, delivery not yet confirmed",
    "delivered": "delivered", "logged": "logged only", "skipped": "not sent",
    "undelivered": "failed", "failed": "failed", "no_answer": "no answer", "busy": "busy",
}


def _delivery_words(outcome: str) -> str:
    return _DELIVERY_WORDS.get(outcome, outcome.replace("_", " "))


def my_delivery(attempts: list[dict], my_member_ids: set) -> dict:
    """Did this alert reach the caller's own phone? From the push messages to the caller's
    circle memberships, in the push service's words and no more (safety audit R27):

        delivered      the service says a phone of theirs got it, and when
        pending        the service took it; delivery not yet confirmed
        not_delivered  it failed, no phone of theirs is registered, or nothing was sent to them yet
        none           the caller is not in this person's circle: no phone of theirs to tell"""
    if not my_member_ids:
        return {"state": "none", "at": None, "detail": "you are not in this person's circle"}
    pushes = [a for a in attempts if a["channel"] == "push" and a.get("member_id") in my_member_ids]
    delivered = [a for a in pushes if a.get("delivery") == "delivered"]
    if delivered:
        at = max((a.get("delivered_at") for a in delivered if a.get("delivered_at")), default=None)
        return {"state": "delivered", "at": at.isoformat() if hasattr(at, "isoformat") else at, "detail": "delivered to your phone"}
    if any(a.get("delivery") == "sent, delivery not yet confirmed" for a in pushes):
        return {"state": "pending", "at": None, "detail": "sent to your phone, delivery not yet confirmed"}
    if not pushes:
        return {"state": "not_delivered", "at": None, "detail": "no message to your phone has been sent yet"}
    last = pushes[-1]
    return {"state": "not_delivered", "at": None,
            "detail": f"{last.get('delivery')}: {last.get('detail') or ''}".rstrip(": ")}


async def get_alert(principal: Principal, alert_id: uuid.UUID) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        alert = _alert(await conn.fetchrow("SELECT * FROM care_alerts WHERE id = $1", alert_id))
        if alert is not None:
            _mark_sample([alert], await sample_data.sample_only_people(conn))
        if alert is None:
            return None
        alert["attempts"] = (await attempts_as_they_stand(conn, [alert_id])).get(alert_id, [])
        mine = set()
        if principal.user_id is not None:
            mine = {r["id"] for r in await conn.fetch(
                "SELECT id FROM care_circle_members WHERE user_id = $1 AND active AND person_id = $2",
                principal.user_id, alert["person_id"] if isinstance(alert["person_id"], uuid.UUID) else uuid.UUID(str(alert["person_id"])))}
        alert["my_delivery"] = my_delivery(alert["attempts"], mine)
        alert["acknowledgements"] = _ds(await conn.fetch(
            "SELECT * FROM care_acknowledgements WHERE alert_id = $1 ORDER BY acknowledged_at", alert_id))
        return alert


async def acknowledge_alert(principal: Principal, alert_id: uuid.UUID, body: dict) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        alert = await conn.fetchrow("SELECT * FROM care_alerts WHERE id = $1", alert_id)
        if alert is None:
            return None
        member_id = await conn.fetchval(
            "SELECT id FROM care_circle_members WHERE person_id = $1 AND user_id = $2 AND active "
            "ORDER BY tier, priority LIMIT 1", alert["person_id"], principal.user_id)
        kind = body.get("kind", "on_my_way")
        await conn.execute(
            "INSERT INTO care_acknowledgements (alert_id, member_id, user_id, kind, note) "
            "VALUES ($1, $2, $3, $4, $5)",
            alert_id, member_id, principal.user_id, kind, body.get("note", ""))
        if kind == "on_my_way":
            # The promise starts a deadline (care/followup.py): an arrival or an outcome is
            # expected within follow_up_minutes, or the responder is asked and the chain restarts.
            # Atomic on the status, so two responders at once change it once.
            settings = await conn.fetchrow("SELECT follow_up_minutes FROM care_safety_settings WHERE person_id = $1",
                                           alert["person_id"])
            minutes = int(settings["follow_up_minutes"]) if settings else 30
            await conn.execute(
                "UPDATE care_alerts SET status = 'acknowledged', acknowledged_at = NOW(), next_action_at = NULL, "
                "follow_up_due_at = NOW() + make_interval(mins => $2), follow_up_asked_at = NULL "
                "WHERE id = $1 AND status IN ('open', 'escalating', 'acknowledged')", alert_id, minutes)
        elif kind in ("arrived", "checked_in_person", "spoke_to_person"):
            # Someone reached the person: the deadline is met; the alert still waits for its outcome.
            await conn.execute(
                "UPDATE care_alerts SET follow_up_due_at = NULL, status = CASE WHEN status IN ('open', 'escalating') "
                "THEN 'acknowledged' ELSE status END, acknowledged_at = COALESCE(acknowledged_at, NOW()), "
                "next_action_at = CASE WHEN status IN ('open', 'escalating') THEN NULL ELSE next_action_at END "
                "WHERE id = $1 AND status <> 'resolved'", alert_id)
    return await get_alert(principal, alert_id)


async def resolve_alert(principal: Principal, alert_id: uuid.UUID, resolution: str, *,
                        outcome: str = "other") -> Optional[dict]:
    """Close the alert with its outcome. Idempotent: a second close at the same
    moment finds it closed and returns it unchanged (the first outcome stands)."""
    async with workspace_connection(principal) as conn:
        person_id = await conn.fetchval("SELECT person_id FROM care_alerts WHERE id = $1", alert_id)
        if person_id is None:
            return None
        # Who closed it, by name, for the incident report (R41, D-164): the circle member this account is,
        # else the account's own name, else its role in words. Kept as written at the time.
        by = await conn.fetchval(
            "SELECT display_name FROM care_circle_members WHERE person_id = $1 AND user_id = $2 AND active "
            "ORDER BY tier, priority LIMIT 1", person_id, principal.user_id)
        if not by:
            by = await conn.fetchval("SELECT display_name FROM users WHERE id = $1", principal.user_id)
        if not by:
            by = {"workspace_admin": "a care manager", "member": "a carer or family member", "viewer": "a viewer"}.get(
                principal.workspace_role or "", "the care organisation")
        await conn.execute(
            "UPDATE care_alerts SET status = 'resolved', resolved_at = NOW(), resolution = $2, outcome = $3, "
            "resolved_by_user_id = $4, resolved_by = $5, "
            "next_action_at = NULL, follow_up_due_at = NULL WHERE id = $1 AND status <> 'resolved'",
            alert_id, resolution, outcome, principal.user_id, str(by)[:120])
    return await get_alert(principal, alert_id)


async def incident_report(principal: Principal, alert_id: uuid.UUID, *, fmt: str) -> Optional[dict]:
    """The alert's incident report (care/incident.py, D-164), with the export on the access log.
    `fmt` is what was asked for ("json" or "html") and goes in the log's detail."""
    from . import incident
    async with workspace_connection(principal) as conn:
        report = await incident.for_alert(conn, alert_id)
        if report is None:
            return None
        await _audit.record_access(conn, principal, person_id=uuid.UUID(report["person_id"]), resource_kind="alerts",
                                  resource_id=alert_id, action="export",
                                  detail={"event": "incident report", "format": fmt, "events": len(report["events"])})
    return report


async def incident_reports_for_period(principal: Principal, person_id: uuid.UUID, start: dt.datetime, end: dt.datetime,
                                      *, fmt: str) -> Optional[list[dict]]:
    """Every closed alert of the person opened in [start, end), each as an incident report; one access-log row."""
    from . import incident
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            return None
        reports = await incident.for_period(conn, person_id, start, end)
        await _audit.record_access(conn, principal, person_id=person_id, resource_kind="alerts", action="export",
                                  detail={"event": "incident reports", "format": fmt, "from": start.isoformat(),
                                          "to": end.isoformat(), "alerts": len(reports)})
    return reports


# ── Routines ─────────────────────────────────────────────────────────────────

async def add_routine(principal: Principal, person_id: uuid.UUID, body: dict) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            return None
        return _d(await conn.fetchrow(
            "INSERT INTO care_routines (person_id, name, kind, time_of_day, days_of_week, active) "
            "VALUES ($1, $2, $3, $4, $5, $6) RETURNING *",
            person_id, body["name"], body["kind"], body.get("time_of_day"),
            body.get("days_of_week", [1, 2, 3, 4, 5, 6, 7]), body.get("active", True)))


async def list_routines(principal: Principal, person_id: uuid.UUID) -> list[dict]:
    async with workspace_connection(principal) as conn:
        return _ds(await conn.fetch(
            "SELECT * FROM care_routines WHERE person_id = $1 ORDER BY time_of_day NULLS LAST, name",
            person_id))


_ROUTINE_FIELDS = ("name", "kind", "time_of_day", "days_of_week", "active")


async def update_routine(principal: Principal, routine_id: uuid.UUID, changes: dict) -> Optional[dict]:
    sets, args = [], []
    for field in _ROUTINE_FIELDS:
        if field in changes and changes[field] is not None:
            args.append(changes[field])
            sets.append(f"{field} = ${len(args)}")
    async with workspace_connection(principal) as conn:
        if not sets:
            return _d(await conn.fetchrow("SELECT * FROM care_routines WHERE id = $1", routine_id))
        args.append(routine_id)
        return _d(await conn.fetchrow(
            f"UPDATE care_routines SET {', '.join(sets)}, updated_at = NOW() "
            f"WHERE id = ${len(args)} RETURNING *", *args))


async def delete_routine(principal: Principal, routine_id: uuid.UUID) -> bool:
    async with workspace_connection(principal) as conn:
        return (await conn.execute("DELETE FROM care_routines WHERE id = $1", routine_id)).endswith(" 1")


# ── Medication ───────────────────────────────────────────────────────────────

async def add_medication(principal: Principal, person_id: uuid.UUID, body: dict) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            return None
        return _d(await conn.fetchrow(
            "INSERT INTO care_medications (person_id, name, dose, times, notes, active) "
            "VALUES ($1, $2, $3, $4, $5, $6) RETURNING *",
            person_id, body["name"], body.get("dose", ""), body.get("times", []),
            body.get("notes", ""), body.get("active", True)))


async def list_medications(conn, person_id: uuid.UUID) -> list[dict]:
    return _ds(await conn.fetch(
        "SELECT * FROM care_medications WHERE person_id = $1 ORDER BY active DESC, name", person_id))


_MED_FIELDS = ("name", "dose", "times", "notes", "active")


async def update_medication(principal: Principal, medication_id: uuid.UUID, changes: dict) -> Optional[dict]:
    sets, args = [], []
    for field in _MED_FIELDS:
        if field in changes and changes[field] is not None:
            args.append(changes[field])
            sets.append(f"{field} = ${len(args)}")
    async with workspace_connection(principal) as conn:
        if not sets:
            return _d(await conn.fetchrow("SELECT * FROM care_medications WHERE id = $1", medication_id))
        args.append(medication_id)
        return _d(await conn.fetchrow(
            f"UPDATE care_medications SET {', '.join(sets)}, updated_at = NOW() "
            f"WHERE id = ${len(args)} RETURNING *", *args))


async def delete_medication(principal: Principal, medication_id: uuid.UUID) -> bool:
    async with workspace_connection(principal) as conn:
        return (await conn.execute("DELETE FROM care_medications WHERE id = $1", medication_id)).endswith(" 1")


#: A dose already written down as one of these is never replaced silently: a
#: different record is refused unless it is an explicit correction with a
#: reason, which keeps the old values in care_medication_event_corrections.
SETTLED_DOSE_STATUSES = ("taken", "skipped")

#: Where a dose record came from (migration 112). 'legacy' is only ever a
#: pre-112 row; nothing writes it.
DOSE_SOURCES = ("self_report", "family_report", "carer_report", "carer_observed", "device", "system")


class DoseConflict(Exception):
    """A different record already settles this dose, and no correction was asked for."""

    def __init__(self, existing: dict):
        super().__init__("A different record already exists for this dose.")
        self.existing = existing


async def write_medication_event(conn, *, medication_id, person_id, due_at, status: str, via: str,
                                 source: str, recorded_by=None, checkin_id=None,
                                 correction_reason: Optional[str] = None) -> dict:
    """The one place a dose is written. Inserts, or fills in a dose that is
    still open (due, unknown, missed). A dose already settled as taken or
    skipped is left alone: the same record again is a no-op; a different one
    raises DoseConflict, unless `correction_reason` is given, in which case the
    change is made AND the previous values are kept in the correction history.
    Row-locked, so two confirmations at once cannot both win."""
    if source not in DOSE_SOURCES:
        raise ValueError(f"unknown dose source {source!r}")
    row = await conn.fetchrow(
        """
        INSERT INTO care_medication_events
            (medication_id, person_id, checkin_id, due_at, status, confirmed_via, source, recorded_by)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
        ON CONFLICT (medication_id, due_at) DO NOTHING
        RETURNING *
        """, medication_id, person_id, checkin_id, due_at, status, via, source, recorded_by)
    if row is not None:
        return dict(row)
    existing = dict(await conn.fetchrow(
        "SELECT * FROM care_medication_events WHERE medication_id = $1 AND due_at = $2 FOR UPDATE",
        medication_id, due_at))
    if existing["status"] == status and existing["confirmed_via"] == via and existing["source"] == source:
        return existing
    reason = (correction_reason or "").strip()
    if existing["status"] in SETTLED_DOSE_STATUSES and len(reason) < 3:
        raise DoseConflict(existing)
    if existing["status"] != "due":
        # Every change to a dose that already said something is kept: a
        # correction with its reason, or the filling-in of an unknown or missed dose.
        reason = reason or f"Recorded after the dose was marked {existing['status']}."
        await conn.execute(
            """
            INSERT INTO care_medication_event_corrections
                (event_id, person_id, previous_status, previous_source, previous_confirmed_via,
                 new_status, new_source, reason, corrected_by)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """, existing["id"], person_id, existing["status"], existing["source"], existing["confirmed_via"],
            status, source, reason[:400], recorded_by)
    return dict(await conn.fetchrow(
        "UPDATE care_medication_events SET status = $2, confirmed_via = $3, source = $4, recorded_by = $5, "
        "checkin_id = COALESCE($6, checkin_id), recorded_at = NOW() WHERE id = $1 RETURNING *",
        existing["id"], status, via, source, recorded_by, checkin_id))


async def provenance_of(conn, principal: Principal, person_id: uuid.UUID, *, observed: bool = False) -> tuple[str, str]:
    """(confirmed_via, source) for a dose recorded by the signed-in caller, from
    the VERIFIED caller, never from the request: the person themself
    (self_report), family (family_report), or a carer (carer_report, or
    carer_observed when a carer in the circle says they watched it taken). A
    workspace admin or owner outside the circle records as a carer report.
    'device' is never available to a person's account."""
    rows = await conn.fetch(
        "SELECT role, relationship FROM care_circle_members WHERE person_id = $1 AND user_id = $2 AND active",
        person_id, principal.user_id)
    if any(str(r["relationship"]).strip().lower() == "self" for r in rows):
        return "checkin", "self_report"
    if any(r["role"] == "family" for r in rows):
        return "family", "family_report"
    if observed and any(r["role"] in ("carer", "clinician", "care_organisation") for r in rows):
        return "carer", "carer_observed"
    return "carer", "carer_report"


async def record_medication_event(principal: Principal, person_id: uuid.UUID, body: dict) -> Optional[dict]:
    """A dose recorded by a signed-in member. Provenance is derived from the
    caller; whatever the request said about it is ignored. Raises DoseConflict
    when a different record already settles that dose and no correction reason
    was given."""
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval(
                "SELECT 1 FROM care_medications WHERE id = $1 AND person_id = $2",
                body["medication_id"], person_id):
            return None
        via, source = await provenance_of(conn, principal, person_id, observed=bool(body.get("observed")))
        return _d(await write_medication_event(
            conn, medication_id=body["medication_id"], person_id=person_id, due_at=body["due_at"],
            status=body["status"], via=via, source=source, recorded_by=principal.user_id,
            correction_reason=body.get("correction_reason")))


async def list_medication_corrections(conn, person_id: uuid.UUID, *, limit: int = 200) -> list[dict]:
    return _ds(await conn.fetch(
        "SELECT * FROM care_medication_event_corrections WHERE person_id = $1 ORDER BY corrected_at DESC LIMIT $2",
        person_id, limit))


async def list_medication_events(conn, person_id: uuid.UUID, *, limit: int) -> list[dict]:
    return _ds(await conn.fetch(
        "SELECT * FROM care_medication_events WHERE person_id = $1 ORDER BY due_at DESC LIMIT $2",
        person_id, limit))


# ── Transcripts and consents ─────────────────────────────────────────────────

#: A companion row worth a second look (safety audit R4, D-160): the guard refused a sentence, a promise was refused,
#: the emergency judge read the turn as urgent, or the recogniser text was unclear and the safety question was asked.
#: The same predicate as the partial index idx_care_transcripts_review (133).
TRANSCRIPT_REVIEW_WHERE = ("speaker = 'companion' AND (guard_reason IS NOT NULL OR refused_promise IS NOT NULL "
                           "OR judge LIKE 'answered:urgent%' OR unclear IS NOT NULL)")


def transcript_needs_review(row: Mapping) -> bool:
    """`TRANSCRIPT_REVIEW_WHERE`, for a row already in hand."""
    return row.get("speaker") == "companion" and bool(
        row.get("guard_reason") or row.get("refused_promise") or str(row.get("judge") or "").startswith("answered:urgent")
        or row.get("unclear"))


async def fetch_transcripts(conn, person_id: uuid.UUID, *, limit: int, review: bool = False) -> list[dict]:
    """The exchange, newest first. With `review`, only IRA's rows that carry a reason to look again."""
    extra = f" AND {TRANSCRIPT_REVIEW_WHERE}" if review else ""
    rows = _ds(await conn.fetch(
        f"SELECT * FROM care_transcripts WHERE person_id = $1{extra} ORDER BY created_at DESC LIMIT $2",
        person_id, limit))
    for r in rows:
        r["needs_review"] = transcript_needs_review(r)
    return rows


async def fetch_consents(conn, person_id: uuid.UUID) -> list[dict]:
    return _ds(await conn.fetch(
        "SELECT * FROM care_consents WHERE person_id = $1 ORDER BY recorded_at", person_id))


async def record_consent(principal: Principal, person_id: uuid.UUID, body: dict) -> Optional[dict]:
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            return None
        return _d(await conn.fetchrow(
            """
            INSERT INTO care_consents
                (person_id, kind, granted, granted_by, granted_by_name, retention_months, note, recorded_by,
                 authority, authority_reference)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
            RETURNING *
            """, person_id, body["kind"], body["granted"], body["granted_by"],
            body.get("granted_by_name", ""), body.get("retention_months"), body.get("note", ""),
            principal.user_id, _consent.default_authority(body["granted_by"], body.get("authority")),
            (body.get("authority_reference") or "")[:120]))


async def revoke_consent(principal: Principal, consent_id: uuid.UUID) -> Optional[dict]:
    """Withdraw a consent. Written to the access log with action `revoke` in the same transaction
    (131, D-157). A withdrawn `monitoring` consent pauses the person at the next monitoring pass
    (care/escalation.py pause_without_consent)."""
    async with workspace_connection(principal) as conn:
        row = _d(await conn.fetchrow(
            "UPDATE care_consents SET revoked_at = NOW() WHERE id = $1 AND revoked_at IS NULL RETURNING *",
            consent_id))
        if row is not None:
            await _audit.record_access(conn, principal, person_id=row["person_id"], resource_kind="consent",
                                       resource_id=consent_id, action="revoke",
                                       detail={"what": "consent_revoked", "kind": row["kind"]})
        return row


# ── Who can see this person ──────────────────────────────────────────────────

#: Plain words for a circle role, for the access summary a representative shows the person.
_ROLE_WORDS = {"family": "family", "carer": "carer", "clinician": "clinician", "care_organisation": "the care organisation"}


async def access_summary(conn, person_id: uuid.UUID) -> Optional[dict]:
    """Who can see this person, in plain words (R33, D-157): every circle member with their role, whether
    their access is active and whether they have signed in (a person invited by link who has not
    accepted has no account yet); the staff roles that see everyone in the workspace (care managers,
    and carers named coordinator); and the state of the monitoring consent. No health data, so any
    reader of the person may ask; the route writes the access-log row."""
    person = await conn.fetchrow(
        "SELECT id, display_name, preferred_name, status FROM care_people WHERE id = $1", person_id)
    if person is None:
        return None
    name = person["preferred_name"] or person["display_name"]
    members = await conn.fetch(
        "SELECT id, display_name, relationship, role, tier, active, user_id, invitation_id, invited_email "
        "FROM care_circle_members WHERE person_id = $1 ORDER BY active DESC, tier, priority, display_name", person_id)
    circle = []
    for m in members:
        if m["user_id"] is not None:
            account = "signed in"
        elif m["invitation_id"] is not None:
            account = "invited, not yet accepted"
        else:
            account = "no account (contacted by phone or message only)"
        role = _ROLE_WORDS.get(m["role"], m["role"])
        if m["active"]:
            words = f"{m['display_name']} ({m['relationship'] or role}) can see {name}'s alerts and summaries as {role}."
        else:
            words = f"{m['display_name']} ({m['relationship'] or role}) no longer has access."
        circle.append({"member_id": str(m["id"]), "display_name": m["display_name"], "relationship": m["relationship"],
                       "role": m["role"], "tier": m["tier"], "active": m["active"], "account": account, "words": words})
    # The care package reads its own tables only: coordinators are named from the designations table
    # (with the name their circle entries carry), and care managers are described as a role rather than
    # listed from the workspace's membership table (`tests/tenancy/test_p1201_coverage_is_complete.py`).
    staff_rows = await conn.fetch(
        """
        SELECT d.user_id,
               COALESCE((SELECT min(m.display_name) FROM care_circle_members m
                          WHERE m.user_id = d.user_id AND m.active), u.display_name, '') AS display_name
          FROM care_staff_designations d
          LEFT JOIN users u ON u.id = d.user_id
         WHERE d.designation = 'coordinator'
         ORDER BY 2
        """)
    staff = [{"user_id": str(r["user_id"]), "display_name": r["display_name"] or "", "role": "coordinator",
              "words": f"{r['display_name'] or 'A care coordinator'} (care coordinator) sees everyone the service looks after, including {name}."}
             for r in staff_rows]
    consents = await fetch_consents(conn, person_id)
    latest = _consent.effective_consents(consents).get(_consent.MONITORING)
    monitoring = None
    if latest is not None:
        monitoring = {"consent_id": str(latest["id"]), "current": bool(latest["granted"]) and latest["revoked_at"] is None,
                      "granted_by": latest["granted_by"], "granted_by_name": latest["granted_by_name"],
                      "authority": latest.get("authority"), "authority_reference": latest.get("authority_reference") or "",
                      "recorded_at": latest["recorded_at"], "revoked_at": latest["revoked_at"]}
    paired = await conn.fetchval("SELECT count(*) FROM care_devices WHERE person_id = $1 AND status = 'paired'", person_id)
    return {
        "person": {"id": str(person["id"]), "display_name": person["display_name"],
                   "preferred_name": person["preferred_name"], "status": person["status"]},
        "summary": (f"{len([c for c in circle if c['active']])} people in {name}'s care circle, the care service's managers"
                    f"{f' and {len(staff)} care coordinator' + ('s' if len(staff) != 1 else '') if staff else ''} "
                    f"can see {name}'s alerts and summaries. "
                    f"{'A watch is paired.' if paired else 'No watch is paired.'} "
                    + ("Monitoring consent is on file." if monitoring and monitoring["current"]
                       else "No current monitoring consent is on file, so a watch cannot be paired.")),
        "circle": circle,
        "staff": staff,
        "staff_roles_words": ["Care managers of the service see everyone it looks after; the service's own staff list names them.",
                              "Carers see only the people whose circle they are in.",
                              "A carer named coordinator sees everyone, to plan visits."],
        "monitoring_consent": monitoring,
        "watch_paired": bool(paired),
    }


# ── Access log ───────────────────────────────────────────────────────────────

async def fetch_access_log(principal: Principal, person_id: uuid.UUID, *, limit: int) -> Optional[list[dict]]:
    """None when the person is not visible to the caller: a 404, not an empty log."""
    async with workspace_connection(principal) as conn:
        if not await conn.fetchval("SELECT 1 FROM care_people WHERE id = $1", person_id):
            return None
        rows = _ds(await conn.fetch(
            "SELECT * FROM care_access_log WHERE person_id = $1 ORDER BY at DESC LIMIT $2",
            person_id, limit))
        for r in rows:
            if isinstance(r.get("detail"), str):
                try:
                    r["detail"] = json.loads(r["detail"])
                except ValueError:
                    r["detail"] = {}
        return rows


# ── Status ───────────────────────────────────────────────────────────────────

#: The false-alarm rate is over this many days (safety audit R22, D-155).
FALSE_ALARM_DAYS = 30

#: Which suspected-fall alerts count as false alarms: the carer's outcome, or a "false alarm"
#: acknowledgement. A fall answered "I'm OK" on the wrist is counted beside them, not among them:
#: the person said they were fine, which is not the same as nothing having happened.
_FALSE_ALARM_SQL = """
    SELECT count(*) AS resolved,
           count(*) FILTER (WHERE a.outcome = 'false_alarm' OR EXISTS (
               SELECT 1 FROM care_acknowledgements k WHERE k.alert_id = a.id AND k.kind = 'false_alarm')) AS false_alarms,
           count(*) FILTER (WHERE a.details->>'outcome' = 'answered_ok') AS answered_ok
      FROM care_alerts a
     WHERE a.person_id = $1 AND a.kind = 'suspected_fall' AND a.status = 'resolved' AND a.resolved_at >= $2
       AND COALESCE(a.details->>'source', '') <> 'fall_follow_up'
"""


async def fall_false_alarm_rate(conn, person_id: uuid.UUID, now: Optional[dt.datetime] = None,
                                *, days: int = FALSE_ALARM_DAYS) -> dict:
    """Counts over the last `days`: resolved suspected falls, how many were false alarms, how many
    were answered OK on the wrist, and false_alarms / resolved (None with nothing to divide). The
    follow-up question after a fall is not a detection and is left out (R22, D-155)."""
    now = now or _now()
    row = await conn.fetchrow(_FALSE_ALARM_SQL, person_id, now - dt.timedelta(days=days))
    resolved, false_alarms, answered_ok = int(row["resolved"] or 0), int(row["false_alarms"] or 0), int(row["answered_ok"] or 0)
    return {"days": days, "resolved": resolved, "false_alarms": false_alarms, "answered_ok": answered_ok,
            "rate": round(false_alarms / resolved, 3) if resolved else None}


async def person_status(conn, person_id: uuid.UUID) -> Optional[dict[str, Any]]:
    person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", person_id)
    if person is None:
        return None
    from . import sample_data
    # A real watch first; the seed's sample watch, if still paired, after it and marked as sample.
    devices = [dict(r) for r in await conn.fetch(
        "SELECT id, platform, model, app_version, status, battery_percent, on_wrist, background_sensor_permission, "
        "outbox_pending, microphone_permission, talk_last_error, talk_last_error_at, "
        "last_crash_at, last_crash_kind, battery_optimisation_ignored, "
        "last_sync_at, last_seen_at FROM care_devices WHERE person_id = $1 AND status = 'paired' "
        "ORDER BY (app_version = $2), last_sync_at DESC NULLS LAST", person_id, sample_data.SAMPLE_APP_VERSION)]
    for d in devices:
        d["sample"] = sample_data.is_sample_device(d)
    open_alerts = await conn.fetch(
        "SELECT id, kind, severity, status, opened_at, current_tier FROM care_alerts "
        "WHERE person_id = $1 AND status IN ('open', 'escalating', 'acknowledged') ORDER BY opened_at DESC",
        person_id)
    last_checkin = await conn.fetchrow(
        "SELECT id, scheduled_at, status, question_kind, answered_at, answer_summary "
        "FROM care_checkins WHERE person_id = $1 ORDER BY scheduled_at DESC LIMIT 1", person_id)
    return {
        "person": _person(person),
        "devices": _ds(devices),
        "latest_readings": await latest_vitals(conn, person_id),
        "open_alerts": _ds(open_alerts),
        "last_checkin": _d(last_checkin),
        "fall_false_alarm_rate": await fall_false_alarm_rate(conn, person_id),
    }
