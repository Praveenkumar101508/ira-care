"""Wellness readings the person chose to share (D-142).

Steps, heart rate, resting heart rate, sleep, blood oxygen and active minutes, each marked with
where it came from: the IRA watch, the person's own phone reading Health Connect (Samsung Health,
for example), or, later, Apple Health. The family and carers see where every number came from.

The person chooses, kind by kind, what is shared (`care_consents` 'health_share_<kind>'). A
reading of a kind that is not shared is not stored, and a kind that stops being shared is no
longer shown.

**Wellness only.** Nothing here raises an alert, opens a safety check, escalates or gives advice,
and no safety rule reads `care_health_readings` (the tests hold this). Blood oxygen in particular
is shown as "a wellness reading, not for medical use", the way Samsung and Apple show it, and
drives nothing until it is clinically validated.
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Iterable, Mapping, Optional

from . import consent

#: kind -> (unit, lowest, highest, period, label). A value outside the range is refused, not clipped.
KINDS: dict[str, tuple[str, float, float, str, str]] = {
    "steps": ("count", 0, 200_000, "day", "Steps"),
    "heart_rate": ("bpm", 25, 250, "sample", "Heart rate"),
    "resting_heart_rate": ("bpm", 25, 200, "day", "Resting heart rate"),
    "sleep_minutes": ("min", 0, 1_440, "day", "Sleep"),
    "spo2": ("%", 50, 100, "sample", "Blood oxygen"),
    "active_minutes": ("min", 0, 1_440, "day", "Active minutes"),
}

#: Where a reading came from, as stored, and how it is named on every screen.
ORIGINS: dict[str, str] = {
    "ira_watch": "IRA watch",
    "health_connect": "Health Connect",
    "apple_health": "Apple Health",
}

#: Shown with every blood oxygen value.
SPO2_NOTE = "A wellness reading, not for medical use. IRA does not raise alerts from it."

CONSENT_PREFIX = "health_share_"


class ReadingRefused(ValueError):
    """A reading that breaks the contract: the whole batch is refused (422)."""


def consent_kind(kind: str) -> str:
    return CONSENT_PREFIX + kind


CONSENT_KINDS: tuple[str, ...] = tuple(consent_kind(k) for k in KINDS)


def origin_label(origin: str, origin_app: str = "") -> str:
    """"Samsung Health via Health Connect", "Health Connect", "IRA watch", "Apple Health"."""
    if origin == "health_connect" and origin_app.strip():
        return f"{origin_app.strip()} via Health Connect"
    return ORIGINS.get(origin, origin)


def shared_kinds(consent_rows: Iterable[Mapping]) -> set[str]:
    """The kinds the person shares now: the latest record for each, granted and not revoked."""
    out = set()
    for kind, row in consent.effective_consents(consent_rows).items():
        if kind.startswith(CONSENT_PREFIX) and row["granted"] and row.get("revoked_at") is None:
            k = kind[len(CONSENT_PREFIX):]
            if k in KINDS:
                out.add(k)
    return out


async def shared_for_person(conn, person_id) -> set[str]:
    rows = [dict(r) for r in await conn.fetch(
        "SELECT kind, granted, recorded_at, revoked_at FROM care_consents WHERE person_id = $1 AND kind LIKE 'health\\_share\\_%'",
        person_id)]
    return shared_kinds(rows)


def check(reading: Mapping) -> dict:
    """One reading against the contract; the normalised row, or ReadingRefused."""
    kind = reading.get("kind")
    if kind not in KINDS:
        raise ReadingRefused(f"kind must be one of {tuple(KINDS)}")
    unit, low, high, period, _ = KINDS[kind]
    value = float(reading["value"])
    if not (low <= value <= high):
        raise ReadingRefused(f"{kind} must be between {low:g} and {high:g} {unit}")
    when = reading["recorded_at"]
    if when.tzinfo is None:
        raise ReadingRefused("recorded_at must carry a time zone")
    if when > dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10):
        raise ReadingRefused("recorded_at is in the future")
    return {"kind": kind, "value": value, "unit": unit, "period": period, "recorded_at": when.isoformat()}


async def record(conn, person_id, readings: list[Mapping], *, origin: str, origin_app: str = "",
                 device_id=None) -> dict:
    """Store what is shared; say what was not. Re-sent readings are ignored, not duplicated."""
    if origin not in ORIGINS:
        raise ReadingRefused(f"origin must be one of {tuple(ORIGINS)}")
    rows = [check(r) for r in readings]
    shared = await shared_for_person(conn, person_id)
    keep = [r for r in rows if r["kind"] in shared]
    not_shared = sorted({r["kind"] for r in rows} - shared)
    stored = 0
    if keep:
        out = await conn.fetch(
            """
            INSERT INTO care_health_readings (person_id, device_id, kind, value, unit, period, recorded_at, origin, origin_app)
            SELECT $1, $2, r.kind, r.value, r.unit, r.period, r.recorded_at, $4, $5
              FROM jsonb_to_recordset($3::jsonb)
                   AS r(kind text, value double precision, unit text, period text, recorded_at timestamptz)
            ON CONFLICT (person_id, kind, origin, period, recorded_at) DO NOTHING
            RETURNING id
            """, person_id, device_id, json.dumps(keep), origin, origin_app.strip()[:60])
        stored = len(out)
    return {"stored": stored, "not_shared": not_shared, "shared": sorted(shared)}


def _day(ts: dt.datetime, tz) -> str:
    return ts.astimezone(tz).date().isoformat()


def summarise(rows: list[Mapping], shared: set[str], *, tz=dt.timezone.utc) -> dict:
    """Per shared kind: a value per day (the day's total, or the day's average for a sample
    kind, with its low and high) and the latest reading with its time and where it came from."""
    out: dict[str, dict] = {}
    for kind in KINDS:
        if kind not in shared:
            continue
        unit, _, _, period, label = KINDS[kind]
        mine = [r for r in rows if r["kind"] == kind]
        days: dict[str, list[float]] = {}
        for r in mine:
            days.setdefault(_day(r["recorded_at"], tz), []).append(float(r["value"]))
        daily = []
        for day in sorted(days):
            vs = days[day]
            if period == "day":
                daily.append({"day": day, "value": max(vs)})
            else:
                daily.append({"day": day, "value": round(sum(vs) / len(vs), 1), "low": min(vs), "high": max(vs)})
        latest = max(mine, key=lambda r: r["recorded_at"], default=None)
        entry = {"label": label, "unit": unit, "daily": daily, "latest": None}
        if latest is not None:
            entry["latest"] = {"value": float(latest["value"]), "recorded_at": latest["recorded_at"].isoformat(),
                               "source": origin_label(latest["origin"], latest.get("origin_app", ""))}
        if kind == "spo2":
            entry["note"] = SPO2_NOTE
        out[kind] = entry
    return {"shared": sorted(shared), "kinds": out}


async def summary_for(conn, person: Mapping, *, days: int) -> dict:
    shared = await shared_for_person(conn, person["id"])
    rows: list[dict] = []
    if shared:
        rows = [dict(r) for r in await conn.fetch(
            "SELECT kind, value, recorded_at, origin, origin_app FROM care_health_readings "
            "WHERE person_id = $1 AND kind = ANY($2::text[]) AND recorded_at >= NOW() - make_interval(days => $3) "
            "ORDER BY recorded_at", person["id"], sorted(shared), days)]
    tz = dt.timezone.utc
    name: Optional[str] = person.get("timezone")
    if name:
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(name)
        except Exception:  # an unknown zone falls back to UTC rather than failing the read
            tz = dt.timezone.utc
    out = summarise(rows, shared, tz=tz)
    out["days"] = days
    return out
