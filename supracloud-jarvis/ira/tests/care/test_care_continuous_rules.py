"""Arrival-time rules (care/continuous.py) and the operations check (care/ops.py)."""
from __future__ import annotations

import datetime as dt

from care import continuous, ops

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 11, 21, 2, 0, tzinfo=UTC)
S = {"heart_rate_min": 45, "heart_rate_max": 130, "heart_rate_confirm_readings": 2, "heart_rate_confirm_seconds": 120}


def _hr(v, seconds):
    return {"kind": "heart_rate", "value": v, "recorded_at": T0 + dt.timedelta(seconds=seconds)}


def test_one_spike_is_ignored():
    assert continuous.confirmed_outside_range([_hr(70, 0), _hr(160, 60)], S) is None


def test_two_in_a_row_over_two_minutes_is_a_breach():
    b = continuous.confirmed_outside_range([_hr(70, 0), _hr(160, 60), _hr(165, 180)], S)
    assert b is not None and b.values == (160.0, 165.0)
    assert "160, 165" in b.summary and "45 to 130" in b.summary and "120 seconds" in b.summary


def test_two_in_a_row_but_too_close_together_is_not_yet_a_breach():
    assert continuous.confirmed_outside_range([_hr(160, 0), _hr(165, 60)], S) is None


def test_a_reading_back_in_range_resets_the_run():
    assert continuous.confirmed_outside_range([_hr(160, 0), _hr(165, 130), _hr(80, 200)], S) is None


def test_low_values_count_too_and_an_unset_range_is_no_rule():
    assert continuous.confirmed_outside_range([_hr(35, 0), _hr(38, 150)], S) is not None
    assert continuous.confirmed_outside_range([_hr(35, 0), _hr(38, 150)], dict(S, heart_rate_min=None, heart_rate_max=None)) is None
    only_low = dict(S, heart_rate_max=None)
    assert continuous.confirmed_outside_range([_hr(200, 0), _hr(200, 150)], only_low) is None
    assert continuous.confirmed_outside_range([_hr(30, 0), _hr(30, 150)], only_low) is not None


def test_other_kinds_and_order_do_not_matter():
    readings = [_hr(165, 180), {"kind": "steps", "value": 0, "recorded_at": T0}, _hr(160, 60), _hr(70, 0)]
    assert continuous.confirmed_outside_range(readings, S) is not None


def test_movement_since_unknown_is_none():
    assert continuous.movement_since([], T0) is None
    assert continuous.movement_since([{"kind": "steps", "value": 3, "recorded_at": T0 + dt.timedelta(minutes=1)}], T0) == 3


def test_ops_assess_flags_a_stale_or_missing_job():
    now = T0
    fresh = {"care_checkins": now - dt.timedelta(seconds=30), "care_monitoring": now - dt.timedelta(seconds=90)}
    assert ops.assess(fresh, now)["monitoring_paused"] is False
    stale = dict(fresh, care_monitoring=now - dt.timedelta(minutes=6))
    r = ops.assess(stale, now)
    assert r["monitoring_paused"] is True and r["jobs"]["care_monitoring"]["stale"] is True
    assert r["jobs"]["care_checkins"]["stale"] is False
    assert ops.assess({"care_checkins": None, "care_monitoring": now}, now)["monitoring_paused"] is True


# ── The pilot lock (D-148) ───────────────────────────────────────────────────

def _clean_env(monkeypatch):
    for name in ("IRA_CARE_HEART_RATE_RULE", "IRA_CARE_DEPLOYMENT", "IRA_CARE_HEART_RATE_RULE_DECISION"):
        monkeypatch.delenv(name, raising=False)


def test_the_rule_is_locked_by_default_in_a_standard_deployment_too(monkeypatch):
    # D-163 (was: "off by default in a standard deployment" under D-149). The default is locked EVERYWHERE:
    # nothing configured, `carer` alone, or `standard` named explicitly all lock the rule.
    _clean_env(monkeypatch)
    state = continuous.heart_rate_rule_state()
    assert state.locked is True and "not set" in state.reason and "standard deployment" in state.reason
    assert continuous.heart_rate_range(S) == (None, None), "a stored range drives nothing by default"
    shown = continuous.without_locked_range(dict(S))
    assert shown["heart_rate_min"] is None and shown["heart_rate_max"] is None and shown["heart_rate_rule"] == "locked"
    assert continuous.range_refusal(S) == continuous.LOCKED_MESSAGE
    for word in ("carer", "", "  CARER "):
        monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", word)
        assert continuous.heart_rate_rule_locked() is True, f"{word!r} without a decision must lock"
    monkeypatch.setenv("IRA_CARE_DEPLOYMENT", "standard")
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "carer")
    state = continuous.heart_rate_rule_state()
    assert state.locked is True and "IRA_CARE_HEART_RATE_RULE_DECISION" in state.reason


def test_only_carer_with_a_recorded_decision_unlocks_the_rule_in_a_standard_deployment(monkeypatch):
    # D-163: the one way to run the rule is the same in every deployment: the word AND the decision.
    _clean_env(monkeypatch)
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "carer")
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE_DECISION", "   ")
    assert continuous.heart_rate_rule_locked() is True, "a blank decision is no decision"
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE_DECISION", "D-999")
    state = continuous.heart_rate_rule_state()
    assert state.locked is False and "D-999" in state.reason and "standard deployment" in state.reason
    assert state.mode == "carer"
    assert continuous.heart_rate_range(S) == (45, 130)
    assert continuous.without_locked_range(dict(S)) == S, "an unlocked response is exactly what it was"
    assert continuous.range_refusal(S) is None
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "  CARER ")
    assert continuous.heart_rate_rule_locked() is False, "the word is read without case or spaces"
    monkeypatch.setenv("IRA_CARE_DEPLOYMENT", "standard")
    assert continuous.heart_rate_rule_locked() is False
    monkeypatch.delenv("IRA_CARE_HEART_RATE_RULE")
    assert continuous.heart_rate_rule_locked() is True, "a decision without the word is not enough either"


def test_an_unrecognised_rule_value_locks_rather_than_runs(monkeypatch):
    # D-149: a typo must not silently run an unreviewed physiological rule.
    _clean_env(monkeypatch)
    for word in ("  LOCKED ", "locked", "lokced", "off", "false", "disabled", "0", "carer;"):
        monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", word)
        assert continuous.heart_rate_rule_locked() is True, word


def test_a_pilot_deployment_starts_locked_unless_a_recorded_decision_unlocks_it(monkeypatch):
    # D-149: the pilot cannot start with the rule running by accident.
    _clean_env(monkeypatch)
    monkeypatch.setenv("IRA_CARE_DEPLOYMENT", "pilot")
    state = continuous.heart_rate_rule_state()
    assert state.locked and "not set" in state.reason, "pilot with nothing set"
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "carer")
    state = continuous.heart_rate_rule_state()
    assert state.locked and "IRA_CARE_HEART_RATE_RULE_DECISION" in state.reason, "carer alone is not enough"
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE_DECISION", "   ")
    assert continuous.heart_rate_rule_locked() is True, "a blank decision is no decision"
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE_DECISION", "D-999")
    state = continuous.heart_rate_rule_state()
    assert state.locked is False and "D-999" in state.reason and state.mode == "carer"
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "locked")
    assert continuous.heart_rate_rule_locked() is True, "locked beats a decision"
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "lokced")
    assert continuous.heart_rate_rule_locked() is True


def test_an_unreadable_deployment_name_is_treated_as_a_pilot(monkeypatch):
    # An unknown IRA_CARE_DEPLOYMENT is not "standard": it fails to the safe side.
    _clean_env(monkeypatch)
    for name in ("PILOT", "pilot ", "trial", "care-home-pilot", "prod?"):
        monkeypatch.setenv("IRA_CARE_DEPLOYMENT", name)
        monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "carer")
        assert continuous.heart_rate_rule_locked() is True, name


def test_a_locked_state_is_reported_once_and_never_raises(monkeypatch, caplog):
    _clean_env(monkeypatch)
    continuous._warned.clear()
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "lokced")
    with caplog.at_level("WARNING", logger="ira.care.continuous"):
        for _ in range(3):
            continuous.heart_rate_rule_state()
    assert len([r for r in caplog.records if "failing safe" in r.getMessage()]) == 1
    assert continuous.heart_rate_rule_state().reason.startswith("unrecognised")


def test_a_locked_rule_takes_no_range_and_a_stored_range_drives_nothing(monkeypatch):
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "locked")
    breach_readings = [_hr(70, 0), _hr(160, 60), _hr(165, 180)]
    assert continuous.confirmed_outside_range(breach_readings, S) is None, "a stored range is ignored"
    assert continuous.heart_rate_range(S) == (None, None)
    shown = continuous.without_locked_range(dict(S))
    assert shown["heart_rate_min"] is None and shown["heart_rate_max"] is None
    assert shown["heart_rate_rule"] == "locked", "the screen is told why the range is gone"
    assert shown["heart_rate_confirm_readings"] == 2, "only the range is hidden"
    assert continuous.without_locked_range({}) == {}
    assert continuous.range_refusal({"heart_rate_min": 45}) == continuous.LOCKED_MESSAGE
    assert continuous.range_refusal({"heart_rate_max": 130}) == continuous.LOCKED_MESSAGE
    assert continuous.range_refusal({"heart_rate_min": None, "heart_rate_max": None, "ack_wait_minutes": 5}) is None
    assert "locked" in continuous.LOCKED_MESSAGE and "IRA_CARE_HEART_RATE_RULE" in continuous.LOCKED_MESSAGE
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "carer")
    monkeypatch.delenv("IRA_CARE_HEART_RATE_RULE_DECISION", raising=False)
    assert continuous.confirmed_outside_range(breach_readings, S) is None, "carer alone does not unlock (D-163)"
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE_DECISION", "D-TEST")
    assert continuous.confirmed_outside_range(breach_readings, S) is not None, "unlocked by a recorded decision"


# ── Poor signal (D-163, R14) ────────────────────────────────────────────────────

def _poor(v, seconds):
    return dict(_hr(v, seconds), quality="poor")


def test_a_poor_signal_reading_is_never_counted_by_the_rule_even_when_unlocked():
    # Two good readings outside the range over two minutes are a breach; mark either poor and it is not.
    assert continuous.confirmed_outside_range([_hr(70, 0), _hr(160, 60), _hr(165, 180)], S) is not None
    assert continuous.confirmed_outside_range([_hr(70, 0), _poor(160, 60), _hr(165, 180)], S) is None
    assert continuous.confirmed_outside_range([_hr(70, 0), _hr(160, 60), _poor(165, 180)], S) is None
    assert continuous.confirmed_outside_range([_poor(160, 0), _poor(165, 180), _poor(170, 300)], S) is None
    # A poor reading does not end the run either: it is simply not there.
    b = continuous.confirmed_outside_range([_hr(160, 0), _poor(70, 60), _hr(165, 180)], S)
    assert b is not None and b.values == (160.0, 165.0)


def test_only_the_sensors_own_word_poor_takes_a_reading_out():
    assert continuous.poor_signal({"kind": "heart_rate", "value": 160, "quality": "poor"}) is True
    for q in ("ok", "unknown", None, "", "POOR", "bad"):
        assert continuous.poor_signal({"kind": "heart_rate", "value": 160, "quality": q}) is False, q
    assert continuous.poor_signal({"kind": "heart_rate", "value": 160}) is False
    assert continuous.READING_QUALITIES == ("ok", "poor", "unknown")
    readings = [dict(_hr(160, 0), quality="ok"), dict(_hr(165, 180), quality="unknown")]
    assert continuous.confirmed_outside_range(readings, S) is not None, "ok and unknown readings count as before"
