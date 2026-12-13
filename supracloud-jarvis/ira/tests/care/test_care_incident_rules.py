"""The incident report's pure parts (safety audit R47, R41; D-164): the timeline is every record
with its time, in order, in plain words; the printable page has no script, no style sheet and no
diagnosis; the window setting has a safe default."""
from __future__ import annotations

import datetime as dt
import uuid

from care import incident

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
AID, PID, M1, M2, U1, A1, A2 = (uuid.uuid4() for _ in range(7))


def _bundle(**over) -> dict:
    alert = {"id": AID, "person_id": PID, "kind": "help_requested", "severity": "sos", "status": "resolved",
             "opened_at": T0, "acknowledged_at": T0 + dt.timedelta(minutes=4), "resolved_at": T0 + dt.timedelta(minutes=20),
             "resolution": "Had fallen asleep in the chair; all well.", "outcome": "all_well", "current_tier": 2, "re_escalations": 1,
             "details": {"summary": "Test Person asked for help from the watch.", "via": "button",
                         "seen_on_watch": {"received": (T0 + dt.timedelta(seconds=2)).isoformat(),
                                           "on_the_way": (T0 + dt.timedelta(minutes=4, seconds=1)).isoformat()},
                         "re_escalated_at": (T0 + dt.timedelta(minutes=15)).isoformat()},
             "location_latitude": 51.5, "location_longitude": -0.12, "location_accuracy_m": 12.4, "location_at": T0, "at_home": True,
             "resolved_by_user_id": U1, "resolved_by": "Family"}
    bundle = {
        "alert": alert,
        "person": {"id": PID, "display_name": "Test Person", "preferred_name": "Tess", "timezone": "Europe/London"},
        "attempts": [
            {"id": A1, "tier": 1, "wording_tier": 1, "member_id": M1, "channel": "push", "outcome": "queued", "detail": "", "attempted_at": T0 + dt.timedelta(seconds=5)},
            {"id": A2, "tier": 2, "wording_tier": 2, "member_id": M2, "channel": "sms", "outcome": "logged", "detail": "", "attempted_at": T0 + dt.timedelta(minutes=6)},
            {"id": uuid.uuid4(), "tier": 3, "wording_tier": 3, "member_id": None, "channel": "monitoring_centre", "outcome": "skipped",
             "detail": "no monitoring centre configured", "attempted_at": T0 + dt.timedelta(minutes=12)},
            {"id": uuid.uuid4(), "tier": 1, "wording_tier": 1, "member_id": M1, "channel": "push", "outcome": "queued",
             "detail": "follow-up: has anyone reached Tess?", "attempted_at": T0 + dt.timedelta(minutes=14)},
        ],
        "reports": [
            {"attempt_id": A1, "outcome": "queued", "source": "dispatcher", "recorded_at": T0 + dt.timedelta(seconds=5), "status_rank": 0, "detail": ""},
            {"attempt_id": A1, "outcome": "delivered", "source": "receipt", "recorded_at": T0 + dt.timedelta(seconds=9), "status_rank": 3, "detail": ""},
        ],
        "tickets": [],
        "acknowledgements": [{"alert_id": AID, "member_id": M1, "user_id": U1, "kind": "on_my_way", "note": "", "acknowledged_at": T0 + dt.timedelta(minutes=4)}],
        "members": {M1: {"id": M1, "display_name": "Family", "role": "family", "tier": 1},
                    M2: {"id": M2, "display_name": "Care organisation", "role": "care_organisation", "tier": 2}},
        "users": {U1: "Family Account"},
        "device_events": [{"kind": "help", "status_code": 201, "received_at": T0 - dt.timedelta(seconds=1), "response": {}}],
    }
    bundle.update(over)
    return bundle


def test_the_timeline_is_every_record_with_its_time_in_order_and_in_plain_words():
    events = incident.timeline(_bundle())
    kinds = [e["kind"] for e in events]
    assert kinds == ["watch_event", "opened", "location", "watch_screen", "escalated", "message", "delivery", "acknowledged",
                     "watch_screen", "escalated", "message", "escalated", "call_999_shown", "follow_up_asked", "re_escalated", "resolved"]
    assert [e["at"] for e in events] == sorted(e["at"] for e in events)
    titles = " | ".join(e["title"] for e in events)
    assert "the Help button was pressed" in titles and "Alert opened: asked for help" in titles
    assert "Message to Family by a message to the phone app" in titles and "delivered" in titles
    assert "Family said they were on their way" in titles
    assert 'showed "call 999 now"' in titles and "Raised again" in titles
    assert "Alert closed by Family: outcome all well" in titles
    where = next(e for e in events if e["kind"] == "location")
    assert "51.50000, -0.12000" in where["detail"] and "about 12 m" in where["detail"] and "at home" in where["detail"]


def test_a_system_closed_alert_and_a_cancelled_one_say_so():
    b = _bundle()
    b["alert"] = dict(b["alert"], resolved_by="", resolved_by_user_id=None)
    assert next(e for e in incident.timeline(b) if e["kind"] == "resolved")["title"].startswith("Alert closed by IRA CARE (closed by the system)")
    b["alert"] = dict(b["alert"], status="cancelled", resolution="Cancelled from the watch within the countdown")
    (last,) = [e for e in incident.timeline(b) if e["kind"] == "cancelled"]
    assert last["title"] == "Alert cancelled" and "countdown" in last["detail"]


def test_the_report_carries_the_facts_a_care_home_asks_for():
    r = incident.report(_bundle(), generated_at=T0 + dt.timedelta(hours=1))
    assert r["person_name"] == "Test Person" and r["timezone"] == "Europe/London" and r["words"] == "asked for help"
    assert r["tier_reached"] == 2 and r["re_escalations"] == 1 and r["outcome"] == "all_well"
    assert r["opened_at"] == T0.isoformat() and r["resolved_at"] == (T0 + dt.timedelta(minutes=20)).isoformat()
    assert len(r["events"]) == 16 and r["generated_at"] == (T0 + dt.timedelta(hours=1)).isoformat()


def test_the_printable_page_is_plain_large_type_with_no_script_no_style_sheet_and_local_times():
    page = incident.render_html([incident.report(_bundle())], generated_at=T0 + dt.timedelta(hours=1))
    assert page.startswith("<!DOCTYPE html>") and "<script" not in page.lower() and "<style" not in page.lower()
    assert "font-size: 20px" in page and "Incident report: Test Person" in page
    assert "Saturday 12 December 2026" in page and "03:00:00" in page, "London time in December is UTC"
    assert "Times are shown in the person's time zone (Europe/London)" in page
    assert incident.FOOTER in page and "Generated from IRA CARE records at 12 December 2026, 04:00:00 UTC" in page
    assert "Reached: the people called second. Outcome: all well." in page
    # Words from the record are escaped, never interpreted.
    b = _bundle()
    b["alert"] = dict(b["alert"], resolution="<img src=x onerror=alert(1)> all well")
    page = incident.render_html([incident.report(b)])
    assert "<img" not in page and "&lt;img src=x onerror=alert(1)&gt;" in page


def test_a_period_with_no_closed_alerts_says_so_and_the_window_setting_has_a_safe_default(monkeypatch):
    page = incident.render_html([], period=(dt.date(2026, 11, 1), dt.date(2026, 11, 30)))
    assert "No closed alerts in this period." in page and "between 01 November 2026 and 30 November 2026" in page
    monkeypatch.delenv(incident.EVENT_WINDOW_ENV, raising=False)
    assert incident.event_window_s() == 600
    monkeypatch.setenv(incident.EVENT_WINDOW_ENV, "nonsense")
    assert incident.event_window_s() == 600
    monkeypatch.setenv(incident.EVENT_WINDOW_ENV, "-5")
    assert incident.event_window_s() == 0
    monkeypatch.setenv(incident.EVENT_WINDOW_ENV, "120")
    assert incident.event_window_s() == 120
