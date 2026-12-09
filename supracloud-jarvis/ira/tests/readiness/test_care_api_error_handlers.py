"""The care API answers a structured refusal with its status, never a 500 (round 10).

scripts/demo/api.py is the app the IRA CARE journeys run on (the dashboard, the phone app and the
browser tests). It did not install the shared error handlers, so a refusal raised as `IRAError`
("step-up required" among them) escaped as 500 Internal Server Error; the browser read that as
"No connection to the server" and never asked the administrator to confirm who they are. Found by
e2e/deployment_admin.spec.ts on 27 November 2026.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
for _k in ("IRA_SECRET_KEY", "IRA_ADMIN_PASSWORD", "POSTGRES_PASSWORD", "REDIS_PASSWORD", "VLLM_API_KEY"):
    os.environ.setdefault(_k, "test-placeholder")

pytest.importorskip("fastapi")

#: The edition before this module imports the demo API, which sets IRA_EDITION=cloud by default.
EDITION_BEFORE = os.environ.get("IRA_EDITION")


@pytest.fixture(scope="module")
def demo_app():
    # Importing the demo API sets IRA_EDITION=cloud and other defaults in os.environ and fills the
    # settings cache; both are put back afterwards, or every later test in the process would run
    # as the cloud edition (CI run 46032445487: 73 unrelated failures until this was restored).
    from config import get_settings
    saved_env = dict(os.environ)
    get_settings.cache_clear()
    spec = importlib.util.spec_from_file_location("care_demo_api_under_test", ROOT / "scripts" / "demo" / "api.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    app = mod.create_demo_app()
    from core.runtime.errors import STEP_UP_REQUIRED, IRAError

    @app.get("/__refuse_for_test")
    async def refuse():
        raise IRAError(STEP_UP_REQUIRED, safe_details={"reason": "authentication_too_old"})

    @app.get("/__sealed_for_test")
    async def sealed():
        from core.connectors.care_access_notes import AccessNotesUnavailable
        raise AccessNotesUnavailable("the access notes could not be opened")

    @app.get("/__crash_for_test")
    async def crash():
        raise RuntimeError("a bug, for the test")

    yield app
    os.environ.clear()
    os.environ.update(saved_env)
    get_settings.cache_clear()
    sys.modules.pop(spec.name, None)


def test_the_environment_is_put_back_afterwards():
    """Runs after the module's tests in file order: the import's cloud default is gone again."""
    assert os.environ.get("IRA_EDITION") == EDITION_BEFORE


def test_the_care_api_installs_the_shared_error_handlers(demo_app):
    from core.runtime.errors import IRAError
    assert IRAError in demo_app.exception_handlers


def test_a_step_up_refusal_is_a_403_with_its_code_not_a_500(demo_app):
    from fastapi.testclient import TestClient
    # No lifespan: the route under test touches no database.
    client = TestClient(demo_app, raise_server_exceptions=False)
    r = client.get("/__refuse_for_test")
    assert r.status_code == 403, r.text
    assert r.json()["error_code"] == "step_up_required"


def test_a_sealed_record_that_cannot_be_opened_is_a_503_in_words_not_a_500(demo_app):
    """The button sweep of 9 December 2026 pressed "Show entry instructions" on a record whose notes had
    been sealed by a server with another key: AccessNotesUnavailable escaped as a 500."""
    from fastapi.testclient import TestClient
    client = TestClient(demo_app, raise_server_exceptions=False)
    r = client.get("/__sealed_for_test")
    assert r.status_code == 503, r.text
    body = r.json()
    assert body["error_code"] == "sealed_record_unreadable"
    assert "key this server does not hold" in body["message"] and "Tell the care team" in body["message"]
    assert body["retryable"] is False and body["request_id"]


def test_an_unhandled_error_keeps_its_cors_headers_so_the_browser_sees_the_status(demo_app):
    """Starlette answers an unhandled error outside the CORS layer, so a browser on another origin
    reported "blocked by CORS policy" and never the 500 or its request id (the same sweep)."""
    from fastapi.testclient import TestClient
    client = TestClient(demo_app, raise_server_exceptions=False)
    r = client.get("/__crash_for_test", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 500, r.text
    assert r.json()["error_code"] == "internal_error" and r.json()["request_id"]
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000", dict(r.headers)
    assert r.headers.get("x-request-id") == r.json()["request_id"]
