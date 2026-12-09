"""Sample data is never anyone's real health, and every screen must say so.

The demo seed (scripts/demo/seed_demo.py) pairs one sample watch per person and
writes a week of sample readings. Those rows are told apart from a real watch's
by two marks the seed leaves, both read here and nowhere else:

* the sample watch is paired with app version ``SAMPLE_APP_VERSION``;
* sample readings carry source ``SAMPLE_READING_SOURCE``.

A person is "sample-only" while every paired watch of theirs is the sample
one. The scheduler still asks them check-ins, the sample watch never answers,
and the alerts that follow are real rows in the database; shown bare they
alarmed the owner on 8 December 2026 ("many sample SOS alerts escalating at
once"). Alerts and watches of a sample-only person are therefore marked
``sample`` wherever they are listed, so the dashboard can label them and keep
them out of "needs attention now". The moment a real watch is paired to the
person, nothing of theirs is sample any more.
"""
from __future__ import annotations

SAMPLE_APP_VERSION = "demo-seed"
SAMPLE_READING_SOURCE = "simulator"
SAMPLE_WATCH_MODEL = "Sample watch"


def is_sample_device(device: dict) -> bool:
    """The seed's watch: paired with the seed's app version."""
    return device.get("app_version") == SAMPLE_APP_VERSION


async def sample_only_people(conn) -> set:
    """People whose every paired watch is the sample one (a person with no watch at all is not sample:
    their alerts, a missed visit for one, are as real as anyone's)."""
    rows = await conn.fetch(
        "SELECT person_id FROM care_devices WHERE status = 'paired' GROUP BY person_id HAVING bool_and(app_version = $1)",
        SAMPLE_APP_VERSION)
    return {r["person_id"] for r in rows}


__all__ = ["SAMPLE_APP_VERSION", "SAMPLE_READING_SOURCE", "SAMPLE_WATCH_MODEL", "is_sample_device", "sample_only_people"]
