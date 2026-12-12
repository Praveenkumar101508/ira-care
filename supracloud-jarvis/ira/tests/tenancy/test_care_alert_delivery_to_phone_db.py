"""Safety audit R27, against a real PostgreSQL: the phone can see whether an alert reached it.

`GET /alerts` (what the family app reads) carries each unresolved alert's messages with their
delivery state and, for the caller, `my_delivery`: delivered to one of their phones (and when),
sent but not yet confirmed, or not delivered. The words are the provider's, never more.
"""
from __future__ import annotations

import datetime as dt
import os

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import client, families, pool  # noqa: E402,F401
from tests.tenancy.test_care_push_db import TOKEN_A, FakePush, _help, _register, _setup  # noqa: E402

from care import escalation, providers, push  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc


async def _my_alert(client, fam, alert_id) -> dict:
    client.act_as(fam, "member", "member")
    r = await client.get(f"{C}/alerts?open_only=true")
    assert r.status_code == 200, r.text
    return next(x for x in r.json()["alerts"] if x["id"] == alert_id)


async def test_the_alert_list_says_whether_the_alert_reached_this_phone(client, families):
    a = families["a"]
    p = await _setup(client, a)
    await _register(client, a, TOKEN_A)
    alert_id = await _help(client, p)
    fake = FakePush()
    now = dt.datetime.now(UTC)
    await escalation.run_workspace(p["jp"], now, provider=providers.LogOnlyProvider(), push_provider=fake)
    al = await _my_alert(client, a, alert_id)
    mine = [x for x in al["attempts"] if x["channel"] == "push" and x["member_id"] == p["member"]["id"]]
    assert mine and mine[0]["delivery"] == "sent, delivery not yet confirmed"
    assert al["my_delivery"]["state"] == "pending" and al["my_delivery"]["at"] is None
    # The push service reports delivery: the phone is told when.
    fake.receipt_plan = {"ticket-1": push.Receipt("ticket-1", "delivered")}
    async with workspace_connection(p["jp"]) as conn:
        await push.fetch_receipts(conn, fake, now=now + dt.timedelta(seconds=30))
    await escalation.run_workspace(p["jp"], now + dt.timedelta(seconds=40), provider=providers.LogOnlyProvider(), push_provider=fake)
    al = await _my_alert(client, a, alert_id)
    assert al["my_delivery"]["state"] == "delivered" and al["my_delivery"]["at"] is not None
    assert [x for x in al["attempts"] if x["id"] == mine[0]["id"]][0]["delivery"] == "delivered"


async def test_a_phone_the_service_could_not_reach_is_told_not_delivered(client, families):
    a = families["a"]
    p = await _setup(client, a)
    await _register(client, a, TOKEN_A)
    alert_id = await _help(client, p)
    fake = FakePush()
    now = dt.datetime.now(UTC)
    await escalation.run_workspace(p["jp"], now, provider=providers.LogOnlyProvider(), push_provider=fake)
    fake.receipt_plan = {"ticket-1": push.Receipt("ticket-1", "failed", "DeviceNotRegistered", dead_token=True)}
    async with workspace_connection(p["jp"]) as conn:
        await push.fetch_receipts(conn, fake, now=now + dt.timedelta(seconds=30))
    await escalation.run_workspace(p["jp"], now + dt.timedelta(seconds=40), provider=providers.LogOnlyProvider(), push_provider=fake)
    al = await _my_alert(client, a, alert_id)
    assert al["my_delivery"]["state"] == "not_delivered"
    assert "failed" in al["my_delivery"]["detail"]


async def test_without_a_registered_phone_or_a_push_the_list_says_so_and_resolved_alerts_carry_no_messages(client, families):
    a = families["a"]
    p = await _setup(client, a)
    alert_id = await _help(client, p)
    now = dt.datetime.now(UTC)
    await escalation.run_workspace(p["jp"], now, provider=providers.LogOnlyProvider(), push_provider=push.LogOnlyPushProvider())
    al = await _my_alert(client, a, alert_id)
    assert al["my_delivery"]["state"] == "not_delivered" and "no phone registered" in al["my_delivery"]["detail"]
    # An administrator who is not in the circle has no phone to be told about.
    client.act_as(a, "admin", "workspace_admin")
    theirs = next(x for x in (await client.get(f"{C}/alerts")).json()["alerts"] if x["id"] == alert_id)
    assert theirs["my_delivery"]["state"] == "none" and theirs["attempts"]
    assert (await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "all well", "outcome": "all_well"})).status_code == 200
    done = next(x for x in (await client.get(f"{C}/alerts?open_only=false")).json()["alerts"] if x["id"] == alert_id)
    assert "attempts" not in done and "my_delivery" not in done, "history is listed light; the detail route has it all"
