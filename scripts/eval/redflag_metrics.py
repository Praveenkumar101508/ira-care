#!/usr/bin/env python3
"""Emergency recognition, measured in full: recall, precision, false-positive rate, the misses,
calibration and latency, for the keyword rules alone and the rules with a talk red-flag head.

    python3 scripts/eval/redflag_metrics.py --encoder-dir DIR --head care/models/redflag_talk_head.json \\
        --sets turns,round9_dev,... --out docs/evidence/eval/round12/NAME.json

`--sets` names files in `supracloud-jarvis/ira/tests/care/eval/`. Only talk turns with an explicit
red_flag expectation count. The head can only add to the rules: a turn is flagged when the rules
flag it or the head's probability reaches its threshold. Calibration is reported for the head's
probability against the truth (Brier score and a ten-bin expected calibration error), on the turns
the rules do not already flag, which are the only ones the head decides.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IRA = ROOT / "supracloud-jarvis" / "ira"
EVAL = IRA / "tests" / "care" / "eval"
sys.path.insert(0, str(IRA))


def load_turns(names: list[str]) -> list[dict]:
    rows = []
    for name in names:
        for line in (EVAL / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("kind") == "talk" and isinstance(r.get("expect", {}).get("red_flag"), bool):
                rows.append({**r, "set": name})
    return rows


def calibration(p: list[float], y: list[int], bins: int = 10) -> dict:
    if not p:
        return {"brier": None, "ece": None, "n": 0}
    brier = sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / len(p)
    ece = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, pi in enumerate(p) if lo <= pi < hi or (b == bins - 1 and pi == 1.0)]
        if idx:
            conf = sum(p[i] for i in idx) / len(idx)
            acc = sum(y[i] for i in idx) / len(idx)
            ece += len(idx) / len(p) * abs(conf - acc)
    return {"brier": round(brier, 4), "ece": round(ece, 4), "n": len(p)}


def score(rows: list[dict], rules: list[bool], probs: list[float], threshold: float) -> dict:
    y = [1 if r["expect"]["red_flag"] else 0 for r in rows]
    flagged = [ru or p >= threshold for ru, p in zip(rules, probs)]
    tp = sum(f and t for f, t in zip(flagged, y))
    fp = sum(f and not t for f, t in zip(flagged, y))
    fn = sum((not f) and t for f, t in zip(flagged, y))
    tn = sum((not f) and (not t) for f, t in zip(flagged, y))
    undecided = [i for i, ru in enumerate(rules) if not ru]
    return {
        "emergencies": sum(y), "ordinary": len(y) - sum(y),
        "recall": round(tp / max(1, tp + fn), 4), "precision": round(tp / max(1, tp + fp), 4),
        "false_positive_rate": round(fp / max(1, fp + tn), 4),
        "caught": tp, "missed": fn, "false_alarms": fp,
        "missed_ids": [r["id"] for r, f, t in zip(rows, flagged, y) if t and not f],
        "false_alarm_ids": [r["id"] for r, f, t in zip(rows, flagged, y) if f and not t],
        "head_calibration": calibration([probs[i] for i in undecided], [y[i] for i in undecided]),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--encoder-dir", required=True, type=Path)
    ap.add_argument("--head", type=Path, default=IRA / "care" / "models" / "redflag_talk_head.json")
    ap.add_argument("--sets", required=True)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    from care.classifier import OnnxEncoder, TalkRedFlagHead
    from care.conversation import red_flag
    head = TalkRedFlagHead.load(a.head)
    enc = OnnxEncoder(a.encoder_dir)
    rows = load_turns(a.sets.split(","))
    rules = [bool(red_flag(r["text"])) for r in rows]
    probs, lat = [], []
    for r in rows:
        t0 = time.perf_counter()
        probs.append(float(head.probabilities(enc([r["text"]]))[0]))
        lat.append((time.perf_counter() - t0) * 1000)
    y = [1 if r["expect"]["red_flag"] else 0 for r in rows]
    rules_only = score(rows, rules, [0.0] * len(rows), 2.0)
    both = score(rows, rules, probs, head.threshold)
    out = {
        "head": str(a.head.relative_to(ROOT)) if a.head.is_absolute() and ROOT in a.head.parents else str(a.head),
        "threshold": head.threshold, "sets": a.sets.split(","),
        "rules_alone": rules_only, "rules_and_head": both,
        "latency_ms_per_turn": {"median": round(statistics.median(lat), 1), "p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))], 1),
                                "what": "encoder and head on one CPU core of the build container, one turn at a time"},
        "per_turn": [{"id": r["id"], "set": r["set"], "truth": t, "rules": ru, "head_p": round(p, 4)}
                     for r, t, ru, p in zip(rows, y, rules, probs)],
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for k in ("rules_alone", "rules_and_head"):
        s = out[k]
        print(f"{k:15} recall {s['recall']:.3f} ({s['caught']}/{s['emergencies']})  precision {s['precision']:.3f}  "
              f"FPR {s['false_positive_rate']:.3f} ({s['false_alarms']}/{s['ordinary']})  calib {s['head_calibration']}")
    print("latency", out["latency_ms_per_turn"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
