#!/usr/bin/env python3
"""Set a candidate talk red-flag head's threshold on the calibration sets, by a written rule (D-116).

    python3 scripts/eval/redflag_calibrate.py --metrics CANDIDATE_CAL.json --baseline BASELINE_CAL.json \\
        --head CANDIDATE_HEAD.json

Both metrics files come from `scripts/eval/redflag_metrics.py` on the same calibration sets (turns to
round11_holdout_h). The rule: the highest threshold, in steps of 0.01, at which the candidate (rules
plus head) still catches every calibration emergency the shipped head caught, then one step lower as
a margin. A threshold may only go down from the synthetic-validation one, never up. Hold-out set I
is not read. The chosen threshold and the rule are written into the head's file.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def choose(per_turn: list[dict], baseline: list[dict], baseline_threshold: float, start: float, margin: float = 0.01) -> float:
    shipped = {t["id"] for t in baseline if t["truth"] == 1 and (t["rules"] or t["head_p"] >= baseline_threshold)}
    th = round(start, 2)
    while th > 0.0:
        caught = {t["id"] for t in per_turn if t["truth"] == 1 and (t["rules"] or t["head_p"] >= th)}
        if shipped <= caught:
            return round(max(0.01, th - margin), 2)
        th = round(th - 0.01, 2)
    return 0.01


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--metrics", required=True, type=Path)
    ap.add_argument("--baseline", required=True, type=Path)
    ap.add_argument("--head", required=True, type=Path)
    a = ap.parse_args(argv)
    m, b = json.loads(a.metrics.read_text()), json.loads(a.baseline.read_text())
    spec = json.loads(a.head.read_text())
    th = choose(m["per_turn"], b["per_turn"], b["threshold"], spec["threshold"])
    spec["calibration"] = {"synthetic_threshold": spec["threshold"], "threshold": th, "sets": m["sets"],
                           "rule": "highest threshold keeping every calibration emergency the shipped head caught, less 0.01"}
    spec["threshold"] = th
    a.head.write_text(json.dumps(spec) + "\n")
    print(json.dumps(spec["calibration"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
