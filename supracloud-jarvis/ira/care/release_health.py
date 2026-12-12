"""Is a new watch-app version going quiet? (risk R2, docs/safety/RISK_AUDIT.md)

A bad update can break every watch at once, and a broken watch says nothing. The server cannot
roll a Play release back by itself (that is a Play Console action, docs/ops/RELEASE_AND_ROLLBACK.md),
but it can see the one thing that matters: watches that reported a new `app_version` and then
stopped reporting. This module turns the fleet into that view and raises one flag,
`new_version_silent_watches`, which is the signal to halt the staged rollout.

Where "first seen" comes from. No table records when a watch changed version, and this fix ships
no migration, so the first time a (watch, version) pair is seen by the status check is written to
`job_runs` as a `care_release_sighting` row (job, runner, finished_at and a detail of device id,
platform and version: no person, no name). `job_runs` is readable from any binding and writable by
the runtime roles, and the rows survive a restart, so the view does too. One row per watch and
version, ever; a fleet of a thousand watches on ten releases is ten thousand small rows.

Settings (environment, documented in docs/DEPLOY.md section 3):
  IRA_CARE_RELEASE_SILENT_THRESHOLD   more than this many watches silent soon after a new version
                                      raises the flag (default 2; at least 1)
  IRA_CARE_RELEASE_SILENT_WINDOW_S    "soon after": the watch's last report came within this many
                                      seconds of its first report of the version, or never came
                                      (default 7200, two hours; at least 60)

"Silent" is the fleet's own rule (care/operator.py): a paired watch whose last sync is older than
three expected report intervals, and at least half an hour. This module reads the fleet; nothing on
an alert path calls it.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
from typing import Optional

logger = logging.getLogger("ira.care.release_health")

SIGHTING_JOB = "care_release_sighting"
DEFAULT_SILENT_THRESHOLD = 2
DEFAULT_SILENT_WINDOW_S = 7200
NOT_SYNCED_INTERVALS = 3
NOT_SYNCED_MIN_S = 1800


def _int_env(name: str, default: int, minimum: int) -> int:
    raw = (os.getenv(name) or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value >= minimum else default


def silent_threshold() -> int:
    return _int_env("IRA_CARE_RELEASE_SILENT_THRESHOLD", DEFAULT_SILENT_THRESHOLD, 1)


def silent_window_s() -> int:
    return _int_env("IRA_CARE_RELEASE_SILENT_WINDOW_S", DEFAULT_SILENT_WINDOW_S, 60)


def not_synced_cutoff(now: dt.datetime, interval_s: Optional[int]) -> dt.datetime:
    """A paired watch whose last sync is before this is silent (the operator fleet's rule)."""
    return now - dt.timedelta(seconds=max(NOT_SYNCED_MIN_S, NOT_SYNCED_INTERVALS * int(interval_s or 300)))


async def workspace_watches(conn, now: dt.datetime) -> list[dict]:
    """The watches this connection may see (row-level security decides), in the shape `assess` reads."""
    rows = await conn.fetch(
        "SELECT id, platform, status, app_version, last_sync_at, expected_report_interval_s FROM care_devices")
    out = []
    for r in rows:
        synced = r["last_sync_at"]
        out.append({"device_id": str(r["id"]), "platform": r["platform"], "status": r["status"],
                    "app_version": r["app_version"] or "", "last_sync_at": synced,
                    "silent": r["status"] == "paired" and (synced is None or synced < not_synced_cutoff(now, r["expected_report_interval_s"]))})
    return out


async def first_seen(conn) -> dict[tuple[str, str], dt.datetime]:
    """(device id, app version) -> when the status check first saw the pair."""
    rows = await conn.fetch(
        "SELECT detail->>'device_id' AS device_id, detail->>'app_version' AS app_version, min(finished_at) AS first "
        "FROM job_runs WHERE job = $1 AND finished_at IS NOT NULL GROUP BY 1, 2", SIGHTING_JOB)
    return {(r["device_id"], r["app_version"]): r["first"] for r in rows if r["device_id"] and r["app_version"] is not None}


async def record_sightings(conn, watches: list[dict], seen: dict[tuple[str, str], dt.datetime], now: dt.datetime) -> int:
    """Write a sighting for every paired watch whose current version has none, and add it to `seen`."""
    new = 0
    for w in watches:
        if w.get("status") != "paired" or not w.get("app_version"):
            continue
        key = (str(w["device_id"]), w["app_version"])
        if key in seen:
            continue
        await conn.execute(
            "INSERT INTO job_runs (job, runner, status, finished_at, detail) VALUES ($1, $2, 'succeeded', $3, $4::jsonb)",
            SIGHTING_JOB, f"care:{os.getpid()}", now,
            json.dumps({"device_id": key[0], "app_version": key[1], "platform": w.get("platform") or ""}))
        seen[key] = now
        new += 1
    return new


def _as_datetime(value) -> Optional[dt.datetime]:
    if value is None or isinstance(value, dt.datetime):
        return value
    return dt.datetime.fromisoformat(str(value))


def assess(watches: list[dict], seen: dict[tuple[str, str], dt.datetime], now: dt.datetime, *,
           threshold: Optional[int] = None, window_s: Optional[int] = None) -> dict:
    """The release-health view of `watches` (paired only), newest version first.

    Each watch dict carries device_id, platform, app_version, status, last_sync_at (a datetime or
    an ISO string) and either `silent` or the fleet's `not_synced`. A watch "went silent after the
    update" when it is silent now and its last report (if any) came within `window_s` of the first
    sighting of its current version. The flag is raised when any one version has more than
    `threshold` such watches.
    """
    threshold = silent_threshold() if threshold is None else threshold
    window_s = silent_window_s() if window_s is None else window_s
    groups: dict[tuple[str, str], dict] = {}
    for w in watches:
        if w.get("status") != "paired":
            continue
        key = (w.get("platform") or "", w.get("app_version") or "")
        g = groups.setdefault(key, {"platform": key[0], "app_version": key[1], "watches": 0, "first_seen": None,
                                    "silent": 0, "silent_after_update": 0})
        g["watches"] += 1
        first = seen.get((str(w.get("device_id")), key[1]))
        if first is not None and (g["first_seen"] is None or first < g["first_seen"]):
            g["first_seen"] = first
        silent = bool(w.get("silent", w.get("not_synced", False)))
        if not silent:
            continue
        g["silent"] += 1
        last = _as_datetime(w.get("last_sync_at"))
        if first is None:
            continue   # never sighted by a status check: nothing to date the silence from
        if last is None or (last - first).total_seconds() <= window_s:
            g["silent_after_update"] += 1
    versions = sorted(groups.values(), key=lambda g: (g["first_seen"] or dt.datetime.min.replace(tzinfo=dt.timezone.utc), g["app_version"]), reverse=True)
    for g in versions:
        g["first_seen"] = g["first_seen"].isoformat() if g["first_seen"] else None
    return {"versions": versions,
            "new_version_silent_watches": any(g["silent_after_update"] > threshold for g in versions),
            "silent_threshold": threshold, "silent_window_s": window_s, "checked_at": now.isoformat()}


async def status(conn, now: dt.datetime) -> dict:
    """The view for the watches this connection may see, recording new sightings on the way."""
    watches = await workspace_watches(conn, now)
    seen = await first_seen(conn)
    await record_sightings(conn, watches, seen, now)
    return assess(watches, seen, now)


async def fleet_view(conn, watches: list[dict], now: dt.datetime) -> dict:
    """The view for the operator console's fleet rows (every organisation), on a connection that reads job_runs."""
    seen = await first_seen(conn)
    await record_sightings(conn, watches, seen, now)
    return assess(watches, seen, now)
