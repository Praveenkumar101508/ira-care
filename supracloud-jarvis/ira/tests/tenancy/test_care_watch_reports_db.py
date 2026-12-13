"""Safety audit R1 (watch side, D-168) against a real PostgreSQL: the watch's last crash and whether
Android's battery saver may stop IRA reach the watch card.

The watch records its last uncaught exception (when, and the exception's class: never the message or
the stack, which can carry a name or words the person said) and sends it in its next report, with
whether the battery-optimisation exemption is granted. A report without the fields keeps the last
values; a crash "kind" that is not a bare class name is refused, so no message can travel in it.
"""
from __future__ import annotations

import datetime as dt
import os

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import client, families, pool  # noqa: E402,F401
from tests.tenancy.test_care_api_db import _pair, _setup_person  # noqa: E402

C = "/api/v1/care"


async def _device(client, fam, person) -> dict:
    client.act_as(fam, "member", "member")
    return (await client.get(f"{C}/people/{person['id']}/status")).json()["devices"][0]


async def test_the_last_crash_and_the_battery_saver_reach_the_watch_card(client, families):
    fam = families["a"]
    person = await _setup_person(client, fam)
    _, token = await _pair(client, fam, person)
    h = {"X-Device-Token": token}
    at = "2026-12-13T04:05:00+00:00"
    r = await client.post(f"{C}/devices/me/report", json={
        "battery_percent": 64, "last_crash_at": at, "last_crash_kind": "IllegalStateException",
        "battery_optimisation_ignored": False}, headers=h)
    assert r.status_code == 200, r.text
    d = await _device(client, fam, person)
    assert (d["last_crash_kind"], d["battery_optimisation_ignored"]) == ("IllegalStateException", False)
    assert dt.datetime.fromisoformat(d["last_crash_at"]) == dt.datetime.fromisoformat(at)

    # A report that says nothing about either keeps the last values.
    r = await client.post(f"{C}/devices/me/report", json={"battery_percent": 63}, headers=h)
    assert r.status_code == 200, r.text
    d = await _device(client, fam, person)
    assert (d["last_crash_kind"], d["battery_optimisation_ignored"]) == ("IllegalStateException", False)

    # A later crash replaces the earlier one; the exemption granted is recorded.
    later = "2026-12-13T05:10:00+00:00"
    r = await client.post(f"{C}/devices/me/report", json={
        "last_crash_at": later, "last_crash_kind": "OutOfMemoryError", "battery_optimisation_ignored": True}, headers=h)
    assert r.status_code == 200, r.text
    d = await _device(client, fam, person)
    assert (d["last_crash_kind"], d["battery_optimisation_ignored"]) == ("OutOfMemoryError", True)
    assert dt.datetime.fromisoformat(d["last_crash_at"]) == dt.datetime.fromisoformat(later)


@pytest.mark.parametrize("kind", [
    "NullPointerException: Mary Smith said help",   # a message after the class
    "java.lang.IllegalStateException",              # a qualified name carries a package, not needed
    "",                                             # nothing
    "Crash at 51.5,-0.12",                          # a position
    "A" * 81,                                       # longer than any class name we send
])
async def test_a_crash_kind_that_is_not_a_bare_class_name_is_refused(client, families, kind):
    fam = families["a"]
    person = await _setup_person(client, fam)
    _, token = await _pair(client, fam, person)
    r = await client.post(f"{C}/devices/me/report", json={
        "last_crash_at": "2026-12-13T04:05:00+00:00", "last_crash_kind": kind}, headers={"X-Device-Token": token})
    assert r.status_code == 422, (kind, r.text)
