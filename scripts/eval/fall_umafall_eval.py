#!/usr/bin/env python3
"""The shipped fall pipeline on UMAFall version 8 (CC BY 4.0), wrist sensor: an evaluation set no
model or threshold of IRA CARE has been tuned on.

    python3 scripts/eval/fall_umafall_eval.py --data-dir /path/outside/the/repo/umafall --out umafall_eval.json

Data: Santoyo-Ramón, Casilari & Cano-García, "UMAFall: A Multisensor Dataset for the Research on
Automatic Fall Detection", figshare, doi:10.6084/m9.figshare.4214283.v8, CC BY 4.0 (the figshare record
of version 8, read and checksummed on 30 November 2026: docs/evidence/dataset_provenance/). The
"corrected version" archive is used. Fetched and unpacked outside the repository; raw data is never
committed. Cite the figshare record and E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García,
Procedia Computer Science 110 (2017) 32-39, as the record asks.

Why it matters: the Erciyes set (UCI 455) informed the last detector decision (D-110), so it is no
longer independent. UMAFall has not been used for any IRA CARE choice. Its result is reported once,
as measured, and no threshold or model is changed on it in the same change.

Files: one CSV per trial, `UMAFall_Subject_NN_{ADL|Fall}_<activity>_<trial>_<date>.csv`, lines starting
with `%` are a header; data lines are `TimeStamp; Sample No; X; Y; Z; Sensor Type; Sensor ID`, sensor
type 0 the accelerometer (in g). Which sensor id is the wrist is read from each file's header (its
`MAC; Sensor_ID; Position; Model` rows); a file whose header names no WRIST sensor is not guessed at:
it is skipped and counted under `no_wrist_sensor_files`.

What runs, unchanged: the shipped pipeline (`fall_synthetic_eval.run_pipeline`: the rule detector and
`RecoveringFallDetector` with the shipped `fall_model.tflite` through LiteRT). Scored per recording: a
fall trial is caught when the pipeline raises at least once; a daily-activity trial raises a false
alarm when it raises at all.

Honest limits, written into the output: simulated falls by young volunteers onto a mattress; a
research sensor (SensorTag) on the wrist with its own axes; about 20 Hz resampled to the pipeline's
50 Hz by linear interpolation, which cannot restore content above 10 Hz (impact peaks come out lower:
pessimistic for sensitivity, optimistic for false alarms).
"""
from __future__ import annotations

import argparse
import collections
import json
import platform
import re
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import fall_confirmation as fc  # noqa: E402
from fall_synthetic_eval import load_shipped_litert, run_pipeline  # noqa: E402

LICENCE = "CC BY 4.0 (figshare doi:10.6084/m9.figshare.4214283.v8)"
NAME = re.compile(r"Subject_(\d+)_(ADL|Fall)_(.+?)_(\d+)_\d{4}-\d{2}-\d{2}", re.I)


def wrist_id(header: list[str]) -> int | None:
    """The sensor id the header gives for WRIST. The published header lists the sensors as
    `%<MAC address>; <Sensor_ID>; <Position>; <Device model>` rows."""
    for line in header:
        cells = [c.strip() for c in line.lstrip("%").split(";")]
        if len(cells) >= 3 and cells[2].upper() == "WRIST" and cells[1].isdigit():
            return int(cells[1])
    return None


def header_field(header: list[str], name: str) -> str | None:
    for line in header:
        body = line.lstrip("%").strip()
        if body.lower().startswith(name.lower() + ":"):
            return body.split(":", 1)[1].strip()
    return None


def read_trial(path: Path) -> tuple[np.ndarray | None, int, bool, list[str]]:
    """The wrist accelerometer (seconds, x, y, z in g), the id used, whether it was assumed, and the header."""
    header, rows = [], []
    for line in path.read_text(errors="replace").splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("%"):
            header.append(s)
            continue
        cells = [c.strip() for c in re.split(r"[;,]", s)]
        if len(cells) < 7:
            continue
        try:
            rows.append((float(cells[0]), float(cells[2]), float(cells[3]), float(cells[4]), int(float(cells[5])), int(float(cells[6]))))
        except ValueError:
            continue
    wid = wrist_id(header)
    assumed = wid is None
    if wid is None:
        return None, -1, True, header
    acc = np.asarray([(t, x, y, z) for t, x, y, z, typ, sid in rows if typ == 0 and sid == wid], dtype=np.float64)
    if len(acc) < 20:
        return None, wid, assumed, header
    acc = acc[np.argsort(acc[:, 0], kind="stable")]
    t = acc[:, 0]
    # Timestamps are milliseconds in the published files; convert whatever the unit to seconds by the
    # typical step (a wearable samples at about 20 Hz).
    step = float(np.median(np.diff(t)))
    scale = 1000.0 if step > 5 else 1.0
    acc[:, 0] = (t - t[0]) / scale
    return acc, wid, assumed, header


def to_watch(acc: np.ndarray) -> tuple[np.ndarray, float]:
    """Resample (seconds, x, y, z in g) to the pipeline's 50 Hz; returns it and the source rate."""
    t = acc[:, 0]
    keep = np.concatenate([[True], np.diff(t) > 0])
    t, xyz = t[keep], acc[keep, 1:]
    src_hz = round(1.0 / float(np.median(np.diff(t))), 1)
    dst = np.arange(0, t[-1], 1.0 / fc.HZ)
    out = np.stack([np.interp(dst, t, xyz[:, k]) for k in range(3)], axis=1)
    return out.astype(np.float32), src_hz


def main(argv=None) -> int:
    # 1 December 2026: UMAFall is not licence-cleared (docs/datasets/LICENCES.md); it is not downloaded or loaded
    # until its authors reply. The results recorded earlier stay as a historical record.
    raise SystemExit("UMAFall is not licence-cleared (docs/datasets/LICENCES.md): this evaluation does not run")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", required=True, type=Path, help="the unpacked archive, outside the repository")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    if ROOT in a.data_dir.resolve().parents or a.data_dir.resolve() == ROOT:
        raise SystemExit("--data-dir must be outside the repository: raw data is never committed")
    t0 = time.time()
    spec, infer, model_info = load_shipped_litert()
    files = sorted(p for p in a.data_dir.rglob("*.csv") if NAME.search(p.name))
    recs, unreadable, assumed, ids_used, rates = [], [], [], collections.Counter(), collections.Counter()
    header_sample: list[str] = []
    for f in files:
        m = NAME.search(f.name)
        acc, wid, was_assumed, header = read_trial(f)
        if not header_sample:
            header_sample = header[:40]
        ids_used[wid] += 1
        if was_assumed:
            assumed.append(f.name)
        if acc is None:
            unreadable.append(f.name)
            continue
        xyz, src_hz = to_watch(acc)
        rates[src_hz] += 1
        raised = run_pipeline(xyz, spec, infer)
        age = header_field(header, "Age")
        recs.append({"subject": int(m.group(1)), "age": int(age) if age and age.isdigit() else None,
                     "fall": m.group(2).lower() == "fall", "activity": m.group(3),
                     "trial": int(m.group(4)), "seconds": round(len(xyz) / fc.HZ, 1),
                     "peak_g": round(float(np.max(np.linalg.norm(xyz, axis=1))), 2), "raised": len(raised)})

    def rate(xs):
        return round(sum(1 for r in xs if r["raised"] > 0) / len(xs), 4) if xs else None

    falls = [r for r in recs if r["fall"]]
    adls = [r for r in recs if not r["fall"]]
    by_act = collections.defaultdict(list)
    for r in recs:
        by_act[(r["fall"], r["activity"])].append(r)
    per_activity = [{"activity": n, "fall": f, "recordings": len(v), "raised": sum(1 for r in v if r["raised"] > 0)}
                    for (f, n), v in sorted(by_act.items())]
    by_subject = collections.defaultdict(list)
    for r in falls:
        by_subject[r["subject"]].append(r)
    def by_age(xs, older: bool):
        sel = [r for r in xs if r["age"] is not None and (r["age"] >= 60) == older]
        return {"recordings": len(sel), "raised": sum(1 for r in sel if r["raised"] > 0), "rate": rate(sel)}

    summary = {"csv_files": len(files),
               "by_age": {"60_and_over": {"falls": by_age(falls, True), "adls": by_age(adls, True)},
                          "under_60": {"falls": by_age(falls, False), "adls": by_age(adls, False)}}, "fall_recordings": len(falls), "falls_caught": sum(1 for r in falls if r["raised"] > 0),
               "sensitivity": rate(falls), "adl_recordings": len(adls),
               "adl_recordings_with_an_alarm": sum(1 for r in adls if r["raised"] > 0), "adl_alarm_rate": rate(adls),
               "adl_hours": round(sum(r["seconds"] for r in adls) / 3600, 3), "subjects": len({r["subject"] for r in recs}),
               "wrist_sensor_ids_used": dict(ids_used), "no_wrist_sensor_files": len(assumed),
               "subject_ages": sorted({(r["subject"], r["age"]) for r in recs}),
               "source_rates_hz": dict(rates), "unreadable_recordings": unreadable}
    out = {"what": "the shipped fall pipeline, unchanged, on UMAFall version 8 (corrected), wrist accelerometer",
           "independence": "UMAFall has not informed any IRA CARE model, threshold or decision; this is its first use",
           "data": {"name": "UMAFall (Universidad de Málaga), version 8, corrected archive", "licence": LICENCE,
                    "sha256": "927be970946c7ab2cd203ca0ab466dc3f513d7000ae774bad8116904c570bcbc", "fetched": "outside the repository"},
           "model": model_info,
           "limits": ["simulated falls by young volunteers onto a mattress, not real falls of older people",
                      "a research sensor on the wrist with its own axes, not the IRA watch",
                      "about 20 Hz resampled to 50 Hz by linear interpolation: content above 10 Hz is not restored"],
           "summary": summary, "per_activity": per_activity,
           "per_subject_falls": {s: {"falls": len(v), "caught": sum(1 for r in v if r["raised"] > 0)} for s, v in sorted(by_subject.items())},
           "header_sample": header_sample,
           "machine": f"{platform.machine()}, {platform.system()} {platform.release()}",
           "seconds_to_run": round(time.time() - t0, 1)}
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "unreadable_recordings"}, indent=1))
    print(json.dumps({"per_activity": per_activity}, ensure_ascii=False))
    print(json.dumps({"header_sample": header_sample[:25]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
