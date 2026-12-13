"""The true state of a Help request or a fall, as the watch must show it.

The watch never says help is coming unless the server has said so. The state
is computed here from the alert row and its acknowledgements and handed to the
watch on request and as a stream (`GET /devices/me/sos/stream`): one JSON line
per change, kept open, so a change on the dashboard or in the family app
reaches the wrist within a couple of seconds.

    received     the server has the request; the chain is running
    on_the_way   a responder said "I'm on my way"           -> "[Name] is on the way"
    arrived      that responder said they have arrived      -> "[Name] has arrived"
    closed       the alert was resolved or cancelled

Seen on the watch (G1): when the SOS screen draws one of these states the watch says so
(`POST /devices/me/sos/seen`), and the first time each state was drawn is kept in the alert's
`details.seen_on_watch`, so the dashboard can say "Seen on the watch 16:07". That tells a carer the
wrist really showed "Sravani is on the way", which a dead stream could not.

"Sending…" and "Waiting for connection" exist only on the watch: they describe
the watch's own outbox before the server has answered.

Idempotency: every urgent event the watch sends carries an `X-Idempotency-Key`.
The first answer is stored in `care_device_events`; a repeat of the same key
gets the stored answer back and changes nothing (the outbox re-sends until it
hears a confirmation, so a flaky link must not open two alerts).
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
from typing import AsyncIterator, Optional

from core.identity.db_context import workspace_connection
from core.identity.principal import Principal

logger = logging.getLogger("ira.care.sos")

IDEMPOTENCY_HEADER = "X-Idempotency-Key"
EVENT_KINDS = ("help", "fall_started", "fall_ok", "checkin_answer", "checkin_missed", "impact_off_wrist",
               "help_cancelled")
#: Alert kinds the wrist shows as an SOS it is waiting on.
SOS_KINDS = ("help_requested", "suspected_fall", "heart_rate_outside_range", "no_answer_no_movement",
             "off_wrist_during_check", "concerning_phrase", "missed_checkins", "inactivity")
RESPONDER_KINDS = ("on_my_way", "arrived", "checked_in_person", "spoke_to_person", "handed_over")
STREAM_POLL_S = 2.0
#: How long one stream stays open before the watch reconnects. Read when each
#: stream starts, so a test can shorten it; production keeps five minutes.
STREAM_MAX_SECONDS = 300.0


def _json(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return {}
    return value or {}


def state_of(alert: Optional[dict], acknowledgements: list[dict], *, responders: dict) -> dict:
    """The state the watch shows for one alert (or none).

    `responders` maps member id (or user id) to a display name. The newest
    acknowledgement decides: arrival beats "on my way"; a resolved alert is closed.
    """
    if alert is None:
        return {"state": "idle", "alert_id": None, "responder_name": None, "kind": None, "updated_at": None}
    out = {"alert_id": str(alert["id"]), "kind": alert["kind"], "responder_name": None,
           "updated_at": (alert.get("resolved_at") or alert.get("acknowledged_at") or alert["opened_at"]).isoformat()}
    if alert["status"] in ("resolved", "cancelled"):
        out["state"] = "closed"
        return out
    if alert["status"] == "asking":
        out["state"] = "asking"
        return out
    arrived = [a for a in acknowledgements if a["kind"] in ("arrived", "checked_in_person")]
    coming = [a for a in acknowledgements if a["kind"] in RESPONDER_KINDS]
    if arrived:
        a = max(arrived, key=lambda x: x["acknowledged_at"])
        out.update(state="arrived", responder_name=_name(a, responders), updated_at=a["acknowledged_at"].isoformat())
    elif coming:
        a = max(coming, key=lambda x: x["acknowledged_at"])
        out.update(state="on_the_way", responder_name=_name(a, responders), updated_at=a["acknowledged_at"].isoformat())
    else:
        out["state"] = "received"
    return out


def _name(ack: dict, responders: dict) -> str:
    return (responders.get(ack.get("member_id")) or responders.get(ack.get("user_id")) or "Someone")


async def current(conn, person_id) -> dict:
    """The newest unresolved SOS for the person, or the most recently closed one
    within the last ten minutes (so the watch sees the closing), or idle. Beside
    it, under `visit`, what the wrist shows about carers' visits (care/visits.py)."""
    state = await _sos_state(conn, person_id)
    from . import visits
    state["visit"] = await visits.state_for_person(conn, person_id)
    return state


async def _sos_state(conn, person_id) -> dict:
    alert = await conn.fetchrow(
        """
        SELECT * FROM care_alerts
         WHERE person_id = $1 AND kind = ANY($2::text[]) AND severity <> 'notice'
           AND (status IN ('asking', 'open', 'escalating', 'acknowledged')
                OR resolved_at > NOW() - interval '10 minutes')
         ORDER BY (status IN ('asking', 'open', 'escalating', 'acknowledged')) DESC, opened_at DESC
         LIMIT 1
        """, person_id, list(SOS_KINDS))
    if alert is None:
        return state_of(None, [], responders={})
    acks = [dict(r) for r in await conn.fetch(
        "SELECT * FROM care_acknowledgements WHERE alert_id = $1 ORDER BY acknowledged_at", alert["id"])]
    responders: dict = {}
    if acks:
        rows = await conn.fetch(
            "SELECT id, user_id, display_name FROM care_circle_members WHERE person_id = $1", person_id)
        for r in rows:
            responders[r["id"]] = r["display_name"]
            if r["user_id"] is not None:
                responders.setdefault(r["user_id"], r["display_name"])
        missing = [a["user_id"] for a in acks if a.get("user_id") and a["user_id"] not in responders]
        if missing:
            for r in await conn.fetch("SELECT id, display_name FROM users WHERE id = ANY($1::uuid[])", missing):
                responders[r["id"]] = r["display_name"] or "Someone"
    return state_of(dict(alert), acks, responders=responders)


async def current_for_device(principal: Principal, device: dict) -> dict:
    async with workspace_connection(principal) as conn:
        return await current(conn, device["person_id"])


async def stream(principal: Principal, device: dict, *, poll_s: float = STREAM_POLL_S,
                 max_seconds: Optional[float] = None, now=None) -> AsyncIterator[dict]:
    """Yield the state at once, then every time it changes, for up to
    `max_seconds` (default `STREAM_MAX_SECONDS`; the watch reconnects). A
    heartbeat line every 30 s keeps the connection known to be alive."""
    if max_seconds is None:
        max_seconds = STREAM_MAX_SECONDS
    last: Optional[str] = None
    started = asyncio.get_event_loop().time()
    silent = 0.0
    while asyncio.get_event_loop().time() - started < max_seconds:
        try:
            state = await current_for_device(principal, device)
        except Exception:  # noqa: BLE001 - the stream must not die on one failed read
            logger.exception("sos stream read failed")
            state = None
        if state is not None:
            key = json.dumps(state, sort_keys=True)
            if key != last:
                last = key
                silent = 0.0
                yield state
        if silent >= 30.0:
            silent = 0.0
            yield {"heartbeat": dt.datetime.now(dt.timezone.utc).isoformat()}
        await asyncio.sleep(poll_s)
        silent += poll_s


#: States the watch reports as drawn on its SOS screen (G1).
SEEN_STATES = ("received", "on_the_way", "arrived", "closed")


async def mark_seen(principal: Principal, device: dict, alert_id, state: str,
                    now: Optional[dt.datetime] = None) -> Optional[dict]:
    """Record that the watch drew `state` for this alert: the first time only, so a re-sent report
    changes nothing. Returns the alert's `seen_on_watch` map, or None when the alert is not one of
    this person's SOS alerts (another person's alert reads as not found)."""
    if state not in SEEN_STATES:
        raise ValueError(state)
    now = now or dt.datetime.now(dt.timezone.utc)
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            "UPDATE care_alerts SET details = coalesce(details, '{}'::jsonb) || jsonb_build_object('seen_on_watch', "
            "  coalesce(details->'seen_on_watch', '{}'::jsonb) || jsonb_build_object($3::text, $4::text)) "
            "WHERE id = $1 AND person_id = $2 AND kind = ANY($5::text[]) "
            "  AND NOT coalesce(details->'seen_on_watch', '{}'::jsonb) ? $3::text "
            "RETURNING details->'seen_on_watch' AS seen",
            alert_id, device["person_id"], state, now.isoformat(), list(SOS_KINDS))
        if row is None:
            row = await conn.fetchrow(
                "SELECT coalesce(details->'seen_on_watch', '{}'::jsonb) AS seen FROM care_alerts "
                "WHERE id = $1 AND person_id = $2 AND kind = ANY($3::text[])",
                alert_id, device["person_id"], list(SOS_KINDS))
        return None if row is None else _json(row["seen"])


# ── Idempotency for the watch's urgent events ────────────────────────────────

class Duplicate(Exception):
    """A key already answered: carry the stored answer back."""

    def __init__(self, status_code: int, response: dict):
        super().__init__("duplicate event")
        self.status_code = status_code
        self.response = response


async def replay(principal: Principal, device: dict, key: Optional[str]) -> Optional[tuple[int, dict]]:
    """The stored answer for `key`, or None when the key is new (or absent)."""
    if not key:
        return None
    async with workspace_connection(principal) as conn:
        row = await conn.fetchrow(
            "SELECT status_code, response FROM care_device_events WHERE device_id = $1 AND idempotency_key = $2",
            device["id"], key)
    if row is None:
        return None
    return int(row["status_code"]), _json(row["response"])


async def remember(principal: Principal, device: dict, key: Optional[str], kind: str,
                   status_code: int, response: dict) -> None:
    """Store the answer under the key. A race on the same key keeps the first."""
    if not key or kind not in EVENT_KINDS:
        return
    async with workspace_connection(principal) as conn:
        await conn.execute(
            """
            INSERT INTO care_device_events (person_id, device_id, idempotency_key, kind, status_code, response)
            VALUES ($1, $2, $3, $4, $5, $6::jsonb)
            ON CONFLICT (device_id, idempotency_key) DO NOTHING
            """, device["person_id"], device["id"], key, kind, status_code, json.dumps(response, default=str))


def watch_settings(settings: dict) -> dict:
    """What the watch holds so it can act before the server does: the carer's
    heart-rate range (an out-of-range sample is uploaded at once) and how often
    ordinary readings go up."""
    from . import continuous
    low, high = continuous.heart_rate_range(settings)
    return {
        "heart_rate_min": low,
        "heart_rate_max": high,
        "reading_upload_interval_s": int(settings.get("reading_upload_interval_s", 60)),
    }


FALLBACK_AFTER_S_DEFAULT = 120
FALLBACK_AFTER_S_RANGE = (30, 900)


def watch_fallback(settings: dict) -> dict:
    """How long Help or the start of a fall may wait in the watch's outbox, not yet delivered, before
    the watch hands it to its fallback channel (safety audit R16, D-170). The channel in every build
    logs and sends nothing; the outbox keeps retrying regardless. Clamped, so a bad row can never
    switch the fallback off or put it hours away."""
    low, high = FALLBACK_AFTER_S_RANGE
    value = settings.get("fallback_after_s")
    after = FALLBACK_AFTER_S_DEFAULT if value is None else min(max(int(value), low), high)
    return {"fallback_after_s": after}


__all__ = ["state_of", "current", "current_for_device", "stream", "replay", "remember", "watch_settings", "watch_fallback",
           "IDEMPOTENCY_HEADER", "EVENT_KINDS", "SOS_KINDS", "Duplicate"]
