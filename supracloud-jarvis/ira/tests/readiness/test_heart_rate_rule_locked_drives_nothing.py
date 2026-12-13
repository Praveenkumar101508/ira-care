"""D-163 (R40): with the heart-rate rule locked, which is the default in every deployment, NO code path acts on
a heart-rate or a blood-oxygen value.

Two checks, in the way `tests/care/test_care_health.py` walls off the wellness readings:

1. Static. Every module in `care/` that compares a heart-rate reading with the carer's range reaches the range
   through `continuous.heart_rate_range` or `continuous.confirmed_outside_range`, the two functions that return
   "no range" while locked. No module on the alert path reads `heart_rate_min` / `heart_rate_max` from the
   settings row by itself, and none names blood oxygen at all.
2. Failure injection. With the environment exactly as a fresh deployment has it (nothing set), a stored range
   and readings far outside it are fed to every rule that mentions a heart rate: nothing fires, the watch is
   told there is no range, and the report says "no range set".
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re

from care import continuous, monitoring, reports, sos

IRA = pathlib.Path(__file__).resolve().parents[2]
CARE = IRA / "care"
UTC = dt.timezone.utc
NOW = dt.datetime(2026, 11, 21, 2, 0, tzinfo=UTC)

#: The modules on the path from a reading to an alert, a message or a report (as test_care_health.py lists them).
ALERT_PATH = ("monitoring", "continuous", "escalation", "askfirst", "falls", "sos", "checkin_cycle", "checkins",
              "delivery", "push", "providers", "reports", "conversation", "talk", "followup", "visits", "overview",
              "repository", "location", "classifier")

#: Reading the carer's range straight off the settings row, e.g. settings["heart_rate_min"] or
#: settings.get("heart_rate_max"). Only `continuous.py` (the gate itself) and `routes.py` (which keeps a stored
#: range untouched while locked, D-149) may do that.
DIRECT_RANGE_READ = re.compile(r"""\bsettings\b\s*(\[\s*['"]heart_rate_(min|max)['"]\s*\]|\.get\(\s*['"]heart_rate_(min|max)['"])""")
MAY_READ_THE_RANGE_DIRECTLY = {"continuous.py", "routes.py"}
GATES = ("continuous.heart_rate_range(", "continuous.confirmed_outside_range(")
BLOOD_OXYGEN = re.compile(r"spo2|blood[_ ]oxygen|oximet", re.I)

SETTINGS = {
    "heart_rate_min": 45, "heart_rate_max": 130, "heart_rate_confirm_readings": 2, "heart_rate_confirm_seconds": 120,
    "no_movement_window_s": 1800, "movement_floor_steps": 20, "reading_upload_interval_s": 60,
    "missed_checkins_before_escalation": 3, "off_wrist_alert_minutes": 30, "battery_alert_percent": 15,
    "sync_alert_minutes": 30, "quiet_start": dt.time(22, 0), "quiet_end": dt.time(7, 0), "night_off_wrist_minutes": 60,
    "ask_first_wait_s": 60,
}
CHECKIN = {"id": "c1", "status": "missed"}


def _hr(value, seconds):
    return {"kind": "heart_rate", "value": value, "recorded_at": NOW + dt.timedelta(seconds=seconds)}


def _default_environment(monkeypatch):
    """A fresh deployment: none of the three settings present (the suite's own unlock is removed)."""
    for name in (continuous.RULE_ENV, continuous.DEPLOYMENT_ENV, continuous.DECISION_ENV):
        monkeypatch.delenv(name, raising=False)


# ── 1. Static: every comparison goes through the gate ────────────────────────

def _care_modules() -> list[pathlib.Path]:
    return sorted(p for p in CARE.glob("*.py") if p.name != "__init__.py")


def test_only_the_gate_and_the_settings_route_read_the_carers_range_directly():
    offenders = sorted(p.name for p in _care_modules()
                       if p.name not in MAY_READ_THE_RANGE_DIRECTLY and DIRECT_RANGE_READ.search(p.read_text(encoding="utf-8")))
    assert offenders == [], f"{offenders} read heart_rate_min/max off the settings row instead of continuous.heart_rate_range"


def test_every_alert_path_module_that_judges_a_heart_rate_uses_the_gate():
    judges = []
    for name in ALERT_PATH:
        path = CARE / f"{name}.py"
        if not path.exists() or name == "continuous":
            continue
        text = path.read_text(encoding="utf-8")
        # A module that compares a heart-rate value with a bound: `< lo`, `> hi`, `_outside(` or the breach rule.
        if re.search(r"heart_rate", text) and re.search(r"(value\s*[<>]\s*(lo|hi|low|high)\b|confirmed_outside_range|heart_rate_range)", text):
            judges.append(name)
            assert any(g in text for g in GATES), f"care/{name}.py judges a heart rate without the lock gate"
    # The modules known to judge a heart rate today; a new one must be added here on purpose.
    assert set(judges) >= {"monitoring", "repository", "sos", "reports"}, judges


def test_the_gate_itself_decides_by_the_environment_only_and_locks_by_default(monkeypatch):
    _default_environment(monkeypatch)
    state = continuous.heart_rate_rule_state()
    assert state.locked is True and "D-163" in state.reason
    assert "heart_rate_rule_locked()" in (CARE / "continuous.py").read_text(encoding="utf-8")
    for fn in ("heart_rate_range", "without_locked_range", "range_refusal"):
        src = (CARE / "continuous.py").read_text(encoding="utf-8")
        body = src[src.index(f"def {fn}("):]
        body = body[:body.index("\ndef ", 1)]
        assert "heart_rate_rule_locked()" in body, f"continuous.{fn} does not consult the lock"


def test_no_module_on_the_alert_path_names_blood_oxygen():
    offenders = [n for n in ALERT_PATH if (CARE / f"{n}.py").exists()
                 and BLOOD_OXYGEN.search((CARE / f"{n}.py").read_text(encoding="utf-8"))]
    assert offenders == [], f"{offenders} name blood oxygen; nothing on the alert path may act on it"


# ── 2. Failure injection: a stored range and readings far outside it, with nothing configured ──

def test_with_nothing_configured_a_stored_range_and_wild_readings_drive_nothing(monkeypatch):
    _default_environment(monkeypatch)
    assert continuous.heart_rate_rule_locked() is True
    wild = [_hr(190, 0), _hr(195, 120), _hr(200, 240), _hr(30, 360), _hr(28, 480)]
    # The arrival rule (care/repository.py::evaluate_arrivals feeds it the stored readings).
    assert continuous.confirmed_outside_range(wild, SETTINGS) is None
    # The missed check-in sensor check.
    obs = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [{"kind": "steps", "value": 50, "recorded_at": NOW}] + wild,
                                             None, [], NOW + dt.timedelta(seconds=500))
    assert [o.kind for o in obs] == [], "the missed check-in judged a heart rate while locked"
    # The watch is told there is no range, so it never uploads an "out of range" sample at once.
    assert sos.watch_settings(SETTINGS) == {"heart_rate_min": None, "heart_rate_max": None, "reading_upload_interval_s": 60}
    # The daily report counts readings but judges none against a range.
    summary = reports.summarise_readings(wild, SETTINGS)
    assert summary["heart_rate_readings"] == 5 and summary["range"] == "no range set" and summary["outside_range"] is None
    # The settings the API would show carry no range and say why.
    shown = continuous.without_locked_range(dict(SETTINGS))
    assert shown["heart_rate_min"] is None and shown["heart_rate_max"] is None and shown["heart_rate_rule"] == "locked"
    assert continuous.range_refusal({"heart_rate_min": 45}) == continuous.LOCKED_MESSAGE


def test_the_same_readings_do_fire_once_a_recorded_decision_unlocks_the_rule(monkeypatch):
    # The failure injection above proves the lock, not a broken rule: unlocked, the same inputs are judged.
    _default_environment(monkeypatch)
    monkeypatch.setenv(continuous.RULE_ENV, "carer")
    monkeypatch.setenv(continuous.DECISION_ENV, "D-TEST")
    wild = [_hr(190, 0), _hr(195, 120), _hr(200, 240)]
    assert continuous.confirmed_outside_range(wild, SETTINGS) is not None
    obs = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [{"kind": "steps", "value": 50, "recorded_at": NOW}] + wild,
                                             None, [], NOW + dt.timedelta(seconds=300))
    assert [o.kind for o in obs] == ["heart_rate_outside_range"]
    assert sos.watch_settings(SETTINGS)["heart_rate_max"] == 130
    assert reports.summarise_readings(wild, SETTINGS)["outside_range"] == 3
