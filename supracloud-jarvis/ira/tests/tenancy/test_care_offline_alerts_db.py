"""Safety audit R1, R8, R17, R18 (D-154) against a real PostgreSQL: the server notices when IRA is
offline on a watch and tells staff as well as family; two battery levels and the charger; a watch
that says it has no network or SIM; many watches in one home going quiet at once.

Failure injection: the watch's last report is at the real clock (`record_report` writes
`last_sync_at = NOW()`), and the monitoring pass is run with a `now` that many minutes later.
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
from care import escalation, monitoring, providers, repository as repo  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc


async def _person(client, fam, name: str, *, tier2: bool = True, **settings) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    person = (await client.post(f"{C}/people", json={"display_name": name, "timezone": "UTC"})).json()
    await client.post(f"{C}/people/{person['id']}/circle", json={
        "display_name": f"{name}'s daughter", "role": "family", "tier": 1, "user_id": str(fam["member"]), "phone": "+440000000001"})
    if tier2:
        await client.post(f"{C}/people/{person['id']}/circle", json={
            "display_name": "Night staff", "role": "care_organisation", "tier": 2, "phone": "+440000000003"})
    s = (await client.get(f"{C}/people/{person['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    body.update(settings)
    r = await client.put(f"{C}/people/{person['id']}/settings", json=body)
    assert r.status_code == 200, r.text
    await consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    device = dict(paired, person_id=uuid.UUID(person["id"]), id=uuid.UUID(paired["id"]))
    person["device"], person["token"] = device, paired["device_token"]
    person["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    return person


def _report(**state) -> dict:
    return {"readings": [], "battery_percent": 70, "on_wrist": True, "background_sensor_permission": True, **state}


async def _alerts(jp, person_id):
    async with workspace_connection(jp) as conn:
        rows = await conn.fetch("SELECT * FROM care_alerts WHERE person_id = $1 ORDER BY opened_at", person_id)
        out = []
        for r in rows:
            d = dict(r)
            d["attempts"] = [dict(a) for a in await conn.fetch(
                "SELECT tier, channel, outcome FROM care_alert_attempts WHERE alert_id = $1 ORDER BY attempted_at, tier", r["id"])]
            out.append(d)
        return out


def _details(alert) -> dict:
    import json
    d = alert["details"]
    return json.loads(d) if isinstance(d, str) else dict(d)


# ── R1: IRA offline ─────────────────────────────────────────────────────────────

async def test_a_silent_watch_opens_exactly_one_escalating_alert_that_reaches_staff(client, families):
    """Silent for offline_alert_minutes + 1: one `watch_offline` alert, urgent, in the person's name;
    told to tier 1, then to tier 2 after ack_wait; never a second one and never `no_sync` beside it."""
    fam = families["a"]
    p = await _person(client, fam, "Tess Example")
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    provider = providers.LogOnlyProvider()
    base = dt.datetime.now(UTC)
    await repo.record_report(jp, device, _report())
    async with workspace_connection(jp) as conn:
        # The report syncs at the real clock, a moment after `base`; pin it so the minutes are exact.
        await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", device["id"], base)
    quiet = await escalation.run_workspace(jp, base + dt.timedelta(minutes=9), provider=provider)
    assert quiet.alerts_opened == 0, "under the limit: nothing"
    out = await escalation.run_workspace(jp, base + dt.timedelta(minutes=11), provider=provider)
    assert [o["kind"] for o in out.opened] == ["watch_offline"] and out.tiers_run == 1
    alerts = await _alerts(jp, pid)
    assert len(alerts) == 1
    a = alerts[0]
    assert a["kind"] == "watch_offline" and a["severity"] == "urgent" and a["status"] == "escalating" and a["current_tier"] == 1
    assert _details(a)["summary"] == "IRA is offline on Tess Example's watch: nothing has been heard from it for 11 minutes."
    assert a["next_action_at"] is not None, "it escalates: a notice would have NULL here"
    # The next minutes open nothing more: one open alert per kind, and no_sync is not raised beside it.
    again = await escalation.run_workspace(jp, base + dt.timedelta(minutes=12), provider=provider)
    assert again.alerts_opened == 0 and again.tiers_run == 0
    # ack_wait (5 min) later with no acknowledgement: tier 2, the care organisation, is told.
    staff = await escalation.run_workspace(jp, base + dt.timedelta(minutes=17), provider=provider)
    assert staff.tiers_run == 1 and staff.alerts_opened == 0
    a = (await _alerts(jp, pid))[0]
    assert a["current_tier"] == 2 and a["status"] == "escalating"
    tiers = {att["tier"] for att in a["attempts"]}
    assert {1, 2} <= tiers
    # Long past the old sync limit: still one alert for this person, of this kind.
    later = await escalation.run_workspace(jp, base + dt.timedelta(minutes=45), provider=provider)
    assert later.alerts_opened == 0
    alerts = await _alerts(jp, pid)
    assert [x["kind"] for x in alerts] == ["watch_offline"], "no `no_sync` for the same silence"
    title, body = escalation.alert_text({"display_name": "Tess Example"}, dict(alerts[0], details=_details(alerts[0])), 2)
    assert "IRA is offline on Tess Example's watch" in body and "I'm on my way" in body
    assert monitoring.no_diagnosis_words(title + body)


async def test_the_watch_coming_back_is_noted_on_the_alert_and_a_person_closes_it(client, families):
    fam = families["a"]
    p = await _person(client, fam, "Tess Example")
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    base = dt.datetime.now(UTC)
    await repo.record_report(jp, device, _report())
    await escalation.run_workspace(jp, base + dt.timedelta(minutes=11), provider=providers.LogOnlyProvider())
    assert [a["kind"] for a in await _alerts(jp, pid)] == ["watch_offline"]
    back = base + dt.timedelta(minutes=20)
    await repo.record_report(jp, device, _report(now=back))
    a = (await _alerts(jp, pid))[0]
    d = _details(a)
    assert d["note"] == "watch back online" and d["back_online_at"] == back.isoformat() and d["auto_resolved"] is False
    assert a["status"] == "escalating" and a["resolved_at"] is None, "not closed silently: a person closes it"
    # A later report does not rewrite the note.
    await repo.record_report(jp, device, _report(now=back + dt.timedelta(minutes=1)))
    assert _details((await _alerts(jp, pid))[0])["back_online_at"] == back.isoformat()


async def test_auto_resolve_offline_closes_the_alert_with_the_outcome_written_down(client, families):
    fam = families["a"]
    p = await _person(client, fam, "Tess Example", auto_resolve_offline=True)
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    base = dt.datetime.now(UTC)
    await repo.record_report(jp, device, _report())
    await escalation.run_workspace(jp, base + dt.timedelta(minutes=11), provider=providers.LogOnlyProvider())
    back = base + dt.timedelta(minutes=20)
    await repo.record_report(jp, device, _report(now=back))
    a = (await _alerts(jp, pid))[0]
    assert a["kind"] == "watch_offline" and a["status"] == "resolved" and a["resolved_at"] == back
    assert a["next_action_at"] is None and "auto_resolve_offline" in a["resolution"]
    assert _details(a)["auto_resolved"] is True


async def test_the_offline_severity_and_limit_are_the_persons_settings(client, families):
    fam = families["a"]
    p = await _person(client, fam, "Tess Example", offline_alert_minutes=60, offline_alert_severity="notice")
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    base = dt.datetime.now(UTC)
    await repo.record_report(jp, device, _report())
    provider = providers.LogOnlyProvider()
    out = await escalation.run_workspace(jp, base + dt.timedelta(minutes=45), provider=provider)
    assert [o["kind"] for o in out.opened] == ["no_sync"], "the old notice still serves a longer offline limit"
    out = await escalation.run_workspace(jp, base + dt.timedelta(minutes=61), provider=provider)
    assert [(o["kind"], o["severity"]) for o in out.opened] == [("watch_offline", "notice")]
    assert out.notices == 1
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.put(f"{C}/people/{p['id']}/settings", json={"offline_alert_minutes": 0})
    assert r.status_code == 422, "the range is 1 to 1440"


# ── R8: battery ──────────────────────────────────────────────────────────────────

async def test_battery_31_29_14_raises_the_warning_then_the_alert_once_each(client, families):
    fam = families["a"]
    p = await _person(client, fam, "Tess Example")
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    provider = providers.LogOnlyProvider()
    for pct, expect in ((31, []), (29, ["low_battery_warning"]), (29, []), (14, ["low_battery"]), (14, []), (12, [])):
        await repo.record_report(jp, device, _report(battery_percent=pct))
        out = await escalation.run_workspace(jp, dt.datetime.now(UTC), provider=provider)
        assert [o["kind"] for o in out.opened] == expect, (pct, out.opened)
    alerts = await _alerts(jp, pid)
    assert [(a["kind"], a["severity"]) for a in alerts] == [("low_battery_warning", "notice"), ("low_battery", "urgent")]
    warn, low = alerts
    assert warn["next_action_at"] is None and warn["current_tier"] == 1, "the warning is told to tier 1 once"
    assert low["status"] == "escalating" and low["next_action_at"] is not None, "the alert escalates to staff"
    assert _details(warn)["summary"] == "The watch battery is at 29 % (warning under 30 %)."
    assert _details(low)["summary"] == "The watch battery is at 14 % (alert under 15 %)."


async def test_a_charging_watch_raises_no_battery_alert_and_the_levels_are_settings(client, families):
    fam = families["a"]
    p = await _person(client, fam, "Tess Example")
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    provider = providers.LogOnlyProvider()
    await repo.record_report(jp, device, _report(battery_percent=14, charging=True))
    out = await escalation.run_workspace(jp, dt.datetime.now(UTC), provider=provider)
    assert out.alerts_opened == 0
    async with workspace_connection(jp) as conn:
        assert await conn.fetchval("SELECT charging FROM care_devices WHERE id = $1", device["id"]) is True
    await repo.record_report(jp, device, _report(battery_percent=14, charging=False))
    out = await escalation.run_workspace(jp, dt.datetime.now(UTC), provider=provider)
    assert [o["kind"] for o in out.opened] == ["low_battery"]
    q = await _person(client, fam, "Quiet Example", battery_warn_percent=50, battery_alert_percent=40,
                      battery_alert_severity="notice")
    await repo.record_report(q["jp"], q["device"], _report(battery_percent=39))
    out = await escalation.run_workspace(q["jp"], dt.datetime.now(UTC), provider=provider)
    assert [(o["kind"], o["severity"]) for o in out.opened] == [("low_battery", "notice")]


# ── R17: connectivity ────────────────────────────────────────────────────────────

async def test_no_network_or_no_sim_for_too_long_is_a_connectivity_notice_and_clears_when_back(client, families):
    fam = families["a"]
    # Both people here have a long offline limit, so that the minutes of silence the scenario needs
    # (the pass runs for the whole workspace) do not open `watch_offline` beside the notice under test.
    p = await _person(client, fam, "Tess Example", offline_alert_minutes=120)
    jp, device, pid = p["jp"], p["device"], uuid.UUID(p["id"])
    provider = providers.LogOnlyProvider()
    base = dt.datetime.now(UTC)
    lost = base - dt.timedelta(minutes=31)
    await repo.record_report(jp, device, _report(network="none", sim_state="ready", now=lost))
    async with workspace_connection(jp) as conn:
        row = await conn.fetchrow("SELECT network, sim_state, connectivity_lost_at FROM care_devices WHERE id = $1", device["id"])
    assert (row["network"], row["sim_state"], row["connectivity_lost_at"]) == ("none", "ready", lost)
    # A report that says nothing about the network keeps the time it was lost.
    await repo.record_report(jp, device, _report(now=lost + dt.timedelta(minutes=5)))
    async with workspace_connection(jp) as conn:
        assert await conn.fetchval("SELECT connectivity_lost_at FROM care_devices WHERE id = $1", device["id"]) == lost
    out = await escalation.run_workspace(jp, base, provider=provider)
    assert [(o["kind"], o["severity"]) for o in out.opened] == [("connectivity_failure", "notice")]
    a = (await _alerts(jp, pid))[0]
    assert "no mobile network for 31 minutes" in _details(a)["summary"]
    # Back on the network: the time is cleared, and nothing more opens.
    await repo.record_report(jp, device, _report(network="cellular", now=base))
    async with workspace_connection(jp) as conn:
        assert await conn.fetchval("SELECT connectivity_lost_at FROM care_devices WHERE id = $1", device["id"]) is None
    assert (await escalation.run_workspace(jp, base + dt.timedelta(minutes=1), provider=provider)).alerts_opened == 0
    # No SIM, on Wi-Fi: the same notice, saying so; under the limit nothing.
    q = await _person(client, fam, "Quiet Example", offline_alert_minutes=120)
    await repo.record_report(q["jp"], q["device"], _report(network="wifi", sim_state="absent", now=base - dt.timedelta(minutes=10)))
    assert (await escalation.run_workspace(q["jp"], base, provider=provider)).alerts_opened == 0
    out = await escalation.run_workspace(q["jp"], base + dt.timedelta(minutes=21), provider=provider)
    assert [o["kind"] for o in out.opened] == ["connectivity_failure"]
    assert "no SIM card" in _details((await _alerts(q["jp"], uuid.UUID(q["id"])))[0])["summary"]
    # The report route accepts the new fields and refuses a value off the list.
    r = await client.post(f"{C}/devices/me/report", json={"readings": [], "network": "wifi", "sim_state": "ready", "charging": True},
                          headers={"X-Device-Token": p["token"]})
    assert r.status_code == 200, r.text
    r = await client.post(f"{C}/devices/me/report", json={"readings": [], "network": "carrier pigeon"},
                          headers={"X-Device-Token": p["token"]})
    assert r.status_code == 422


# ── R18: many watches ────────────────────────────────────────────────────────────

async def test_three_watches_silent_at_once_is_one_fleet_alert_for_the_workspace(client, families, monkeypatch):
    monkeypatch.delenv("IRA_CARE_FLEET_OFFLINE_THRESHOLD", raising=False)
    monkeypatch.delenv("IRA_CARE_FLEET_OFFLINE_WINDOW_MINUTES", raising=False)
    fam = families["a"]
    people = [await _person(client, fam, name) for name in ("Ann Example", "Bert Example")]
    jp = people[0]["jp"]
    provider = providers.LogOnlyProvider()
    base = dt.datetime.now(UTC)
    for p in people:
        await repo.record_report(jp, p["device"], _report())
    two = await escalation.run_workspace(jp, base + dt.timedelta(minutes=12), provider=provider)
    assert sorted(o["kind"] for o in two.opened) == ["watch_offline", "watch_offline"], "two is not a fleet"
    # The third watch is paired and reports now (a watch counts from its pairing, so it is paired here,
    # not before the pass above); it goes quiet last.
    people.append(await _person(client, fam, "Cara Example"))
    await repo.record_report(jp, people[2]["device"], _report())
    three = await escalation.run_workspace(jp, base + dt.timedelta(minutes=13), provider=provider)
    assert sorted(o["kind"] for o in three.opened) == ["fleet_offline", "watch_offline"]
    async with workspace_connection(jp) as conn:
        fleet = [dict(r) for r in await conn.fetch("SELECT * FROM care_alerts WHERE kind = 'fleet_offline'")]
    assert len(fleet) == 1 and fleet[0]["severity"] == "urgent" and fleet[0]["status"] == "escalating"
    assert fleet[0]["person_id"] == uuid.UUID(people[2]["id"]), "on the record of the person whose watch went quiet last"
    d = _details(fleet[0])
    assert d["fleet"] is True and d["count"] == 3 and d["threshold"] == 3 and d["window_minutes"] == 15
    assert sorted(x["display_name"] for x in d["affected"]) == ["Ann Example", "Bert Example", "Cara Example"]
    assert d["summary"].startswith("IRA is offline on 3 watches at once (")
    title, body = escalation.alert_text({"display_name": "Cara Example"}, dict(fleet[0], details=_details(fleet[0])), 1)
    assert title == "IRA CARE alert: several watches are offline at once" and "Cara Example's watch is one of them" in body
    # Later passes: no second fleet alert while this one is unresolved.
    again = await escalation.run_workspace(jp, base + dt.timedelta(minutes=20), provider=provider)
    assert again.alerts_opened == 0
    async with workspace_connection(jp) as conn:
        assert await conn.fetchval("SELECT count(*) FROM care_alerts WHERE kind = 'fleet_offline'") == 1


async def test_the_fleet_rule_needs_the_watches_to_go_quiet_together_and_ignores_the_sample_watch(client, families, monkeypatch):
    monkeypatch.delenv("IRA_CARE_FLEET_OFFLINE_THRESHOLD", raising=False)
    fam = families["b"]
    people = [await _person(client, fam, name) for name in ("Dan Example", "Eve Example", "Fay Example")]
    jp = people[0]["jp"]
    base = dt.datetime.now(UTC)
    for p in people:
        await repo.record_report(jp, p["device"], _report())
    from care import sample_data
    async with workspace_connection(jp) as conn:
        # One went quiet an hour earlier than the others: not "at once".
        await conn.execute("UPDATE care_devices SET last_sync_at = last_sync_at - interval '60 minutes' WHERE id = $1",
                           people[0]["device"]["id"])
    out = await escalation.run_workspace(jp, base + dt.timedelta(minutes=12), provider=providers.LogOnlyProvider())
    assert sorted(o["kind"] for o in out.opened) == ["watch_offline"] * 3
    async with workspace_connection(jp) as conn:
        await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", people[0]["device"]["id"], base)
        await conn.execute("UPDATE care_devices SET app_version = $2 WHERE id = $1", people[1]["device"]["id"],
                           sample_data.SAMPLE_APP_VERSION)
    out = await escalation.run_workspace(jp, base + dt.timedelta(minutes=13), provider=providers.LogOnlyProvider())
    assert out.alerts_opened == 0, "the demo seed's sample watch is not counted: two real watches are not a fleet"
    monkeypatch.setenv("IRA_CARE_FLEET_OFFLINE_THRESHOLD", "2")
    out = await escalation.run_workspace(jp, base + dt.timedelta(minutes=14), provider=providers.LogOnlyProvider())
    assert [o["kind"] for o in out.opened] == ["fleet_offline"], "the threshold is the deployment's setting"
