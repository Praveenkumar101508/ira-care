"""Safety audit R20 (D-155): the all-day inactivity rule against a real PostgreSQL.

Injected readings stand in for the watch: zero steps every quarter of an hour for three hours
while the watch is on the wrist and syncing is an `inactivity` alert (urgent) told to the circle
at once; a movement reading resets it; a watch that has gone quiet is the offline rule's business (D-154);
at night nothing is raised unless the carer sets `night_inactivity_alert_minutes`; a period a
carer has dealt with is not raised again at once.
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

from tests.tenancy._care_fixtures import client, consent_to_monitoring, families, pool  # noqa: E402,F401

from care import checkin_cycle as cycle  # noqa: E402
from care import escalation, providers  # noqa: E402
from care import repository as repo  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
DAY = dt.datetime(2026, 11, 21, 14, 0, tzinfo=UTC)


async def _setup(client, fam, **settings) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": "Test Person", "preferred_name": "Tess", "timezone": "UTC"})
    person = r.json()
    await client.post(f"{C}/people/{person['id']}/circle", json={"display_name": "Family Member", "role": "family",
                      "user_id": str(fam["member"]), "phone": "+440000000001"})
    if settings:
        s = (await client.get(f"{C}/people/{person['id']}/settings")).json()
        body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
        body.update(settings)
        r = await client.put(f"{C}/people/{person['id']}/settings", json=body)
        assert r.status_code == 200, r.text
    await consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    device = dict(paired, person_id=uuid.UUID(person["id"]), id=uuid.UUID(paired["id"]))
    person["device"] = device
    person["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    return person


async def _still(p, now: dt.datetime, minutes: int, *, moved: tuple[int, float] | None = None,
                 synced_at: dt.datetime | None = None, on_wrist=True) -> None:
    """Zero-step readings every 15 minutes over the last `minutes`; `moved` is (minutes ago, steps).
    The watch's last sync is pinned to the scenario's clock."""
    readings = [{"kind": "steps", "value": 0, "unit": "", "recorded_at": now - dt.timedelta(minutes=m)}
                for m in range(0, minutes + 1, 15)]
    if moved is not None:
        readings.append({"kind": "steps", "value": moved[1], "unit": "", "recorded_at": now - dt.timedelta(minutes=moved[0])})
    await repo.record_report(p["jp"], p["device"], {"readings": readings, "battery_percent": 70, "on_wrist": on_wrist,
                                                    "background_sensor_permission": True})
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", p["device"]["id"], synced_at or now)


async def _kinds(p) -> list[tuple[str, str, str]]:
    async with workspace_connection(p["jp"]) as conn:
        rows = await conn.fetch("SELECT kind, severity, status FROM care_alerts WHERE person_id = $1 ORDER BY opened_at",
                                uuid.UUID(p["id"]))
    return [(r["kind"], r["severity"], r["status"]) for r in rows]


async def test_still_for_three_hours_by_day_is_one_urgent_alert_told_to_the_circle_at_once(client, families):
    p = await _setup(client, families["a"])
    await _still(p, DAY, 181)
    provider = providers.LogOnlyProvider()
    out = await escalation.run_workspace(p["jp"], DAY, provider=provider)
    assert [o["kind"] for o in out.opened] == ["inactivity"] and out.opened[0]["severity"] == "urgent"
    assert out.tiers_run == 1, "urgent: the chain starts at once"
    texts = [t for ch, _to, t in provider.log if ch == "sms"]
    assert texts and "No movement for 180 minutes" in texts[0] and "on my way" in texts[0]
    again = await escalation.run_workspace(p["jp"], DAY + dt.timedelta(minutes=1), provider=provider)
    assert again.alerts_opened == 0, "one open inactivity alert at a time"
    assert await _kinds(p) == [("inactivity", "urgent", "escalating")]


async def test_a_movement_reading_resets_the_count(client, families):
    p = await _setup(client, families["a"])
    await _still(p, DAY, 181, moved=(100, 30))
    out = await escalation.run_workspace(p["jp"], DAY, provider=providers.LogOnlyProvider())
    assert out.alerts_opened == 0 and await _kinds(p) == []


async def test_a_silent_watch_is_the_silence_rules_business_not_an_inactive_person(client, families):
    p = await _setup(client, families["a"])
    await _still(p, DAY, 181, synced_at=DAY - dt.timedelta(minutes=45))
    out = await escalation.run_workspace(p["jp"], DAY, provider=providers.LogOnlyProvider())
    # Forty-five minutes of silence is "IRA is offline" (D-154: `watch_offline` after 10 minutes, and
    # `no_sync` is not raised beside it for the same silence); it is never a still person.
    assert [o["kind"] for o in out.opened] == ["watch_offline"]
    # Off the wrist for three hours: the off-wrist notice, never an inactivity SOS.
    q = await _setup(client, families["b"])
    await _still(q, DAY, 181, on_wrist=False)
    out = await escalation.run_workspace(q["jp"], DAY, provider=providers.LogOnlyProvider())
    assert "inactivity" not in [o["kind"] for o in out.opened]


async def test_at_night_the_rule_is_off_by_default_and_a_carer_can_turn_it_on(client, families):
    night = dt.datetime(2026, 11, 21, 3, 0, tzinfo=UTC)
    p = await _setup(client, families["a"])
    await _still(p, night, 300)
    out = await escalation.run_workspace(p["jp"], night, provider=providers.LogOnlyProvider())
    assert out.alerts_opened == 0 and await _kinds(p) == []
    client.act_as(families["a"], "admin", "workspace_admin")
    s = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    assert (await client.put(f"{C}/people/{p['id']}/settings", json=dict(body, night_inactivity_alert_minutes=20))).status_code == 422
    assert (await client.put(f"{C}/people/{p['id']}/settings", json=dict(body, inactivity_alert_minutes=10))).status_code == 422
    r = await client.put(f"{C}/people/{p['id']}/settings", json=dict(body, night_inactivity_alert_minutes=120))
    assert r.status_code == 200 and r.json()["night_inactivity_alert_minutes"] == 120 and r.json()["inactivity_alert_minutes"] == 180
    out = await escalation.run_workspace(p["jp"], night, provider=providers.LogOnlyProvider())
    assert [o["kind"] for o in out.opened] == ["inactivity"]
    assert "quiet hours" in (await repo.list_alerts(p["jp"], person_id=uuid.UUID(p["id"]), open_only=True, limit=5))[0]["details"]["summary"]


async def test_a_period_a_carer_dealt_with_is_not_raised_again_at_once(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    await _still(p, DAY, 181)
    out = await escalation.run_workspace(p["jp"], DAY, provider=providers.LogOnlyProvider())
    alert_id = out.opened[0]["id"]
    client.act_as(fam, "member", "member")
    r = await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "Reading in her chair; all well.", "outcome": "all_well"})
    assert r.status_code == 200
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_alerts SET resolved_at = $2 WHERE id = $1", uuid.UUID(str(alert_id)), DAY + dt.timedelta(minutes=2))
    await _still(p, DAY + dt.timedelta(minutes=5), 190)
    out = await escalation.run_workspace(p["jp"], DAY + dt.timedelta(minutes=5), provider=providers.LogOnlyProvider())
    assert out.alerts_opened == 0, "the carer has just looked at this still period"
    # Three more hours of stillness after the carer looked is a new period.
    later = DAY + dt.timedelta(minutes=2 + 181)
    await _still(p, later, 190)
    out = await escalation.run_workspace(p["jp"], later, provider=providers.LogOnlyProvider())
    assert [o["kind"] for o in out.opened] == ["inactivity"]
