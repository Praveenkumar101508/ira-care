"""Safety audit R16 (D-170): how long an urgent event may wait on the watch before the fallback.

The watch keeps Help and the start of a fall in an on-disk outbox and retries until the server has
them. When one has waited longer than the person's `fallback_after_s` (care_safety_settings, 120 s by
default, 30 to 900), the watch hands it to its fallback channel. The only channel in any build logs
and sends nothing (watch/.../platform/FallbackChannel.kt); a real second medium is a founder decision.
Here: the server gives the watch the wait, keeps it in range, and a carer can change it.
"""
from __future__ import annotations

import os

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy._care_fixtures import client, families, pool  # noqa: E402,F401
from tests.tenancy.test_care_fall_db import _setup  # noqa: E402

C = "/api/v1/care"


async def _set(client, p, **changes):
    s = (await client.get(f"{C}/people/{p['id']}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    body.update(changes)
    return await client.put(f"{C}/people/{p['id']}/settings", json=body)


async def _watch_is_told(client, p) -> dict:
    return (await client.get(f"{C}/devices/me", headers=p["h"])).json()["fallback"]


async def test_the_watch_is_given_its_fallback_wait_and_a_carer_can_change_it(client, families):
    p = await _setup(client, families["a"])
    assert (await client.get(f"{C}/people/{p['id']}/settings")).json()["fallback_after_s"] == 120, "the default"
    assert await _watch_is_told(client, p) == {"fallback_after_s": 120}
    r = await _set(client, p, fallback_after_s=300)
    assert r.status_code == 200, r.text
    assert await _watch_is_told(client, p) == {"fallback_after_s": 300}


async def test_a_fallback_wait_out_of_range_is_refused_and_the_old_one_kept(client, families):
    p = await _setup(client, families["a"])
    for bad in (29, 0, -1, 901):
        assert (await _set(client, p, fallback_after_s=bad)).status_code == 422, bad
    assert await _watch_is_told(client, p) == {"fallback_after_s": 120}
    for good in (30, 900):
        assert (await _set(client, p, fallback_after_s=good)).status_code == 200, good
        assert await _watch_is_told(client, p) == {"fallback_after_s": good}


async def test_the_database_refuses_a_fallback_wait_out_of_range(client, families):
    import uuid

    import asyncpg as pg
    p = await _setup(client, families["a"])
    conn = await pg.connect(ADMIN_DSN)
    try:
        with pytest.raises(pg.CheckViolationError):
            await conn.execute("UPDATE care_safety_settings SET fallback_after_s = 10 WHERE person_id = $1",
                               uuid.UUID(p["id"]))
    finally:
        await conn.close()
