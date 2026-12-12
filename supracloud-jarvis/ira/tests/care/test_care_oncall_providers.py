"""The on-call provider (safety audit R44, D-154): the operations alert goes to a pager-style endpoint
through an interface with a log-only default; a webhook implementation is on only when its address
(https) and secret are set, signed the way the monitoring-centre webhook is."""
from __future__ import annotations

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from care import providers


class _Pager(BaseHTTPRequestHandler):
    received: list = []
    answer = 202

    def do_POST(self):  # noqa: N802 - the http.server name
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        type(self).received.append({"headers": dict(self.headers), "body": body})
        self.send_response(type(self).answer)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"incident_id": "INC-7"}')

    def log_message(self, *a):
        pass


@pytest.fixture
def pager():
    _Pager.received, _Pager.answer = [], 202
    server = HTTPServer(("127.0.0.1", 0), _Pager)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


SECRET = "oncall-test-secret-only"


def test_the_default_on_call_provider_records_and_sends_nothing(caplog):
    p = providers.oncall_from_env({})
    assert isinstance(p, providers.LogOnlyOnCallProvider) and p.configured is False
    d = asyncio.run(p.page(summary="IRA CARE monitoring paused: care_monitoring has not run for over 5 minutes.",
                           detail={"stale": ["care_monitoring"]}, dedupe_key="ira-ops-jobs"))
    assert d.outcome == "logged" and p.log == [("page", "ira-ops-jobs", "IRA CARE monitoring paused: care_monitoring has not run for over 5 minutes.")]


def test_the_webhook_pager_gets_a_signed_request_with_a_dedupe_key(pager):
    p = providers.WebhookOnCallProvider(f"http://127.0.0.1:{pager.server_port}/page", SECRET, timeout=5)
    for _ in range(2):
        d = asyncio.run(p.page(summary="IRA CARE monitoring paused.", detail={"stale": ["care_checkins"]},
                               dedupe_key="ira-ops-jobs"))
        assert d.outcome == "accepted" and d.provider_ref == "INC-7"
    first, second = _Pager.received
    assert first["headers"]["Idempotency-Key"] == second["headers"]["Idempotency-Key"] == "ira-ops-jobs"
    ts, sig = first["headers"]["X-IRA-Timestamp"], first["headers"]["X-IRA-Signature"]
    assert providers.verify_arc(SECRET, ts, first["body"], sig), "the same HMAC scheme as the monitoring centre"
    assert not providers.verify_arc("another", ts, first["body"], sig)
    payload = json.loads(first["body"])
    assert payload["summary"] == "IRA CARE monitoring paused." and payload["detail"] == {"stale": ["care_checkins"]}
    assert payload["service"] == "ira-care" and payload["dedupe_key"] == "ira-ops-jobs"


def test_a_pager_that_refuses_or_is_down_is_recorded_as_failed_never_raised(pager):
    _Pager.answer = 503
    p = providers.WebhookOnCallProvider(f"http://127.0.0.1:{pager.server_port}/page", SECRET, timeout=5)
    d = asyncio.run(p.page(summary="s", detail={}, dedupe_key="k"))
    assert d.outcome == "failed" and "503" in d.detail
    down = providers.WebhookOnCallProvider("http://127.0.0.1:9/page", SECRET, timeout=1)
    d = asyncio.run(down.page(summary="s", detail={}, dedupe_key="k"))
    assert d.outcome == "failed" and "error" in d.detail


def test_the_webhook_pager_is_off_unless_an_https_address_and_a_secret_are_set():
    assert providers.oncall_from_env({"IRA_CARE_ONCALL_WEBHOOK_URL": "https://pager.example.invalid/x"}).configured is False
    assert providers.oncall_from_env({"IRA_CARE_ONCALL_SECRET": "s"}).configured is False
    assert providers.oncall_from_env({"IRA_CARE_ONCALL_WEBHOOK_URL": "http://pager.example.invalid/x",
                                      "IRA_CARE_ONCALL_SECRET": "s"}).configured is False, "plain http: off"
    on = providers.oncall_from_env({"IRA_CARE_ONCALL_WEBHOOK_URL": "https://pager.example.invalid/x",
                                    "IRA_CARE_ONCALL_SECRET": "s"})
    assert on.configured is True and isinstance(on, providers.WebhookOnCallProvider)
