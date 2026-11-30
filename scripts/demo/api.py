#!/usr/bin/env python3
"""The IRA CARE demo API: the real care, login and workspace routers, without
the rest of IRA (chat, voice, the agent graph and their heavy dependencies).

    python scripts/demo/api.py            # http://127.0.0.1:8000

It runs the same request pipeline (rate limiting, IP blocklist, request
context), the same login, the same care routes and the two care jobs, against
the database and Redis named in the environment. It allows the dashboard and
the family app on localhost as browser origins, which the full server does
only in development mode. It is for demos and local development; the full
server is `uvicorn main:app`.
"""
from __future__ import annotations

import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "supracloud-jarvis" / "ira"))
sys.path.insert(0, str(ROOT / "scripts"))

os.environ.setdefault("IRA_EDITION", "cloud")
os.environ.setdefault("IRA_CARE_MODEL", "fake")
os.environ.setdefault("IRA_WORKER_JOBS", "care_checkins,care_monitoring,care_reports,care_retention")
from demo._local_state import prepare_environment  # noqa: E402

for _k, _v in (("POSTGRES_USER", "ira_app"), ("POSTGRES_PASSWORD", "ira_app"), ("POSTGRES_DB", "ira_test"),
               ("POSTGRES_HOST", "127.0.0.1"), ("REDIS_PASSWORD", "")):
    os.environ.setdefault(_k, _v)
prepare_environment(edition="cloud", model="fake")

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

logger = logging.getLogger("ira.care.demo")
DEMO_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:8081", "http://127.0.0.1:8081"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    from utils.db import close_pool, init_pool
    from utils.redis_client import close_redis, init_redis
    from worker.scheduler import build_scheduler
    await init_pool()
    await init_redis()
    scheduler = build_scheduler()
    scheduler.start()
    logger.info("care demo API up: jobs %s", sorted(j.id for j in scheduler.get_jobs()))
    from demo.memtrace import start_if_asked
    memtrace = start_if_asked()   # debug only: nothing unless IRA_DEBUG_MEMTRACE is set
    try:
        yield
    finally:
        if memtrace is not None:
            memtrace.cancel()
        scheduler.shutdown(wait=False)
        await close_redis()
        await close_pool()


def install_fault_switch(app: FastAPI) -> None:
    """A test-only switch for the emulator journey (C-24.a, C-20.b): the next `count` requests to one
    method and path are answered with `status` (503 by default) before any handler runs, and the time
    of each refused request is kept so the watch's back-off can be read. Only on the demo server, and
    only when IRA_DEMO_FAULTS=1 (the emulator workflow sets it); nothing else can turn it on."""
    import time as _time
    from fastapi import Request
    from fastapi.responses import JSONResponse

    state: dict = {"rules": [], "hits": [], "seen": [], "pace": None, "paced": []}

    @app.middleware("http")
    async def _faults(request: Request, call_next):
        # While a rule is set, every urgent device POST is noted too (refused or not), so the journey can
        # see what else the watch sent between two refused attempts (C-20.b). Path, key, size: no body.
        if state["rules"] and request.method == "POST" and request.url.path.startswith("/api/v1/care/devices/me/"):
            state["seen"].append({"path": request.url.path, "at": _time.time(), "key": request.headers.get("X-Idempotency-Key"),
                                  "bytes": int(request.headers.get("content-length") or 0)})
        pace = state.get("pace")
        if pace and pace["remaining"] > 0 and request.method == "POST" and request.url.path.endswith(pace["suffix"]):
            pace["remaining"] -= 1
            return await _paced(await call_next(request), pace["gap_s"])
        for rule in state["rules"]:
            if rule["remaining"] > 0 and request.method == rule["method"] and request.url.path == rule["path"]:
                rule["remaining"] -= 1
                state["hits"].append({"method": request.method, "path": request.url.path, "status": rule["status"],
                                      "at": _time.time(), "key": request.headers.get("X-Idempotency-Key")})
                return JSONResponse({"error_code": "unavailable", "message": "Test fault (demo server).", "retryable": True},
                                    status_code=rule["status"])
        return await call_next(request)

    @app.post("/_demo/faults")
    async def set_fault(body: dict):
        status = int(body.get("status", 503))
        if status < 400 or status > 599:
            return JSONResponse({"detail": "status must be 4xx or 5xx"}, status_code=422)
        state["rules"] = [{"method": str(body.get("method", "POST")).upper(), "path": str(body["path"]),
                           "status": status, "remaining": max(0, min(int(body.get("count", 1)), 20))}]
        state["hits"] = []
        state["seen"] = []
        return {"rules": state["rules"]}

    @app.get("/_demo/faults")
    async def fault_hits():
        return {"rules": state["rules"], "hits": state["hits"], "seen": state["seen"][-50:]}

    async def _paced(response, gap_s: float):
        """The handler's streamed reply, passed on one line at a time with `gap_s` between lines,
        each line's send time kept: a slow model's reply, for the phone's streaming check (C-12.a)."""
        import asyncio
        from starlette.responses import StreamingResponse

        sent = state["paced"]
        sent.clear()

        async def lines():
            buf = b""
            async for chunk in response.body_iterator:
                buf += chunk if isinstance(chunk, bytes) else chunk.encode()
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if sent:
                        await asyncio.sleep(gap_s)
                    sent.append({"at": _time.time(), "bytes": len(line) + 1})
                    yield line + b"\n"
            if buf:
                if sent:
                    await asyncio.sleep(gap_s)
                sent.append({"at": _time.time(), "bytes": len(buf)})
                yield buf

        headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
        return StreamingResponse(lines(), status_code=response.status_code, headers=headers)

    @app.post("/_demo/pace")
    async def set_pace(body: dict):
        """The next `count` POSTs to a path ending in `suffix` (e.g. "/talk") are streamed slowly."""
        gap = float(body.get("gap_s", 4))
        if not 0 < gap <= 15:
            return JSONResponse({"detail": "gap_s must be over 0 and at most 15"}, status_code=422)
        state["pace"] = {"suffix": str(body.get("suffix", "/talk")), "gap_s": gap,
                         "remaining": max(0, min(int(body.get("count", 1)), 5))}
        state["paced"] = []
        return {"pace": state["pace"]}

    @app.get("/_demo/pace")
    async def paced_lines():
        return {"pace": state.get("pace"), "lines": state.get("paced", [])}


def create_demo_app() -> FastAPI:
    from config import get_settings
    from api.middleware.request_context import RequestContextMiddleware
    from api.routes.workspaces import router as workspaces_router
    from app.middleware import _IPBlockMiddleware, limiter
    from auth.routes import register_auth_routes
    from care.routes import router as care_router
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    get_settings()
    app = FastAPI(title="IRA CARE demo API", lifespan=lifespan)
    # The same rate limiting and IP blocklist as the full server. The full server's
    # delegated-scope gate is NOT installed here: it knows the private edition's
    # delegated accounts only and answers 403 to every cloud account on /api/*
    # (recorded in STATUS.md for the deployment phase). Workspace roles are what
    # authorise care calls (care/authz.py), and those are enforced by the routes.
    app.state.limiter = limiter
    # The same error handlers as the full server (app/factory.py): without them a structured
    # refusal such as "step-up required" escaped as a 500, and the dashboard showed "No connection"
    # instead of asking the administrator to confirm who they are (found by the browser test, round 10).
    from core.runtime.errors import install_error_handlers
    install_error_handlers(app)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(_IPBlockMiddleware)
    register_auth_routes(app, limiter)
    app.include_router(workspaces_router, prefix="/api/v1")
    app.include_router(care_router, prefix="/api/v1")

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "ira-care-demo"}

    if os.environ.get("IRA_DEMO_FAULTS") == "1":
        install_fault_switch(app)

    # Outermost, so the browser preflight for the demo origins is answered here.
    app.add_middleware(CORSMiddleware, allow_origins=DEMO_ORIGINS, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "X-Workspace-ID", "X-Device-Token", "X-Idempotency-Key"])
    app.add_middleware(RequestContextMiddleware)
    return app


app = create_demo_app()

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("IRA_CARE_DEMO_PORT") or "8000")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
