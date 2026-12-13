"""Ten end-to-end safety scenarios against a real PostgreSQL (safety audit, phase 4; docs/safety/SAFETY_REPORT.md).

Each scenario runs the real routes, the real escalation pass and the real check-in cycle, with the
log-only message provider standing in for texts and calls (nothing is sent) and the fake model
standing in for the conversation model. Every scenario is on one of the audit's risks and names it.

 1. A fall nobody answers reaches the family, then the care home, then the monitoring centre (R1, R24)
 2. A fall answered "I'm fine" is written down and the family is told once (R23)
 3. An accidental SOS is cancelled: on the wrist before the deadline, or by the family as a false alarm (R6)
 4. The conversation model is down during a fall: the chain is untouched and questions come from templates (R3)
 5. No data on the phone during an SOS: the texts and calls go out beside the push, never to 999 (R16, R24)
 6. The battery dies: the warning, the alert, then the watch goes offline and staff are told (R1, R9)
 7. The watch is taken off: a removal notice after the set minutes (R10)
 8. A bad update: watches on the new version go quiet and the view says stop; it clears when they speak (R2)
 9. Family A opens resident B: refused everywhere, and every refusal is on B's access log (R35)
10. A medication due in the clock-change hour is asked once, in autumn and in spring (R6)
"""
from __future__ import annotations

import datetime as dt
import os
import uuid

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import client, families, pool  # noqa: E402,F401
from tests.tenancy.test_care_escalation_timing_db import T0, _alert as _alert_view, _at, _help, _setup as _chain_setup  # noqa: E402
from tests.tenancy.test_care_fall_db import _setup as _fall_setup  # noqa: E402
from tests.tenancy.test_care_medication_schedule_db import _answer_twice, _cycle, _events, _medication_checkins, _reminders, _setup as _med_setup, _utc  # noqa: E402
from tests.tenancy.test_care_offline_alerts_db import _alerts as _db_alerts, _details, _person as _offline_person, _report as _state  # noqa: E402
from tests.tenancy.test_care_refused_access_db import _log, _resident  # noqa: E402
from tests.tenancy.test_care_release_health_db import _sightings, _version, _watches  # noqa: E402

from care import checkin_cycle as cycle  # noqa: E402
from care import conversation, escalation, monitoring, ops, providers, repository as repo  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
CALL_999_FLAG = "show_call_999_screen"


def _no_emergency_number(provider) -> None:
    for _channel, to, _text in provider.log:
        providers.assert_not_emergency_number(to)


def _sent(provider, channel, to=None):
    return [t for ch, num, t in provider.log if ch == channel and (to is None or num == to)]


async def _heard_from(p, when: dt.datetime) -> None:
    """The person's watch synced at `when` (the test watch never syncs on its own)."""
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE person_id = $1", uuid.UUID(p["id"]), when)


async def _asked(p) -> int:
    """How many times this person was asked about a dose (confirmations of an answer not counted)."""
    return len([c for c in await _medication_checkins(p) if "Is that right" not in (c["question_text"] or "")])


async def _settings(client, p, **changes) -> None:
    """Change a person's safety settings (the watch here never syncs on its own, so the scenarios
    that are not about a silent watch set its offline limit long)."""
    s = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    body.update(changes)
    r = await client.put(f"{C}/people/{p['id']}/settings", json=body)
    assert r.status_code == 200, r.text


# ── 1. Fall, no answer, the chain to the care home ─────────────────────────────────

async def test_1_a_fall_nobody_answers_reaches_the_family_then_the_care_home_then_the_monitoring_centre(client, families):
    fam = families["a"]
    # Family and carer at tier 1, the care organisation at tier 2. The watch here never syncs on its own,
    # so its offline limit is set long: this scenario is the fall chain, scenario 6 is the silent watch.
    p = await _chain_setup(client, fam, settings={"offline_alert_minutes": 1440})
    prov = providers.LogOnlyProvider()
    r = await client.post(f"{C}/devices/me/fall", json={"peak_g": 4.0, "still_seconds": 20}, headers=p["h"])
    assert r.status_code == 201, r.text
    asking = r.json()
    assert asking["kind"] == "suspected_fall" and asking["status"] == "asking", "the watch asks first; the server holds the deadline"
    now = dt.datetime.now(UTC)
    # Inside the countdown: nobody is told yet.
    before = await escalation.run_workspace(p["jp"], now + dt.timedelta(seconds=20), provider=prov)
    assert before.promoted == 0 and prov.log == []
    # Silence past the server's own deadline: the SOS opens and tier 1 is told at once.
    after = await escalation.run_workspace(p["jp"], now + dt.timedelta(seconds=45), provider=prov)
    assert after.promoted == 1 and after.tiers_run == 1
    assert _sent(prov, "sms", "+440000000001") and _sent(prov, "sms", "+440000000002"), "family and carer, by text"
    assert _sent(prov, "call", "+440000000001"), "and the phone rings"
    assert not _sent(prov, "sms", "+440000000003"), "the care organisation is not told before the family's wait"
    assert all("hard impact" in t or "fall" in t.lower() for t in _sent(prov, "sms")), _sent(prov, "sms")
    al = await _alert_view(client, fam, asking["id"])
    assert al["status"] == "escalating" and al["current_tier"] == 1 and al["acknowledged_at"] is None
    wait = _at(al["next_action_at"])
    # Nobody acknowledges: the care organisation (tier 2) is told when the wait is up.
    staff = await escalation.run_workspace(p["jp"], wait, provider=prov)
    assert staff.tiers_run == 1
    assert _sent(prov, "sms", "+440000000003"), "the care home is told"
    al = await _alert_view(client, fam, asking["id"])
    assert al["current_tier"] == 2 and al["status"] == "escalating"
    # Still nobody: the monitoring centre at tier 3, and the family app shows "call 999 now".
    centre = await escalation.run_workspace(p["jp"], _at(al["next_action_at"]), provider=prov)
    assert centre.tiers_run == 1
    al = await _alert_view(client, fam, asking["id"])
    assert al["current_tier"] == 3 and al["details"][CALL_999_FLAG] is True
    assert any(x["channel"] == "monitoring_centre" for x in al["attempts"])
    assert all(x["outcome"] in ("logged", "skipped", "queued", "sent") for x in al["attempts"]), "the log-only provider sent nothing real"
    _no_emergency_number(prov)
    assert monitoring.no_diagnosis_words(" ".join(_sent(prov, "sms")))


# ── 2. Fall, "I'm fine" ────────────────────────────────────────────────────────────

async def test_2_a_fall_answered_im_fine_is_written_down_and_the_family_is_told_once(client, families):
    fam = families["a"]
    p = await _fall_setup(client, fam)
    r = await client.post(f"{C}/devices/me/fall", json={"peak_g": 3.4, "still_seconds": 20}, headers=p["h"])
    assert r.status_code == 201, r.text
    r = await client.post(f"{C}/devices/me/fall/ok", headers=p["h"])
    assert r.status_code == 200, r.text
    ok = r.json()
    assert ok["status"] == "resolved" and ok["details"]["outcome"] == "answered_ok"
    resolved_at = dt.datetime.fromisoformat(ok["resolved_at"].replace("Z", "+00:00"))
    prov = providers.LogOnlyProvider()
    out = await escalation.run_workspace(p["jp"], resolved_at + dt.timedelta(seconds=5), provider=prov)
    assert out.notices == 1 and out.tiers_run == 0, "a notice to the circle, never the SOS chain"
    texts = _sent(prov, "sms", "+440000000001")
    assert len(texts) == 1 and "answered that they are OK" in texts[0] and "check on them later" in texts[0]
    assert not _sent(prov, "call"), "a notice never rings the phone"
    again = await escalation.run_workspace(p["jp"], resolved_at + dt.timedelta(minutes=5), provider=prov)
    assert again.notices == 0 and len(_sent(prov, "sms")) == 1, "told once"
    client.act_as(fam, "member", "member")
    alerts = (await client.get(f"{C}/alerts", params={"open_only": "false"})).json()["alerts"]
    kinds = sorted((a["kind"], a["status"]) for a in alerts)
    assert ("suspected_fall", "resolved") in kinds and ("fall_answered_ok", "open") in kinds
    assert not any(a["severity"] == "sos" and a["status"] != "resolved" for a in alerts)
    # The fall is on the record with its answer, and a follow-up safety question is scheduled.
    assert ok["details"]["follow_up_checkin_id"] and ok["details"]["told_circle_alert_id"]
    _no_emergency_number(prov)


# ── 3. Accidental SOS cancelled ────────────────────────────────────────────────────

async def test_3_an_accidental_sos_is_cancelled_on_the_wrist_or_closed_by_the_family_as_a_false_alarm(client, families):
    fam = families["a"]
    p = await _fall_setup(client, fam)
    await _settings(client, p, offline_alert_minutes=1440, sync_alert_minutes=1440)
    prov = providers.LogOnlyProvider()
    # (a) A knock the detector took for a fall: "I'm OK" before the deadline, nobody is told of an SOS.
    r = await client.post(f"{C}/devices/me/fall", json={"peak_g": 3.2, "still_seconds": 20}, headers=p["h"])
    assert r.status_code == 201
    now = dt.datetime.now(UTC)
    await _heard_from(p, now)
    assert (await escalation.run_workspace(p["jp"], now + dt.timedelta(seconds=15), provider=prov)).promoted == 0
    r = await client.post(f"{C}/devices/me/fall/ok", headers=p["h"])
    assert r.status_code == 200 and r.json()["status"] == "resolved", r.text
    late = await escalation.run_workspace(p["jp"], now + dt.timedelta(seconds=90), provider=prov)
    client.act_as(fam, "member", "member")
    assert late.promoted == 0 and late.tiers_run == 0, "cancelled: the deadline passing opens nothing"
    assert not any("hard impact" in t for t in _sent(prov, "sms")), "no SOS text went out"
    # Not silent (D-155): the circle hears "says they are OK" once, and a follow-up question is scheduled.
    assert len(_sent(prov, "sms", "+440000000001")) == 1 and "says they are OK" in _sent(prov, "sms", "+440000000001")[0]
    # (b) Help pressed by mistake: the family is told, says it was a false alarm, and the chain stops.
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"}, headers=p["h"])
    assert r.status_code == 201, r.text
    alert_id = r.json()["id"]
    out = await escalation.run_workspace(p["jp"], now + dt.timedelta(seconds=100), provider=prov)
    assert out.tiers_run == 1 and _sent(prov, "sms", "+440000000001")
    client.act_as(fam, "member", "member")
    r = await client.post(f"{C}/alerts/{alert_id}/acknowledge", json={"kind": "false_alarm", "note": "Pressed by mistake; spoke to Tess."})
    assert r.status_code == 200, r.text
    r = await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "Pressed by mistake.", "outcome": "false_alarm"})
    assert r.status_code == 200, r.text
    attempts_before = len(r.json()["attempts"])
    sent_before = len(prov.log)
    again = await escalation.run_workspace(p["jp"], now + dt.timedelta(minutes=6), provider=prov)
    assert again.tiers_run == 0 and again.alerts_opened == 0 and again.promoted == 0
    # Ten minutes after the "I'm OK" of (a), the watch asks once more whether Tess is still OK (D-155).
    # Tess says yes; that ends the matter, and the deadline passing afterwards opens nothing.
    again = await escalation.run_workspace(p["jp"], now + dt.timedelta(minutes=12), provider=prov)
    assert again.follow_ups_opened == 1 and again.tiers_run == 0 and again.promoted == 0, again
    r = await client.post(f"{C}/devices/me/fall/ok", headers=p["h"])
    assert r.status_code == 200 and r.json()["status"] == "resolved", r.text
    again = await escalation.run_workspace(p["jp"], now + dt.timedelta(minutes=30), provider=prov)
    assert again.tiers_run == 0 and again.alerts_opened == 0 and again.promoted == 0, again
    al = (await client.get(f"{C}/alerts/{alert_id}")).json()
    assert al["status"] == "resolved" and al["outcome"] == "false_alarm" and len(al["attempts"]) == attempts_before
    assert len(prov.log) == sent_before, "nothing more went out after the false alarm was recorded"
    _no_emergency_number(prov)


# ── 4. The conversation model is down during a fall ───────────────────────────────

async def test_4_the_model_down_during_a_fall_leaves_the_chain_untouched_and_questions_come_from_templates(client, families):
    fam = families["a"]
    conversation.use_model(conversation.FakeModel(broken=True))
    try:
        p = await _fall_setup(client, fam)
        await _settings(client, p, offline_alert_minutes=1440, sync_alert_minutes=1440, quiet_start="00:00", quiet_end="00:00")
        prov = providers.LogOnlyProvider()
        r = await client.post(f"{C}/devices/me/fall", json={"peak_g": 4.2, "still_seconds": 20}, headers=p["h"])
        assert r.status_code == 201
        now = dt.datetime.now(UTC)
        await _heard_from(p, now)
        after = await escalation.run_workspace(p["jp"], now + dt.timedelta(seconds=45), provider=prov)
        assert after.promoted == 1 and after.tiers_run == 1 and _sent(prov, "sms", "+440000000001"), "no model on the alert path"
        # A question asked while the model is down is still asked: the template's words.
        client.act_as(fam, "admin", "workspace_admin")
        r = await client.post(f"{C}/people/{p['id']}/checkins/ask-now", json={"kind": "wellbeing"})
        assert r.status_code in (200, 201), r.text
        r = await client.get(f"{C}/devices/me/checkins/due", headers=p["h"])
        assert r.status_code == 200, r.text
        due = r.json()["checkin"]
        assert due is not None and due["question_text"].strip(), "a question is asked, model or no model"
        assert due["question_source"] == "template", due
        # And the answer is read without the model: the keyword reading.
        r = await client.post(f"{C}/devices/me/checkins/{due['id']}/answer", json={"text": "I'm fine thanks", "via": "voice"}, headers=p["h"])
        assert r.status_code == 200, r.text
        answered = r.json()
        assert answered["status"] not in ("scheduled", "asked") and answered.get("answer_summary"), answered
        _no_emergency_number(prov)
    finally:
        conversation.use_model(None)


# ── 5. No data on the phone during an SOS ─────────────────────────────────────────

async def test_5_no_data_on_the_phone_during_an_sos_the_texts_and_calls_go_out_beside_the_push(client, families):
    fam = families["a"]
    p = await _chain_setup(client, fam, settings={"offline_alert_minutes": 1440})
    alert_id = await _help(client, p)
    prov = providers.LogOnlyProvider()
    out = await escalation.run_workspace(p["jp"], T0, provider=prov)
    assert out.tiers_run == 1
    al = await _alert_view(client, fam, alert_id)
    channels = {x["channel"] for x in al["attempts"] if x["tier"] == 1}
    assert {"push", "sms", "call"} <= channels, channels
    # The push to the family app has no receipt (the phone has no data); the text and the call do not wait for it.
    pushes = [x for x in al["attempts"] if x["channel"] == "push"]
    assert pushes and all(x.get("delivered_at") in (None, "") for x in pushes)
    assert _sent(prov, "sms", "+440000000001") and _sent(prov, "call", "+440000000001")
    assert _sent(prov, "sms", "+440000000002"), "the carer with no app is reached by text"
    # The chain carries on to the care organisation and the centre whatever the phone did.
    for _ in range(3):
        al = await _alert_view(client, fam, alert_id)
        await escalation.run_workspace(p["jp"], _at(al["next_action_at"]), provider=prov)
    al = await _alert_view(client, fam, alert_id)
    assert al["current_tier"] == 3 and _sent(prov, "sms", "+440000000003")
    _no_emergency_number(prov)


# ── 6. The battery dies ───────────────────────────────────────────────────────────

async def test_6_the_battery_dies_warning_then_alert_then_the_watch_goes_offline_and_staff_are_told(client, families):
    fam = families["a"]
    p = await _offline_person(client, fam, "Tess Example")
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    prov = providers.LogOnlyProvider()
    base = dt.datetime.now(UTC)
    for pct, expect in ((40, []), (29, ["low_battery_warning"]), (14, ["low_battery"]), (6, [])):
        await repo.record_report(jp, device, _state(battery_percent=pct))
        out = await escalation.run_workspace(jp, base, provider=prov)
        assert [o["kind"] for o in out.opened] == expect, (pct, out.opened)
    alerts = await _db_alerts(jp, pid)
    # Both open at the same clock time here, so their row order is not fixed; the order they opened in is checked above.
    assert sorted((a["kind"], a["severity"]) for a in alerts) == [("low_battery", "urgent"), ("low_battery_warning", "notice")]
    assert _sent(prov, "sms", "+440000000001"), "the family heard about the battery"
    # Then it dies: nothing more is heard. Eleven minutes of silence is an offline alert that escalates.
    async with workspace_connection(jp) as conn:
        await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", device["id"], base)
    quiet = await escalation.run_workspace(jp, base + dt.timedelta(minutes=9), provider=prov)
    assert "watch_offline" not in [o["kind"] for o in quiet.opened]
    out = await escalation.run_workspace(jp, base + dt.timedelta(minutes=11), provider=prov)
    assert [o["kind"] for o in out.opened] == ["watch_offline"]
    offline = next(a for a in await _db_alerts(jp, pid) if a["kind"] == "watch_offline")
    assert offline["severity"] == "urgent" and offline["status"] == "escalating"
    assert "IRA is offline on Tess Example's watch" in _details(offline)["summary"]
    # Nobody acknowledges: the care organisation's night staff are told after the wait.
    await escalation.run_workspace(jp, base + dt.timedelta(minutes=17), provider=prov)
    offline = next(a for a in await _db_alerts(jp, pid) if a["kind"] == "watch_offline")
    assert offline["current_tier"] == 2 and {1, 2} <= {x["tier"] for x in offline["attempts"]}
    assert _sent(prov, "sms", "+440000000003")
    assert len([a for a in await _db_alerts(jp, pid) if a["kind"] == "watch_offline"]) == 1, "one offline alert, not one a minute"
    _no_emergency_number(prov)


# ── 7. The watch is taken off ─────────────────────────────────────────────────────

async def test_7_the_watch_taken_off_is_a_removal_notice_after_the_set_minutes(client, families):
    fam = families["a"]
    p = await _offline_person(client, fam, "Tess Example", offline_alert_minutes=240)   # heard from; this is about the wrist
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    prov = providers.LogOnlyProvider()
    day = dt.datetime.now(UTC).replace(hour=14, minute=0, second=0, microsecond=0)
    await repo.record_report(jp, device, {"readings": [{"kind": "on_wrist", "value": 1, "unit": "", "recorded_at": day - dt.timedelta(minutes=1)},
                                                       {"kind": "on_wrist", "value": 0, "unit": "", "recorded_at": day}],
                                          "battery_percent": 60, "on_wrist": False, "background_sensor_permission": True})
    async with workspace_connection(jp) as conn:
        await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", device["id"], day)
    soon = await escalation.run_workspace(jp, day + dt.timedelta(minutes=10), provider=prov)
    assert "off_wrist" not in [o["kind"] for o in soon.opened], "ten minutes off the wrist is a wash"
    out = await escalation.run_workspace(jp, day + dt.timedelta(minutes=31), provider=prov)
    assert "off_wrist" in [o["kind"] for o in out.opened], out.opened
    notice = next(a for a in await _db_alerts(jp, pid) if a["kind"] == "off_wrist")
    assert notice["severity"] == "notice" and notice["status"] == "open"
    assert _sent(prov, "sms", "+440000000001") and not _sent(prov, "call"), "a notice: a text to the family, no call"
    assert monitoring.no_diagnosis_words(" ".join(_sent(prov, "sms")))
    again = await escalation.run_workspace(jp, day + dt.timedelta(minutes=45), provider=prov)
    assert "off_wrist" not in [o["kind"] for o in again.opened], "once"
    _no_emergency_number(prov)


# ── 8. A bad update ───────────────────────────────────────────────────────────────

async def test_8_a_bad_update_watches_on_the_new_version_go_quiet_and_the_view_says_stop_then_clears(client, families, pool, monkeypatch):
    monkeypatch.setenv("IRA_CARE_RELEASE_SILENT_THRESHOLD", "2")
    fam = families["a"]
    version = _version()
    setup = await _watches(client, fam, 4, version)
    now = dt.datetime.now(UTC)
    # Every watch reports once on the new version (the update installed and the app came up), then nothing.
    for d in setup["devices"]:
        await repo.record_report(setup["jp"], d, {"readings": [], "battery_percent": 80, "on_wrist": True,
                                                  "background_sensor_permission": True, "app_version": version})
    async with workspace_connection(setup["jp"]) as conn:
        for d in setup["devices"]:
            await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", d["id"], now)
        first = await ops.status(conn, now, alert=False)
    mine = next(v for v in first["release_health"]["versions"] if v["app_version"] == version)
    assert mine["watches"] == 4 and mine["silent"] == 0 and await _sightings(version) == 4
    assert first["release_health"]["new_version_silent_watches"] is False, "just heard from: nothing to stop"
    # Two hours on, none of the four has spoken since reporting the new version: stop the rollout.
    later = now + dt.timedelta(hours=2)
    async with workspace_connection(setup["jp"]) as conn:
        quiet = await ops.status(conn, later, alert=False)
    mine = next(v for v in quiet["release_health"]["versions"] if v["app_version"] == version)
    assert mine["silent_after_update"] == 4 and quiet["release_health"]["new_version_silent_watches"] is True
    # The server also says which release it is, so a rollback can be checked from outside.
    from care import server
    assert server.VERSION not in ("", "unknown")
    # Three of the four come back (the rollout was halted and the previous build re-released): the signal clears.
    async with workspace_connection(setup["jp"]) as conn:
        for d in setup["devices"][:3]:
            await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", d["id"], later)
        better = await ops.status(conn, later, alert=False)
    mine = next(v for v in better["release_health"]["versions"] if v["app_version"] == version)
    assert mine["silent_after_update"] == 1 and better["release_health"]["new_version_silent_watches"] is False
    assert await _sightings(version) == 4, "sightings are written once per watch and version"


# ── 9. Family A opens resident B ──────────────────────────────────────────────────

async def test_9_family_a_opening_resident_b_is_refused_everywhere_and_every_refusal_is_on_b_s_log(client, families):
    fam = families["a"]
    a = await _resident(client, fam, "Resident A", member_in_circle=True)
    b = await _resident(client, fam, "Resident B", member_in_circle=False)
    client.act_as(fam, "member", "member")
    assert (await client.get(f"{C}/people/{a['id']}/status")).status_code == 200
    tried = [("GET", f"{C}/people/{b['id']}/status"), ("GET", f"{C}/people/{b['id']}/vitals"), ("GET", f"{C}/alerts/{b['alert_id']}"),
             ("GET", f"{C}/people/{b['id']}/transcripts"), ("POST", f"{C}/alerts/{b['alert_id']}/resolve")]
    for method, url in tried:
        r = await client.request(method, url, json={"resolution": "x", "outcome": "all_well"} if method == "POST" else None)
        assert r.status_code == 404, (method, url, r.status_code)
    people = (await client.get(f"{C}/people")).json()["people"]
    assert [x["id"] for x in people] == [a["id"]], "B is not even listed"
    rows = await _log(b, "refused")
    assert len(rows) == len(tried) and all(str(x["actor_user_id"]) == str(fam["member"]) for x in rows)
    assert {x["detail"]["route"] for x in rows} == {"/care/people/{person_id}/status", "/care/people/{person_id}/vitals",
                                                     "/care/alerts/{alert_id}", "/care/people/{person_id}/transcripts",
                                                     "/care/alerts/{alert_id}/resolve"}
    client.act_as(fam, "admin", "workspace_admin")
    alert = (await client.get(f"{C}/alerts/{b['alert_id']}")).json()
    assert alert["status"] in ("open", "escalating"), "B's alert is untouched by the attempt to close it"


# ── 10. Medication across the clock change ────────────────────────────────────────

async def test_10_a_medication_due_in_the_clock_change_hour_is_asked_once_in_autumn_and_in_spring(client, families):
    # Other people in this workspace have schedules of their own by now, so every count is this person's.
    # Autumn: 31 October 2027, 01:30 London happens twice (00:30 UTC and 01:30 UTC).
    p = await _med_setup(client, families["a"], timezone="Europe/London", times=("01:30",))
    await _cycle(p, _utc(2027, 10, 30, 23, 0))
    rem = await _reminders(p)
    assert len(rem) == 1 and rem[0]["due_at"] == _utc(2027, 10, 31, 0, 30), "one dose, at the first 01:30"
    await _cycle(p, _utc(2027, 10, 31, 0, 29))
    assert await _asked(p) == 0
    await _cycle(p, _utc(2027, 10, 31, 0, 30))
    assert await _asked(p) == 1
    await _answer_twice(p, _utc(2027, 10, 31, 0, 31))
    for minute in (0, 30, 59):                                  # it is 01:30 again: nothing is planted, nothing asked
        await _cycle(p, _utc(2027, 10, 31, 1, minute), seed=minute)
        assert await _asked(p) == 1 and len(await _reminders(p)) == 1, minute
    events = await _events(p)
    assert len(events) == 1 and events[0]["status"] == "taken" and events[0]["due_at"] == _utc(2027, 10, 31, 0, 30)
    await _cycle(p, _utc(2027, 11, 1, 1, 30))
    assert (await _reminders(p))[-1]["due_at"] == _utc(2027, 11, 1, 1, 30), "the next day is an ordinary 01:30 GMT"
    # Spring: 28 March 2027, 01:30 London never happens; the dose is asked at the first valid instant, once.
    q = await _med_setup(client, families["a"], timezone="Europe/London", times=("01:30",))
    await _cycle(q, _utc(2027, 3, 28, 0, 30))
    rem = await _reminders(q)
    assert len(rem) == 1 and rem[0]["due_at"] == _utc(2027, 3, 28, 1, 0), "the moment the clocks go forward"
    await _cycle(q, _utc(2027, 3, 28, 0, 59))
    assert await _asked(q) == 0
    await _cycle(q, _utc(2027, 3, 28, 1, 0))
    assert await _asked(q) == 1
    await _answer_twice(q, _utc(2027, 3, 28, 1, 1))
    for minute in (30, 31):                                     # "02:30 BST" and "01:30 UTC": the old wall-clock reading
        await _cycle(q, _utc(2027, 3, 28, 1, minute), seed=minute)
        assert await _asked(q) == 1
    assert len(await _reminders(q)) == 1 and len(await _events(q)) == 1
    await _cycle(q, _utc(2027, 3, 29, 0, 30))
    assert (await _reminders(q))[-1]["due_at"] == _utc(2027, 3, 29, 0, 30), "the day after is an ordinary 01:30 BST"
