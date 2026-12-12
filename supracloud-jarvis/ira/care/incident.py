"""The incident report: one chronological account of an alert, from the records (R47, R41, D-164).

What happened, in order, built from the tables the alert left behind and nothing else:

    care_alerts                 opened (kind, severity, what the watch said, where), the tier reached,
                                "call 999 now" shown, the follow-up and re-escalation, the resolution
    care_alert_attempts         every message: tier, channel, who it went to, how it was queued
    care_alert_attempt_events   every provider report on a message, with its time (forward-only)
    care_push_tickets           the phone's receipt of a push message
    care_acknowledgements       who said they were on their way, arrived, spoke to the person
    care_device_events          what the watch sent around the alert (Help pressed, a fall, an answer)
    details.seen_on_watch       what the watch drew on its own screen, and when

Nothing here is interpreted or scored: every line is a record with its time. The HTML form
is a printable page in plain language and large type, with no personal data beyond the names
the caller already sees on the dashboard (the person, the circle members who were called or
who answered) and no script. Both forms are read-only and every export is written to the
access log by the route (care/routes.py).

Setting: `IRA_CARE_INCIDENT_EVENT_WINDOW_S` (default 600): a watch event of the same person is
part of the incident when it names the alert, or when it arrived within this many seconds
before the alert opened or after it closed (the Help press that opened it arrives a moment
before the alert row exists; the "I'm OK" that closed a fall check a moment after).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import logging
import os
import uuid
from typing import Any, Optional
from zoneinfo import ZoneInfo

from .monitoring import no_diagnosis_words
from .reports import ALERT_WORDS

logger = logging.getLogger("ira.care.incident")

EVENT_WINDOW_ENV = "IRA_CARE_INCIDENT_EVENT_WINDOW_S"
EVENT_WINDOW_S = 600

FOOTER = ("IRA CARE is an extra layer of care, not a replacement for staff or emergency services.")

SEVERITY_WORDS = {"notice": "a notice", "urgent": "urgent", "sos": "a help alert"}
CHANNEL_WORDS = {"push": "a message to the phone app", "sms": "a text message", "call": "a phone call",
                 "email": "an email", "dashboard": "the dashboard", "monitoring_centre": "the monitoring centre"}
OUTCOME_WORDS = {"logged": "written to the log only (no provider configured)", "sent": "sent", "delivered": "delivered",
                 "failed": "failed", "skipped": "not sent", "queued": "queued to send", "accepted": "accepted by the provider",
                 "undelivered": "could not be delivered", "no_answer": "no answer", "busy": "line busy", "unknown": "outcome unknown"}
ACK_WORDS = {"on_my_way": "said they were on their way", "arrived": "arrived", "checked_in_person": "checked on the person in person",
             "spoke_to_person": "spoke to the person", "false_alarm": "recorded a false alarm", "handed_over": "handed over"}
RESOLUTION_WORDS = {"all_well": "all well", "needed_help": "needed help", "taken_to_hospital": "taken to hospital",
                    "false_alarm": "false alarm", "other": "other", "": "not recorded"}
TIER_WORDS = {1: "the people called first", 2: "the people called second", 3: "the last step (monitoring centre or call 999)"}
SEEN_WORDS = {"received": "help request received", "on_the_way": "someone is on the way", "arrived": "the responder has arrived",
              "closed": "resolved"}
DEVICE_EVENT_WORDS = {"help": "the Help button was pressed (or help was asked for aloud)", "fall_started": "a possible fall was detected and the countdown started",
                      "fall_ok": "the person answered the fall check: OK", "checkin_answer": "an answer to a check-in arrived",
                      "checkin_missed": "a check-in went unanswered"}
SOURCE_WORDS = {"dispatcher": "recorded when sent", "callback": "reported by the provider", "receipt": "reported by the phone"}


def event_window_s() -> int:
    try:
        return max(0, int(os.getenv(EVENT_WINDOW_ENV) or EVENT_WINDOW_S))
    except ValueError:
        return EVENT_WINDOW_S


def _json(value) -> dict:
    if isinstance(value, dict):
        return value
    try:
        out = json.loads(value or "{}")
    except (ValueError, TypeError):
        return {}
    return out if isinstance(out, dict) else {}


def _iso(t) -> Optional[str]:
    if t is None:
        return None
    if isinstance(t, dt.datetime):
        return t.isoformat()
    return str(t)


def _parse(t) -> Optional[dt.datetime]:
    if t is None:
        return None
    if isinstance(t, dt.datetime):
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    try:
        out = dt.datetime.fromisoformat(str(t).replace("Z", "+00:00"))
    except ValueError:
        return None
    return out if out.tzinfo else out.replace(tzinfo=dt.timezone.utc)


def alert_words(kind: str) -> str:
    return ALERT_WORDS.get(kind, (kind or "alert").replace("_", " "))


# ── Loading ───────────────────────────────────────────────────────────────────

async def load(conn, alert_id: uuid.UUID) -> Optional[dict]:
    """Everything the report is built from, as plain dicts, on a workspace-bound connection."""
    alert = await conn.fetchrow("SELECT * FROM care_alerts WHERE id = $1", alert_id)
    if alert is None:
        return None
    alert = dict(alert)
    alert["details"] = _json(alert.get("details"))
    person = await conn.fetchrow("SELECT id, display_name, preferred_name, timezone FROM care_people WHERE id = $1", alert["person_id"])
    attempts = [dict(r) for r in await conn.fetch(
        "SELECT * FROM care_alert_attempts WHERE alert_id = $1 ORDER BY attempted_at, id", alert_id)]
    attempt_ids = [a["id"] for a in attempts]
    reports = [dict(r) for r in await conn.fetch(
        "SELECT * FROM care_alert_attempt_events WHERE attempt_id = ANY($1::uuid[]) ORDER BY recorded_at, status_rank", attempt_ids)]
    tickets = [dict(r) for r in await conn.fetch(
        "SELECT attempt_id, status, detail, created_at, receipt_at FROM care_push_tickets WHERE alert_id = $1 ORDER BY created_at", alert_id)]
    acks = [dict(r) for r in await conn.fetch(
        "SELECT * FROM care_acknowledgements WHERE alert_id = $1 ORDER BY acknowledged_at, id", alert_id)]
    members = {r["id"]: dict(r) for r in await conn.fetch(
        "SELECT id, display_name, role, tier FROM care_circle_members WHERE person_id = $1", alert["person_id"])}
    user_ids = {a["user_id"] for a in acks if a.get("user_id")} | ({alert.get("resolved_by_user_id")} - {None})
    users = {r["id"]: r["display_name"] for r in await conn.fetch(
        "SELECT id, display_name FROM users WHERE id = ANY($1::uuid[])", list(user_ids))} if user_ids else {}
    window = dt.timedelta(seconds=event_window_s())
    closed = alert.get("resolved_at") or dt.datetime.now(dt.timezone.utc)
    device_events = [dict(r) for r in await conn.fetch(
        "SELECT kind, status_code, received_at, response FROM care_device_events WHERE person_id = $1 "
        "AND (response->>'id' = $2 OR response->>'alert_id' = $2 OR (received_at >= $3 AND received_at <= $4)) "
        "ORDER BY received_at", alert["person_id"], str(alert_id), alert["opened_at"] - window, closed + window)]
    return {"alert": alert, "person": dict(person) if person else {"id": alert["person_id"], "display_name": "the person", "timezone": "UTC"},
            "attempts": attempts, "reports": reports, "tickets": tickets, "acknowledgements": acks,
            "members": members, "users": users, "device_events": device_events}


# ── The timeline (pure) ───────────────────────────────────────────────────────

def _member_label(bundle: dict, member_id, user_id=None) -> str:
    m = bundle["members"].get(member_id) if member_id else None
    if m:
        return m["display_name"]
    if user_id and user_id in bundle["users"]:
        return bundle["users"][user_id]
    return "a member of the care circle" if member_id or user_id else "nobody in particular"


def _event(at, kind: str, title: str, detail: str = "", **extra) -> dict:
    out = {"at": _iso(at), "kind": kind, "title": title, "detail": detail}
    out.update(extra)
    return out


def _location_words(alert: dict) -> Optional[str]:
    lat, lon = alert.get("location_latitude"), alert.get("location_longitude")
    if lat is None or lon is None:
        return None
    acc = alert.get("location_accuracy_m")
    words = f"{float(lat):.5f}, {float(lon):.5f}"
    if acc is not None:
        words += f" (accurate to about {int(round(float(acc)))} m)"
    home = alert.get("at_home")
    if home is True:
        words += ", at home"
    elif home is False:
        words += ", away from home"
    return words


def timeline(bundle: dict) -> list[dict]:
    """Every record of the incident as one event with its time, sorted by time."""
    alert, details = bundle["alert"], bundle["alert"]["details"]
    events: list[dict] = []
    summary = str(details.get("summary") or "")
    events.append(_event(alert["opened_at"], "opened",
                         f"Alert opened: {alert_words(alert['kind'])} ({SEVERITY_WORDS.get(alert['severity'], alert['severity'])})",
                         summary, alert_severity=alert["severity"], alert_kind=alert["kind"], via=details.get("via")))
    where = _location_words(alert)
    if where:
        events.append(_event(alert.get("location_at") or alert["opened_at"], "location", "Position from the watch", where))
    for state, when in (details.get("seen_on_watch") or {}).items():
        at = _parse(when)
        if at is not None:
            events.append(_event(at, "watch_screen", f"Shown on the watch: {SEEN_WORDS.get(state, state.replace('_', ' '))}"))
    tiers_seen: set[tuple[int, int]] = set()
    for a in bundle["attempts"]:
        tier = int(a["tier"])
        wording = int(a.get("wording_tier") or tier)
        follow_up = str(a.get("detail") or "").startswith("follow-up:")
        who = _member_label(bundle, a.get("member_id"))
        channel = CHANNEL_WORDS.get(a["channel"], a["channel"])
        if follow_up:
            events.append(_event(a["attempted_at"], "follow_up_asked", f"Follow-up: {who} was asked whether they had reached the person",
                                 f"{channel}: {OUTCOME_WORDS.get(a['outcome'], a['outcome'])}", tier=tier, channel=a["channel"]))
            continue
        key = (tier, wording)
        if key not in tiers_seen:
            tiers_seen.add(key)
            if wording == 3 and tier in (1, 2):
                title = f"Escalation: {TIER_WORDS[tier]} told again, with the words of the last step"
            else:
                title = f"Escalation: {TIER_WORDS.get(tier, f'step {tier}')}"
            events.append(_event(a["attempted_at"], "escalated", title, tier=tier))
        if a["channel"] == "monitoring_centre" and a["outcome"] == "skipped":
            events.append(_event(a["attempted_at"], "call_999_shown", "No monitoring centre: the family app showed \"call 999 now\"",
                                 str(a.get("detail") or ""), tier=3))
            continue
        events.append(_event(a["attempted_at"], "message", f"Message to {who} by {channel}",
                             f"queued as: {OUTCOME_WORDS.get(a['outcome'], a['outcome'])}" + (f"; {a['detail']}" if a.get("detail") else ""),
                             tier=tier, channel=a["channel"], attempt_id=str(a["id"]), queued_as=a["outcome"]))
    by_attempt = {a["id"]: a for a in bundle["attempts"]}
    for r in bundle["reports"]:
        if r["source"] == "dispatcher" and r["outcome"] == "queued":
            continue   # the queueing is the message event itself
        a = by_attempt.get(r["attempt_id"])
        who = _member_label(bundle, a.get("member_id")) if a else "a member of the care circle"
        channel = CHANNEL_WORDS.get(a["channel"], a["channel"]) if a else "a message"
        events.append(_event(r["recorded_at"], "delivery", f"Message to {who} by {channel}: {OUTCOME_WORDS.get(r['outcome'], r['outcome'])}",
                             SOURCE_WORDS.get(r["source"], r["source"]) + (f"; {r['detail']}" if r.get("detail") else ""),
                             attempt_id=str(r["attempt_id"]), outcome=r["outcome"], source=r["source"]))
    for t in bundle["tickets"]:
        if t.get("receipt_at") and t["status"] in ("delivered", "failed"):
            a = by_attempt.get(t["attempt_id"])
            who = _member_label(bundle, a.get("member_id")) if a else "a member of the care circle"
            events.append(_event(t["receipt_at"], "delivery", f"Message to {who} by a message to the phone app: {OUTCOME_WORDS[t['status']]}",
                                 SOURCE_WORDS["receipt"] + (f"; {t['detail']}" if t.get("detail") else ""),
                                 attempt_id=str(t["attempt_id"]) if t.get("attempt_id") else None, outcome=t["status"], source="receipt"))
    for k in bundle["acknowledgements"]:
        who = _member_label(bundle, k.get("member_id"), k.get("user_id"))
        events.append(_event(k["acknowledged_at"], "acknowledged", f"{who} {ACK_WORDS.get(k['kind'], k['kind'].replace('_', ' '))}",
                             str(k.get("note") or ""), who=who, ack_kind=k["kind"]))
    re_at = _parse(details.get("re_escalated_at"))
    if re_at is not None:
        n = int(alert.get("re_escalations") or 0)
        events.append(_event(re_at, "re_escalated", "Raised again: nobody arrived or recorded an outcome after the follow-up",
                             f"raised again {n} time(s) in all" if n > 1 else "", count=n))
    for d in bundle["device_events"]:
        if d["kind"] == "fall_ok" and alert["kind"] != "suspected_fall":
            continue   # a fall check of its own; not part of a help alert's record
        events.append(_event(d["received_at"], "watch_event", f"From the watch: {DEVICE_EVENT_WORDS.get(d['kind'], d['kind'].replace('_', ' '))}",
                             "accepted by the server" if 200 <= int(d["status_code"]) < 300 else f"refused by the server ({d['status_code']})",
                             event_kind=d["kind"]))
    if alert.get("resolved_at"):
        if alert["status"] == "cancelled":
            events.append(_event(alert["resolved_at"], "cancelled", "Alert cancelled", str(alert.get("resolution") or "")))
        else:
            by = alert.get("resolved_by") or (bundle["users"].get(alert.get("resolved_by_user_id")) if alert.get("resolved_by_user_id") else "")
            by = by or "IRA CARE (closed by the system)"
            outcome = RESOLUTION_WORDS.get(alert.get("outcome") or "", alert.get("outcome") or "")
            events.append(_event(alert["resolved_at"], "resolved", f"Alert closed by {by}: outcome {outcome}",
                                 str(alert.get("resolution") or ""), who=by, outcome=alert.get("outcome") or ""))
    events.sort(key=lambda e: (e["at"] or "", _ORDER.get(e["kind"], 50)))
    return events


_ORDER = {"watch_event": 0, "opened": 1, "location": 2, "escalated": 3, "message": 4, "call_999_shown": 5, "delivery": 6,
          "watch_screen": 7, "acknowledged": 8, "follow_up_asked": 9, "re_escalated": 10, "resolved": 20, "cancelled": 20}


def report(bundle: dict, generated_at: Optional[dt.datetime] = None) -> dict:
    alert, person = bundle["alert"], bundle["person"]
    generated_at = generated_at or dt.datetime.now(dt.timezone.utc)
    return {
        "alert_id": str(alert["id"]), "person_id": str(person["id"]),
        "person_name": person.get("display_name") or "the person", "timezone": person.get("timezone") or "UTC",
        "kind": alert["kind"], "words": alert_words(alert["kind"]), "severity": alert["severity"], "status": alert["status"],
        "opened_at": _iso(alert["opened_at"]), "acknowledged_at": _iso(alert.get("acknowledged_at")),
        "resolved_at": _iso(alert.get("resolved_at")), "tier_reached": int(alert.get("current_tier") or 0),
        "re_escalations": int(alert.get("re_escalations") or 0), "outcome": alert.get("outcome") or "",
        "resolution": alert.get("resolution") or "", "resolved_by": alert.get("resolved_by") or "",
        "events": timeline(bundle),
        "generated_at": generated_at.isoformat(),
    }


async def for_alert(conn, alert_id: uuid.UUID) -> Optional[dict]:
    bundle = await load(conn, alert_id)
    return report(bundle) if bundle else None


async def for_period(conn, person_id: uuid.UUID, start: dt.datetime, end: dt.datetime) -> list[dict]:
    """The reports of every alert of the person that opened in [start, end) and is closed."""
    ids = [r["id"] for r in await conn.fetch(
        "SELECT id FROM care_alerts WHERE person_id = $1 AND opened_at >= $2 AND opened_at < $3 "
        "AND status IN ('resolved', 'cancelled') ORDER BY opened_at", person_id, start, end)]
    generated_at = dt.datetime.now(dt.timezone.utc)
    out = []
    for alert_id in ids:
        bundle = await load(conn, alert_id)
        if bundle:
            out.append(report(bundle, generated_at))
    return out


# ── The printable page ────────────────────────────────────────────────────────

def _local(iso: Optional[str], tz: str, with_date: bool = False) -> str:
    t = _parse(iso)
    if t is None:
        return "time not recorded"
    try:
        t = t.astimezone(ZoneInfo(tz))
    except (KeyError, ValueError):
        t = t.astimezone(dt.timezone.utc)
    return t.strftime("%d %B %Y, %H:%M:%S" if with_date else "%H:%M:%S")


def _esc(text: Any) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


_PAGE = 'font-family: Georgia, "Times New Roman", serif; font-size: 20px; line-height: 1.5; color: #111; background: #fff; max-width: 56em; margin: 0 auto; padding: 1.5em;'
_H1 = "font-size: 1.6em; margin: 0 0 0.3em 0;"
_H2 = "font-size: 1.25em; margin: 1.4em 0 0.4em 0; border-bottom: 2px solid #333; padding-bottom: 0.2em;"
_TABLE = "border-collapse: collapse; width: 100%; font-size: 1em;"
_TIME = "vertical-align: top; white-space: nowrap; padding: 0.4em 0.8em 0.4em 0; border-bottom: 1px solid #ccc; width: 8em;"
_CELL = "vertical-align: top; padding: 0.4em 0; border-bottom: 1px solid #ccc;"
_MUTED = "color: #444; font-size: 0.9em;"
_FOOT = "margin-top: 2em; padding-top: 0.8em; border-top: 2px solid #333; font-size: 0.9em; color: #333;"


def _section(r: dict) -> str:
    tz = r["timezone"]
    rows = []
    last_day = None
    for e in r["events"]:
        day = (_parse(e["at"]) or dt.datetime.now(dt.timezone.utc)).astimezone(_zone(tz)).date()
        if day != last_day:
            rows.append(f'<tr><th colspan="2" style="text-align: left; padding: 0.8em 0 0.2em 0; font-size: 0.95em;">{_esc(day.strftime("%A %d %B %Y"))}</th></tr>')
            last_day = day
        detail = f'<div style="{_MUTED}">{_esc(e["detail"])}</div>' if e.get("detail") else ""
        rows.append(f'<tr><td style="{_TIME}">{_esc(_local(e["at"], tz))}</td><td style="{_CELL}"><strong>{_esc(e["title"])}</strong>{detail}</td></tr>')
    closed = f"closed {_esc(_local(r['resolved_at'], tz, True))}" if r["resolved_at"] else "still open"
    outcome = RESOLUTION_WORDS.get(r["outcome"], r["outcome"]) if r["resolved_at"] else "none yet"
    return (
        f'<section style="margin-top: 1.5em;">'
        f'<h2 style="{_H2}">{_esc(r["words"].capitalize())} for {_esc(r["person_name"])}</h2>'
        f'<p>Opened {_esc(_local(r["opened_at"], tz, True))}; {closed}. '
        f'Reached: {_esc(TIER_WORDS.get(r["tier_reached"], "nobody yet" if r["tier_reached"] == 0 else str(r["tier_reached"])))}. '
        f'Outcome: {_esc(outcome)}.' + (f' Words on closing: {_esc(r["resolution"])}' if r["resolution"] else "") + '</p>'
        f'<table style="{_TABLE}"><tbody>{"".join(rows)}</tbody></table>'
        f'<p style="{_MUTED}">Times are shown in the person\'s time zone ({_esc(tz)}).</p>'
        f'</section>'
    )


def _zone(tz: str):
    try:
        return ZoneInfo(tz)
    except (KeyError, ValueError):
        return dt.timezone.utc


def render_html(reports: list[dict], *, title: Optional[str] = None, period: Optional[tuple[dt.date, dt.date]] = None,
                generated_at: Optional[dt.datetime] = None) -> str:
    """A printable page: large type, plain words, no script, no style sheet (inline attributes
    only, so a dashboard that opens it under its own content-security policy shows it as intended)."""
    generated_at = generated_at or dt.datetime.now(dt.timezone.utc)
    if title is None:
        title = "Incident report" if len(reports) == 1 else "Incident reports"
    name = reports[0]["person_name"] if reports else ""
    head = f'<h1 style="{_H1}">{_esc(title)}' + (f": {_esc(name)}" if name and len(reports) == 1 else "") + "</h1>"
    if period:
        head += f'<p style="{_MUTED}">Alerts opened between {_esc(period[0].strftime("%d %B %Y"))} and {_esc(period[1].strftime("%d %B %Y"))}' + (f" for {_esc(name)}" if name else "") + ".</p>"
    body = "".join(_section(r) for r in reports) if reports else '<p>No closed alerts in this period.</p>'
    footer = (f'<footer style="{_FOOT}">Generated from IRA CARE records at {_esc(generated_at.astimezone(dt.timezone.utc).strftime("%d %B %Y, %H:%M:%S UTC"))}; '
              f'{_esc(FOOTER)}</footer>')
    page = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{_esc(title)}</title>'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"></head>'
            f'<body style="{_PAGE}">{head}{body}{footer}</body></html>')
    assert "<script" not in page.lower() and "<style" not in page.lower()
    if not no_diagnosis_words(page):
        logger.warning("care incident report: a stored line carries a word a report should not; shown as recorded")
    return page
