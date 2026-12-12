"""Safety audit R25, against a real PostgreSQL: an alert's severity is never lowered.

An SOS stays an SOS through the whole chain: told, acknowledged ("I'm on my way"), chased,
re-escalated when nobody arrives, and resolved. An urgent alert stays urgent through the same.
`tests/care/test_care_severity_never_lowered.py` reads the source for the same promise.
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
from tests.tenancy.test_care_push_db import TOKEN_A, FakePush, _help, _register, _setup  # noqa: E402

from care import escalation, providers  # noqa: E402
from care import repository as repo  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
# The alerts open on the wall clock (NOW() in the database); the chain then runs on the test's clock from just after.
T0 = dt.datetime.now(UTC) + dt.timedelta(seconds=5)


async def _severity(p, alert_id) -> str:
    async with workspace_connection(p["jp"]) as conn:
        return await conn.fetchval("SELECT severity FROM care_alerts WHERE id = $1", uuid.UUID(str(alert_id)))


async def _walk_the_chain(client, fam, p, alert_id, expected: str):
    """Tell, acknowledge, chase, re-escalate, tell again, resolve: the severity at every step."""
    fake = FakePush()
    prov = providers.LogOnlyProvider()
    steps = []
    await escalation.run_workspace(p["jp"], T0, provider=prov, push_provider=fake)
    steps.append(("told", await _severity(p, alert_id)))
    client.act_as(fam, "member", "member")
    assert (await client.post(f"{C}/alerts/{alert_id}/acknowledge", json={"kind": "on_my_way"})).status_code == 200
    steps.append(("acknowledged", await _severity(p, alert_id)))
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_alerts SET acknowledged_at = $2, follow_up_due_at = $2::timestamptz + interval '30 minutes' WHERE id = $1",
                           uuid.UUID(str(alert_id)), T0 + dt.timedelta(minutes=1))
    out = await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=32), provider=prov, push_provider=fake)
    assert out.follow_ups_asked == 1
    steps.append(("chased", await _severity(p, alert_id)))
    out = await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=43), provider=prov, push_provider=fake)
    assert out.re_escalated == 1
    steps.append(("re-escalated", await _severity(p, alert_id)))
    for minute in range(44, 60):
        await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=minute), provider=prov, push_provider=fake)
    steps.append(("told again", await _severity(p, alert_id)))
    client.act_as(fam, "member", "member")
    assert (await client.post(f"{C}/alerts/{alert_id}/acknowledge", json={"kind": "spoke_to_person"})).status_code == 200
    assert (await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "all well", "outcome": "all_well"})).status_code == 200
    steps.append(("resolved", await _severity(p, alert_id)))
    assert all(s == expected for _step, s in steps), steps


async def test_an_sos_is_an_sos_at_every_step_of_the_chain(client, families):
    a = families["a"]
    p = await _setup(client, a)
    await _register(client, a, TOKEN_A)
    alert_id = await _help(client, p)
    assert await _severity(p, alert_id) == "sos"
    await _walk_the_chain(client, a, p, alert_id, "sos")


async def test_an_urgent_alert_is_urgent_at_every_step_of_the_chain(client, families):
    a = families["a"]
    p = await _setup(client, a)
    await _register(client, a, TOKEN_A)
    async with workspace_connection(p["jp"]) as conn:
        alert = await repo.open_alert(conn, uuid.UUID(p["id"]), kind="missed_checkins", severity="urgent",
                                      details={"summary": "Three check-ins in a row went unanswered."})
    assert alert["severity"] == "urgent"
    await _walk_the_chain(client, a, p, alert["id"], "urgent")
