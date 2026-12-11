"""Readings checked as they arrive, day and night.

`confirmed_outside_range` is the one rule: a heart rate counts as outside the
carer's range only when `confirm_readings` readings in a row are outside it and
they span at least `confirm_seconds`. One spike is ignored. An unset range is
no rule. Nothing here knows about the time of day: the night rules differ only
in what happens next (ask first, then the escalation chain), and that is
decided where the rule fires.

`IRA_CARE_HEART_RATE_RULE` is the pilot lock (D-148). `carer`, the default, is
today's behaviour: a carer may set a range and the rule runs. `locked` is for a
pilot build until the regulatory adviser has ruled on the rule
(`docs/compliance/BORDERLINE_FEATURES.md` section 1): no range can be set, a
range already stored drives nothing anywhere, and the watch is told there is
none. The lock changes no other safety behaviour.
"""
from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

LOCKED_MESSAGE = ("A heart-rate range cannot be set in this build: the heart-rate rule is locked until the "
                  "regulatory adviser's decision (IRA_CARE_HEART_RATE_RULE=locked).")


def heart_rate_rule_locked() -> bool:
    """True when this deployment is a pilot build with the heart-rate rule locked."""
    return (os.getenv("IRA_CARE_HEART_RATE_RULE") or "carer").strip().lower() == "locked"


def heart_rate_range(settings: Mapping) -> tuple[Optional[int], Optional[int]]:
    """The range every rule and the watch use: the carer's, or none at all when the rule is locked."""
    if heart_rate_rule_locked():
        return None, None
    return settings.get("heart_rate_min"), settings.get("heart_rate_max")


def without_locked_range(settings: dict) -> dict:
    """A settings row as the API shows it: a stored range is hidden while the rule is locked, so no screen
    shows a range that drives nothing."""
    if heart_rate_rule_locked() and settings:
        return dict(settings, heart_rate_min=None, heart_rate_max=None)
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
