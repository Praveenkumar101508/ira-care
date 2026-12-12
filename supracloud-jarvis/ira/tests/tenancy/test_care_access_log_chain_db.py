"""The access log is tamper-evident, and manager writes and alert reads are in it (safety audit
R39 and R35, D-159), on a real PostgreSQL.

Every row written since migration 132 carries its position in the workspace's chain, the hash
of the row before it and its own hash; `care/audit.py::verify_chain` recomputes the chain from
the stored fields. A row changed by the superuser (the append-only trigger disabled, as a
tamperer would) or a row removed by a role the trigger lets delete is found. The daily job
records the answer and the operations status pages on a broken chain. Every test here fails on
main, where the chain columns, the verifier and the write logging do not exist.
"""
from __future__ import annotations

import os
import uuid

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

pytestmark = pytest.mark.skipif(
    not os.getenv("IRA_TEST_DATABASE_DSN"), reason="needs IRA_TEST_DATABASE_DSN (a PostgreSQL with the migrations)")

from care import audit, checkin_cycle as cycle, ops  # noqa: E402
from core.identity.db_context import workspace_connection  # noqa: E402
from tests.tenancy._care_fixtures import ADMIN_DSN, client, families, pool  # noqa: E402,F401

C = "/api/v1/care"


@pytest.fixture(autouse=True)
async def _no_verdict_left_behind():
    """`verify_all_once` records its answer in `job_runs`, which admits every row and is what `ops.status` reads;
    a broken chain left by the tamper tests below would otherwise page the operations check in the next test
    file (test_care_continuous_db.py). Each test starts and ends with no verification on record."""
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        await admin.execute("DELETE FROM job_runs WHERE job = $1", audit.VERIFY_JOB)
        yield
        await admin.execute("DELETE FROM job_runs WHERE job = $1", audit.VERIFY_JOB)
    finally:
        await admin.close()


async def _person(client, fam) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    r = await client.post(f"{C}/people", json={"display_name": "Edith Example", "preferred_name": "Edith",
                                               "timezone": "Europe/London"})
    assert r.status_code == 201, r.text
    return r.json()


async def _log(fam) -> list[dict]:
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        rows = await admin.fetch("SELECT * FROM care_access_log WHERE tenant_id = $1 ORDER BY chain_seq", fam["tenant_id"])
        return [dict(r) for r in rows]
    finally:
        await admin.close()


async def _verify(fam) -> audit.ChainReport:
    async with workspace_connection(cycle.job_principal(fam["tenant_id"], fam["workspace_id"])) as conn:
        return await audit.verify_chain(conn)


async def _write_some(client, fam) -> dict:
    person = await _person(client, fam)
    pid = person["id"]
    s = (await client.get(f"{C}/people/{pid}/settings")).json()
    body = {k: v for k, v in s.items() if k not in ("person_id", "tenant_id", "workspace_id", "set_by", "updated_at")}
    body["quiet_start"], body["quiet_end"] = "22:00", "07:00"
    assert (await client.put(f"{C}/people/{pid}/settings", json=body)).status_code == 200
    r = await client.post(f"{C}/people/{pid}/circle", json={
        "display_name": "Sravani", "role": "family", "relationship": "daughter", "user_id": str(fam["member"])})
    assert r.status_code == 201, r.text
    r = await client.post(f"{C}/people/{pid}/medications", json={"name": "Blue tablet", "dose": "1", "times": ["08:00"]})
    assert r.status_code == 201, r.text
    r = await client.post(f"{C}/people/{pid}/routines", json={"name": "Morning walk", "kind": "activity", "time_of_day": "10:00"})
    assert r.status_code == 201, r.text
    assert (await client.get(f"{C}/alerts")).status_code == 200
    assert (await client.get(f"{C}/people/{pid}/vitals")).status_code == 200
    return person


async def test_manager_writes_and_alert_reads_are_in_the_log_without_personal_data(client, families):
    fam = families["a"]
    person = await _write_some(client, fam)
    rows = await _log(fam)
    kinds = [(r["resource_kind"], r["action"]) for r in rows]
    assert ("settings", "write") in kinds and ("circle", "write") in kinds
    assert ("medication", "write") in kinds and ("routine", "write") in kinds
    assert ("alerts", "view") in kinds and ("vitals", "view") in kinds
    text = " ".join(str(r["detail"]) for r in rows)
    assert "Blue tablet" not in text and "Sravani" not in text and "Edith" not in text, text
    settings_row = next(r for r in rows if r["resource_kind"] == "settings")
    assert str(settings_row["person_id"]) == person["id"] and "quiet_start" in str(settings_row["detail"])


async def test_every_row_is_linked_and_the_chain_verifies(client, families):
    fam = families["a"]
    await _write_some(client, fam)
    rows = await _log(fam)
    assert len(rows) >= 6
    assert [r["chain_seq"] for r in rows] == list(range(1, len(rows) + 1))
    assert rows[0]["prev_hash"] == "" and all(len(r["row_hash"]) == 64 for r in rows)
    for before, after in zip(rows, rows[1:]):
        assert after["prev_hash"] == before["row_hash"]
    report = await _verify(fam)
    assert report.ok and report.checked == len(rows) and report.problems == []
    # The Python verifier reproduces the trigger's hash from the stored fields, independently.
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        rendered = await admin.fetch(audit.CHAIN_QUERY.replace("WHERE chain_seq IS NOT NULL",
                                                               "WHERE chain_seq IS NOT NULL AND tenant_id = $1"),
                                     fam["tenant_id"])
    finally:
        await admin.close()
    for r in rendered:
        assert audit.row_hash(r["prev_hash"], dict(r)) == r["row_hash"]


async def test_the_other_familys_chain_is_separate(client, families):
    a, b = families["a"], families["b"]
    await _write_some(client, a)
    await _write_some(client, b)
    assert (await _verify(a)).ok and (await _verify(b)).ok
    assert [r["chain_seq"] for r in await _log(b)][:3] == [1, 2, 3]


async def test_a_row_changed_by_the_superuser_is_detected(client, families):
    fam = families["a"]
    await _write_some(client, fam)
    rows = await _log(fam)
    target = rows[2]
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        # What a tamperer with the database password would do: switch the append-only trigger off,
        # rewrite the row, switch it back on. The chain does not need the trigger to notice.
        await admin.execute("ALTER TABLE care_access_log DISABLE TRIGGER care_access_log_no_update")
        try:
            await admin.execute("UPDATE care_access_log SET actor_user_id = NULL, detail = '{}'::jsonb WHERE id = $1", target["id"])
        finally:
            await admin.execute("ALTER TABLE care_access_log ENABLE TRIGGER care_access_log_no_update")
    finally:
        await admin.close()
    report = await _verify(fam)
    assert not report.ok
    assert any(f"row {target['chain_seq']}" in p and "no longer match" in p for p in report.problems), report.problems
    assert "Edith" not in " ".join(report.problems)


async def test_a_row_removed_by_a_role_the_trigger_lets_delete_is_detected(client, families):
    fam = families["a"]
    await _write_some(client, fam)
    rows = await _log(fam)
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        await admin.execute("DELETE FROM care_access_log WHERE id = $1", rows[1]["id"])
    finally:
        await admin.close()
    report = await _verify(fam)
    assert not report.ok
    assert any("row 3" in p and "expected sequence 2" in p for p in report.problems), report.problems
    assert any("does not point at the row before it" in p for p in report.problems)


async def test_the_daily_job_records_the_answer_and_the_status_pages_on_a_broken_chain(client, families):
    fam = families["a"]
    await _write_some(client, fam)
    summary = await audit.verify_all_once()
    assert summary["ok"] is True and summary["chains"] >= 1 and summary["checked"] >= 6
    jp = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])
    async with workspace_connection(jp) as conn:
        status = await ops.access_log_chain_status(conn)
        assert status["ok"] is True and status["verified_at"] and status["failed"] == []
        assert ops.needs_alert({"access_log_chain": status}) == []
    rows = await _log(fam)
    admin = await asyncpg.connect(ADMIN_DSN)
    try:
        await admin.execute("DELETE FROM care_access_log WHERE id = $1", rows[0]["id"])
    finally:
        await admin.close()
    summary = await audit.verify_all_once()
    assert summary["ok"] is False
    assert any(f["workspace_id"] == str(fam["workspace_id"]) for f in summary["failed"]), summary
    async with workspace_connection(jp) as conn:
        status = await ops.access_log_chain_status(conn)
        assert status["ok"] is False
        reasons = ops.needs_alert({"access_log_chain": status})
        assert reasons and "hash chain does not verify" in reasons[0] and "R39" in reasons[0]
        full = await ops.status(conn, alert=False)
        assert full["access_log_chain"]["ok"] is False


async def test_the_chain_survives_a_bound_write_from_two_connections(client, families):
    """Two rows written at the same moment take two positions: the advisory lock serialises them
    and the unique index would refuse a fork."""
    import asyncio
    fam = families["a"]
    person = await _person(client, fam)
    pid = uuid.UUID(person["id"])
    jp = cycle.job_principal(fam["tenant_id"], fam["workspace_id"])

    async def _one(i: int):
        async with workspace_connection(jp) as conn:
            await audit.record_access(conn, jp, person_id=pid, resource_kind="checkins", detail={"i": i})

    await asyncio.gather(*(_one(i) for i in range(6)))
    rows = await _log(fam)
    seqs = sorted(r["chain_seq"] for r in rows)
    assert seqs == list(range(1, len(rows) + 1))
    assert (await _verify(fam)).ok
