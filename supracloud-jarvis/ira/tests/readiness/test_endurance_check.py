"""D-151: the three endurance tests are judged separately, and short results are never added up to a 24-hour one."""
from __future__ import annotations

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("endurance_check", ROOT / "scripts/device/endurance_check.py")
ec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ec)

T0 = "2026-12-13T07:00:00Z"


def report(hours=24.0, pct=62, kills=0, exits=None, gaps=0, charging="false"):
    import datetime as dt
    start = dt.datetime.fromisoformat(T0.replace("Z", "+00:00"))
    return {"diagnostics_started_at": T0, "written_at": (start + dt.timedelta(hours=hours)).isoformat(),
            "battery": {"percent_now": str(pct), "charging_now": charging}, "battery_drain": {"per_hour": 2.1},
            "background_kills_since_start": kills, "app_exits_since_start": exits or {},
            "wear_events": {"dataGaps": gaps, "dataGapHours": 0.0, "serviceStarts": 1}}


def test_a_passes_only_for_a_full_unplugged_day_with_no_kills_or_gaps():
    assert ec.check_a({}, report())["verdict"] == "pass"
    assert ec.check_a({}, report(hours=9))["verdict"] == "incomplete"
    assert ec.check_a({}, report(pct=14))["verdict"] == "fail"
    assert ec.check_a({}, report(kills=1))["verdict"] == "fail"
    assert ec.check_a({}, report(exits={"ANR": 1}))["verdict"] == "fail"
    assert ec.check_a({}, report(gaps=2))["verdict"] == "fail"
    assert ec.check_a({}, report(charging="true"))["verdict"] == "fail"
    assert ec.check_a({}, {})["verdict"] == "incomplete"
    missing = report(); del missing["background_kills_since_start"]
    assert ec.check_a({}, missing)["verdict"] == "incomplete", "a missing field is never assumed good"


def test_a_says_nothing_about_connected_operation():
    assert "says nothing about connected operation" in ec.check_a({}, report())["scope"]


def test_b_needs_every_connected_step_inside_one_server_session():
    steps = {s: "pass" for s in ec.B_STEPS}
    assert ec.check_b({"server_hours": 3, "steps": steps})["verdict"] == "pass"
    assert ec.check_b({"server_hours": 6, "steps": steps})["verdict"] == "fail", "no test server lasts 6 hours"
    assert ec.check_b({"server_hours": 3, "steps": dict(steps, help_acknowledged="fail")})["verdict"] == "fail"
    assert ec.check_b({"server_hours": 3, "steps": dict(steps, sensor_sync="not run")})["verdict"] == "incomplete"
    assert ec.check_b({"server_hours": 3, "steps": {}})["verdict"] == "incomplete"
    assert ec.check_b({"steps": steps})["verdict"] == "incomplete"


def _server(hours=24.2, every_min=5, up=True, hole=None):
    import datetime as dt
    t = dt.datetime.fromisoformat(T0.replace("Z", "+00:00")) - dt.timedelta(minutes=2)
    out, i = [], 0
    while (i * every_min) / 60 <= hours:
        if not (hole and hole[0] <= i * every_min / 60 <= hole[1]):
            out.append({"at": (t + dt.timedelta(minutes=i * every_min)).isoformat(), "up": up})
        i += 1
    return {"samples": out}


def test_c_is_blocked_on_a_ci_runner_however_good_the_short_results_are():
    out = ec.check_c({}, report(), _server(), "ci-runner")
    assert out["verdict"] == "blocked" and "persistent" in out["reasons"][0]


def test_c_passes_only_when_watch_and_server_were_observed_together_for_the_whole_day():
    assert ec.check_c({}, report(), _server(), "persistent")["verdict"] == "pass"
    assert ec.check_c({}, report(), None, "persistent")["verdict"] == "incomplete"
    assert ec.check_c({}, report(), _server(hours=8), "persistent")["verdict"] == "incomplete", "log does not cover the device day"
    assert ec.check_c({}, report(), _server(hole=(10, 11)), "persistent")["verdict"] == "fail", "a hole of an hour"
    flaky = _server()
    for s in flaky["samples"][::20]:
        s["up"] = False
    assert ec.check_c({}, report(), flaky, "persistent")["verdict"] == "fail"
    assert ec.check_c({}, report(kills=2), _server(), "persistent")["verdict"] == "fail", "device failures count too"
    assert ec.check_c({}, report(hours=6), _server(), "persistent")["verdict"] == "incomplete"


def test_short_results_are_not_added_up():
    # A (24 h, offline) plus B (3 h, connected) must not produce a C pass: C needs its own continuous record.
    a, b = ec.check_a({}, report()), ec.check_b({"server_hours": 3, "steps": {s: "pass" for s in ec.B_STEPS}})
    assert a["verdict"] == b["verdict"] == "pass"
    assert ec.check_c({}, report(), None, "ci-runner")["verdict"] == "blocked"
