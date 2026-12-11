"""A bounded, founder-authorised notification trial (D-150).

The care server's providers log by default and the watch test-server workflow refuses any messaging
setting. This module is the one separate, deliberately narrow way to find out whether a real text
message reaches a real phone, without any chance of reaching a resident, a stranger or the emergency
services:

* **Off by default.** Nothing here sends unless `IRA_CARE_NOTIFICATION_TRIAL=authorised` AND a named
  authoriser AND an expiry (at most 24 hours ahead) AND a list of approved test numbers are set.
* **Approved numbers only.** A number not in `IRA_CARE_NOTIFICATION_TRIAL_RECIPIENTS` is refused, however
  it was reached. Emergency numbers are refused even if someone lists them.
* **Bounded.** At most `MAX_MESSAGES` messages in one trial (default 3, never above 5), at most
  `MAX_RETRIES` retries of one message (default 1, never above 2). Calls are not part of a trial.
* **Fictional.** The text is a fixed template that says it is a test; no care record is read.
* **Three separate facts.** The ledger records provider acceptance, delivery status and human
  acknowledgement as separate stages. One never stands in for another: "accepted" is not "delivered", and
  "delivered" is not "a person saw it".
* **Nothing secret.** Numbers appear masked, credentials never appear, and the report is plain JSON.
"""
from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass, field
from typing import Mapping, Optional

from . import providers

ENABLE_ENV = "IRA_CARE_NOTIFICATION_TRIAL"
RECIPIENTS_ENV = "IRA_CARE_NOTIFICATION_TRIAL_RECIPIENTS"
AUTHORISED_BY_ENV = "IRA_CARE_NOTIFICATION_TRIAL_AUTHORISED_BY"
UNTIL_ENV = "IRA_CARE_NOTIFICATION_TRIAL_UNTIL"
MAX_MESSAGES_ENV = "IRA_CARE_NOTIFICATION_TRIAL_MAX_MESSAGES"
MAX_RETRIES_ENV = "IRA_CARE_NOTIFICATION_TRIAL_MAX_RETRIES"
HARD_MAX_MESSAGES = 5
HARD_MAX_RETRIES = 2
MAX_AUTHORISATION = dt.timedelta(hours=24)
E164 = re.compile(r"^\+[1-9][0-9]{6,14}$")
TEMPLATE = "TEST ONLY from IRA CARE, a fictional alert for {label}. Nobody needs help. Reply or tell the tester you saw this ({n} of {total})."

ACCEPTANCE_STATES = ("not_attempted", "refused", "logged_only", "accepted", "failed")
DELIVERY_STATES = ("unknown", "queued", "sent", "delivered", "undelivered", "failed")
ACK_STATES = ("not_recorded", "acknowledged", "not_acknowledged")


class TrialRefused(Exception):
    """A trial request refused before anything was sent. `code` is stable and machine-readable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _mask(number: str) -> str:
    return providers._mask(number)


@dataclass(frozen=True)
class TrialConfig:
    authorised_by: str
    until: dt.datetime
    recipients: frozenset
    max_messages: int
    max_retries: int


def _bounded(raw: Optional[str], default: int, hard: int) -> int:
    try:
        value = int((raw or "").strip()) if (raw or "").strip() else default
    except ValueError:
        return min(default, hard)       # an unreadable bound falls to the default, never above the hard cap
    return max(1, min(value, hard))


def config_from_env(env: Optional[Mapping[str, str]] = None, *, now: Optional[dt.datetime] = None) -> TrialConfig:
    """The trial's authorisation, or `TrialRefused` saying exactly which part is missing or invalid."""
    env = os.environ if env is None else env
    now = now or dt.datetime.now(dt.timezone.utc)
    if (env.get(ENABLE_ENV) or "").strip().lower() != "authorised":
        raise TrialRefused("disabled", f"The notification trial is off. It runs only when {ENABLE_ENV}=authorised.")
    by = (env.get(AUTHORISED_BY_ENV) or "").strip()
    if len(by) < 2:
        raise TrialRefused("no_authoriser", f"{AUTHORISED_BY_ENV} must name the founder who authorised this trial.")
    try:
        until = dt.datetime.fromisoformat((env.get(UNTIL_ENV) or "").strip().replace("Z", "+00:00"))
    except ValueError:
        raise TrialRefused("no_expiry", f"{UNTIL_ENV} must be an ISO date and time (UTC).") from None
    if until.tzinfo is None:
        raise TrialRefused("no_expiry", f"{UNTIL_ENV} must carry a time zone (for example ...Z).")
    if until <= now:
        raise TrialRefused("expired", "The trial's authorisation has expired.")
    if until - now > MAX_AUTHORISATION:
        raise TrialRefused("expiry_too_far", "An authorisation lasts at most 24 hours; set an earlier expiry.")
    numbers = [n.strip() for n in (env.get(RECIPIENTS_ENV) or "").split(",") if n.strip()]
    if not numbers:
        raise TrialRefused("no_recipients", f"{RECIPIENTS_ENV} must list the founder-approved test numbers.")
    for n in numbers:
        if not E164.match(n):
            raise TrialRefused("bad_recipient", "An approved number is not in international format (+447...).")
        try:
            providers.assert_not_emergency_number(n)
        except providers.EmergencyNumberRefused:
            raise TrialRefused("emergency_number", "An emergency number cannot be an approved test recipient.") from None
    return TrialConfig(by, until, frozenset(numbers),
                       _bounded(env.get(MAX_MESSAGES_ENV), 3, HARD_MAX_MESSAGES),
                       _bounded(env.get(MAX_RETRIES_ENV), 1, HARD_MAX_RETRIES))


@dataclass
class Attempt:
    to_masked: str
    number: int
    attempt: int
    acceptance: str = "not_attempted"
    acceptance_detail: str = ""
    provider_ref_present: bool = False
    delivery: str = "unknown"
    delivery_detail: str = "no delivery report has been read"
    acknowledgement: str = "not_recorded"
    acknowledged_at: Optional[str] = None
    refusal_code: Optional[str] = None


@dataclass
class TrialLedger:
    authorised_by: str
    until: str
    provider: str
    attempts: list = field(default_factory=list)
    _refs: dict = field(default_factory=dict, repr=False)     # attempt index -> provider reference; never reported

    def report(self) -> dict:
        """What can be shown or filed: masked numbers, no references, no credentials."""
        def stage(attempts, key):
            return {s: sum(1 for a in attempts if getattr(a, key) == s) for s in
                    {"acceptance": ACCEPTANCE_STATES, "delivery": DELIVERY_STATES, "acknowledgement": ACK_STATES}[key]}
        return {
            "authorised_by": self.authorised_by, "authorised_until": self.until, "provider": self.provider,
            "messages_attempted": len(self.attempts),
            "provider_acceptance": stage(self.attempts, "acceptance"),
            "delivery_status": stage(self.attempts, "delivery"),
            "human_acknowledgement": stage(self.attempts, "acknowledgement"),
            "attempts": [a.__dict__.copy() for a in self.attempts],
            "end_to_end": self.end_to_end(),
        }

    def end_to_end(self) -> str:
        """`passed` only when at least one message was accepted, reported delivered AND a person
        acknowledged it. Anything less says which stage is missing."""
        if not self.attempts:
            return "not_run"
        if any(a.acceptance == "logged_only" for a in self.attempts):
            return "not_real: the provider only logs; no message left the server"
        ok = [a for a in self.attempts if a.acceptance == "accepted"]
        if not ok:
            return "failed_at_provider_acceptance"
        if not any(a.delivery == "delivered" for a in ok):
            return "incomplete: accepted but delivery not confirmed"
        if not any(a.delivery == "delivered" and a.acknowledgement == "acknowledged" for a in ok):
            return "incomplete: delivered but no human acknowledgement recorded"
        return "passed"

    def record_delivery(self, index: int, state: str, detail: str = "") -> None:
        if state not in DELIVERY_STATES:
            raise ValueError(f"delivery state must be one of {DELIVERY_STATES}")
        a = self.attempts[index]
        if a.acceptance != "accepted":
            raise ValueError("a delivery status can only be recorded for a message the provider accepted")
        a.delivery, a.delivery_detail = state, detail[:200]

    def record_acknowledgement(self, index: int, acknowledged: bool, at: Optional[dt.datetime] = None) -> None:
        a = self.attempts[index]
        a.acknowledgement = "acknowledged" if acknowledged else "not_acknowledged"
        a.acknowledged_at = (at or dt.datetime.now(dt.timezone.utc)).isoformat() if acknowledged else None


async def run_trial(provider: "providers.MessageProvider", recipients: list, config: TrialConfig, *,
                    label: str = "a fictional person", now: Optional[dt.datetime] = None) -> TrialLedger:
    """Send the template to each requested recipient, within every bound. A refusal is recorded, never raised,
    so the ledger is the complete answer; a refused attempt sends nothing."""
    now = now or dt.datetime.now(dt.timezone.utc)
    ledger = TrialLedger(config.authorised_by, config.until.isoformat(), getattr(provider, "name", "unknown"))
    sent = 0
    total = min(len(recipients), config.max_messages)
    for number in recipients:
        a = Attempt(_mask(number), len(ledger.attempts) + 1, 1)
        ledger.attempts.append(a)
        if now >= config.until:
            a.acceptance, a.refusal_code, a.acceptance_detail = "refused", "expired", "authorisation expired during the trial"
            continue
        if number not in config.recipients:
            a.acceptance, a.refusal_code, a.acceptance_detail = "refused", "not_approved", "not a founder-approved test number"
            continue
        try:
            providers.assert_not_emergency_number(number)
        except providers.EmergencyNumberRefused:
            a.acceptance, a.refusal_code, a.acceptance_detail = "refused", "emergency_number", "emergency numbers are never contacted"
            continue
        if sent >= config.max_messages:
            a.acceptance, a.refusal_code, a.acceptance_detail = "refused", "message_limit", "the trial's message limit was reached"
            continue
        text = TEMPLATE.format(label=label[:40], n=sent + 1, total=total)
        for attempt in range(1, config.max_retries + 2):
            a.attempt = attempt
            result = await provider.send_sms(number, text)
            if result.outcome == "accepted":
                a.acceptance, a.acceptance_detail, a.provider_ref_present = "accepted", result.detail[:200], bool(result.provider_ref)
                ledger._refs[len(ledger.attempts) - 1] = result.provider_ref
                break
            if result.outcome == "logged":
                a.acceptance, a.acceptance_detail = "logged_only", result.detail[:200]
                break
            a.acceptance, a.acceptance_detail = "failed", result.detail[:200]
        sent += 1
    return ledger
