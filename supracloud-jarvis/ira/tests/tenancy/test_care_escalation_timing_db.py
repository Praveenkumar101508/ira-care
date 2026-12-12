"""Safety audit R24, against a real PostgreSQL: the chain's timing.

* every tier has its own wait (`ack_wait_tier2_minutes`, `ack_wait_tier3_minutes`), and with
  neither set the behaviour is exactly what it was: one wait for every tier;
* an alert nobody acknowledges is still `escalating`, unacknowledged (red on every screen)
  and repeating at tier 3 after a simulated hour of passes;
* when every message of a tier to every member has reached a confirmed failure before the
  wait ends, the chain moves to the next tier at once and writes why (`advanced_on_failure`);
* a message merely accepted by the provider is not a failure, so a tier with one accepted
  message waits its full time;
* a flagged member (R26) is still messaged, and their channels count as failed for that rule.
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
from care import delivery, escalation, providers  # noqa: E402
from care.escalation import CALL_999_FLAG  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


class Undelivered(providers.LogOnlyProvider):
    """A provider whose every text and call comes back as a confirmed failure, as a dead number does."""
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


class Accepting(providers.LogOnlyProvider):
    """Accepts like a real provider (and never reports delivery), except to the numbers it is told to refuse."""
    name = "accepting"
    configured = True

    def __init__(self, refuse=()):
        super().__init__()
        self.refuse = set(refuse)

    async def _go(self, kind, to, text):
        providers.assert_not_emergency_number(to)
        self.log.append((kind, to, text))
        if to in self.refuse:
            return providers.Delivery("undelivered", "number not in service")
        return providers.Delivery("accepted", "accepted by the provider", f"SM{len(self.log):032d}")

    async def send_sms(self, to, text, *, status_callback=None):
        return await self._go("sms", to, text)

    async def call(self, to, text, *, status_callback=None):
        return await self._go("call", to, text)


async def _setup(client, fam, *, settings=None) -> dict:
    """A person with a tier-1 family member and carer, a tier-2 organisation, and a paired watch."""
    client.act_as(fam, "admin", "workspace_admin")
    person = (await client.post(f"{C}/people", json={"display_name": "Test Person", "preferred_name": "Tess", "timezone": "UTC"})).json()
    members = {}
    for key, body in (("family", {"display_name": "Family", "role": "family", "tier": 1, "priority": 1, "user_id": str(fam["member"]), "phone": "+440000000001"}),
                      ("carer", {"display_name": "Carer", "role": "carer", "tier": 1, "priority": 2, "phone": "+440000000002"}),
                      ("org", {"display_name": "Care organisation", "role": "care_organisation", "tier": 2, "phone": "+440000000003"})):
        r = await client.post(f"{C}/people/{person['id']}/circle", json=body)
        assert r.status_code == 201, r.text
        members[key] = r.json()
    if settings:
        r = await client.put(f"{C}/people/{person['id']}/settings", json=settings)
        assert r.status_code == 200, r.text
    await consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    person["h"] = {"X-Device-Token": paired["device_token"]}
    person["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    person["members"] = members
    return person


async def _help(client, p) -> str:
    """Help from the watch. The alert opens on the wall clock (NOW() in the database); it is
    moved to T0 so the chain runs on the test's clock."""
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"}, headers=p["h"])
    assert r.status_code == 201, r.text
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_alerts SET opened_at = $2, next_action_at = $2 WHERE id = $1",
                           uuid.UUID(r.json()["id"]), T0)
    return r.json()["id"]


async def _alert(client, fam, alert_id) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.get(f"{C}/alerts/{alert_id}")
    assert r.status_code == 200, r.text
    return r.json()


def _at(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


async def test_each_tier_waits_its_own_time_and_unset_means_the_old_single_wait(client, families):
    a = families["a"]
    p = await _setup(client, a, settings={"ack_wait_minutes": 5, "ack_wait_tier2_minutes": 2, "ack_wait_tier3_minutes": 10})
    alert_id = await _help(client, p)
    prov = providers.LogOnlyProvider()
    await escalation.run_workspace(p["jp"], T0, provider=prov)
    al = await _alert(client, a, alert_id)
    assert al["current_tier"] == 1 and _at(al["next_action_at"]) == T0 + dt.timedelta(minutes=5)
    await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=5), provider=prov)
    al = await _alert(client, a, alert_id)
    assert al["current_tier"] == 2 and _at(al["next_action_at"]) == T0 + dt.timedelta(minutes=7), "tier 2 waits its own 2 minutes"
    await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=7), provider=prov)
    al = await _alert(client, a, alert_id)
    assert al["current_tier"] == 3 and _at(al["next_action_at"]) == T0 + dt.timedelta(minutes=17), "tier 3 repeats after its own 10 minutes"
    # The settings round-trip, and a value outside 1-60 is refused.
    client.act_as(a, "admin", "workspace_admin")
    got = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    assert (got["ack_wait_tier2_minutes"], got["ack_wait_tier3_minutes"], got["test_alert_every_days"]) == (2, 10, 90)
    assert (await client.put(f"{C}/people/{p['id']}/settings", json={"ack_wait_tier2_minutes": 0})).status_code == 422
    assert (await client.put(f"{C}/people/{p['id']}/settings", json={"ack_wait_tier3_minutes": 61})).status_code == 422

    # A second person with nothing set: one wait for every tier, as before 129.
    q = await _setup(client, a, settings={"ack_wait_minutes": 4})
    client.act_as(a, "admin", "workspace_admin")
    got = (await client.get(f"{C}/people/{q['id']}/settings")).json()
    assert got["ack_wait_tier2_minutes"] is None and got["ack_wait_tier3_minutes"] is None
    alert_id = await _help(client, q)
    for minutes, tier in ((0, 1), (4, 2), (8, 3)):
        await escalation.run_workspace(q["jp"], T0 + dt.timedelta(minutes=minutes), provider=prov)
        al = await _alert(client, a, alert_id)
        assert al["current_tier"] == tier and _at(al["next_action_at"]) == T0 + dt.timedelta(minutes=minutes + 4)


async def test_an_alert_nobody_acknowledges_is_still_escalating_and_repeating_after_an_hour(client, families):
    a = families["a"]
    p = await _setup(client, a)
    alert_id = await _help(client, p)
    prov = providers.LogOnlyProvider()
    for minute in range(0, 61):
        await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=minute), provider=prov)
    al = await _alert(client, a, alert_id)
    assert al["status"] == "escalating" and al["current_tier"] == 3
    assert al["acknowledged_at"] is None, "nobody has responded: shown in red, sorted first (dashboard view.ts)"
    assert al["details"][CALL_999_FLAG] is True
    assert al["next_action_at"] is not None and _at(al["next_action_at"]) > T0 + dt.timedelta(minutes=60), "still due again"
    repeats = [x for x in al["attempts"] if x["channel"] == "monitoring_centre"]
    # Tier 3 is first reached at 10 minutes and repeats every 5 (the default wait): 10, 15, ... 60.
    assert len(repeats) == 11, [x["attempted_at"] for x in repeats]
    tier3_words = [x for x in al["attempts"] if x.get("wording_tier") == 3 and x["channel"] == "sms"]
    assert len(tier3_words) >= 11 * 3, "every repeat told tiers 1 and 2 again with 'call 999 now'"
    assert all(x["outcome"] in ("logged", "skipped") for x in al["attempts"]), "the log-only provider sent nothing"
    assert not any(to in providers.EMERGENCY_NUMBERS for _k, to, _t in prov.log)


async def test_a_tier_whose_every_message_failed_is_moved_on_before_the_wait_ends(client, families):
    a = families["a"]
    p = await _setup(client, a)
    alert_id = await _help(client, p)
    prov = Undelivered()
    await escalation.run_workspace(p["jp"], T0, provider=prov)
    al = await _alert(client, a, alert_id)
    assert al["current_tier"] == 1 and _at(al["next_action_at"]) == T0 + dt.timedelta(minutes=5)
    tier1 = [x for x in al["attempts"] if x["tier"] == 1 and x.get("member_id")]
    assert tier1 and {x["outcome"] for x in tier1} <= {"undelivered", "no_answer", "skipped"}, tier1
    # One minute later, nothing is due by time; the confirmed failure of every channel moves the chain on.
    out = await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=1), provider=prov)
    assert out.advanced_on_failure == 1
    al = await _alert(client, a, alert_id)
    assert al["current_tier"] == 2, "tier 2 was told at once"
    advanced = al["details"]["advanced_on_failure"]
    assert advanced[0]["tier"] == 1 and _at(advanced[0]["at"]) == T0 + dt.timedelta(minutes=1)
    assert "failed" in advanced[0]["reason"]
    assert any(x["tier"] == 2 and x.get("member_id") for x in al["attempts"])
    # Tier 2 fails the same way: tier 3 (call 999 now) is reached at the next pass, not five minutes later.
    out = await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=2), provider=prov)
    al = await _alert(client, a, alert_id)
    assert out.advanced_on_failure == 1 and al["current_tier"] == 3 and al["details"][CALL_999_FLAG] is True
    assert [x["tier"] for x in al["details"]["advanced_on_failure"]] == [1, 2]
    # And a tier-3 repeat is not advanced: it is already the last step and keeps its own wait.
    await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=3), provider=prov)
    al = await _alert(client, a, alert_id)
    assert _at(al["next_action_at"]) == T0 + dt.timedelta(minutes=7)


async def test_a_message_the_provider_merely_accepted_is_not_a_failure_so_the_tier_waits(client, families):
    a = families["a"]
    p = await _setup(client, a)
    alert_id = await _help(client, p)
    prov = Accepting(refuse={"+440000000002"})     # the carer's number is dead; the family's is accepted
    await escalation.run_workspace(p["jp"], T0, provider=prov)
    out = await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=1), provider=prov)
    al = await _alert(client, a, alert_id)
    assert out.advanced_on_failure == 0 and al["current_tier"] == 1
    assert "advanced_on_failure" not in al["details"]
    assert _at(al["next_action_at"]) == T0 + dt.timedelta(minutes=5)


async def test_a_flagged_member_is_still_messaged_and_counts_as_failed_for_the_advance_rule(client, families):
    a = families["a"]
    p = await _setup(client, a)
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_circle_members SET active = FALSE WHERE id = $1", p["members"]["carer"]["id"])
        await conn.execute("UPDATE care_circle_members SET flagged_reason = $2 WHERE id = $1",
                           p["members"]["family"]["id"], "3 messages in a row could not be delivered to this contact")
    alert_id = await _help(client, p)
    prov = Accepting()      # accepted, never confirmed delivered: not a failure for an unflagged member
    await escalation.run_workspace(p["jp"], T0, provider=prov)
    al = await _alert(client, a, alert_id)
    sent_to_flagged = [x for x in al["attempts"] if x.get("member_id") == p["members"]["family"]["id"]]
    assert sent_to_flagged, "a flagged member is never silently skipped"
    assert {x["outcome"] for x in sent_to_flagged} <= {"accepted", "skipped"}
    out = await escalation.run_workspace(p["jp"], T0 + dt.timedelta(minutes=1), provider=prov)
    al = await _alert(client, a, alert_id)
    assert out.advanced_on_failure == 1 and al["current_tier"] == 2
    assert "flagged" in al["details"]["advanced_on_failure"][0]["reason"]
