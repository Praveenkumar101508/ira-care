"""The demo server's paced reply (C-12.a): a streamed reply passed on one line at a time.

The phone emulator journey asks the demo server (only with IRA_DEMO_FAULTS=1) to space the lines
of IRA's Talk reply, as a slow model would, and reads back when each line left. These checks run
the switch on a small app with a streamed route: the lines arrive whole, in order, spaced, and
each send time is kept; other routes and a second reply are untouched.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.responses import StreamingResponse

ROOT = Path(__file__).resolve().parents[4]


def _fault_switch():
    """install_fault_switch from the demo script. Importing the script fills os.environ (edition,
    database, placeholder keys) and sys.path for the demo process; all of that is put back at once,
    so no other test sees it (73 backend tests failed in CI when it leaked)."""
    env, path, modules = dict(os.environ), list(sys.path), set(sys.modules)
    try:
        spec = importlib.util.spec_from_file_location("demo_api_for_pace", ROOT / "scripts" / "demo" / "api.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.install_fault_switch
    finally:
        os.environ.clear()
        os.environ.update(env)
        sys.path[:] = path
        for name in set(sys.modules) - modules:
            if name == "demo" or name.startswith("demo."):
                del sys.modules[name]


def _app() -> FastAPI:
    app = FastAPI()

    @app.post("/people/p1/talk")
    async def talk():
        async def body():
            yield b'{"sentence": "Hello."}\n{"sentence": "How are you?"}\n'
            yield b'{"done": true}\n'
        return StreamingResponse(body(), media_type="application/x-ndjson")

    _fault_switch()(app)
    return app


def test_the_next_reply_is_spaced_line_by_line_and_each_send_time_kept():
    c = TestClient(_app())
    assert c.post("/_demo/pace", json={"suffix": "/talk", "gap_s": 0.4, "count": 1}).status_code == 200
    t0 = time.time()
    r = c.post("/people/p1/talk")
    took = time.time() - t0
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    assert r.text.splitlines() == ['{"sentence": "Hello."}', '{"sentence": "How are you?"}', '{"done": true}']
    lines = c.get("/_demo/pace").json()["lines"]
    assert len(lines) == 3
    gaps = [b["at"] - a["at"] for a, b in zip(lines, lines[1:])]
    assert all(g >= 0.35 for g in gaps) and took >= 0.75
    # Only `count` replies are paced: the next one comes at once.
    t0 = time.time()
    assert len(c.post("/people/p1/talk").text.splitlines()) == 3
    assert time.time() - t0 < 0.3


def test_the_gap_is_bounded():
    c = TestClient(_app())
    assert c.post("/_demo/pace", json={"gap_s": 0}).status_code == 422
    assert c.post("/_demo/pace", json={"gap_s": 60}).status_code == 422


def test_loading_the_switch_leaves_the_environment_as_it_was():
    before, path = dict(os.environ), list(sys.path)
    _fault_switch()
    assert dict(os.environ) == before and sys.path == path
