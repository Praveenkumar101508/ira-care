"""Safe updates, without a database (risk R2, docs/safety/RISK_AUDIT.md).

- `/health` says which version of the server is running (the VERSION file, read once) and which
  build (`IRA_BUILD_SHA`), so a rollback can be checked from outside.
- `care/release_health.py::assess` turns the fleet into a release-health view: per app version, how
  many watches, when it was first seen, how many went silent within the window after they first
  reported it, and the one flag the rollout is stopped on.
(Whether the conversation model answers is the model-usage view, D-162, not this file.)
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from care import ops, release_health

UTC = dt.timezone.utc
ROOT = Path(__file__).resolve().parents[4]
NOW = dt.datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _fresh():
    ops.reset_alert_memory()
    yield
    ops.reset_alert_memory()


# ── /health carries the version ──────────────────────────────────────────────────

def test_health_reports_the_version_file_and_the_build_sha(monkeypatch):
    from starlette.testclient import TestClient
    from care import server

    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", "")
    monkeypatch.setenv("IRA_BUILD_SHA", "0123abcd")
    client = TestClient(server.create_care_app())
    r = client.get("/health")
    body = r.json()
    assert r.status_code == 503 and body["status"] == "degraded", "no database here, and it says so"
    assert body["version"] == (ROOT / "VERSION").read_text(encoding="utf-8").strip() == server.VERSION
    assert body["git_sha"] == "0123abcd"
    monkeypatch.delenv("IRA_BUILD_SHA")
    assert "git_sha" not in client.get("/health").json(), "no build sha configured, none invented"


def test_the_version_is_read_once_and_a_missing_file_is_unknown(tmp_path, monkeypatch):
    from care import server
    assert server.read_version([tmp_path / "VERSION"]) == "unknown"
    (tmp_path / "VERSION").write_text("1.2.3\n")
    assert server.read_version([tmp_path / "nowhere", tmp_path / "VERSION"]) == "1.2.3"
    assert server.read_version([]) == "unknown"


def test_the_candidates_fit_the_image_layout_as_well_as_a_checkout(monkeypatch):
    """In the image the module is /app/care/server.py and has no third parent: the import must not
    raise (it did, in the arm64 image build of 12 December 2026), and /app/VERSION is still found."""
    from care import server

    monkeypatch.delenv("IRA_VERSION_FILE", raising=False)
    assert server.version_candidates(Path("/app/care/server.py")) == [Path("/app/VERSION")]
    here = ROOT / "supracloud-jarvis" / "ira" / "care" / "server.py"
    assert server.version_candidates(here)[0] == ROOT / "VERSION"
    monkeypatch.setenv("IRA_VERSION_FILE", "/etc/ira/VERSION")
    assert server.version_candidates(Path("/app/care/server.py"))[0] == Path("/etc/ira/VERSION")


# ── release health ───────────────────────────────────────────────────────────────

def _watch(i: int, version: str, *, last_sync: dt.datetime | None, silent: bool, platform="wearos", status="paired"):
    return {"device_id": f"d{i}", "platform": platform, "app_version": version, "status": status,
            "last_sync_at": last_sync, "silent": silent}


def test_release_health_counts_watches_that_went_silent_soon_after_a_new_version():
    first = {("d1", "1.1.0"): NOW - dt.timedelta(hours=3), ("d2", "1.1.0"): NOW - dt.timedelta(hours=3),
             ("d3", "1.1.0"): NOW - dt.timedelta(hours=3), ("d4", "1.0.0"): NOW - dt.timedelta(days=20),
             ("d5", "1.0.0"): NOW - dt.timedelta(days=20), ("d6", "1.1.0"): NOW - dt.timedelta(hours=3)}
    watches = [
        # Reported 1.1.0, spoke once more half an hour later, nothing since: silent after the update.
        _watch(1, "1.1.0", last_sync=NOW - dt.timedelta(hours=2, minutes=30), silent=True),
        # Never synced after reporting the version: counts.
        _watch(2, "1.1.0", last_sync=None, silent=True),
        # Still talking.
        _watch(3, "1.1.0", last_sync=NOW - dt.timedelta(minutes=2), silent=False),
        # The old version, silent for its own reasons (a flat battery days later): not an update signal.
        _watch(4, "1.0.0", last_sync=NOW - dt.timedelta(days=2), silent=True),
        _watch(5, "1.0.0", last_sync=NOW - dt.timedelta(minutes=1), silent=False),
        # Revoked watches are not in the fleet view.
        _watch(6, "1.1.0", last_sync=None, silent=True, status="revoked"),
    ]
    out = release_health.assess(watches, first, NOW, threshold=2, window_s=7200)
    by = {v["app_version"]: v for v in out["versions"]}
    assert by["1.1.0"]["watches"] == 3 and by["1.1.0"]["silent"] == 2 and by["1.1.0"]["silent_after_update"] == 2
    assert by["1.1.0"]["first_seen"] == (NOW - dt.timedelta(hours=3)).isoformat()
    assert by["1.0.0"]["watches"] == 2 and by["1.0.0"]["silent"] == 1 and by["1.0.0"]["silent_after_update"] == 0
    assert out["new_version_silent_watches"] is False, "two silent watches is the threshold, not over it"
    assert out["versions"][0]["app_version"] == "1.1.0", "the newest version first"


def test_the_stop_signal_fires_above_the_threshold_and_only_within_the_window():
    first = {(f"d{i}", "2.0.0"): NOW - dt.timedelta(hours=1) for i in range(1, 5)}
    silent = [_watch(i, "2.0.0", last_sync=NOW - dt.timedelta(minutes=50), silent=True) for i in range(1, 4)]
    talking = [_watch(4, "2.0.0", last_sync=NOW, silent=False)]
    out = release_health.assess(silent + talking, first, NOW, threshold=2, window_s=7200)
    assert out["new_version_silent_watches"] is True and out["versions"][0]["silent_after_update"] == 3
    # The same three went silent three hours after they first reported the version: not the update.
    late = {(f"d{i}", "2.0.0"): NOW - dt.timedelta(hours=4) for i in range(1, 5)}
    out = release_health.assess(silent + talking, late, NOW, threshold=2, window_s=7200)
    assert out["new_version_silent_watches"] is False and out["versions"][0]["silent_after_update"] == 0
    # A higher threshold from the environment quiets the same fleet.
    out = release_health.assess(silent + talking, first, NOW, threshold=3, window_s=7200)
    assert out["new_version_silent_watches"] is False


def test_release_health_settings_have_safe_defaults_and_refuse_nonsense(monkeypatch):
    monkeypatch.delenv("IRA_CARE_RELEASE_SILENT_THRESHOLD", raising=False)
    monkeypatch.delenv("IRA_CARE_RELEASE_SILENT_WINDOW_S", raising=False)
    assert release_health.silent_threshold() == 2 and release_health.silent_window_s() == 7200
    monkeypatch.setenv("IRA_CARE_RELEASE_SILENT_THRESHOLD", "0")
    monkeypatch.setenv("IRA_CARE_RELEASE_SILENT_WINDOW_S", "abc")
    assert release_health.silent_threshold() == 2 and release_health.silent_window_s() == 7200
    monkeypatch.setenv("IRA_CARE_RELEASE_SILENT_THRESHOLD", "5")
    monkeypatch.setenv("IRA_CARE_RELEASE_SILENT_WINDOW_S", "3600")
    assert release_health.silent_threshold() == 5 and release_health.silent_window_s() == 3600
    out = release_health.assess([], {}, NOW)
    assert out == {"versions": [], "new_version_silent_watches": False, "silent_threshold": 5,
                   "silent_window_s": 3600, "checked_at": NOW.isoformat()}


def test_the_fleet_view_accepts_the_operator_consoles_rows():
    """The operator's fleet rows carry iso strings and `not_synced`; the view reads them as they are."""
    first = {("d1", "3.0.0"): NOW - dt.timedelta(minutes=30)}
    row = {"device_id": "d1", "platform": "wearos", "app_version": "3.0.0", "status": "paired",
           "last_sync_at": (NOW - dt.timedelta(minutes=20)).isoformat(), "not_synced": True}
    out = release_health.assess([row], first, NOW, threshold=0, window_s=7200)
    assert out["versions"][0]["silent_after_update"] == 1 and out["new_version_silent_watches"] is True


def test_the_view_touches_no_safety_module():
    """The view is for the status page only: nothing on the alert path imports it."""
    import ast
    care = ROOT / "supracloud-jarvis" / "ira" / "care"
    for name in ("escalation", "delivery", "falls", "monitoring", "continuous", "checkin_cycle", "sos", "askfirst"):
        tree = ast.parse((care / f"{name}.py").read_text(encoding="utf-8"))
        imported = {n.name for node in ast.walk(tree) if isinstance(node, ast.Import) for n in node.names}
        imported |= {f"{node.module}.{n.name}" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module for n in node.names}
        assert not any("release_health" in i for i in imported), name
