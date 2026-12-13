"""Safety audit R10 and R9 against a real PostgreSQL (D-169).

R10: the watch asks "Do you need help?" after the Help button, for the person's `help_confirm_s`
(10 s by default, 0 to 30); silence sends. The window reaches the watch in `GET /devices/me`. An
explicit "No, I'm fine" is reported and recorded as a `help_cancelled` alert, already resolved,
saying who cancelled and when; nobody is messaged.

R9: every `sos_test_every_days` (30 by default, 0 off) the watch asks the person to press Help as a
test. The press is the test's answer (choice "help") and is recorded as passed, never as an alert.
No press, an answer without the press, or a test the watch never collected, is an `sos_test_failed`
notice to the circle; one at a time, later failures recorded on it. No test at night, without a
watch, or while an urgent or SOS alert is unresolved.
"""
from __future__ import annotations

import datetime as dt
import os
import random
import uuid

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import client, families, pool  # noqa: E402,F401
from tests.tenancy.test_care_fall_db import _setup  # noqa: E402

from care import checkin_cycle as cycle  # noqa: E402
from care import escalation, providers, sostest  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
KEY = "X-Idempotency-Key"


def _noon_yesterday() -> dt.datetime:
    """Midday UTC the day before: in the test hours, outside quiet hours, and already past."""
    return (dt.datetime.now(UTC) - dt.timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)


async def _device(p) -> dict:
    async with workspace_connection(p["jp"]) as conn:
        return dict(await conn.fetchrow("SELECT * FROM care_devices WHERE person_id = $1 AND status = 'paired'",
                                        uuid.UUID(p["id"])))


async def _paired_days_before(p, at: dt.datetime, days: int) -> None:
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_devices SET paired_at = $2 WHERE person_id = $1 AND status = 'paired'",
                           uuid.UUID(p["id"]), at - dt.timedelta(days=days))


async def _tests(p) -> list[dict]:
    async with workspace_connection(p["jp"]) as conn:
        rows = await conn.fetch("SELECT * FROM care_checkins WHERE person_id = $1 AND question_kind = 'sos_test' "
                                "ORDER BY scheduled_at", uuid.UUID(p["id"]))
    return [dict(r) for r in rows]


async def _alerts(p, kind=None) -> list[dict]:
    from care.repository import _alert
    async with workspace_connection(p["jp"]) as conn:
        rows = await conn.fetch("SELECT * FROM care_alerts WHERE person_id = $1 AND ($2::text IS NULL OR kind = $2) "
                                "ORDER BY opened_at", uuid.UUID(p["id"]), kind)
    return [_alert(r) for r in rows]


async def _set(client, p, **changes):
    s = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    body.update(changes)
    return await client.put(f"{C}/people/{p['id']}/settings", json=body)


async def _ask_test(client, p, at: dt.datetime) -> dict:
    """The pass schedules the test and the watch collects it; returns what the watch was asked."""
    await cycle.run_workspace(p["jp"], at, rng=random.Random(1))
    due = await cycle.due_checkin(p["jp"], await _device(p), now=at + dt.timedelta(minutes=1))
    assert due is not None and due["question_kind"] == "sos_test", due
    assert due["question_text"] == "This is a test. Please press Help now."
    return due


# ── R10: "Do you need help?" ────────────────────────────────────────────────

async def test_the_watch_is_given_its_help_confirm_window_and_a_carer_can_change_it(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    s = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    assert (s["help_confirm_s"], s["sos_test_every_days"]) == (10, 30), "the defaults"
    assert (await client.get(f"{C}/devices/me", headers=p["h"])).json()["help"] == {"help_confirm_s": 10}
    assert (await _set(client, p, help_confirm_s=31)).status_code == 422
    assert (await _set(client, p, help_confirm_s=-1)).status_code == 422
    assert (await _set(client, p, sos_test_every_days=366)).status_code == 422
    r = await _set(client, p, help_confirm_s=0, sos_test_every_days=0)
    assert r.status_code == 200, r.text
    assert (await client.get(f"{C}/devices/me", headers=p["h"])).json()["help"] == {"help_confirm_s": 0}


async def test_no_im_fine_is_recorded_resolved_with_who_and_when_and_nobody_is_messaged(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    at = dt.datetime.now(UTC).replace(microsecond=0) - dt.timedelta(seconds=30)
    body = {"cancelled_at": at.isoformat(), "confirm_window_s": 10}
    r = await client.post(f"{C}/devices/me/help/cancelled", json=body, headers={**p["h"], KEY: "cancel-0001"})
    assert r.status_code == 201, r.text
    again = await client.post(f"{C}/devices/me/help/cancelled", json=body, headers={**p["h"], KEY: "cancel-0001"})
    assert again.status_code == 201 and again.json()["id"] == r.json()["id"], "a retry is the same record"
    alerts = await _alerts(p)
    assert [(a["kind"], a["severity"], a["status"]) for a in alerts] == [("help_cancelled", "notice", "resolved")]
    a = alerts[0]
    assert a["resolved_by"] == "Tess, on the watch" and a["details"]["cancelled_by"] == "person"
    assert a["details"]["confirm_window_s"] == 10
    assert dt.datetime.fromisoformat(str(a["resolved_at"])) == at
    assert a["details"]["summary"] == (f"Tess pressed Help on the watch at {at:%H:%M} and answered No (\"I'm fine\") to "
                                       f"\"Do you need help?\" within 10 seconds. No request for help was sent.")
    provider = providers.LogOnlyProvider()
    await escalation.run_workspace(p["jp"], dt.datetime.now(UTC), provider=provider)
    assert provider.log == [], "nothing was asked for, so nobody is messaged"
    # A window outside the watch's range is refused, not stored.
    bad = await client.post(f"{C}/devices/me/help/cancelled", json={"confirm_window_s": 31}, headers={**p["h"], KEY: "cancel-0002"})
    assert bad.status_code == 422


async def test_help_still_opens_the_sos_at_once_when_it_comes(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"}, headers={**p["h"], KEY: "help-0001"})
    assert r.status_code == 201 and r.json()["kind"] == "help_requested" and r.json()["severity"] == "sos"


# ── R9: the Help-button test ────────────────────────────────────────────────

async def test_the_test_is_asked_when_due_and_a_help_press_passes_it_without_an_alert(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    t = _noon_yesterday()
    await _paired_days_before(p, t, 29)
    await cycle.run_workspace(p["jp"], t, rng=random.Random(1))
    assert await _tests(p) == [], "not yet 30 days since the watch was paired"
    await _paired_days_before(p, t, 30)
    due = await _ask_test(client, p, t)
    r = await client.post(f"{C}/devices/me/checkins/{due['id']}/answer",
                          json={"text": "", "via": "button", "choice": "help"}, headers={**p["h"], KEY: "pass-0001"})
    assert r.status_code == 200, r.text
    assert r.json()["answer_summary"] == "Pressed Help: the Help button works."
    [test] = await _tests(p)
    assert test["status"] == "answered" and test["answer_summary"] == "Pressed Help: the Help button works."
    assert await _alerts(p) == [], "a passed test is never an alert"
    # The next one is 30 days after this one, not after the pairing.
    await cycle.run_workspace(p["jp"], t + dt.timedelta(days=2), rng=random.Random(1))
    assert len(await _tests(p)) == 1
    await cycle.run_workspace(p["jp"], t + dt.timedelta(days=30), rng=random.Random(1))
    assert len(await _tests(p)) == 2


async def test_help_as_an_answer_is_refused_on_any_other_question(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    t = _noon_yesterday()
    await cycle.run_workspace(p["jp"], t, rng=random.Random(1))
    due = await cycle.due_checkin(p["jp"], await _device(p), now=t + dt.timedelta(hours=1))
    assert due is not None and due["question_kind"] != "sos_test"
    r = await client.post(f"{C}/devices/me/checkins/{due['id']}/answer",
                          json={"text": "", "via": "button", "choice": "help"}, headers={**p["h"], KEY: "help-answer-01"})
    assert r.status_code == 422


async def test_a_missed_test_tells_the_circle_once_and_a_later_failure_is_recorded_on_the_same_notice(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    t = _noon_yesterday() - dt.timedelta(days=31)
    await _paired_days_before(p, t, 30)
    due = await _ask_test(client, p, t)
    r = await client.post(f"{C}/devices/me/checkins/{due['id']}/missed", headers={**p["h"], KEY: "miss-0001"})
    assert r.status_code == 200, r.text
    [notice] = await _alerts(p, "sos_test_failed")
    assert (notice["severity"], notice["status"]) == ("notice", "open")
    asked = due["asked_at"] if isinstance(due["asked_at"], dt.datetime) else dt.datetime.fromisoformat(due["asked_at"])
    assert notice["details"]["summary"] == (
        f"Tess's Help-button test at {asked:%H:%M} on {asked.day} {asked:%b} did not pass: the Help button was not "
        f"pressed. Please check that the watch is worn, charged and working, and that Tess can press Help.")
    # The watch was heard from just now (the test moved the clock back a month to ask the question), so the
    # only thing to tell the circle is the failed test.
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_devices SET last_seen_at = NOW(), last_sync_at = NOW() WHERE person_id = $1",
                           uuid.UUID(p["id"]))
    provider = providers.LogOnlyProvider()
    out = await escalation.run_workspace(p["jp"], dt.datetime.now(UTC), provider=provider)
    assert out.notices == 1 and out.tiers_run == 0
    assert any("Help-button test" in text for ch, _to, text in provider.log if ch == "sms")
    assert not any(ch == "call" for ch, _to, _t in provider.log), "a notice never rings a phone"
    # A month later the test is answered in words without the press: a failure, on the same open notice.
    t2 = t + dt.timedelta(days=31)
    due2 = await _ask_test(client, p, t2)
    r = await client.post(f"{C}/devices/me/checkins/{due2['id']}/answer", json={"text": "I'm fine", "via": "voice"},
                          headers={**p["h"], KEY: "words-0001"})
    assert r.status_code == 200, r.text
    assert r.json()["answer_summary"] == "Answered without pressing Help: the Help button was not tested."
    [notice] = await _alerts(p, "sos_test_failed")
    assert [x["why"] for x in notice["details"]["tests"]] == [
        "the Help button was not pressed", "Tess answered without pressing Help"]


async def test_a_test_the_watch_never_collects_is_a_failed_test(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    t = _noon_yesterday() - dt.timedelta(days=1)
    await _paired_days_before(p, t, 30)
    await cycle.run_workspace(p["jp"], t, rng=random.Random(1))
    [test] = await _tests(p)
    assert test["status"] == "scheduled"
    await cycle.run_workspace(p["jp"], t + dt.timedelta(minutes=25), rng=random.Random(1))
    [test] = await _tests(p)
    assert test["status"] == "missed"
    [notice] = await _alerts(p, "sos_test_failed")
    assert "the watch did not collect the test" in notice["details"]["summary"]


async def test_no_test_at_night_without_a_watch_while_help_is_open_or_when_turned_off(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    t = _noon_yesterday()
    await _paired_days_before(p, t, 40)
    await cycle.run_workspace(p["jp"], t.replace(hour=20), rng=random.Random(1))
    await cycle.run_workspace(p["jp"], t.replace(hour=23), rng=random.Random(1))
    await cycle.run_workspace(p["jp"], t.replace(hour=8), rng=random.Random(1))
    assert await _tests(p) == [], "only in the day"
    assert (await _set(client, p, sos_test_every_days=0)).status_code == 200
    await cycle.run_workspace(p["jp"], t, rng=random.Random(1))
    assert await _tests(p) == [], "0 is off"
    assert (await _set(client, p, sos_test_every_days=30)).status_code == 200
    r = await client.post(f"{C}/devices/me/help", json={"via": "button"}, headers={**p["h"], KEY: "help-open"})
    assert r.status_code == 201
    await cycle.run_workspace(p["jp"], t, rng=random.Random(1))
    assert await _tests(p) == [], "never while somebody is being helped"
    # A person with no paired watch is never tested.
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": "No Watch", "timezone": "UTC"})
    assert r.status_code == 201
    async with workspace_connection(p["jp"]) as conn:
        settings = await conn.fetchrow("SELECT * FROM care_safety_settings WHERE person_id = $1", uuid.UUID(r.json()["id"]))
        person = await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", uuid.UUID(r.json()["id"]))
        assert await sostest.schedule_due(conn, dict(person), dict(settings), t) is None
