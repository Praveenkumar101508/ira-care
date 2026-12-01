#!/usr/bin/env python3
"""Train the v4 fall gate on UMAFall (development data) and report leave-one-subject-out results.

    python3 scripts/training/fall_v4_train.py --data-dir /outside/the/repo/umafall --out fall_v4_dev.json

UMAFall version 8 (CC BY 4.0) was the shipped pipeline's independent test in round 11
(docs/ai/fall/UMAFALL_EVAL.md). That result is recorded, so under D-113 it is now development data,
and IPqM-Fall is the new independent test (docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json). IPqM-Fall is
not read here.

For every recording the shipped pipeline runs unchanged; each raise gets the gate's six features
(scripts/eval/fall_v4_gate.py). The gate's threshold is the highest that still keeps, in its training
subjects, every fall recording the shipped pipeline caught (one raise is enough), less a margin.
Reported: in leave-one-subject-out cross-validation, the held-out subjects' falls kept and lost and
their daily-activity alarms before and after, overall and per activity; then the final gate trained
on every subject, printed as JSON so the run's log carries it.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "eval"))
import fall_v4_gate as v4  # noqa: E402
from fall_synthetic_eval import load_shipped_litert, run_pipeline  # noqa: E402
from fall_umafall_eval import NAME, read_trial, to_watch  # noqa: E402

#: Margins below the lowest training-fall score tried in cross-validation; the chosen margin is the
#: smallest that loses no fall in leave-one-subject-out cross-validation (development data only).
MARGINS = (0.02, 0.05, 0.10, 0.15, 0.20, 0.30)


def recordings(data_dir: Path) -> list[dict]:
    spec, infer, _ = load_shipped_litert()
    out = []
    for f in sorted(p for p in data_dir.rglob("*.csv") if NAME.search(p.name)):
        m = NAME.search(f.name)
        acc, _, _, _ = read_trial(f)
        if acc is None:
            continue
        xyz, _ = to_watch(acc)
        raised = run_pipeline(xyz, spec, infer)
        feats = [v4.features(xyz, r["impact_ms"] / 1000) for r in raised]
        out.append({"subject": int(m.group(1)), "fall": m.group(2).lower() == "fall", "activity": m.group(3),
                    "seconds": len(xyz) / 50.0, "raises": feats})
    return out


def train(recs: list[dict], margin: float) -> v4.Gate:
    rows = [(f, 1 if r["fall"] else 0) for r in recs for f in r["raises"] if f["post_sd_g"] >= 0.15]
    if len({lab for _, lab in rows}) < 2:
        # Nothing to learn from (no moving-wrist raises of both kinds): keep every raise.
        n = len(v4.FEATURES)
        return v4.Gate((0.0,) * n, (1.0,) * n, (0.0,) * n, 0.0, 0.0)
    X = np.array([[f[k] for k in v4.FEATURES] for f, _ in rows], float)
    y = np.array([lab for _, lab in rows], float)
    mean, std = X.mean(0), X.std(0) + 1e-9
    w, b = v4.fit_logistic((X - mean) / std, y, pos_weight=max(1.0, (y == 0).sum() / max(1, (y == 1).sum())))
    gate = v4.Gate(tuple(mean), tuple(std), tuple(w), b, 0.0)
    needed = []
    for r in recs:
        if r["fall"] and r["raises"] and not any(f["post_sd_g"] < 0.15 for f in r["raises"]):
            needed.append(max(gate.score(f) for f in r["raises"]))
    thr = max(0.0, (min(needed) if needed else 0.5) - margin)
    return v4.Gate(gate.mean, gate.std, gate.weights, gate.bias, thr)


def tally(recs: list[dict], gate: "v4.Gate | None") -> dict:
    falls = [r for r in recs if r["fall"]]
    adls = [r for r in recs if not r["fall"]]
    kept = lambda r: any(gate.keep(f) for f in r["raises"]) if gate else bool(r["raises"])  # noqa: E731
    return {"fall_recordings": len(falls), "falls_caught": sum(1 for r in falls if kept(r)),
            "adl_recordings": len(adls), "adl_alarms": sum(1 for r in adls if kept(r)),
            "adl_hours": round(sum(r["seconds"] for r in adls) / 3600, 3)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    if ROOT in a.data_dir.resolve().parents:
        raise SystemExit("--data-dir must be outside the repository")
    t0 = time.time()
    recs = recordings(a.data_dir)
    subjects = sorted({r["subject"] for r in recs})

    def cross_validate(margin: float):
        cv = {"shipped": collections.Counter(), "v4": collections.Counter()}
        lost, per_act = [], collections.defaultdict(lambda: collections.Counter())
        for s in subjects:
            train_recs = [r for r in recs if r["subject"] != s]
            test = [r for r in recs if r["subject"] == s]
            if not any(r["fall"] and r["raises"] for r in train_recs):
                continue
            gate = train(train_recs, margin)
            for name, g in (("shipped", None), ("v4", gate)):
                cv[name].update(tally(test, g))
            for r in test:
                before = bool(r["raises"])
                after = any(gate.keep(f) for f in r["raises"])
                per_act[(r["fall"], r["activity"])].update({"recordings": 1, "shipped": int(before), "v4": int(after)})
                if r["fall"] and before and not after:
                    lost.append({"subject": s, "activity": r["activity"]})
        return cv, lost, per_act

    sweep = []
    for margin in MARGINS:
        cv_m, lost_m, act_m = cross_validate(margin)
        sweep.append({"margin": margin, "falls_lost": len(lost_m), "adl_alarms": cv_m["v4"]["adl_alarms"],
                      "shipped_adl_alarms": cv_m["shipped"]["adl_alarms"], "_cv": cv_m, "_lost": lost_m, "_act": act_m})
        print(json.dumps({k: v for k, v in sweep[-1].items() if not k.startswith("_")}), flush=True)
    safe = [x for x in sweep if x["falls_lost"] == 0]
    chosen = min(safe, key=lambda x: (x["adl_alarms"], x["margin"])) if safe else max(sweep, key=lambda x: x["margin"])
    MARGIN_CHOSEN = chosen["margin"]
    cv, lost, per_act = chosen["_cv"], chosen["_lost"], chosen["_act"]
    final = train(recs, MARGIN_CHOSEN)
    out = {"what": "v4 fall gate trained on UMAFall v8 (development data); IPqM-Fall not read",
           "loso_cross_validation": {k: dict(v) for k, v in cv.items()},
           "falls_lost_in_cv": lost,
           "margin_sweep": [{k: v for k, v in x.items() if not k.startswith("_")} for x in sweep],
           "margin_chosen": MARGIN_CHOSEN, "no_margin_lost_no_fall": not safe,
           "per_activity_in_cv": [{"fall": f, "activity": n, **dict(c)} for (f, n), c in sorted(per_act.items())],
           "final_gate": final.to_json(), "subjects": len(subjects), "recordings": len(recs),
           "seconds_to_run": round(time.time() - t0, 1)}
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("loso_cross_validation", "falls_lost_in_cv", "margin_chosen", "subjects", "recordings")}, indent=1))
    print("FINAL_GATE " + json.dumps(out["final_gate"]))
    print(json.dumps({"per_activity_in_cv": out["per_activity_in_cv"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
