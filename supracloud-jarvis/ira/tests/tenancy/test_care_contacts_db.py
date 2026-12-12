"""Safety audit R26, against a real PostgreSQL: a contact that is proved to work.

* a manager sends a verification code to a member through the same outbox and providers as
  alert messages; the member (or the manager typing what the member read back) confirms it;
  the code is good for a short while, never stored in clear, never shown in the circle;
* every `test_alert_every_days` (default 90, 0 = off) the monitoring pass queues a clearly
  worded TEST message to each member; it opens no alert and pages nobody; the member confirms;
* a contact whose messages keep failing is flagged after three in a row, shown on the circle,
  and unflagged by a delivery or a confirmation.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import uuid

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import client, consent_to_monitoring, families, pool  # noqa: E402,F401
from tests.tenancy.test_care_escalation_timing_db import Accepting  # noqa: E402

from care import checkin_cycle as cycle  # noqa: E402
from care import contacts, delivery, escalation, providers  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
CODE = re.compile(r"\b(\d{6})\b")


class Undelivered(providers.LogOnlyProvider):
    name = "undelivered"
    configured = True

    async def send_sms(self, to, text, *, status_callback=None):
        providers.assert_not_emergency_number(to)
        self.log.append(("sms", to, text))
        return providers.Delivery("undelivered", "number not in service", f"SM{len(self.log):032d}")

    async def call(self, to, text, *, status_callback=None):
        providers.assert_not_emergency_number(to)
        self.log.append(("call", to, text))
        return providers.Delivery("no_answer", "the number did not answer", f"CA{len(self.log):032d}")


async def _setup(client, fam) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    person = (await client.post(f"{C}/people", json={"display_name": "Test Person", "preferred_name": "Tess", "timezone": "UTC"})).json()
    r = await client.post(f"{C}/people/{person['id']}/circle", json={
        "display_name": "Family", "role": "family", "tier": 1, "user_id": str(fam["member"]), "phone": "+440000000001"})
    assert r.status_code == 201, r.text
    person["member"] = r.json()
    await consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    person["h"] = {"X-Device-Token": paired["device_token"]}
    person["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    return person


async def _help(client, p, at: dt.datetime) -> str:
    """Help from the watch, moved from the wall clock to `at` so the chain runs on the test's clock."""
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"}, headers=p["h"])
    assert r.status_code == 201, r.text
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_alerts SET opened_at = $2, next_action_at = $2 WHERE id = $1",
                           uuid.UUID(r.json()["id"]), at)
    return r.json()["id"]


async def _messages(p, member_id) -> list[dict]:
    async with workspace_connection(p["jp"]) as conn:
        return [dict(r) for r in await conn.fetch(
            "SELECT * FROM care_contact_messages WHERE member_id = $1 ORDER BY created_at", member_id)]


async def _circle(client, fam, p) -> list[dict]:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.get(f"{C}/people/{p['id']}/circle")
    assert r.status_code == 200, r.text
    return r.json()["members"]


async def test_a_verification_code_goes_through_the_outbox_and_the_member_confirms_it(client, families):
    a = families["a"]
    p = await _setup(client, a)
    m = p["member"]
    assert "verification_code_hash" not in m and m["verified_at"] is None
    # A viewer or an ordinary member may not start a verification: that is the manager's.
    client.act_as(a, "member", "member")
    assert (await client.post(f"{C}/circle/{m['id']}/verify/send", json={})).status_code == 403
    client.act_as(a, "admin", "workspace_admin")
    r = await client.post(f"{C}/circle/{m['id']}/verify/send", json={})
    assert r.status_code == 202, r.text
    assert r.json()["channel"] == "sms" and "code" not in r.json()
    rows = await _messages(p, m["id"])
    assert len(rows) == 1 and rows[0]["kind"] == "verification" and rows[0]["outcome"] == "queued"
    assert CODE.search(rows[0]["body"]), "the words to send carry the code until they are sent"
    # The dispatcher sends it with the (log-only) provider: the code is readable in its ledger only.
    # (The route queued it on the wall clock, so the dispatcher runs on the wall clock here.)
    prov = providers.LogOnlyProvider()
    out = await delivery.dispatch(p["jp"], dt.datetime.now(UTC) + dt.timedelta(seconds=1), provider=prov)
    assert out.contact_messages == 1
    (kind, to, text), = prov.log
    assert (kind, to) == ("sms", "+440000000001") and "IRA CARE" in text and "verif" in text.lower()
    code = CODE.search(text).group(1)
    rows = await _messages(p, m["id"])
    assert rows[0]["outcome"] == "logged" and rows[0]["body"] == "" and rows[0]["finished_at"] is not None
    circle = await _circle(client, a, p)
    assert all("verification_code_hash" not in x for x in circle)
    assert circle[0]["verification_sent_at"] is not None and circle[0]["verified_at"] is None
    # The member types the code in the app: a wrong one is refused, the right one verifies.
    client.act_as(a, "member", "member")
    wrong = "000000" if code != "000000" else "111111"
    assert (await client.post(f"{C}/circle/{m['id']}/verify", json={"code": wrong})).status_code == 400
    r = await client.post(f"{C}/circle/{m['id']}/verify", json={"code": code})
    assert r.status_code == 200, r.text
    assert r.json()["verified_at"] is not None and "verification_code_hash" not in r.json()
    # Once used, the code is spent.
    assert (await client.post(f"{C}/circle/{m['id']}/verify", json={"code": code})).status_code == 400
    # Somebody else's account in the circle cannot verify this member.
    client.act_as(a, "viewer", "member")
    assert (await client.post(f"{C}/circle/{m['id']}/verify", json={"code": code})).status_code in (403, 404)


async def test_a_code_expires_and_a_member_with_no_phone_or_email_cannot_be_verified(client, families):
    a = families["a"]
    p = await _setup(client, a)
    m = p["member"]
    async with workspace_connection(p["jp"]) as conn:
        member = dict(await conn.fetchrow("SELECT * FROM care_circle_members WHERE id = $1", m["id"]))
        queued, code = await contacts.queue_verification(conn, member, T0)
        assert queued["kind"] == "verification" and len(code) == 6
        late = T0 + dt.timedelta(minutes=contacts.verify_code_minutes() + 1)
        member = dict(await conn.fetchrow("SELECT * FROM care_circle_members WHERE id = $1", m["id"]))
        assert await contacts.verify(conn, member, code, late) is False, "an old code is no proof"
        assert await contacts.verify(conn, member, code, T0 + dt.timedelta(minutes=1)) is True
    client.act_as(a, "admin", "workspace_admin")
    r = await client.post(f"{C}/people/{p['id']}/circle", json={"display_name": "No way to reach", "role": "carer", "tier": 1})
    assert (await client.post(f"{C}/circle/{r.json()['id']}/verify/send", json={})).status_code == 400


async def test_a_test_message_is_queued_when_due_opens_no_alert_and_is_confirmed(client, families):
    a = families["a"]
    p = await _setup(client, a)
    m = p["member"]
    async with workspace_connection(p["jp"]) as conn:
        # This test runs passes weeks apart. A paired watch silent that long is the heartbeat
        # rule's business (D-154, `watch_offline`), not this schedule's: no watch here.
        await conn.execute("DELETE FROM care_devices WHERE person_id = $1", uuid.UUID(p["id"]))
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.put(f"{C}/people/{p['id']}/settings", json={"test_alert_every_days": 30})).status_code == 200
    prov = providers.LogOnlyProvider()
    # Added today: not due. Nothing is queued and nothing sent.
    out = await escalation.run_workspace(p["jp"], T0, provider=prov)
    assert out.contact_tests == 0 and await _messages(p, m["id"]) == [] and prov.log == []
    # Thirty-one days in the circle with no message ever confirmed: due.
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_circle_members SET created_at = $2 WHERE id = $1", m["id"], T0 - dt.timedelta(days=31))
    out = await escalation.run_workspace(p["jp"], T0, provider=prov)
    assert out.contact_tests == 1
    rows = await _messages(p, m["id"])
    assert [r["kind"] for r in rows] == ["contact_test"] and rows[0]["channel"] == "sms"
    assert rows[0]["outcome"] == "logged" and rows[0]["body"] == ""
    (kind, to, text), = prov.log
    assert (kind, to) == ("sms", "+440000000001")
    assert text == contacts.TEST_MESSAGE
    assert "This is a test of IRA CARE alerts. No action needed." in text and "confirm" in text
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.get(f"{C}/alerts?open_only=false")).json()["count"] == 0, "a test is not an alert"
    circle = await _circle(client, a, p)
    assert circle[0]["last_test_alert_at"] is not None
    # The next pass does not send it again; neither does one a week later.
    for later in (T0 + dt.timedelta(minutes=1), T0 + dt.timedelta(days=7)):
        out = await escalation.run_workspace(p["jp"], later, provider=prov)
        assert out.contact_tests == 0 and len(prov.log) == 1
    # The member confirms from the app: recorded on the message and as a fresh verification.
    client.act_as(a, "member", "member")
    r = await client.post(f"{C}/circle/{m['id']}/test-alert/confirm", json={})
    assert r.status_code == 200, r.text
    assert r.json()["verified_at"] is not None
    rows = await _messages(p, m["id"])
    assert rows[0]["confirmed_at"] is not None
    # Confirmed now, on the route's own clock (not T0): not due again until 30 days after that
    # confirmation. Counting from T0 here broke the test the day after it was written.
    verified = dt.datetime.fromisoformat(r.json()["verified_at"].replace("Z", "+00:00"))
    out = await escalation.run_workspace(p["jp"], verified + dt.timedelta(days=29), provider=prov)
    assert out.contact_tests == 0
    out = await escalation.run_workspace(p["jp"], verified + dt.timedelta(days=31), provider=prov)
    assert out.contact_tests == 1


async def test_tests_are_off_at_zero_and_never_sent_while_an_alert_is_open(client, families):
    a = families["a"]
    p = await _setup(client, a)
    m = p["member"]
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_circle_members SET created_at = $2 WHERE id = $1", m["id"], T0 - dt.timedelta(days=400))
    prov = providers.LogOnlyProvider()
    # An alert is open for this person: no test goes out beside it.
    alert_id = await _help(client, p, T0)
    out = await escalation.run_workspace(p["jp"], T0, provider=prov)
    assert out.contact_tests == 0 and await _messages(p, m["id"]) == []
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "all well", "outcome": "all_well"})).status_code == 200
    # Turned off: nothing, however long ago.
    assert (await client.put(f"{C}/people/{p['id']}/settings", json={"test_alert_every_days": 0})).status_code == 200
    out = await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=1), provider=prov)
    assert out.contact_tests == 0 and await _messages(p, m["id"]) == []
    assert (await client.put(f"{C}/people/{p['id']}/settings", json={"test_alert_every_days": 366})).status_code == 422
    # A manager can send a test now, whatever the schedule.
    client.act_as(a, "admin", "workspace_admin")
    r = await client.post(f"{C}/circle/{m['id']}/test-alert/send", json={})
    assert r.status_code == 202, r.text
    assert [x["kind"] for x in await _messages(p, m["id"])] == ["contact_test"]


async def test_three_failures_in_a_row_flag_the_contact_and_a_delivery_clears_it(client, families):
    a = families["a"]
    p = await _setup(client, a)
    m = p["member"]
    prov = Undelivered()
    # First alert: the text and the call both come back as confirmed failures.
    alert_id = await _help(client, p, T0)
    await escalation.run_workspace(p["jp"], T0, provider=prov)
    circle = await _circle(client, a, p)
    assert circle[0]["consecutive_failures"] == 2 and circle[0]["flagged_reason"] is None
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "all well", "outcome": "all_well"})).status_code == 200
    # Second alert: the third failure flags the contact, in words, on the circle.
    alert_id = await _help(client, p, T0 + dt.timedelta(minutes=10))
    await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=10), provider=prov)
    circle = await _circle(client, a, p)
    assert circle[0]["consecutive_failures"] >= 3
    assert circle[0]["flagged_reason"] and "could not be delivered" in circle[0]["flagged_reason"]
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "all well", "outcome": "all_well"})).status_code == 200
    # The number is fixed. The next alert's text is accepted by the provider, and its callback
    # later says delivered: proof the contact works again, and the flag goes.
    alert_id = await _help(client, p, T0 + dt.timedelta(minutes=20))
    await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=20), provider=Accepting())
    circle = await _circle(client, a, p)
    assert circle[0]["flagged_reason"], "accepted is not delivered: the flag stays until the provider says so"
    async with workspace_connection(p["jp"]) as conn:
        attempt_id = await conn.fetchval(
            "SELECT id FROM care_alert_attempts WHERE alert_id = $1 AND channel = 'sms' ORDER BY attempted_at DESC LIMIT 1",
            uuid.UUID(alert_id))
        assert await delivery.record_state(conn, attempt_id, "delivered", source="callback", provider_status="delivered") is True
    circle = await _circle(client, a, p)
    assert circle[0]["consecutive_failures"] == 0 and circle[0]["flagged_reason"] is None
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.post(f"{C}/alerts/{alert_id}/resolve", json={"resolution": "all well", "outcome": "all_well"})).status_code == 200
    # A failed verification or test message counts too, and a confirmation clears the count.
    async with workspace_connection(p["jp"]) as conn:
        member = dict(await conn.fetchrow("SELECT * FROM care_circle_members WHERE id = $1", m["id"]))
        for _ in range(3):
            await contacts.queue_test_message(conn, member, T0)
    await delivery.dispatch(p["jp"], T0 + dt.timedelta(minutes=30), provider=prov)
    circle = await _circle(client, a, p)
    assert circle[0]["consecutive_failures"] == 3 and circle[0]["flagged_reason"]
    client.act_as(a, "member", "member")
    assert (await client.post(f"{C}/circle/{m['id']}/test-alert/confirm", json={})).status_code == 200
    circle = await _circle(client, a, p)
    assert circle[0]["consecutive_failures"] == 0 and circle[0]["flagged_reason"] is None


async def test_a_contact_message_of_one_family_is_invisible_to_another(client, families):
    a, b = families["a"], families["b"]
    p = await _setup(client, a)
    client.act_as(a, "admin", "workspace_admin")
    assert (await client.post(f"{C}/circle/{p['member']['id']}/verify/send", json={})).status_code == 202
    client.act_as(b, "admin", "workspace_admin")
    assert (await client.post(f"{C}/circle/{p['member']['id']}/verify/send", json={})).status_code == 404
    assert (await client.post(f"{C}/circle/{p['member']['id']}/verify", json={"code": "123456"})).status_code == 404
    jp_b = cycle.job_principal(b["tenant_id"], b["workspace_id"])
    async with workspace_connection(jp_b) as conn:
        assert await conn.fetchval("SELECT count(*) FROM care_contact_messages") == 0
