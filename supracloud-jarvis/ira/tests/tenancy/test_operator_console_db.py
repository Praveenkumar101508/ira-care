"""The operator console against a real database (Task 2, D-137, migration 124, care/operator.py).

Who: only an account with a live deployment-administrator grant. A care manager, coordinator,
carer, viewer, the person themself, a tenant owner, a principal flagged as the deployment owner and
an account without the grant are all refused on every route and leave no audit row.
What: aggregates across both test families, with no person's name; a support lookup needs a reason
and stores only the hash of what was typed; every answered call leaves exactly one audit row.
"""
from __future__ import annotations

import os
import uuid
from dataclasses import replace

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import consent_to_monitoring, _principal, client, families, pool  # noqa: E402,F401

from care import operator  # noqa: E402
from scripts import deployment_admin as operator_tool  # noqa: E402

C = "/api/v1/care"
ROUTES = ("organisations", "fleet", "health", "updates", "audit")
REASON = "support ticket 4321: the home says no watch has synced since Monday"
PERSON = "Operator Probe Person"


@pytest.fixture
async def admins(client, families):
    """An operator's grant for a fresh account that belongs to neither family."""
    from api.middleware.workspace import require_tenant_principal

    client.app.dependency_overrides[require_tenant_principal] = lambda: client.principal
    conn = await asyncpg.connect(ADMIN_DSN)
    made: list[uuid.UUID] = []

    async def new(grant: bool = True) -> uuid.UUID:
        uid = uuid.uuid4()
        await conn.execute("INSERT INTO users (id, email, display_name, status) VALUES ($1, $2, 'ira ops', 'active')",
                           uid, f"ops-{uid.hex[:8]}@example.invalid")
        made.append(uid)
        if grant:
            await operator_tool.grant(conn, uid, "console on-call")
        return uid
    try:
        yield new
    finally:
        await conn.execute("RESET ROLE")
        await conn.execute("DELETE FROM operator_access_log WHERE operator_user_id = ANY($1::uuid[])", made)
        await conn.execute("DELETE FROM deployment_administrators WHERE user_id = ANY($1::uuid[])", made)
        await conn.execute("DELETE FROM users WHERE id = ANY($1::uuid[])", made)
        await conn.close()


def act_as(client, families, uid: uuid.UUID):
    """Signed in as an ordinary account of family b's tenant, with no workspace and no roles."""
    from core.editions import EDITION_CLOUD
    from core.identity import Principal
    client.principal = Principal(user_id=uid, tenant_id=families["b"]["tenant_id"], session_id=uuid.uuid4(), edition=EDITION_CLOUD)
    return client


async def _audit_rows(uid: uuid.UUID) -> list:
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        return await conn.fetch("SELECT page, action, reason, query_hash, tenant_ids, detail FROM operator_access_log "
                                "WHERE operator_user_id = $1 ORDER BY at", uid)
    finally:
        await conn.close()


async def _a_person_with_a_watch(client, fam) -> str:
    client.act_as(fam, "admin", "workspace_admin")
    person = (await client.post(f"{C}/people", json={"display_name": PERSON, "timezone": "UTC"})).json()
    await consent_to_monitoring(client, person['id'])
    code = (await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})).json()["pairing_code"]
    r = await client.post(f"{C}/devices/pair", json={"pairing_code": code})
    assert r.status_code in (200, 201), r.text
    return person["id"]


async def test_no_care_or_tenant_role_is_an_operator(client, families, admins):
    fam = families["a"]
    ungranted = await admins(grant=False)
    callers = [
        ("care manager", _principal(fam, "admin", "workspace_admin")),
        ("carer", _principal(fam, "member", "member")),
        ("viewer", _principal(fam, "viewer", "viewer")),
        ("the person themself", _principal(fam, "wearer", "member")),
        ("tenant owner, no workspace", _principal(fam, "admin", "workspace_admin").without_workspace()),
        ("deployment owner flag", replace(_principal(fam, "admin", "workspace_admin"), is_owner=True,
                                          roles=frozenset({"primary_owner"}))),
        ("an account with no grant", act_as(client, families, ungranted).principal),
    ]
    for who, principal in callers:
        client.principal = principal
        for route in ROUTES:
            r = await client.get(f"{C}/operator/{route}")
            assert r.status_code == 403, f"{who} reached {route}: {r.status_code} {r.text}"
            assert "This needs a deployment administrator." in r.text, r.text
            assert "organisations" not in r.text and "watches" not in r.text
        r = await client.post(f"{C}/operator/support/lookups", json={"query": "careapi", "reason": REASON})
        assert r.status_code == 403, f"{who} could look up: {r.text}"
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        assert await conn.fetchval("SELECT count(*) FROM operator_access_log WHERE operator_user_id = ANY($1::uuid[])",
                                   [p.user_id for _w, p in callers]) == 0
    finally:
        await conn.close()


async def test_a_coordinator_is_refused_too(client, families, admins):
    fam = families["a"]
    from core.identity.db_context import workspace_connection
    from care import deviceadmin
    async with workspace_connection(deviceadmin.target_principal(fam["tenant_id"], fam["workspace_id"])) as conn:
        await conn.execute("INSERT INTO care_staff_designations (user_id, designation) VALUES ($1, 'coordinator') ON CONFLICT DO NOTHING",
                           fam["member"])
    client.principal = _principal(fam, "member", "member")
    r = await client.get(f"{C}/operator/organisations")
    assert r.status_code == 403


async def test_an_operator_sees_every_organisation_as_numbers_only(client, families, admins):
    await _a_person_with_a_watch(client, families["a"])
    op = await admins()
    act_as(client, families, op)
    r = await client.get(f"{C}/operator/organisations")
    assert r.status_code == 200, r.text
    out = r.json()
    ids = {o["tenant_id"] for o in out["organisations"]}
    assert {str(families["a"]["tenant_id"]), str(families["b"]["tenant_id"])} <= ids
    a = next(o for o in out["organisations"] if o["tenant_id"] == str(families["a"]["tenant_id"]))
    team = a["workspaces"][0]
    assert team["people"]["active"] >= 1 and team["watches"]["paired"] >= 1
    assert team["staff"].get("workspace_admin", 0) >= 0 and "alerts" in team
    assert PERSON not in r.text, "a person's name reached the operator console"
    assert out["totals"]["organisations"] == len(out["organisations"])
    rows = await _audit_rows(op)
    assert [(x["page"], x["action"]) for x in rows] == [("organisations", "view")]
    assert families["a"]["tenant_id"] in rows[0]["tenant_ids"]


async def test_the_fleet_names_the_care_team_and_never_the_person(client, families, admins):
    await _a_person_with_a_watch(client, families["b"])
    op = await admins()
    act_as(client, families, op)
    r = await client.get(f"{C}/operator/fleet")
    assert r.status_code == 200, r.text
    out = r.json()
    mine = [w for w in out["watches"] if w["organisation"].startswith("careapi-b")]
    assert mine and mine[0]["status"] == "paired" and mine[0]["care_team"] == "Default"
    assert "person_id" not in r.text and PERSON not in r.text
    assert out["summary"]["paired"] >= 1
    # Freshly paired, never synced: on the list as not synced, so the fleet page shows it first.
    assert mine[0]["not_synced"] is True and mine[0]["last_sync_at"] is None
    assert out["watches"][0]["not_synced"] or out["watches"][0]["pairing_expired"]
    assert [(x["page"], x["action"]) for x in await _audit_rows(op)] == [("fleet", "view")]


async def test_health_updates_and_audit_answer_and_are_audited(client, families, admins):
    op = await admins()
    act_as(client, families, op)
    h = await client.get(f"{C}/operator/health")
    assert h.status_code == 200, h.text
    body = h.json()
    assert body["database"]["ok"] is True and set(body["jobs"]) == {"care_checkins", "care_monitoring"}
    assert set(body["alerts"]["open_sos_by_age"]) == {"under 5 minutes", "5 to 30 minutes", "over 30 minutes"}
    # The API process counts its own 5xx responses per minute (safety audit R44, D-154).
    rates = body["error_rates"]
    assert rates["measured"] is True and isinstance(rates["errors_5xx_last_minute"], int)
    assert rates["threshold_per_min"] == 10 and rates["over_threshold"] is False
    assert body["providers"]["messages"].startswith("log only")
    u = await client.get(f"{C}/operator/updates")
    assert u.status_code == 200, u.text
    assert "versions_in_use" in u.json() and "os_releases" in u.json()
    a = await client.get(f"{C}/operator/audit")
    assert a.status_code == 200, a.text
    pages = [e["page"] for e in a.json()["entries"] if e["operator_user_id"] == str(op)]
    assert pages[:2] == ["updates", "health"], pages
    assert [(x["page"], x["action"]) for x in await _audit_rows(op)] == [("health", "view"), ("updates", "view"), ("audit", "view")]


async def test_a_support_lookup_needs_a_reason_and_keeps_only_the_hash(client, families, admins):
    op = await admins()
    act_as(client, families, op)
    short = await client.post(f"{C}/operator/support/lookups", json={"query": "careapi-a", "reason": "why"})
    assert short.status_code == 422
    assert await _audit_rows(op) == []
    r = await client.post(f"{C}/operator/support/lookups", json={"query": "careapi-a", "reason": REASON})
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["count"] >= 1 and all("careapi-a" in m["name"] or "careapi-a" in m["slug"] for m in out["matches"])
    assert str(families["b"]["tenant_id"]) not in {m["tenant_id"] for m in out["matches"]}
    rows = await _audit_rows(op)
    assert len(rows) == 1 and rows[0]["action"] == "lookup" and rows[0]["reason"] == REASON
    assert rows[0]["query_hash"] == operator.query_hash("careapi-a") and "careapi-a" not in str(rows[0]["detail"])
    assert families["a"]["tenant_id"] in rows[0]["tenant_ids"]


async def test_a_member_email_finds_the_organisation(client, families, admins):
    op = await admins()
    act_as(client, families, op)
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        email = await conn.fetchval("SELECT email FROM users WHERE id = $1", families["b"]["member"])
    finally:
        await conn.close()
    r = await client.post(f"{C}/operator/support/lookups", json={"query": email, "reason": REASON})
    assert r.status_code == 201, r.text
    assert {m["tenant_id"] for m in r.json()["matches"]} == {str(families["b"]["tenant_id"])}
    assert email not in str((await _audit_rows(op))[0]["detail"])


async def test_the_audit_log_is_append_only_for_the_runtime(client, families, admins):
    op = await admins()
    act_as(client, families, op)
    assert (await client.get(f"{C}/operator/updates")).status_code == 200
    pool_conn = await asyncpg.connect(DSN)
    try:
        for sql in ("UPDATE operator_access_log SET reason = 'x' WHERE operator_user_id = $1",
                    "DELETE FROM operator_access_log WHERE operator_user_id = $1"):
            with pytest.raises(asyncpg.PostgresError):
                await pool_conn.execute(sql, op)
    finally:
        await pool_conn.close()
    assert len(await _audit_rows(op)) == 1


def test_the_pure_helpers():
    assert operator.sos_age_bucket(10) == "under 5 minutes"
    assert operator.sos_age_bucket(600) == "5 to 30 minutes"
    assert operator.sos_age_bucket(10_000) == "over 30 minutes"
    watches = [{"status": "paired", "platform": "wearos", "app_version": "1.2"}, {"status": "paired", "platform": "wearos", "app_version": "1.2"},
               {"status": "pending", "platform": "wearos", "app_version": "1.3"}, {"status": "paired", "platform": "wearos", "app_version": ""}]
    assert operator.versions_in_use(watches) == [{"platform": "wearos", "app_version": "1.2", "watches": 2},
                                                 {"platform": "wearos", "app_version": "", "watches": 1}]
    org = {"name": "Lowbridge Care", "slug": "lowbridge", "workspaces": [{"name": "Night team"}]}
    assert operator.matches(org, "lowb") and operator.matches(org, "NIGHT") and not operator.matches(org, "") and not operator.matches(org, "zzz")
    assert operator.query_hash(" Ada@Example.com ") == operator.query_hash("ada@example.com")


async def test_the_fleet_counts_falls_and_false_alarms_per_watch_as_numbers_only(client, families, admins):
    """Safety audit R22 (D-155): each watch's suspected falls and false alarms over thirty days, as
    counts beside the watch, with no person, no alert details and no times of the falls."""
    fam = families["b"]
    client.act_as(fam, "admin", "workspace_admin")
    person = (await client.post(f"{C}/people", json={"display_name": PERSON, "timezone": "UTC"})).json()
    await client.post(f"{C}/people/{person['id']}/circle", json={"display_name": "Family Member", "role": "family", "user_id": str(fam["member"])})
    await consent_to_monitoring(client, person["id"])
    code = (await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})).json()["pairing_code"]
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": code})).json()
    h = {"X-Device-Token": paired["device_token"]}
    # One fall closed as a false alarm, one answered OK on the wrist.
    await client.post(f"{C}/devices/me/fall", json={"peak_g": 3.0, "still_seconds": 20}, headers=h)
    opened = (await client.post(f"{C}/devices/me/help", json={"via": "fall"}, headers=h)).json()
    client.act_as(fam, "member", "member")
    await client.post(f"{C}/alerts/{opened['id']}/resolve", json={"resolution": "Dropped it.", "outcome": "false_alarm"})
    client.act_as(fam, "admin", "workspace_admin")
    await client.post(f"{C}/devices/me/fall", json={"peak_g": 3.0, "still_seconds": 20}, headers=h)
    assert (await client.post(f"{C}/devices/me/fall/ok", headers=h)).status_code == 200
    op = await admins()
    act_as(client, families, op)
    r = await client.get(f"{C}/operator/fleet")
    assert r.status_code == 200, r.text
    out = r.json()
    mine = next(w for w in out["watches"] if w["device_id"] == paired["id"])
    assert mine["falls_30d"] == {"detected": 2, "false_alarms": 1, "answered_ok": 1}
    assert out["summary"]["fall_false_alarms_30d"] >= 1 and out["summary"]["falls_30d"] >= 2
    assert "person_id" not in r.text and PERSON not in r.text and "summary\":\"The watch" not in r.text
    others = [w for w in out["watches"] if w["device_id"] != paired["id"]]
    assert all(w["falls_30d"] == {"detected": 0, "false_alarms": 0, "answered_ok": 0} for w in others)
