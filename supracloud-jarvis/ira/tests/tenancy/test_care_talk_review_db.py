"""Why IRA said what it said, against a real PostgreSQL (safety audit R4, R5, R32; D-160).

Each of IRA's transcript rows carries where the words came from, why the guard refused a sentence, the judge's
reading, a refused promise and an unclear reading (migration 133); GET /transcripts?review=true lists the rows worth a
second look, under the same consent as the transcript. Unclear recogniser text in Talk asks the safety question through
ask-first and opens an `asking` alert; silence is asked again without one. A question about what IRA is gets the
identity line from the rules; the first ever reply to a person ends with the introduction, once.
"""
from __future__ import annotations

import json
import os

import pytest

asyncpg = pytest.importorskip("asyncpg")
pytest.importorskip("httpx")

DSN = os.getenv("IRA_TEST_DATABASE_DSN", "")
ADMIN_DSN = os.getenv("IRA_TEST_ADMIN_DSN", "")
if not DSN or not ADMIN_DSN:
    pytest.skip("IRA_TEST_DATABASE_DSN / IRA_TEST_ADMIN_DSN not set", allow_module_level=True)

from tests.tenancy import _care_fixtures as fx  # noqa: E402
from tests.tenancy._care_fixtures import client, families, pool  # noqa: E402,F401

from care import conversation as conv  # noqa: E402

C = "/api/v1/care"


@pytest.fixture(autouse=True)
def _fake_model():
    conv.use_model(conv.FakeModel())
    yield
    conv.use_model(None)


async def _setup(client, fam) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    person = (await client.post(f"{C}/people", json={"display_name": "Test Person", "preferred_name": "Tess", "timezone": "UTC"})).json()
    await client.post(f"{C}/people/{person['id']}/circle", json={"display_name": "Family Member", "role": "family", "tier": 1,
                      "relationship": "daughter", "user_id": str(fam["member"]), "phone": "+440000000001"})
    await client.post(f"{C}/people/{person['id']}/circle", json={"display_name": "Carer One", "role": "carer", "tier": 1, "phone": "+440000000002"})
    if hasattr(fx, "consent_to_monitoring"):      # D-157: a watch pairs only once consent to monitoring is recorded
        await fx.consent_to_monitoring(client, person["id"])
    r = await client.post(f"{C}/people/{person['id']}/devices", json={"platform": "wearos"})
    assert r.status_code == 201, r.text
    paired = (await client.post(f"{C}/devices/pair", json={"pairing_code": r.json()["pairing_code"]})).json()
    person["h"] = {"X-Device-Token": paired["device_token"]}
    return person


def _lines(text: str) -> list[dict]:
    return [json.loads(ln) for ln in text.splitlines() if ln.strip()]


async def _talk(client, p, text: str) -> tuple[list[str], dict]:
    r = await client.post(f"{C}/devices/me/talk", json={"text": text}, headers=p["h"])
    assert r.status_code == 200, r.text
    lines = _lines(r.text)
    return [ln["sentence"] for ln in lines if "sentence" in ln], lines[-1]


async def _transcripts(client, fam, p, **params) -> dict:
    client.act_as(fam, "admin", "workspace_admin")
    await client.post(f"{C}/people/{p['id']}/consents", json={"kind": "transcripts_family", "granted": True, "granted_by": "person", "granted_by_name": "Tess"})
    client.act_as(fam, "member", "member")
    r = await client.get(f"{C}/people/{p['id']}/transcripts", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def test_each_reply_row_says_where_it_came_from_and_the_review_filter_lists_only_what_needs_a_look(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    # 1. An ordinary chat: the model's words, nothing to review, and the one-off introduction at the end (R32).
    said, done = await _talk(client, p, "I had a lovely walk this morning")
    assert done["source"] == "fake" and done["needs_help"] is False and done["unclear"] is None
    assert said[-1] == conv.INTRODUCTION_LINE and "Tess" in said[0]
    said, _ = await _talk(client, p, "and the roses are out")
    assert conv.INTRODUCTION_LINE not in said, "the introduction is said once"
    # 2. The model claims to be the daughter: the guard stops it, the safe line is spoken, the reason is kept.
    conv.use_model(conv.FakeModel(reply="I'm your daughter, Tess. Shall we have a cup of tea?"))
    said, done = await _talk(client, p, "tell me about the garden")
    assert done["source"] == "template" and not any("daughter" in s for s in said)
    conv.use_model(conv.FakeModel())
    body = await _transcripts(client, fam, p)
    rows = body["transcripts"]
    assert body["review"] is False and {r["speaker"] for r in rows} == {"person", "companion"}
    assert all(r["source"] is None and r["guard_reason"] is None and r["needs_review"] is False for r in rows if r["speaker"] == "person")
    ira = [r for r in rows if r["speaker"] == "companion"]
    assert {r["source"] for r in ira} == {"fake", "template"}
    stopped = [r for r in ira if r["source"] == "template"]
    assert len(stopped) == 1 and stopped[0]["guard_reason"] == "claims to be a person" and stopped[0]["needs_review"] is True
    assert stopped[0]["refused_promise"] is None and stopped[0]["judge"] is None and stopped[0]["unclear"] is None
    assert conv.INTRODUCTION_LINE in min(ira, key=lambda r: r["created_at"])["text"]
    # 3. The review filter: only that row, and the read is logged with the filter.
    body = await _transcripts(client, fam, p, review="true")
    assert body["review"] is True and body["count"] == 1 and body["transcripts"][0]["id"] == stopped[0]["id"]
    client.act_as(fam, "admin", "workspace_admin")
    log = (await client.get(f"{C}/people/{p['id']}/access-log")).json()["entries"]
    reads = [e for e in log if e["resource_kind"] == "transcript"]
    assert {e["detail"].get("review") for e in reads} == {True, False}


async def test_unclear_speech_in_talk_asks_the_safety_question_through_ask_first_and_silence_is_asked_again(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    said, done = await _talk(client, p, "um er")
    assert said == [conv.NOT_HEARD_LINE.format(name="Tess")] and done["needs_help"] is False and done["unclear"] == "nothing heard"
    assert conv.INTRODUCTION_LINE not in said, "the introduction never rides on an unclear turn's heels"
    said, done = await _talk(client, p, "I've fal")
    assert done["needs_help"] is True and done["unclear"] == "distress fragment" and done["source"] == "rules"
    assert done["action"]["kind"] == "safety_check" and done["action"]["alert_id"]
    assert said == [conv.UNCLEAR_LINE.format(name="Tess")]
    client.act_as(fam, "admin", "workspace_admin")
    alerts = (await client.get(f"{C}/alerts", params={"open_only": "false"})).json()["alerts"]
    assert [a for a in alerts if a["person_id"] == p["id"]][0]["kind"] == "concerning_phrase"
    assert [a for a in alerts if a["person_id"] == p["id"]][0]["status"] == "asking"
    rows = (await _transcripts(client, fam, p, review="true"))["transcripts"]
    assert sorted(r["unclear"] for r in rows) == ["distress fragment", "nothing heard"]
    assert all(r["speaker"] == "companion" and r["source"] == "rules" and r["needs_review"] for r in rows)


async def test_asking_what_ira_is_gets_the_identity_line_from_the_rules_never_the_model(client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    conv.use_model(conv.FakeModel(reply="I'm your daughter, Tess."))
    for question in ("are you real", "who are you", "are you my daughter"):
        said, done = await _talk(client, p, question)
        assert done["source"] == "rules" and done["needs_help"] is False
        assert said[0] == conv.IDENTITY_LINE.format(carer="Carer One"), question
    rows = (await _transcripts(client, fam, p))["transcripts"]
    assert all(r["source"] == "rules" and not r["needs_review"] for r in rows if r["speaker"] == "companion")


async def test_the_review_fields_are_refused_on_the_persons_own_rows(pool, client, families):
    fam = families["a"]
    p = await _setup(client, fam)
    async with pool.acquire() as conn:
        await conn.execute("SELECT set_config('app.tenant_id', $1, false), set_config('app.workspace_id', $2, false), "
                           "set_config('app.user_id', $3, false)", str(fam["tenant_id"]), str(fam["workspace_id"]), str(fam["admin"]))
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute("INSERT INTO care_transcripts (person_id, speaker, text, source) VALUES ($1, 'person', 'hello', 'rules')",
                               __import__("uuid").UUID(p["id"]))
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute("INSERT INTO care_transcripts (person_id, speaker, text, refused_promise) VALUES ($1, 'companion', 'x', 'money')",
                               __import__("uuid").UUID(p["id"]))
