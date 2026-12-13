"""Is the monitoring itself alive?

Every care job records a heartbeat row in `job_runs` when it runs. If the
check-in or monitoring job has not completed a pass for `STALE_AFTER_S`
(5 minutes), monitoring is "paused": the dashboard shows a red banner, and an
operations alert goes out, at most once every `REPEAT_ALERT_S`.

Two things evaluate this (safety audit R44, D-154):

* `status()`, when the dashboard polls `/care/ops/status` (and `/health/jobs`
  without alerting). That depends on a browser being open.
* `watchdog_once()`, the `care_watchdog` job, every 60 s in the worker and, with
  `IRA_CARE_WATCHDOG_IN_API` (default on), in the API process too, so that the
  worker is watched by a process that is not the worker. It assesses the job
  heartbeats, delivery health in every workspace and the API's error rate, and
  pages when any is wrong, with no dashboard open.

Who is told. The page goes through the `OnCallProvider` interface
(care/providers.py; log-only until `IRA_CARE_ONCALL_WEBHOOK_URL` and
`IRA_CARE_ONCALL_SECRET` are set), and by text to `IRA_CARE_OPS_PHONE` when one
is set. **No number is invented**: with the phone unset the page goes to the
on-call provider alone and the record says "no ops phone configured". The old
placeholder `+440000000000` is treated as unset.

The repeat throttle is a row in `job_runs` (job `care_ops_alert`), not process
memory, so a restart does not page again inside `REPEAT_ALERT_S` and two
processes do not both page. Only when the database itself is unreachable is a
process-local time used, there being nowhere else to remember.

Settings (environment): `IRA_CARE_ERROR_RATE_ALERT_PER_MIN` (default 10): 5xx
responses in the last minute at or above this page; `IRA_CARE_FLEET_OFFLINE_THRESHOLD`
(default 3, floor 2) and `IRA_CARE_FLEET_OFFLINE_WINDOW_MINUTES` (default 15):
the workspace rule in care/escalation.py (R18) that reads them from here.

The model (safety audit R3, D-162). Every call to the conversation model is counted in this
process (care/model_usage.py); the report's `model_health` says whether the model is
answering, failing or down, and a model that is **down** (`IRA_CARE_MODEL_DOWN_ALERT_CALLS`
failures in a row, default 3, over at least `IRA_CARE_MODEL_DOWN_ALERT_MINUTES`, default 15)
pages like the other reasons. The conversation itself needs no page to stay safe: every
model path already falls back to a template, a rule or a fixed line.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
from collections import deque
from typing import Optional

from . import providers, release_health

logger = logging.getLogger("ira.care.ops")

WATCHED_JOBS = ("care_checkins", "care_monitoring")
STALE_AFTER_S = 300
REPEAT_ALERT_S = 900
#: The job_runs row that records each operations page; the throttle reads the latest.
OPS_ALERT_JOB = "care_ops_alert"
WATCHDOG_JOB = "care_watchdog"
#: Never a destination (R44): the number the ops alert used to fall back to.
PLACEHOLDER_PHONE = "+440000000000"
DEFAULT_ERROR_RATE_ALERT_PER_MIN = 10
DEFAULT_FLEET_OFFLINE_THRESHOLD = 3
DEFAULT_FLEET_OFFLINE_WINDOW_MINUTES = 15

#: Pages recorded before this moment are ignored by the throttle (the tests' "forget").
_ignore_alerts_before: Optional[dt.datetime] = None
#: The database-unreachable fallback only: when this process last paged without a record.
_last_unrecorded_page_at: Optional[dt.datetime] = None


# ── Settings ────────────────────────────────────────────────────────────────

def _int_env(name: str, default: int, floor: int = 1) -> int:
    raw = (os.getenv(name) or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(value, floor) if value >= 1 else default


def error_rate_threshold() -> int:
    """`IRA_CARE_ERROR_RATE_ALERT_PER_MIN`: 5xx responses per minute that page (default 10).
    A missing, bad or zero value is the default: there is no "off"."""
    return _int_env("IRA_CARE_ERROR_RATE_ALERT_PER_MIN", DEFAULT_ERROR_RATE_ALERT_PER_MIN)


def fleet_offline_settings() -> tuple[int, int]:
    """(`IRA_CARE_FLEET_OFFLINE_THRESHOLD`, `IRA_CARE_FLEET_OFFLINE_WINDOW_MINUTES`): how many
    watches in one workspace going silent within how many minutes is a fleet event (R18).
    Defaults 3 and 15; the threshold's floor is 2, one watch being that person's own alert."""
    return (_int_env("IRA_CARE_FLEET_OFFLINE_THRESHOLD", DEFAULT_FLEET_OFFLINE_THRESHOLD, floor=2),
            _int_env("IRA_CARE_FLEET_OFFLINE_WINDOW_MINUTES", DEFAULT_FLEET_OFFLINE_WINDOW_MINUTES))


def ops_phone() -> Optional[str]:
    """`IRA_CARE_OPS_PHONE`, or None when unset, blank or the old placeholder."""
    raw = (os.getenv("IRA_CARE_OPS_PHONE") or "").strip()
    if not raw or raw == PLACEHOLDER_PHONE:
        return None
    return raw


# ── Error rate (the API process counts its own 5xx responses) ──────────────────

class ErrorRateCounter:
    """5xx responses per minute, in this process. `care/server.py`'s middleware records
    every response (and every exception that escapes a route); `status()` reports it."""
    WINDOW_S = 60

    def __init__(self) -> None:
        self._stamps: deque[dt.datetime] = deque()

    def record(self, status_code: int, now: Optional[dt.datetime] = None) -> None:
        if status_code < 500:
            return
        now = now or dt.datetime.now(dt.timezone.utc)
        self._stamps.append(now)
        self._trim(now)

    def _trim(self, now: dt.datetime) -> None:
        horizon = now - dt.timedelta(seconds=self.WINDOW_S * 2)
        while self._stamps and self._stamps[0] < horizon:
            self._stamps.popleft()

    def per_minute(self, now: Optional[dt.datetime] = None) -> int:
        now = now or dt.datetime.now(dt.timezone.utc)
        since = now - dt.timedelta(seconds=self.WINDOW_S)
        return sum(1 for t in self._stamps if since < t <= now)

    def status(self, now: Optional[dt.datetime] = None, threshold: Optional[int] = None) -> dict:
        threshold = threshold or error_rate_threshold()
        count = self.per_minute(now)
        return {"measured": True, "window_s": self.WINDOW_S, "errors_5xx_last_minute": count,
                "threshold_per_min": threshold, "over_threshold": count >= threshold}


#: The API process's counter (care/server.py). The worker has none: it serves no requests.
error_counter = ErrorRateCounter()
NOT_MEASURED = {"measured": False, "why": "This process serves no requests; the API process counts its own."}


# ── Heartbeats ───────────────────────────────────────────────────────────────

async def heartbeat(conn, job: str, outcome: Optional[dict] = None) -> None:
    """One finished pass of `job`, recorded in `job_runs` (SELECT/INSERT/UPDATE
    are granted to the runtime roles; the policies admit every row)."""
    await conn.execute(
        "INSERT INTO job_runs (job, runner, status, finished_at, detail) VALUES ($1, $2, 'succeeded', NOW(), $3::jsonb)",
        job, f"care:{os.getpid()}", json.dumps(outcome or {}, default=str))


async def last_runs(conn) -> dict[str, Optional[dt.datetime]]:
    rows = await conn.fetch(
        "SELECT job, max(finished_at) AS last FROM job_runs WHERE job = ANY($1::text[]) AND finished_at IS NOT NULL GROUP BY job",
        list(WATCHED_JOBS))
    out: dict[str, Optional[dt.datetime]] = {j: None for j in WATCHED_JOBS}
    for r in rows:
        out[r["job"]] = r["last"]
    return out


def assess(last: dict[str, Optional[dt.datetime]], now: dt.datetime, stale_after_s: int = STALE_AFTER_S) -> dict:
    jobs = {}
    paused = False
    for job in WATCHED_JOBS:
        at = last.get(job)
        age = None if at is None else int((now - at).total_seconds())
        stale = at is None or age > stale_after_s
        paused = paused or stale
        jobs[job] = {"last_run_at": at.isoformat() if at else None, "age_s": age, "stale": stale}
    return {"monitoring_paused": paused, "stale_after_s": stale_after_s, "jobs": jobs, "checked_at": now.isoformat()}


def needs_alert(report: dict) -> list[str]:
    """Why the operations contact should hear: each reason in plain words, or none."""
    reasons = []
    if report.get("monitoring_paused"):
        stale = [j for j, v in report.get("jobs", {}).items() if v.get("stale")]
        reasons.append(f"monitoring paused: {', '.join(stale) or 'no heartbeat'} have not run for over {STALE_AFTER_S // 60} minutes")
    d = report.get("delivery") or {}
    if d.get("delivery_problem"):
        reasons.append(f"alert messages are not getting out ({int(d.get('queued_overdue', 0))} waiting too long, "
                       f"{int(d.get('failed_recent', 0))} failed in the last hour)")
    e = report.get("error_rates") or {}
    if e.get("measured") and e.get("over_threshold"):
        reasons.append(f"{e['errors_5xx_last_minute']} server errors in the last minute (threshold {e['threshold_per_min']})")
    m = report.get("model_health") or {}
    if m.get("down"):
        reasons.append(f"the conversation model is down: {m.get('consecutive_failures', 0)} calls in a row have failed "
                       f"since {m.get('failing_since') or 'the first call'}; questions and replies are coming from templates")
    c = report.get("access_log_chain") or {}
    if c.get("ok") is False:
        reasons.append(f"the access log's hash chain does not verify in {len(c.get('failed') or [])} workspace(s): "
                       "a record of who looked at what may have been changed (R39)")
    return reasons


async def status(conn, now: Optional[dt.datetime] = None, *, provider: Optional[providers.MessageProvider] = None,
                 alert: bool = True, oncall: Optional[providers.OnCallProvider] = None) -> dict:
    """The dashboard's view: jobs, delivery in the caller's workspace, this process's error rate.
    With `alert`, pages (throttled in the database) when any of them is wrong."""
    now = now or dt.datetime.now(dt.timezone.utc)
    report = assess(await last_runs(conn), now)
    report["delivery"] = await delivery_health(conn, now)
    report["error_rates"] = error_counter.status(now)
    report["model_health"] = model_health(now)
    report["access_log_chain"] = await access_log_chain_status(conn)
    if alert and needs_alert(report):
        report["ops_alert"] = await maybe_alert(report, now, provider=provider, oncall=oncall, conn=conn)
    report["model"] = model_name()
    # Safety audit R2 (D-165): watches that went silent soon after reporting a new app version,
    # with the flag that halts a rollout. A view; it never takes the status page down.
    try:
        report["release_health"] = await release_health.status(conn, now)
    except Exception as exc:  # noqa: BLE001 - the view must never take the status page down
        logger.exception("care ops: release health could not be read")
        report["release_health"] = {"versions": [], "new_version_silent_watches": False, "error": type(exc).__name__,
                                    "checked_at": now.isoformat()}
    return report


DELIVERY_OVERDUE_S = 300
DELIVERY_FAILED_WINDOW_S = 3600


async def access_log_chain_status(conn) -> dict:
    """The last answer of the daily chain verification (care/audit.py::verify_all_once, D-159):
    `ok` True, False, or None when it has not run yet; the summary it recorded."""
    from .audit import VERIFY_JOB
    row = await conn.fetchrow(
        "SELECT finished_at, detail FROM job_runs WHERE job = $1 AND finished_at IS NOT NULL "
        "ORDER BY finished_at DESC LIMIT 1", VERIFY_JOB)
    if row is None:
        return {"ok": None, "verified_at": None, "note": "the access log chain has not been verified yet"}
    detail = row["detail"] if isinstance(row["detail"], dict) else json.loads(row["detail"] or "{}")
    return {"ok": bool(detail.get("ok")), "verified_at": row["finished_at"].isoformat(),
            "chains": detail.get("chains", 0), "checked": detail.get("checked", 0),
            "before_chain": detail.get("before_chain", 0), "failed": detail.get("failed", [])}


async def delivery_health(conn, now: dt.datetime) -> dict:
    """Are alert messages getting out, in the caller's workspace (RLS scopes both counts)?

    `queued_overdue`: messages still waiting to be sent more than five minutes after they were
    queued. `failed_recent`: messages whose furthest reported state, among those with news in the last
    hour, is failed or undelivered.
    Either one means nobody can say "all well" with confidence: a family may not have been told.
    """
    overdue = await conn.fetchval(
        "SELECT count(*) FROM care_alert_dispatch WHERE finished_at IS NULL AND created_at < $1",
        now - dt.timedelta(seconds=DELIVERY_OVERDUE_S))
    # A message's state is its furthest event (113): a failure later followed by "delivered" is not one.
    failed = await conn.fetchval(
        """
        SELECT count(*) FROM (
            SELECT DISTINCT ON (attempt_id) attempt_id, outcome
              FROM care_alert_attempt_events
             WHERE attempt_id IN (SELECT attempt_id FROM care_alert_attempt_events WHERE recorded_at > $1)
             ORDER BY attempt_id, status_rank DESC, recorded_at DESC
        ) latest WHERE outcome IN ('failed', 'undelivered')
        """, now - dt.timedelta(seconds=DELIVERY_FAILED_WINDOW_S))
    return {"queued_overdue": int(overdue or 0), "failed_recent": int(failed or 0),
            "delivery_problem": bool(overdue) or bool(failed)}


def model_name() -> str:
    """Which conversation model is configured: the Ollama chain's name, "fake" or "off"."""
    from . import conversation
    m = conversation.configured_model()
    return m.name if m is not None else "off"


def model_health(now: dt.datetime) -> dict:
    """How the conversation model has been answering this process (care/model_usage.py, R3)."""
    from . import model_usage
    return model_usage.assess_health(now)


# ── The page, and its throttle in the database ─────────────────────────────────

async def last_ops_alert_at(conn, now: dt.datetime) -> Optional[dt.datetime]:
    """When the last page that got out was recorded (a `care_ops_alert` row that succeeded)."""
    fence = _ignore_alerts_before or dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
    return await conn.fetchval(
        "SELECT max(finished_at) FROM job_runs WHERE job = $1 AND status = 'succeeded' AND started_at >= $2",
        OPS_ALERT_JOB, fence)


async def record_ops_alert(conn, now: dt.datetime, *, sent: bool, detail: dict) -> None:
    """Every attempt is on the record: a page that got out throttles the next; one that did
    not is retried next pass. The detail names jobs, counts and outcomes, never a person."""
    await conn.execute(
        "INSERT INTO job_runs (job, runner, status, finished_at, detail) VALUES ($1, $2, $3, $4, $5::jsonb)",
        OPS_ALERT_JOB, f"care:{os.getpid()}", "succeeded" if sent else "failed", now, json.dumps(detail, default=str))


async def maybe_alert(report: dict, now: dt.datetime, *, provider: Optional[providers.MessageProvider] = None,
                      oncall: Optional[providers.OnCallProvider] = None, conn=None) -> dict:
    """Tell whoever is on call, at most once per REPEAT_ALERT_S.

    `conn`: where the throttle lives (any connection; `job_runs` admits every row). None
    means the database is unreachable and the process-local fallback is used."""
    global _last_unrecorded_page_at
    if conn is not None:
        last = await last_ops_alert_at(conn, now)
    else:
        last = _last_unrecorded_page_at
    if last is not None and 0 <= (now - last).total_seconds() < REPEAT_ALERT_S:
        return {"sent": False, "reason": "already alerted recently", "last_alert_at": last.isoformat()}
    reasons = needs_alert(report) or ["operations check asked for an alert"]
    text = "IRA CARE " + "; ".join(reasons) + "."
    detail = {"reasons": reasons, "jobs": report.get("jobs"), "delivery": report.get("delivery"),
              "error_rates": report.get("error_rates")}
    oncall = oncall or providers.oncall_from_env()
    try:
        paged = await oncall.page(summary=text, detail=detail, dedupe_key="ira-care-ops")
    except Exception as exc:  # noqa: BLE001 - a failing pager is recorded, never raised
        paged = providers.Delivery("failed", f"on-call provider error: {type(exc).__name__}")
    phone = ops_phone()
    if phone is None:
        texted = providers.Delivery("skipped", "no ops phone configured")
        logger.warning("care ops: no ops phone configured; the on-call provider alone was told (%s)", paged.outcome)
    else:
        provider = provider or providers.provider_from_env()
        try:
            texted = await provider.send_sms(phone, text)
        except providers.EmergencyNumberRefused as exc:
            texted = providers.Delivery("skipped", str(exc)[:200])
        except Exception as exc:  # noqa: BLE001
            texted = providers.Delivery("failed", f"provider error: {type(exc).__name__}")
    got_out = ("sent", "logged", "accepted")
    sent = paged.outcome in got_out or texted.outcome in got_out
    out = {"sent": sent, "text": text, "reasons": reasons,
           "oncall": {"provider": getattr(oncall, "name", "?"), "outcome": paged.outcome, "detail": paged.detail},
           "sms": {"outcome": texted.outcome, "detail": texted.detail}}
    detail.update({"oncall": out["oncall"], "sms": out["sms"], "sent": sent})
    if conn is not None:
        try:
            await record_ops_alert(conn, now, sent=sent, detail=detail)
        except Exception as exc:  # noqa: BLE001 - the page went out; the record is the lesser loss
            logger.error("care ops: page not recorded (%s)", type(exc).__name__)
            _last_unrecorded_page_at = now
    elif sent:
        _last_unrecorded_page_at = now
    logger.error("care ops: %s (on call: %s; text: %s)", text, paged.outcome, texted.outcome)
    return out


def reset_alert_memory() -> None:
    """Forget every page recorded so far (tests): the throttle ignores rows older than now."""
    global _ignore_alerts_before, _last_unrecorded_page_at
    _ignore_alerts_before = dt.datetime.now(dt.timezone.utc)
    _last_unrecorded_page_at = None


# ── The watchdog (the `care_watchdog` job) ─────────────────────────────────────

async def watchdog_once(now: Optional[dt.datetime] = None, *, provider: Optional[providers.MessageProvider] = None,
                        oncall: Optional[providers.OnCallProvider] = None,
                        error_counter: Optional[ErrorRateCounter] = None) -> dict:
    """One pass: job heartbeats, delivery health in every workspace, this process's error
    rate (when it has one); a page when any is wrong; a heartbeat of its own."""
    from utils.db import get_pool
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        pool = get_pool()
        async with pool.acquire() as conn:
            report = assess(await last_runs(conn), now)
    except Exception as exc:  # noqa: BLE001 - the database is unreachable: that IS the alert
        logger.error("care watchdog: database unreachable (%s)", type(exc).__name__)
        report = {"monitoring_paused": True, "stale_after_s": STALE_AFTER_S, "checked_at": now.isoformat(),
                  "jobs": {j: {"last_run_at": None, "age_s": None, "stale": True} for j in WATCHED_JOBS},
                  "database": f"unreachable: {type(exc).__name__}", "delivery": {}}
        report["error_rates"] = error_counter.status(now) if error_counter else NOT_MEASURED
        report["model_health"] = model_health(now)
        report["ops_alert"] = await maybe_alert(report, now, provider=provider, oncall=oncall, conn=None)
        return report
    report["delivery"] = await _delivery_everywhere(now)
    report["error_rates"] = error_counter.status(now) if error_counter else NOT_MEASURED
    report["model_health"] = model_health(now)
    report["reasons"] = needs_alert(report)
    async with pool.acquire() as conn:
        if report["reasons"]:
            report["ops_alert"] = await maybe_alert(report, now, provider=provider, oncall=oncall, conn=conn)
        try:
            await heartbeat(conn, WATCHDOG_JOB, {"reasons": report["reasons"], "paged": bool(report.get("ops_alert", {}).get("sent"))})
        except Exception as exc:  # noqa: BLE001
            logger.warning("care watchdog: heartbeat not recorded (%s)", type(exc).__name__)
    return report


async def _delivery_everywhere(now: dt.datetime) -> dict:
    """Delivery health summed over every active workspace (RLS scopes each count, so each
    workspace is read under its own binding, the way the monitoring pass does)."""
    from core.identity.db_context import scheduler_connection, workspace_connection
    from utils.db import get_pool

    from .checkin_cycle import job_principal
    total = {"queued_overdue": 0, "failed_recent": 0, "workspaces": 0, "errors": 0}
    async with get_pool().acquire() as conn:
        tenant_ids = [r["id"] for r in await conn.fetch("SELECT id FROM tenants WHERE status = 'active' ORDER BY id")]
    for tenant_id in tenant_ids:
        try:
            async with scheduler_connection(tenant_id) as conn:
                workspaces = [r["id"] for r in await conn.fetch(
                    "SELECT id FROM workspaces WHERE tenant_id = $1 AND status = 'active'", tenant_id)]
        except Exception:  # noqa: BLE001
            logger.exception("care watchdog: could not list workspaces")
            total["errors"] += 1
            continue
        for ws in workspaces:
            try:
                async with workspace_connection(job_principal(tenant_id, ws)) as conn:
                    d = await delivery_health(conn, now)
            except Exception:  # noqa: BLE001
                logger.exception("care watchdog: delivery health failed for a workspace")
                total["errors"] += 1
                continue
            total["queued_overdue"] += d["queued_overdue"]
            total["failed_recent"] += d["failed_recent"]
            total["workspaces"] += 1
    total["delivery_problem"] = bool(total["queued_overdue"] or total["failed_recent"])
    return total
