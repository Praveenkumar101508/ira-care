"""Is the monitoring itself alive?

Every care job records a heartbeat row in `job_runs` when it runs. If the
check-in or monitoring job has not completed a pass for `STALE_AFTER_S`
(5 minutes), monitoring is "paused": the dashboard shows a red banner, and an
operations alert goes out through the provider interface (log-only until an
operations contact and provider keys are configured), at most once every
`REPEAT_ALERT_S`.

The check runs in the API process (the dashboard polls `/care/ops/status`), so
it does not depend on the worker that it is watching.

The same report carries two more views (safety audit, risks R2 and R3): `release_health`
(care/release_health.py: watches that went silent soon after reporting a new app version, with
the flag that halts a rollout) and `model` (care/model_health.py: whether the conversation
model's server answers, and for how long it has not). When the model server has not answered
for `IRA_CARE_MODEL_DOWN_ALERT_S` (default 600 s), the operations contact is told through the
same provider path as the "monitoring paused" notice, at most once every `REPEAT_ALERT_S`. It is
a notice to the operations contact, not a care alert: no row in the care tables, no kind.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
from typing import Optional

from . import model_health, providers, release_health

logger = logging.getLogger("ira.care.ops")

WATCHED_JOBS = ("care_checkins", "care_monitoring")
STALE_AFTER_S = 300
REPEAT_ALERT_S = 900

_last_alert_at: dict[str, dt.datetime] = {}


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


async def status(conn, now: Optional[dt.datetime] = None, *, provider: Optional[providers.MessageProvider] = None,
                 alert: bool = True) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    report = assess(await last_runs(conn), now)
    report["delivery"] = await delivery_health(conn, now)
    if report["monitoring_paused"] and alert:
        report["ops_alert"] = await maybe_alert(report, now, provider=provider)
    try:
        report["release_health"] = await release_health.status(conn, now)
    except Exception as exc:  # noqa: BLE001 - the view must never take the status page down
        logger.exception("care ops: release health could not be read")
        report["release_health"] = {"versions": [], "new_version_silent_watches": False, "error": type(exc).__name__,
                                    "checked_at": now.isoformat()}
    report["model"] = await model_status(now, provider=provider, alert=alert)
    return report


async def model_status(now: dt.datetime, *, provider: Optional[providers.MessageProvider] = None, alert: bool = True) -> dict:
    """The model probe, and the notice to the operations contact once it has been down long enough."""
    report = await model_health.probe(now)
    if alert and model_health.alert_due(report):
        report["ops_alert"] = await maybe_model_alert(report, now, provider=provider)
    return report


DELIVERY_OVERDUE_S = 300
DELIVERY_FAILED_WINDOW_S = 3600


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


async def maybe_alert(report: dict, now: dt.datetime, *, provider: Optional[providers.MessageProvider] = None) -> Optional[dict]:
    """Tell the operations contact, at most once per REPEAT_ALERT_S."""
    last = _last_alert_at.get("ops")
    if last is not None and (now - last).total_seconds() < REPEAT_ALERT_S:
        return {"sent": False, "reason": "already alerted recently"}
    provider = provider or providers.provider_from_env()
    to = (os.getenv("IRA_CARE_OPS_PHONE") or "").strip() or "+440000000000"
    stale = [j for j, v in report["jobs"].items() if v["stale"]]
    text = f"IRA CARE monitoring paused: {', '.join(stale)} have not run for over {STALE_AFTER_S // 60} minutes."
    try:
        delivery = await provider.send_sms(to, text)
    except providers.EmergencyNumberRefused as exc:
        delivery = providers.Delivery("skipped", str(exc)[:200])
    _last_alert_at["ops"] = now
    logger.error("care ops: %s (%s)", text, delivery.outcome)
    return {"sent": delivery.outcome in ("sent", "logged"), "outcome": delivery.outcome, "text": text}


async def maybe_model_alert(model: dict, now: dt.datetime, *, provider: Optional[providers.MessageProvider] = None) -> dict:
    """Tell the operations contact that the model server is not answering, at most once per
    REPEAT_ALERT_S, on its own clock (a monitoring notice does not silence it, nor it one). The
    same log-only-until-configured provider as `maybe_alert`; no care alert is opened."""
    last = _last_alert_at.get("model")
    if last is not None and (now - last).total_seconds() < REPEAT_ALERT_S:
        return {"sent": False, "kind": "model_unreachable", "reason": "already alerted recently"}
    provider = provider or providers.provider_from_env()
    to = (os.getenv("IRA_CARE_OPS_PHONE") or "").strip() or "+440000000000"
    minutes = max(1, int(model.get("down_for_s") or 0) // 60)
    text = (f"IRA CARE: the conversation model server ({model.get('name') or 'unknown'}) has not answered for "
            f"{minutes} minutes. Check-ins use the set questions meanwhile; alerts are unaffected.")
    try:
        delivery = await provider.send_sms(to, text)
    except providers.EmergencyNumberRefused as exc:
        delivery = providers.Delivery("skipped", str(exc)[:200])
    _last_alert_at["model"] = now
    logger.error("care ops: %s (%s)", text, delivery.outcome)
    return {"sent": delivery.outcome in ("sent", "logged"), "kind": "model_unreachable", "outcome": delivery.outcome, "text": text}


def reset_alert_memory() -> None:
    _last_alert_at.clear()
