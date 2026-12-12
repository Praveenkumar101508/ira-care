"""Shared wellness readings end to end, against a real PostgreSQL (D-142).

The person chooses what is shared; the phone (Health Connect) and the watch (blood oxygen) send
readings; only shared kinds are stored and shown, each with where it came from; only the person
themself can send from the phone; other families never see them; retention and erasure reach the
rows; and nothing about them opens an alert. Synthetic values only, no real person.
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

from tests.tenancy._care_fixtures import consent_to_monitoring, add_wearer, client, families, pool  # noqa: E402,F401

from care import checkin_cycle as cycle  # noqa: E402
from care import retention  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC).replace(microsecond=0)


async def _setup(client, fam) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    person = (await client.post(f"{C}/people", json={"display_name": "Test Person", "timezone": "UTC"})).json()
    await consent_to_monitoring(client, person['id'])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    person["h"] = {"X-Device-Token": paired["device_token"]}
    await add_wearer(client, fam, person["id"])
    return person


def _phone(*readings, app="Samsung Health") -> dict:
    return {"origin": "health_connect", "origin_app": app,
            "readings": [{"kind": k, "value": v, "recorded_at": (NOW - dt.timedelta(hours=h)).isoformat()} for k, v, h in readings]}


async def _count(fam, pid) -> int:
    jp = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    async with workspace_connection(jp) as conn:
        return await conn.fetchval("SELECT count(*) FROM care_health_readings WHERE person_id = $1", uuid.UUID(str(pid)))


async def test_nothing_is_shared_until_the_person_chooses_and_the_phone_is_told(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    client.act_as(fam, "wearer", "member")
    r = await client.post(f"{C}/people/{p['id']}/health", json=_phone(("steps", 4200, 1), ("spo2", 97, 2)))
    assert r.status_code == 200, r.text
    assert r.json() == {"stored": 0, "not_shared": ["spo2", "steps"], "shared": []}
    assert await _count(fam, p["id"]) == 0


async def test_the_person_chooses_and_only_the_chosen_kinds_are_stored_and_shown_with_their_source(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    client.act_as(fam, "wearer", "member")
    r = await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["steps", "spo2"]})
    assert r.status_code == 200, r.text
    r = await client.post(f"{C}/people/{p['id']}/health",
                          json=_phone(("steps", 4200, 1), ("spo2", 97, 2), ("heart_rate", 71, 1)))
    assert r.json() == {"stored": 2, "not_shared": ["heart_rate"], "shared": ["spo2", "steps"]}
    # Sent again: ignored, not duplicated.
    r = await client.post(f"{C}/people/{p['id']}/health", json=_phone(("steps", 4200, 1), ("spo2", 97, 2)))
    assert r.json()["stored"] == 0
    # The watch's blood oxygen is kept apart by its source.
    r = await client.post(f"{C}/devices/me/health", headers=p["h"],
                          json={"readings": [{"kind": "spo2", "value": 95, "recorded_at": NOW.isoformat()}]})
    assert r.json()["stored"] == 1
    client.act_as(fam, "admin", "workspace_admin")
    out = (await client.get(f"{C}/people/{p['id']}/health")).json()
    assert out["shared"] == ["spo2", "steps"] and set(out["kinds"]) == {"spo2", "steps"}
    assert out["kinds"]["spo2"]["latest"] == {"value": 95.0, "recorded_at": NOW.isoformat(), "source": "IRA watch"}
    assert "not for medical use" in out["kinds"]["spo2"]["note"]
    assert out["kinds"]["steps"]["latest"]["source"] == "Samsung Health via Health Connect"


async def test_a_kind_that_stops_being_shared_is_no_longer_stored_or_shown(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    client.act_as(fam, "wearer", "member")
    await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["steps", "spo2"]})
    await client.post(f"{C}/people/{p['id']}/health", json=_phone(("steps", 4200, 1), ("spo2", 97, 2)))
    await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["steps"]})
    r = await client.post(f"{C}/people/{p['id']}/health", json=_phone(("spo2", 96, 3)))
    assert r.json()["stored"] == 0 and r.json()["not_shared"] == ["spo2"]
    client.act_as(fam, "admin", "workspace_admin")
    out = (await client.get(f"{C}/people/{p['id']}/health")).json()
    assert out["shared"] == ["steps"] and "spo2" not in out["kinds"]
    assert (await client.get(f"{C}/people/{p['id']}/health/sharing")).json()["shared"] == ["steps"]
    # Every change is kept as a consent record.
    client.act_as(fam, "admin", "workspace_admin")
    kinds = [c["kind"] for c in (await client.get(f"{C}/people/{p['id']}/consents")).json()["consents"]]
    assert kinds.count("health_share_spo2") == 2


async def test_only_the_person_sends_from_the_phone_and_only_they_or_a_manager_choose(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    # A family member in the circle is not the person: they can neither send nor choose.
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people/{p['id']}/circle", json={
        "display_name": "Family", "role": "family", "relationship": "daughter", "user_id": str(fam["member"])})
    assert r.status_code in (200, 201), r.text
    client.act_as(fam, "member", "member")
    assert (await client.post(f"{C}/people/{p['id']}/health", json=_phone(("steps", 10, 1)))).status_code == 403
    assert (await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["steps"]})).status_code == 403
    # A manager is not the person either: a manager may record the person's choice, but not send readings.
    client.act_as(fam, "admin", "workspace_admin")
    assert (await client.post(f"{C}/people/{p['id']}/health", json=_phone(("steps", 10, 1)))).status_code == 403
    assert (await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["steps"]})).status_code == 200
    assert (await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["ecg"]})).status_code == 422


async def test_out_of_range_refuses_the_batch_and_only_a_paired_watch_can_send(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    client.act_as(fam, "wearer", "member")
    await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["spo2"]})
    r = await client.post(f"{C}/people/{p['id']}/health", json=_phone(("spo2", 97, 1), ("spo2", 40, 2)))
    assert r.status_code == 422
    assert await _count(fam, p["id"]) == 0
    body = {"readings": [{"kind": "spo2", "value": 97, "recorded_at": NOW.isoformat()}]}
    assert (await client.post(f"{C}/devices/me/health", json=body)).status_code == 401


async def test_another_family_cannot_see_or_send(client, families):
    fam, other = families["a"], families["b"]
    p = await _setup(client, fam)
    client.act_as(fam, "wearer", "member")
    await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["steps"]})
    await client.post(f"{C}/people/{p['id']}/health", json=_phone(("steps", 4200, 1)))
    client.act_as(other, "admin", "workspace_admin")
    assert (await client.get(f"{C}/people/{p['id']}/health")).status_code == 404
    client.act_as(other, "wearer", "member")
    assert (await client.post(f"{C}/people/{p['id']}/health", json=_phone(("steps", 1, 1)))).status_code == 404


async def test_low_blood_oxygen_opens_no_alert_and_retention_and_erasure_reach_the_rows(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    client.act_as(fam, "wearer", "member")
    await client.put(f"{C}/people/{p['id']}/health/sharing", json={"kinds": ["spo2", "heart_rate"]})
    r = await client.post(f"{C}/devices/me/health", headers=p["h"], json={"readings": [
        {"kind": "spo2", "value": 82, "recorded_at": NOW.isoformat()},
        {"kind": "heart_rate", "value": 190, "recorded_at": NOW.isoformat()}]})
    assert r.json()["stored"] == 2
    client.act_as(fam, "admin", "workspace_admin")
    assert (await client.get(f"{C}/alerts?open_only=true")).json()["alerts"] == []
    pid = uuid.UUID(p["id"])
    jp = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    async with workspace_connection(jp) as conn:
        await conn.execute("INSERT INTO care_health_readings (person_id, kind, value, unit, recorded_at, origin) "
                           "VALUES ($1, 'spo2', 97, '%', $2, 'ira_watch')", pid, NOW - dt.timedelta(days=400))
    out = await retention.run_workspace(jp, NOW)
    assert out.deleted.get("care_health_readings") == 1
    assert await _count(fam, pid) == 2
    assert (await client.delete(f"{C}/people/{pid}")).status_code in (200, 204)
    assert await _count(fam, pid) == 0
