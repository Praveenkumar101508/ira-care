"""Who may read a person's transcripts.

Family see alerts and summaries by default. The full text of what the person
said is readable only when a consent recorded in `care_consents` says so, and
the consent that applies depends on who is asking:

    care-circle role      consent kind
    family                transcripts_family
    carer, clinician      transcripts_carer
    care_organisation     transcripts_organisation

The asker's role is their row in the person's care circle (matched on the
account id). No row, no transcripts: an administrator who is not in the circle
is not thereby a reader of the person's conversations. The deployment owner in
the private edition is treated as a carer, because in a single-household
install the owner is the person who set the watch up.

Consent is granted by the person, or by their legal representative, and may be
revoked; the latest record of each kind wins.

The `monitoring` kind (migration 131, D-157) is the person's agreement to be looked
after by the watch at all. The repository refuses to register, claim or pair a watch,
and to set a paused or archived person back to active, unless a current record of it
exists; the monitoring pass pauses a person whose watch is paired once it is withdrawn
and opens a `consent_withdrawn` notice. Each record also says who, in law, gave it
(`authority`) and the reference of the document that says so (`authority_reference`),
so a representative acting under a Lasting Power of Attorney is recorded as such.
"""
from __future__ import annotations

from typing import Iterable, Mapping, Optional

CONSENT_FOR_ROLE: Mapping[str, str] = {
    "family": "transcripts_family",
    "carer": "transcripts_carer",
    "clinician": "transcripts_carer",
    "care_organisation": "transcripts_organisation",
}

#: The person agrees to be looked after by the watch (131, D-157): required before a watch is activated.
MONITORING = "monitoring"

CONSENT_KINDS = frozenset({
    "transcripts_family", "transcripts_carer", "transcripts_organisation",
    "health_data_family", "data_retention", MONITORING,
    # IRA may use the familiar topics and topics to avoid in the communication profile (110).
    "topics",
    # The watch may send hourly activity estimates, and the care circle may see them (121, D-084).
    "activity_sharing",
    # The person shares this kind of wellness reading with the circle (125, D-142).
    "health_share_steps", "health_share_heart_rate", "health_share_resting_heart_rate",
    "health_share_sleep_minutes", "health_share_spo2", "health_share_active_minutes",
})

#: Months of history kept when no consent record names a retention period.
DEFAULT_RETENTION_MONTHS = 12

#: Who, in law, gave a consent (care_consents.authority, 131). A document reference may go with it.
AUTHORITIES = ("person", "lasting_power_of_attorney", "court_deputy", "other_legal_representative")

#: The authority a record gets when the client does not say: the person spoke for themself, or a
#: representative did (the kind of representative unknown).
DEFAULT_AUTHORITY: Mapping[str, str] = {"person": "person", "legal_representative": "other_legal_representative"}

#: The first sentence of every refusal to activate a watch without consent (the route answers 409 with it).
NO_MONITORING_CONSENT = "No current monitoring consent is recorded for this person."

CONSENT_WITHDRAWN_SUMMARY = ("The consent to be looked after by the watch has been withdrawn, so check-ins and "
                             "monitoring are paused for this person. Record a new consent to start again, or unpair the watch.")


class ActivationRefused(Exception):
    """A watch may not be activated (registered, claimed or paired), or a paused or archived
    person set back to active, for the reason in the message. Raised by the repository so no
    route can reach the tables another way; the routes answer 409 with the message."""

    def __init__(self, message: str = NO_MONITORING_CONSENT):
        super().__init__(message)
        self.message = message


def default_authority(granted_by: str, authority: Optional[str] = None) -> str:
    """The authority stored for a record: what the client said, else derived from `granted_by`."""
    if authority:
        return authority
    return DEFAULT_AUTHORITY.get(granted_by, "other_legal_representative")


def authority_conflict(granted_by: str, authority: Optional[str]) -> Optional[str]:
    """Why `granted_by` and `authority` cannot both be true, or None when they agree: the person
    cannot have spoken under somebody else's power of attorney, and a representative is not the person."""
    if authority is None:
        return None
    if granted_by == "person" and authority != "person":
        return "a consent given by the person themself cannot name a representative's authority"
    if granted_by == "legal_representative" and authority == "person":
        return "a consent given by a legal representative must say which authority they hold"
    return None


def monitoring_consent_current(records: Iterable[Mapping]) -> bool:
    """Whether the latest `monitoring` record is granted and not revoked."""
    return consent_granted(records, MONITORING)


def effective_consents(records: Iterable[Mapping]) -> dict[str, Mapping]:
    """The latest record per kind, by `recorded_at`.

    `records` are rows of `care_consents`. A later record replaces an earlier
    one, and a record with `revoked_at` set counts as not granted whatever its
    `granted` flag says.
    """
    latest: dict[str, Mapping] = {}
    for row in records:
        kind = row["kind"]
        current = latest.get(kind)
        if current is None or row["recorded_at"] > current["recorded_at"]:
            latest[kind] = row
    return latest


def consent_granted(records: Iterable[Mapping], kind: str) -> bool:
    row = effective_consents(records).get(kind)
    if row is None:
        return False
    return bool(row["granted"]) and row.get("revoked_at") is None


def transcript_consent_kind(circle_role: Optional[str]) -> Optional[str]:
    """The consent kind that would let somebody with `circle_role` read transcripts."""
    if circle_role is None:
        return None
    return CONSENT_FOR_ROLE.get(circle_role)


def may_read_transcripts(circle_role: Optional[str], records: Iterable[Mapping]) -> bool:
    kind = transcript_consent_kind(circle_role)
    if kind is None:
        return False
    return consent_granted(records, kind)


def retention_months(records: Iterable[Mapping]) -> int:
    row = effective_consents(records).get("data_retention")
    if row is None or row.get("revoked_at") is not None or not row.get("retention_months"):
        return DEFAULT_RETENTION_MONTHS
    return int(row["retention_months"])
