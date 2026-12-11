"""Export the shipped watch fall model (v3) to C for the bench prototype's firmware.

Reads the exact files the watch ships (`watch/app/src/main/assets/fall_model.tflite` and
`fall_model.json`), refuses any other model (same SHA-256 rule as `FallModelSpec.mayRun`), and writes:

  firmware/core/fall_model_weights.h   the network's weights in float32 (the two int8 convolutions
                                        dequantised with their per-channel scales) and the spec;
  tests/reference_vectors.h            the TensorFlow Lite interpreter's probability for a fixed set
                                        of synthetic windows, which the C port must reproduce.

The synthetic windows come from a generator that the C tests repeat bit for bit
(`tests/synthetic_windows.h`): no dataset sample is used or stored.

Usage (needs `ai-edge-litert` and `numpy`):
    python -I hardware/bench-prototype/tools/export_fall_model.py [--check]
With --check, nothing is written; the exit code is 1 if either file would change.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
TFLITE = ROOT / "watch/app/src/main/assets/fall_model.tflite"
SPEC = ROOT / "watch/app/src/main/assets/fall_model.json"
OUT_WEIGHTS = ROOT / "hardware/bench-prototype/firmware/core/fall_model_weights.h"
OUT_VECTORS = ROOT / "hardware/bench-prototype/tests/reference_vectors.h"
REVIEWED_SHA256 = "2cab7c9bcbf60de51d7c42f5690ad549bcbf4f13eb6266c35bf5d0a59b063278"
PROVENANCE = "ira-fall-v3-licensed"
N_WINDOWS = 64
WIN = 200


# --- the synthetic window generator; tests/synthetic_windows.h is the same in C ------------------

def xorshift32(state: int) -> int:
    state ^= (state << 13) & 0xFFFFFFFF
    state ^= state >> 17
    state ^= (state << 5) & 0xFFFFFFFF
    return state & 0xFFFFFFFF


def synthetic_window(k: int) -> np.ndarray:
    """Window k: gravity on one axis, noise, and for odd k an impact at sample 100 of 1.5 to 6 g
    followed by stillness (k % 4 == 1) or by movement (k % 4 == 3). Every value is a multiple of
    1/1024, exact in float32."""
    s = (0x9E3779B9 ^ (k * 2654435761)) & 0xFFFFFFFF or 1
    out = np.zeros((WIN, 4), np.float32)
    axis = k % 3
    for i in range(WIN):
        row = [0, 0, 0]
        for c in range(3):
            s = xorshift32(s)
            amp = 64 if (k % 4 == 3 and i > 110) else 12       # in 1/1024 g
            row[c] = int(s % (2 * amp + 1)) - amp
        row[axis] += 1024                                      # 1 g of gravity
        if k % 2 == 1 and 100 <= i < 104:
            s = xorshift32(s)
            peak = 1536 + int(s % 4609)                        # 1.5 g to 6 g
            row[(axis + 1) % 3] += peak
        out[i, :3] = np.array(row, np.float32) / np.float32(1024.0)
        x, y, z = out[i, 0], out[i, 1], out[i, 2]
        out[i, 3] = np.sqrt(np.float32(x * x + y * y) + np.float32(z * z), dtype=np.float32)
    return out


# --- export -------------------------------------------------------------------------------------

def cf(v: float) -> str:
    """A C float literal: always with a decimal point or exponent, so 0 becomes 0.0f."""
    t = f"{float(v):.9g}"
    if not any(ch in t for ch in ".eE"):
        t += ".0"
    return t + "f"


def c_array(name: str, a: np.ndarray) -> str:
    flat = a.astype(np.float32).ravel()
    body = ",\n".join("    " + ", ".join(cf(v) for v in flat[i:i + 8]) for i in range(0, len(flat), 8))
    shape = " x ".join(str(d) for d in a.shape)
    return f"/* shape {shape}, row-major */\nstatic const float {name}[{len(flat)}] = {{\n{body}\n}};\n"


def load():
    from ai_edge_litert.interpreter import Interpreter
    raw = TFLITE.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    spec = json.loads(SPEC.read_text())
    if sha != REVIEWED_SHA256 or spec.get("tfliteSha256") != sha or spec.get("provenance") != PROVENANCE:
        sys.exit(f"refused: {TFLITE} is not the reviewed v3 model (sha256 {sha})")
    it = Interpreter(model_path=str(TFLITE), experimental_preserve_all_tensors=True)
    it.allocate_tensors()
    return it, spec, sha


def weights(it) -> dict[str, np.ndarray]:
    by_name = {}
    for t in it.get_tensor_details():
        by_name.setdefault(t["name"], []).append(t)

    def tensor(index):
        t = next(x for x in it.get_tensor_details() if x["index"] == index)
        v = it.get_tensor(index)
        if v.dtype == np.int8:
            q = t["quantization_parameters"]
            scale = q["scales"].reshape((-1,) + (1,) * (v.ndim - 1))
            v = (v.astype(np.float32) - q["zero_points"].reshape(scale.shape)) * scale
        return v.astype(np.float32)

    ops = it._get_ops_details()
    convs = [o for o in ops if o["op_name"] == "CONV_2D"]
    fcs = [o for o in ops if o["op_name"] == "FULLY_CONNECTED"]
    w = {}
    for n, o in enumerate(convs, 1):
        k = tensor(o["inputs"][1])              # [out, 1, k, in]
        w[f"conv{n}_w"] = k[:, 0, :, :]         # [out, k, in]
        w[f"conv{n}_b"] = tensor(o["inputs"][2])
    for n, o in enumerate(fcs, 1):
        w[f"dense{n}_w"] = tensor(o["inputs"][1])   # [out, in]
        w[f"dense{n}_b"] = tensor(o["inputs"][2])
    return w


def numpy_forward(w, x):
    """The same network in float64 numpy, to tell a C bug from TensorFlow Lite's own rounding."""
    def conv(h, k, b):
        o, ks, _ = k.shape
        p = ks // 2
        hp = np.pad(h, ((p, p), (0, 0)))
        out = np.stack([np.einsum("ki,oki->o", hp[t:t + ks], k) for t in range(h.shape[0])]) + b
        return np.maximum(out, 0)

    def pool(h):
        n = h.shape[0] // 4
        return h[: n * 4].reshape(n, 4, -1).max(1)

    h = pool(conv(x.astype(np.float64), w["conv1_w"], w["conv1_b"]))
    h = pool(conv(h, w["conv2_w"], w["conv2_b"]))
    h = conv(h, w["conv3_w"], w["conv3_b"]).max(0)
    h = np.maximum(w["dense1_w"] @ h + w["dense1_b"], 0)
    z = (w["dense2_w"] @ h + w["dense2_b"])[0]
    return 1 / (1 + np.exp(-z))


def render(it, spec, sha):
    w = weights(it)
    mean = np.array(spec["mean"], np.float32)
    std = np.array(spec["std"], np.float32)
    head = (
        "/* Generated by hardware/bench-prototype/tools/export_fall_model.py from the watch's shipped model.\n"
        f" * Model: {spec['provenance']}, tflite sha256 {sha}.\n"
        " * The two int8 convolutions are dequantised with their per-channel scales; all else is float32.\n"
        " * Do not edit; run the tool again. */\n"
        "#ifndef IRA_FALL_MODEL_WEIGHTS_H\n#define IRA_FALL_MODEL_WEIGHTS_H\n\n"
        f"#define IRA_MODEL_SHA256 \"{sha}\"\n"
        f"#define IRA_MODEL_PROVENANCE \"{spec['provenance']}\"\n"
        f"#define IRA_MODEL_THRESHOLD {cf(spec['threshold'])}\n"
        f"#define IRA_MODEL_CANDIDATE_G {cf(spec['candidateG'])}\n"
        f"#define IRA_MODEL_RATE_HZ {spec['rateHz']}\n"
        f"#define IRA_MODEL_WINDOW {spec['windowSamples']}\n\n"
    )
    body = c_array("IRA_MODEL_MEAN", mean) + c_array("IRA_MODEL_STD", std)
    for name in ("conv1_w", "conv1_b", "conv2_w", "conv2_b", "conv3_w", "conv3_b",
                 "dense1_w", "dense1_b", "dense2_w", "dense2_b"):
        body += c_array("IRA_" + name.upper(), w[name])
    weights_h = head + body + "\n#endif\n"

    inp = it.get_input_details()[0]["index"]
    out = it.get_output_details()[0]["index"]
    probs, np_probs = [], []
    for k in range(N_WINDOWS):
        x = (synthetic_window(k) - mean) / std
        it.set_tensor(inp, x[None].astype(np.float32))
        it.invoke()
        probs.append(float(it.get_tensor(out)[0, 0]))
        np_probs.append(float(numpy_forward(w, x)))
    gap = max(abs(a - b) for a, b in zip(probs, np_probs))
    vectors_h = (
        "/* Generated by hardware/bench-prototype/tools/export_fall_model.py. TensorFlow Lite's probability\n"
        " * for each synthetic window of tests/synthetic_windows.h, and the same network in float64 numpy\n"
        f" * (largest gap between the two: {gap:.3g}). Do not edit; run the tool again. */\n"
        "#ifndef IRA_REFERENCE_VECTORS_H\n#define IRA_REFERENCE_VECTORS_H\n\n"
        f"#define IRA_REF_WINDOWS {N_WINDOWS}\n"
        "static const float IRA_REF_TFLITE[IRA_REF_WINDOWS] = {\n"
        + ",\n".join("    " + ", ".join(cf(v) for v in probs[i:i + 4]) for i in range(0, N_WINDOWS, 4))
        + "\n};\nstatic const float IRA_REF_FLOAT64[IRA_REF_WINDOWS] = {\n"
        + ",\n".join("    " + ", ".join(cf(v) for v in np_probs[i:i + 4]) for i in range(0, N_WINDOWS, 4))
        + "\n};\n\n#endif\n"
    )
    return weights_h, vectors_h


VECTOR_TOLERANCE = 1e-4
_FLOAT = re.compile(r"(-?\d+(?:\.\d+)?(?:e-?\d+)?)f\b")


def vectors_gap(old_text: str, new_text: str):
    """The largest difference between the probabilities of two reference_vectors.h texts, or None
    when they do not hold the same number of values."""
    old, new = [float(v) for v in _FLOAT.findall(old_text)], [float(v) for v in _FLOAT.findall(new_text)]
    if len(old) != len(new) or not old:
        return None
    return max(abs(x - y) for x, y in zip(old, new))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if a file would change")
    a = ap.parse_args()
    it, spec, sha = load()
    weights_h, vectors_h = render(it, spec, sha)
    changed = [p for p, text in ((OUT_WEIGHTS, weights_h), (OUT_VECTORS, vectors_h))
               if not p.exists() or p.read_text() != text]
    if a.check:
        # The weights must match to the character. The reference probabilities come out of the TensorFlow
        # Lite interpreter, whose hybrid int8 kernels round differently on different CPUs (the runner's
        # changed between December 1st and 11th, 2026), so they are compared as numbers, within
        # VECTOR_TOLERANCE, far below the 0.9 decision threshold's margin and the largest gap the
        # tests already accept.
        if OUT_VECTORS in changed and OUT_VECTORS.exists():
            worst = vectors_gap(OUT_VECTORS.read_text(), vectors_h)
            if worst is not None and worst <= VECTOR_TOLERANCE:
                print(f"reference vectors differ by at most {worst:.3g} (within {VECTOR_TOLERANCE:g}): current")
                changed.remove(OUT_VECTORS)
            else:
                print(f"reference vectors differ by {worst if worst is not None else 'a different count'}")
        for p in changed:
            print(f"out of date: {p.relative_to(ROOT)}")
        return 1 if changed else 0
    OUT_WEIGHTS.write_text(weights_h)
    OUT_VECTORS.write_text(vectors_h)
    print(f"wrote {OUT_WEIGHTS.relative_to(ROOT)} and {OUT_VECTORS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
