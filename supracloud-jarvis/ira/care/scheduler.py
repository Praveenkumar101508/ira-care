"""The IRA CARE job scheduler: the care jobs and nothing else (round 13).

The care worker (`care/worker.py`) and the API with `IRA_CARE_JOBS_IN_API=true` used to build the
inherited assistant's scheduler (`worker/scheduler.py`). Its module imports briefings, security and
business scans, calendar sync, an architect agent and memory retention, so the care image carried and
could import all of them although it never ran one. This builds only what IRA CARE runs.

Which jobs run is still `IRA_WORKER_JOBS` (the compose file and existing deployments set it). Unset:
the five care jobs (the four of round 13 and the watchdog, D-154). A job this module does not know, an inherited one included, is refused rather
than ignored, so a deployment that names one learns at start-up that it does not run here.

The liveness tick writes `WORKER_HEARTBEAT_FILE` every 60 s whatever the jobs, as before, so the
container health check is unchanged.
"""
from __future__ import annotations

import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("ira.care.scheduler")

WORKER_HEARTBEAT_FILE = os.getenv("WORKER_HEARTBEAT_FILE", str(Path(tempfile.gettempdir()) / "ira_worker_tick"))
LIVENESS_JOB_ID = "worker_liveness"

#: Every job this scheduler can run, by id (the same ids `worker/jobs.py` gave them).
CARE_JOBS: frozenset[str] = frozenset({
    "care_checkins",            # the check-in cycle, every minute (care/checkin_cycle.py)
    "care_monitoring",          # the rules and the SOS chain, every minute (care/escalation.py)
    "care_reports",             # daily and weekly reports, hourly at :05 (care/reports.py)
    "care_retention",           # retention purge, daily 03:20 UTC (care/retention.py)
    "care_model_warm",          # keeps the conversation model loaded, every 10 min (care/conversation.py)
    "care_watchdog",            # is the monitoring itself alive? pages on call, every minute (care/ops.py)
    "care_access_log_verify",   # the access log's hash chain still verifies, daily 04:10 UTC (care/audit.py, D-159)
    "token_version_retention",  # erased accounts' logout counters, after 7 days (migration 096)
})
DEFAULT_JOBS: frozenset[str] = frozenset({"care_checkins", "care_monitoring", "care_reports", "care_retention",
                                          "care_watchdog", "care_access_log_verify"})


def enabled_jobs(value: str | None = None) -> frozenset[str]:
    """The jobs `IRA_WORKER_JOBS` (or `value`) names. Unset or empty: DEFAULT_JOBS; `none`: nothing;
    `all`: every care job. An unknown id is refused."""
    raw = (os.getenv("IRA_WORKER_JOBS") if value is None else value) or ""
    raw = raw.strip().lower()
    if not raw:
        return DEFAULT_JOBS
    if raw == "none":
        return frozenset()
    if raw == "all":
        return CARE_JOBS
    names = frozenset(n.strip() for n in raw.split(",") if n.strip())
    if not names:
        raise ValueError(f"IRA_WORKER_JOBS={raw!r} names no job; leave it empty for the default, or use none / all")
    unknown = names - CARE_JOBS
    if unknown:
        raise ValueError(f"IRA_WORKER_JOBS names job(s) the care service does not run: {sorted(unknown)}; "
                         f"it runs {sorted(CARE_JOBS)}, or none / all")
    return names


async def _guarded(name: str, run) -> None:
    """One pass of a job. A failing pass is logged and the next one still runs."""
    try:
        outcome = await run()
        logger.debug("%s: %s", name, outcome)
    except Exception as e:  # noqa: BLE001
        logger.error("%s failed: %s", name, type(e).__name__, exc_info=True)


async def _care_checkins() -> None:
    from care.checkin_cycle import run_cycle_once
    await _guarded("care check-ins", run_cycle_once)


async def _care_monitoring() -> None:
    from care.escalation import run_once
    await _guarded("care monitoring", run_once)


async def _care_reports() -> None:
    from care.reports import run_once
    await _guarded("care reports", run_once)


async def _care_retention() -> None:
    from care.retention import run_once
    await _guarded("care retention", run_once)


async def _care_access_log_verify() -> None:
    from care.audit import verify_all_once
    await _guarded("care access log verify", verify_all_once)


async def _care_watchdog() -> None:
    from care.ops import watchdog_once
    await _guarded("care watchdog", watchdog_once)


async def _care_model_warm() -> None:
    from care.conversation import warm_configured_model
    await _guarded("care model warm-up", warm_configured_model)


async def _token_version_retention() -> None:
    from core.identity.token_versions import purge_erased
    await _guarded("token-version retention", purge_erased)


async def _liveness_tick() -> None:
    try:
        with open(WORKER_HEARTBEAT_FILE, "w") as hb:
            hb.write(datetime.now(timezone.utc).isoformat())
    except Exception as e:  # noqa: BLE001
        logger.error("heartbeat write failed (%s): %s", WORKER_HEARTBEAT_FILE, type(e).__name__)


#: id -> (function, trigger keyword arguments). The triggers are the ones `worker/scheduler.py` used.
SCHEDULE = {
    "care_checkins": (_care_checkins, {"trigger": "interval", "seconds": 60}),
    "care_monitoring": (_care_monitoring, {"trigger": "interval", "seconds": 60}),
    "care_model_warm": (_care_model_warm, {"trigger": "interval", "seconds": 600}),
    "care_watchdog": (_care_watchdog, {"trigger": "interval", "seconds": 60}),
    "care_reports": (_care_reports, {"trigger": "cron", "minute": 5}),
    "care_retention": (_care_retention, {"trigger": "cron", "hour": 3, "minute": 20}),
    "care_access_log_verify": (_care_access_log_verify, {"trigger": "cron", "hour": 4, "minute": 10}),
    "token_version_retention": (_token_version_retention, {"trigger": "cron", "hour": 3, "minute": 15}),
}


def build_scheduler(jobs: frozenset[str] | None = None):
    """An AsyncIOScheduler with the liveness tick and the named care jobs (default: `enabled_jobs()`)."""
    from apscheduler.executors.asyncio import AsyncIOExecutor
    from apscheduler.jobstores.memory import MemoryJobStore
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

    jobs = enabled_jobs() if jobs is None else jobs
    unknown = jobs - CARE_JOBS
    if unknown:
        raise ValueError(f"not care jobs: {sorted(unknown)}")
    scheduler = AsyncIOScheduler(
        jobstores={"default": MemoryJobStore()}, executors={"default": AsyncIOExecutor()},
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 120}, timezone="UTC")
    scheduler.add_job(_liveness_tick, trigger="interval", seconds=60, id=LIVENESS_JOB_ID,
                      name="IRA CARE liveness tick", replace_existing=True, next_run_time=datetime.now(timezone.utc))
    for job_id in sorted(jobs):
        func, trigger = SCHEDULE[job_id]
        scheduler.add_job(func, id=job_id, name=f"IRA CARE {job_id}", replace_existing=True, **trigger)
    logger.info("care jobs on: %s", ", ".join(sorted(jobs)) or "none")
    return scheduler
