"""The watchdog's pure parts (safety audit R44, D-154): the error-rate counter, the operations phone
that is never a placeholder, the thresholds from the environment, and the scheduler job."""
from __future__ import annotations

import asyncio
import datetime as dt

from care import ops, providers
from care import scheduler as cs

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 11, 3, 0, tzinfo=UTC)


def test_the_error_counter_counts_5xx_per_minute_and_forgets_old_minutes():
    c = ops.ErrorRateCounter()
    for status in (200, 404, 500, 502, 503):
        c.record(status, NOW)
    c.record(500, NOW + dt.timedelta(seconds=30))
    assert c.per_minute(NOW + dt.timedelta(seconds=59)) == 4
    c.record(500, NOW + dt.timedelta(minutes=1, seconds=5))
    assert c.per_minute(NOW + dt.timedelta(minutes=1, seconds=10)) == 2, \
        "a sliding minute: the three at NOW are 70 s old and gone; NOW+30 s and NOW+65 s remain"
    assert c.per_minute(NOW + dt.timedelta(minutes=1, seconds=31)) == 1
    assert c.per_minute(NOW + dt.timedelta(minutes=10)) == 0
    assert c.status(NOW + dt.timedelta(seconds=59), threshold=10) == {
        "measured": True, "window_s": 60, "errors_5xx_last_minute": 4, "threshold_per_min": 10, "over_threshold": False}
    assert c.status(NOW + dt.timedelta(seconds=59), threshold=4)["over_threshold"] is True


def test_the_error_rate_threshold_comes_from_the_environment_with_a_safe_default(monkeypatch):
    monkeypatch.delenv("IRA_CARE_ERROR_RATE_ALERT_PER_MIN", raising=False)
    assert ops.error_rate_threshold() == 10
    monkeypatch.setenv("IRA_CARE_ERROR_RATE_ALERT_PER_MIN", "3")
    assert ops.error_rate_threshold() == 3
    monkeypatch.setenv("IRA_CARE_ERROR_RATE_ALERT_PER_MIN", "nonsense")
    assert ops.error_rate_threshold() == 10, "a bad value is the default, never 'off'"
    monkeypatch.setenv("IRA_CARE_ERROR_RATE_ALERT_PER_MIN", "0")
    assert ops.error_rate_threshold() == 10, "zero would page on every pass"


def test_the_fleet_thresholds_come_from_the_environment_with_safe_defaults(monkeypatch):
    monkeypatch.delenv("IRA_CARE_FLEET_OFFLINE_THRESHOLD", raising=False)
    monkeypatch.delenv("IRA_CARE_FLEET_OFFLINE_WINDOW_MINUTES", raising=False)
    assert ops.fleet_offline_settings() == (3, 15)
    monkeypatch.setenv("IRA_CARE_FLEET_OFFLINE_THRESHOLD", "5")
    monkeypatch.setenv("IRA_CARE_FLEET_OFFLINE_WINDOW_MINUTES", "30")
    assert ops.fleet_offline_settings() == (5, 30)
    monkeypatch.setenv("IRA_CARE_FLEET_OFFLINE_THRESHOLD", "1")
    assert ops.fleet_offline_settings()[0] == 2, "one watch is not a fleet; the floor is two"


def test_the_placeholder_number_is_never_a_destination(monkeypatch):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    assert ops.ops_phone() is None
    monkeypatch.setenv("IRA_CARE_OPS_PHONE", "   ")
    assert ops.ops_phone() is None
    monkeypatch.setenv("IRA_CARE_OPS_PHONE", "+440000000000")
    assert ops.ops_phone() is None, "the old placeholder is not a phone"
    monkeypatch.setenv("IRA_CARE_OPS_PHONE", "+440000000001")
    assert ops.ops_phone() == "+440000000001"


def test_without_an_ops_phone_the_page_goes_to_the_on_call_provider_only_and_says_so(monkeypatch, caplog):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    ops.reset_alert_memory()
    sms, oncall = providers.LogOnlyProvider(), providers.LogOnlyOnCallProvider()
    report = {"jobs": {"care_monitoring": {"stale": True}, "care_checkins": {"stale": False}}, "monitoring_paused": True}
    out = asyncio.run(ops.maybe_alert(report, NOW, provider=sms, oncall=oncall, conn=None))
    assert out["sent"] is True and out["oncall"]["outcome"] == "logged"
    assert out["sms"] == {"outcome": "skipped", "detail": "no ops phone configured"}
    assert sms.log == [], "nothing was texted or dialled"
    assert len(oncall.log) == 1 and "care_monitoring" in oncall.log[0][2]
    assert any("no ops phone configured" in r.getMessage() for r in caplog.records)


def test_a_failing_pager_is_recorded_not_raised(monkeypatch):
    monkeypatch.delenv("IRA_CARE_OPS_PHONE", raising=False)
    ops.reset_alert_memory()

    class Broken:
        name, configured = "broken", True

        async def page(self, **_):
            raise RuntimeError("pager down")

    report = {"jobs": {"care_monitoring": {"stale": True}}, "monitoring_paused": True}
    out = asyncio.run(ops.maybe_alert(report, NOW, provider=providers.LogOnlyProvider(), oncall=Broken(), conn=None))
    assert out["sent"] is False and out["oncall"]["outcome"] == "failed" and "RuntimeError" in out["oncall"]["detail"]


def test_the_watchdog_is_a_default_worker_job_every_minute():
    assert "care_watchdog" in cs.CARE_JOBS and "care_watchdog" in cs.DEFAULT_JOBS
    assert cs.SCHEDULE["care_watchdog"][1] == {"trigger": "interval", "seconds": 60}
    assert "care_watchdog" in cs.enabled_jobs("")
