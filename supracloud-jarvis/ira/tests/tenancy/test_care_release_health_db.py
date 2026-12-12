"""Release health against a real database (risk R2, docs/safety/RISK_AUDIT.md; care/release_health.py).

The server never knows which version a watch *will* run; it sees the version in each report. The
first time a (watch, version) pair is seen is kept in `job_runs` as a `care_release_sighting` row
(no new table: this fix ships no migration), so "went silent within two hours of first reporting
the new version" survives a restart of the server. `ops.status` carries the view for the caller's
workspace; the operator console's fleet carries it for every organisation.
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

from care import ops, release_health  # noqa: E402
from care import repository as repo  # noqa: E402
from care.checkin_cycle import job_principal  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402
from scripts import deployment_admin as operator_tool  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc


def _version() -> str:
    """Unique per test: sightings outlive the test families, so a fixed string would count old runs."""
    return "9.9.0-" + uuid.uuid4().hex[:8]


async def _watches(client, fam, n: int, version: str) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": "Release Probe Person", "preferred_name": "Rel", "timezone": "UTC"})
    person = r.json()
    await consent_to_monitoring(client, person["id"])   # no watch without the person's consent (D-157)
    devices = []
    for _ in range(n):
        r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
        paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"], "app_version": version})).json()
        device = dict(paired); device["person_id"] = uuid.UUID(person["id"]); device["id"] = uuid.UUID(paired["id"])
        devices.append(device)
    return {"person": person, "devices": devices, "jp": job_principal(fam["tenant_id"], fam["workspace_id"])}


async def _sightings(version: str) -> int:
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        return await conn.fetchval("SELECT count(*) FROM job_runs WHERE job = $1 AND detail->>'app_version' = $2",
                                   release_health.SIGHTING_JOB, version)
    finally:
        await conn.close()


async def test_a_new_version_whose_watches_go_quiet_raises_the_stop_signal(client, families, pool, monkeypatch):
    """Failure injection: three watches report a new version and are never heard from again."""
    monkeypatch.setenv("IRA_CARE_RELEASE_SILENT_THRESHOLD", "2")
    VERSION = _version()
    fam = families["a"]
    setup = await _watches(client, fam, 3, VERSION)
    now = dt.datetime.now(UTC)
    async with workspace_connection(setup["jp"]) as conn:
        first = await ops.status(conn, now, alert=False)
    mine = [v for v in first["release_health"]["versions"] if v["app_version"] == VERSION]
    assert len(mine) == 1 and mine[0]["watches"] == 3 and mine[0]["platform"] == "wearos"
    assert mine[0]["first_seen"] == now.isoformat(), "first seen when the server first saw it"
    assert await _sightings(VERSION) == 3, "one durable sighting per watch and version"
    # Freshly paired, never synced: silent, but within the window the signal has not fired yet.
    assert mine[0]["silent"] == 3
    # Two hours on, still nothing: more than the threshold went silent right after the new version.
    later = now + dt.timedelta(hours=2)
    async with workspace_connection(setup["jp"]) as conn:
        quiet = await ops.status(conn, later, alert=False)
    mine = [v for v in quiet["release_health"]["versions"] if v["app_version"] == VERSION][0]
    assert mine["silent_after_update"] == 3 and quiet["release_health"]["new_version_silent_watches"] is True
    assert await _sightings(VERSION) == 3, "a second look records nothing new"
    # One of them speaks: two silent is the threshold, not over it, and the signal clears.
    await repo.record_report(setup["jp"], setup["devices"][0], {
        "readings": [{"kind": "steps", "value": 3, "unit": "", "recorded_at": later}],
        "battery_percent": 70, "on_wrist": True, "background_sensor_permission": True, "app_version": VERSION, "now": later})
    async with workspace_connection(setup["jp"]) as conn:
        # The report stamps last_sync_at with the database's own clock; the test runs two hours
        # ahead of it, so the stamp is moved onto the test's clock.
        await conn.execute("UPDATE care_devices SET last_sync_at = $2 WHERE id = $1", setup["devices"][0]["id"], later)
        better = await ops.status(conn, later, alert=False)
    mine = [v for v in better["release_health"]["versions"] if v["app_version"] == VERSION][0]
    assert mine["silent_after_update"] == 2 and better["release_health"]["new_version_silent_watches"] is False
    # The settings are the operator's: a threshold of one would have kept the signal on.
    monkeypatch.setenv("IRA_CARE_RELEASE_SILENT_THRESHOLD", "1")
    async with workspace_connection(setup["jp"]) as conn:
        strict = await ops.status(conn, later, alert=False)
    assert strict["release_health"]["new_version_silent_watches"] is True and strict["release_health"]["silent_threshold"] == 1
    # Another organisation sees none of these watches.
    other = job_principal(families["b"]["tenant_id"], families["b"]["workspace_id"])
    async with workspace_connection(other) as conn:
        theirs = await ops.status(conn, later, alert=False)
    assert all(v["app_version"] != VERSION for v in theirs["release_health"]["versions"])
    assert theirs["release_health"]["new_version_silent_watches"] is False


async def test_a_watch_that_changes_version_gets_a_new_sighting_and_the_old_one_stays(client, families, pool):
    VERSION = _version()
    fam = families["b"]
    setup = await _watches(client, fam, 1, VERSION)
    now = dt.datetime.now(UTC)
    async with workspace_connection(setup["jp"]) as conn:
        await ops.status(conn, now, alert=False)
    later = now + dt.timedelta(minutes=5)
    await repo.record_report(setup["jp"], setup["devices"][0], {
        "readings": [{"kind": "steps", "value": 3, "unit": "", "recorded_at": later}],
        "battery_percent": 70, "on_wrist": True, "background_sensor_permission": True, "app_version": VERSION + ".1", "now": later})
    async with workspace_connection(setup["jp"]) as conn:
        report = await ops.status(conn, later, alert=False)
        seen = await release_health.first_seen(conn)
    device_id = str(setup["devices"][0]["id"])
    assert seen[(device_id, VERSION)] == now and seen[(device_id, VERSION + ".1")] == later
    by = {v["app_version"]: v for v in report["release_health"]["versions"]}
    assert by[VERSION + ".1"]["watches"] == 1 and VERSION not in by, "the view counts the version each watch runs now"


async def test_the_operator_fleet_carries_release_health_across_organisations(client, families, pool):
    from api.middleware.workspace import require_tenant_principal
    from core.editions import EDITION_CLOUD
    from core.identity import Principal

    VERSION = _version()
    await _watches(client, families["a"], 1, VERSION)
    await _watches(client, families["b"], 2, VERSION)
    client.app.dependency_overrides[require_tenant_principal] = lambda: client.principal
    admin = await asyncpg.connect(ADMIN_DSN)
    op = uuid.uuid4()
    try:
        await admin.execute("INSERT INTO users (id, email, display_name, status) VALUES ($1, $2, 'ira ops', 'active')",
                            op, f"ops-{op.hex[:8]}@example.invalid")
        await operator_tool.grant(admin, op, "release health probe")
        client.principal = Principal(user_id=op, tenant_id=families["b"]["tenant_id"], session_id=uuid.uuid4(), edition=EDITION_CLOUD)
        r = await client.get(f"{C}/operator/fleet")
        assert r.status_code == 200, r.text
        out = r.json()
        mine = [v for v in out["release_health"]["versions"] if v["app_version"] == VERSION]
        assert len(mine) == 1 and mine[0]["watches"] == 3, "both organisations' watches, one row per version"
        assert set(out["release_health"]) >= {"versions", "new_version_silent_watches", "silent_threshold", "silent_window_s"}
        assert "person_id" not in r.text and "Release Probe Person" not in r.text
        r = await client.get(f"{C}/operator/updates")
        assert r.status_code == 200 and [v for v in r.json()["release_health"]["versions"] if v["app_version"] == VERSION]
    finally:
        await admin.execute("RESET ROLE")
        await admin.execute("DELETE FROM operator_access_log WHERE operator_user_id = $1", op)
        await admin.execute("DELETE FROM deployment_administrators WHERE user_id = $1", op)
        await admin.execute("DELETE FROM users WHERE id = $1", op)
        await admin.close()
        client.app.dependency_overrides.pop(require_tenant_principal, None)


async def test_a_connection_without_a_workspace_sees_no_watches_and_does_not_fail(pool):
    """`/health/jobs` calls ops.status on a plain pool connection: nothing to see, nothing to break."""
    async with pool.acquire() as conn:
        report = await ops.status(conn, dt.datetime.now(UTC), alert=False)
    assert report["release_health"]["versions"] == [] and report["release_health"]["new_version_silent_watches"] is False
