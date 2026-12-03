#!/usr/bin/env python3
"""Candidate wrist fall-detector architectures for the one bounded optimisation round (3 December 2026).

The shipped v3 is a 6,705-parameter 1D CNN over a 4-second window of (ax, ay, az, |a|) at 50 Hz
(fall_model_v2.make_model; fixed, never retrained here: docs/ai/fall/REPRODUCIBILITY.md). Each candidate below is
a small, technically motivated change, not a bigger network for its own sake. All take the same (WIN, 4) window and
emit one probability, so they drop into fall_experiments.fit unchanged and convert to TensorFlow Lite as v3 does.

| Key        | Idea                                                                           |
| ---------- | ------------------------------------------------------------------------------ |
| v3_arch    | the shipped architecture, retrained (the control; labelled as a retrain)       |
| cnn_wide   | v3 with wider early filters and batch normalisation: the same depth, better conditioned |
| tcn        | dilated causal convolutions: a receptive field over the whole window at ~v3's size, so the pre-impact and post-impact seconds are read together (docs/ai/fall/V4_LIMITS.md: a struggle after the impact is still a fall) |
| cnn_gru    | v3's convolutional front end, then a small GRU over the pooled sequence: order-aware post-impact reading |
| multiscale | two convolutional branches with short and long kernels on the same window, concatenated: impact shape and slower orientation change side by side |

`describe(tf)` lists trainable parameters and TensorFlow Lite size per candidate without any data, so the
deployment cost is known before a job is spent. Screening uses one predefined seed; the shortlist uses five
(fall_experiments.py --candidates ... --seeds ...).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

WIN = 200          # fall_model_v2.WIN: 4 s at 50 Hz
CHANNELS = 4       # ax, ay, az, |a| (fall_model_v2.features)
SCREENING_SEED_KEY = "screen"
SHORTLIST_SEEDS = ("s1", "s2", "s3", "s4", "s5")   # keys for fall_repro.seed_for; never chosen after the fact


def _v3_arch(tf):
    L = tf.keras.layers
    return tf.keras.Sequential([
        L.Input((WIN, CHANNELS)),
        L.Conv1D(16, 7, activation="relu", padding="same"), L.MaxPool1D(4),
        L.Conv1D(32, 5, activation="relu", padding="same"), L.MaxPool1D(4),
        L.Conv1D(32, 3, activation="relu", padding="same"), L.GlobalMaxPool1D(),
        L.Dense(16, activation="relu"), L.Dropout(0.2),
        L.Dense(1, activation="sigmoid"),
    ], name="v3_arch")


def _cnn_wide(tf):
    L = tf.keras.layers
    return tf.keras.Sequential([
        L.Input((WIN, CHANNELS)),
        L.Conv1D(24, 9, padding="same", use_bias=False), L.BatchNormalization(), L.ReLU(), L.MaxPool1D(4),
        L.Conv1D(32, 5, padding="same", use_bias=False), L.BatchNormalization(), L.ReLU(), L.MaxPool1D(4),
        L.Conv1D(32, 3, padding="same", use_bias=False), L.BatchNormalization(), L.ReLU(), L.GlobalMaxPool1D(),
        L.Dense(16, activation="relu"), L.Dropout(0.2),
        L.Dense(1, activation="sigmoid"),
    ], name="cnn_wide")


def _tcn(tf):
    L = tf.keras.layers
    inp = L.Input((WIN, CHANNELS))
    x = L.Conv1D(16, 1, padding="same")(inp)
    for d in (1, 2, 4, 8, 16):                      # receptive field 1 + 2*(1+2+4+8+16) = 63 samples per stack
        y = L.Conv1D(16, 3, padding="causal", dilation_rate=d, activation="relu")(x)
        y = L.Conv1D(16, 1, padding="same")(y)
        x = L.Add()([x, y])
    x = L.ReLU()(x)
    x = L.GlobalMaxPool1D()(x)
    x = L.Dense(16, activation="relu")(x)
    x = L.Dropout(0.2)(x)
    out = L.Dense(1, activation="sigmoid")(x)
    return tf.keras.Model(inp, out, name="tcn")


def _cnn_gru(tf):
    L = tf.keras.layers
    return tf.keras.Sequential([
        L.Input((WIN, CHANNELS)),
        L.Conv1D(16, 7, activation="relu", padding="same"), L.MaxPool1D(4),
        L.Conv1D(24, 5, activation="relu", padding="same"), L.MaxPool1D(4),     # 12 steps of 0.32 s
        L.GRU(16, unroll=True),                                                   # unrolled: plain TFLite ops
        L.Dense(16, activation="relu"), L.Dropout(0.2),
        L.Dense(1, activation="sigmoid"),
    ], name="cnn_gru")


def _multiscale(tf):
    L = tf.keras.layers
    inp = L.Input((WIN, CHANNELS))
    short = L.Conv1D(16, 5, activation="relu", padding="same")(inp)
    short = L.MaxPool1D(4)(short)
    short = L.Conv1D(16, 3, activation="relu", padding="same")(short)
    long = L.Conv1D(8, 25, activation="relu", padding="same", strides=2)(inp)     # half a second per kernel
    long = L.MaxPool1D(2)(long)
    long = L.Conv1D(16, 7, activation="relu", padding="same")(long)
    x = L.Concatenate()([L.GlobalMaxPool1D()(short), L.GlobalMaxPool1D()(long),
                         L.GlobalAveragePooling1D()(short), L.GlobalAveragePooling1D()(long)])
    x = L.Dense(16, activation="relu")(x)
    x = L.Dropout(0.2)(x)
    out = L.Dense(1, activation="sigmoid")(x)
    return tf.keras.Model(inp, out, name="multiscale")


CANDIDATES = {"v3_arch": _v3_arch, "cnn_wide": _cnn_wide, "tcn": _tcn, "cnn_gru": _cnn_gru, "multiscale": _multiscale}


def make(tf, key: str):
    return CANDIDATES[key](tf)


def tflite_bytes(tf, model) -> bytes:
    """The same conversion the shipped model uses: float32, default optimisations off (fall_model_v3)."""
    conv = tf.lite.TFLiteConverter.from_keras_model(model)
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS]
    return conv.convert()


def describe(tf, keys=None) -> dict:
    """Trainable parameters, TensorFlow Lite size and CPU latency of one inference, per candidate, with no data."""
    import time
    out = {}
    for key in keys or CANDIDATES:
        m = make(tf, key)
        params = int(sum(int(np.prod(w.shape)) for w in m.trainable_weights))
        row = {"trainable_parameters": params}
        try:
            blob = tflite_bytes(tf, m)
            row["tflite_bytes"] = len(blob)
            it = tf.lite.Interpreter(model_content=blob)
            it.allocate_tensors()
            i, o = it.get_input_details()[0], it.get_output_details()[0]
            x = np.zeros(i["shape"], np.float32)
            it.set_tensor(i["index"], x); it.invoke()               # warm
            t0 = time.perf_counter()
            for _ in range(50):
                it.set_tensor(i["index"], x); it.invoke()
            row["cpu_inference_ms_mean_of_50"] = round((time.perf_counter() - t0) / 50 * 1000, 3)
            row["tflite_ops"] = sorted({d["op_name"] for d in it._get_ops_details()}) if hasattr(it, "_get_ops_details") else None
            row["tflite_ok"] = True
        except Exception as e:   # noqa: BLE001
            row["tflite_ok"] = False
            row["tflite_error"] = f"{type(e).__name__}: {str(e)[:200]}"
        out[key] = row
    return out


if __name__ == "__main__":
    import tensorflow as tf
    print(json.dumps(describe(tf), indent=1))
