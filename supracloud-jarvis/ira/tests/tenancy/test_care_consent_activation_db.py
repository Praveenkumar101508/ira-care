"""Consent before a watch is activated, and who can see the person (safety audit R42 and R33,
migration 131, D-157), against a real PostgreSQL.

Failure injection: a watch registered, claimed or paired for a person with no current
`monitoring` consent; a consent withdrawn after the pairing code was made; a consent withdrawn
after the watch is paired (the next monitoring pass pauses the person and tells the circle);
access taken away from a circle member. Each is refused, or written down, by the repository.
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

from tests.tenancy._care_fixtures import MONITORING_CONSENT, client, consent_to_monitoring, families, pool  # noqa: E402,F401

from care import checkin_cycle, consent, escalation  # noqa: E402
from care.checkin_cycle import job_principal  # noqa: E402

C = "/api/v1/care"
REFUSAL = "No current monitoring consent is recorded for this person."


async def _person(client, fam, name="Test Person") -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": name, "preferred_name": "Tess", "timezone": "UTC"})
    assert r.status_code == 201, r.text
    return r.json()


async def _register(client, person_id):
    return await client.post(f"{C}/people/{person_id}/devices", json={"platform": "wearos"})


async def _devices(client, person_id) -> list[dict]:
    return (await client.get(f"{C}/people/{person_id}/devices")).json()["devices"]


# ── Nothing is activated without consent ─────────────────────────────────────

async def test_a_watch_is_not_registered_without_monitoring_consent_and_nothing_is_created(client, families):
    fam = families["a"]
    person = await _person(client, fam)
    r = await _register(client, person["id"])
    assert r.status_code == 409, r.text
    assert r.json()["message"].startswith(REFUSAL)
    assert "pairing_code" not in r.text
    assert await _devices(client, person["id"]) == [], "a refused registration leaves no device row and no code"
    # Other consents do not stand in for the monitoring one.
    for kind in ("transcripts_family", "health_data_family", "activity_sharing"):
        r = await client.post(f"{C}/people/{person['id']}/consents", json=dict(MONITORING_CONSENT, kind=kind))
        assert r.status_code == 201, r.text
    assert (await _register(client, person["id"])).status_code == 409
    assert await _devices(client, person["id"]) == []


async def test_a_declined_or_revoked_consent_refuses_and_a_current_one_allows(client, families):
    fam = families["a"]
    person = await _person(client, fam)
    # Declined: recorded as granted = False.
    r = await client.post(f"{C}/people/{person['id']}/consents", json=dict(MONITORING_CONSENT, granted=False))
    assert r.status_code == 201
    assert (await _register(client, person["id"])).status_code == 409
    # Granted, then withdrawn.
    given = await consent_to_monitoring(client, person["id"])
    assert (await client.post(f"{C}/consents/{given['id']}/revoke")).status_code == 200
    r = await _register(client, person["id"])
    assert r.status_code == 409 and r.json()["message"].startswith(REFUSAL)
    assert await _devices(client, person["id"]) == []
    # Granted again: the watch is registered and pairs.
    await consent_to_monitoring(client, person["id"])
    r = await _register(client, person["id"])
    assert r.status_code == 201, r.text
    paired = await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})
    assert paired.status_code == 200 and paired.json()["status"] == "paired"


async def test_pairing_is_refused_when_consent_is_withdrawn_after_the_code_was_made(client, families):
    fam = families["a"]
    person = await _person(client, fam)
    given = await consent_to_monitoring(client, person["id"])
    created = (await _register(client, person["id"])).json()
    code = created["pairing_code"]
    assert (await client.post(f"{C}/consents/{given['id']}/revoke")).status_code == 200
    r = await client.post(f"{C}/devices/pair", json={"pairing_code": code})
    assert r.status_code == 409, r.text
    assert r.json()["message"].startswith(REFUSAL) and "device_token" not in r.text
    assert [d["status"] for d in await _devices(client, person["id"])] == ["pending"], "the code is not consumed"
    # A wrong code is still "not found", not a consent refusal.
    assert (await client.post(f"{C}/devices/pair", json={"pairing_code": "cp1.not-a-real-code-at-all.XXXXXXXX"})).status_code == 404
    # Consent recorded again: the same code pairs.
    await consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/devices/pair", json={"pairing_code": code})
    assert r.status_code == 200 and r.json()["status"] == "paired"


async def test_an_archived_person_cannot_have_a_watch_paired(client, families):
    fam = families["a"]
    person = await _person(client, fam)
    await consent_to_monitoring(client, person["id"])
    assert (await client.patch(f"{C}/people/{person['id']}", json={"status": "archived"})).status_code == 200
    r = await _register(client, person["id"])
    assert r.status_code == 409 and "archived" in r.json()["message"]
    assert await _devices(client, person["id"]) == []


# ── Withdrawn after pairing: the next pass pauses the person and tells the circle ──

async def test_withdrawing_consent_after_pairing_pauses_the_person_at_the_next_pass_and_stops_check_ins(client, families):
    fam = families["a"]
    person = await _person(client, fam)
    await client.post(f"{C}/people/{person['id']}/circle", json={"display_name": "Daughter", "role": "family", "tier": 1, "phone": "+447700900001"})
    given = await consent_to_monitoring(client, person["id"])
    code = (await _register(client, person["id"])).json()["pairing_code"]
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": code})).json()
    h = {"X-Device-Token": paired["device_token"]}
    jp = job_principal(fam["tenant_id"], fam["workspace_id"])
    now = dt.datetime.now(dt.timezone.utc)

    # With consent, the pass leaves the person alone.
    out = await escalation.run_workspace(jp, now)
    assert out.paused_for_consent == 0
    assert (await client.get(f"{C}/people/{person['id']}")).json()["status"] == "active"

    # Consent withdrawn: the next pass pauses the person and opens one notice, once.
    assert (await client.post(f"{C}/consents/{given['id']}/revoke")).status_code == 200
    out = await escalation.run_workspace(jp, now + dt.timedelta(minutes=1))
    assert out.paused_for_consent == 1
    assert (await client.get(f"{C}/people/{person['id']}")).json()["status"] == "paused"
    alerts = (await client.get(f"{C}/alerts", params={"person_id": person["id"], "open_only": "true"})).json()["alerts"]
    told = [a for a in alerts if a["kind"] == "consent_withdrawn"]
    assert len(told) == 1 and told[0]["severity"] == "notice"
    assert told[0]["details"]["reason"] == "withdrawn" and "paused" in told[0]["details"]["summary"]
    assert told[0]["details"]["summary"] == consent.CONSENT_WITHDRAWN_SUMMARY
    out2 = await escalation.run_workspace(jp, now + dt.timedelta(minutes=2))
    assert out2.paused_for_consent == 0
    alerts = (await client.get(f"{C}/alerts", params={"person_id": person["id"], "open_only": "true"})).json()["alerts"]
    assert len([a for a in alerts if a["kind"] == "consent_withdrawn"]) == 1, "told once"

    # Check-ins stop: the cycle passes the person over and the watch is given nothing to ask.
    cycle = await checkin_cycle.run_workspace(jp, now + dt.timedelta(minutes=3))
    assert cycle.people == 0
    r = await client.get(f"{C}/devices/me/checkins/due", headers=h)
    assert r.status_code == 200 and r.json()["checkin"] is None
    # The watch itself is still paired (so recording consent again needs no new pairing), and still reports.
    assert (await client.get(f"{C}/devices/me", headers=h)).status_code == 200

    # Setting the person back to active needs the consent again.
    r = await client.patch(f"{C}/people/{person['id']}", json={"status": "active"})
    assert r.status_code == 409 and r.json()["message"].startswith(REFUSAL)
    assert (await client.get(f"{C}/people/{person['id']}")).json()["status"] == "paused"
    await consent_to_monitoring(client, person["id"])
    r = await client.patch(f"{C}/people/{person['id']}", json={"status": "active"})
    assert r.status_code == 200 and r.json()["status"] == "active"
    out3 = await escalation.run_workspace(jp, now + dt.timedelta(minutes=4))
    assert out3.paused_for_consent == 0
    assert (await client.get(f"{C}/people/{person['id']}")).json()["status"] == "active"


async def test_a_paired_watch_whose_person_never_consented_is_paused_too(client, families, pool):
    """Legacy data, or a row written around the API: the pass does not trust it."""
    fam = families["a"]
    person = await _person(client, fam)
    await consent_to_monitoring(client, person["id"])
    code = (await _register(client, person["id"])).json()["pairing_code"]
    assert (await client.post(f"{C}/devices/pair", json={"pairing_code": code})).status_code == 200
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        await admin.execute("DELETE FROM care_consents WHERE person_id = $1", person["id"])
    finally:
        await admin.close()
    out = await escalation.run_workspace(job_principal(fam["tenant_id"], fam["workspace_id"]), dt.datetime.now(dt.timezone.utc))
    assert out.paused_for_consent == 1
    assert (await client.get(f"{C}/people/{person['id']}")).json()["status"] == "paused"
    alerts = (await client.get(f"{C}/alerts", params={"person_id": person["id"], "open_only": "true"})).json()["alerts"]
    assert [a["details"]["reason"] for a in alerts if a["kind"] == "consent_withdrawn"] == ["never_recorded"]


# ── Who can see the person, and every change of access is written down ───────

async def test_the_access_summary_names_everyone_in_plain_words_and_is_logged(client, families):
    fam = families["a"]
    person = await _person(client, fam)
    r = await client.post(f"{C}/people/{person['id']}/circle", json={
        "display_name": "Daughter", "relationship": "daughter", "role": "family", "tier": 1, "phone": "+447700900001",
        "user_id": str(fam["viewer"])})
    daughter = r.json()
    r = await client.post(f"{C}/people/{person['id']}/circle", json={
        "display_name": "Visiting carer", "relationship": "", "role": "carer", "tier": 2, "phone": "+447700900002"})
    carer = r.json()
    # Before any consent: the summary says so.
    s = (await client.get(f"{C}/people/{person['id']}/access-summary")).json()
    assert s["monitoring_consent"] is None and "No current monitoring consent" in s["summary"]
    assert s["watch_paired"] is False
    rep = (await client.post(f"{C}/people/{person['id']}/consents", json={
        "kind": "monitoring", "granted": True, "granted_by": "legal_representative", "granted_by_name": "Daughter",
        "authority": "lasting_power_of_attorney", "authority_reference": "LPA 7000-1234-5678"})).json()
    s = (await client.get(f"{C}/people/{person['id']}/access-summary")).json()
    assert s["person"]["display_name"] == "Test Person"
    by_name = {c["display_name"]: c for c in s["circle"]}
    assert by_name["Daughter"]["active"] is True and by_name["Daughter"]["account"] == "signed in"
    assert by_name["Daughter"]["words"] == "Daughter (daughter) can see Tess's alerts and summaries as family."
    assert by_name["Visiting carer"]["account"].startswith("no account")
    assert "as carer" in by_name["Visiting carer"]["words"]
    assert s["monitoring_consent"]["current"] is True and s["monitoring_consent"]["authority"] == "lasting_power_of_attorney"
    assert s["monitoring_consent"]["authority_reference"] == "LPA 7000-1234-5678"
    assert s["monitoring_consent"]["consent_id"] == rep["id"]
    assert any("Care managers" in w for w in s["staff_roles_words"])
    assert "2 people in Tess's care circle" in s["summary"]

    # A family member in the circle may read it (any reader); somebody outside the circle gets 404.
    client.act_as(fam, "viewer", "viewer")
    assert (await client.get(f"{C}/people/{person['id']}/access-summary")).status_code == 200
    client.act_as(families["b"], "admin", "workspace_admin")
    assert (await client.get(f"{C}/people/{person['id']}/access-summary")).status_code == 404

    # Access is taken away: by deactivating one member and removing another. Both are written down.
    client.act_as(fam, "admin", "workspace_admin")
    assert (await client.patch(f"{C}/circle/{daughter['id']}", json={"active": False})).status_code == 200
    assert (await client.delete(f"{C}/circle/{carer['id']}")).status_code == 204
    assert (await client.post(f"{C}/consents/{rep['id']}/revoke")).status_code == 200
    s = (await client.get(f"{C}/people/{person['id']}/access-summary")).json()
    by_name = {c["display_name"]: c for c in s["circle"]}
    assert by_name["Daughter"]["active"] is False and "no longer has access" in by_name["Daughter"]["words"]
    assert "Visiting carer" not in by_name
    assert s["monitoring_consent"]["current"] is False and s["monitoring_consent"]["revoked_at"] is not None

    log = (await client.get(f"{C}/people/{person['id']}/access-log")).json()["entries"]
    revokes = [e for e in log if e["action"] == "revoke"]
    whats = sorted(e["detail"]["what"] for e in revokes)
    assert whats == ["circle_member_deactivated", "circle_member_removed", "consent_revoked"]
    removed = next(e for e in revokes if e["detail"]["what"] == "circle_member_removed")
    assert removed["resource_id"] == carer["id"] and removed["detail"]["role"] == "carer"
    revoked = next(e for e in revokes if e["detail"]["what"] == "consent_revoked")
    assert revoked["resource_id"] == rep["id"] and revoked["detail"]["kind"] == "monitoring"
    views = [e for e in log if e["resource_kind"] == "person" and e["detail"].get("view") == "access_summary"]
    assert len(views) >= 4, "every look at who can see the person is in the log, the family member's included"
    assert any(e["actor_label"] == "viewer" for e in views)
    # Deactivating an already inactive member writes nothing more.
    before = len(revokes)
    assert (await client.patch(f"{C}/circle/{daughter['id']}", json={"active": False})).status_code == 200
    log = (await client.get(f"{C}/people/{person['id']}/access-log")).json()["entries"]
    assert len([e for e in log if e["action"] == "revoke"]) == before


async def test_who_gave_the_consent_is_stored_with_its_reference_and_defaulted_from_granted_by(client, families):
    fam = families["a"]
    person = await _person(client, fam)
    url = f"{C}/people/{person['id']}/consents"
    plain = (await client.post(url, json={"kind": "topics", "granted": True, "granted_by": "person"})).json()
    assert plain["authority"] == "person" and plain["authority_reference"] == ""
    rep = (await client.post(url, json={"kind": "topics", "granted": True, "granted_by": "legal_representative", "granted_by_name": "Son"})).json()
    assert rep["authority"] == "other_legal_representative"
    deputy = (await client.post(url, json={"kind": "monitoring", "granted": True, "granted_by": "legal_representative",
                                           "authority": "court_deputy", "authority_reference": "Court order 12345678"})).json()
    assert deputy["authority"] == "court_deputy" and deputy["authority_reference"] == "Court order 12345678"
    # The person cannot have given it under somebody else's authority, and a representative is not the person.
    r = await client.post(url, json={"kind": "monitoring", "granted": True, "granted_by": "person", "authority": "lasting_power_of_attorney"})
    assert r.status_code == 422
    r = await client.post(url, json={"kind": "monitoring", "granted": True, "granted_by": "legal_representative", "authority": "person"})
    assert r.status_code == 422
    r = await client.post(url, json={"kind": "monitoring", "granted": True, "granted_by": "person", "authority": "the vicar"})
    assert r.status_code == 422
    listed = (await client.get(url)).json()
    assert listed["effective"]["monitoring"] is True
    assert {c["id"]: c["authority"] for c in listed["consents"]}[deputy["id"]] == "court_deputy"
