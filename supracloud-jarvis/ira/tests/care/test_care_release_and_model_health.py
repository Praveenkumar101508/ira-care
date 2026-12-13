"""Safe updates and model health, without a database (risks R2 and R3, docs/safety/RISK_AUDIT.md).

- `/health` says which version of the server is running (the VERSION file, read once) and which
  build (`IRA_BUILD_SHA`), so a rollback can be checked from outside.
- `care/release_health.py::assess` turns the fleet into a release-health view: per app version, how
  many watches, when it was first seen, how many went silent within the window after they first
  reported it, and the one flag the rollout is stopped on.
- `care/model_health.py::probe` says whether the conversation model's server answers, with a 2 s
  limit, and for how long it has not; `care/ops.py` tells the operations contact once it has been
  down longer than `IRA_CARE_MODEL_DOWN_ALERT_S`, through the same log-only provider path as the
  "monitoring paused" notice.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from care import model_health, ops, providers, release_health
from care.conversation import ChainModel, FakeModel, OllamaModel, use_model

UTC = dt.timezone.utc
ROOT = Path(__file__).resolve().parents[4]
NOW = dt.datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
UNREACHABLE = "http://127.0.0.1:9"   # the discard port: nothing listens, the connection is refused at once


@pytest.fixture(autouse=True)
def _fresh():
    model_health.reset()
    ops.reset_alert_memory()
    yield
    use_model(None)
    model_health.reset()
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


# ── model health ─────────────────────────────────────────────────────────────────

async def test_a_model_server_that_does_not_answer_is_unreachable_and_the_outage_is_timed():
    use_model(ChainModel([OllamaModel("probe-model", base_url=UNREACHABLE)]))
    first = await model_health.probe(NOW)
    assert first["name"] == "probe-model" and first["reachable"] is False and first["down_for_s"] == 0
    assert first["checked_at"] == NOW.isoformat() and first["probe"] == "ollama /api/ps"
    later = await model_health.probe(NOW + dt.timedelta(minutes=7))
    assert later["reachable"] is False and later["down_for_s"] == 420
    # It answers again: the outage ends and the clock resets.
    use_model(FakeModel())
    back = await model_health.probe(NOW + dt.timedelta(minutes=8))
    assert back["reachable"] is True and back["down_for_s"] == 0 and back["probe"] == "none"
    use_model(ChainModel([OllamaModel("probe-model", base_url=UNREACHABLE)]))
    again = await model_health.probe(NOW + dt.timedelta(minutes=9))
    assert again["reachable"] is False and again["down_for_s"] == 0


async def test_a_model_server_that_answers_is_reachable_even_when_the_model_is_cold():
    import httpx
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"models": []}))
    use_model(ChainModel([OllamaModel("warm-model", base_url="http://model.invalid", transport=transport)]))
    out = await model_health.probe(NOW)
    assert out["reachable"] is True and out["loaded"] is False and out["down_for_s"] == 0


async def test_the_probe_is_bounded_and_the_default_alert_delay_is_ten_minutes(monkeypatch):
    assert model_health.PROBE_TIMEOUT_S == 2.0, "a probe never holds the status page"
    monkeypatch.delenv("IRA_CARE_MODEL_DOWN_ALERT_S", raising=False)
    assert model_health.down_alert_s() == 600
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_S", "0")
    assert model_health.down_alert_s() == 600, "zero would page on the first blip; the default stands"
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_S", "120")
    assert model_health.down_alert_s() == 120
    assert model_health.alert_due({"reachable": False, "down_for_s": 119}) is False
    assert model_health.alert_due({"reachable": False, "down_for_s": 120}) is True
    assert model_health.alert_due({"reachable": True, "down_for_s": 0}) is False


async def test_the_operations_contact_is_told_once_when_the_model_has_been_down_long_enough(monkeypatch):
    """Failure injection: the model server is gone. Nothing is said for the first ten minutes (a
    restart is normal), then one notice through the same log-only provider as "monitoring paused",
    repeated no sooner than REPEAT_ALERT_S."""
    monkeypatch.setenv("IRA_CARE_MODEL_DOWN_ALERT_S", "600")
    use_model(ChainModel([OllamaModel("gone-model", base_url=UNREACHABLE)]))
    provider = providers.LogOnlyProvider()
    early = await ops.model_status(NOW, provider=provider, alert=True)
    assert early["reachable"] is False and "ops_alert" not in early and provider.log == []
    due = await ops.model_status(NOW + dt.timedelta(minutes=10), provider=provider, alert=True)
    assert due["ops_alert"]["sent"] is True and due["ops_alert"]["kind"] == "model_unreachable"
    assert len(provider.log) == 1 and "gone-model" in provider.log[0][2] and "not answered" in provider.log[0][2]
    again = await ops.model_status(NOW + dt.timedelta(minutes=11), provider=provider, alert=True)
    assert again["ops_alert"]["sent"] is False and len(provider.log) == 1
    # alert=False (the container health check) probes but never pages.
    quiet = await ops.model_status(NOW + dt.timedelta(minutes=40), provider=provider, alert=False)
    assert quiet["reachable"] is False and "ops_alert" not in quiet and len(provider.log) == 1


async def test_the_model_notice_and_the_monitoring_notice_do_not_silence_each_other():
    provider = providers.LogOnlyProvider()
    report = {"jobs": {"care_checkins": {"stale": True}, "care_monitoring": {"stale": False}}}
    assert (await ops.maybe_alert(report, NOW, provider=provider))["sent"] is True
    model = {"name": "gone-model", "reachable": False, "down_for_s": 900}
    assert (await ops.maybe_model_alert(model, NOW, provider=provider))["sent"] is True
    assert len(provider.log) == 2


def test_the_probe_touches_no_safety_module():
    """The probe is for the status page only: nothing on the alert path imports it."""
    import ast
    care = ROOT / "supracloud-jarvis" / "ira" / "care"
    for name in ("escalation", "delivery", "falls", "monitoring", "continuous", "checkin_cycle", "sos", "askfirst"):
        tree = ast.parse((care / f"{name}.py").read_text(encoding="utf-8"))
        imported = {n.name for node in ast.walk(tree) if isinstance(node, ast.Import) for n in node.names}
        imported |= {f"{node.module}.{n.name}" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module for n in node.names}
        assert not any("model_health" in i or "release_health" in i for i in imported), name
