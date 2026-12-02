#!/usr/bin/env python3
"""How fast the talk red-flag head answers when several people talk at once (round 13).

    python3 scripts/eval/safety_head_capacity.py --encoder-dir DIR --sets round13_holdout_l,round13_holdout_m \\
        --users 1,2,4,8 --out docs/evidence/eval/round13/safety_head_capacity.json

Each simulated person sends every turn of the sets, one after another; all people start together and share one
ONNX encoder session, as the server does. Reported per level: the median and p95 time for one turn and the
turns a second, and whether any turn took longer than the emergency judge's 6 s budget. CPU only.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IRA = ROOT / "supracloud-jarvis" / "ira"
sys.path.insert(0, str(IRA))
sys.path.insert(0, str(ROOT / "scripts" / "eval"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--encoder-dir", required=True, type=Path)
    ap.add_argument("--sets", required=True)
    ap.add_argument("--users", default="1,2,4,8")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    from care.classifier import OnnxEncoder, TalkRedFlagHead
    from redflag_metrics import load_turns
    head = TalkRedFlagHead.load()
    enc = OnnxEncoder(a.encoder_dir)
    texts = [r["text"] for r in load_turns(a.sets.split(","))]
    head.probabilities(enc([texts[0]]))   # warm: the first call loads the graph

    def person(_):
        lat = []
        for t in texts:
            t0 = time.perf_counter()
            head.probabilities(enc([t]))
            lat.append(time.perf_counter() - t0)
        return lat

    levels = []
    for n in [int(x) for x in a.users.split(",")]:
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=n) as pool:
            lat = [x for part in pool.map(person, range(n)) for x in part]
        wall = time.perf_counter() - t0
        lat.sort()
        levels.append({"users": n, "turns": len(lat), "median_ms": round(1000 * statistics.median(lat), 1),
                       "p95_ms": round(1000 * lat[int(0.95 * (len(lat) - 1))], 1), "max_ms": round(1000 * lat[-1], 1),
                       "turns_per_second": round(len(lat) / wall, 1), "over_6s_budget": sum(x > 6 for x in lat)})
        print(levels[-1], flush=True)
    out = {"sets": a.sets.split(","), "machine": {"cores": os.cpu_count(), "what": os.getenv("IRA_LOAD_MACHINE", "the build container, CPU only")},
           "encoder": "sentence-transformers/all-MiniLM-L6-v2 (ONNX, CPU)", "head": "care/models/redflag_talk_head.json", "levels": levels}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
