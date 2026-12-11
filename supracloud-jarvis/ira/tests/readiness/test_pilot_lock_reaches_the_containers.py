"""D-149: the pilot lock on the heart-rate rule must reach the server AND the worker.

A setting that the compose file never passes into the containers is a lock that silently does nothing.
Found on 11 December 2026: `IRA_CARE_HEART_RATE_RULE` was documented in deploy/.env.example, but
docker-compose.yml did not forward it, so a pilot that set `locked` in its .env ran the rule anyway.
"""
from __future__ import annotations

import pathlib

import pytest

yaml = pytest.importorskip("yaml")

DEPLOY = pathlib.Path(__file__).resolve().parents[4] / "deploy"
LOCK_VARS = ("IRA_CARE_DEPLOYMENT", "IRA_CARE_HEART_RATE_RULE", "IRA_CARE_HEART_RATE_RULE_DECISION")


def _compose() -> dict:
    return yaml.safe_load((DEPLOY / "docker-compose.yml").read_text())


def test_the_shared_environment_forwards_every_lock_variable_empty_by_default():
    env = _compose()["x-care-env"]
    for name in LOCK_VARS:
        assert name in env, f"{name} is not forwarded to the containers"
        # An unset variable must reach the container as empty, so the server reads it as "not set"
        # (a pilot then starts locked) and never as a value somebody chose.
        assert env[name] == "${" + name + ":-}", (name, env[name])


def test_the_server_and_the_worker_both_use_that_environment():
    services = _compose()["services"]
    users = [n for n, svc in services.items() if all(v in (svc.get("environment") or {}) for v in LOCK_VARS)]
    assert len(users) >= 2, f"only {users} receive the pilot lock; the API and the worker both must"
    assert any("worker" in n for n in users) and any("worker" not in n for n in users)


def test_the_example_env_file_documents_every_lock_variable():
    text = (DEPLOY / ".env.example").read_text()
    for name in LOCK_VARS:
        assert any(line.startswith(name + "=") for line in text.splitlines()), name
