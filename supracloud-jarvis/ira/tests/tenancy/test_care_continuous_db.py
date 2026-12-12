"""IRA CARE round 2, phase 1: continuous monitoring against a real PostgreSQL.

Readings are checked as they arrive; a confirmed breach asks first; "I'm OK"
resolves, "Help" or silence escalates; night rules; the morning check; and the
operations heartbeat that notices when the jobs stop.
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

from tests.tenancy._care_fixtures import consent_to_monitoring, client, families, pool  # noqa: E402,F401

from care import checkin_cycle as cycle  # noqa: E402
from care import escalation, ops, providers, repository as repo  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc


async def _setup(client, fam, *, hr=(45, 130)) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": "Test Person", "preferred_name": "Tess", "timezone": "UTC"})
    person = r.json()
    await client.post(f"{C}/people/{person['id']}/circle", json={"display_name": "Family Member", "role": "family", "user_id": str(fam["member"]), "phone": "+440000000001"})
    s = (await client.get(f"{C}/people/{person['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    body["heart_rate_min"], body["heart_rate_max"] = hr
    r = await client.put(f"{C}/people/{person['id']}/settings", json=body)
    assert r.status_code == 200, r.text
    await consent_to_monitoring(client, person['id'])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    device = dict(paired); device["person_id"] = uuid.UUID(person["id"]); device["id"] = uuid.UUID(paired["id"])
    person["device"] = device; person["token"] = paired["device_token"]
    person["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    return person


def _report(values, start, step_s=60, **state):
    return {"readings": [{"kind": "heart_rate", "value": v, "unit": "bpm", "recorded_at": start + dt.timedelta(seconds=i * step_s)}
                         for i, v in enumerate(values)], "battery_percent": 70, "on_wrist": True,
            "background_sensor_permission": True, "now": start + dt.timedelta(seconds=(len(values) - 1) * step_s), **state}


async def test_a_confirmed_breach_at_night_asks_first_and_silence_becomes_an_sos(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    jp, device = p["jp"], p["device"]
    night = dt.datetime(2026, 11, 21, 2, 0, tzinfo=UTC)
    # One spike: nothing.
    out = await repo.record_report(jp, device, _report([70, 160], night))
    assert "safety_check" not in out
    # Two in a row over two minutes: ask first.
    out = await repo.record_report(jp, device, _report([160, 165, 170], night + dt.timedelta(minutes=5)))
    assert out["safety_check"]["kind"] == "heart_rate_outside_range"
    now = night + dt.timedelta(minutes=7, seconds=10)
    due = await cycle.due_checkin(jp, device, now)
    assert due is not None and due["safety"] is True and due["question_kind"] == "safety" and "are you OK" in due["question_text"]
    client.act_as(fam, "member", "member")
    alerts = (await client.get(f"{C}/alerts", params={"open_only": "false"})).json()["alerts"]
    assert len(alerts) == 1 and alerts[0]["status"] == "asking" and alerts[0]["details"]["ask_first"] is True
    # Nobody answers within the wait: the server opens the alert and runs tier 1.
    provider = providers.LogOnlyProvider()
    before = await escalation.run_workspace(jp, now + dt.timedelta(seconds=30), provider=provider)
    assert before.promoted == 0 and before.tiers_run == 0
    after = await escalation.run_workspace(jp, now + dt.timedelta(seconds=70), provider=provider)
    assert after.promoted == 1 and after.tiers_run == 1 and after.attempts > 0
    alerts = (await client.get(f"{C}/alerts")).json()["alerts"]
    assert alerts[0]["status"] == "escalating" and alerts[0]["details"]["outcome"] == "no_answer"
    checkins = (await client.get(f"{C}/people/{p['id']}/checkins")).json()["checkins"]
    assert checkins[0]["question_kind"] == "safety" and checkins[0]["status"] == "missed"
    # A second breach while the first alert is unresolved does not open another.
    out = await repo.record_report(jp, device, _report([170, 175], night + dt.timedelta(minutes=20)))
    assert "safety_check" not in out


async def test_im_ok_resolves_the_question_and_help_opens_it(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    jp, device = p["jp"], p["device"]
    t = dt.datetime(2026, 11, 21, 14, 0, tzinfo=UTC)
    out = await repo.record_report(jp, device, _report([160, 165], t, step_s=120))
    assert "safety_check" in out
    due = await cycle.due_checkin(jp, device, t + dt.timedelta(minutes=2, seconds=5))
    answered = await cycle.record_answer(jp, device, due["id"], "", via="button", now=t + dt.timedelta(minutes=2, seconds=20))
    assert answered["status"] == "answered" and answered["answer_summary"] == "Pressed I'm OK."
    client.act_as(fam, "member", "member")
    alerts = (await client.get(f"{C}/alerts", params={"open_only": "false"})).json()["alerts"]
    assert alerts[0]["status"] == "resolved" and alerts[0]["details"]["outcome"] == "answered_ok"
    assert "answered the safety check: OK" in alerts[0]["resolution"]
    # The next breach asks again; this time the person says help.
    out = await repo.record_report(jp, device, _report([35, 36], t + dt.timedelta(minutes=30), step_s=120))
    assert "safety_check" in out
    due = await cycle.due_checkin(jp, device, t + dt.timedelta(minutes=32, seconds=5))
    answered = await cycle.record_answer(jp, device, due["id"], "please help me", via="voice", now=t + dt.timedelta(minutes=32, seconds=15))
    assert answered["asked_for_help"] is True
    alerts = (await client.get(f"{C}/alerts")).json()["alerts"]
    assert alerts[0]["status"] == "open" and alerts[0]["details"]["outcome"] == "asked_for_help"
    # And the Help button during a question opens the same alert rather than a second one.
    out = await repo.record_report(jp, device, _report([35, 36], t + dt.timedelta(minutes=60)))
    assert "safety_check" not in out, "an unresolved alert of this kind already exists"


async def test_help_button_while_asking_opens_the_asking_alert(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    jp, device = p["jp"], p["device"]
    t = dt.datetime(2026, 11, 21, 14, 0, tzinfo=UTC)
    await repo.record_report(jp, device, _report([160, 165], t, step_s=120))
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"}, headers={"X-Device-Token": p["token"]})
    assert r.status_code == 201 and r.json()["kind"] == "heart_rate_outside_range" and r.json()["status"] == "open"
    client.act_as(fam, "member", "member")
    assert (await client.get(f"{C}/alerts", params={"open_only": "false"})).json()["count"] == 1


async def test_night_rules_off_wrist_is_a_notice_and_no_movement_is_nothing(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    jp, device = p["jp"], p["device"]
    night = dt.datetime(2026, 11, 21, 1, 0, tzinfo=UTC)
    # Wrist off at 01:00, no movement at all.
    await repo.record_report(jp, device, {"readings": [{"kind": "on_wrist", "value": 0, "unit": "", "recorded_at": night}],
                                          "battery_percent": 60, "on_wrist": False, "background_sensor_permission": True})
    async with workspace_connection(jp) as conn:
        # The device's last sync is the real clock; pin it to the scenario's clock. That pin also
        # makes the watch look silent for the 70 minutes below, which since the safety audit (R1,
        # D-154) is an urgent `watch_offline` alert at the default 10 minutes; this test is about the
        # night rules on a watch that is heard from, so its offline limit is set long here.
        await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", device["id"], night)
        await conn.execute("UPDATE care_safety_settings SET offline_alert_minutes = 120 WHERE person_id = $1", device["person_id"])
    out = await escalation.run_workspace(jp, night + dt.timedelta(minutes=30))
    kinds = [o["kind"] for o in out.opened]
    assert "off_wrist_night" not in kinds, "half an hour off the wrist at night is normal"
    out = await escalation.run_workspace(jp, night + dt.timedelta(minutes=70))
    kinds = [o["kind"] for o in out.opened]
    assert "off_wrist_night" in kinds
    assert all(o["severity"] == "notice" for o in out.opened)
    client.act_as(fam, "member", "member")
    alerts = (await client.get(f"{C}/alerts")).json()["alerts"]
    assert all(a["severity"] == "notice" for a in alerts), "nothing at night is an SOS without a confirmed reading"
    # No check-ins at night, so no missed check-in and no movement rule fires.
    cyc = await cycle.run_workspace(jp, night + dt.timedelta(minutes=70), rng=random.Random(1))
    assert cyc.skipped_quiet + cyc.scheduled >= 0 and cyc.missed == 0


async def test_the_morning_check_runs_when_nothing_has_moved_by_wake_time(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    jp, device = p["jp"], p["device"]
    # The watch reports after waking: no steps at all.
    await repo.record_report(jp, device, {"readings": [{"kind": "steps", "value": 0, "unit": "", "recorded_at": dt.datetime(2026, 11, 21, 7, 50, tzinfo=UTC)}]})
    # Usual wake 07:30, grace 60 min: nothing before 08:30.
    out = await cycle.run_workspace(jp, dt.datetime(2026, 11, 21, 8, 0, tzinfo=UTC), rng=random.Random(1))
    assert out.morning_checks == 0
    out = await cycle.run_workspace(jp, dt.datetime(2026, 11, 21, 8, 31, tzinfo=UTC), rng=random.Random(1))
    assert out.morning_checks == 1
    due = await cycle.due_checkin(jp, device, dt.datetime(2026, 11, 21, 8, 31, second=5, tzinfo=UTC))
    assert due is not None and due["question_kind"] == "morning" and "Good morning" in due["question_text"]
    # Once per day.
    out = await cycle.run_workspace(jp, dt.datetime(2026, 11, 21, 9, 0, tzinfo=UTC), rng=random.Random(1))
    assert out.morning_checks == 0
    # A watch that has not reported since waking is the no-sync rule's business, not a morning check.
    p3 = await _setup(client, families["b"])
    out = await cycle.run_workspace(p3["jp"], dt.datetime(2026, 11, 21, 8, 31, tzinfo=UTC), rng=random.Random(1))
    assert out.morning_checks == 0
    # A person who moved after waking is not asked.
    p2 = await _setup(client, families["b"])
    await repo.record_report(p2["jp"], p2["device"], {"readings": [{"kind": "steps", "value": 40, "unit": "", "recorded_at": dt.datetime(2026, 11, 21, 7, 45, tzinfo=UTC)}]})
    out = await cycle.run_workspace(p2["jp"], dt.datetime(2026, 11, 21, 8, 31, tzinfo=UTC), rng=random.Random(1))
    assert out.morning_checks == 0


async def test_the_operations_check_notices_when_the_jobs_stop(client, families, pool, monkeypatch):
    # The text below goes to the operations phone; with none configured nothing is texted (R44,
    # D-154: the placeholder number is never dialled), so this test sets one.
    monkeypatch.setenv("IRA_CARE_OPS_PHONE", "+440000000001")
    fam = families["a"]
    await _setup(client, fam)
    ops.reset_alert_memory()
    provider = providers.LogOnlyProvider()
    now = dt.datetime.now(UTC)
    # Both jobs run: heartbeats are written and the status is fine.
    await cycle.run_cycle_once(now, rng=random.Random(1))
    await escalation.run_once(now)
    async with pool.acquire() as conn:
        fine = await ops.status(conn, now + dt.timedelta(seconds=30), provider=provider)
        assert fine["monitoring_paused"] is False and all(not j["stale"] for j in fine["jobs"].values())
        # Five minutes later with no further pass: paused, and the operations contact is told once.
        later = now + dt.timedelta(minutes=6)
        paused = await ops.status(conn, later, provider=provider)
        assert paused["monitoring_paused"] is True and paused["ops_alert"]["sent"] is True
        assert len(provider.log) == 1 and "monitoring paused" in provider.log[0][2]
        again = await ops.status(conn, later + dt.timedelta(minutes=1), provider=provider)
        assert again["ops_alert"]["sent"] is False and len(provider.log) == 1
    client.act_as(fam, "member", "member")
    r = await client.get(f"{C}/ops/status")
    assert r.status_code == 200 and "monitoring_paused" in r.json()


async def test_readings_record_their_source_and_a_watch_is_never_sample(client, families):
    """The demo seed stores sample readings with source "simulator" so every screen can badge
    them; a device's report is stored as "watch" unless told otherwise, and an unknown source is
    refused before anything is written (D-134)."""
    fam = families["a"]
    p = await _setup(client, fam)
    jp, device = p["jp"], p["device"]
    t = dt.datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
    await repo.record_report(jp, device, _report([70], t))
    await repo.record_report(jp, device, _report([71], t + dt.timedelta(minutes=5)), source="simulator")
    with pytest.raises(ValueError):
        await repo.record_report(jp, device, _report([72], t + dt.timedelta(minutes=10)), source="made_up")
    client.act_as(fam, "member", "member")
    vitals = (await client.get(f"{C}/people/{p['id']}/vitals", params={"kind": "heart_rate"})).json()
    rows = vitals["vitals"]
    by_value = {round(r["value"]): r.get("source") for r in rows}
    assert by_value == {70: "watch", 71: "simulator"}, by_value
    status = (await client.get(f"{C}/people/{p['id']}/status")).json()
    latest = [r for r in status["latest_readings"] if r["kind"] == "heart_rate"]
    assert latest and latest[0]["source"] == "simulator" and round(latest[0]["value"]) == 71


# ── The lock (D-148, D-149; the default everywhere by D-163) against a real database ──

async def test_a_locked_heart_rate_rule_stops_the_rule_everywhere_and_keeps_the_stored_range(client, families, monkeypatch):
    fam = families["a"]
    p = await _setup(client, fam)                       # a carer set 45-130 while the rule was unlocked by a decision
    jp, device = p["jp"], p["device"]
    h = {"X-Device-Token": p["token"]}
    assert (await client.get(f"{C}/devices/me", headers=h)).json()["readings"]["heart_rate_max"] == 130
    for name in ("IRA_CARE_DEPLOYMENT", "IRA_CARE_HEART_RATE_RULE", "IRA_CARE_HEART_RATE_RULE_DECISION"):
        monkeypatch.delenv(name, raising=False)         # D-163: nothing set, in a standard deployment: locked
    client.act_as(fam, "admin", "workspace_admin")
    shown = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    assert shown["heart_rate_min"] is None and shown["heart_rate_max"] is None and shown["heart_rate_rule"] == "locked"
    # The watch is told there is no range.
    readings = (await client.get(f"{C}/devices/me", headers=h)).json()["readings"]
    assert readings["heart_rate_min"] is None and readings["heart_rate_max"] is None
    # A stored range triggers nothing, however far outside it the readings are.
    night = dt.datetime(2026, 11, 21, 2, 0, tzinfo=UTC)
    out = await repo.record_report(jp, device, _report([170, 175, 180], night, step_s=120))
    assert "safety_check" not in out
    alerts = (await client.get(f"{C}/alerts", params={"open_only": "false"})).json()["alerts"]
    assert [a for a in alerts if a["kind"] == "heart_rate_outside_range"] == []
    # A direct API request cannot set a range, by either bound, and gets the reason in words.
    body = {k: v for k, v in shown.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at", "heart_rate_rule")}
    for field, value in (("heart_rate_min", 50), ("heart_rate_max", 120)):
        r = await client.put(f"{C}/people/{p['id']}/settings", json=dict(body, **{field: value}))
        assert r.status_code == 422 and "locked" in r.text, (field, r.text)
    # Saving the screen's own copy (no range) changes other settings and does not erase the stored range.
    r = await client.put(f"{C}/people/{p['id']}/settings", json=dict(body, ack_wait_minutes=7))
    assert r.status_code == 200 and r.json()["ack_wait_minutes"] == 7 and r.json()["heart_rate_min"] is None
    async with workspace_connection(jp) as conn:
        row = await conn.fetchrow("SELECT heart_rate_min, heart_rate_max FROM care_safety_settings WHERE person_id = $1", uuid.UUID(p["id"]))
    assert (row["heart_rate_min"], row["heart_rate_max"]) == (45, 130)
    # Help is unaffected by the lock.
    r = await client.post(f"{C}/devices/me/help", headers=dict(h, **{"X-Idempotency-Key": "lock-help-0001"}), json={"via": "button"})
    assert r.status_code == 201 and r.json()["kind"] == "help_requested", r.text
    # A pilot with nothing set is locked too, and `carer` alone unlocks nothing anywhere (D-163).
    for deployment in ("pilot", "standard", ""):
        monkeypatch.setenv("IRA_CARE_DEPLOYMENT", deployment)
        monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "carer")
        shown = (await client.get(f"{C}/people/{p['id']}/settings")).json()
        assert shown["heart_rate_rule"] == "locked" and shown["heart_rate_min"] is None, deployment
    # Lifting the lock by a recorded decision restores the carer's behaviour, range included.
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "carer")
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE_DECISION", "D-TEST")
    again = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    assert (again["heart_rate_min"], again["heart_rate_max"]) == (45, 130) and "heart_rate_rule" not in again


# ── Poor signal (D-163, R14) against a real database ─────────────────────────────

async def test_a_poor_signal_heart_rate_reading_is_accepted_counted_and_never_fed_to_the_rule(client, families):
    fam = families["a"]
    p = await _setup(client, fam)                       # 45-130, the rule unlocked by the suite's decision
    jp, device = p["jp"], p["device"]
    h = {"X-Device-Token": p["token"]}
    night = dt.datetime(2026, 11, 21, 2, 0, tzinfo=UTC)
    # Three readings far outside the range, every one marked poor by the sensor: no question, nothing stored.
    body = _report([170, 175, 180], night, step_s=120)
    for r in body["readings"]:
        r["quality"] = "poor"
    body = {k: v for k, v in body.items() if k != "now"}
    body["readings"] = [dict(r, recorded_at=r["recorded_at"].isoformat()) for r in body["readings"]]
    r = await client.post(f"{C}/devices/me/report", headers=h, json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["accepted"] == 3 and out["stored"] == 0 and out["poor_signal"] == 3 and "safety_check" not in out
    client.act_as(fam, "admin", "workspace_admin")
    assert (await client.get(f"{C}/people/{p['id']}/vitals", params={"kind": "heart_rate"})).json()["vitals"] == []
    alerts = (await client.get(f"{C}/alerts", params={"open_only": "false"})).json()["alerts"]
    assert [a for a in alerts if a["kind"] == "heart_rate_outside_range"] == []
    # A good reading between two poor ones is stored alone; one reading is never a confirmed breach.
    later = night + dt.timedelta(minutes=30)
    mixed = _report([172, 174, 176], later, step_s=120)
    mixed["readings"][0]["quality"] = "poor"; mixed["readings"][1]["quality"] = "ok"; mixed["readings"][2]["quality"] = "poor"
    out = await repo.record_report(jp, device, mixed)
    assert out == {"accepted": 3, "stored": 1, "poor_signal": 2}
    vitals = (await client.get(f"{C}/people/{p['id']}/vitals", params={"kind": "heart_rate"})).json()["vitals"]
    assert [v["value"] for v in vitals] == [174.0]
    # Readings with no quality, `ok` or `unknown` are stored and judged exactly as before (confirmed: asks first).
    good = _report([170, 175, 180], later + dt.timedelta(hours=1), step_s=120)
    good["readings"][1]["quality"] = "ok"; good["readings"][2]["quality"] = "unknown"
    out = await repo.record_report(jp, device, good)
    assert out["stored"] == 3 and "poor_signal" not in out and out["safety_check"]["kind"] == "heart_rate_outside_range"
    # The sensor's word must be one of the three; anything else refuses the batch at the door.
    bad = dict(body); bad["readings"] = [dict(body["readings"][0], quality="bad", recorded_at="2026-11-21T05:00:00Z")]
    r = await client.post(f"{C}/devices/me/report", headers=h, json=bad)
    assert r.status_code == 422, r.text
