#!/usr/bin/env python3
"""Judge one endurance test from the device's diagnostics reports (D-151).

The 24-hour workload (D20) used to ask for a watch worn for 24 hours with a connected test server, but the
watch test-server workflow stays up for 5 hours at most (a standard GitHub runner stops a job at 6). The
three results below are separate, and no one of them is ever built from another:

  A  local device endurance     24 h, unplugged, no server needed: battery, survival, restarts, sampling gaps,
                                 the offline queue. Says NOTHING about connected operation.
  B  connected engineering      one server session of 5 h at most: check-ins, conversations, sync, Help, synthetic
                                 fall, acknowledgement, recovery from a connection failure.
  C  continuous 24 h connected  the watch AND a persistent server observed together for 24 h without a restart.
                                 Needs a server that stays up for a day; a CI runner cannot qualify.

    endurance_check.py A --start start.json --end end.json
    endurance_check.py B --session session.json
    endurance_check.py C --start start.json --end end.json --server-log server_health.json --environment persistent

Exit code 0 only for `pass`. `incomplete` and `blocked` are 3 and 4, a `fail` is 1. Evidence is read, never invented:
a missing field is reported as missing, not assumed good.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Optional

LOW_BATTERY_LINE = 15            # the product's default low-battery alert level (percent)
A_MIN_HOURS = 23.5               # a 24-hour test needs the watch observed for (almost) all of them
B_MAX_HOURS = 5.0                # the longest the test server stays up (watch-device-test.yml)
C_MIN_HOURS = 23.5
C_MIN_UPTIME = 0.99
C_MAX_SERVER_GAP_MIN = 10.0
CRASH_REASONS = ("CRASH", "CRASH_NATIVE", "ANR", "INITIALIZATION_FAILURE")
B_STEPS = ("checkins_answered", "ai_conversations", "sensor_sync", "help_acknowledged", "synthetic_fall_alert",
           "connection_loss_recovered")


def _t(value: Optional[str]) -> Optional[dt.datetime]:
    if not value:
        return None
    try:
        t = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _pct(report: dict) -> Optional[int]:
    try:
        return int(str((report.get("battery") or {}).get("percent_now")).rstrip("%"))
    except (TypeError, ValueError):
        return None


def _result(test: str, verdict: str, reasons: list, facts: Optional[dict] = None) -> dict:
    return {"test": test, "verdict": verdict, "reasons": reasons, "facts": facts or {},
            "scope": {"A": "the watch alone, offline: says nothing about connected operation",
                      "B": "a short connected session: says nothing about 24-hour operation",
                      "C": "the watch and a persistent server, observed together for 24 hours"}[test]}


def check_a(start: dict, end: dict) -> dict:
    reasons, facts = [], {}
    began, ended = _t(end.get("diagnostics_started_at")), _t(end.get("written_at"))
    if not (began and ended):
        return _result("A", "incomplete", ["the end report has no diagnostics start or write time"])
    hours = (ended - began).total_seconds() / 3600
    facts["observed_hours"] = round(hours, 2)
    if hours < A_MIN_HOURS:
        return _result("A", "incomplete", [f"observed {hours:.1f} h; a 24-hour test needs at least {A_MIN_HOURS} h"], facts)
    start_pct, end_pct = _pct(start), _pct(end)
    facts.update(start_percent=start_pct, end_percent=end_pct,
                 drain_per_hour=(end.get("battery_drain") or {}).get("per_hour"),
                 background_kills=end.get("background_kills_since_start"),
                 app_exits=end.get("app_exits_since_start"))
    failures = []
    if end_pct is None:
        return _result("A", "incomplete", ["the end report has no battery percentage"], facts)
    if end_pct < LOW_BATTERY_LINE:
        failures.append(f"ended at {end_pct}%, below the {LOW_BATTERY_LINE}% low-battery line")
    kills = end.get("background_kills_since_start")
    if kills is None:
        return _result("A", "incomplete", ["the end report has no background-kill count"], facts)
    if kills:
        failures.append(f"{kills} background kill(s)")
    crashes = sum((end.get("app_exits_since_start") or {}).get(r, 0) for r in CRASH_REASONS)
    if crashes:
        failures.append(f"{crashes} crash/ANR exit(s)")
    wear = end.get("wear_events") or {}
    if wear.get("dataGaps"):
        failures.append(f"{wear['dataGaps']} gap(s) in the 15-minute battery samples ({wear.get('dataGapHours')} h): "
                        "the app or watch was not running")
        facts["service_starts"] = wear.get("serviceStarts")
    if (end.get("battery") or {}).get("charging_now") == "true":
        failures.append("the watch was charging at the end; the test needs it unplugged")
    if failures:
        return _result("A", "fail", failures, facts)
    return _result("A", "pass", ["24 hours observed unplugged; above the low-battery line; no kills, crashes or sampling gaps"], facts)


def check_b(session: dict) -> dict:
    reasons, facts = [], {"hours": session.get("server_hours")}
    hours = session.get("server_hours")
    if not isinstance(hours, (int, float)):
        return _result("B", "incomplete", ["session.json needs server_hours"], facts)
    if hours > B_MAX_HOURS:
        return _result("B", "fail", [f"{hours} h is longer than a test-server session can be ({B_MAX_HOURS} h): "
                                     "this is not a session record"], facts)
    steps = session.get("steps") or {}
    missing = [s for s in B_STEPS if s not in steps]
    if missing:
        return _result("B", "incomplete", [f"not recorded: {', '.join(missing)}"], facts)
    not_run = [s for s in B_STEPS if steps[s] in ("not run", None)]
    bad = [s for s in B_STEPS if steps[s] in ("fail", False)]
    facts["steps"] = steps
    if bad:
        return _result("B", "fail", [f"failed: {', '.join(bad)}"], facts)
    if not_run:
        return _result("B", "incomplete", [f"not run: {', '.join(not_run)}"], facts)
    return _result("B", "pass", ["every connected step passed within one server session"], facts)


def check_c(start: dict, end: dict, server_log: Optional[dict], environment: str) -> dict:
    facts = {"environment": environment}
    if environment != "persistent":
        return _result("C", "blocked", ["a CI runner stops at 6 hours and its server at 5, so it cannot hold a 24-hour "
                                        "connected test. Needs a persistent, authorised server (docs/ops/ENDURANCE_TESTS.md)."], facts)
    if not server_log:
        return _result("C", "incomplete", ["no server health log was supplied"], facts)
    local = check_a(start, end)
    if local["verdict"] in ("incomplete",):
        return _result("C", "incomplete", ["the device side is incomplete: " + "; ".join(local["reasons"])], facts)
    samples = sorted(((_t(s.get("at")), bool(s.get("up"))) for s in server_log.get("samples", []) if _t(s.get("at"))), key=lambda p: p[0])
    began, ended = _t(end.get("diagnostics_started_at")), _t(end.get("written_at"))
    if len(samples) < 2 or not (began and ended):
        return _result("C", "incomplete", ["too few server samples, or no device times"], facts)
    if samples[0][0] > began + dt.timedelta(minutes=C_MAX_SERVER_GAP_MIN) or samples[-1][0] < ended - dt.timedelta(minutes=C_MAX_SERVER_GAP_MIN):
        return _result("C", "incomplete", ["the server log does not cover the whole device observation: the two were not watched together"], facts)
    span_h = (samples[-1][0] - samples[0][0]).total_seconds() / 3600
    up = sum(1 for _, u in samples if u) / len(samples)
    gap = max((b[0] - a[0]).total_seconds() / 60 for a, b in zip(samples, samples[1:]))
    facts.update(server_hours=round(span_h, 2), server_uptime=round(up, 4), longest_server_sample_gap_min=round(gap, 1),
                 device=local["facts"])
    failures = [] if local["verdict"] == "pass" else list(local["reasons"])
    if span_h < C_MIN_HOURS:
        failures.append(f"server observed {span_h:.1f} h")
    if up < C_MIN_UPTIME:
        failures.append(f"server answered {up:.1%} of samples (needs {C_MIN_UPTIME:.0%})")
    if gap > C_MAX_SERVER_GAP_MIN:
        failures.append(f"a {gap:.0f}-minute hole in the server log")
    if failures:
        return _result("C", "fail", failures, facts)
    return _result("C", "pass", ["watch and server observed together for 24 hours"], facts)


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("test", choices=("A", "B", "C"))
    ap.add_argument("--start"), ap.add_argument("--end"), ap.add_argument("--session"), ap.add_argument("--server-log")
    ap.add_argument("--environment", choices=("ci-runner", "persistent"), default="ci-runner")
    a = ap.parse_args(argv)
    load = lambda p: json.load(open(p)) if p else None  # noqa: E731
    try:
        if a.test == "A":
            out = check_a(load(a.start) or {}, load(a.end) or {})
        elif a.test == "B":
            out = check_b(load(a.session) or {})
        else:
            out = check_c(load(a.start) or {}, load(a.end) or {}, load(a.server_log), a.environment)
    except (OSError, ValueError) as exc:
        print(json.dumps(_result(a.test, "incomplete", [f"could not read the evidence: {type(exc).__name__}"])))
        return 3
    print(json.dumps(out, indent=2))
    return {"pass": 0, "fail": 1, "incomplete": 3, "blocked": 4}[out["verdict"]]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
