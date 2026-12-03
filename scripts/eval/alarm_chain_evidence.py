#!/usr/bin/env python3
"""The alarm chain's evidence, gathered from where it already lives (3 December 2026).

    python3 scripts/eval/alarm_chain_evidence.py [--out docs/evidence/eval/alarm_chain_2026-12-03.json]

The fall alarm chain runs from the accelerometer to a carer's acknowledgement. Its parts are built,
tested and measured in different places: the watch's Kotlin sources and JVM tests, the server's
Python and its database suites, the emulator journeys, the soak run and the fall-model evaluations.
This script reads the defaults and constants out of the sources (so the write-up cannot drift from
the code), copies the measured figures out of their evidence files (never recomputing them), and
writes one JSON file that `docs/evaluation/ALARM_CHAIN_EVALUATION.md` quotes.

Nothing here runs a model or a device. Where a figure comes from a run, the file carries the run's
own identifier beside it.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WATCH = ROOT / "watch/app/src/main/java/care/ira/watch"
IRA = ROOT / "supracloud-jarvis/ira"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _const(text: str, pattern: str, cast=float):
    m = re.search(pattern, text)
    if not m:
        raise SystemExit(f"constant not found: {pattern}")
    return cast(m.group(1))


def source_constants() -> dict:
    """Defaults and constants, read from the sources that use them."""
    fd = _read(WATCH / "sensors/FallDetector.kt")
    rec = _read(WATCH / "sensors/RecoveringFallDetector.kt")
    conf = _read(WATCH / "sensors/FallConfirmation.kt")
    cd = _read(WATCH / "checkin/FallCountdown.kt")
    outbox = _read(WATCH / "outbox/Outbox.kt")
    sync = _read(WATCH / "service/SyncWorker.kt")
    svc = _read(WATCH / "service/CareForegroundService.kt")
    falls = _read(IRA / "care/falls.py")
    schemas = _read(IRA / "care/schemas.py")
    delivery = _read(IRA / "care/delivery.py")
    scheduler = _read(IRA / "care/scheduler.py")
    sos = _read(IRA / "care/sos.py")
    return {
        "watch": {
            "rule_impact_g_default": _const(fd, r"val impactG: Double = ([\d.]+)"),
            "rule_still_seconds_default": _const(fd, r"val stillSeconds: Int = (\d+)", int),
            "rule_still_threshold_g": _const(fd, r"val stillThresholdG: Double = ([\d.]+)"),
            "rule_moving_samples_tolerated": _const(fd, r"val movingSamplesTolerated: Int = (\d+)", int),
            "impact_settle_ms": _const(fd, r"private val settleMs = ([\d_]+)L", lambda s: int(s.replace("_", ""))),
            "off_wrist_detects_nothing": "if (onWrist == false) { reset(); return null }" in fd,
            "model_candidate_g_shipped": json.loads(_read(ROOT / "watch/app/src/main/assets/fall_model.json"))["candidateG"],
            "model_threshold_shipped": json.loads(_read(ROOT / "watch/app/src/main/assets/fall_model.json"))["threshold"],
            "model_decides_after_peak_ms": _const(rec, r"const val AFTER_PEAK_MS = ([\d_]+)L", lambda s: int(s.replace("_", ""))),
            "model_window_samples": 200,
            "confirmation_keep_ms": _const(conf, r"const val KEEP_MS = ([\d_]+)L", lambda s: int(s.replace("_", ""))),
            "confirmation_default_off": "default false" in conf,
            "same_impact_ms": _const(cd, r"const val SAME_IMPACT_MS = ([\d_]+)L", lambda s: int(s.replace("_", ""))),
            "outbox_backoff_first_ms": 5000,
            "outbox_backoff_max_ms": _const(outbox, r"maxBackoffMs: Long = (\d+) \* 60_000L", int) * 60_000,
            "sync_worker_period_minutes": _const(sync, r"every (\d+) minutes", int),
            "service_poll_ms": _const(svc, r"const val POLL_MS = ([\d_]+)L", lambda s: int(s.replace("_", ""))),
            "service_retry_wait_cap_ms": _const(svc, r"const val RETRY_WAIT_CAP_MS = (\d+) \* 60_000L", int) * 60_000,
        },
        "server": {
            "fall_countdown_s_default": _const(schemas, r"fall_countdown_s: int = Field\((\d+)", int),
            "fall_countdown_s_range": [_const(schemas, r"fall_countdown_s: int = Field\(\d+, ge=(\d+)", int),
                                       _const(schemas, r"fall_countdown_s: int = Field\(\d+, ge=\d+, le=(\d+)", int)],
            "server_grace_s": _const(falls, r"SERVER_GRACE_S = (\d+)", int),
            "ack_wait_minutes_default": _const(schemas, r"ack_wait_minutes: int = Field\((\d+)", int),
            "ask_first_wait_s_default": _const(schemas, r"ask_first_wait_s: int = Field\((\d+)", int),
            "monitoring_pass_interval_s": _const(scheduler, r'"care_monitoring": \([^)]*"seconds": (\d+)', int),
            "sos_stream_poll_s": _const(sos, r"STREAM_POLL_S = ([\d.]+)"),
            "delivery_max_tries": _const(delivery, r"MAX_TRIES = (\d+)", int),
            "delivery_send_timeout_s": _const(delivery, r"SEND_TIMEOUT_S = ([\d.]+)"),
            "delivery_concurrency": _const(delivery, r"CONCURRENCY = (\d+)", int),
            "delivery_states": ["queued", "accepted", "delivered", "undelivered", "failed", "no_answer", "busy", "logged", "skipped"],
            "never_dials_999": "The system never dials 999" in _read(IRA / "care/escalation.py"),
        },
    }


def shipped_model_reference() -> dict:
    """The shipped v3 model's own numbers on the three licence-cleared datasets, as measured on 3 December 2026
    (fall_experiments: the reference block), copied, not recomputed."""
    path = ROOT / "docs/evidence/training/fall_experiments_2026-12-03_sisfall.json"
    d = json.loads(_read(path))
    m = d.get("metrics", d)
    r = m["reference_shipped_v3"]
    out = {"source": str(path.relative_to(ROOT)), "threshold": r["threshold"], "candidate_g": r["candidate_g"],
           "trained_on": r["trained_on"]}
    for k in ("weda_fall_young", "weda_fall_older", "umafall_wrist", "sisfall"):
        out[k] = r[k]
    return out


def soak() -> dict:
    d = json.loads(_read(ROOT / "docs/evidence/soak/soak.json"))
    rep = d["report"]
    return {"source": "docs/evidence/soak/soak.json", "kind": d["kind"], "measured_at": d["measured_at"],
            "people": rep["people"], "escalated": rep["escalated"], "missing_escalations": rep["missing_escalations"],
            "late_escalations": rep["late_escalations"], "monitoring_pass_s": rep["monitoring_pass_s"]}


def sample_to_alert() -> dict:
    d = json.loads(_read(ROOT / "docs/evidence/sample_to_alert.json"))
    return {"source": "docs/evidence/sample_to_alert.json", "measured_at": d["measured_at"],
            "upload_to_question_s": d["upload_to_question_s"], "question_visible_s": d["question_visible_s"],
            "sos_open_s": d["sos_open_s"], "note": "a heart-rate path, not a fall: the same ask-first and SOS machinery"}


def watch_jvm_tests() -> dict:
    """How many JVM tests each alarm-chain class has (counted from @Test; run by CI's watch job, not here)."""
    files = {
        "sensors/FallDetectorTest.kt": "rule detector", "sensors/RecoveringFallDetectorTest.kt": "model path (recover mode)",
        "sensors/ModelFallDetectorTest.kt": "model path (gate mode)", "sensors/FallConfirmationTest.kt": "confirmation stage",
        "sensors/FallModelReleaseTest.kt": "shipped model file pinned", "sensors/FallInjectionTest.kt": "debug-only injection",
        "checkin/FallCountdownTest.kt": "countdown, voice and touch", "checkin/FallCountdownOverlapTest.kt": "overlapping detections",
        "checkin/FallCountdownIncidentTest.kt": "incident ids (D-092)", "checkin/CheckinControllerTest.kt": "controller actions",
        "outbox/OutboxTest.kt": "offline queue and back-off", "outbox/OutboxDrainTest.kt": "drain under lock",
        "outbox/SosStateTest.kt": "SOS state on the wrist", "queue/OfflineQueueTest.kt": "offline queue",
        "api/CareApiTest.kt": "device API calls",
    }
    out = {}
    for rel, what in files.items():
        p = ROOT / "watch/app/src/test/java/care/ira/watch" / rel
        out[rel] = {"what": what, "tests": _read(p).count("@Test")}
    out["total"] = sum(v["tests"] for v in out.values() if isinstance(v, dict))
    return out


def server_db_tests() -> dict:
    """The database suites that drive the chain over HTTP against PostgreSQL (CI's backend-database job)."""
    out = {}
    for rel in ("tests/tenancy/test_care_fall_db.py", "tests/tenancy/test_care_fall_overlap_db.py",
                "tests/tenancy/test_care_journey_db.py"):
        text = _read(IRA / rel)
        out[rel] = re.findall(r"^async def (test_\w+)", text, re.MULTILINE) + re.findall(r"^def (test_\w+)", text, re.MULTILINE)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "docs/evidence/eval/alarm_chain_2026-12-03.json")
    ap.add_argument("--local-unit-run", default="", help="the local run's summary line, if one was made (pytest)")
    args = ap.parse_args()
    data = {
        "written": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "constants": source_constants(),
        "shipped_model_reference": shipped_model_reference(),
        "soak_simulated_day": soak(),
        "sample_to_alert": sample_to_alert(),
        "watch_jvm_tests": watch_jvm_tests(),
        "server_db_tests": server_db_tests(),
        "local_unit_run": args.local_unit_run or None,
    }
    blob = json.dumps(data, indent=1, sort_keys=False)
    data["sha256_of_content"] = hashlib.sha256(blob.encode()).hexdigest()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {args.out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
