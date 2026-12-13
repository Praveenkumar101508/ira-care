"""The safety rules, the provider interface and the alert wording (phase 4)."""
from __future__ import annotations

import asyncio
import datetime as dt

import pytest

from care import escalation, monitoring, providers

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 11, 21, 10, 0, tzinfo=UTC)
SETTINGS = {
    "no_movement_window_s": 180, "movement_floor_steps": 1, "heart_rate_min": None, "heart_rate_max": None,
    "missed_checkins_before_escalation": 3, "off_wrist_alert_minutes": 30, "battery_alert_percent": 15,
    "sync_alert_minutes": 30, "quiet_start": dt.time(22, 0), "quiet_end": dt.time(7, 0),
    "night_off_wrist_minutes": 60, "ask_first_wait_s": 60, "heart_rate_confirm_readings": 2,
    "heart_rate_confirm_seconds": 120,
}
CHECKIN = {"id": "c1", "status": "missed"}


def _r(kind, value, minutes_ago):
    return {"kind": kind, "value": value, "recorded_at": NOW - dt.timedelta(minutes=minutes_ago)}


def test_no_answer_and_no_movement_is_an_sos():
    obs = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [_r("steps", 0, 1), _r("steps", 0, 2)], None, [], NOW)
    assert [o.kind for o in obs] == ["no_answer_no_movement"]
    assert obs[0].severity == "sos" and obs[0].checkin_id == "c1"
    assert monitoring.no_diagnosis_words(obs[0].summary)


def test_movement_above_the_floor_is_not_an_sos_and_unknown_is_not_zero():
    moving = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [_r("steps", 12, 1)], None, [], NOW)
    assert not moving
    unknown = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [], None, [], NOW)
    assert not unknown, "no reading at all is unknown, never treated as no movement"
    old = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [_r("steps", 0, 10)], None, [], NOW)
    assert not old, "a reading outside the window says nothing about the window"


def test_heart_rate_is_judged_only_against_the_carers_range():
    readings = [_r("steps", 20, 1), _r("heart_rate", 150, 1)]
    none = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, readings, None, [], NOW)
    assert not none, "no range set means no heart-rate rule"
    ranged = dict(SETTINGS, heart_rate_min=45, heart_rate_max=130)
    obs = monitoring.evaluate_missed_checkin(CHECKIN, ranged, readings, None, [], NOW)
    assert [o.kind for o in obs] == ["heart_rate_outside_range"] and "150" in obs[0].summary and "130" in obs[0].summary
    low = monitoring.evaluate_missed_checkin(CHECKIN, ranged, [_r("steps", 20, 1), _r("heart_rate", 40, 1)], None, [], NOW)
    assert low and low[0].kind == "heart_rate_outside_range"
    fine = monitoring.evaluate_missed_checkin(CHECKIN, ranged, [_r("steps", 20, 1), _r("heart_rate", 72, 1)], None, [], NOW)
    assert not fine


def test_off_the_wrist_during_the_check_is_an_sos():
    obs = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [_r("steps", 20, 1), _r("on_wrist", 0, 1)], None, [], NOW)
    assert [o.kind for o in obs] == ["off_wrist_during_check"]
    worn = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [_r("steps", 20, 1), _r("on_wrist", 1, 1)],
                                              {"on_wrist": False}, [], NOW)
    assert not worn, "a fresh reading outranks the device's last state"


def test_three_misses_in_a_row_with_normal_readings_is_urgent():
    recent = [{"status": "missed"}] * 3
    obs = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [_r("steps", 20, 1)], None, recent, NOW)
    assert [o.kind for o in obs] == ["missed_checkins"] and obs[0].severity == "urgent"
    two = monitoring.evaluate_missed_checkin(CHECKIN, SETTINGS, [_r("steps", 20, 1)], None, recent[:2], NOW)
    assert not two


def test_device_notices_in_the_day_and_silence_at_night():
    device = {"status": "paired", "on_wrist": False, "battery_percent": 10, "background_sensor_permission": False,
              "last_sync_at": NOW - dt.timedelta(minutes=45)}
    obs = monitoring.evaluate_device(device, SETTINGS, "UTC", NOW, off_wrist_since=NOW - dt.timedelta(minutes=40))
    assert sorted(o.kind for o in obs) == ["low_battery", "no_sync", "off_wrist", "sensor_permission_off"]
    assert all(o.severity == "notice" for o in obs)
    night = dt.datetime(2026, 11, 21, 23, 30, tzinfo=UTC)
    quiet_device = dict(device, last_sync_at=night, battery_percent=50, background_sensor_permission=True)
    short = monitoring.evaluate_device(quiet_device, SETTINGS, "UTC", night, off_wrist_since=night - dt.timedelta(minutes=40))
    assert not short, "off the wrist at night for a while is normal (the watch is charging)"
    long = monitoring.evaluate_device(quiet_device, SETTINGS, "UTC", night, off_wrist_since=night - dt.timedelta(hours=2))
    assert [o.kind for o in long] == ["off_wrist_night"] and long[0].severity == "notice", \
        "off the wrist all night is a notice for the carer, never an SOS"
    unpaired = monitoring.evaluate_device(dict(device, status="revoked"), SETTINGS, "UTC", NOW,
                                          off_wrist_since=NOW - dt.timedelta(hours=1))
    assert not unpaired


def test_alert_wording_describes_and_never_diagnoses():
    person = {"display_name": "Test Person"}
    for kind, severity in (("no_answer_no_movement", "sos"), ("heart_rate_outside_range", "sos"),
                           ("missed_checkins", "urgent"), ("help_requested", "sos"), ("low_battery", "notice")):
        alert = {"kind": kind, "severity": severity, "id": "a", "details": {"summary": "Observed: something."}}
        for tier in (1, 2, 3):
            title, body = escalation.alert_text(person, alert, tier)
            assert "Test Person" in title or "Test Person" in body
            assert monitoring.no_diagnosis_words(title + body)
            if severity != "notice":
                assert "I'm on my way" in body
                assert ("call 999 now" in body) is (tier >= 3)


def test_the_system_never_dials_the_emergency_services():
    for number in ("999", "112", "911", "0999", "000"):
        with pytest.raises(providers.EmergencyNumberRefused):
            providers.assert_not_emergency_number(number)
        with pytest.raises(providers.EmergencyNumberRefused):
            asyncio.run(providers.LogOnlyProvider().call(number, "hello"))
    tw = providers.TwilioProvider("sid", "token", "+440000000009")
    with pytest.raises(providers.EmergencyNumberRefused):
        asyncio.run(tw.send_sms("999", "x"))
    providers.assert_not_emergency_number("+440000000001")


def test_the_default_provider_logs_and_sends_nothing():
    p = providers.provider_from_env({})
    assert isinstance(p, providers.LogOnlyProvider) and p.configured is False
    d = asyncio.run(p.send_sms("+440000000001", "test"))
    assert d.outcome == "logged" and p.log == [("sms", "+440000000001", "test")]
    assert providers.monitoring_centre_from_env({}).configured is False


def test_the_paid_adapter_is_off_unless_every_key_is_set():
    partial = {"IRA_CARE_TWILIO_ACCOUNT_SID": "sid", "IRA_CARE_TWILIO_AUTH_TOKEN": "tok"}
    assert isinstance(providers.provider_from_env(partial), providers.LogOnlyProvider)
    full = dict(partial, IRA_CARE_TWILIO_FROM="+440000000009")
    assert isinstance(providers.provider_from_env(full), providers.TwilioProvider)


def test_circle_roles_map_to_tiers():
    assert escalation.tier_for_role("family") == 1 and escalation.tier_for_role("carer") == 1
    assert escalation.tier_for_role("care_organisation") == 2


def test_a_locked_heart_rate_rule_judges_nothing_at_a_missed_checkin(monkeypatch):
    # D-148: with the rule locked a stored range is as if unset; every other rule still runs.
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "locked")
    ranged = dict(SETTINGS, heart_rate_min=45, heart_rate_max=130)
    readings = [_r("steps", 20, 1), _r("heart_rate", 150, 1)]
    assert [o.kind for o in monitoring.evaluate_missed_checkin(CHECKIN, ranged, readings, None, [], NOW)] == []
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE", "carer")
    monkeypatch.delenv("IRA_CARE_HEART_RATE_RULE_DECISION", raising=False)
    assert [o.kind for o in monitoring.evaluate_missed_checkin(CHECKIN, ranged, readings, None, [], NOW)] == [], \
        "D-163: carer without a recorded decision stays locked"
    monkeypatch.setenv("IRA_CARE_HEART_RATE_RULE_DECISION", "D-TEST")
    assert [o.kind for o in monitoring.evaluate_missed_checkin(CHECKIN, ranged, readings, None, [], NOW)] == ["heart_rate_outside_range"]


def test_alert_text_tells_the_reader_what_to_do_for_each_kind():
    """R28: one plain instruction per kind, after what was observed and where; it describes, never diagnoses."""
    person = {"display_name": "Test Person", "preferred_name": "Tess"}
    expected = {
        "help_requested": "Go to Tess or call them now.",
        "suspected_fall": "Go to Tess; do not move them if they are hurt; if they cannot get up, get emergency help to them.",
        "no_answer_no_movement": "Go to Tess or call them now.",
        "heart_rate_outside_range": "Please check Tess is all right, in person or by phone.",
        "missed_checkins": "Please check Tess is all right.",
        "off_wrist_during_check": "Please check Tess is all right.",
        "low_battery": "Please charge or check the watch.",
        "no_sync": "Please charge or check the watch.",
        "watch_unpaired": "Please pair the watch again when you are with Tess.",
    }
    for kind, line in expected.items():
        severity = "notice" if kind in ("low_battery", "no_sync", "watch_unpaired") else "urgent" if kind in ("missed_checkins", "off_wrist_during_check") else "sos"
        alert = {"kind": kind, "severity": severity, "id": "a", "details": {"summary": "Observed: something."}}
        for tier in (1, 2, 3):
            title, body = escalation.alert_text(person, alert, tier)
            assert line in body, (kind, body)
            # Help from the watch has its own first sentence; every other kind keeps the summary it was given.
            seen = "Test Person asked for help from the watch." if kind == "help_requested" else "Observed: something."
            assert body.index(seen) < body.index(line), "what was seen comes before what to do"
            assert monitoring.no_diagnosis_words(title + body)
    # A kind with no instruction of its own gets the general one, never nothing.
    _t, body = escalation.alert_text(person, {"kind": "some_new_kind", "severity": "sos", "id": "a", "details": {"summary": "S."}}, 1)
    assert "Please check Tess is all right." in body
    assert escalation.what_to_do("suspected_fall", "Tess") == expected["suspected_fall"]


# ── Safety audit R1, R8, R17, R18: the server notices when IRA is offline (D-154) ───────────

#: A settings row as migration 127 leaves it: every new column at its default.
SETTINGS_127 = dict(SETTINGS, offline_alert_minutes=10, offline_alert_severity="urgent", auto_resolve_offline=False,
                    battery_warn_percent=30, battery_alert_severity="urgent", connectivity_alert_minutes=30)
QUIET_WATCH = {"status": "paired", "on_wrist": True, "battery_percent": 80, "background_sensor_permission": True}


def _silent(minutes, **more):
    return dict(QUIET_WATCH, last_sync_at=NOW - dt.timedelta(minutes=minutes), **more)


def test_a_watch_silent_past_the_offline_limit_is_an_urgent_alert_in_the_persons_name():
    """R1: 'IRA offline' reaches staff as well as family, with the words the audit asked for."""
    quiet = monitoring.evaluate_device(_silent(9), SETTINGS_127, "UTC", NOW, person_name="Tess")
    assert quiet == [], "under the limit nothing is said"
    obs = monitoring.evaluate_device(_silent(11), SETTINGS_127, "UTC", NOW, person_name="Tess")
    assert [o.kind for o in obs] == ["watch_offline"] and obs[0].severity == "urgent"
    assert obs[0].summary == "IRA is offline on Tess's watch: nothing has been heard from it for 11 minutes."
    assert obs[0].details == {"minutes": 11, "limit": 10, "last_sync_at": _silent(11)["last_sync_at"].isoformat()}
    assert monitoring.no_diagnosis_words(obs[0].summary)
    # The severity is the person's setting: a carer may make it a notice for one person.
    soft = monitoring.evaluate_device(_silent(11), dict(SETTINGS_127, offline_alert_severity="notice"), "UTC", NOW)
    assert soft[0].severity == "notice" and soft[0].summary.startswith("IRA is offline on the watch:")
    # It is raised at night too: a watch that has gone quiet is not a charging watch.
    night = dt.datetime(2026, 11, 21, 23, 30, tzinfo=UTC)
    at_night = monitoring.evaluate_device(dict(QUIET_WATCH, last_sync_at=night - dt.timedelta(minutes=15)),
                                          SETTINGS_127, "UTC", night)
    assert [o.kind for o in at_night] == ["watch_offline"]


def test_the_demo_seeds_sample_watch_is_never_offline():
    """The sample watch never reports (care/sample_data.py): silence from it is not a person
    without IRA, so none of the silence rules fire for it; the battery rules still would."""
    from care import sample_data
    now = dt.datetime(2026, 3, 3, 11, 0, tzinfo=dt.timezone.utc)
    settings = dict(SETTINGS, offline_alert_minutes=10, sync_alert_minutes=30, connectivity_alert_minutes=30)
    device = {"status": "paired", "battery_percent": 82, "background_sensor_permission": True, "app_version": sample_data.SAMPLE_APP_VERSION,
              "last_sync_at": now - dt.timedelta(hours=5), "connectivity_lost_at": now - dt.timedelta(hours=5),
              "network": "none"}
    assert monitoring.evaluate_device(device, settings, "Europe/London", now) == []
    real = dict(device, app_version="1.4.0")
    kinds = {o.kind for o in monitoring.evaluate_device(real, settings, "Europe/London", now)}
    assert kinds == {monitoring.WATCH_OFFLINE, monitoring.CONNECTIVITY_FAILURE}


def test_the_old_no_sync_notice_is_kept_but_not_raised_beside_the_offline_alert_for_the_same_silence():
    """One silent watch, one alert: `no_sync` (30 minutes, a notice) still exists for a person
    whose offline limit is longer than the sync limit, and is shadowed otherwise."""
    both_due = monitoring.evaluate_device(_silent(45), SETTINGS_127, "UTC", NOW)
    assert [o.kind for o in both_due] == ["watch_offline"], "the urgent alert covers the silence; no second notice"
    longer = dict(SETTINGS_127, offline_alert_minutes=60)
    assert [o.kind for o in monitoring.evaluate_device(_silent(45), longer, "UTC", NOW)] == ["no_sync"]
    assert [o.kind for o in monitoring.evaluate_device(_silent(61), longer, "UTC", NOW)] == ["watch_offline"]
    # A settings mapping from before migration 127 behaves as before it (the stored row always has the columns).
    assert [o.kind for o in monitoring.evaluate_device(_silent(45), SETTINGS, "UTC", NOW)] == ["no_sync"]


def test_two_battery_levels_and_the_second_reaches_staff():
    """R8: 31 -> 29 -> 14 %: a warning notice, then the urgent alert; charging suppresses both."""
    def battery(pct, **more):
        return monitoring.evaluate_device(dict(QUIET_WATCH, last_sync_at=NOW, battery_percent=pct, **more),
                                          SETTINGS_127, "UTC", NOW)
    assert battery(31) == []
    warn = battery(29)
    assert [(o.kind, o.severity) for o in warn] == [("low_battery_warning", "notice")]
    assert warn[0].summary == "The watch battery is at 29 % (warning under 30 %)."
    low = battery(14)
    assert [(o.kind, o.severity) for o in low] == [("low_battery", "urgent")], "not the warning as well"
    assert low[0].summary == "The watch battery is at 14 % (alert under 15 %)."
    assert battery(14, charging=True) == [] and battery(29, charging=True) == [], "on the charger: no battery alert"
    assert [o.kind for o in battery(14, charging=False)] == ["low_battery"]
    soft = monitoring.evaluate_device(dict(QUIET_WATCH, last_sync_at=NOW, battery_percent=14),
                                      dict(SETTINGS_127, battery_alert_severity="notice"), "UTC", NOW)
    assert soft[0].severity == "notice", "a carer may keep the old notice for one person"
    old_row = monitoring.evaluate_device(dict(QUIET_WATCH, last_sync_at=NOW, battery_percent=14), SETTINGS, "UTC", NOW)
    assert [(o.kind, o.severity) for o in old_row] == [("low_battery", "notice")], "a pre-127 mapping behaves as before"


def test_no_network_or_no_sim_for_too_long_is_a_connectivity_notice():
    """R17: distinct from silence: the watch is reporting, and says it has no way out."""
    lost = NOW - dt.timedelta(minutes=31)
    obs = monitoring.evaluate_device(dict(QUIET_WATCH, last_sync_at=NOW, network="none", connectivity_lost_at=lost),
                                     SETTINGS_127, "UTC", NOW)
    assert [(o.kind, o.severity) for o in obs] == [("connectivity_failure", "notice")]
    assert obs[0].summary == ("The watch has reported no mobile network for 31 minutes (notice after 30): "
                              "it may not be able to send an alert when it is away from Wi-Fi.")
    no_sim = monitoring.evaluate_device(dict(QUIET_WATCH, last_sync_at=NOW, network="wifi", sim_state="absent",
                                             connectivity_lost_at=lost), SETTINGS_127, "UTC", NOW)
    assert [o.kind for o in no_sim] == ["connectivity_failure"] and "no SIM" in no_sim[0].summary
    recent = monitoring.evaluate_device(dict(QUIET_WATCH, last_sync_at=NOW, network="none",
                                             connectivity_lost_at=NOW - dt.timedelta(minutes=10)), SETTINGS_127, "UTC", NOW)
    assert recent == [], "under the limit: a lift or a tunnel is not a failure"
    fine = monitoring.evaluate_device(dict(QUIET_WATCH, last_sync_at=NOW, network="cellular", sim_state="ready",
                                           connectivity_lost_at=None), SETTINGS_127, "UTC", NOW)
    assert fine == []


def test_many_watches_silent_within_the_window_is_one_fleet_event():
    """R18: three watches that went quiet within fifteen minutes of each other (the home's Wi-Fi or
    power); two, or three spread over an hour, are not."""
    t = NOW - dt.timedelta(hours=1)
    m = lambda n: t + dt.timedelta(minutes=n)  # noqa: E731
    cluster = monitoring.fleet_offline_cluster([m(0), m(5), m(12), m(40)], threshold=3, window_minutes=15)
    assert cluster == [m(0), m(5), m(12)]
    assert monitoring.fleet_offline_cluster([m(0), m(5)], threshold=3, window_minutes=15) is None
    assert monitoring.fleet_offline_cluster([m(0), m(20), m(40)], threshold=3, window_minutes=15) is None
    assert monitoring.fleet_offline_cluster([m(15), m(40), m(0), m(7)], threshold=3, window_minutes=15) == [m(0), m(7), m(15)], \
        "order of arrival does not matter; the window is inclusive; the straggler at 40 is not in it"
    assert monitoring.fleet_offline_cluster([], threshold=3, window_minutes=15) is None
    summary = monitoring.fleet_offline_summary(["Ann", "Bert", "Cara"], window_minutes=15)
    assert summary == ("IRA is offline on 3 watches at once (Ann, Bert, Cara): nothing has been heard from them "
                       "and they went quiet within 15 minutes of each other. This may be the home's Wi-Fi or power.")
    assert monitoring.no_diagnosis_words(summary)
