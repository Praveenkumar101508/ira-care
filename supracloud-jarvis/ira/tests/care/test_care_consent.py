"""Who may read transcripts (care/consent.py)."""
from __future__ import annotations

import datetime as dt

import pytest

from care import consent


def _row(kind, granted, at, revoked=None, months=None):
    return {"kind": kind, "granted": granted,
            "recorded_at": dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(days=at),
            "revoked_at": revoked, "retention_months": months}


def test_no_consent_means_no_transcripts_for_anyone():
    for role in ("family", "carer", "clinician", "care_organisation"):
        assert not consent.may_read_transcripts(role, [])


def test_not_in_the_circle_means_no_transcripts_even_with_every_consent():
    rows = [_row(k, True, 1) for k in consent.CONSENT_KINDS]
    assert not consent.may_read_transcripts(None, rows)
    assert not consent.may_read_transcripts("administrator", rows)


@pytest.mark.parametrize("role,kind", [
    ("family", "transcripts_family"),
    ("carer", "transcripts_carer"),
    ("clinician", "transcripts_carer"),
    ("care_organisation", "transcripts_organisation"),
])
def test_each_role_needs_its_own_consent_kind(role, kind):
    assert consent.may_read_transcripts(role, [_row(kind, True, 1)])
    others = [_row(k, True, 1) for k in consent.CONSENT_KINDS if k != kind]
    assert not consent.may_read_transcripts(role, others)


def test_the_latest_record_wins():
    rows = [_row("transcripts_family", True, 1), _row("transcripts_family", False, 5)]
    assert not consent.may_read_transcripts("family", rows)
    rows.append(_row("transcripts_family", True, 9))
    assert consent.may_read_transcripts("family", rows)


def test_a_revoked_grant_is_not_a_grant():
    now = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc)
    assert not consent.may_read_transcripts("family", [_row("transcripts_family", True, 1, revoked=now)])


def test_retention_defaults_to_twelve_months_and_follows_the_latest_record():
    assert consent.retention_months([]) == 12
    rows = [_row("data_retention", True, 1, months=24)]
    assert consent.retention_months(rows) == 24
    rows.append(_row("data_retention", True, 2, months=6))
    assert consent.retention_months(rows) == 6
    rows.append(_row("data_retention", True, 3, revoked=dt.datetime(2026, 7, 1, tzinfo=dt.timezone.utc), months=36))
    assert consent.retention_months(rows) == 12


# ── Consent before activation, and who gave it (131, D-157) ─────────────────

def test_monitoring_is_a_consent_kind_and_is_current_only_when_granted_and_not_revoked():
    assert "monitoring" in consent.CONSENT_KINDS
    assert not consent.monitoring_consent_current([])
    assert not consent.monitoring_consent_current([_row("transcripts_family", True, 1), _row("activity_sharing", True, 1)])
    assert consent.monitoring_consent_current([_row("monitoring", True, 1)])
    assert not consent.monitoring_consent_current([_row("monitoring", False, 1)])
    withdrawn = _row("monitoring", True, 1, revoked=dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc))
    assert not consent.monitoring_consent_current([withdrawn])
    # The latest record wins: withdrawn then given again is current; given then declined is not.
    assert consent.monitoring_consent_current([withdrawn, _row("monitoring", True, 5)])
    assert not consent.monitoring_consent_current([_row("monitoring", True, 1), _row("monitoring", False, 5)])


def test_the_authority_follows_granted_by_unless_the_client_says():
    assert consent.default_authority("person") == "person"
    assert consent.default_authority("legal_representative") == "other_legal_representative"
    assert consent.default_authority("legal_representative", "lasting_power_of_attorney") == "lasting_power_of_attorney"
    assert consent.default_authority("legal_representative", "court_deputy") == "court_deputy"
    assert set(consent.DEFAULT_AUTHORITY.values()) <= set(consent.AUTHORITIES)


@pytest.mark.parametrize("granted_by,authority,conflict", [
    ("person", None, False), ("person", "person", False),
    ("person", "lasting_power_of_attorney", True), ("person", "court_deputy", True),
    ("legal_representative", None, False), ("legal_representative", "lasting_power_of_attorney", False),
    ("legal_representative", "other_legal_representative", False), ("legal_representative", "person", True),
])
def test_the_person_and_a_representative_cannot_be_confused(granted_by, authority, conflict):
    assert bool(consent.authority_conflict(granted_by, authority)) is conflict


def test_the_consent_schema_carries_the_authority_and_refuses_a_contradiction():
    from care import schemas
    rec = schemas.ConsentRecord(kind="monitoring", granted=True, granted_by="legal_representative",
                                authority="lasting_power_of_attorney", authority_reference="LPA 7000-1234-5678")
    assert rec.authority == "lasting_power_of_attorney" and rec.authority_reference == "LPA 7000-1234-5678"
    assert schemas.ConsentRecord(kind="monitoring", granted=True, granted_by="person").authority is None
    with pytest.raises(ValueError):
        schemas.ConsentRecord(kind="monitoring", granted=True, granted_by="person", authority="court_deputy")
    with pytest.raises(ValueError):
        schemas.ConsentRecord(kind="monitoring", granted=True, granted_by="legal_representative", authority="person")
    with pytest.raises(ValueError):
        schemas.ConsentRecord(kind="monitoring", granted=True, granted_by="person", authority="nobody")
    with pytest.raises(ValueError):
        schemas.ConsentRecord(kind="monitoring", granted=True, granted_by="person", authority_reference="x" * 121)
    inv = schemas.ConsentAtInvitation(kind="monitoring", granted_by="legal_representative", authority="court_deputy")
    assert inv.authority == "court_deputy"
    with pytest.raises(ValueError):
        schemas.ConsentAtInvitation(kind="monitoring", granted_by="person", authority="court_deputy")


def test_the_refusal_starts_with_the_agreed_sentence():
    exc = consent.ActivationRefused()
    assert exc.message == consent.NO_MONITORING_CONSENT == "No current monitoring consent is recorded for this person."
    assert str(consent.ActivationRefused("Why.")) == "Why."
