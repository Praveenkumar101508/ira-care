"""Two-step sign-in is required of care managers (safety audit R34, D-159), on a real PostgreSQL.

A care manager who signed in on a password alone works for the grace period and is told the
date; after it every care route refuses with `two_step_required` and says what to do, while
`GET /care/two-step` still answers. A session that showed a code is never asked. Family members
and viewers are not required unless the deployment says so. When the state cannot be read, the
request is refused, not let through. Every test here fails on main, where `care/twostep.py`,
migration 132 and the `two_step_required` error do not exist.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import os
import uuid

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

pytestmark = pytest.mark.skipif(
    not os.getenv("IRA_TEST_DATABASE_DSN"), reason="needs IRA_TEST_DATABASE_DSN (a PostgreSQL with the migrations)")

from tests.tenancy._care_fixtures import ADMIN_DSN, _principal, client, families, pool  # noqa: E402,F401

C = "/api/v1/care"
UTC = dt.timezone.utc


def _without_code(client, fam, who, role):
    """A session that signed in with a password and nothing else."""
    client.principal = dataclasses.replace(_principal(fam, who, role), amr=("pwd",), authentication_strength="password")
    return client


async def _state(fam, who) -> dict | None:
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        row = await admin.fetchrow("SELECT * FROM care_two_step_state WHERE tenant_id = $1 AND user_id = $2",
                                   fam["tenant_id"], fam[who])
        return dict(row) if row else None
    finally:
        await admin.close()


async def _age_state(fam, who, days: int) -> None:
    """Move the moment the factor became required into the past (the superuser can; the app
    role has no UPDATE on this table)."""
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        await admin.execute("UPDATE care_two_step_state SET first_required_at = NOW() - make_interval(days => $3) "
                            "WHERE tenant_id = $1 AND user_id = $2", fam["tenant_id"], fam[who], days)
    finally:
        await admin.close()


async def test_a_manager_without_a_second_factor_works_inside_the_grace_and_is_told_the_date(client, families):
    fam = families["a"]
    _without_code(client, fam, "admin", "workspace_admin")
    before = dt.datetime.now(UTC)
    r = await client.get(f"{C}/people")
    assert r.status_code == 200, r.text
    r = await client.get(f"{C}/two-step")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["required"] is True and body["satisfied"] is False and body["status"] == "grace"
    assert body["role"] == "workspace_admin" and body["grace_days"] == 7 and "/auth/totp/enroll" in body["how"]
    enrol_by = dt.datetime.fromisoformat(body["enrol_by"])
    assert dt.timedelta(days=6, hours=23) < enrol_by - before < dt.timedelta(days=7, minutes=1)
    state = await _state(fam, "admin")
    assert state is not None and state["first_required_at"] >= before - dt.timedelta(seconds=5)
    # A second request does not move the moment.
    assert (await client.get(f"{C}/people")).status_code == 200
    assert (await _state(fam, "admin"))["first_required_at"] == state["first_required_at"]


async def test_after_the_grace_every_care_route_refuses_and_names_what_to_do(client, families):
    fam = families["a"]
    _without_code(client, fam, "admin", "workspace_admin")
    assert (await client.get(f"{C}/people")).status_code == 200
    await _age_state(fam, "admin", 8)
    r = await client.get(f"{C}/people")
    assert r.status_code == 403, r.text
    body = r.json()
    assert body["error_code"] == "two_step_required"
    assert "Two-step sign-in must be set up" in body["message"] and "authenticator" in body["message"]
    assert "/auth/totp/enroll" in body["safe_details"]["how"] and body["safe_details"]["enrol_by"]
    r = await client.post(f"{C}/people", json={"display_name": "Edith Example", "preferred_name": "Edith",
                                               "timezone": "Europe/London"})
    assert r.status_code == 403 and r.json()["error_code"] == "two_step_required"
    r = await client.get(f"{C}/alerts")
    assert r.status_code == 403
    # The status route is not behind the gate, so the account can still learn why.
    r = await client.get(f"{C}/two-step")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "enrol_required" and r.json()["satisfied"] is False


async def test_a_manager_who_showed_a_code_is_never_asked_and_no_state_is_written(client, families):
    fam = families["a"]
    client.act_as(fam, "admin", "workspace_admin")   # the fixture's principal signed in with a code
    assert (await client.get(f"{C}/people")).status_code == 200
    r = await client.get(f"{C}/two-step")
    assert r.json()["status"] == "satisfied" and r.json()["required"] is True and r.json()["enrol_by"] is None
    assert await _state(fam, "admin") is None


async def test_a_family_member_and_a_viewer_are_not_required(client, families):
    fam = families["a"]
    for who, role in (("member", "member"), ("viewer", "viewer")):
        _without_code(client, fam, who, role)
        assert (await client.get(f"{C}/people")).status_code == 200
        body = (await client.get(f"{C}/two-step")).json()
        assert body["status"] == "not_required" and body["required"] is False and body["satisfied"] is True
        assert await _state(fam, who) is None


async def test_the_roles_setting_can_add_members_and_the_grace_is_configurable(client, families, monkeypatch):
    fam = families["a"]
    monkeypatch.setenv("IRA_CARE_TWO_STEP_ROLES", "workspace_admin, member")
    monkeypatch.setenv("IRA_CARE_TWO_STEP_GRACE_DAYS", "3")
    _without_code(client, fam, "member", "member")
    assert (await client.get(f"{C}/people")).status_code == 200
    body = (await client.get(f"{C}/two-step")).json()
    assert body["status"] == "grace" and body["grace_days"] == 3 and body["role"] == "member"
    await _age_state(fam, "member", 4)
    assert (await client.get(f"{C}/people")).status_code == 403
    # The grace is clamped to 0..90 and an unreadable value means the default.
    from care import twostep
    monkeypatch.setenv("IRA_CARE_TWO_STEP_GRACE_DAYS", "500")
    assert twostep.grace_days() == 90
    monkeypatch.setenv("IRA_CARE_TWO_STEP_GRACE_DAYS", "-2")
    assert twostep.grace_days() == 0
    monkeypatch.setenv("IRA_CARE_TWO_STEP_GRACE_DAYS", "soon")
    assert twostep.grace_days() == 7
    monkeypatch.setenv("IRA_CARE_TWO_STEP_ROLES", "nobody,at,all")
    assert twostep.required_roles() == frozenset({"workspace_admin", "owner"})


async def test_zero_grace_refuses_the_first_request(client, families, monkeypatch):
    fam = families["b"]
    monkeypatch.setenv("IRA_CARE_TWO_STEP_GRACE_DAYS", "0")
    _without_code(client, fam, "admin", "workspace_admin")
    r = await client.get(f"{C}/people")
    assert r.status_code == 403 and r.json()["error_code"] == "two_step_required"
    assert (await client.get(f"{C}/two-step")).json()["status"] == "enrol_required"


async def test_when_the_state_cannot_be_read_the_request_is_refused_not_let_through(client, families, monkeypatch):
    """Failure injection: the state table is unreachable. 'I could not tell' is never 'it is fine'."""
    fam = families["b"]
    from care import twostep

    async def _broken(conn, now):  # noqa: ARG001
        raise RuntimeError("the table is gone")

    monkeypatch.setattr(twostep, "first_required_at", _broken)
    _without_code(client, fam, "admin", "workspace_admin")
    r = await client.get(f"{C}/people")
    assert r.status_code == 503, r.text
    assert r.json()["error_code"] == "dependency_unavailable" and r.json()["retryable"] is True
    r = await client.get(f"{C}/two-step")
    assert r.status_code == 503 and r.json()["error_code"] == "dependency_unavailable"
    # A session that showed a code never touches the state and still works.
    client.act_as(fam, "admin", "workspace_admin")
    assert (await client.get(f"{C}/people")).status_code == 200


async def test_the_state_is_private_to_the_account(client, families):
    """A tenant administrator cannot read when a colleague's grace started, and the app role
    cannot update it: the row is written once."""
    fam = families["a"]
    _without_code(client, fam, "admin", "workspace_admin")
    assert (await client.get(f"{C}/people")).status_code == 200
    app = await asyncpg.connect(os.environ["IRA_TEST_DATABASE_DSN"])
    try:
        await app.execute("SELECT set_config('app.tenant_id', $1, false)", str(fam["tenant_id"]))
        await app.execute("SELECT set_config('app.user_id', $1, false)", str(fam["member"]))
        assert await app.fetchval("SELECT count(*) FROM care_two_step_state") == 0
        await app.execute("SELECT set_config('app.user_id', $1, false)", str(fam["admin"]))
        assert await app.fetchval("SELECT count(*) FROM care_two_step_state") == 1
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app.execute("UPDATE care_two_step_state SET first_required_at = NOW()")
    finally:
        await app.close()
    assert uuid.UUID(str(fam["admin"]))  # the fixture's ids are real uuids
