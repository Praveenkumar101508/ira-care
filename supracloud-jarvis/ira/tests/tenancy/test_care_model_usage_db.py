"""Every call to the conversation model is on the record, and a model that is down is noticed
and paged, against a real PostgreSQL (safety audit R3, R46; D-162).

A talk from the watch writes one row per model call for that person, holding the shape of the
call and none of its words; with the model broken the person still hears the fixed line and the
failures are recorded; the watchdog pages once the failures have gone on long enough, with no
dashboard open; the operator page adds up each organisation's month; another family cannot read
the rows; the application role can insert and delete but never update; the retention purge and
the person's erasure reach the rows.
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
from tests.tenancy.test_care_continuous_db import _setup as _continuous_setup  # noqa: E402
from tests.tenancy.test_operator_console_db import act_as, admins  # noqa: E402,F401

from care import checkin_cycle as cycle  # noqa: E402
from care import conversation as conv  # noqa: E402
from care import emergency_judge as ej  # noqa: E402
from care import escalation, model_usage as mu, ops, providers, retention  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402

C = "/api/v1/care"
UTC = dt.timezone.utc


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setenv(ej.MODE_ENV, "off")
    conv.use_model(conv.FakeModel())
    mu.recorder.reset()
    yield
    conv.use_model(None)
    mu.recorder.reset()


async def _setup(client, fam) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": "Test Person", "preferred_name": "Tess", "timezone": "UTC"})
    person = r.json()
    await consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    person["h"] = {"X-Device-Token": paired["device_token"]}
    person["jp"] = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    return person


async def _rows(p) -> list[dict]:
    async with workspace_connection(p["jp"]) as conn:
        return [dict(r) for r in await conn.fetch("SELECT * FROM care_model_usage ORDER BY at")]


def _lines(text: str) -> list[dict]:
    return [json.loads(ln) for ln in text.strip().splitlines()]


async def test_a_talk_is_counted_for_the_person_without_its_words_and_a_broken_model_is_counted_too(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    r = await client.post(f"{C}/devices/me/talk", json={"text": "I had a lovely walk this morning"}, headers=p["h"])
    assert r.status_code == 200
    assert _lines(r.text)[-1]["source"] == "fake"
    rows = await _rows(p)
    assert len(rows) == 1
    (row,) = rows
    assert (row["kind"], row["outcome"], row["model"], row["error"]) == ("talk", "ok", "fake", "")
    assert row["person_id"] == uuid.UUID(p["id"]) and row["chars_in"] > 0 and row["chars_out"] > 0
    assert row["latency_ms"] >= 0 and row["first_token_ms"] is not None
    assert "walk" not in json.dumps(rows, default=str) and "Tess" not in json.dumps(rows, default=str), "the shape, never the words"

    # The model server is down: the person hears the fixed line (R3, unchanged) and the failure is recorded.
    conv.use_model(conv.FakeModel(broken=True))
    r = await client.post(f"{C}/devices/me/talk", json={"text": "I had a lovely walk this morning"}, headers=p["h"])
    lines = _lines(r.text)
    assert lines[-1]["source"] == "template"
    assert [ln["sentence"] for ln in lines if "sentence" in ln][-1] == conv.FALLBACK_LINE.format(name="Tess", carer="your carer")
    rows = await _rows(p)
    assert [(r_["kind"], r_["outcome"], r_["error"]) for r_ in rows] == [("talk", "ok", ""), ("talk", "failed", "RuntimeError")]
    assert mu.recorder.consecutive_failures == 1


async def test_a_composed_question_and_the_read_answer_are_counted(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    # These routes run on the real clock, so quiet hours are switched off for this person.
    s = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    body.update(quiet_start="00:00", quiet_end="00:00")
    assert (await client.put(f"{C}/people/{p['id']}/settings", json=body)).status_code == 200
    assert (await client.post(f"{C}/people/{p['id']}/checkins/ask-now", json={"kind": "mood"})).status_code == 201
    due = (await client.get(f"{C}/devices/me/checkins/due", headers=p["h"])).json()["checkin"]
    assert due is not None and due["question_source"] == "model"
    rows = await _rows(p)
    assert [(r["kind"], r["outcome"]) for r in rows] == [("question", "ok")] and rows[0]["person_id"] == uuid.UUID(p["id"])
    r = await client.post(f"{C}/devices/me/checkins/{due['id']}/answer", json={"text": "I'm fine thank you", "via": "voice"}, headers=p["h"])
    assert r.status_code == 200, r.text
    rows = await _rows(p)
    assert [(r_["kind"], r_["outcome"]) for r_ in rows] == [("question", "ok"), ("answer", "ok")]


async def test_the_watchdog_pages_once_the_model_has_been_down_long_enough_with_no_dashboard_open(client, families, pool, monkeypatch):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    # One minute and three calls here so the whole story fits inside the jobs' five-minute heartbeat window;
    # the defaults are fifteen minutes and three calls (tests/care/test_care_model_usage_rules.py).
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_MINUTES", "1")
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_CALLS", "3")
    fam = families["a"]
    p = await _continuous_setup(client, fam)
    p["h"] = {"X-Device-Token": p["token"]}
    now = dt.datetime.now(UTC)
    await cycle.run_cycle_once(now)
    await escalation.run_once(now)
    ops.reset_alert_memory()
    oncall = providers.LogOnlyOnCallProvider()
    conv.use_model(conv.FakeModel(broken=True))
    for _ in range(2):
        await client.post(f"{C}/devices/me/talk", json={"text": "hello there"}, headers=p["h"])
    # Two failures: "failing", shown but not paged.
    out = await ops.watchdog_once(now + dt.timedelta(seconds=30), oncall=oncall)
    assert out["monitoring_paused"] is False
    assert out["model_health"]["state"] == "failing" and out["reasons"] == [] and oncall.log == []
    await client.post(f"{C}/devices/me/talk", json={"text": "hello there"}, headers=p["h"])
    # Three failures but under a minute: still a busy moment, not an outage.
    out = await ops.watchdog_once(now + dt.timedelta(seconds=40), oncall=oncall)
    assert out["model_health"]["state"] == "failing" and oncall.log == []
    # Three failures over more than a minute: down, and one page goes out, with no dashboard open.
    out = await ops.watchdog_once(now + dt.timedelta(minutes=2), oncall=oncall)
    assert out["model_health"]["state"] == "down" and out["model_health"]["down"] is True
    assert len(out["reasons"]) == 1 and out["reasons"][0].startswith("the conversation model is down: 3 calls in a row have failed")
    assert out["ops_alert"]["sent"] is True and len(oncall.log) == 1 and "conversation model is down" in oncall.log[0][2]
    assert "templates" in oncall.log[0][2], "the page says what people are getting meanwhile"
    # The next pass inside the repeat window does not page again; one answer clears the state.
    out = await ops.watchdog_once(now + dt.timedelta(minutes=3), oncall=oncall)
    assert out["model_health"]["down"] is True and len(oncall.log) == 1
    conv.use_model(conv.FakeModel())
    await client.post(f"{C}/devices/me/talk", json={"text": "hello there"}, headers=p["h"])
    out = await ops.watchdog_once(now + dt.timedelta(minutes=4), oncall=oncall)
    assert out["model_health"]["state"] == "answering" and out["reasons"] == []
    # The dashboard's own status carries the same reading.
    client.act_as(fam, "admin", "workspace_admin")
    s = (await client.get(f"{C}/ops/status")).json()
    assert s["model"] == "fake" and s["model_health"]["state"] == "answering"


async def test_the_operator_page_adds_up_each_organisations_month_and_another_family_cannot_read_the_rows(client, families, admins):
    a, b = families["a"], families["b"]
    p = await _setup(client, a)
    for _ in range(3):
        await client.post(f"{C}/devices/me/talk", json={"text": "I had a lovely walk"}, headers=p["h"])
    conv.use_model(conv.FakeModel(broken=True))
    await client.post(f"{C}/devices/me/talk", json={"text": "I had a lovely walk"}, headers=p["h"])
    # Another family's workspace sees nothing (RLS), with or without a person of its own.
    jp_b = cycle.job_principal(b["tenant_id"], b["workspace_id"])
    async with workspace_connection(jp_b) as conn:
        assert await conn.fetchval("SELECT count(*) FROM care_model_usage") == 0
    op = await admins()
    act_as(client, families, op)
    h = (await client.get(f"{C}/operator/health")).json()
    assert h["model"]["name"] == "fake" and h["model"]["state"] == "failing" and h["model"]["down"] is False
    assert h["model"]["down_after_minutes"] == 15 and h["model"]["down_after_calls"] == 3
    month = h["model_usage"]
    assert month["month"] == dt.datetime.now(UTC).strftime("%Y-%m")
    mine = next(o for o in month["by_organisation"] if o["tenant_id"] == str(a["tenant_id"]))
    assert mine["calls"] == 4 and mine["failed"] == 1 and mine["people"] == 1 and mine["chars_in"] > 0 and mine["seconds"] >= 0
    others = [o for o in month["by_organisation"] if o["tenant_id"] != str(a["tenant_id"])]
    assert all(o["calls"] == 0 for o in others)
    assert "price" not in json.dumps(month).lower() and "cost" not in json.dumps(month).lower(), "counts only; no price is set here"


async def test_the_application_role_cannot_change_a_row_and_retention_and_erasure_remove_them(client, families, pool):
    fam = families["a"]
    p = await _setup(client, fam)
    await client.post(f"{C}/devices/me/talk", json={"text": "I had a lovely walk"}, headers=p["h"])
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        async with workspace_connection(p["jp"]) as conn:
            await conn.execute("UPDATE care_model_usage SET outcome = 'ok' WHERE person_id = $1", uuid.UUID(p["id"]))
    async with workspace_connection(p["jp"]) as conn:
        # An old row, as the retention purge would find it a year on.
        await conn.execute(
            "INSERT INTO care_model_usage (person_id, at, model, kind, outcome, latency_ms) VALUES ($1, $2, 'fake', 'talk', 'ok', 5)",
            uuid.UUID(p["id"]), dt.datetime.now(UTC) - dt.timedelta(days=400))
        assert await conn.fetchval("SELECT count(*) FROM care_model_usage WHERE person_id = $1", uuid.UUID(p["id"])) == 2
    assert ("care_model_usage", "at") in retention.PURGED
    out = await retention.run_workspace(p["jp"], dt.datetime.now(UTC))
    assert out.deleted.get("care_model_usage") == 1
    async with workspace_connection(p["jp"]) as conn:
        assert await conn.fetchval("SELECT count(*) FROM care_model_usage WHERE person_id = $1", uuid.UUID(p["id"])) == 1
    # Erasure of the person takes the rest with it (ON DELETE CASCADE).
    client.act_as(fam, "admin", "workspace_admin")
    async with workspace_connection(p["jp"]) as conn:
        await conn.execute("DELETE FROM care_people WHERE id = $1", uuid.UUID(p["id"]))
        assert await conn.fetchval("SELECT count(*) FROM care_model_usage") == 0
