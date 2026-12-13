"""Request and response bodies for `/api/v1/care`."""
from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Annotated, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

PERSON_STATUSES = ("active", "paused", "archived")
CIRCLE_ROLES = ("family", "carer", "clinician", "care_organisation")
ACK_KINDS = ("on_my_way", "arrived", "checked_in_person", "spoke_to_person", "false_alarm", "handed_over")
# What the watch actually sends (care/capabilities.py); a measurement IRA cannot make is refused.
VITAL_KINDS = ("heart_rate", "steps", "movement", "on_wrist", "battery")
ROUTINE_KINDS = ("meal", "medication", "activity", "sleep", "social", "other")
MED_EVENT_STATUSES = ("due", "taken", "missed", "skipped", "unknown")
CONSENT_KINDS = ("transcripts_family", "transcripts_carer", "transcripts_organisation",
                 "health_data_family", "data_retention", "topics",
                 # The watch may send hourly activity estimates and the circle may see them (121, D-084).
                 "activity_sharing",
                 # The person shares this kind of wellness reading with the circle (125, D-142).
                 "health_share_steps", "health_share_heart_rate", "health_share_resting_heart_rate",
                 "health_share_sleep_minutes", "health_share_spo2", "health_share_active_minutes",
                 # The person agrees to be looked after by the watch at all (131, D-157): a watch is not
                 # registered, claimed or paired without a current record of this kind.
                 "monitoring")
#: Who, in law, gave a consent (care/consent.py AUTHORITIES; 131).
AUTHORITY = r"^(person|lasting_power_of_attorney|court_deputy|other_legal_representative)$"
PLATFORMS = ("wearos", "watchos", "other")


#: A watch fall incident's id (D-092): a UUID in practice; letters, digits and hyphens accepted.
INCIDENT_ID = r"^[A-Za-z0-9-]{8,64}$"


class HomeFields(BaseModel):
    """Where responders go, and what they need to know on arrival. Free text the
    carer controls; no fields of our own for conditions. `access_notes` is
    write-only here: it is sealed at rest and read through its own route."""
    home_address: Optional[str] = Field(None, max_length=400)
    home_latitude: Optional[float] = Field(None, ge=-90, le=90)
    home_longitude: Optional[float] = Field(None, ge=-180, le=180)
    home_radius_m: Optional[int] = Field(None, ge=20, le=5000)
    emergency_summary: Optional[str] = Field(None, max_length=2000)
    access_notes: Optional[str] = Field(None, max_length=2000)
    #: An optional room label (R19, D-161): said first in an SOS message when the person is at home.
    room: Optional[str] = Field(None, max_length=80)

    @model_validator(mode="after")
    def _coordinates_pair(self):
        if (self.home_latitude is None) != (self.home_longitude is None):
            raise ValueError("home_latitude and home_longitude go together")
        return self


class PersonCreate(HomeFields):
    display_name: str = Field(..., min_length=1, max_length=80)
    preferred_name: str = Field("", max_length=40)
    date_of_birth: Optional[dt.date] = None
    timezone: str = Field("Europe/London", min_length=1, max_length=64)
    language: str = Field("en", pattern=r"^[a-z]{2}(-[A-Za-z]{2,8})?$")
    notes: str = Field("", max_length=4000)


class PersonUpdate(HomeFields):
    display_name: Optional[str] = Field(None, min_length=1, max_length=80)
    preferred_name: Optional[str] = Field(None, max_length=40)
    date_of_birth: Optional[dt.date] = None
    timezone: Optional[str] = Field(None, min_length=1, max_length=64)
    language: Optional[str] = Field(None, pattern=r"^[a-z]{2}(-[A-Za-z]{2,8})?$")
    notes: Optional[str] = Field(None, max_length=4000)
    status: Optional[str] = None
    #: With status 'paused' (R29, D-161): why, and when check-ins resume by themselves (None: until resumed by hand).
    #: Pausing stops check-ins, reminders and talk prompts only; Help and falls still open an SOS.
    paused_reason: Optional[str] = Field(None, max_length=200)
    paused_until: Optional[dt.datetime] = None

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in PERSON_STATUSES:
            raise ValueError(f"status must be one of {PERSON_STATUSES}")
        return v


class CircleMemberCreate(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=80)
    relationship: str = Field("", max_length=40)
    role: str
    tier: int = Field(1, ge=1, le=3)
    priority: int = Field(100, ge=0, le=100000)
    phone: str = Field("", pattern=r"^$|^\+[1-9][0-9]{6,14}$")
    email: str = Field("", max_length=254)
    user_id: Optional[uuid.UUID] = None
    push_enabled: bool = True
    sms_enabled: bool = True
    call_enabled: bool = True

    @field_validator("role")
    @classmethod
    def _role(cls, v):
        if v not in CIRCLE_ROLES:
            raise ValueError(f"role must be one of {CIRCLE_ROLES}")
        return v


class VerifyCode(BaseModel):
    """The six digits a circle member read in the verification text (care/contacts.py)."""
    code: str = Field(..., min_length=1, max_length=12)


class CircleMemberUpdate(BaseModel):
    display_name: Optional[str] = Field(None, min_length=1, max_length=80)
    relationship: Optional[str] = Field(None, max_length=40)
    role: Optional[str] = None
    tier: Optional[int] = Field(None, ge=1, le=3)
    priority: Optional[int] = Field(None, ge=0, le=100000)
    phone: Optional[str] = Field(None, pattern=r"^$|^\+[1-9][0-9]{6,14}$")
    email: Optional[str] = Field(None, max_length=254)
    push_enabled: Optional[bool] = None
    sms_enabled: Optional[bool] = None
    call_enabled: Optional[bool] = None
    active: Optional[bool] = None

    @field_validator("role")
    @classmethod
    def _role(cls, v):
        if v is not None and v not in CIRCLE_ROLES:
            raise ValueError(f"role must be one of {CIRCLE_ROLES}")
        return v


class SafetySettings(BaseModel):
    """The whole settings row. Heart-rate bounds are optional on purpose: unset
    means no heart-rate rule. There is no default range."""
    quiet_start: dt.time = dt.time(22, 0)
    quiet_end: dt.time = dt.time(7, 0)
    checkin_min_minutes: int = Field(15, ge=5, le=240)
    checkin_max_minutes: int = Field(20, ge=5, le=240)
    repeat_after_s: int = Field(60, ge=10, le=600)
    sensor_check_after_s: int = Field(120, ge=10, le=900)
    heart_rate_min: Optional[int] = Field(None, ge=20, le=250)
    heart_rate_max: Optional[int] = Field(None, ge=20, le=250)
    # Suspected falls: on by default, a carer can turn it off; thresholds, not medical claims.
    fall_detection_enabled: bool = True
    fall_countdown_s: int = Field(30, ge=10, le=120)
    fall_impact_g: float = Field(2.5, ge=1.5, le=8.0)
    fall_still_seconds: int = Field(20, ge=5, le=120)
    fall_still_threshold_g: float = Field(0.3, ge=0.05, le=1.0)
    #: Minutes after "I'm OK" to a fall before the follow-up safety question is asked (D-155).
    fall_follow_up_minutes: int = Field(10, ge=1, le=120)
    #: No movement for this long by day, while the watch is on the wrist and in touch, is an
    #: `inactivity` alert (urgent); the count starts when quiet hours end (D-155).
    inactivity_alert_minutes: int = Field(180, ge=30, le=1440)
    #: The same in quiet hours; 0 (the default) is off: at night no movement raises nothing (D-026).
    night_inactivity_alert_minutes: int = Field(0, ge=0, le=1440)
    no_movement_window_s: int = Field(180, ge=30, le=3600)
    movement_floor_steps: int = Field(1, ge=0, le=10000)
    off_wrist_alert_minutes: int = Field(30, ge=1, le=1440)
    battery_alert_percent: int = Field(15, ge=1, le=99)
    sync_alert_minutes: int = Field(30, ge=1, le=1440)
    # Safety audit R1, R8, R17 (migration 127, D-154). "IRA is offline": nothing heard from the
    # watch for this long is an alert of this severity, urgent by default so staff hear as well
    # as family; `no_sync` above stays for a person whose offline limit is the longer one. When
    # the watch reports again the alert is noted "back online" and a person closes it, unless
    # `auto_resolve_offline`. Two battery levels: a warning notice, then the alert at the
    # severity set here (urgent by default). A notice when the watch has said it has no network
    # or no SIM for `connectivity_alert_minutes`.
    offline_alert_minutes: int = Field(10, ge=1, le=1440)
    offline_alert_severity: str = Field("urgent", pattern="^(notice|urgent)$")
    auto_resolve_offline: bool = False
    battery_warn_percent: int = Field(30, ge=1, le=99)
    battery_alert_severity: str = Field("urgent", pattern="^(notice|urgent)$")
    connectivity_alert_minutes: int = Field(30, ge=1, le=1440)
    missed_checkins_before_escalation: int = Field(3, ge=1, le=20)
    ack_wait_minutes: int = Field(5, ge=1, le=60)
    # Safety audit R24 (migration 129, D-156): tiers 2 and 3 may wait their own time before the
    # chain moves on; unset means the single `ack_wait_minutes` for every tier, as before.
    ack_wait_tier2_minutes: Optional[int] = Field(None, ge=1, le=60)
    ack_wait_tier3_minutes: Optional[int] = Field(None, ge=1, le=60)
    # R26: a clearly worded test message to each circle contact this often; 0 is off.
    test_alert_every_days: int = Field(90, ge=0, le=365)
    # Safety audit R10 (migration 139, D-169): the watch asks "Do you need help?" for this long after the
    # Help button and sends when nobody answers; 0 sends at once. Only "No, I'm fine" cancels.
    help_confirm_s: int = Field(10, ge=0, le=30)
    # R9: the watch asks the person to press Help as a test this often; 0 is off (care/sostest.py).
    sos_test_every_days: int = Field(30, ge=0, le=365)
    # R16 (migration 140, D-170): how long Help or the start of a fall may wait on the watch, not yet
    # delivered, before the watch hands it to its fallback channel (log-only in every build).
    fallback_after_s: int = Field(120, ge=30, le=900)
    ask_first_wait_s: int = Field(60, ge=15, le=600)
    heart_rate_confirm_readings: int = Field(2, ge=1, le=10)
    heart_rate_confirm_seconds: int = Field(120, ge=0, le=3600)
    night_off_wrist_minutes: int = Field(60, ge=5, le=720)
    usual_wake_time: dt.time = dt.time(7, 30)
    wake_grace_minutes: int = Field(60, ge=10, le=240)
    # How often the watch uploads ordinary readings while its service runs. An
    # out-of-range heart-rate sample is uploaded at once whatever this says.
    reading_upload_interval_s: int = Field(60, ge=15, le=900)
    # After "I'm on my way": an arrival or an outcome within this long, or the
    # responder is asked, and after the grace the chain restarts.
    follow_up_minutes: int = Field(30, ge=5, le=180)
    follow_up_grace_minutes: int = Field(10, ge=2, le=60)
    # A planned visit with no arrival this long after its start is late (a notice
    # to the coordinator and an extra check-in); none by its end is missed (urgent).
    visit_late_minutes: int = Field(15, ge=5, le=120)
    # Hydration prompts every N minutes in waking hours; 0 turns them off.
    hydration_every_minutes: int = Field(0, ge=0, le=360)
    # A medication reminder never asked (worker down, quiet hours, watch away) whose time passed
    # this long ago, with no dose on the record, is written down as missed by the system so the
    # dashboard shows it (migration 130, safety audit R6). 30 minutes to 12 hours; default two hours.
    medication_missed_after_minutes: int = Field(120, ge=30, le=720)


    @field_validator("night_inactivity_alert_minutes")
    @classmethod
    def _night_inactivity(cls, v):
        if v != 0 and v < 30:
            raise ValueError("night_inactivity_alert_minutes is 0 (off) or 30 to 1440")
        return v
    @field_validator("hydration_every_minutes")
    @classmethod
    def _hydration(cls, v):
        if v != 0 and v < 60:
            raise ValueError("hydration_every_minutes is 0 (off) or at least 60")
        return v

    @field_validator("checkin_max_minutes")
    @classmethod
    def _window(cls, v, info):
        lo = info.data.get("checkin_min_minutes")
        if lo is not None and v < lo:
            raise ValueError("checkin_max_minutes must be at least checkin_min_minutes")
        return v

    @field_validator("heart_rate_max")
    @classmethod
    def _range(cls, v, info):
        lo = info.data.get("heart_rate_min")
        if v is not None and lo is not None and v <= lo:
            raise ValueError("heart_rate_max must be greater than heart_rate_min")
        return v


class DeviceCreate(BaseModel):
    platform: str = "wearos"
    model: str = Field("", max_length=80)
    expected_report_interval_s: int = Field(300, ge=30, le=86400)

    @field_validator("platform")
    @classmethod
    def _platform(cls, v):
        if v not in PLATFORMS:
            raise ValueError(f"platform must be one of {PLATFORMS}")
        return v


class PairRequest(BaseModel):
    pairing_code: str = Field(..., min_length=10, max_length=200)
    app_version: str = Field("", max_length=40)


class WatchCodeStart(BaseModel):
    """A watch asking for a short code to show (watch_codes)."""
    model: str = Field("", max_length=80)
    app_version: str = Field("", max_length=40)


class WatchCodeCheck(BaseModel):
    """A watch asking whether its code has been typed, with the secret only it holds."""
    check_secret: str = Field(..., min_length=20, max_length=200)


class WatchCodeClaim(BaseModel):
    """The code a watch shows, typed on the dashboard (``K7P-4QX``; spaces and dashes are fine)."""
    code: str = Field(..., min_length=6, max_length=20)


class OsUpdateRequest(BaseModel):
    """What a watch running IRA CARE OS says when it asks for an update (care/ota.py)."""
    build_fingerprint: str = Field(..., min_length=8, max_length=256)
    rollback_index: int = Field(..., ge=0, le=2_147_483_647)


class SosSeen(BaseModel):
    """The watch drew this SOS state on its screen (G1, care/sos.py mark_seen)."""
    alert_id: uuid.UUID
    state: str = Field(..., pattern="^(received|on_the_way|arrived|closed)$")


class DeviceTarget(BaseModel):
    """Which workspace a deployment administrator means (care/deviceadmin.py): the care
    organisation's tenant and workspace. A device or instruction id from elsewhere is not found."""
    tenant_id: uuid.UUID
    workspace_id: uuid.UUID


class DeviceInstructionCreate(DeviceTarget):
    """One instruction from the closed list (care/devicepolicy.py ACTIONS); nothing else parses."""
    device_id: uuid.UUID
    action: str = Field(..., pattern="^(MAINTENANCE_WINDOW|RESTORE_RESTRICTIONS|FACTORY_RESET)$")
    minutes: int = Field(10, ge=1, le=15)
    reason: str = Field(..., min_length=10, max_length=300)


class DeviceInstructionRevoke(DeviceTarget):
    reason: str = Field(..., min_length=10, max_length=200)


class DeviceInstructionOutcome(BaseModel):
    """What the watch did with an instruction it collected."""
    outcome: str = Field(..., pattern="^(applied|refused|restored)$")
    reason: str = Field("", max_length=200)


class Reading(BaseModel):
    """One reading from the watch. `quality` is the sensor's own word on the sample (D-163, R14): `ok`,
    `poor` (the sensor reported low accuracy) or `unknown` (the default: an older watch, or a sensor that does
    not say). A heart-rate reading marked `poor` is never fed to the heart-rate rule, and (until care_vitals
    has a column for it) is counted in the report's answer as `poor_signal` and not stored."""
    kind: str
    value: float
    recorded_at: dt.datetime
    unit: str = Field("", max_length=16)
    quality: str = Field("unknown", pattern="^(ok|poor|unknown)$")

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in VITAL_KINDS:
            raise ValueError(f"kind must be one of {VITAL_KINDS}")
        return v


class DeviceReport(BaseModel):
    """What the watch sends on every sync: readings and its own state. The
    server may answer with `safety_check` when the readings opened a question."""
    readings: list[Reading] = Field(default_factory=list, max_length=2000)
    battery_percent: Optional[int] = Field(None, ge=0, le=100)
    on_wrist: Optional[bool] = None
    background_sensor_permission: Optional[bool] = None
    app_version: Optional[str] = Field(None, max_length=40)
    #: G2, G4, G5 (migration 126): what the wrist knows that the dashboard could not see.
    outbox_pending: Optional[int] = Field(None, ge=0, le=10000)
    microphone_permission: Optional[bool] = None
    talk_last_error: Optional[str] = Field(
        None, pattern="^(|microphone_permission_off|no_speech|recogniser_busy|recogniser_unavailable|network|other)$")
    talk_last_error_at: Optional[dt.datetime] = None
    #: Safety audit R8, R17 (migration 127): on the charger; how it reaches the server; the SIM.
    charging: Optional[bool] = None
    network: Optional[str] = Field(None, pattern="^(cellular|wifi|none|unknown)$")
    sim_state: Optional[str] = Field(None, pattern="^[a-z_]{1,24}$")
    #: Safety audit R1, watch side (migration 138, D-168): the app's last crash, as the watch recorded
    #: it before Android restarted the service: when, and the exception's class as a bare name. Never
    #: the message or the stack, which can carry a name, a position or words the person said, so
    #: anything but a bare class name is refused. And whether the battery saver leaves IRA running.
    last_crash_at: Optional[dt.datetime] = None
    last_crash_kind: Optional[str] = Field(None, pattern=r"^[A-Za-z_$][A-Za-z0-9_$]{0,79}$")
    battery_optimisation_ignored: Optional[bool] = None


class HealthReading(BaseModel):
    """One wellness reading (care/health.py checks the kind and the range)."""
    kind: str = Field(..., max_length=32)
    value: float
    recorded_at: dt.datetime


class HealthReport(BaseModel):
    """Wellness readings from the watch (blood oxygen) or the person's phone, oldest first."""
    readings: list[HealthReading] = Field(..., min_length=1, max_length=2000)


class PhoneHealthReport(HealthReport):
    """From the person's own phone: which health store, and the app that wrote the readings."""
    origin: str = Field(..., pattern=r"^(health_connect|apple_health)$")
    origin_app: str = Field("", max_length=60)


class HealthSharing(BaseModel):
    """The kinds of wellness reading the person shares with their circle; the rest are not shared."""
    kinds: list[str] = Field(default_factory=list, max_length=6)


class ActivityPeriod(BaseModel):
    """One hour of IRA Care Activity, summarised on the watch (care/activity.py, the data
    contract). Shapes are checked here; the contract itself in `activity.check_period`."""
    model_config = {"protected_namespaces": ()}
    period_start: dt.datetime
    period_end: dt.datetime
    model_version: str = Field(..., min_length=1, max_length=80)
    model_sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    source: str = Field(..., pattern=r"^(device|simulated)$")
    seconds: dict[str, int] = Field(default_factory=dict, max_length=16)
    reasons: dict[str, int] = Field(default_factory=dict, max_length=8)
    windows: int = Field(..., ge=0, le=360)
    mean_confidence: Optional[float] = Field(None, ge=0, le=1)


class ActivityReport(BaseModel):
    """Closed hours from the watch, oldest first. Two weeks at most in one request."""
    periods: list[ActivityPeriod] = Field(..., min_length=1, max_length=336)


class LocationFix(BaseModel):
    """Where the watch was when the alert started. Sent once, never streamed."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    accuracy_m: Optional[float] = Field(None, ge=0, le=100_000)
    recorded_at: Optional[dt.datetime] = None


class HelpRequest(BaseModel):
    """The Help button, or the spoken word, with the watch's location if it has one."""
    via: str = Field("button", pattern=r"^(button|voice|fall)$")
    note: str = Field("", max_length=400)
    location: Optional[LocationFix] = None
    #: The fall incident, when the request is a fall countdown's (D-092).
    incident_id: Optional[str] = Field(None, pattern=INCIDENT_ID)


class HelpCancelled(BaseModel):
    """The person answered No ("I'm fine") to "Do you need help?" on the watch (R10, D-169)."""
    cancelled_at: Optional[dt.datetime] = None
    confirm_window_s: int = Field(..., ge=0, le=30)


class PushRegistration(BaseModel):
    """A phone's push token, tied to the account's circle memberships (one person, or all)."""
    token: str = Field(..., min_length=8, max_length=200)
    platform: str = Field("", pattern=r"^(|ios|android|web)$")
    person_id: Optional[uuid.UUID] = None


class PushUnregistration(BaseModel):
    token: str = Field(..., min_length=8, max_length=200)


class Signup(BaseModel):
    """The founder of a care organisation, before verification."""
    email: str = Field(..., min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(..., min_length=12, max_length=72)


class OrganisationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    plan_id: str = Field("care_organisation", pattern=r"^(care_family|care_organisation)$")


class ConsentAtInvitation(BaseModel):
    kind: str
    granted: bool = True
    granted_by: str = Field("person", pattern=r"^(person|legal_representative)$")
    granted_by_name: str = Field("", max_length=80)
    #: Who, in law, gave it (131): absent, it follows granted_by (care/consent.py default_authority).
    authority: Optional[str] = Field(None, pattern=AUTHORITY)
    #: The document's reference (an LPA registration number, a court order number); a reference only.
    authority_reference: str = Field("", max_length=120)

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in CONSENT_KINDS:
            raise ValueError(f"kind must be one of {CONSENT_KINDS}")
        return v

    @model_validator(mode="after")
    def _authority_matches_granted_by(self):
        from .consent import authority_conflict
        why = authority_conflict(self.granted_by, self.authority)
        if why:
            raise ValueError(why)
        return self


class InvitationCreate(BaseModel):
    email: str = Field(..., min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str = Field("", max_length=80)
    relationship: str = Field("", max_length=40)
    role: str = Field("family", pattern=r"^(family|carer|clinician|care_organisation)$")
    tier: int = Field(1, ge=1, le=3)
    phone: str = Field("", pattern=r"^$|^\+[1-9][0-9]{6,14}$")
    consents: list[ConsentAtInvitation] = Field(default_factory=list, max_length=8)


class InvitationAccept(BaseModel):
    token: str = Field(..., min_length=16, max_length=200)


class Talk(BaseModel):
    """Something the person said to IRA."""
    text: str = Field(..., min_length=1, max_length=2000)


class Say(BaseModel):
    """One of IRA's own lines, to be spoken in IRA's voice (D-141)."""
    text: str = Field(..., min_length=1, max_length=400)
    speed: float = Field(1.0, ge=0.7, le=1.3)


class FallStart(BaseModel):
    """The watch's fall detector fired: the countdown has started (detection 1), or a later
    detection of the same incident is attached to it (detection 2, 3 ...; D-092)."""
    peak_g: Optional[float] = Field(None, ge=0, le=50)
    still_seconds: Optional[int] = Field(None, ge=0, le=600)
    incident_id: Optional[str] = Field(None, pattern=INCIDENT_ID)
    detection: Optional[int] = Field(None, ge=1, le=10000)


class FallOk(BaseModel):
    """"I'm OK" during a fall countdown, for one incident (D-092). Empty from older watches."""
    incident_id: Optional[str] = Field(None, pattern=INCIDENT_ID)


class ImpactOffWrist(BaseModel):
    """The watch took a hard knock while it was OFF the wrist (D-155): never a fall, only a notice
    that the watch may be damaged. `recorded_at` is when the watch felt it."""
    peak_g: float = Field(..., ge=0, le=50)
    recorded_at: dt.datetime


class Acknowledge(BaseModel):
    kind: str = "on_my_way"
    note: str = Field("", max_length=1000)

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in ACK_KINDS:
            raise ValueError(f"kind must be one of {ACK_KINDS}")
        return v


ALERT_OUTCOMES = ("all_well", "needed_help", "taken_to_hospital", "false_alarm", "other")


class Resolve(BaseModel):
    """What happened. An alert stays open until an outcome is recorded."""
    resolution: str = Field(..., min_length=1, max_length=1000)
    outcome: str

    @field_validator("outcome")
    @classmethod
    def _outcome(cls, v):
        if v not in ALERT_OUTCOMES:
            raise ValueError(f"outcome must be one of {ALERT_OUTCOMES}")
        return v


class Preferences(BaseModel):
    """How the app looks for one account. Any field may be left out; the app has defaults."""
    wallpaper_kind: Optional[str] = Field(None, pattern=r"^(colour|image|photo)$")
    wallpaper_value: Optional[str] = Field(None, max_length=480000)
    mode: Optional[str] = Field(None, pattern=r"^(system|light|dark)$")
    text_scale: Optional[float] = Field(None, ge=0.85, le=1.8)
    high_contrast: Optional[bool] = None
    reduce_motion: Optional[bool] = None
    card_order: Optional[list[str]] = Field(None, max_length=12)
    selected_person_id: Optional[uuid.UUID] = None

    @field_validator("wallpaper_value")
    @classmethod
    def _wallpaper(cls, v, info):
        kind = info.data.get("wallpaper_kind")
        if v is None:
            return v
        if kind == "colour" and not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("a colour wallpaper is a #rrggbb value")
        if kind == "image" and not re.fullmatch(r"[a-z0-9_-]{1,40}", v):
            raise ValueError("a built-in image is named by its key")
        if kind == "photo" and not v.startswith("data:image/"):
            raise ValueError("a photo wallpaper is a data URL")
        return v

    @field_validator("card_order")
    @classmethod
    def _cards(cls, v):
        if v is None:
            return v
        out = [c for c in v if re.fullmatch(r"[a-z_]{1,32}", c)]
        return list(dict.fromkeys(out))


class PhoneHelp(BaseModel):
    note: str = Field("", max_length=400)


class CommunicationProfile(BaseModel):
    """How IRA speaks to this person. Topic lists need the 'topics' consent."""
    pace: str = "normal"
    prompting_level: str = "standard"
    voice_on: bool = True
    touch_on: bool = True
    vibration_on: bool = True
    topics_avoid: list[str] = Field(default_factory=list, max_length=20)
    familiar_topics: list[str] = Field(default_factory=list, max_length=20)
    redirect_member_id: Optional[uuid.UUID] = None
    #: R30 (D-161): the watch's speaking volume for ordinary lines (help and fall lines always play at the
    #: maximum) and its text size as a multiple of the design size. Defaults are the sizes the watch shipped with.
    volume: float = Field(0.8, ge=0.5, le=1.0)
    text_scale: float = Field(1.0, ge=1.0, le=1.6)

    @field_validator("pace")
    @classmethod
    def _pace(cls, v):
        if v not in ("slow", "normal"):
            raise ValueError("pace must be slow or normal")
        return v

    @field_validator("prompting_level")
    @classmethod
    def _level(cls, v):
        if v not in ("light", "standard", "full"):
            raise ValueError("prompting_level must be light, standard or full")
        return v

    @field_validator("topics_avoid", "familiar_topics")
    @classmethod
    def _topics(cls, v):
        return [t.strip()[:60] for t in v if t and t.strip()]


class ReminderCreate(BaseModel):
    text: str = Field("", max_length=200)
    due_at: dt.datetime
    kind: str = "reminder"
    medication_id: Optional[uuid.UUID] = None

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in ("reminder", "medication", "hydration"):
            raise ValueError("kind must be reminder, medication or hydration")
        return v


class ReminderAction(BaseModel):
    action: str
    minutes: int = Field(10, ge=1, le=240)

    @field_validator("action")
    @classmethod
    def _action(cls, v):
        if v not in ("confirm", "snooze", "skip", "cancel"):
            raise ValueError("action must be confirm, snooze, skip or cancel")
        return v


class MemoryEdit(BaseModel):
    summary: str = Field("", max_length=4000)


VISIT_OUTCOMES = ("all_well", "concern_noted", "needed_help", "not_at_home", "declined", "other")


class VisitCreate(BaseModel):
    """A planned visit: who comes, when, what for, and the tasks planned."""
    planned_start: dt.datetime
    planned_end: dt.datetime
    carer_member_id: Optional[uuid.UUID] = None
    carer_name: str = Field("", max_length=80)
    purpose: str = Field("", max_length=200)
    tasks: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("planned_end")
    @classmethod
    def _window(cls, v, info):
        start = info.data.get("planned_start")
        if start is not None and v <= start:
            raise ValueError("planned_end must be after planned_start")
        if start is not None and v - start > dt.timedelta(hours=24):
            raise ValueError("a visit window is at most 24 hours")
        return v

    @field_validator("tasks")
    @classmethod
    def _tasks(cls, v):
        out = [t.strip()[:120] for t in v if t and t.strip()]
        return out


class VisitUpdate(BaseModel):
    planned_start: Optional[dt.datetime] = None
    planned_end: Optional[dt.datetime] = None
    carer_member_id: Optional[uuid.UUID] = None
    carer_name: Optional[str] = Field(None, max_length=80)
    purpose: Optional[str] = Field(None, max_length=200)


class VisitDepart(BaseModel):
    """What happened on the visit: the record of care given."""
    outcome: str
    notes: str = Field("", max_length=4000)
    handover: str = Field("", max_length=4000)
    tasks_done: list[uuid.UUID] = Field(default_factory=list, max_length=50)

    @field_validator("outcome")
    @classmethod
    def _outcome(cls, v):
        if v not in VISIT_OUTCOMES:
            raise ValueError(f"outcome must be one of {VISIT_OUTCOMES}")
        return v


class VisitCancel(BaseModel):
    note: str = Field("", max_length=4000)


class VisitTaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)


class VisitTaskUpdate(BaseModel):
    done: bool
    note: str = Field("", max_length=400)


class RoutineCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    kind: str
    time_of_day: Optional[dt.time] = None
    days_of_week: list[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5, 6, 7])
    active: bool = True

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in ROUTINE_KINDS:
            raise ValueError(f"kind must be one of {ROUTINE_KINDS}")
        return v

    @field_validator("days_of_week")
    @classmethod
    def _days(cls, v):
        if not v or any(d < 1 or d > 7 for d in v) or len(set(v)) != len(v):
            raise ValueError("days_of_week must be distinct values 1 (Monday) to 7 (Sunday)")
        return sorted(v)


class RoutineUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    kind: Optional[str] = None
    time_of_day: Optional[dt.time] = None
    days_of_week: Optional[list[int]] = None
    active: Optional[bool] = None

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v is not None and v not in ROUTINE_KINDS:
            raise ValueError(f"kind must be one of {ROUTINE_KINDS}")
        return v


class MedicationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    dose: str = Field("", max_length=120)
    times: list[dt.time] = Field(default_factory=list, max_length=12)
    notes: str = Field("", max_length=1000)
    active: bool = True


class MedicationUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    dose: Optional[str] = Field(None, max_length=120)
    times: Optional[list[dt.time]] = Field(None, max_length=12)
    notes: Optional[str] = Field(None, max_length=1000)
    active: Optional[bool] = None


class MedicationEventRecord(BaseModel):
    medication_id: uuid.UUID
    due_at: dt.datetime
    status: str
    #: Accepted for compatibility and IGNORED: who recorded a dose is derived from the
    #: signed-in caller (care/repository.provenance_of), never from the request.
    confirmed_via: str = Field("carer", pattern=r"^(checkin|family|carer|device|none)$")
    #: A carer in the person's circle watched the dose being taken. Ignored for anyone else.
    observed: bool = False
    #: Required to change a dose already recorded as taken or skipped; kept in the correction history.
    correction_reason: Optional[str] = Field(None, max_length=400)

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v not in MED_EVENT_STATUSES:
            raise ValueError(f"status must be one of {MED_EVENT_STATUSES}")
        return v


class ConsentRecord(BaseModel):
    kind: str
    granted: bool
    granted_by: str = Field(..., pattern=r"^(person|legal_representative)$")
    granted_by_name: str = Field("", max_length=80)
    retention_months: Optional[int] = Field(None, ge=1, le=120)
    note: str = Field("", max_length=1000)
    #: Who, in law, gave it (131, D-157): the person, an attorney under a Lasting Power of Attorney, a
    #: court-appointed deputy or another representative. Absent, it follows granted_by.
    authority: Optional[str] = Field(None, pattern=AUTHORITY)
    #: The document's reference (an LPA registration number, a court order number). A reference only:
    #: no name, address or date of birth belongs here.
    authority_reference: str = Field("", max_length=120)

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in CONSENT_KINDS:
            raise ValueError(f"kind must be one of {CONSENT_KINDS}")
        return v

    @model_validator(mode="after")
    def _authority_matches_granted_by(self):
        from .consent import authority_conflict
        why = authority_conflict(self.granted_by, self.authority)
        if why:
            raise ValueError(why)
        return self


class CheckinAnswer(BaseModel):
    """The person's answer. `text` is empty for a bare "I'm OK" button press."""
    text: str = Field("", max_length=4000)
    via: str = Field("voice", pattern=r"^(voice|button|phone)$")
    #: A reminder's button on the wrist: "done", "later" or "skip" ("not today"). Only for a
    #: check-in that asks about a reminder; anything else is refused (care/checkin_cycle.py).
    #: "help" is the Help button pressed during the Help-button test (`sos_test`, R9, D-169): the
    #: test's pass. Refused for any other question.
    choice: Optional[str] = Field(None, pattern=r"^(done|later|skip|help)$")


class AskNow(BaseModel):
    kind: str = "wellbeing"
    text: str = Field("", max_length=400)

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        allowed = ("meal", "medication", "mood", "pain", "plans", "wellbeing", "custom")
        if v not in allowed:
            raise ValueError(f"kind must be one of {allowed}")
        return v


class GenerateReport(BaseModel):
    kind: str = "daily_carer"
    date: dt.date

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in ("daily_carer", "weekly_family"):
            raise ValueError("kind must be daily_carer or weekly_family")
        return v


# ── Care plans (116) ─────────────────────────────────────────────────────────

PLAN_WHO = ("carer", "family", "person")


class PlanRoutineItem(BaseModel):
    """One thing in the daily routine: what, when (plain words, "08:00" or "after lunch"), who does it."""
    what: str = Field(..., min_length=1, max_length=200)
    when: str = Field("", max_length=60)
    who: str = "carer"

    @field_validator("who")
    @classmethod
    def _who(cls, v):
        if v not in PLAN_WHO:
            raise ValueError(f"who must be one of {', '.join(PLAN_WHO)}")
        return v


class CarePlanVersion(BaseModel):
    """A new version of the care plan. `based_on` is the version the editor started from
    (0 for the first plan), so two managers saving at once cannot overwrite each other."""
    based_on: int = Field(..., ge=0)
    goals: str = Field("", max_length=2000)
    support: str = Field("", max_length=4000)
    routine: list[PlanRoutineItem] = Field(default_factory=list, max_length=40)
    risks: str = Field("", max_length=4000)
    emergency: str = Field("", max_length=2000)
    review_on: Optional[dt.date] = None
    reason: str = Field(..., min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason(cls, v):
        if not v.strip():
            raise ValueError("say why the plan is changing")
        return v.strip()


class CoordinatorDesignation(BaseModel):
    """Name a member of the care team coordinator, or stop (D-081)."""
    coordinator: bool


# ── Research mode: heart rate from a recorded or simulated raw signal (D-086) ──
# Never a person's reading: there is no person field, the source can only be simulated or a
# research recording, and nothing from these bodies is stored (care/heart_research.py).

RESEARCH_MAX_SAMPLES = 80_000


class ResearchStreamIn(BaseModel):
    fs_hz: float = Field(..., gt=0, le=1024)
    unit: str = Field("", max_length=24)
    t0_s: float = Field(0.0, ge=-1e9, le=1e9)
    timestamps_s: Optional[list[float]] = Field(None, max_length=RESEARCH_MAX_SAMPLES)


class ResearchPpgIn(ResearchStreamIn):
    # null marks a missing sample
    samples: list[Optional[float]] = Field(..., min_length=1, max_length=RESEARCH_MAX_SAMPLES)


class ResearchAccIn(ResearchStreamIn):
    # Rows of exactly three axes: an unbounded row was parsed whole before the contract
    # check refused it (security review S11).
    samples: list[Annotated[list[Optional[float]], Field(min_length=3, max_length=3)]] = Field(
        ..., min_length=1, max_length=RESEARCH_MAX_SAMPLES)


class ResearchReferenceIn(BaseModel):
    bpm: list[Optional[float]] = Field(..., max_length=400)
    kind: str = Field("supplied with the recording", max_length=120)


class ResearchRecordingIn(BaseModel):
    model_config = {"extra": "forbid"}
    source: str = Field(..., pattern=r"^(simulated|research_recording)$")
    label: str = Field("", max_length=120)
    ppg: ResearchPpgIn
    acc: Optional[ResearchAccIn] = None
    reference: Optional[ResearchReferenceIn] = None


class ResearchHeartRun(BaseModel):
    """Run the research pipeline on a built-in sample (by name) or on an uploaded recording."""
    model_config = {"extra": "forbid"}
    sample: Optional[str] = Field(None, pattern=r"^[a-z0-9_]{1,60}$")
    recording: Optional[ResearchRecordingIn] = None
    use_learned: bool = True

    @model_validator(mode="after")
    def _one_input(self):
        if (self.sample is None) == (self.recording is None):
            raise ValueError("give either a sample name or a recording, not both")
        return self


class SupportLookup(BaseModel):
    """The operator console's Support page: find an organisation by name, short name, care team name
    or a member's e-mail address, with the reason for looking (care/operator.py, D-136)."""
    query: str = Field(..., min_length=2, max_length=120)
    reason: str = Field(..., min_length=10, max_length=300)
