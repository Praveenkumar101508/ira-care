"""The incident report against a real PostgreSQL (safety audit R47, R41; D-164): help from the watch,
the chain, an acknowledgement and the outcome become one chronological account naming who was told,
what they reported, who answered and who closed it; the printable page is the same account; every
export is on the access log; a period export covers a care home's month; another family sees nothing."""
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
from tests.tenancy.test_care_escalation_timing_db import T0, _help, _setup  # noqa: E402

from care import escalation, providers  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc


async def _help_from_watch(client, p) -> str:
    """Help with an idempotency key, so the press itself is stored as a device event. The alert
    and the event are moved to the test's clock, the press a second before the alert opened."""
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"},
                          headers={**p["h"], "X-Idempotency-Key": f"help-{uuid.uuid4()}"})
    assert r.status_code == 201, r.text
    alert_id = uuid.UUID(r.json()["id"])
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_alerts SET opened_at = $2, next_action_at = $2 WHERE id = $1", alert_id, T0)
        await conn.execute("UPDATE care_device_events SET received_at = $2 WHERE response->>'id' = $1",
                           str(alert_id), T0 - dt.timedelta(seconds=1))
    return str(alert_id)


async def _access_rows(p, alert_id=None) -> list[dict]:
    async with workspace_connection(p["jp"]) as conn:
        rows = [dict(r) for r in await conn.fetch(
            "SELECT action, resource_kind, resource_id, detail, actor_label FROM care_access_log "
            "WHERE person_id = $1 AND action = 'export' ORDER BY at", uuid.UUID(p["id"]))]
    for x in rows:
        if isinstance(x["detail"], str):
            x["detail"] = json.loads(x["detail"])
    return rows


async def test_an_alert_becomes_one_account_of_what_happened_who_answered_and_who_closed_it(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    alert_id = await _help_from_watch(client, p)
    prov = providers.LogOnlyProvider()
    await escalation.run_workspace(p["jp"], T0 + dt.timedelta(seconds=1), provider=prov)      # tier 1 messages
    client.act_as(fam, "member", "member")
    r = await client.post(f"{C}/alerts/{alert_id}/acknowledge", json={"kind": "on_my_way", "note": "Leaving now"})
    assert r.status_code == 200, r.text
    r = await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "Fallen asleep in the chair; all well.", "outcome": "all_well"})
    assert r.status_code == 200, r.text
    assert r.json()["resolved_by"] == "Family", "closed by the circle member this account is, by name"

    r = await client.get(f"{C}/alerts/{alert_id}/incident-report")
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["alert_id"] == alert_id and rep["person_name"] == "Test Person" and rep["words"] == "asked for help"
    assert rep["status"] == "resolved" and rep["outcome"] == "all_well" and rep["tier_reached"] >= 1
    kinds = [e["kind"] for e in rep["events"]]
    assert kinds[0] == "watch_event" and "opened" in kinds and "escalated" in kinds and "message" in kinds
    assert "acknowledged" in kinds and kinds[-1] == "resolved"
    assert [e["at"] for e in rep["events"]] == sorted(e["at"] for e in rep["events"])
    titles = " | ".join(e["title"] for e in rep["events"])
    assert "the Help button was pressed" in titles and "Message to Family by a message to the phone app" in titles
    assert "Message to Carer by a text message" in titles and "Family said they were on their way" in titles
    assert "Alert closed by Family: outcome all well" in titles
    assert next(e for e in rep["events"] if e["kind"] == "acknowledged")["detail"] == "Leaving now"

    # The printable page is the same account, and both exports are on the access log.
    r = await client.get(f"{C}/alerts/{alert_id}/incident-report?format=html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "inline; filename=" in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    page = r.text
    assert "Incident report: Test Person" in page and "Alert closed by Family: outcome all well" in page
    assert "<script" not in page.lower() and "IRA CARE is an extra layer of care" in page
    rows = await _access_rows(p)
    assert [(x["resource_kind"], str(x["resource_id"]), x["detail"]["format"]) for x in rows] == \
        [("alerts", alert_id, "json"), ("alerts", alert_id, "html")]
    assert all(x["detail"]["event"] == "incident report" and x["detail"]["events"] == len(rep["events"]) for x in rows)


async def test_a_period_export_covers_every_closed_alert_and_another_family_sees_nothing(client, families):
    a, b = families["a"], families["b"]
    p = await _setup(client, a)
    first = await _help(client, p)
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.post(f"{C}/alerts/{first}/resolve", json={"resolution": "All well.", "outcome": "all_well"})).status_code == 200
    second = await _help(client, p)   # still open: not in a period export
    day = T0.date()
    r = await client.get(f"{C}/people/{p['id']}/incident-reports?from={day}&to={day}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["count"] == 1 and body["reports"][0]["alert_id"] == first, "only the closed alert is in the period"
    assert body["reports"][0]["resolved_by"], "who closed it is always named"
    assert body["reports"][0]["events"][-1]["title"].startswith("Alert closed by")
    r = await client.get(f"{C}/people/{p['id']}/incident-reports?from={day}&to={day}&format=html")
    assert r.status_code == 200 and "Incident report" in r.text and f"between {T0.strftime('%d %B %Y')}" in r.text
    r = await client.get(f"{C}/people/{p['id']}/incident-reports?from={day}&to={day - dt.timedelta(days=1)}")
    assert r.status_code == 422, "the period must run forwards"
    rows = await _access_rows(p)
    assert [x["detail"]["event"] for x in rows] == ["incident reports", "incident reports"] and rows[0]["detail"]["alerts"] == 1
    # The open alert's own report says it is still open; the other family cannot see any of it.
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.get(f"{C}/alerts/{second}/incident-report")).json()["resolved_at"] is None
    client.act_as(b, "admin", "workspace_admin")
    assert (await client.get(f"{C}/alerts/{first}/incident-report")).status_code == 404
    assert (await client.get(f"{C}/people/{p['id']}/incident-reports?from={day}&to={day}")).status_code == 404
