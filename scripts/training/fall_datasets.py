"""Loaders for the two licence-cleared fall datasets, into one common format (docs/datasets/LICENCES.md).

Only WEDA-FALL and SisFall are read here. UMAFall and KFall are not cleared and are never loaded.
Every dataset is read from $IRACARE_DATA_DIR (outside the repository); nothing is written back.

Common format, one dict per recording:
    dataset    "weda_fall" | "sisfall"
    subject    "weda:U07", "sisfall:SA12", ...           (subject-wise splits use this)
    group      "young" | "older"
    placement  "wrist" (WEDA-FALL, Fitbit Sense) | "waist" (SisFall, belt-worn board)
    activity   the dataset's own code, e.g. "F03", "D11"
    kind       "fall" | "adl"
    acc        (N, 3) float64, g, at RATE_HZ (the watch's fall-model rate, watch/app/src/main/assets/fall_model.json)
    gyro       (N, 3) float64, deg/s, at RATE_HZ, or None
    fall_s     (start, end) seconds on the resampled signal, WEDA-FALL falls only (its hand annotation); None otherwise
    seconds    N / RATE_HZ

Units and rates come from each dataset's own documentation, never assumed:
  * WEDA-FALL (README): Fitbit Sense on the wrist, acquired at 50 Hz (the 40 Hz copies are derived from it).
    Accelerometer in m/s^2: checked on every file (a still wrist reads about 9.8; scripts/eval/fall_cross_weda.py,
    steps 1 to 4, reused here). Gyroscope: the README gives no unit. The values are rad/s (the Fitbit Sense
    gyroscope API's unit: jogging has a median magnitude of 2.9 and falls peak near 32, where deg/s would read in the
    hundreds), and a file whose median magnitude is not plausible in rad/s is refused, not rescaled.
  * SisFall (Readme.txt in the official zip): the rate and each sensor's resolution and range are read from the
    Readme at load time, and the documented conversion [(2 * range) / 2^resolution] * reading is applied; if the
    Readme does not state them, loading stops. Accelerometer: ADXL345; gyroscope: ITG3200 (the Readme's column order).
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import os
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("fall_cross_weda", ROOT / "scripts" / "eval" / "fall_cross_weda.py")
weda_eval = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(weda_eval)

#: The watch's fall-model rate, read from the shipped spec rather than restated.
RATE_HZ = int(json.loads((ROOT / "watch/app/src/main/assets/fall_model.json").read_text())["rateHz"])
CLEARED = ("weda_fall", "sisfall")
NOT_CLEARED = ("umafall", "kfall")
WEDA_OLDER_FROM = weda_eval.OLDER_FROM_USER        # README: users 1-14 young, 21-31 older (daily activities only)
GYRO_RAD_S_MEDIAN_MAX = 15.0                        # a median above this is not plausible in rad/s for these activities


def data_dir() -> Path:
    root = os.environ.get("IRACARE_DATA_DIR")
    if not root:
        raise SystemExit("set IRACARE_DATA_DIR to the private data directory (outside the repository)")
    path = Path(root).resolve()
    if path == ROOT or ROOT in path.parents:
        raise SystemExit(f"IRACARE_DATA_DIR ({path}) is inside the repository; raw data never goes into the repo")
    return path


def refuse_uncleared(name: str) -> None:
    if name.lower().replace("-", "").replace("_", "") in NOT_CLEARED:
        raise SystemExit(f"{name} is not licence-cleared (docs/datasets/LICENCES.md); it is never loaded")


def _resample(xyz: np.ndarray, native_hz: float, out_hz: int = RATE_HZ) -> np.ndarray:
    n = len(xyz)
    src = np.arange(n) / native_hz
    m = int(math.floor((n - 1) / native_hz * out_hz + 1e-9)) + 1
    dst = np.arange(m) / out_hz
    return np.stack([np.interp(dst, src, xyz[:, j]) for j in range(3)], axis=1)


# ── WEDA-FALL ────────────────────────────────────────────────────────────────

def _read_weda_gyro(path: Path) -> tuple[np.ndarray, np.ndarray]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    if not rows or [c.strip() for c in rows[0]] != ["gyro_time_list", "gyro_x_list", "gyro_y_list", "gyro_z_list"]:
        raise weda_eval.RecordingError("bad_header", f"{path}: not a WEDA-FALL gyroscope file")
    a = np.array([[float(v) for v in r] for r in rows[1:] if r], dtype=np.float64)
    if a.ndim != 2 or a.shape[1] != 4 or len(a) < 10:
        raise weda_eval.RecordingError("too_short", f"{path}: fewer than 10 samples")
    return a[:, 0], a[:, 1:]


def _weda_gyro_dps(path: Path) -> np.ndarray:
    t, xyz = _read_weda_gyro(path)
    if not np.all(np.isfinite(xyz)):
        raise weda_eval.RecordingError("not_finite", "gyroscope samples must be finite")
    med = float(np.median(np.linalg.norm(xyz, axis=1)))
    if med > GYRO_RAD_S_MEDIAN_MAX:
        raise weda_eval.RecordingError("unit_mismatch", f"gyroscope median {med:.2f} is not plausible in rad/s")
    t, xyz, _ = weda_eval.order_by_time(t, xyz)
    hz = weda_eval.native_rate(t)
    return _resample(xyz, hz) * (180.0 / math.pi)


def load_weda(root: Path | None = None) -> tuple[list[dict], dict]:
    """Every WEDA-FALL recording at 50 Hz (dataset/50Hz) in the common format, and what was refused."""
    base = (root or data_dir() / "weda_fall") / "dataset"
    with open(base / "fall_timestamps.csv", newline="", encoding="utf-8-sig") as fh:
        ann = {r["filename"]: (float(r["start_time"]), float(r["end_time"])) for r in csv.DictReader(fh)}
    recs, refused = [], {}
    for path, act, user, trial in weda_eval.files(base):
        try:
            rec = weda_eval.load_recording(path)
        except weda_eval.RecordingError as e:
            refused[e.code] = refused.get(e.code, 0) + 1
            continue
        acc = rec["acc_g"]
        gyro_path = path.with_name(path.name.replace("_accel.csv", "_gyro.csv"))
        gyro = None
        if gyro_path.exists():
            try:
                gyro = _weda_gyro_dps(gyro_path)
            except weda_eval.RecordingError as e:
                refused[f"gyro_{e.code}"] = refused.get(f"gyro_{e.code}", 0) + 1
        if gyro is not None:
            n = min(len(acc), len(gyro))
            acc, gyro = acc[:n], gyro[:n]
        fall_s = None
        if act.startswith("F"):
            s, e = ann[f"{act}/U{user:02d}_R{trial:02d}"]
            fall_s = (weda_eval.delivery_to_signal_time(rec["t_delivery"], s, rec["native_hz"]),
                      weda_eval.delivery_to_signal_time(rec["t_delivery"], e, rec["native_hz"]))
        recs.append({"dataset": "weda_fall", "subject": f"weda:U{user:02d}",
                     "group": "older" if user >= WEDA_OLDER_FROM else "young", "placement": "wrist",
                     "activity": act, "trial": trial, "kind": "fall" if act.startswith("F") else "adl",
                     "acc": acc, "gyro": gyro, "fall_s": fall_s, "seconds": len(acc) / RATE_HZ})
    return recs, refused


# ── SisFall (official release only) ──────────────────────────────────────────

_OTHER = r"(?:(?!ADXL345|ITG3200|MMA8451Q).)"   # no other sensor's name in between: each value is read beside its own
_SENSOR_RE = {
    "ADXL345": re.compile(r"ADXL345" + _OTHER + r"{0,120}?Resolution:\s*(\d+)\s*bits" + _OTHER + r"{0,80}?Range:\s*\+-\s*(\d+)\s*g",
                          re.S | re.I),
    "ITG3200": re.compile(r"ITG3200" + _OTHER + r"{0,120}?Resolution:\s*(\d+)\s*bits" + _OTHER + r"{0,80}?Range:\s*\+-\s*(\d+)",
                          re.S | re.I),
}
_RATE_RE = re.compile(r"(\d{2,4})\s*Hz", re.I)
_SISFALL_FILE = re.compile(r"^(?P<act>[DF]\d\d)_(?P<subj>S[AE]\d\d)_R(?P<trial>\d\d)\.txt$")


def sisfall_constants(readme_text: str) -> dict:
    """The rate and the ADXL345 / ITG3200 resolution and range, as the official Readme states them. Stops when the
    Readme does not state one (nothing is assumed)."""
    out = {}
    for sensor, rx in _SENSOR_RE.items():
        m = rx.search(readme_text)
        if not m:
            raise SystemExit(f"SisFall Readme: no resolution and range found for {sensor}; read it and update the loader")
        bits, rng = int(m.group(1)), int(m.group(2))
        out[sensor] = {"resolution_bits": bits, "range": rng, "scale": (2 * rng) / (2 ** bits)}
    rates = {int(r) for r in _RATE_RE.findall(readme_text)}
    if len(rates) != 1:
        raise SystemExit(f"SisFall Readme: expected one sampling rate in Hz, found {sorted(rates)}")
    out["rate_hz"] = rates.pop()
    return out


def load_sisfall(root: Path | None = None) -> tuple[list[dict], dict]:
    """Every SisFall recording in the common format (official zip, extracted by scripts/prepare_sisfall.py)."""
    base = root or data_dir() / "sisfall"
    readmes = sorted(base.rglob("Readme.txt")) + sorted(base.rglob("README.txt"))
    if not readmes:
        raise SystemExit(f"no SisFall Readme under {base}: run scripts/prepare_sisfall.py on the official zip")
    k = sisfall_constants(readmes[0].read_text(encoding="utf-8", errors="replace"))
    acc_scale, gyro_scale, hz = k["ADXL345"]["scale"], k["ITG3200"]["scale"], k["rate_hz"]
    recs, refused = [], {}
    for path in sorted(base.rglob("*.txt")):
        m = _SISFALL_FILE.match(path.name)
        if not m:
            continue
        rows = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip().rstrip(";").strip()
            if not line:
                continue
            vals = [v.strip() for v in line.split(",")]
            if len(vals) != 9:
                refused["bad_row"] = refused.get("bad_row", 0) + 1
                rows = None
                break
            rows.append([float(v) for v in vals])
        if not rows or len(rows) < 10:
            refused["too_short_or_bad"] = refused.get("too_short_or_bad", 0) + 1
            continue
        raw = np.array(rows, dtype=np.float64)
        acc = _resample(raw[:, 0:3] * acc_scale, hz)          # ADXL345, g
        gyro = _resample(raw[:, 3:6] * gyro_scale, hz)        # ITG3200, deg/s
        med = float(np.median(np.linalg.norm(acc, axis=1)))
        if not 0.5 <= med <= 2.0:
            refused["unit_mismatch"] = refused.get("unit_mismatch", 0) + 1
            continue
        subj, act = m.group("subj"), m.group("act")
        recs.append({"dataset": "sisfall", "subject": f"sisfall:{subj}", "group": "older" if subj.startswith("SE") else "young",
                     "placement": "waist", "activity": act, "trial": int(m.group("trial")),
                     "kind": "fall" if act.startswith("F") else "adl", "acc": acc, "gyro": gyro, "fall_s": None,
                     "seconds": len(acc) / RATE_HZ})
    refused["constants"] = k
    return recs, refused
