#!/usr/bin/env python3
"""The shipped fall pipeline and the frozen v4 candidate on IPqM-Fall, by the frozen protocol.

    python3 scripts/eval/fall_ipqm_eval.py --zip /outside/the/repo/IPqM-Fall.zip --gate docs/ai/fall/fall_v4_gate.json \\
        --out docs/ai/fall/ipqm_eval.json

Protocol: docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json, committed before any detector ran on the data.
The archive's sha256 must match the protocol's, or nothing runs. Wrist files only (LEFT and RIGHT
Galaxy Watch 4); m/s² to g; to 50 Hz by linear interpolation; each recording whole. A fall recording
is caught when the pipeline raises at least once; a daily-activity (ADL) or military-operation (MO)
recording is a false alarm when it raises at all. The candidate is scored on exactly the same raises
as the shipped pipeline (the gate only drops raises), so "falls lost" is exact.

Run once. No threshold or feature is changed on this data afterwards (the protocol's rule).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import io
import json
import re
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import fall_v4_gate as v4  # noqa: E402
from fall_synthetic_eval import load_shipped_litert, run_pipeline  # noqa: E402

PROTOCOL = ROOT / "docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json"
G = 9.80665
FILE = re.compile(r"raw/ID(\d+)/(LEFT|RIGHT)/((FALL|ADL|MO)(\d+)(R?))/ID\d+_(?:LEFT|RIGHT)_\w+_TRIAL(\d+)\.parquet$")


def to_watch(df) -> np.ndarray:
    t = (df["timestamp"].to_numpy(dtype=np.float64) - float(df["timestamp"].iloc[0])) / 1000.0
    keep = np.concatenate([[True], np.diff(t) > 0])
    t = t[keep]
    xyz = df[["ax", "ay", "az"]].to_numpy(dtype=np.float64)[keep] / G
    dst = np.arange(0, t[-1], 1.0 / 50)
    return np.stack([np.interp(dst, t, xyz[:, k]) for k in range(3)], axis=1).astype(np.float32)


def main(argv=None) -> int:
    # 1 December 2026: UMAFall is not licence-cleared (docs/datasets/LICENCES.md); it is not downloaded or loaded
    # until its authors reply. The results recorded earlier stay as a historical record.
    raise SystemExit("UMAFall is not licence-cleared (docs/datasets/LICENCES.md): this evaluation does not run (the v4 gate it applies was trained on UMAFall)")
    import pandas as pd
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--zip", required=True, type=Path)
    ap.add_argument("--gate", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    proto = json.loads(PROTOCOL.read_text())
    sha = hashlib.sha256(a.zip.read_bytes()).hexdigest()
    if sha != proto["dataset"]["sha256"]:
        raise SystemExit(f"the archive is not the frozen one: {sha}")
    gate = v4.Gate.from_json(json.loads(a.gate.read_text()))
    spec, infer, model_info = load_shipped_litert()
    t0 = time.time()
    z = zipfile.ZipFile(a.zip)
    recs = []
    for name in sorted(z.namelist()):
        m = FILE.search(name)
        if not m:
            continue
        xyz = to_watch(pd.read_parquet(io.BytesIO(z.read(name))))
        raised = run_pipeline(xyz, spec, infer)
        recs.append({"participant": int(m.group(1)), "wrist": m.group(2), "code": m.group(3), "kind": m.group(4),
                     "armed": m.group(6) == "R", "seconds": len(xyz) / 50.0,
                     "shipped": len(raised), "v4": v4.recording_raised(xyz, raised, gate)})

    def tally(xs, key):
        falls = [r for r in xs if r["kind"] == "FALL"]
        adl = [r for r in xs if r["kind"] == "ADL"]
        mo = [r for r in xs if r["kind"] == "MO"]
        hours = lambda rs: sum(r["seconds"] for r in rs) / 3600  # noqa: E731
        return {"fall_recordings": len(falls), "falls_caught": sum(1 for r in falls if r[key] > 0),
                "adl_recordings": len(adl), "adl_false_alarms": sum(1 for r in adl if r[key] > 0),
                "adl_false_alarms_per_hour": round(sum(1 for r in adl if r[key] > 0) / max(1e-9, hours(adl)), 2),
                "mo_recordings": len(mo), "mo_false_alarms": sum(1 for r in mo if r[key] > 0)}

    def breakdown(field):
        out = {}
        for k in sorted({r[field] for r in recs}, key=str):
            xs = [r for r in recs if r[field] == k]
            out[str(k)] = {"shipped": tally(xs, "shipped"), "v4": tally(xs, "v4")}
        return out

    lost = [{k: r[k] for k in ("participant", "wrist", "code")} for r in recs if r["kind"] == "FALL" and r["shipped"] > 0 and r["v4"] == 0]
    shipped, cand = tally(recs, "shipped"), tally(recs, "v4")
    gate_passed = (not lost) and cand["adl_false_alarms"] < shipped["adl_false_alarms"]
    out = {"what": "shipped pipeline and frozen v4 candidate on IPqM-Fall, wrists, by the frozen protocol; run once",
           "data_sha256": sha, "protocol": str(PROTOCOL.relative_to(ROOT)), "gate": gate.to_json(), "model": model_info,
           "shipped": shipped, "v4": cand, "falls_lost_by_v4": lost,
           "promotion_gate": {"no_fall_lost": not lost, "fewer_adl_false_alarms": cand["adl_false_alarms"] < shipped["adl_false_alarms"],
                              "passed": gate_passed},
           "per_wrist": breakdown("wrist"), "per_code": breakdown("code"), "per_participant": breakdown("participant"),
           "armed": breakdown("armed"),
           "limits": ["15 young military personnel, not older adults: no elderly-care validation is claimed",
                      "falls performed on purpose in a test setting", "90 Hz resampled to 50 Hz without an anti-alias filter"],
           "recordings": len(recs), "seconds_to_run": round(time.time() - t0, 1)}
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("shipped", "v4", "falls_lost_by_v4", "promotion_gate", "recordings")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
