"""Does the conversation model's server answer? (risk R3, docs/safety/RISK_AUDIT.md)

No alert path calls the model: when it is down, check-in questions fall back to the set questions
and talk to a fixed line (care/conversation.py), and nobody is in danger for it. But nobody knew
either: `/ops/status` named the model and nothing more. This probe asks the model server whether it
is there, with a hard 2 s limit, and keeps the time the outage began, so `care/ops.py` can tell the
operations contact once it has lasted longer than a restart should.

The probe is for the status page only (`ops.status`, which the dashboard polls and the worker's
container health check reads). Nothing on an alert path imports this module
(tests/care/test_care_release_and_model_health.py::test_the_probe_touches_no_safety_module).

Setting (environment, documented in docs/DEPLOY.md section 3):
  IRA_CARE_MODEL_DOWN_ALERT_S   tell the operations contact once the server has not answered for
                                this many seconds (default 600; at least 30, so one restart never pages)

What "reachable" means: the server answered `/api/ps` (Ollama's list of loaded models, a few
milliseconds) within the limit. A server that answers but has not loaded the model yet is
reachable (`loaded` is false); a connection refused or a 2 s silence is not. The fake model and
`IRA_CARE_MODEL=off` have no server, so they are reachable with `probe` "none".
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
from typing import Optional

logger = logging.getLogger("ira.care.model_health")

PROBE_TIMEOUT_S = 2.0
DEFAULT_DOWN_ALERT_S = 600

_down_since: Optional[dt.datetime] = None


def down_alert_s() -> int:
    raw = (os.getenv("IRA_CARE_MODEL_DOWN_ALERT_S") or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_DOWN_ALERT_S
    return value if value >= 30 else DEFAULT_DOWN_ALERT_S


def _servers(model) -> list:
    """The Ollama-backed models behind `model`: the chain's members, or the model itself."""
    members = getattr(model, "models", None)
    candidates = list(members) if members else [model]
    return [m for m in candidates if callable(getattr(m, "loaded", None))]


async def probe(now: Optional[dt.datetime] = None, *, model=None) -> dict:
    """{name, reachable, loaded, checked_at, down_for_s, probe}. Never raises; never waits past the limit."""
    global _down_since
    from . import conversation
    now = now or dt.datetime.now(dt.timezone.utc)
    model = model if model is not None else conversation.configured_model()
    name = model.name if model is not None else "off"
    servers = _servers(model) if model is not None else []
    if not servers:
        reachable, loaded, how = True, None, "none"
    else:
        how = "ollama /api/ps"
        reachable, loaded = False, None
        for server in servers:
            try:
                answer = await asyncio.wait_for(server.loaded(), PROBE_TIMEOUT_S)
            except Exception:  # noqa: BLE001 - a probe that fails is "did not answer"
                answer = None
            if answer is not None:
                reachable, loaded = True, bool(answer)
                break
    if reachable:
        _down_since = None
        down_for_s = 0
    else:
        if _down_since is None or _down_since > now:
            _down_since = now
        down_for_s = int((now - _down_since).total_seconds())
    return {"name": name, "reachable": reachable, "loaded": loaded, "checked_at": now.isoformat(),
            "down_for_s": down_for_s, "probe": how}


def alert_due(report: dict) -> bool:
    """Down for at least IRA_CARE_MODEL_DOWN_ALERT_S."""
    return not report.get("reachable", True) and int(report.get("down_for_s") or 0) >= down_alert_s()


def reset() -> None:
    """Test hook: forget the outage."""
    global _down_since
    _down_since = None
