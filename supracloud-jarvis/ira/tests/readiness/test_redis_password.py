"""Redis asks for a password in the deployment (safety audit R34, D-159).

`deploy/docker-compose.yml` ran Redis with no password and told the care server and worker
to send none. Redis holds the sign-in lockout counters, the rate limits and live state; a
container on the compose network, or a port published by mistake, could read and reset them.
Now the password comes from `.env`, Redis is started with `--requirepass`, the healthcheck
authenticates, and `config.py` already builds the URL with the password it is given."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[4]
COMPOSE = ROOT / "deploy/docker-compose.yml"
ENV_EXAMPLE = ROOT / "deploy/.env.example"


def _compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def test_the_care_processes_send_the_password_from_env_and_never_an_empty_one():
    text = COMPOSE.read_text(encoding="utf-8")
    assert 'REDIS_PASSWORD: ""' not in text
    assert re.search(r"REDIS_PASSWORD: \$\{REDIS_PASSWORD:\?", text), "the password must be required from .env"


def test_redis_itself_asks_for_the_password_and_the_healthcheck_authenticates():
    redis = _compose()["services"]["redis"]
    command = " ".join(redis["command"]) if isinstance(redis["command"], list) else redis["command"]
    assert "--requirepass" in command and "REDIS_PASSWORD" in command, command
    assert "--appendonly yes" in command and "--save 60 1" in command, "durability settings are kept"
    assert "REDIS_PASSWORD" in redis.get("environment", {}), "the container needs the value to start and to check itself"
    health = " ".join(redis["healthcheck"]["test"])
    assert "-a" in health and "REDIS_PASSWORD" in health and "ping" in health, health


def test_the_env_example_names_the_variable_without_a_real_value():
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    line = next((l for l in text.splitlines() if l.startswith("REDIS_PASSWORD=")), None)
    assert line is not None, "deploy/.env.example must list REDIS_PASSWORD"
    assert line.split("=", 1)[1].split("#")[0].strip() == "change-me"


def test_the_runtime_builds_the_url_with_the_password():
    config = (ROOT / "supracloud-jarvis/ira/config.py").read_text(encoding="utf-8")
    assert "redis://:{" in config or 'redis://:{password}' in config.replace("self.redis_password", "password"), \
        "config.py must put the password into the Redis URL"
