"""Wellness readings the person shares (D-142): the contract, the summary, the sources, and the
wall between them and every alert. Database behaviour: tests/tenancy/test_care_health_db.py."""
from __future__ import annotations

import ast
import datetime as dt
import pathlib

import pytest

from care import capabilities, consent, health, schemas

CARE = pathlib.Path(__file__).resolve().parents[2] / "care"
IRA = CARE.parent
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC).replace(microsecond=0)

#: The modules on the path from a reading to an alert, a message or a report.
ALERT_PATH = ("monitoring", "continuous", "escalation", "askfirst", "falls", "sos", "checkin_cycle", "checkins",
              "delivery", "push", "providers", "reports", "conversation", "talk", "followup", "visits", "overview",
              "repository", "location", "classifier")


def test_every_kind_is_a_consent_kind_and_a_schema_consent_kind():
    for k in health.CONSENT_KINDS:
        assert k in consent.CONSENT_KINDS
        assert k in schemas.CONSENT_KINDS


def test_the_migration_allows_exactly_these_kinds_origins_and_consents():
    sql = (IRA.parent / "postgres" / "125_care_health_readings.sql").read_text()
    for kind in health.KINDS:
        assert f"'{kind}'" in sql
        assert f"'{health.consent_kind(kind)}'" in sql
    for origin in health.ORIGINS:
        assert f"'{origin}'" in sql


@pytest.mark.parametrize("kind,value", [("spo2", 49), ("spo2", 101), ("heart_rate", 20), ("steps", -1), ("sleep_minutes", 1441)])
def test_a_value_out_of_range_is_refused_not_clipped(kind, value):
    with pytest.raises(health.ReadingRefused):
        health.check({"kind": kind, "value": value, "recorded_at": NOW})


def test_unknown_kinds_naive_times_and_future_times_are_refused():
    with pytest.raises(health.ReadingRefused):
        health.check({"kind": "blood_pressure", "value": 120, "recorded_at": NOW})
    with pytest.raises(health.ReadingRefused):
        health.check({"kind": "spo2", "value": 97, "recorded_at": NOW.replace(tzinfo=None)})
    with pytest.raises(health.ReadingRefused):
        health.check({"kind": "spo2", "value": 97, "recorded_at": NOW + dt.timedelta(hours=1)})


def test_a_reading_gets_its_unit_and_period_from_the_kind():
    r = health.check({"kind": "steps", "value": 4200, "recorded_at": NOW})
    assert (r["unit"], r["period"]) == ("count", "day")
    r = health.check({"kind": "spo2", "value": 97, "recorded_at": NOW})
    assert (r["unit"], r["period"]) == ("%", "sample")


def test_where_a_number_came_from_is_named_in_words():
    assert health.origin_label("health_connect", "Samsung Health") == "Samsung Health via Health Connect"
    assert health.origin_label("health_connect", "") == "Health Connect"
    assert health.origin_label("ira_watch") == "IRA watch"
    assert health.origin_label("apple_health") == "Apple Health"


def _c(kind, granted, minutes_ago, revoked=False):
    return {"kind": kind, "granted": granted, "recorded_at": NOW - dt.timedelta(minutes=minutes_ago),
            "revoked_at": NOW if revoked else None}


def test_the_latest_choice_for_each_kind_wins_and_a_revoked_one_is_not_shared():
    rows = [_c("health_share_spo2", True, 30), _c("health_share_spo2", False, 10),
            _c("health_share_steps", True, 5), _c("health_share_sleep_minutes", True, 5, revoked=True),
            _c("activity_sharing", True, 1)]
    assert health.shared_kinds(rows) == {"steps"}


def test_the_summary_shows_only_shared_kinds_with_the_source_and_the_wellness_note():
    day = dt.datetime(2026, 12, 8, 9, tzinfo=UTC)
    rows = [
        {"kind": "spo2", "value": 96, "recorded_at": day, "origin": "ira_watch", "origin_app": ""},
        {"kind": "spo2", "value": 98, "recorded_at": day + dt.timedelta(hours=3), "origin": "health_connect", "origin_app": "Samsung Health"},
        {"kind": "steps", "value": 3100, "recorded_at": day, "origin": "health_connect", "origin_app": "Samsung Health"},
        {"kind": "steps", "value": 4200, "recorded_at": day, "origin": "health_connect", "origin_app": "Samsung Health"},
        {"kind": "heart_rate", "value": 70, "recorded_at": day, "origin": "health_connect", "origin_app": "Samsung Health"},
    ]
    out = health.summarise(rows, {"spo2", "steps"})
    assert out["shared"] == ["spo2", "steps"]
    assert set(out["kinds"]) == {"spo2", "steps"}  # heart rate is not shared, so not shown
    spo2 = out["kinds"]["spo2"]
    assert spo2["daily"] == [{"day": "2026-12-08", "value": 97.0, "low": 96, "high": 98}]
    assert spo2["latest"]["value"] == 98 and spo2["latest"]["source"] == "Samsung Health via Health Connect"
    assert "not for medical use" in spo2["note"]
    assert out["kinds"]["steps"]["daily"] == [{"day": "2026-12-08", "value": 4200}]
    assert "note" not in out["kinds"]["steps"]


def test_the_phone_report_names_its_store_and_the_watch_cannot_pretend_to_be_a_phone():
    ok = schemas.PhoneHealthReport(origin="health_connect", origin_app="Samsung Health",
                                   readings=[{"kind": "spo2", "value": 97, "recorded_at": NOW}])
    assert ok.origin == "health_connect"
    with pytest.raises(Exception):
        schemas.PhoneHealthReport(origin="ira_watch", readings=[{"kind": "spo2", "value": 97, "recorded_at": NOW}])


def test_blood_oxygen_stays_not_available_with_no_clearance_in_the_capabilities():
    spo2 = next(c for c in capabilities.CAPABILITIES if c["key"] == "spo2")
    assert spo2["status"] == capabilities.NOT_AVAILABLE
    assert "no clearance to report it" in spo2["reason"]
    assert "not for medical use" in spo2["reason"]
    assert "spo2" not in capabilities.readings()
    assert "spo2" not in schemas.VITAL_KINDS


# ── The wall: nothing on the alert path reads these readings ─────────────────

def _imports(path: pathlib.Path) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            out.add(node.module or "")
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
    return out


def test_only_the_health_module_and_retention_name_the_table():
    found = set()
    for path in IRA.rglob("*.py"):
        rel = path.relative_to(IRA)
        if rel.parts[0] in ("tests", "scripts") or "__pycache__" in rel.parts:
            continue
        if "care_health_readings" in path.read_text(encoding="utf-8", errors="ignore"):
            found.add(str(rel))
    assert found == {"care/health.py", "care/retention.py"}


def test_no_module_on_the_alert_path_imports_the_health_module():
    offenders = [n for n in ALERT_PATH if (CARE / f"{n}.py").exists() and
                 ({"health", "care.health"} & _imports(CARE / f"{n}.py"))]
    assert offenders == []


def test_the_health_module_calls_no_safety_code():
    imports = _imports(CARE / "health.py")
    assert not ({"sos", "escalation", "askfirst", "falls", "push", "delivery", "checkin_cycle", "monitoring"} & imports)
