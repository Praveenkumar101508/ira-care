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
