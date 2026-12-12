"""Safety audit R23, R12 and R22 against a real PostgreSQL (D-155).

* "I'm OK" after a fall is no longer silent: the circle is told once ("possible fall at HH:MM;
  answered that they are OK; please check on them later") and a safety check-in is scheduled after
  `fall_follow_up_minutes`. Its OK resolves it; an unclear answer keeps the deadline; silence, or a
  watch that never collects the question, opens the SOS through the normal ask-first path.
* A hard knock while the watch is off the wrist is a `watch_knock` notice and never a fall.
* The false-alarm rate on the person's status counts outcomes over the last thirty days.
"""
from __future__ import annotations

import datetime as dt
import os
import random
import uuid

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import client, families, pool  # noqa: E402,F401
from tests.tenancy.test_care_fall_db import _setup  # noqa: E402

from care import checkin_cycle as cycle  # noqa: E402
from care import escalation, falls, providers  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
KEY = "X-Idempotency-Key"


async def _device(p) -> dict:
    async with workspace_connection(p["jp"]) as conn:
        return dict(await conn.fetchrow("SELECT * FROM care_devices WHERE person_id = $1 AND status = 'paired'",
                                        uuid.UUID(p["id"])))


async def _checkin(p, checkin_id) -> dict:
    async with workspace_connection(p["jp"]) as conn:
        return dict(await conn.fetchrow("SELECT * FROM care_checkins WHERE id = $1", uuid.UUID(str(checkin_id))))


async def _alerts(p, kind=None) -> list[dict]:
    from care.repository import _alert
    async with workspace_connection(p["jp"]) as conn:
        rows = await conn.fetch("SELECT * FROM care_alerts WHERE person_id = $1 AND ($2::text IS NULL OR kind = $2) "
                                "ORDER BY opened_at", uuid.UUID(p["id"]), kind)
    return [_alert(r) for r in rows]


def _when(iso: str) -> dt.datetime:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


async def _fall_then_ok(client, p) -> dict:
    r = await client.post(f"{C}/devices/me/fall", json={"peak_g": 3.4, "still_seconds": 20}, headers=p["h"])
    assert r.status_code == 201, r.text
    r = await client.post(f"{C}/devices/me/fall/ok", headers=p["h"])
    assert r.status_code == 200, r.text
    return r.json()


async def _set(client, p, **changes) -> dict:
    s = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    body.update(changes)
    return await client.put(f"{C}/people/{p['id']}/settings", json=body)


# ── R23: "I'm fine" but is not ────────────────────────────────────────────────

async def test_im_ok_after_a_fall_tells_the_circle_exactly_once_and_schedules_the_follow_up(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    ok = await _fall_then_ok(client, p)
    assert ok["status"] == "resolved" and ok["details"]["outcome"] == "answered_ok"
    follow_up_id = ok["details"]["follow_up_checkin_id"]
    assert follow_up_id and ok["details"]["told_circle_alert_id"]
    resolved_at = _when(ok["resolved_at"])
    assert _when(ok["details"]["follow_up_due_at"]) == resolved_at + dt.timedelta(minutes=10), "the default is 10 minutes"
    checkin = await _checkin(p, follow_up_id)
    assert checkin["status"] == "scheduled" and checkin["question_kind"] == "safety"
    assert checkin["scheduled_at"] == resolved_at + dt.timedelta(minutes=10)
    assert "Are you still OK after your fall earlier?" in checkin["question_text"]
    notices = await _alerts(p, "fall_answered_ok")
    assert len(notices) == 1 and notices[0]["severity"] == "notice" and notices[0]["status"] == "open"
    summary = notices[0]["details"]["summary"]
    fell_at = _when(ok["opened_at"])
    assert summary == (f"Tess's watch detected a possible fall at {fell_at:%H:%M}; Tess answered that they are OK. "
                       f"Please check on them later.")
    # The circle is told once, as a notice: a text and a push, never a call, and never again.
    provider = providers.LogOnlyProvider()
    out = await escalation.run_workspace(p["jp"], resolved_at + dt.timedelta(seconds=5), provider=provider)
    assert out.notices == 1 and out.tiers_run == 0
    texts = [t for ch, _to, t in provider.log if ch == "sms"]
    assert len(texts) == 1 and "answered that they are OK" in texts[0] and "check on them later" in texts[0]
    assert "possible fall" in texts[0] and not any(ch == "call" for ch, _to, _t in provider.log)
    again = await escalation.run_workspace(p["jp"], resolved_at + dt.timedelta(minutes=5), provider=provider)
    assert again.notices == 0 and len([t for ch, _to, t in provider.log if ch == "sms"]) == 1
    client.act_as(fam, "member", "member")
    detail = (await client.get(f"{C}/alerts/{notices[0]['id']}")).json()
    assert len([a for a in detail["attempts"] if a["channel"] == "sms"]) == 1
    # A second fall answered OK is its own notice: the first one still open does not swallow it.
    client.act_as(fam, "admin", "workspace_admin")
    await _fall_then_ok(client, p)
    assert len(await _alerts(p, "fall_answered_ok")) == 2


async def test_the_follow_up_is_asked_after_the_setting_and_an_ok_answer_resolves_it(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    assert (await _set(client, p, fall_follow_up_minutes=0)).status_code == 422
    assert (await _set(client, p, fall_follow_up_minutes=121)).status_code == 422
    r = await _set(client, p, fall_follow_up_minutes=5)
    assert r.status_code == 200 and r.json()["fall_follow_up_minutes"] == 5
    ok = await _fall_then_ok(client, p)
    t0 = _when(ok["resolved_at"])
    device = await _device(p)
    assert await cycle.due_checkin(p["jp"], device, t0 + dt.timedelta(minutes=4)) is None, "not before the setting"
    asked_at = t0 + dt.timedelta(minutes=5, seconds=1)
    due = await cycle.due_checkin(p["jp"], device, asked_at)
    assert due is not None and due["safety"] is True and str(due["id"]) == ok["details"]["follow_up_checkin_id"]
    assert "Are you still OK after your fall earlier?" in due["question_text"]
    # Handing the question to the watch opened the asking alert with the server's own deadline.
    asking = [a for a in await _alerts(p, "suspected_fall") if a["status"] == "asking"]
    assert len(asking) == 1 and asking[0]["checkin_id"] == due["id"] and asking[0]["severity"] == "sos"
    assert asking[0]["details"]["source"] == "fall_follow_up" and asking[0]["details"]["follow_up_of"] == ok["id"]
    assert asking[0]["next_action_at"] == asked_at + dt.timedelta(seconds=60)
    # The I'm OK button answers it; the follow-up does not breed another follow-up or another notice.
    out = await cycle.record_answer(p["jp"], device, due["id"], "", via="button", now=asked_at + dt.timedelta(seconds=20))
    assert out is not None and out["said"] == "yes"
    alerts = await _alerts(p)
    assert [a["status"] for a in alerts if a["kind"] == "suspected_fall"] == ["resolved", "resolved"]
    assert len([a for a in alerts if a["kind"] == "fall_answered_ok"]) == 1
    async with workspace_connection(p["jp"]) as conn:
        scheduled = await conn.fetchval("SELECT count(*) FROM care_checkins WHERE person_id = $1 AND status = 'scheduled' "
                                        "AND question_kind = 'safety'", uuid.UUID(p["id"]))
    assert scheduled == 0
    # Nothing is left unresolved, so a new fall opens a new alert rather than attaching.
    r = await client.post(f"{C}/devices/me/fall", json={"peak_g": 4.0}, headers=p["h"])
    assert r.status_code == 201 and r.json().get("attached") is None


async def test_silence_or_an_unclear_answer_on_the_follow_up_escalates_to_an_sos(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    # The watch says nothing for over ten minutes here, which since D-154 is an urgent "IRA is offline"
    # alert of its own; the offline limit is set long so this test sees only the follow-up's path.
    assert (await _set(client, p, offline_alert_minutes=120)).status_code == 200
    ok = await _fall_then_ok(client, p)
    t0 = _when(ok["resolved_at"])
    provider = providers.LogOnlyProvider()
    early = await escalation.run_workspace(p["jp"], t0 + dt.timedelta(minutes=9), provider=provider)
    assert early.follow_ups_opened == 0 and len(await _alerts(p, "suspected_fall")) == 1
    # The watch never collected the question: the pass opens the asking alert itself at the due time.
    due_at = t0 + dt.timedelta(minutes=10, seconds=5)
    out = await escalation.run_workspace(p["jp"], due_at, provider=provider)
    assert out.follow_ups_opened == 1 and out.tiers_run == 0
    asking = [a for a in await _alerts(p, "suspected_fall") if a["status"] == "asking"]
    assert len(asking) == 1 and asking[0]["next_action_at"] == due_at + dt.timedelta(seconds=60)
    assert (await _checkin(p, ok["details"]["follow_up_checkin_id"]))["status"] == "scheduled"
    # An unclear answer changes nothing that matters: the deadline stands.
    device = await _device(p)
    await cycle.record_answer(p["jp"], device, asking[0]["checkin_id"], "I don't know", via="voice",
                              now=due_at + dt.timedelta(seconds=20))
    assert [a["status"] for a in await _alerts(p, "suspected_fall")][-1] == "asking"
    before = await escalation.run_workspace(p["jp"], due_at + dt.timedelta(seconds=40), provider=provider)
    assert before.promoted == 0 and before.follow_ups_opened == 0, "opened once, and not before its deadline"
    after = await escalation.run_workspace(p["jp"], due_at + dt.timedelta(seconds=70), provider=provider)
    assert after.promoted == 1 and after.tiers_run == 1
    final = [a for a in await _alerts(p, "suspected_fall")][-1]
    assert final["status"] == "escalating" and final["details"]["outcome"] == "no_answer" and final["severity"] == "sos"
    texts = [t for ch, _to, t in provider.log if ch == "sms"]
    assert any("fall" in t and "follow-up" in t and "on my way" in t for t in texts), texts
    assert any(ch == "call" for ch, _to, _t in provider.log), "an SOS calls; a notice does not"


async def test_the_follow_up_is_kept_through_quiet_hours_and_a_carers_ask_now(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    device = await _device(p)
    night = dt.datetime(2026, 11, 21, 1, 0, tzinfo=UTC)
    started = await falls.start(p["jp"], device, {"peak_g": 3.0, "still_seconds": 20, "now": night})
    assert started is not None and started["status"] == "asking"
    ok = await falls.answered_ok(p["jp"], device, now=night + dt.timedelta(seconds=10))
    follow_up = ok["details"]["follow_up_checkin_id"]
    # The cycle runs past the due time inside quiet hours: a safety question is never skipped for the night.
    cyc = await cycle.run_workspace(p["jp"], night + dt.timedelta(minutes=11), rng=random.Random(1))
    assert cyc.skipped_quiet == 0 and (await _checkin(p, follow_up))["status"] == "scheduled"
    # The question is handed to the watch at night like any safety check.
    due = await cycle.due_checkin(p["jp"], device, night + dt.timedelta(minutes=11, seconds=5))
    assert due is not None and str(due["id"]) == follow_up
    # A second fall answered OK: a carer's "ask now" cancels ordinary scheduled questions, not the follow-up.
    day = dt.datetime(2026, 11, 21, 9, 0, tzinfo=UTC)
    await cycle.record_answer(p["jp"], device, due["id"], "", via="button", now=night + dt.timedelta(minutes=12))
    await falls.start(p["jp"], device, {"peak_g": 3.0, "still_seconds": 20, "now": day})
    ok2 = await falls.answered_ok(p["jp"], device, now=day + dt.timedelta(seconds=5))
    await cycle.ask_now(p["jp"], uuid.UUID(p["id"]), now=day + dt.timedelta(minutes=1))
    assert (await _checkin(p, ok2["details"]["follow_up_checkin_id"]))["status"] == "scheduled"


# ── R12: a hard knock while the watch is off the wrist ────────────────────────

async def test_a_hard_knock_off_the_wrist_is_a_watch_notice_and_never_a_fall(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    at = dt.datetime(2026, 11, 21, 10, 0, tzinfo=UTC).isoformat()
    assert (await client.post(f"{C}/devices/me/impact-off-wrist", json={"recorded_at": at}, headers=p["h"])).status_code == 422
    r = await client.post(f"{C}/devices/me/impact-off-wrist", json={"peak_g": 6.2, "recorded_at": at},
                          headers={**p["h"], KEY: "knock-0001"})
    assert r.status_code == 201, r.text
    knock = r.json()
    assert knock["kind"] == "watch_knock" and knock["severity"] == "notice" and knock["status"] == "open"
    assert knock["details"]["summary"] == ("Tess's watch took a hard knock while it was off the wrist; it may be damaged. "
                                           "Please check it.")
    assert knock["details"]["peak_g"] == 6.2 and len(knock["details"]["knocks"]) == 1
    # Idempotent, like every other device event.
    again = await client.post(f"{C}/devices/me/impact-off-wrist", json={"peak_g": 6.2, "recorded_at": at},
                              headers={**p["h"], KEY: "knock-0001"})
    assert again.status_code == 201 and again.json()["id"] == knock["id"] and again.headers.get("X-Idempotent-Replay") == "true"
    # A second knock while the first notice is open is recorded on it, not a second notice.
    later = dt.datetime(2026, 11, 21, 10, 5, tzinfo=UTC).isoformat()
    r = await client.post(f"{C}/devices/me/impact-off-wrist", json={"peak_g": 4.0, "recorded_at": later},
                          headers={**p["h"], KEY: "knock-0002"})
    assert r.status_code == 201 and r.json()["id"] == knock["id"] and r.json()["attached"] is True
    assert len(r.json()["details"]["knocks"]) == 2
    # Never a fall: no fall alert, nothing asking, the fall settings untouched.
    assert await _alerts(p, "suspected_fall") == []
    assert (await client.post(f"{C}/devices/me/fall/ok", headers=p["h"])).status_code == 404
    me = (await client.get(f"{C}/devices/me", headers=p["h"])).json()
    assert me["fall"]["fall_detection_enabled"] is True and me["sos"]["state"] == "idle"
    provider = providers.LogOnlyProvider()
    out = await escalation.run_workspace(p["jp"], provider=provider)
    assert out.notices == 1 and out.tiers_run == 0
    texts = [t for ch, _to, t in provider.log if ch == "sms"]
    assert len(texts) == 1 and "hard knock" in texts[0] and "may be damaged" in texts[0]
    assert not any(ch == "call" for ch, _to, _t in provider.log)


# ── R22: the false-alarm rate ─────────────────────────────────────────────────

async def test_the_false_alarm_rate_counts_outcomes_over_thirty_days(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    client.act_as(fam, "member", "member")
    empty = (await client.get(f"{C}/people/{p['id']}/status")).json()["fall_false_alarm_rate"]
    assert empty == {"days": 30, "resolved": 0, "false_alarms": 0, "answered_ok": 0, "rate": None}
    client.act_as(fam, "admin", "workspace_admin")

    async def fall_opened() -> dict:
        await client.post(f"{C}/devices/me/fall", json={"peak_g": 3.1, "still_seconds": 20}, headers=p["h"])
        r = await client.post(f"{C}/devices/me/help", json={"via": "fall"}, headers=p["h"])
        assert r.status_code == 201, r.text
        return r.json()

    one = await fall_opened()
    client.act_as(fam, "member", "member")
    await client.post(f"{C}/alerts/{one['id']}/resolve", json={"resolution": "Dropped the watch.", "outcome": "false_alarm"})
    client.act_as(fam, "admin", "workspace_admin")
    two = await _fall_then_ok(client, p)
    three = await fall_opened()
    client.act_as(fam, "member", "member")
    await client.post(f"{C}/alerts/{three['id']}/acknowledge", json={"kind": "false_alarm", "note": "Banged the table."})
    await client.post(f"{C}/alerts/{three['id']}/resolve", json={"resolution": "All well.", "outcome": "other"})
    rate = (await client.get(f"{C}/people/{p['id']}/status")).json()["fall_false_alarm_rate"]
    assert rate == {"days": 30, "resolved": 3, "false_alarms": 2, "answered_ok": 1, "rate": round(2 / 3, 3)}
    # The follow-up question after fall two, left unanswered and then closed, is not a detection.
    t0 = _when(two["resolved_at"])
    provider = providers.LogOnlyProvider()
    await escalation.run_workspace(p["jp"], t0 + dt.timedelta(minutes=10, seconds=5), provider=provider)
    await escalation.run_workspace(p["jp"], t0 + dt.timedelta(minutes=11, seconds=10), provider=provider)
    follow_up = [a for a in await _alerts(p, "suspected_fall") if a["details"].get("source") == "fall_follow_up"]
    assert len(follow_up) == 1 and follow_up[0]["status"] == "escalating"
    await client.post(f"{C}/alerts/{follow_up[0]['id']}/resolve", json={"resolution": "Found well.", "outcome": "all_well"})
    rate = (await client.get(f"{C}/people/{p['id']}/status")).json()["fall_false_alarm_rate"]
    assert rate["resolved"] == 3 and rate["false_alarms"] == 2
    # An old resolution falls out of the window.
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_alerts SET resolved_at = resolved_at - interval '31 days' WHERE id = $1", uuid.UUID(one["id"]))
    rate = (await client.get(f"{C}/people/{p['id']}/status")).json()["fall_false_alarm_rate"]
    assert rate == {"days": 30, "resolved": 2, "false_alarms": 1, "answered_ok": 1, "rate": 0.5}
