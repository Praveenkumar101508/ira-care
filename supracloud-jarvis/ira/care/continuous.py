"""Readings checked as they arrive, day and night.

`confirmed_outside_range` is the one rule: a heart rate counts as outside the
carer's range only when `confirm_readings` readings in a row are outside it and
they span at least `confirm_seconds`. One spike is ignored. An unset range is
no rule. Nothing here knows about the time of day: the night rules differ only
in what happens next (ask first, then the escalation chain), and that is
decided where the rule fires.

`IRA_CARE_HEART_RATE_RULE` is the pilot lock (D-148, hardened by D-149). `carer`, the
default, is today's behaviour: a carer may set a range and the rule runs. `locked`
is for a pilot build until the regulatory adviser has ruled on the rule
(`docs/compliance/BORDERLINE_FEATURES.md` section 1): no range can be set, a
range already stored drives nothing anywhere, and the watch is told there is
none. The lock changes no other safety behaviour.

Failing safe (D-149). The rule is unlocked only by an explicit, recognised
setting:

- `IRA_CARE_DEPLOYMENT=pilot` (or any value other than empty or `standard`,
  which is read as a pilot) locks the rule unless BOTH
  `IRA_CARE_HEART_RATE_RULE=carer` AND `IRA_CARE_HEART_RATE_RULE_DECISION=<the
  recorded decision reference>` are set. A pilot that forgets the lock, or
  mistypes it, starts locked.
- Any other deployment keeps today's behaviour when the setting is absent or
  `carer`, and `locked` locks it. A value that is neither (a typo such as
  `lokced`) locks the rule rather than silently running it.

`heart_rate_rule_state()` never raises and says why it decided what it did.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

logger = logging.getLogger("ira.care.continuous")

LOCKED_MESSAGE = ("A heart-rate range cannot be set in this build: the heart-rate rule is locked until the "
                  "regulatory adviser's decision (IRA_CARE_HEART_RATE_RULE=locked).")


RULE_ENV = "IRA_CARE_HEART_RATE_RULE"
DEPLOYMENT_ENV = "IRA_CARE_DEPLOYMENT"
DECISION_ENV = "IRA_CARE_HEART_RATE_RULE_DECISION"
_STANDARD_DEPLOYMENTS = ("", "standard")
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
    """The one place the lock is decided (D-148, D-149). Never raises; an unreadable or unrecognised
    configuration locks the rule."""
    rule = (os.getenv(RULE_ENV) or "").strip().lower()
    deployment = (os.getenv(DEPLOYMENT_ENV) or "").strip().lower()
    decision = (os.getenv(DECISION_ENV) or "").strip()
    pilot = deployment not in _STANDARD_DEPLOYMENTS
    if rule == "locked":
        state = RuleState(True, f"{RULE_ENV}=locked")
    elif pilot:
        if rule == "carer" and decision:
            state = RuleState(False, f"pilot deployment with the rule unlocked by decision {decision}")
        elif rule == "carer":
            state = RuleState(True, f"pilot deployment: {RULE_ENV}=carer needs {DECISION_ENV} naming the "
                                    "recorded decision, so the rule stays locked")
        elif rule == "":
            state = RuleState(True, f"pilot deployment with {RULE_ENV} not set: locked")
        else:
            state = RuleState(True, f"pilot deployment with an unrecognised {RULE_ENV} value: locked")
    elif rule in ("", "carer"):
        state = RuleState(False, "standard deployment: a carer may set a range (today's behaviour)")
    else:
        state = RuleState(True, f"unrecognised {RULE_ENV} value: locked rather than run unreviewed")
    if state.locked and state.reason not in _warned and state.reason != f"{RULE_ENV}=locked":
        _warned.add(state.reason)
        logger.warning("heart-rate rule locked by failing safe: %s", state.reason)
    return state


def heart_rate_rule_locked() -> bool:
    """True when the heart-rate rule is locked: a pilot build, or a configuration that failed safe."""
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


def confirmed_outside_range(readings: Sequence[Mapping], settings: Mapping) -> Optional[RangeBreach]:
    """The newest heart-rate readings, if the trailing run of readings outside
    the range is at least N long and spans long enough. One reading back inside
    the range ends the run. `readings` may be in any order and any kind."""
    low, high = heart_rate_range(settings)
    if low is None and high is None:
        return None
    n = max(1, int(settings.get("heart_rate_confirm_readings", 2)))
    span_needed = int(settings.get("heart_rate_confirm_seconds", 120))
    hr = sorted((r for r in readings if r["kind"] == "heart_rate"), key=lambda r: r["recorded_at"])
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
