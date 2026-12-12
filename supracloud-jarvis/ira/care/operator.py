"""The operator console: what SupraCloud's staff see across every organisation (Task 2, D-137).

Who: an account with a live deployment-administrator grant (care/deviceadmin.py, migration 122), the
same grant as the Deployment page. Nothing else: no care role, no tenant role, no owner flag. The
grant is read on every call.

How the reads cross organisations without weakening row-level security: the registry (`tenants`)
is listed once, then ONE care team (workspace) is bound at a time with the binding deviceadmin
uses to name a watch (`target_principal` → `workspace_connection`), aggregate queries run on that
connection, and the numbers are put together here. No connection holds two organisations' rows;
nothing bypasses a policy; the path is read-only.

What comes back: counts, states and timestamps. Never a person's name, a reading, a check-in, a
transcript, an alert's details or a watch's person. The organisation's and its care teams' names
are the only names.

Every call writes one row to `operator_access_log` (migration 124): who looked, at which page,
with which reason (a support lookup needs one), covering which organisations, and counts.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import time
import uuid
from typing import Any, Optional

from core.identity.db_context import MissingWorkspaceContext, tenant_connection, workspace_connection
from core.identity.principal import Principal

from . import deviceadmin, model_usage, ops, providers, release_health

logger = logging.getLogger("ira.care.operator")

PAGES = ("organisations", "fleet", "health", "updates", "support", "audit")
#: A paired watch that has not synced for longer than this many of its own report intervals, or
#: thirty minutes, whichever is longer, is "not synced" on the fleet page.
NOT_SYNCED_INTERVALS = 3
NOT_SYNCED_MIN_S = 1800
#: Open help (SOS) alerts are grouped by how long they have been open.
SOS_AGE_BUCKETS_S = ((300, "under 5 minutes"), (1800, "5 to 30 minutes"), (None, "over 30 minutes"))
AUDIT_LIMIT = 200
#: Suspected falls per watch are counted over this many days (safety audit R22, D-155).
FALLS_DAYS = 30
#: Counts only: how many suspected falls a watch raised, how many a carer closed as a false alarm
#: (outcome or acknowledgement), how many the person answered OK on the wrist. The follow-up
#: question after a fall is not a detection. No person, no details, no times.
_FALLS_PER_WATCH_SQL = """
    SELECT a.details->>'device_id' AS device_id, count(*) AS detected,
           count(*) FILTER (WHERE a.outcome = 'false_alarm' OR EXISTS (
               SELECT 1 FROM care_acknowledgements k WHERE k.alert_id = a.id AND k.kind = 'false_alarm')) AS false_alarms,
           count(*) FILTER (WHERE a.details->>'outcome' = 'answered_ok') AS answered_ok
      FROM care_alerts a
     WHERE a.kind = 'suspected_fall' AND a.opened_at >= $1 AND COALESCE(a.details->>'source', '') <> 'fall_follow_up'
       AND a.details->>'device_id' IS NOT NULL
     GROUP BY 1
"""


# ── the grant ───────────────────────────────────────────────────────────────────

async def require_operator(principal: Principal) -> uuid.UUID:
    """The caller's account id when it holds a live deployment-administrator grant; else
    deviceadmin.NotDeploymentAdmin (the route turns it into the same 403 as the Deployment page)."""
    return await deviceadmin.require_deployment_admin(principal)


# ── the audit row ───────────────────────────────────────────────────────────────

def query_hash(text: str) -> str:
    """sha256 of the lookup text, lower-cased and trimmed: the audit keeps this, never the text."""
    return hashlib.sha256(text.strip().lower().encode("utf-8")).hexdigest()


async def record(principal: Principal, *, page: str, action: str = "view", reason: str = "",
                 query: Optional[str] = None, tenant_ids: list[uuid.UUID] | None = None,
                 detail: Optional[dict] = None) -> uuid.UUID:
    if page not in PAGES:
        raise ValueError(f"unknown operator page {page!r}")
    async with tenant_connection(principal) as conn:
        return await conn.fetchval(
            """
            INSERT INTO operator_access_log (operator_user_id, page, action, reason, query_hash, tenant_ids, detail)
            VALUES ($1, $2, $3, $4, $5, $6::uuid[], $7::jsonb) RETURNING id
            """,
            principal.user_id, page, action, reason[:300], query_hash(query) if query is not None else None,
            list(tenant_ids or []), json.dumps(detail or {}))


async def audit(principal: Principal, limit: int = AUDIT_LIMIT) -> list[dict]:
    async with tenant_connection(principal) as conn:
        rows = await conn.fetch(
            "SELECT l.id, l.operator_user_id, u.email AS operator_email, l.page, l.action, l.reason, "
            "l.query_hash IS NOT NULL AS with_query, cardinality(l.tenant_ids) AS organisations, l.detail, l.at "
            "FROM operator_access_log l LEFT JOIN users u ON u.id = l.operator_user_id ORDER BY l.at DESC LIMIT $1",
            max(1, min(int(limit), AUDIT_LIMIT)))
    return [{"id": str(r["id"]), "operator_user_id": str(r["operator_user_id"]), "operator_email": r["operator_email"] or "",
             "page": r["page"], "action": r["action"],
             "reason": r["reason"], "with_query": bool(r["with_query"]), "organisations": int(r["organisations"] or 0),
             "detail": _json(r["detail"]), "at": r["at"].isoformat()} for r in rows]


def _json(value) -> dict:
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value) if value else {}
    except (TypeError, ValueError):
        return {}


# ── the registry ────────────────────────────────────────────────────────────────

async def organisations_registry(principal: Principal) -> list[dict]:
    """Every organisation (tenant) with its plan, from the registry and the tenant's own rows.
    `tenants` carries no row-level security (it is the registry); the subscription is read on the
    tenant's own binding, one tenant at a time."""
    async with tenant_connection(principal) as conn:
        rows = await conn.fetch(
            "SELECT id, name, COALESCE(display_name, '') AS display_name, COALESCE(slug, '') AS slug, "
            "COALESCE(edition, '') AS edition, COALESCE(status, '') AS status, created_at FROM tenants ORDER BY created_at, id")
    out = []
    for r in rows:
        out.append({"tenant_id": str(r["id"]), "name": r["display_name"] or r["name"], "slug": r["slug"], "edition": r["edition"],
                    "status": r["status"], "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                    "plan": None, "workspaces": []})
    return out


async def _workspaces_of(tenant_id: uuid.UUID) -> list[dict]:
    """The tenant's care teams and its live subscription, on a connection bound to the tenant only."""
    from core.identity.db_context import scheduler_connection
    async with scheduler_connection(tenant_id) as conn:
        ws = await conn.fetch("SELECT id, name, status FROM workspaces WHERE tenant_id = $1 ORDER BY is_default DESC, name", tenant_id)
        plan = await conn.fetchrow(
            "SELECT s.plan_id, s.status, s.current_period_end, COALESCE(p.display_name, s.plan_id) AS plan_name "
            "FROM tenant_subscriptions s LEFT JOIN billing_plans p ON p.plan_id = s.plan_id "
            "WHERE s.tenant_id = $1 AND s.status <> 'canceled' ORDER BY s.started_at DESC LIMIT 1", tenant_id)
    plan_out = None
    if plan is not None:
        plan_out = {"plan_id": plan["plan_id"], "name": plan["plan_name"], "status": plan["status"],
                    "period_end": plan["current_period_end"].isoformat() if plan["current_period_end"] else None}
    return [{"workspace_id": str(w["id"]), "name": w["name"], "status": w["status"]} for w in ws], plan_out


def _not_synced_cutoff(now: dt.datetime, interval_s: int) -> dt.datetime:
    return release_health.not_synced_cutoff(now, interval_s)


async def _team_numbers(tenant_id: uuid.UUID, workspace_id: uuid.UUID, now: dt.datetime) -> dict:
    """Aggregates for one care team, on its own binding. No names, no person ids."""
    async with workspace_connection(deviceadmin.target_principal(tenant_id, workspace_id)) as conn:
        people = await conn.fetchrow(
            "SELECT count(*) FILTER (WHERE status = 'active') AS active, count(*) AS total FROM care_people")
        watches = await conn.fetch(
            "SELECT status, count(*) AS n FROM care_devices GROUP BY status")
        not_synced = await conn.fetchval(
            "SELECT count(*) FROM care_devices WHERE status = 'paired' AND (last_sync_at IS NULL OR last_sync_at < "
            "($1::timestamptz - make_interval(secs => GREATEST($2::float8, $3::float8 * expected_report_interval_s))))",
            now, float(NOT_SYNCED_MIN_S), float(NOT_SYNCED_INTERVALS))
        pairing_expired = await conn.fetchval(
            "SELECT count(*) FROM care_devices WHERE status = 'pending' AND pairing_expires_at IS NOT NULL AND pairing_expires_at < $1", now)
        staff = await conn.fetch(
            "SELECT role, count(*) AS n FROM workspace_memberships WHERE workspace_id = $1 AND status = 'active' GROUP BY role", workspace_id)
        alerts = await conn.fetchrow(
            "SELECT count(*) AS open_alerts, count(*) FILTER (WHERE severity = 'sos') AS open_sos "
            "FROM care_alerts WHERE status IN ('open', 'escalating')")
    w = {r["status"]: int(r["n"]) for r in watches}
    return {
        "people": {"active": int(people["active"] or 0), "total": int(people["total"] or 0)},
        "watches": {"paired": w.get("paired", 0), "pending": w.get("pending", 0), "revoked": w.get("revoked", 0),
                    "not_synced": int(not_synced or 0), "pairing_expired": int(pairing_expired or 0)},
        "staff": {r["role"]: int(r["n"]) for r in staff},
        "alerts": {"open": int(alerts["open_alerts"] or 0), "open_sos": int(alerts["open_sos"] or 0)},
    }


async def organisations(principal: Principal, now: Optional[dt.datetime] = None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    orgs = await organisations_registry(principal)
    totals = {"organisations": len(orgs), "care_teams": 0, "people_active": 0, "watches_paired": 0, "open_alerts": 0}
    for org in orgs:
        tenant_id = uuid.UUID(org["tenant_id"])
        try:
            teams, plan = await _workspaces_of(tenant_id)
        except Exception:  # noqa: BLE001 - one organisation's trouble must not hide the rest
            logger.exception("operator console: could not list care teams")
            org["error"] = "Could not read this organisation's care teams."
            continue
        org["plan"] = plan
        for team in teams:
            try:
                team.update(await _team_numbers(tenant_id, uuid.UUID(team["workspace_id"]), now))
            except MissingWorkspaceContext:
                team["error"] = "This care team could not be read."
                continue
            totals["care_teams"] += 1
            totals["people_active"] += team["people"]["active"]
            totals["watches_paired"] += team["watches"]["paired"]
            totals["open_alerts"] += team["alerts"]["open"]
        org["workspaces"] = teams
    return {"organisations": orgs, "totals": totals, "checked_at": now.isoformat()}


# ── the fleet ───────────────────────────────────────────────────────────────────

async def fleet(principal: Principal, now: Optional[dt.datetime] = None) -> dict:
    """Every watch, with its care team's name and no person. Sorted so trouble comes first."""
    now = now or dt.datetime.now(dt.timezone.utc)
    orgs = await organisations_registry(principal)
    watches: list[dict] = []
    for org in orgs:
        tenant_id = uuid.UUID(org["tenant_id"])
        try:
            teams, _plan = await _workspaces_of(tenant_id)
        except Exception:  # noqa: BLE001
            logger.exception("operator console: could not list care teams")
            continue
        for team in teams:
            ws_id = uuid.UUID(team["workspace_id"])
            try:
                async with workspace_connection(deviceadmin.target_principal(tenant_id, ws_id)) as conn:
                    rows = await conn.fetch(
                        "SELECT id, platform, model, status, app_version, paired_at, last_seen_at, last_sync_at, battery_percent, "
                        "on_wrist, background_sensor_permission, expected_report_interval_s, pairing_expires_at, created_at "
                        "FROM care_devices ORDER BY created_at")
                    falls = {r["device_id"]: r for r in await conn.fetch(_FALLS_PER_WATCH_SQL, now - dt.timedelta(days=FALLS_DAYS))}
            except MissingWorkspaceContext:
                continue
            for r in rows:
                f = falls.get(str(r["id"]))
                synced = r["last_sync_at"]
                cutoff = _not_synced_cutoff(now, r["expected_report_interval_s"])
                watches.append({
                    "device_id": str(r["id"]), "organisation": org["name"], "care_team": team["name"],
                    "platform": r["platform"], "model": r["model"], "status": r["status"], "app_version": r["app_version"],
                    "paired_at": r["paired_at"].isoformat() if r["paired_at"] else None,
                    "last_seen_at": r["last_seen_at"].isoformat() if r["last_seen_at"] else None,
                    "last_sync_at": synced.isoformat() if synced else None,
                    "battery_percent": r["battery_percent"], "on_wrist": r["on_wrist"],
                    "background_sensor_permission": r["background_sensor_permission"],
                    "not_synced": r["status"] == "paired" and (synced is None or synced < cutoff),
                    "pairing_expired": r["status"] == "pending" and r["pairing_expires_at"] is not None and r["pairing_expires_at"] < now,
                    "falls_30d": {"detected": int(f["detected"]) if f else 0, "false_alarms": int(f["false_alarms"]) if f else 0,
                                  "answered_ok": int(f["answered_ok"]) if f else 0},
                })
    order = {"paired": 0, "pending": 1, "revoked": 2}
    watches.sort(key=lambda w: (not (w["not_synced"] or w["pairing_expired"]), order.get(w["status"], 3), w["last_sync_at"] or ""))
    summary = {
        "watches": len(watches),
        "paired": sum(1 for w in watches if w["status"] == "paired"),
        "pending": sum(1 for w in watches if w["status"] == "pending"),
        "revoked": sum(1 for w in watches if w["status"] == "revoked"),
        "not_synced": sum(1 for w in watches if w["not_synced"]),
        "pairing_expired": sum(1 for w in watches if w["pairing_expired"]),
        "low_battery": sum(1 for w in watches if w["status"] == "paired" and w["battery_percent"] is not None and w["battery_percent"] <= 20),
        "falls_30d": sum(w["falls_30d"]["detected"] for w in watches),
        "fall_false_alarms_30d": sum(w["falls_30d"]["false_alarms"] for w in watches),
    }
    # The per-version view (care/release_health.py, D-165): watches, first seen, how many went
    # silent soon after the version, and the flag that halts a rollout.
    try:
        async with tenant_connection(principal) as conn:   # job_runs is readable from any binding
            release = await release_health.fleet_view(conn, watches, now)
    except Exception as exc:  # noqa: BLE001 - the fleet page still answers
        logger.exception("operator console: release health could not be read")
        release = {"versions": [], "new_version_silent_watches": False, "error": type(exc).__name__, "checked_at": now.isoformat()}
    return {"watches": watches, "summary": summary, "release_health": release, "checked_at": now.isoformat()}


def versions_in_use(watches: list[dict]) -> list[dict]:
    """App versions among paired watches, most common first; '' is 'unknown'."""
    counts: dict[tuple[str, str], int] = {}
    for w in watches:
        if w["status"] != "paired":
            continue
        key = (w["platform"], w["app_version"] or "")
        counts[key] = counts.get(key, 0) + 1
    return [{"platform": p, "app_version": v, "watches": n}
            for (p, v), n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


# ── service health ──────────────────────────────────────────────────────────────

def sos_age_bucket(age_s: float) -> str:
    for limit, label in SOS_AGE_BUCKETS_S:
        if limit is None or age_s < limit:
            return label
    return SOS_AGE_BUCKETS_S[-1][1]


def provider_words(provider: Any) -> str:
    name = type(provider).__name__
    if name == "LogOnlyProvider":
        return "log only: nothing is sent"
    if name == "TwilioProvider":
        return "Twilio (texts and calls)"
    if name == "WebhookMonitoringCentre":
        return "monitoring centre (web hook)"
    return name


async def _database_ping(conn) -> float:
    started = time.perf_counter()
    await conn.fetchval("SELECT 1")
    return round((time.perf_counter() - started) * 1000, 1)


async def _redis_ping() -> dict:
    try:
        from utils.redis_client import get_redis
        started = time.perf_counter()
        await get_redis().ping()
        return {"ok": True, "latency_ms": round((time.perf_counter() - started) * 1000, 1)}
    except Exception as exc:  # noqa: BLE001 - the page says what is wrong, nothing else can
        return {"ok": False, "error": type(exc).__name__}


async def health(principal: Principal, now: Optional[dt.datetime] = None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    async with tenant_connection(principal) as conn:
        db_ms = await _database_ping(conn)
        jobs = ops.assess(await ops.last_runs(conn), now)   # job_runs is readable from any binding
    redis = await _redis_ping()
    orgs = await organisations_registry(principal)
    sos_by_age = {label: 0 for _limit, label in SOS_AGE_BUCKETS_S}
    delivery = {"queued_overdue": 0, "failed_recent": 0}
    open_alerts = 0
    teams_read = 0
    usage_by_org: list[dict] = []
    for org in orgs:
        tenant_id = uuid.UUID(org["tenant_id"])
        usage = {"organisation": org["name"], "tenant_id": org["tenant_id"], "calls": 0, "failed": 0, "seconds": 0.0,
                 "chars_in": 0, "chars_out": 0, "people": 0}
        try:
            teams, _plan = await _workspaces_of(tenant_id)
        except Exception:  # noqa: BLE001
            logger.exception("operator console: could not list care teams")
            continue
        for team in teams:
            try:
                async with workspace_connection(deviceadmin.target_principal(tenant_id, uuid.UUID(team["workspace_id"]))) as conn:
                    ages = await conn.fetch("SELECT opened_at FROM care_alerts WHERE severity = 'sos' AND status IN ('open', 'escalating')")
                    open_alerts += int(await conn.fetchval("SELECT count(*) FROM care_alerts WHERE status IN ('open', 'escalating')") or 0)
                    d = await ops.delivery_health(conn, now)
                    u = await model_usage.month_summary(conn, now)
            except MissingWorkspaceContext:
                continue
            teams_read += 1
            for key in ("calls", "failed", "seconds", "chars_in", "chars_out", "people"):
                usage[key] += u[key]
            for a in ages:
                sos_by_age[sos_age_bucket((now - a["opened_at"]).total_seconds())] += 1
            delivery["queued_overdue"] += d["queued_overdue"]
            delivery["failed_recent"] += d["failed_recent"]
        usage["seconds"] = round(usage["seconds"], 1)
        usage_by_org.append(usage)
    delivery["delivery_problem"] = bool(delivery["queued_overdue"] or delivery["failed_recent"])
    return {
        "checked_at": now.isoformat(),
        "database": {"ok": True, "latency_ms": db_ms},
        "redis": redis,
        "jobs": jobs["jobs"], "monitoring_paused": jobs["monitoring_paused"], "stale_after_s": jobs["stale_after_s"],
        "alerts": {"open": open_alerts, "open_sos_by_age": sos_by_age},
        "delivery": delivery,
        "providers": {"messages": provider_words(providers.provider_from_env()),
                      "monitoring_centre": provider_words(providers.monitoring_centre_from_env())},
        # This API process counts its own 5xx responses (care/server.py, care/ops.py, D-154).
        "error_rates": ops.error_counter.status(now),
        # The conversation model as this API process has seen it, and each organisation's month of
        # calls (care/model_usage.py, D-162). The month is what a price has to cover; no price is set here.
        "model": {"name": ops.model_name(), **ops.model_health(now)},
        "model_usage": {"month": now.strftime("%Y-%m"), "by_organisation": usage_by_org},
        "care_teams_read": teams_read, "organisations": len(orgs),
    }


# ── updates ─────────────────────────────────────────────────────────────────────

async def updates(principal: Principal, now: Optional[dt.datetime] = None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    fl = await fleet(principal, now)
    async with tenant_connection(principal) as conn:
        releases = await conn.fetch(
            "SELECT id, version, build_fingerprint, rollback_index, rollout_percent, withdrawn, notes, published_at, payload_size "
            "FROM os_releases ORDER BY published_at DESC")
    return {
        "checked_at": now.isoformat(),
        "versions_in_use": versions_in_use(fl["watches"]),
        "release_health": fl["release_health"],
        "os_releases": [{"id": str(r["id"]), "version": r["version"], "rollback_index": r["rollback_index"],
                         "rollout_percent": r["rollout_percent"], "withdrawn": r["withdrawn"], "notes": r["notes"],
                         "published_at": r["published_at"].isoformat(), "payload_size": r["payload_size"]} for r in releases],
    }


# ── support ─────────────────────────────────────────────────────────────────────

def matches(org: dict, needle: str) -> bool:
    n = needle.strip().lower()
    if not n:
        return False
    if n in (org.get("name") or "").lower() or n in (org.get("slug") or "").lower():
        return True
    return any(n in (t.get("name") or "").lower() for t in org.get("workspaces", []))


async def _tenants_with_member_email(principal: Principal, email: str) -> set[str]:
    """The organisations an account with this e-mail address belongs to: the registry's users
    table joined to memberships, read one tenant at a time so each tenant's policy applies."""
    from core.identity.db_context import scheduler_connection
    out: set[str] = set()
    async with tenant_connection(principal) as conn:
        tenant_ids = [r["id"] for r in await conn.fetch("SELECT id FROM tenants ORDER BY id")]
    for tenant_id in tenant_ids:
        try:
            async with scheduler_connection(tenant_id) as conn:
                hit = await conn.fetchval(
                    "SELECT 1 FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id "
                    "WHERE tm.tenant_id = $1 AND lower(u.email) = lower($2) AND tm.revoked_at IS NULL LIMIT 1",
                    tenant_id, email.strip())
        except Exception:  # noqa: BLE001
            logger.exception("operator console: membership lookup failed")
            continue
        if hit:
            out.add(str(tenant_id))
    return out


async def support_lookup(principal: Principal, query: str, now: Optional[dt.datetime] = None) -> dict:
    """Organisations whose name, short name or care team name contains the text, or that an account
    with this e-mail address belongs to. The same aggregates as the Organisations page, filtered."""
    now = now or dt.datetime.now(dt.timezone.utc)
    everything = await organisations(principal, now)
    by_email = await _tenants_with_member_email(principal, query) if "@" in query else set()
    found = [o for o in everything["organisations"] if matches(o, query) or o["tenant_id"] in by_email]
    return {"matches": found, "count": len(found), "checked_at": now.isoformat()}
