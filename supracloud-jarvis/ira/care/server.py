"""The IRA CARE server: the care routes, login and workspaces, as one process.

    uvicorn care.server:app --host 0.0.0.0 --port 8000

This is the process the deployment runs (deploy/docker-compose.yml). It is
the same request pipeline as the full IRA server (rate limiting, IP blocklist,
request context) with the routers IRA CARE needs, and none of the full
server's chat, voice or agent-graph start-up, which needs libraries and a
model server a care deployment does not have. The care jobs run in the
separate worker (`care/worker.py`) unless `IRA_CARE_JOBS_IN_API=true`.

Browser origins come from `IRA_CARE_ALLOWED_ORIGINS` (comma separated); with
none set, only same-origin calls work, which is how the reverse proxy serves
the dashboard and the API from one host name.

Safety audit R44 (D-154): `ErrorCountingMiddleware` counts this process's 5xx
responses per minute (care/ops.py reports them and pages above
`IRA_CARE_ERROR_RATE_ALERT_PER_MIN`), and with `IRA_CARE_WATCHDOG_IN_API`
(default `true`) the server runs the watchdog pass every 60 s itself, so the
worker is watched by a process that is not the worker, with no browser open.
"""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

logger = logging.getLogger("ira.care.server")

_HERE = Path(__file__).resolve()


def version_candidates(here: Path = _HERE) -> list:
    """Where the VERSION file may be, in order: wherever IRA_VERSION_FILE points; the repository root in
    a checkout (three directories above care/server.py); beside the package in the image, where
    deploy/Dockerfile.api copies it to /app/VERSION. A shallow path such as /app/care/server.py has no
    third parent, so that candidate is left out rather than raising at import."""
    out = [Path(p) for p in [os.getenv("IRA_VERSION_FILE") or ""] if p]
    parents = here.parents
    for up in (3, 1):
        if up < len(parents):
            out.append(parents[up] / "VERSION")
    return out


VERSION_CANDIDATES = version_candidates()


def read_version(candidates=None) -> str:
    """The first readable VERSION file's first line, or "unknown". Read once, at import."""
    for path in (VERSION_CANDIDATES if candidates is None else candidates):
        try:
            text = Path(path).read_text(encoding="utf-8").strip().splitlines()
        except OSError:
            continue
        if text and text[0].strip():
            return text[0].strip()
    return "unknown"


VERSION = read_version()


def build_sha() -> Optional[str]:
    """The commit the running image was built from, when the deployment sets IRA_BUILD_SHA."""
    return (os.getenv("IRA_BUILD_SHA") or "").strip() or None


def allowed_origins() -> list[str]:
    raw = os.getenv("IRA_CARE_ALLOWED_ORIGINS") or ""
    return [o.strip() for o in raw.split(",") if o.strip()]


def jobs_in_api() -> bool:
    return (os.getenv("IRA_CARE_JOBS_IN_API") or "false").strip().lower() in ("1", "true", "yes", "on")


def watchdog_in_api() -> bool:
    """`IRA_CARE_WATCHDOG_IN_API`: the API process runs the watchdog pass too (default on)."""
    return (os.getenv("IRA_CARE_WATCHDOG_IN_API") or "true").strip().lower() in ("1", "true", "yes", "on")


WATCHDOG_EVERY_S = 60


async def watchdog_loop(every_s: int = WATCHDOG_EVERY_S) -> None:
    """The watchdog pass every `every_s` seconds, with this process's error counter.
    A failing pass is logged and the next one still runs."""
    from care import ops
    while True:
        try:
            await ops.watchdog_once(error_counter=ops.error_counter)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("care watchdog (api) failed: %s", type(exc).__name__, exc_info=True)
        await asyncio.sleep(every_s)


class ErrorCountingMiddleware:
    """Counts 5xx responses, and exceptions that escape a route (Starlette answers those
    with a 500 from outside every middleware), in `care.ops.error_counter`."""

    def __init__(self, app, counter=None) -> None:
        from care import ops
        self.app = app
        self.counter = counter or ops.error_counter

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        counter = self.counter

        async def counting_send(message) -> None:
            if message["type"] == "http.response.start":
                counter.record(int(message.get("status", 0)))
            await send(message)

        try:
            await self.app(scope, receive, counting_send)
        except Exception:
            counter.record(500)
            raise


@asynccontextmanager
async def lifespan(app: FastAPI):
    from utils.db import close_pool, init_pool
    from utils.redis_client import close_redis, init_redis
    await init_pool()
    await init_redis()
    # The conversation model loads now, not when the first person speaks (round 4).
    from care.conversation import warm_configured_model
    asyncio.get_running_loop().create_task(warm_configured_model())
    scheduler = None
    if jobs_in_api():
        from care.scheduler import build_scheduler
        scheduler = build_scheduler()
        scheduler.start()
        logger.info("care server: jobs in this process: %s", sorted(j.id for j in scheduler.get_jobs()))
    else:
        logger.info("care server: jobs run in the worker (IRA_CARE_JOBS_IN_API is off)")
    watchdog = None
    if watchdog_in_api():
        watchdog = asyncio.get_running_loop().create_task(watchdog_loop())
        logger.info("care server: watchdog pass every %s s in this process", WATCHDOG_EVERY_S)
    try:
        yield
    finally:
        if watchdog is not None:
            watchdog.cancel()
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await close_redis()
        await close_pool()


def create_care_app() -> FastAPI:
    from config import get_settings
    from api.middleware.request_context import RequestContextMiddleware
    from api.routes.workspaces import router as workspaces_router
    from app.middleware import _IPBlockMiddleware, limiter
    from auth.routes import register_auth_routes
    from care.routes import router as care_router
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    get_settings()
    app = FastAPI(title="IRA CARE", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    # The full server's delegated-scope gate is not installed: it knows the
    # private edition's delegated accounts only and refuses every cloud account
    # on /api/*. Workspace roles authorise every care route (care/authz.py).
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(_IPBlockMiddleware)
    register_auth_routes(app, limiter)
    # Safety audit R34 (D-159): two-step sign-in is enrolled here, on the care server, not only on the
    # full server. Without these routes a care manager had no way to set a second factor up.
    from api.routes.totp import router as totp_router
    app.include_router(totp_router)
    # An IRAError ({error_code, message, request_id, retryable}; core/runtime/errors.py) raised by a care
    # route (quiet hours, and now two_step_required) reached the browser as a bare 500: the full server
    # installs the handlers in app/factory.py, the care server installed none. Only the IRAError handler
    # is taken: the care routes' HTTPExceptions keep FastAPI's {"detail": ...} shape, which the watch, the
    # phone app and the tests that pin them read.
    from core.runtime.errors import install_ira_error_handler
    install_ira_error_handler(app)
    app.include_router(workspaces_router, prefix="/api/v1")
    app.include_router(care_router, prefix="/api/v1")

    @app.get("/health")
    async def health():
        """Liveness and readiness in one: the process, the database, Redis."""
        from utils.db import acquire
        # Which release this is (`version`, the VERSION file; `git_sha` when IRA_BUILD_SHA is set),
        # so a rollback can be checked from outside (docs/ops/RELEASE_AND_ROLLBACK.md, D-165).
        out = {"status": "ok", "service": "ira-care", "version": VERSION, "database": "ok", "redis": "ok"}
        sha = build_sha()
        if sha:
            out["git_sha"] = sha
        try:
            async with acquire() as conn:
                await conn.fetchval("SELECT 1")
        except Exception as exc:  # noqa: BLE001
            out["database"] = f"down: {type(exc).__name__}"
            out["status"] = "degraded"
        try:
            from utils.redis_client import get_redis
            await get_redis().ping()
        except Exception as exc:  # noqa: BLE001
            out["redis"] = f"down: {type(exc).__name__}"
            out["status"] = "degraded"
        from fastapi.responses import JSONResponse
        return JSONResponse(out, status_code=200 if out["status"] == "ok" else 503)

    @app.get("/health/jobs")
    async def health_jobs():
        """Whether the care jobs are running (the same check as the dashboard banner)."""
        from care import ops
        from utils.db import acquire
        from fastapi.responses import JSONResponse
        async with acquire() as conn:
            report = await ops.status(conn, alert=False)
        return JSONResponse(report, status_code=503 if report["monitoring_paused"] else 200)

    origins = allowed_origins()
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                           allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                           # X-Idempotency-Key is what the watch's outbox sends with help, falls and answers.
                           allow_headers=["Authorization", "Content-Type", "X-Workspace-ID", "X-Device-Token", "X-Idempotency-Key"])
    app.add_middleware(RequestContextMiddleware)
    # Outermost: an oversized body is refused before anything reads it (care/body_limit.py).
    from care.body_limit import BodySizeLimitMiddleware
    app.add_middleware(BodySizeLimitMiddleware)
    # Outside that too, so a refusal there is counted as well.
    app.add_middleware(ErrorCountingMiddleware)
    return app


app = create_care_app()
