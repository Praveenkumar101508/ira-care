"""The deployable care server (care/server.py): the care routes, login and
workspaces, the two health routes, and no documentation pages."""
from __future__ import annotations

import os


from tests.care.test_care_routes_registered import route_paths


def _paths(app):
    return set(route_paths(app))


def test_the_care_server_mounts_what_a_care_deployment_needs(monkeypatch):
    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", "")
    from care.server import create_care_app
    paths = _paths(create_care_app())
    assert {"/health", "/health/jobs", "/auth/cloud/login", "/auth/token", "/api/v1/workspaces",
            "/api/v1/care/people", "/api/v1/care/devices/me/report", "/api/v1/care/alerts"} <= paths
    assert "/docs" not in paths and "/openapi.json" not in paths
    assert not any("/chat" in p or "/voice" in p for p in paths), "the full server's surfaces are not here"


def test_browser_origins_come_from_the_setting(monkeypatch):
    from care import server
    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", " https://care.example.invalid, http://localhost:3000 ")
    assert server.allowed_origins() == ["https://care.example.invalid", "http://localhost:3000"]
    monkeypatch.delenv("IRA_CARE_ALLOWED_ORIGINS", raising=False)
    assert server.allowed_origins() == []
    monkeypatch.setenv("IRA_CARE_JOBS_IN_API", "true")
    assert server.jobs_in_api() is True
    monkeypatch.delenv("IRA_CARE_JOBS_IN_API", raising=False)
    assert server.jobs_in_api() is False
    assert os.environ.get("IRA_CARE_JOBS_IN_API") is None


def test_a_browser_watch_may_send_its_idempotency_key(monkeypatch):
    """The watch's outbox sends X-Idempotency-Key with help, falls and answers. From a
    browser on an allowed origin that is a preflighted request, and the staging proof
    found the server refusing it (round 3, phase 14)."""
    from starlette.testclient import TestClient

    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", "http://localhost:3010")
    from care.server import create_care_app
    client = TestClient(create_care_app())
    r = client.options("/api/v1/care/devices/me/help", headers={
        "Origin": "http://localhost:3010", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-device-token, x-idempotency-key, content-type"})
    assert r.status_code == 200, r.text
    allowed = r.headers.get("access-control-allow-headers", "").lower()
    assert "x-idempotency-key" in allowed and "x-device-token" in allowed


def test_the_server_counts_its_5xx_responses_and_runs_the_watchdog_by_default(monkeypatch):
    """Safety audit R44 (D-154): the error-rate counter the watchdog pages on, and the
    in-API watchdog setting."""
    from starlette.testclient import TestClient

    from care import ops, server
    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", "")
    client = TestClient(server.create_care_app())
    before = ops.error_counter.per_minute()
    r = client.get("/api/v1/care/no-such-route")
    assert r.status_code == 404 and ops.error_counter.per_minute() == before, "a 404 is not an error of ours"
    # No database here: /health answers 503, and that is counted.
    r = client.get("/health")
    assert r.status_code == 503
    assert ops.error_counter.per_minute() == before + 1
    monkeypatch.delenv("IRA_CARE_WATCHDOG_IN_API", raising=False)
    assert server.watchdog_in_api() is True
    monkeypatch.setenv("IRA_CARE_WATCHDOG_IN_API", "false")
    assert server.watchdog_in_api() is False


def test_two_step_enrolment_and_the_error_contract_are_on_the_care_server(monkeypatch):
    """Safety audit R34 (D-159). A care manager enrols a second factor on the care server
    itself: /auth/totp/enroll, /verify and /status were mounted only by the full server, so
    the care deployment had no way to set one up. And the error contract
    ({error_code, message, request_id, retryable}) is installed for IRAError alone: without it an
    IRAError raised by a care route (quiet hours, two_step_required) reached the browser as a bare
    500; an HTTPException keeps its {"detail": ...} shape, which the watch and the phone app read."""
    from fastapi import HTTPException
    from starlette.testclient import TestClient

    from core.runtime.errors import QUIET_HOURS, TWO_STEP_REQUIRED, IRAError

    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", "")
    from care.server import create_care_app
    app = create_care_app()
    paths = _paths(app)
    assert {"/auth/totp/enroll", "/auth/totp/verify", "/auth/totp/status", "/api/v1/care/two-step"} <= paths
    assert IRAError in app.exception_handlers

    @app.get("/probe/quiet")
    async def _quiet():
        raise IRAError(QUIET_HOURS, safe_details={"quiet_start": "21:00", "quiet_end": "07:00"})

    @app.get("/probe/two-step")
    async def _two_step():
        raise IRAError(TWO_STEP_REQUIRED, safe_details={"how": "enrol"})

    @app.get("/probe/http")
    async def _http():
        raise HTTPException(status_code=404, detail="Person not found.")

    client = TestClient(app, raise_server_exceptions=False)
    r = client.get("/probe/quiet")
    assert r.status_code == 409, r.text
    assert r.json()["error_code"] == "quiet_hours" and "quiet hours" in r.json()["message"]
    r = client.get("/probe/http")
    assert r.status_code == 404 and r.json() == {"detail": "Person not found."}
    r = client.get("/probe/two-step")
    assert r.status_code == 403, r.text
    body = r.json()
    assert body["error_code"] == "two_step_required"
    assert "Two-step sign-in" in body["message"] and "authenticator" in body["message"]
    assert body["safe_details"]["how"] == "enrol"
