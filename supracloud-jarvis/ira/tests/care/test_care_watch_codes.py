"""Pairing by the code the watch shows (care/watch_codes.py).

The watch asks for a short code and shows it; someone signed in and allowed to manage the
person's watches types it on the dashboard; the watch, checking with a secret only it holds,
is handed an ordinary pairing code once. These tests run on a stand-in for Redis and stand-ins
for the database calls: the pairing code itself is the one `repository.create_device` makes,
tested with the database in tenancy/test_care_api_db.py.
"""
from __future__ import annotations

import os

import pytest

for _k in ("IRA_SECRET_KEY", "IRA_ADMIN_PASSWORD", "POSTGRES_PASSWORD", "REDIS_PASSWORD", "VLLM_API_KEY"):
    os.environ.setdefault(_k, "test-placeholder")

pytest.importorskip("slowapi")

from fastapi.testclient import TestClient  # noqa: E402

from tests.conftest import make_workspace_principal  # noqa: E402

from care import routes, watch_codes  # noqa: E402

C = "/api/v1/care"
PERSON = "6b0f4f8e-2b1c-4a57-9a51-3e0a6d1c2f11"


class FakeRedis:
    """The few commands watch_codes uses, with expiry on a clock the test can move."""

    def __init__(self):
        self.data: dict[str, tuple[str, float]] = {}
        self.now = 1000.0

    def _live(self, key):
        item = self.data.get(key)
        if item is None or item[1] <= self.now:
            self.data.pop(key, None)
            return None
        return item

    async def set(self, key, value, ex=None, nx=False, xx=False):
        exists = self._live(key) is not None
        if (nx and exists) or (xx and not exists):
            return None
        self.data[key] = (value, self.now + (ex if ex is not None else 10**9))
        return True

    async def get(self, key):
        item = self._live(key)
        return item[0] if item else None

    async def getdel(self, key):
        item = self._live(key)
        self.data.pop(key, None)
        return item[0] if item else None

    async def ttl(self, key):
        item = self._live(key)
        return int(item[1] - self.now) if item else -2


@pytest.fixture
def redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(watch_codes, "get_redis", lambda: fake)
    return fake


# ── The code itself ──────────────────────────────────────────────────────────

def test_a_code_is_six_characters_shown_in_two_threes():
    code = watch_codes.new_code()
    assert len(code) == 6 and set(code) <= set(watch_codes.ALPHABET)
    assert watch_codes.shown("K7P4QX") == "K7P-4QX"


def test_what_is_typed_is_read_forgivingly_but_never_changed_into_another_code():
    assert watch_codes.normalise("k7p-4qx") == "K7P4QX"
    assert watch_codes.normalise(" K7P 4QX ") == "K7P4QX"
    assert watch_codes.normalise("K7P4Q") is None          # too short
    assert watch_codes.normalise("K7P4QXX") is None        # too long
    assert watch_codes.normalise("K0P4QX") is None         # 0 is never shown
    assert watch_codes.normalise("") is None


# ── Start, claim, check ──────────────────────────────────────────────────────

async def test_the_watch_is_handed_its_pairing_code_once_after_the_code_is_typed(redis):
    started = await watch_codes.start(model="Galaxy Watch4", app_version="1.0")
    assert started["expires_in"] == watch_codes.CODE_TTL_S and started["check_every_s"] == watch_codes.CHECK_EVERY_S
    assert (await watch_codes.check(started["check_secret"]))["status"] == "waiting"

    waiting = await watch_codes.take(started["code"].lower())
    assert waiting["model"] == "Galaxy Watch4"
    assert await watch_codes.take(started["code"]) is None, "a code is claimed at most once"

    assert await watch_codes.hand_over(waiting, "cp1.scope.ABCDEFGH")
    assert await watch_codes.check(started["check_secret"]) == {"status": "ready", "pairing_code": "cp1.scope.ABCDEFGH"}
    assert await watch_codes.check(started["check_secret"]) is None, "handed over once"


async def test_only_the_watch_secret_collects_and_nothing_is_kept_in_clear(redis):
    started = await watch_codes.start()
    assert await watch_codes.check("someone-elses-secret-0000000000") is None
    stored = " ".join(v for v, _ in redis.data.values()) + " ".join(redis.data)
    assert started["check_secret"] not in stored


async def test_a_code_lasts_ten_minutes(redis):
    started = await watch_codes.start()
    redis.now += watch_codes.CODE_TTL_S + 1
    assert await watch_codes.take(started["code"]) is None
    assert await watch_codes.check(started["check_secret"]) is None


async def test_a_claim_that_cannot_finish_leaves_the_code_working(redis):
    started = await watch_codes.start()
    waiting = await watch_codes.take(started["code"])
    await watch_codes.put_back(started["code"], waiting)
    assert await watch_codes.take(started["code"]) == waiting


async def test_a_watch_that_stopped_waiting_is_not_handed_anything(redis):
    started = await watch_codes.start()
    waiting = await watch_codes.take(started["code"])
    redis.now += watch_codes.CODE_TTL_S + 1
    assert not await watch_codes.hand_over(waiting, "cp1.scope.ABCDEFGH")


# ── The routes ───────────────────────────────────────────────────────────────

def _client(monkeypatch, redis):
    monkeypatch.setenv("IRA_CARE_ALLOWED_ORIGINS", "")
    from care.server import create_care_app
    app = create_care_app()
    app.dependency_overrides[routes.person_guard] = lambda: None
    app.dependency_overrides[routes.require_workspace_principal] = lambda: make_workspace_principal(role="workspace_admin")
    return TestClient(app)   # no `with`: the lifespan (database, jobs) is not started


def _fresh_limits():
    routes.limiter.reset()


def test_the_three_steps_through_the_api(monkeypatch, redis):
    _fresh_limits()
    managed = []
    monkeypatch.setattr(routes, "ensure_can_manage", lambda p: managed.append(p))

    async def create_device(p, person_id, body):
        assert body["platform"] == "wearos" and body["model"] == "Galaxy Watch4"
        return {"id": "d1", "person_id": str(person_id), "status": "pending", "pairing_code": "cp1.scope.ABCDEFGH"}

    monkeypatch.setattr(routes.repo, "create_device", create_device)
    client = _client(monkeypatch, redis)

    r = client.post(f"{C}/devices/pair/start", json={"model": "Galaxy Watch4", "app_version": "1.0"})
    assert r.status_code == 201
    started = r.json()
    assert len(started["code"]) == 7 and started["code"][3] == "-"

    r = client.post(f"{C}/devices/pair/check", json={"check_secret": started["check_secret"]})
    assert r.status_code == 200 and r.json()["status"] == "waiting"

    r = client.post(f"{C}/people/{PERSON}/devices/claim", json={"code": started["code"]})
    assert r.status_code == 201, r.text
    assert managed, "only those who may manage watches can claim one"
    assert "pairing_code" not in r.json(), "nothing that pairs goes back to whoever typed the code"

    r = client.post(f"{C}/devices/pair/check", json={"check_secret": started["check_secret"]})
    assert r.json() == {"status": "ready", "pairing_code": "cp1.scope.ABCDEFGH"}
    assert client.post(f"{C}/devices/pair/check", json={"check_secret": started["check_secret"]}).status_code == 404


def test_a_wrong_code_is_not_found_and_creates_nothing(monkeypatch, redis):
    _fresh_limits()
    monkeypatch.setattr(routes, "ensure_can_manage", lambda p: None)
    created = []

    async def create_device(p, person_id, body):
        created.append(body)
        return {}

    monkeypatch.setattr(routes.repo, "create_device", create_device)
    client = _client(monkeypatch, redis)
    r = client.post(f"{C}/people/{PERSON}/devices/claim", json={"code": "ABC-DEF"})
    assert r.status_code == 404 and created == []


def test_a_claim_for_someone_not_found_leaves_the_watch_code_working(monkeypatch, redis):
    _fresh_limits()
    monkeypatch.setattr(routes, "ensure_can_manage", lambda p: None)

    async def no_person(p, person_id, body):
        return None

    monkeypatch.setattr(routes.repo, "create_device", no_person)
    client = _client(monkeypatch, redis)
    started = client.post(f"{C}/devices/pair/start", json={}).json()
    assert client.post(f"{C}/people/{PERSON}/devices/claim", json={"code": started["code"]}).status_code == 404
    assert redis.data.get("care:watchcode:code:" + started["code"].replace("-", "")) is not None


def test_a_claim_without_monitoring_consent_is_refused_creates_nothing_and_leaves_the_code_working(monkeypatch, redis):
    """R42, D-157: the repository refuses, the route answers 409 with the reason, and the watch keeps
    showing its code so that the pairing can go ahead once the consent is recorded."""
    _fresh_limits()
    monkeypatch.setattr(routes, "ensure_can_manage", lambda p: None)
    from care import consent

    async def refuse(p, person_id, body):
        raise consent.ActivationRefused()

    monkeypatch.setattr(routes.repo, "create_device", refuse)
    client = _client(monkeypatch, redis)
    started = client.post(f"{C}/devices/pair/start", json={"model": "Galaxy Watch4"}).json()
    r = client.post(f"{C}/people/{PERSON}/devices/claim", json={"code": started["code"]})
    assert r.status_code == 409, r.text
    assert r.json()["detail"].startswith("No current monitoring consent is recorded for this person.")
    assert redis.data.get("care:watchcode:code:" + started["code"].replace("-", "")) is not None, "the code still waits"
    assert client.post(f"{C}/devices/pair/check", json={"check_secret": started["check_secret"]}).json()["status"] == "waiting"


def _budget(limit: str) -> int:
    return int(limit.split("/")[0])


def test_asking_for_codes_and_checking_are_rationed_per_address(monkeypatch, redis):
    _fresh_limits()
    client = _client(monkeypatch, redis)
    budget = _budget(routes.WATCH_CODE_START_LIMIT)
    codes = [client.post(f"{C}/devices/pair/start", json={}).status_code for _ in range(budget + 2)]
    assert codes[:budget] == [201] * budget and set(codes[budget:]) == {429}

    budget = _budget(routes.WATCH_CODE_CHECK_LIMIT)
    codes = [client.post(f"{C}/devices/pair/check", json={"check_secret": "x" * 40}).status_code for _ in range(budget + 2)]
    assert codes[:budget] == [404] * budget and set(codes[budget:]) == {429}
    # A watch checking every few seconds stays well inside the budget.
    assert 60 / watch_codes.CHECK_EVERY_S < budget


def test_typing_codes_is_rationed_per_address(monkeypatch, redis):
    _fresh_limits()
    monkeypatch.setattr(routes, "ensure_can_manage", lambda p: None)
    client = _client(monkeypatch, redis)
    budget = _budget(routes.WATCH_CODE_CLAIM_LIMIT)
    codes = [client.post(f"{C}/people/{PERSON}/devices/claim", json={"code": "ABC-DEF"}).status_code for _ in range(budget + 2)]
    assert codes[:budget] == [404] * budget and set(codes[budget:]) == {429}

