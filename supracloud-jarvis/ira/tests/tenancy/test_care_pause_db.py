"""Pausing check-ins (safety audit R29, D-161), the room label (R19) and the watch's volume and
text size (R30), against a real PostgreSQL.

Pausing a person stops the check-in cycle asking anything and resumes it by itself at
`paused_until`. It never stops Help or a suspected fall: a Help request from a paused person's
watch or phone opens the same SOS as always, and a fall still asks "Are you OK?". Resuming, by
hand or by the clock, needs the person's current monitoring consent (D-157).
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

from tests.tenancy._care_fixtures import client, consent_to_monitoring, families, pool  # noqa: E402,F401

from care import checkin_cycle as cycle  # noqa: E402
from care import escalation  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc


async def _setup(client, fam) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": "Test Person", "preferred_name": "Tess", "timezone": "UTC",
                                                "home_address": "1 Example Street", "home_latitude": 51.5, "home_longitude": -0.12})
    assert r.status_code == 201, r.text
    person = r.json()
    person["consent"] = await consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/people/{person['id']}/circle", json={"display_name": "Family Member", "role": "family", "tier": 1,
                          "user_id": str(fam["member"]), "phone": "+440000000001", "sms_enabled": True})
    assert r.status_code == 201, r.text
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    person["h"] = {"X-Device-Token": paired["device_token"]}
    person["device"] = paired
    person["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    return person


def _device(person) -> dict:
    d = dict(person["device"])
    d["person_id"] = uuid.UUID(person["id"])
    d["id"] = uuid.UUID(d["id"])
    return d


async def _pause(client, person, *, until=None, reason="In hospital until Friday"):
    body = {"status": "paused", "paused_reason": reason}
    if until is not None:
        body["paused_until"] = until.isoformat()
    r = await client.patch(f"{C}/people/{person['id']}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


async def test_a_paused_person_is_asked_nothing_and_the_record_says_who_paused_them_and_why(client, families, pool):
    fam = families["a"]
    p = await _setup(client, fam)
    now = dt.datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    until = now + dt.timedelta(days=2)
    saved = await _pause(client, p, until=until)
    assert saved["status"] == "paused" and saved["paused_reason"] == "In hospital until Friday"
    assert saved["paused_by"] and saved["paused_at"] is not None
    assert saved["paused_until"].startswith("2026-12-13T10:00")
    # The check-in cycle schedules nothing for them, and the watch has nothing to ask.
    out = await cycle.run_workspace(p["jp"], now, rng=random.Random(1))
    assert out.scheduled == 0
    for minutes in (0, 25, 60, 180):
        assert await cycle.due_checkin(p["jp"], _device(p), now + dt.timedelta(minutes=minutes), rng=random.Random(1)) is None
    # The monitoring pass opens nothing for a paused person either (no "missed check-ins" while paused).
    mon = await escalation.run_workspace(p["jp"], now + dt.timedelta(hours=3))
    assert mon.alerts_opened == 0
    # Resuming by hand clears the pause record.
    r = await client.patch(f"{C}/people/{p['id']}", json={"status": "active"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "active" and r.json()["paused_reason"] == "" and r.json()["paused_until"] is None
    assert r.json()["paused_by"] == "" and r.json()["paused_at"] is None


async def test_check_ins_resume_by_themselves_at_the_end_of_the_pause(client, families, pool):
    fam = families["a"]
    p = await _setup(client, fam)
    now = dt.datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    await _pause(client, p, until=now + dt.timedelta(hours=2), reason="Out with the family")
    out = await cycle.run_workspace(p["jp"], now + dt.timedelta(hours=1), rng=random.Random(1))
    assert out.scheduled == 0 and out.resumed == 0
    out = await cycle.run_workspace(p["jp"], now + dt.timedelta(hours=2, minutes=1), rng=random.Random(1))
    assert out.resumed == 1 and out.scheduled == 1, "at paused_until the person is active again and a check-in is scheduled"
    person = (await client.get(f"{C}/people/{p['id']}")).json()
    assert person["status"] == "active" and person["paused_until"] is None and person["paused_reason"] == ""
    # A pause with no end time stays until someone resumes it.
    await _pause(client, p, reason="Says they want a quiet week")
    out = await cycle.run_workspace(p["jp"], now + dt.timedelta(days=30), rng=random.Random(1))
    assert out.resumed == 0 and (await client.get(f"{C}/people/{p['id']}")).json()["status"] == "paused"


async def test_help_and_a_fall_still_open_an_sos_while_check_ins_are_paused(client, families, pool):
    fam = families["a"]
    p = await _setup(client, fam)
    await _pause(client, p)
    # Help from the watch.
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"}, headers=p["h"])
    assert r.status_code == 201, r.text
    assert r.json()["kind"] == "help_requested" and r.json()["severity"] == "sos" and r.json()["status"] == "open"
    # The SOS escalates to the circle as for anyone else.
    out = await escalation.run_workspace(p["jp"], dt.datetime.now(UTC) + dt.timedelta(seconds=1))
    assert out.tiers_run >= 1
    client.act_as(fam, "admin", "workspace_admin")
    alert = (await client.get(f"{C}/alerts/{r.json()['id']}")).json()
    assert alert["status"] == "escalating" and alert["current_tier"] >= 1
    # It is on the overview, not hidden with the pause.
    ov = (await client.get(f"{C}/overview")).json()
    assert any(a["id"] == alert["id"] for a in ov["alerts"]), "a paused person's SOS is on the overview"
    r = await client.post(f"{C}/alerts/{alert['id']}/resolve", json={"resolution": "test", "outcome": "all_well"})
    assert r.status_code == 200, r.text
    # Help from the phone.
    client.act_as(fam, "member", "member")
    r = await client.post(f"{C}/people/{p['id']}/help", json={"note": ""})
    assert r.status_code == 201, r.text
    client.act_as(fam, "admin", "workspace_admin")
    assert (await client.post(f"{C}/alerts/{r.json()['id']}/resolve", json={"resolution": "test", "outcome": "all_well"})).status_code == 200
    # A suspected fall still asks "Are you OK?" and I'm OK still answers it.
    r = await client.post(f"{C}/devices/me/fall", json={"peak_g": 3.4, "still_seconds": 20}, headers=p["h"])
    assert r.status_code == 201, r.text
    assert r.json()["kind"] == "suspected_fall" and r.json()["status"] == "asking"
    assert (await client.post(f"{C}/devices/me/fall/ok", headers=p["h"])).status_code == 200
    # Check-ins stayed paused throughout.
    assert (await client.get(f"{C}/people/{p['id']}")).json()["status"] == "paused"


async def test_the_room_and_the_watch_sizes_are_saved_and_reach_the_messages_and_the_watch(client, families, pool):
    fam = families["a"]
    p = await _setup(client, fam)
    r = await client.patch(f"{C}/people/{p['id']}", json={"room": "Room 12, first floor"})
    assert r.status_code == 200, r.text and r.json()["room"] == "Room 12, first floor"
    assert (await client.patch(f"{C}/people/{p['id']}", json={"room": "x" * 81})).status_code == 422
    # Help from home: the room is the first thing the message says about where to go.
    r = await client.post(f"{C}/devices/me/help", json={"via": "button", "location": {"latitude": 51.5001, "longitude": -0.1201, "accuracy_m": 15}}, headers=p["h"])
    assert r.status_code == 201, r.text
    alert = r.json()
    person = (await client.get(f"{C}/people/{p['id']}")).json()
    _title, body = escalation.alert_text(person, alert, 1)
    assert body.index("Room: Room 12, first floor.") < body.index("AT HOME")
    assert "Go to Tess or call them now." in body
    # The volume and the text size are part of the profile and reach the watch.
    body = {"pace": "normal", "prompting_level": "standard", "voice_on": True, "touch_on": True, "vibration_on": True,
            "topics_avoid": [], "familiar_topics": [], "redirect_member_id": None, "volume": 0.6, "text_scale": 1.4}
    r = await client.put(f"{C}/people/{p['id']}/profile", json=body)
    assert r.status_code == 200, r.text
    assert (r.json()["volume"], r.json()["text_scale"]) == (0.6, 1.4)
    me = (await client.get(f"{C}/devices/me", headers=p["h"])).json()
    assert (me["profile"]["volume"], me["profile"]["text_scale"]) == (0.6, 1.4)
    assert (await client.put(f"{C}/people/{p['id']}/profile", json=dict(body, volume=0.2))).status_code == 422
    assert (await client.put(f"{C}/people/{p['id']}/profile", json=dict(body, text_scale=2.0))).status_code == 422


async def test_the_clock_does_not_resume_a_person_whose_consent_was_withdrawn(client, families, pool):
    """D-157 meets R29: resuming starts the watch again, so it needs the consent pairing needed.
    The pause stands, with its record, until a current consent is recorded; then the pass resumes."""
    fam = families["a"]
    p = await _setup(client, fam)
    now = dt.datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    await _pause(client, p, until=now + dt.timedelta(hours=1), reason="Respite stay")
    r = await client.post(f"{C}/consents/{p['consent']['id']}/revoke", json={})
    assert r.status_code == 200, r.text
    out = await cycle.run_workspace(p["jp"], now + dt.timedelta(hours=2), rng=random.Random(1))
    assert out.resumed == 0 and out.scheduled == 0
    person = (await client.get(f"{C}/people/{p['id']}")).json()
    assert person["status"] == "paused" and person["paused_reason"] == "Respite stay", "the pause record stands"
    assert person["paused_until"] is not None
    # By hand it is refused for the same reason.
    r = await client.patch(f"{C}/people/{p['id']}", json={"status": "active"})
    assert r.status_code == 409, r.text
    # A new consent, and the next pass resumes them.
    await consent_to_monitoring(client, p["id"])
    out = await cycle.run_workspace(p["jp"], now + dt.timedelta(hours=2, minutes=5), rng=random.Random(1))
    assert out.resumed == 1
    assert (await client.get(f"{C}/people/{p['id']}")).json()["status"] == "active"
