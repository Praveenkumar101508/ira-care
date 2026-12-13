"""Readings checked as they arrive, day and night.

`confirmed_outside_range` is the one rule: a heart rate counts as outside the
carer's range only when `confirm_readings` readings in a row are outside it and
they span at least `confirm_seconds`. One spike is ignored. An unset range is
no rule. Nothing here knows about the time of day: the night rules differ only
in what happens next (ask first, then the escalation chain), and that is
decided where the rule fires.

`IRA_CARE_HEART_RATE_RULE` is the lock on that rule (D-148, hardened by D-149, made the default
everywhere by D-163). `locked`, the default in EVERY deployment, means: no range can be set, a
range already stored drives nothing anywhere, and the watch is told there is none. `carer` means
a carer may set a range and the rule runs; it is accepted only with the recorded decision that
unlocked it. The lock changes no other safety behaviour.

Failing safe (D-149, D-163). The rule is unlocked only by an explicit, recognised setting, in a
pilot and in a standard deployment alike:

- Unset or empty: locked.
- `carer` alone: locked (the setting names no decision).
- `carer` AND `IRA_CARE_HEART_RATE_RULE_DECISION=<the recorded decision reference>` (not blank):
  the rule runs. This is the only way to unlock it.
- `locked`: locked, whatever else is set.
- Any other value (a typo such as `lokced`): locked rather than silently running an unreviewed
  physiological rule.

`IRA_CARE_DEPLOYMENT` no longer changes the outcome (it did under D-149, when a standard
deployment ran the rule by default); it is still read so the reason can say which kind of
deployment decided, and an unreadable value is still named as a pilot.

Poor signal (D-163, R14). A reading may carry `quality` (`ok`, `poor` or `unknown`). A heart-rate
reading whose quality is `poor` is never counted by `confirmed_outside_range`, locked or not.

`heart_rate_rule_state()` never raises and says why it decided what it did.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

logger = logging.getLogger("ira.care.continuous")

LOCKED_MESSAGE = ("A heart-rate range cannot be set: the heart-rate rule is locked in every deployment until a "
                  "recorded decision unlocks it (IRA_CARE_HEART_RATE_RULE=carer with "
                  "IRA_CARE_HEART_RATE_RULE_DECISION naming the decision).")


RULE_ENV = "IRA_CARE_HEART_RATE_RULE"
DEPLOYMENT_ENV = "IRA_CARE_DEPLOYMENT"
DECISION_ENV = "IRA_CARE_HEART_RATE_RULE_DECISION"
_STANDARD_DEPLOYMENTS = ("", "standard")
#: The values a reading's `quality` may take (schemas.Reading). Anything else is refused at the door.
READING_QUALITIES = ("ok", "poor", "unknown")
POOR_SIGNAL = "poor"
_warned: set[str] = set()


@dataclass(frozen=True)
class RuleState:
    """Whether the heart-rate rule is locked, and the reason, in words a log or a screen can show."""
    locked: bool
    reason: str

    @property
    def mode(self) -> str:
        return "locked" if self.locked else "carer"


def heart_rate_rule_state() -> RuleState:
    """The one place the lock is decided (D-148, D-149, D-163). Never raises; an unreadable, missing or
    unrecognised configuration locks the rule. Only `carer` together with a named decision unlocks it, in
    any deployment."""
    rule = (os.getenv(RULE_ENV) or "").strip().lower()
    deployment = (os.getenv(DEPLOYMENT_ENV) or "").strip().lower()
    decision = (os.getenv(DECISION_ENV) or "").strip()
    where = "pilot deployment" if deployment not in _STANDARD_DEPLOYMENTS else "standard deployment"
    if rule == "locked":
        state = RuleState(True, f"{RULE_ENV}=locked")
    elif rule == "carer" and decision:
        state = RuleState(False, f"{where} with the rule unlocked by decision {decision}")
    elif rule == "carer":
        state = RuleState(True, f"{where}: {RULE_ENV}=carer needs {DECISION_ENV} naming the "
                                "recorded decision, so the rule stays locked")
    elif rule == "":
        state = RuleState(True, f"{where} with {RULE_ENV} not set: locked (the default everywhere, D-163)")
    else:
        state = RuleState(True, f"unrecognised {RULE_ENV} value in a {where}: locked rather than run unreviewed")
    if state.locked and state.reason not in _warned and state.reason != f"{RULE_ENV}=locked":
        _warned.add(state.reason)
        logger.warning("heart-rate rule locked by failing safe: %s", state.reason)
    return state


def heart_rate_rule_locked() -> bool:
    """True when the heart-rate rule is locked: the default, or a configuration that failed safe."""
    return heart_rate_rule_state().locked


def heart_rate_range(settings: Mapping) -> tuple[Optional[int], Optional[int]]:
    """The range every rule and the watch use: the carer's, or none at all when the rule is locked."""
    if heart_rate_rule_locked():
        return None, None
    return settings.get("heart_rate_min"), settings.get("heart_rate_max")


def without_locked_range(settings: dict) -> dict:
    """A settings row as the API shows it: a stored range is hidden while the rule is locked, so no screen
    shows a range that drives nothing, and the row says why (`heart_rate_rule: "locked"`)."""
    if heart_rate_rule_locked() and settings:
        # `heart_rate_rule` appears only while locked, so an unlocked response is exactly what it was before.
        return dict(settings, heart_rate_min=None, heart_rate_max=None, heart_rate_rule="locked")
    return settings


def range_refusal(body: Mapping) -> Optional[str]:
    """Why a settings write is refused: a range in the body while the rule is locked. None otherwise."""
    if heart_rate_rule_locked() and (body.get("heart_rate_min") is not None or body.get("heart_rate_max") is not None):
        return LOCKED_MESSAGE
    return None


@dataclass(frozen=True)
class RangeBreach:
    values: tuple[float, ...]
    first_at: dt.datetime
    last_at: dt.datetime
    low: Optional[int]
    high: Optional[int]

    @property
    def summary(self) -> str:
        shown = ", ".join(f"{v:g}" for v in self.values)
        span = int((self.last_at - self.first_at).total_seconds())
        return (f"Heart rate readings {shown} over {span} seconds are outside the range set for this "
                f"person ({self.low if self.low is not None else 'no lower'} to "
                f"{self.high if self.high is not None else 'no upper'}).")


def _outside(value: float, low: Optional[int], high: Optional[int]) -> bool:
    return (low is not None and value < low) or (high is not None and value > high)


def poor_signal(reading: Mapping) -> bool:
    """True when the sensor itself marked the reading as poor (`quality: "poor"`, D-163). A reading with no
    quality, or any other quality, is not poor: only the sensor's own word takes a reading out of the rule."""
    return reading.get("quality") == POOR_SIGNAL


def confirmed_outside_range(readings: Sequence[Mapping], settings: Mapping) -> Optional[RangeBreach]:
    """The newest heart-rate readings, if the trailing run of readings outside
    the range is at least N long and spans long enough. One reading back inside
    the range ends the run. `readings` may be in any order and any kind. A
    reading the sensor marked as poor signal is left out entirely (D-163): it
    neither extends the run nor ends it."""
    low, high = heart_rate_range(settings)
    if low is None and high is None:
        return None
    n = max(1, int(settings.get("heart_rate_confirm_readings", 2)))
    span_needed = int(settings.get("heart_rate_confirm_seconds", 120))
    hr = sorted((r for r in readings if r["kind"] == "heart_rate" and not poor_signal(r)),
                key=lambda r: r["recorded_at"])
    tail: list = []
    for r in reversed(hr):
        if not _outside(float(r["value"]), low, high):
            break
        tail.insert(0, r)
    if len(tail) < n:
        return None
    first, last = tail[0]["recorded_at"], tail[-1]["recorded_at"]
    if n > 1 and (last - first).total_seconds() < span_needed:
        return None
    return RangeBreach(tuple(float(r["value"]) for r in tail), first, last, low, high)


def movement_since(readings: Sequence[Mapping], since: dt.datetime) -> Optional[float]:
    """Steps and movement counts since `since`; None when nothing was recorded."""
    total, seen = 0.0, False
    for r in readings:
        if r["kind"] in ("steps", "movement") and r["recorded_at"] >= since:
            total += float(r["value"])
            seen = True
    return total if seen else None
