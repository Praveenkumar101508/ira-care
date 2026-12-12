"""One medication schedule, asked once (safety audit R6, D-158; migration 130).

Real HTTP stack, real PostgreSQL as `ira_app`, the clock moved by hand. Proves:

* the check-in cycle makes ONE `care_reminders` row per medication time per local day
  (`personal.materialise_medication_reminders`), running it again makes no second row, and a
  carer's reminder for the same dose cannot make a second one either;
* the ordinary question rotation never asks about a dose itself, so a medicine with one time is
  asked about exactly once a day whichever path runs first;
* a dose already on the record is not asked about;
* both UK clock changes: a medicine due 01:30 is asked once on the overlap day and at the first
  valid instant, once, on the gap day;
* a dose never asked about (the worker down, quiet hours) is written as `missed`, source `system`,
  after `medication_missed_after_minutes`, so the dashboard shows it;
* `POST /people/{id}/reminders` honours an Idempotency-Key and refuses an identical reminder
  made within a minute (409).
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

from tests.tenancy._care_fixtures import client, consent_to_monitoring, families, pool  # noqa: E402,F401

from care import checkin_cycle as cycle  # noqa: E402
from care import personal  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc
#: An ordinary Tuesday after this file was written: the medication is on the record before the day.
DAY = dt.date(2027, 1, 12)


def _utc(*args) -> dt.datetime:
    return dt.datetime(*args, tzinfo=UTC)


async def _setup(client, fam, *, timezone="UTC", times=("08:00",), quiet=False, missed_after=None) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": "Test Person", "preferred_name": "Tess", "timezone": timezone})
    assert r.status_code == 201, r.text
    person = r.json()
    r = await client.post(f"{C}/people/{person['id']}/circle", json={
        "display_name": "Sravani", "role": "family", "relationship": "daughter", "user_id": str(fam["member"])})
    assert r.status_code == 201, r.text
    s = (await client.get(f"{C}/people/{person['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    if not quiet:
        body["quiet_start"], body["quiet_end"] = "00:00", "00:00"
    if missed_after is not None:
        body["medication_missed_after_minutes"] = missed_after
    r = await client.put(f"{C}/people/{person['id']}/settings", json=body)
    assert r.status_code == 200, r.text
    if times:
        r = await client.post(f"{C}/people/{person['id']}/medications", json={"name": "Blue tablet", "dose": "1", "times": list(times)})
        assert r.status_code == 201, r.text
        person["medication"] = r.json()
    await consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    assert r.status_code == 201, r.text
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    person["h"] = {"X-Device-Token": paired["device_token"]}
    person["device"] = dict(paired, person_id=uuid.UUID(person["id"]), id=uuid.UUID(paired["id"]))
    person["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    return person


async def _rows(p, table: str, where: str = "", *args) -> list[dict]:
    async with workspace_connection(p["jp"]) as conn:
        return [dict(r) for r in await conn.fetch(
            f"SELECT * FROM {table} WHERE person_id = $1 {where} ORDER BY due_at" if table != "care_checkins"  # noqa: S608
            else f"SELECT * FROM care_checkins WHERE person_id = $1 {where} ORDER BY scheduled_at, asked_at NULLS LAST",  # noqa: S608
            uuid.UUID(p["id"]), *args)]


async def _reminders(p) -> list[dict]:
    return await _rows(p, "care_reminders", "AND kind = 'medication'")


async def _events(p) -> list[dict]:
    return await _rows(p, "care_medication_events")


async def _medication_checkins(p) -> list[dict]:
    return await _rows(p, "care_checkins", "AND question_kind = 'medication'")


async def _cycle(p, now: dt.datetime, seed: int = 1):
    return await cycle.run_workspace(p["jp"], now, rng=random.Random(seed))


async def _answer_twice(p, now: dt.datetime) -> None:
    """The watch collects the dose question and the person says yes, twice (the two-step rule)."""
    due = await cycle.due_checkin(p["jp"], p["device"], now, rng=random.Random(1))
    assert due is not None and due["question_kind"] == "medication" and due["reminder_id"], due
    out = await cycle.record_answer(p["jp"], p["device"], due["id"], "yes I have", now=now + dt.timedelta(seconds=20))
    assert out["reminder"]["status"] == "confirming", out
    due2 = await cycle.due_checkin(p["jp"], p["device"], now + dt.timedelta(seconds=30), rng=random.Random(1))
    assert due2 is not None and due2["id"] != due["id"] and "Is that right?" in due2["question_text"], due2
    out = await cycle.record_answer(p["jp"], p["device"], due2["id"], "yes that's right", now=now + dt.timedelta(seconds=40))
    assert out["reminder"]["status"] == "confirmed", out


# ── One schedule ─────────────────────────────────────────────────────────────

async def test_a_medication_with_one_time_is_asked_exactly_once_a_day_when_the_cycle_runs_first(client, families):
    p = await _setup(client, families["a"])
    med_id = p["medication"]["id"]
    # 07:00: the day's dose is materialised as a pending reminder; nothing is asked yet.
    out = await _cycle(p, _utc(2027, 1, 12, 7, 0))
    assert out.materialised == 1 and out.reminders_asked == 0
    rem = await _reminders(p)
    assert len(rem) == 1 and rem[0]["status"] == "pending" and rem[0]["source"] == "schedule"
    assert str(rem[0]["medication_id"]) == med_id and rem[0]["due_at"] == _utc(2027, 1, 12, 8, 0)
    assert await _medication_checkins(p) == []
    # The ordinary question at 07:15-07:20 is never about the tablet, even an hour before it is due.
    ordinary = await cycle.due_checkin(p["jp"], p["device"], _utc(2027, 1, 12, 7, 21), rng=random.Random(1))
    assert ordinary is not None and ordinary["question_kind"] != "medication" and ordinary["reminder_id"] is None
    assert "tablet" not in ordinary["question_text"].lower()
    await cycle.record_answer(p["jp"], p["device"], ordinary["id"], "fine thanks", now=_utc(2027, 1, 12, 7, 22))
    # 08:00: the reminder becomes the one question about the dose, bound to the medicine and the time.
    out = await _cycle(p, _utc(2027, 1, 12, 8, 0))
    assert out.reminders_asked == 1 and out.materialised == 0
    asked = await _medication_checkins(p)
    assert len(asked) == 1 and asked[0]["reminder_id"] == rem[0]["id"]
    assert str(asked[0]["medication_id"]) == med_id and asked[0]["dose_due_at"] == _utc(2027, 1, 12, 8, 0)
    due = await cycle.due_checkin(p["jp"], p["device"], _utc(2027, 1, 12, 8, 0, 30), rng=random.Random(1))
    assert due["id"] == asked[0]["id"] and "Blue tablet" in due["question_text"] and "Have you taken it" in due["question_text"]
    await _answer_twice(p, _utc(2027, 1, 12, 8, 1))
    events = await _events(p)
    assert len(events) == 1 and events[0]["status"] == "taken" and events[0]["due_at"] == _utc(2027, 1, 12, 8, 0)
    # The rest of the day: more passes, more ordinary questions, never the tablet again.
    for hour in (8, 9, 12, 16, 20):
        await _cycle(p, _utc(2027, 1, 12, hour, 30), seed=hour)
        later = await cycle.due_checkin(p["jp"], p["device"], _utc(2027, 1, 12, hour, 59), rng=random.Random(hour))
        if later is not None:
            assert later["question_kind"] != "medication" and "tablet" not in later["question_text"].lower(), later
            await cycle.record_answer(p["jp"], p["device"], later["id"], "all fine", now=_utc(2027, 1, 12, hour, 59, 30))
    assert len(await _reminders(p)) == 1
    assert len([c for c in await _medication_checkins(p) if "Is that right" not in (c["question_text"] or "")]) == 1
    assert len(await _events(p)) == 1
    # Tomorrow is another dose: one new row, one new question.
    out = await _cycle(p, _utc(2027, 1, 13, 8, 0))
    assert out.materialised == 1 and out.reminders_asked == 1
    assert [r["due_at"] for r in await _reminders(p)] == [_utc(2027, 1, 12, 8, 0), _utc(2027, 1, 13, 8, 0)]


async def test_a_medication_is_asked_exactly_once_when_a_carer_sets_the_reminder_first(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    client.act_as(fam, "member", "member")
    r = await client.post(f"{C}/people/{p['id']}/reminders", json={
        "text": "Blue tablet", "kind": "medication", "medication_id": p["medication"]["id"], "due_at": _utc(2027, 1, 12, 8, 0).isoformat()})
    assert r.status_code == 201, r.text
    # The cycle finds the carer's row for the dose and adds none of its own.
    out = await _cycle(p, _utc(2027, 1, 12, 7, 30))
    assert out.materialised == 0
    out = await _cycle(p, _utc(2027, 1, 12, 8, 0))
    assert out.materialised == 0 and out.reminders_asked == 1
    rem = await _reminders(p)
    assert len(rem) == 1 and rem[0]["id"] == uuid.UUID(r.json()["id"]) and rem[0]["source"] == "family"
    assert len(await _medication_checkins(p)) == 1


async def test_a_carer_cannot_add_a_second_reminder_for_a_dose_the_schedule_already_holds(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    await _cycle(p, _utc(2027, 1, 12, 7, 0))
    client.act_as(fam, "member", "member")
    r = await client.post(f"{C}/people/{p['id']}/reminders", json={
        "text": "Blue tablet", "kind": "medication", "medication_id": p["medication"]["id"], "due_at": _utc(2027, 1, 12, 8, 0).isoformat()})
    assert r.status_code == 409, r.text
    assert "already" in r.json()["message"].lower()
    assert len(await _reminders(p)) == 1
    # A different dose time is a different reminder and is allowed.
    r = await client.post(f"{C}/people/{p['id']}/reminders", json={
        "text": "Blue tablet", "kind": "medication", "medication_id": p["medication"]["id"], "due_at": _utc(2027, 1, 12, 20, 0).isoformat()})
    assert r.status_code == 201, r.text


async def test_running_the_materialiser_twice_makes_no_second_row(client, families):
    p = await _setup(client, families["a"], times=("08:00", "20:00"))
    async with workspace_connection(p["jp"]) as conn:
        person = dict(await conn.fetchrow("SELECT * FROM care_people WHERE id = $1", uuid.UUID(p["id"])))
        assert await personal.materialise_medication_reminders(conn, person, _utc(2027, 1, 12, 6, 0)) == 2
        assert await personal.materialise_medication_reminders(conn, person, _utc(2027, 1, 12, 6, 0)) == 0
        assert await personal.materialise_medication_reminders(conn, person, _utc(2027, 1, 12, 21, 0)) == 0
        # A medicine taken off the list is not scheduled.
        await conn.execute("UPDATE care_medications SET active = FALSE WHERE id = $1", uuid.UUID(p["medication"]["id"]))
        assert await personal.materialise_medication_reminders(conn, person, _utc(2027, 1, 13, 6, 0)) == 0
    rem = await _reminders(p)
    assert [r["due_at"] for r in rem] == [_utc(2027, 1, 12, 8, 0), _utc(2027, 1, 12, 20, 0)]
    assert all(r["status"] == "pending" and r["source"] == "schedule" and r["text"] == "Blue tablet" for r in rem)


async def test_a_dose_is_not_scheduled_for_a_time_before_the_medicine_was_put_on_the_record(client, families):
    """A carer adding "Blue tablet at 08:00" at three in the afternoon means from tomorrow; today's
    08:00 must not appear as a missed dose."""
    fam = families["a"]
    p = await _setup(client, fam)
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_medications SET created_at = $2, updated_at = $2 WHERE id = $1",
                           uuid.UUID(p["medication"]["id"]), _utc(2027, 1, 12, 15, 0))
    out = await _cycle(p, _utc(2027, 1, 12, 15, 5))
    assert out.materialised == 0 and out.missed_never_asked == 0
    assert await _reminders(p) == [] and await _events(p) == []
    out = await _cycle(p, _utc(2027, 1, 13, 8, 0))
    assert out.materialised == 1 and out.reminders_asked == 1


async def test_a_dose_already_on_the_record_is_not_asked_about(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    await _cycle(p, _utc(2027, 1, 12, 7, 0))
    # The daughter saw the tablet taken at ten to eight and wrote it down.
    client.act_as(fam, "member", "member")
    r = await client.post(f"{C}/people/{p['id']}/medication-events", json={
        "medication_id": p["medication"]["id"], "due_at": _utc(2027, 1, 12, 8, 0).isoformat(), "status": "taken"})
    assert r.status_code == 201, r.text
    out = await _cycle(p, _utc(2027, 1, 12, 8, 0))
    assert out.reminders_asked == 0
    rem = await _reminders(p)
    assert len(rem) == 1 and rem[0]["status"] == "confirmed" and rem[0]["asked_count"] == 0
    assert await _medication_checkins(p) == []
    events = await _events(p)
    assert len(events) == 1 and events[0]["status"] == "taken" and events[0]["source"] == "family_report"
    # And no later pass calls it missed.
    out = await _cycle(p, _utc(2027, 1, 12, 11, 0))
    assert out.missed_never_asked == 0 and len(await _events(p)) == 1


# ── The clock changes ────────────────────────────────────────────────────────

async def test_a_medicine_due_in_the_overlap_hour_is_asked_once_not_twice(client, families):
    """31 October 2027: 01:30 happens at 00:30 UTC (BST) and again at 01:30 UTC (GMT)."""
    p = await _setup(client, families["a"], timezone="Europe/London", times=("01:30",))
    out = await _cycle(p, _utc(2027, 10, 30, 23, 0))         # 00:00 BST: the day's dose is planted
    assert out.materialised == 1
    rem = await _reminders(p)
    assert len(rem) == 1 and rem[0]["due_at"] == _utc(2027, 10, 31, 0, 30), "the first 01:30"
    out = await _cycle(p, _utc(2027, 10, 31, 0, 29))
    assert out.reminders_asked == 0
    out = await _cycle(p, _utc(2027, 10, 31, 0, 30))
    assert out.reminders_asked == 1
    await _answer_twice(p, _utc(2027, 10, 31, 0, 31))
    # The clocks go back; it is 01:30 again. Nothing is planted, nothing is asked.
    for minute in (0, 29, 30, 31, 59):
        out = await _cycle(p, _utc(2027, 10, 31, 1, minute), seed=minute)
        assert out.materialised == 0 and out.reminders_asked == 0 and out.missed_never_asked == 0, (minute, out)
    out = await _cycle(p, _utc(2027, 10, 31, 4, 0))
    assert out.materialised == 0 and out.missed_never_asked == 0
    assert len(await _reminders(p)) == 1
    asked = [c for c in await _medication_checkins(p) if "Is that right" not in (c["question_text"] or "")]
    assert len(asked) == 1
    events = await _events(p)
    assert len(events) == 1 and events[0]["status"] == "taken" and events[0]["due_at"] == _utc(2027, 10, 31, 0, 30)
    # The next day's dose is an ordinary 01:30 GMT.
    out = await _cycle(p, _utc(2027, 11, 1, 1, 30))
    assert out.materialised == 1 and out.reminders_asked == 1
    assert (await _reminders(p))[-1]["due_at"] == _utc(2027, 11, 1, 1, 30)


async def test_a_medicine_due_in_the_gap_is_asked_at_the_first_valid_instant_and_once(client, families):
    """28 March 2027: 01:30 never happens; the clocks go forward at 01:00 UTC."""
    p = await _setup(client, families["a"], timezone="Europe/London", times=("01:30",))
    out = await _cycle(p, _utc(2027, 3, 28, 0, 30))
    assert out.materialised == 1
    rem = await _reminders(p)
    assert len(rem) == 1 and rem[0]["due_at"] == _utc(2027, 3, 28, 1, 0), "the moment the clocks go forward"
    assert (await _cycle(p, _utc(2027, 3, 28, 0, 59))).reminders_asked == 0
    out = await _cycle(p, _utc(2027, 3, 28, 1, 0))
    assert out.reminders_asked == 1
    await _answer_twice(p, _utc(2027, 3, 28, 1, 1))
    for minute in (30, 31):                                   # "02:30 BST" and "01:30 UTC": the old wall-clock reading
        out = await _cycle(p, _utc(2027, 3, 28, 1, minute), seed=minute)
        assert out.materialised == 0 and out.reminders_asked == 0 and out.missed_never_asked == 0
    out = await _cycle(p, _utc(2027, 3, 28, 4, 0))
    assert out.materialised == 0 and out.missed_never_asked == 0
    assert len(await _reminders(p)) == 1
    events = await _events(p)
    assert len(events) == 1 and events[0]["status"] == "taken" and events[0]["due_at"] == _utc(2027, 3, 28, 1, 0)
    # Yesterday and tomorrow are ordinary: 01:30 GMT the day before, 01:30 BST the day after.
    out = await _cycle(p, _utc(2027, 3, 29, 0, 30))
    assert out.materialised == 1 and out.reminders_asked == 1
    assert (await _reminders(p))[-1]["due_at"] == _utc(2027, 3, 29, 0, 30)


# ── Missed, never asked ──────────────────────────────────────────────────────

async def test_a_dose_never_asked_about_is_written_down_as_missed_for_the_dashboard(client, families):
    """The worker was down from before eight until one minute past ten: the dose was never asked
    about. With the default two hours it is recorded missed, by the system, and shown."""
    fam = families["a"]
    p = await _setup(client, fam)
    out = await _cycle(p, _utc(2027, 1, 12, 10, 1))
    assert out.materialised == 1 and out.missed_never_asked == 1 and out.reminders_asked == 0
    rem = await _reminders(p)
    assert len(rem) == 1 and rem[0]["status"] == "missed" and rem[0]["asked_count"] == 0 and rem[0]["done_at"] is not None
    assert await _medication_checkins(p) == [], "too late to ask: it is written down, not asked two hours on"
    events = await _events(p)
    assert len(events) == 1
    assert (events[0]["status"], events[0]["source"], events[0]["confirmed_via"]) == ("missed", "system", "none")
    assert events[0]["due_at"] == _utc(2027, 1, 12, 8, 0) and events[0]["checkin_id"] is None
    # Again: nothing doubles.
    out = await _cycle(p, _utc(2027, 1, 12, 10, 2))
    assert out.missed_never_asked == 0 and len(await _events(p)) == 1
    # The dashboard's own route shows it.
    client.act_as(fam, "member", "member")
    shown = (await client.get(f"{C}/people/{p['id']}/medication-events")).json()["events"]
    assert len(shown) == 1 and shown[0]["status"] == "missed" and shown[0]["source"] == "system"


async def test_a_dose_still_within_the_missed_window_is_asked_not_written_off(client, families):
    p = await _setup(client, families["a"])
    out = await _cycle(p, _utc(2027, 1, 12, 9, 59))
    assert out.materialised == 1 and out.reminders_asked == 1 and out.missed_never_asked == 0
    assert await _events(p) == []


async def test_the_missed_window_is_the_persons_setting(client, families):
    fam = families["a"]
    p = await _setup(client, fam, missed_after=30)
    out = await _cycle(p, _utc(2027, 1, 12, 8, 29))
    assert out.reminders_asked == 1 and out.missed_never_asked == 0
    p2 = await _setup(client, fam, missed_after=30)
    out = await _cycle(p2, _utc(2027, 1, 12, 8, 31))
    assert out.reminders_asked == 0 and out.missed_never_asked == 1
    # The setting has a floor and a ceiling.
    client.act_as(fam, "admin", "workspace_admin")
    s = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    assert s["medication_missed_after_minutes"] == 30
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    for bad in (10, 1000):
        assert (await client.put(f"{C}/people/{p['id']}/settings", json=dict(body, medication_missed_after_minutes=bad))).status_code == 422


async def test_a_dose_due_in_quiet_hours_is_never_asked_and_so_is_recorded_missed(client, families):
    p = await _setup(client, families["a"], times=("23:00",), quiet=True)     # quiet 22:00 to 07:00
    out = await _cycle(p, _utc(2027, 1, 12, 23, 0))
    assert out.materialised == 1 and out.reminders_asked == 0, "quiet hours: IRA does not ask"
    out = await _cycle(p, _utc(2027, 1, 13, 0, 59))
    assert out.missed_never_asked == 0
    out = await _cycle(p, _utc(2027, 1, 13, 1, 1))
    assert out.missed_never_asked == 1
    events = await _events(p)
    assert len(events) == 1 and events[0]["status"] == "missed" and events[0]["due_at"] == _utc(2027, 1, 12, 23, 0)
    assert (await _reminders(p))[0]["status"] == "missed"


async def test_a_reminder_that_was_asked_is_not_the_never_asked_rule_s_business(client, families):
    """Asked and not answered goes the existing way: asked again once, then missed as 'unknown'
    (care/personal.py::missed). The never-asked sweep must not write over that."""
    p = await _setup(client, families["a"])
    await _cycle(p, _utc(2027, 1, 12, 8, 0))
    assert (await _reminders(p))[0]["asked_count"] == 1
    out = await _cycle(p, _utc(2027, 1, 12, 10, 30))
    assert out.missed_never_asked == 0
    assert all(e["status"] != "missed" for e in await _events(p))


# ── Idempotency on POST /people/{id}/reminders ───────────────────────────────

async def test_the_same_reminder_sent_twice_with_a_key_is_made_once(client, families):
    fam = families["a"]
    p = await _setup(client, fam, times=())
    client.act_as(fam, "member", "member")
    body = {"text": "ring Sravani", "kind": "reminder", "due_at": _utc(2027, 1, 12, 15, 0).isoformat()}
    key = str(uuid.uuid4())
    first = await client.post(f"{C}/people/{p['id']}/reminders", json=body, headers={"Idempotency-Key": key})
    assert first.status_code == 201, first.text
    again = await client.post(f"{C}/people/{p['id']}/reminders", json=body, headers={"Idempotency-Key": key})
    assert again.status_code == 201 and again.headers.get("X-Idempotent-Replay") == "true", again.text
    assert again.json()["id"] == first.json()["id"]
    # The same key with different words is still the first reminder: the key names the request.
    changed = await client.post(f"{C}/people/{p['id']}/reminders", json=dict(body, text="ring the chemist"), headers={"Idempotency-Key": key})
    assert changed.status_code == 201 and changed.json()["id"] == first.json()["id"]
    rows = await _rows(p, "care_reminders")
    assert len(rows) == 1 and rows[0]["idempotency_key"] == key
    # The watch's header name is accepted too.
    r = await client.post(f"{C}/people/{p['id']}/reminders", json=dict(body, text="water the plants"), headers={"X-Idempotency-Key": "plants-0001"})
    assert r.status_code == 201
    r = await client.post(f"{C}/people/{p['id']}/reminders", json=dict(body, text="water the plants"), headers={"X-Idempotency-Key": "plants-0001"})
    assert r.status_code == 201 and r.headers.get("X-Idempotent-Replay") == "true"
    assert len(await _rows(p, "care_reminders")) == 2
    # A key the server cannot store is refused before anything is made.
    r = await client.post(f"{C}/people/{p['id']}/reminders", json=dict(body, text="the bins"), headers={"Idempotency-Key": "short"})
    assert r.status_code == 422 and len(await _rows(p, "care_reminders")) == 2


async def test_an_identical_reminder_within_a_minute_is_refused_without_a_key(client, families):
    fam = families["a"]
    p = await _setup(client, fam, times=())
    client.act_as(fam, "member", "member")
    body = {"text": "ring Sravani", "kind": "reminder", "due_at": _utc(2027, 1, 12, 15, 0).isoformat()}
    first = await client.post(f"{C}/people/{p['id']}/reminders", json=body)
    assert first.status_code == 201, first.text
    again = await client.post(f"{C}/people/{p['id']}/reminders", json=body)
    assert again.status_code == 409, again.text
    assert "same reminder" in again.json()["message"].lower()
    assert len(await _rows(p, "care_reminders")) == 1
    # Different words, or a different time, is a different reminder.
    assert (await client.post(f"{C}/people/{p['id']}/reminders", json=dict(body, text="ring the chemist"))).status_code == 201
    assert (await client.post(f"{C}/people/{p['id']}/reminders", json=dict(body, due_at=_utc(2027, 1, 12, 16, 0).isoformat()))).status_code == 201
    # The same words again more than a minute later is deliberate.
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("UPDATE care_reminders SET created_at = created_at - interval '61 seconds'")
    assert (await client.post(f"{C}/people/{p['id']}/reminders", json=body)).status_code == 201
    assert len(await _rows(p, "care_reminders")) == 4


async def test_the_person_s_own_key_does_not_replay_someone_else_s(client, families):
    fam = families["a"]
    p = await _setup(client, fam, times=())
    body = {"text": "ring Sravani", "kind": "reminder", "due_at": _utc(2027, 1, 12, 15, 0).isoformat()}
    client.act_as(fam, "member", "member")
    r1 = await client.post(f"{C}/people/{p['id']}/reminders", json=body, headers={"Idempotency-Key": "shared-key-0001"})
    assert r1.status_code == 201
    client.act_as(fam, "admin", "workspace_admin")
    r2 = await client.post(f"{C}/people/{p['id']}/reminders", json=dict(body, text="ring the doctor"), headers={"Idempotency-Key": "shared-key-0001"})
    assert r2.status_code == 201 and r2.json()["id"] != r1.json()["id"] and not r2.headers.get("X-Idempotent-Replay")
