"""The mail settings must reach the server and the worker.

Found on 14 December 2026: docs/DEPLOY.md told the operator to set SMTP_HOST and the other mail
settings in deploy/.env, but docker-compose.yml forwarded none of them, so a server set up for mail
sent nothing (sign-up, invitations) and alert emails stayed off without a word.
"""
from __future__ import annotations

import pathlib

import pytest

yaml = pytest.importorskip("yaml")

DEPLOY = pathlib.Path(__file__).resolve().parents[4] / "deploy"
SIGNUP_MAIL = ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM")
ALERT_MAIL = ("IRA_CARE_SMTP_HOST", "IRA_CARE_SMTP_PORT", "IRA_CARE_SMTP_FROM",
              "IRA_CARE_SMTP_USERNAME", "IRA_CARE_SMTP_PASSWORD", "IRA_CARE_SMTP_STARTTLS")
MAIL_VARS = SIGNUP_MAIL + ALERT_MAIL


def _compose() -> dict:
    return yaml.safe_load((DEPLOY / "docker-compose.yml").read_text())


def test_the_shared_environment_forwards_every_mail_setting_empty_by_default():
    env = _compose()["x-care-env"]
    for name in MAIL_VARS:
        assert name in env, f"{name} is not forwarded to the containers"
        # Unset reaches the container as empty: no mail is sent until the operator sets a host.
        # SMTP_PORT is the exception: the server's settings read it as a number and refuse to start
        # on an empty one, so it reaches the container as 587 (found on 14 December 2026 in CI).
        default = "587" if name == "SMTP_PORT" else ""
        assert env[name] == "${" + name + ":-" + default + "}", (name, env[name])


def test_the_server_and_the_worker_both_receive_them():
    services = _compose()["services"]
    users = [n for n, svc in services.items() if all(v in (svc.get("environment") or {}) for v in MAIL_VARS)]
    assert any("worker" in n for n in users) and any("worker" not in n for n in users), users


def test_the_example_env_file_lists_every_mail_setting_without_a_value():
    lines = (DEPLOY / ".env.example").read_text().splitlines()
    for name in MAIL_VARS:
        found = [l for l in lines if l.startswith(name + "=")]
        assert found, name
        # No example value (a key must never be committed here) and no comment on the line: compose
        # reads "SMTP_PORT=  # text" as the value "# text", which stopped the API in CI.
        assert found[0].strip() == name + "=", found[0]
