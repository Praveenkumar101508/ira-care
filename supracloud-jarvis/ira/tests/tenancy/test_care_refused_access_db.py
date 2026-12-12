"""A refused look is written down, and alert reads are on the access log (safety audit R35; D-166).

Family A's member asks for resident B's status, B's alert, B's alerts list and B's medication: every
answer is "not found" as before, and each refusal is now one row on B's access log naming who asked,
which kind of thing, which route. A care manager's allowed reads write ordinary rows and no refusal.
An account from another organisation sees nothing of B at all (row-level security), so there is
nothing to attribute and no row is written in B's log.
"""
from __future__ import annotations

import datetime as dt
import json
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
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc


async def _resident(client, fam, name: str, *, member_in_circle: bool) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    p = (await client.post(f"{C}/people", json={"display_name": name, "timezone": "UTC"})).json()
    body = {"display_name": f"{name}'s daughter", "role": "family", "tier": 1, "phone": "+440000000001"}
    if member_in_circle:
        body["user_id"] = str(fam["member"])
    assert (await client.post(f"{C}/people/{p['id']}/circle", json=body)).status_code == 201
    r = await client.post(f"{C}/people/{p['id']}/medications", json={"name": "Blue tablet", "dose": "1", "times": ["08:00"]})
    p["medication_id"] = r.json()["id"]
    await consent_to_monitoring(client, p["id"])
    r = await client.post(f"{C}/people/{p['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"}, headers={"X-Device-Token": paired["device_token"]})
    assert r.status_code == 201, r.text
    p["alert_id"] = r.json()["id"]
    p["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    return p


async def _log(p, action: str) -> list[dict]:
    async with workspace_connection(p["jp"]) as conn:
        rows = [dict(r) for r in await conn.fetch(
            "SELECT actor_user_id, actor_label, resource_kind, resource_id, action, detail FROM care_access_log "
            "WHERE person_id = $1 AND action = $2 ORDER BY at", uuid.UUID(p["id"]), action)]
    for r in rows:
        if isinstance(r["detail"], str):
            r["detail"] = json.loads(r["detail"])
    return rows


async def test_family_a_opening_resident_b_is_refused_and_every_refusal_is_on_b_s_access_log(client, families):
    fam = families["a"]
    a = await _resident(client, fam, "Resident A", member_in_circle=True)
    b = await _resident(client, fam, "Resident B", member_in_circle=False)

    client.act_as(fam, "member", "member")   # family A's member
    assert (await client.get(f"{C}/people/{a['id']}/status")).status_code == 200, "their own person, as before"
    refused = [
        ("GET", f"{C}/people/{b['id']}/status", "person", None, "/care/people/{person_id}/status"),
        ("GET", f"{C}/alerts/{b['alert_id']}", "alerts", b["alert_id"], "/care/alerts/{alert_id}"),
        ("GET", f"{C}/people/{b['id']}/medications", "person", None, "/care/people/{person_id}/medications"),
        ("POST", f"{C}/alerts/{b['alert_id']}/acknowledge", "alerts", b["alert_id"], "/care/alerts/{alert_id}/acknowledge"),
    ]
    for method, url, _kind, _rid, _route in refused:
        r = await client.request(method, url, json={"kind": "on_my_way", "note": "x"} if method == "POST" else None)
        assert r.status_code == 404, (method, url, r.status_code, r.text)
    r = await client.get(f"{C}/alerts", params={"person_id": b["id"]})
    assert r.status_code == 200 and r.json() == {"alerts": [], "count": 0}

    rows = await _log(b, "refused")
    assert [(x["resource_kind"], str(x["resource_id"]) if x["resource_id"] else None, x["detail"]["method"], x["detail"]["route"]) for x in rows] == \
        [(k, rid, m, route) for m, _u, k, rid, route in refused] + [("alerts", None, "GET", "/care/alerts")]
    assert all(str(x["actor_user_id"]) == str(fam["member"]) and x["actor_label"] == "member" for x in rows), "who asked is named"
    assert all(x["detail"]["event"] == "refused" for x in rows)
    assert not any(b["id"] in json.dumps(x["detail"]) for x in rows), "the route is recorded as declared, not the id the caller sent"
    assert await _log(a, "refused") == [], "nothing refused on A: the member is in A's circle"
    # B is untouched: the alert still open, nobody acknowledged.
    client.act_as(fam, "admin", "workspace_admin")
    alert = (await client.get(f"{C}/alerts/{b['alert_id']}")).json()
    assert alert["status"] in ("open", "escalating") and not alert["acknowledgements"]


async def test_alert_reads_are_on_the_access_log_and_a_managers_allowed_read_is_not_a_refusal(client, families):
    fam = families["a"]
    b = await _resident(client, fam, "Resident B", member_in_circle=False)
    client.act_as(fam, "admin", "workspace_admin")
    assert (await client.get(f"{C}/alerts/{b['alert_id']}")).status_code == 200
    listed = (await client.get(f"{C}/alerts", params={"open_only": "false"})).json()
    assert any(x["id"] == b["alert_id"] for x in listed["alerts"])
    views = await _log(b, "view")
    kinds = [(x["resource_kind"], x["detail"].get("event")) for x in views]
    assert ("alerts", "alert viewed") in kinds and ("alerts", "alerts listed") in kinds
    viewed = next(x for x in views if x["detail"].get("event") == "alert viewed")
    assert str(viewed["resource_id"]) == b["alert_id"] and viewed["actor_label"] == "workspace_admin"
    listed_row = next(x for x in views if x["detail"].get("event") == "alerts listed")
    assert listed_row["detail"]["alerts"] >= 1 and listed_row["detail"]["open_only"] is False
    assert await _log(b, "refused") == []


async def test_another_organisation_sees_nothing_of_b_and_nothing_is_written_in_b_s_log(client, families):
    a, other = families["a"], families["b"]
    b = await _resident(client, a, "Resident B", member_in_circle=False)
    client.act_as(other, "admin", "workspace_admin")
    for url in (f"{C}/people/{b['id']}/status", f"{C}/alerts/{b['alert_id']}", f"{C}/people/{b['id']}/medications"):
        assert (await client.get(url)).status_code == 404, url
    assert await _log(b, "refused") == [], "row-level security hid B entirely: nothing to attribute"
    # The person's own circle reads the log: the refusals from inside the workspace are theirs to see.
    client.act_as(a, "member", "member")
    assert (await client.get(f"{C}/people/{b['id']}/status")).status_code == 404
    rows = await _log(b, "refused")
    assert len(rows) == 1 and rows[0]["detail"]["route"] == "/care/people/{person_id}/status"
