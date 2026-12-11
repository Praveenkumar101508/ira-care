"""Safety audit R44 (D-154) against a real PostgreSQL: the watchdog pages when the care jobs stop,
with no dashboard open; the throttle lives in the database so a restart does not page again; a
failing pager is recorded, not raised; the placeholder number is never a destination."""
from __future__ import annotations

import datetime as dt
import os
import random

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import client, families, pool  # noqa: E402,F401
from tests.tenancy.test_care_continuous_db import _setup  # noqa: E402

from care import checkin_cycle as cycle  # noqa: E402
from care import escalation, ops, providers  # noqa: E402

UTC = dt.timezone.utc


async def _jobs_ran(client, fam) -> dt.datetime:
    await _setup(client, fam)
    now = dt.datetime.now(UTC)
    await cycle.run_cycle_once(now, rng=random.Random(1))
    await escalation.run_once(now)
    return now


async def _ops_rows(pool):
    async with pool.acquire() as conn:
        return [dict(r) for r in await conn.fetch(
            "SELECT status, finished_at, detail FROM job_runs WHERE job = $1 AND started_at >= $2 ORDER BY started_at",
            ops.OPS_ALERT_JOB, ops._ignore_alerts_before)]


async def test_the_jobs_stop_and_one_page_goes_out_within_a_minute_with_no_dashboard_open(client, families, pool, monkeypatch):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    fam = families["a"]
    now = await _jobs_ran(client, fam)
    ops.reset_alert_memory()
    oncall, sms = providers.LogOnlyOnCallProvider(), providers.LogOnlyProvider()
    fine = await ops.watchdog_once(now + dt.timedelta(seconds=30), oncall=oncall, provider=sms)
    assert fine["monitoring_paused"] is False and fine["reasons"] == [] and "ops_alert" not in fine
    assert fine["delivery"]["delivery_problem"] is False and fine["delivery"]["workspaces"] >= 1
    assert fine["error_rates"] == ops.NOT_MEASURED, "the worker serves no requests"
    # Five minutes of silence from the jobs: the next watchdog pass (every 60 s) pages.
    paused = await ops.watchdog_once(now + dt.timedelta(minutes=6), oncall=oncall, provider=sms)
    assert paused["monitoring_paused"] is True and paused["ops_alert"]["sent"] is True
    assert len(oncall.log) == 1 and "monitoring paused" in oncall.log[0][2] and "care_" in oncall.log[0][2]
    assert paused["ops_alert"]["sms"] == {"outcome": "skipped", "detail": "no ops phone configured"}
    assert sms.log == [], "nothing was texted: no number was invented"
    # The record: the page, and the watchdog's own heartbeat.
    rows = await _ops_rows(pool)
    assert [r["status"] for r in rows] == ["succeeded"] and rows[0]["finished_at"] == now + dt.timedelta(minutes=6)
    async with pool.acquire() as conn:
        beat = await conn.fetchval("SELECT max(finished_at) FROM job_runs WHERE job = 'care_watchdog'")
    assert beat is not None
    # A minute later: still paused, not paged again.
    again = await ops.watchdog_once(now + dt.timedelta(minutes=7), oncall=oncall, provider=sms)
    assert again["ops_alert"]["sent"] is False and again["ops_alert"]["reason"] == "already alerted recently"
    assert len(oncall.log) == 1


async def test_a_restart_does_not_page_again_inside_the_repeat_window(client, families, pool, monkeypatch):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    fam = families["a"]
    now = await _jobs_ran(client, fam)
    ops.reset_alert_memory()
    first = providers.LogOnlyOnCallProvider()
    await ops.watchdog_once(now + dt.timedelta(minutes=6), oncall=first)
    assert len(first.log) == 1
    # "Restart": a new process has no memory; only the database row remains.
    ops._last_unrecorded_page_at = None
    fresh = providers.LogOnlyOnCallProvider()
    after = await ops.watchdog_once(now + dt.timedelta(minutes=8), oncall=fresh)
    assert after["ops_alert"]["sent"] is False and fresh.log == []
    # After REPEAT_ALERT_S the condition, still true, is paged again.
    later = await ops.watchdog_once(now + dt.timedelta(minutes=6, seconds=ops.REPEAT_ALERT_S + 1), oncall=fresh)
    assert later["ops_alert"]["sent"] is True and len(fresh.log) == 1


async def test_a_failing_pager_is_recorded_not_raised_and_tried_again_next_pass(client, families, pool, monkeypatch):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    fam = families["a"]
    now = await _jobs_ran(client, fam)
    ops.reset_alert_memory()

    class Broken:
        name, configured = "broken", True
        calls = 0

        async def page(self, **_):
            type(self).calls += 1
            raise ConnectionError("pager down")

    out = await ops.watchdog_once(now + dt.timedelta(minutes=6), oncall=Broken())
    assert out["ops_alert"]["sent"] is False and out["ops_alert"]["oncall"]["outcome"] == "failed"
    assert "ConnectionError" in out["ops_alert"]["oncall"]["detail"]
    rows = await _ops_rows(pool)
    assert [r["status"] for r in rows] == ["failed"]
    retry = await ops.watchdog_once(now + dt.timedelta(minutes=7), oncall=Broken())
    assert retry["ops_alert"]["oncall"]["outcome"] == "failed" and Broken.calls == 2, "a failed page does not throttle the next"
    # A text to a configured phone still gets out when the pager is down.
    monkeypatch.setenv("IRA_CARE_OPS_PHONE", "+440000000001")
    sms = providers.LogOnlyProvider()
    both = await ops.watchdog_once(now + dt.timedelta(minutes=8), oncall=Broken(), provider=sms)
    assert both["ops_alert"]["sent"] is True and sms.log[0][1] == "+440000000001"


async def test_the_placeholder_number_is_never_texted_and_a_real_one_is(client, families, pool, monkeypatch):
    fam = families["a"]
    now = await _jobs_ran(client, fam)
    ops.reset_alert_memory()
    monkeypatch.setenv("IRA_CARE_OPS_PHONE", "+440000000000")
    sms, oncall = providers.LogOnlyProvider(), providers.LogOnlyOnCallProvider()
    out = await ops.watchdog_once(now + dt.timedelta(minutes=6), oncall=oncall, provider=sms)
    assert sms.log == [] and out["ops_alert"]["sms"]["detail"] == "no ops phone configured"
    assert len(oncall.log) == 1
    ops.reset_alert_memory()
    monkeypatch.setenv("IRA_CARE_OPS_PHONE", "+440000000001")
    out = await ops.watchdog_once(now + dt.timedelta(minutes=6), oncall=oncall, provider=sms)
    assert out["ops_alert"]["sms"]["outcome"] == "logged" and sms.log == [("sms", "+440000000001", out["ops_alert"]["text"])]


async def test_the_dashboard_poll_and_the_watchdog_share_one_throttle(client, families, pool, monkeypatch):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    fam = families["a"]
    now = await _jobs_ran(client, fam)
    ops.reset_alert_memory()
    oncall = providers.LogOnlyOnCallProvider()
    async with pool.acquire() as conn:
        polled = await ops.status(conn, now + dt.timedelta(minutes=6), oncall=oncall)
    assert polled["ops_alert"]["sent"] is True and len(oncall.log) == 1
    assert polled["error_rates"]["measured"] is True
    watched = await ops.watchdog_once(now + dt.timedelta(minutes=7), oncall=oncall)
    assert watched["ops_alert"]["sent"] is False and len(oncall.log) == 1, "the watchdog saw the dashboard's page"


async def test_a_high_error_rate_pages_from_the_api_process(client, families, pool, monkeypatch):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    monkeypatch.setenv("IRA_CARE_ERROR_RATE_ALERT_PER_MIN", "3")
    fam = families["a"]
    now = await _jobs_ran(client, fam)
    ops.reset_alert_memory()
    counter = ops.ErrorRateCounter()
    for _ in range(3):
        counter.record(500, now)
    oncall = providers.LogOnlyOnCallProvider()
    out = await ops.watchdog_once(now + dt.timedelta(seconds=30), oncall=oncall, error_counter=counter)
    assert out["monitoring_paused"] is False and out["error_rates"]["over_threshold"] is True
    assert out["reasons"] == ["3 server errors in the last minute (threshold 3)"]
    assert out["ops_alert"]["sent"] is True and "server errors" in oncall.log[0][2]
