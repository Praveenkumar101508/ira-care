"""The quarterly grant review script against a real PostgreSQL (safety audit R39, D-159).

Evidence for its P12-01 classification (tests/tenancy/test_p1201_coverage_is_complete.py, TENANT_WIDE_BY_DESIGN):
run with the database's own connection it lists every care manager and owner of every organisation, binding no
workspace, which is what an operator reviewing grants needs and what no runtime role could do.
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

from scripts import care_grant_review as review  # noqa: E402

UTC = dt.timezone.utc


async def test_the_review_lists_every_organisations_managers_and_owners_without_binding_a_workspace(client, families):
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        assert (await conn.fetchval("SELECT current_setting('app.workspace_id', true)") or "") == "", \
            "the operator's connection binds no workspace"
    finally:
        await conn.close()
    rows = await review.fetch(ADMIN_DSN)
    tenants = {str(r["tenant_id"]) for r in rows}
    assert {str(families["a"]["tenant_id"]), str(families["b"]["tenant_id"])} <= tenants, "both families, one query"
    roles = {(str(r["tenant_id"]), r["role"]) for r in rows}
    for fam in (families["a"], families["b"]):
        assert (str(fam["tenant_id"]), "owner") in roles
    grants = review.review(rows, dt.datetime.now(UTC))
    assert grants and all(g.role in ("owner", "workspace_admin") for g in grants)
    # Nobody in the fixtures has set up two-step sign-in: every grant says so, and the run would exit 2.
    assert all(g.two_step is False for g in grants if str(g.organisation))
    text = review.render(grants, dt.datetime.now(UTC), 90)
    assert "two-step" in text.lower() or "second" in text.lower()
