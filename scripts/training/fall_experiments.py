# IRA CARE: fall experiments on the three licence-cleared datasets (docs/datasets/LICENCES.md).
#
#   Experiment A (all data):   train on SisFall (all subjects) + UMAFall wrist + WEDA-FALL training subjects.
#   Experiment B (wrist only): UMAFall wrist + WEDA-FALL training subjects.
#   Experiment C (baseline):   WEDA-FALL training subjects only.
#     A, B and C are tested on the same held-out WEDA-FALL and held-out UMAFall subjects.
#   Generalisation: train on two datasets (all their subjects), test on the third (all its subjects), each way round.
#   Reference: the shipped fall model v3 (unchanged), scored the same way on the same recordings.
#
# Everything below was fixed before any result was looked at (1 December 2026):
#   * Subjects. WEDA-FALL's 14 young participants (users 1-14, falls and daily activities) and UMAFall's
#     participants are each split subject-wise into 7 folds; fold k tests WEDA-FALL fold k and UMAFall fold k with a
#     model that saw neither. In each fold, 2 WEDA-FALL (and, where UMAFall is trained on, 2 UMAFall) training
#     subjects are held back as validation to choose the threshold, then the model is retrained on all the fold's
#     training subjects. SisFall subjects are training data only (A), or the test set (generalisation). WEDA-FALL's 11
#     older participants (21-31, aged 77 to 95, daily activities only, no falls) are never trained on: every model is
#     scored on all of them.
#   * Signal. The common format of scripts/training/fall_datasets.py: accelerometer in g at the watch's 50 Hz. UMAFall:
#     the wrist sensor only. The model is the shipped architecture (fall_model_v2.make_model: x, y, z and magnitude,
#     4 s windows) and reads the accelerometer only; the gyroscope (deg/s) is loaded and kept for later work.
#   * Candidates. The shipped watch's: the first sample at or above the shipped spec's candidateG opens a candidate,
#     the peak is the largest magnitude in the next 1.5 s, and the model's window is aligned at that peak.
#   * Training windows. Falls: per fall recording, the candidate holding the recording's largest magnitude inside the
#     annotated fall (WEDA-FALL) or the whole recording (SisFall and UMAFall, which have no annotation, as BITS-2 was
#     handled); a fall with no candidate contributes no window. Daily activities: every candidate is a negative.
#     Augmentation and class weights are fall_model_v2.train's, unchanged.
#   * Threshold. fall_model_v3.choose_threshold: the highest threshold at which the validation falls are caught at
#     least as often as the watch's rule detector catches them there, plus 0.05.
#   * Scoring, per recording. A fall recording is caught when a candidate at or above the threshold has its peak
#     inside the annotated fall widened by 1 s each side (WEDA-FALL) or anywhere in the recording (SisFall, UMAFall).
#     A daily-activity recording raises a false alarm when any candidate is at or above the threshold.
#     Sensitivity = falls caught / falls; specificity = daily-activity recordings without an alarm / all of them;
#     F1 from those counts; false alarms per hour = alarms / hours of daily activity. Each test dataset separately;
#     WEDA-FALL's older participants separately again. The older group's 0.47 h is short: counts beside every rate.
#   * Production is not changed: no alert threshold, candidate level or countdown logic is touched. Proposals go
#     to the owner in docs/datasets/EVALUATION.md.
#
#   IRACARE_DATA_DIR=/private/data python3 -I scripts/training/fall_experiments.py --experiments B,C --out <dir>
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import fall_datasets as fd  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v2 = _load("fall_model_v2", HERE / "fall_model_v2.py")
v3 = _load("fall_model_v3", HERE / "fall_model_v3.py")

T0 = time.time()
SEED = 20261201
FOLDS = 7
VALIDATION_SUBJECTS = 2
EPOCHS = 12
TOLERANCE_S = fd.weda_eval.FALL_TOLERANCE_S
SHIPPED = json.loads((ROOT / "watch/app/src/main/assets/fall_model.json").read_text())
CANDIDATE_G = float(SHIPPED["candidateG"])
SETTLE = v3.SETTLE
WIN, IMPACT_AT = v2.WIN, v2.IMPACT_AT


def log(m):
    print(f"[{time.time() - T0:7.1f}s] {m}", flush=True)


def candidates(acc):
    """The shipped watch's candidate stream at the shipped candidateG (as fall_model_v3.candidates, at 2.0 g)."""
    mag = np.linalg.norm(acc, axis=1)
    out, i, n = [], 0, len(mag)
    while i < n:
        if mag[i] >= CANDIDATE_G:
            p = i + int(np.argmax(mag[i:min(n, i + SETTLE + 1)]))
            out.append(p)
            i = p + (WIN - IMPACT_AT) + 1
        else:
            i += 1
    return out


def prepare(r):
    """Candidates and their windows; for falls, which candidate is the fall and whether the rule caught it."""
    acc = r["acc"]
    peaks = candidates(acc)
    wins = [v2.features(v2.window_at(acc, p)[0]) for p in peaks]
    item = {**{k: r[k] for k in ("dataset", "subject", "group", "activity", "kind", "seconds")}, "peaks": peaks, "wins": wins}
    if r["kind"] == "fall":
        mag = np.linalg.norm(acc, axis=1)
        if r["fall_s"] is not None:
            lo = max(0, int((r["fall_s"][0] - TOLERANCE_S) * fd.RATE_HZ))
            hi = min(len(acc), int((r["fall_s"][1] + TOLERANCE_S) * fd.RATE_HZ) + 1)
        else:
            lo, hi = 0, len(acc)
        k = lo + int(np.argmax(mag[lo:hi])) if hi > lo else int(np.argmax(mag))
        item["fall_window"] = (lo, hi)
        mine = [j for j, p in enumerate(peaks) if lo <= p < hi]
        item["fall_candidate"] = min(mine, key=lambda j: abs(peaks[j] - k)) if mine else None
        evs = v2.rule_events(acc)
        item["rule_caught"] = int(any(e["outcome"] in ("fall", "open") and lo <= e["impact"] < hi for e in evs))
    return item


def scores(model_fn, items):
    return [model_fn(it["wins"]) if it["wins"] else np.zeros(0) for it in items]


def evaluate(items, item_scores, thr):
    """Per-recording outcomes at threshold thr (a scalar or one per item)."""
    thr = np.broadcast_to(np.asarray(thr, dtype=float), (len(items),))
    falls = adl_young = adl_older = 0
    caught = alarms_young = alarms_older = adl_young_rec_alarm = adl_older_rec_alarm = 0
    hours_young = hours_older = 0.0
    for it, s, t in zip(items, item_scores, thr):
        hit = s >= t
        if it["kind"] == "fall":
            falls += 1
            lo, hi = it["fall_window"]
            caught += int(any(h and lo <= p < hi for h, p in zip(hit, it["peaks"])))
        elif it["group"] == "older":
            adl_older += 1; hours_older += it["seconds"] / 3600
            alarms_older += int(hit.sum()); adl_older_rec_alarm += int(hit.any())
        else:
            adl_young += 1; hours_young += it["seconds"] / 3600
            alarms_young += int(hit.sum()); adl_young_rec_alarm += int(hit.any())
    tp, fn, fp = caught, falls - caught, adl_young_rec_alarm
    sens = tp / falls if falls else None
    spec = (adl_young - fp) / adl_young if adl_young else None
    prec = tp / (tp + fp) if (tp + fp) else None
    f1 = (2 * prec * sens / (prec + sens)) if prec and sens else 0.0
    r4 = lambda x: None if x is None else round(float(x), 4)  # noqa: E731
    return {"falls": falls, "falls_caught": tp, "sensitivity": r4(sens),
            "adl_recordings_young": adl_young, "adl_recordings_young_with_alarm": fp, "specificity_young": r4(spec),
            "f1": r4(f1), "precision": r4(prec),
            "false_alarms_young": alarms_young, "adl_hours_young": round(hours_young, 3),
            "false_alarms_per_hour_young": r4(alarms_young / hours_young) if hours_young else None,
            "adl_recordings_older": adl_older, "adl_recordings_older_with_alarm": adl_older_rec_alarm,
            "false_alarms_older": alarms_older, "adl_hours_older": round(hours_older, 3),
            "false_alarms_per_hour_older": r4(alarms_older / hours_older) if hours_older else None}


def train_windows(items):
    pos = [it["wins"][it["fall_candidate"]] for it in items if it["kind"] == "fall" and it["fall_candidate"] is not None]
    neg = [w for it in items if it["kind"] == "adl" for w in it["wins"]]
    return pos, neg


def per_dataset(items, item_scores, thr):
    """evaluate() for each test dataset separately (WEDA-FALL young; UMAFall; SisFall) and WEDA-FALL's older group."""
    out = {}
    thr = np.broadcast_to(np.asarray(thr, dtype=float), (len(items),))
    for name, keep in (("weda_fall_young", lambda it: it["dataset"] == "weda_fall" and it["group"] == "young"),
                       ("weda_fall_older", lambda it: it["dataset"] == "weda_fall" and it["group"] == "older"),
                       ("umafall_wrist", lambda it: it["dataset"] == "umafall"),
                       ("sisfall", lambda it: it["dataset"] == "sisfall")):
        idx = [i for i, it in enumerate(items) if keep(it)]
        if not idx:
            continue
        r = evaluate([items[i] for i in idx], [item_scores[i] for i in idx], [thr[i] for i in idx])
        if name == "weda_fall_older":
            r = {k: v for k, v in r.items() if "older" in k}
        elif name == "sisfall":
            pass    # SisFall's own young and older subjects stay apart in the counts
        else:
            r = {k.replace("_young", ""): v for k, v in r.items() if "older" not in k}
        out[name] = r
    return out


def fit(tf, rng, train_items, val_items, epochs):
    """Threshold on the validation falls, then the model retrained on training + validation."""
    pos, neg = train_windows(train_items)
    m, mu, sd, _ = v2.train(tf, pos, neg, [], [], rng, epochs)
    val_falls = [it for it in val_items if it["kind"] == "fall"]
    p_val = np.array([v2.predict(m, [it["wins"][it["fall_candidate"]]], mu, sd)[0] if it["fall_candidate"] is not None
                      else 0.0 for it in val_falls])
    cand_val = np.array([int(it["fall_candidate"] is not None) for it in val_falls])
    rule_val = float(np.mean([it["rule_caught"] for it in val_falls])) if val_falls else 0.0
    thr = v3.choose_threshold(p_val, cand_val, rule_val)
    pos, neg = train_windows(train_items + val_items)
    m, mu, sd, tinfo = v2.train(tf, pos, neg, [], [], rng, epochs)
    return (lambda ws, m=m, mu=mu, sd=sd: v2.predict(m, ws, mu, sd)), thr, rule_val, tinfo


TRAINED_ON = {"A": ("sisfall", "umafall", "weda_fall"), "B": ("umafall", "weda_fall"), "C": ("weda_fall",)}
GENERALISATION = {"G_test_weda_fall": ("sisfall", "umafall"), "G_test_umafall": ("sisfall", "weda_fall"),
                  "G_test_sisfall": ("umafall", "weda_fall")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--experiments", default="B,C", help="any of A, B, C, G (A and G need SisFall prepared)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=EPOCHS)
    args = ap.parse_args()
    wanted = [x.strip().upper() for x in args.experiments.split(",") if x.strip()]
    args.out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    weda, weda_info = fd.load_weda()
    uma, uma_info = fd.load_umafall() if {"A", "B", "C", "G"} & set(wanted) else ([], None)
    sis, sis_info = fd.load_sisfall() if {"A", "G"} & set(wanted) else ([], None)
    items = [prepare(r) for r in weda + uma + sis]
    log(f"recordings: WEDA-FALL {len(weda)} (refused {weda_info}), UMAFall wrist {len(uma)} ({uma_info}), "
        f"SisFall {len(sis)}")

    import tensorflow as tf
    tf.keras.utils.set_random_seed(SEED)
    tf.config.experimental.enable_op_determinism()

    def folds_of(dataset):
        subj = sorted({it["subject"] for it in items if it["dataset"] == dataset and it["group"] == "young"})
        perm = [subj[i] for i in rng.permutation(len(subj))]
        return perm, [perm[i::FOLDS] for i in range(FOLDS)]
    weda_perm, weda_folds = folds_of("weda_fall")
    uma_perm, uma_folds = folds_of("umafall") if uma else ([], [[] for _ in range(FOLDS)])
    older = [it for it in items if it["dataset"] == "weda_fall" and it["group"] == "older"]
    sis_items = [it for it in items if it["dataset"] == "sisfall"]

    # The shipped v3 model, unchanged (its own normalisation and threshold), on every recording of every dataset.
    spec, infer, model_info = fd.weda_eval.load_shipped()
    mu_s, sd_s = np.array(spec["mean"], np.float32), np.array(spec["std"], np.float32)
    shipped_fn = lambda ws: np.array([infer((w - mu_s) / sd_s) for w in ws])  # noqa: E731
    results = {"reference_shipped_v3": {"threshold": SHIPPED["threshold"], "candidate_g": CANDIDATE_G,
                                        "trained_on": "BITS-2 and UCI HAR (never these datasets)",
                                        **per_dataset(items, scores(shipped_fn, items), SHIPPED["threshold"])}}
    log(f"shipped v3: {results['reference_shipped_v3']}")

    for exp in [e for e in ("A", "B", "C") if e in wanted]:
        if exp == "A" and not sis_items:
            continue
        trained_on = TRAINED_ON[exp]
        oof_items, oof_scores, oof_thr, older_by_fold, fold_info = [], [], [], [], []
        for k in range(FOLDS):
            test_subj = set(weda_folds[k]) | set(uma_folds[k])
            pick = lambda pred: [it for it in items if pred(it)]  # noqa: E731
            rest_w = [s for s in weda_perm if s not in test_subj]
            rest_u = [s for s in uma_perm if s not in test_subj] if "umafall" in trained_on else []
            val_subj = set(rest_w[:VALIDATION_SUBJECTS]) | set(rest_u[:VALIDATION_SUBJECTS])
            trn_subj = (set(rest_w) | set(rest_u)) - val_subj
            extra = sis_items if "sisfall" in trained_on else []
            fn, thr, rule_val, tinfo = fit(tf, rng, pick(lambda it: it["subject"] in trn_subj) + extra,
                                           pick(lambda it: it["subject"] in val_subj), args.epochs)
            test = pick(lambda it: it["subject"] in test_subj)
            oof_items += test; oof_scores += scores(fn, test); oof_thr += [thr] * len(test)
            older_by_fold.append(evaluate(older, scores(fn, older), thr))
            fold_info.append({"fold": k, "test_subjects": sorted(test_subj), "validation_subjects": sorted(val_subj),
                              "threshold": thr, "rule_validation_sensitivity": round(rule_val, 4), **tinfo})
            log(f"{exp} fold {k}: threshold {thr}, train windows {tinfo['train_windows']} ({tinfo['train_positive']} positive)")
        older_alarms = sum(f["false_alarms_older"] for f in older_by_fold)
        older_hours = sum(f["adl_hours_older"] for f in older_by_fold)
        results[f"experiment_{exp}"] = {
            "trained_on": list(trained_on), **per_dataset(oof_items, oof_scores, oof_thr),
            "weda_fall_older_every_fold": {
                "false_alarms_summed_over_folds": older_alarms, "adl_hours_summed_over_folds": round(older_hours, 3),
                "false_alarms_per_hour_older": round(older_alarms / older_hours, 4) if older_hours else None,
                "recordings_with_alarm_per_fold": [f["adl_recordings_older_with_alarm"] for f in older_by_fold],
                "recordings_per_fold": older_by_fold[0]["adl_recordings_older"]},
            "folds": fold_info}
        log(f"{exp}: {({k: v for k, v in results[f'experiment_{exp}'].items() if k != 'folds'})}")

    if "G" in wanted and sis_items and uma:
        for name, train_sets in GENERALISATION.items():
            test_set = ({"weda_fall", "umafall", "sisfall"} - set(train_sets)).pop()
            train_pool = [it for it in items if it["dataset"] in train_sets and it["group"] == "young"]
            val_subj = set()
            for ds in train_sets:
                subj = sorted({it["subject"] for it in train_pool if it["dataset"] == ds})
                val_subj |= {subj[i] for i in rng.permutation(len(subj))[:VALIDATION_SUBJECTS]}
            fn, thr, rule_val, tinfo = fit(tf, rng, [it for it in train_pool if it["subject"] not in val_subj],
                                           [it for it in train_pool if it["subject"] in val_subj], args.epochs)
            test = [it for it in items if it["dataset"] == test_set]
            results[name] = {"trained_on": list(train_sets), "tested_on": test_set, "threshold": thr,
                             **per_dataset(test, scores(fn, test), thr), **tinfo}
            log(f"{name}: {results[name]}")

    meta = {"seed": SEED, "folds": FOLDS, "epochs": args.epochs, "rate_hz": fd.RATE_HZ, "candidate_g": CANDIDATE_G,
            "weda_fall_commit": _weda_commit(), "weda_recordings": len(weda), "weda_refused": weda_info,
            "umafall": None if uma_info is None else {"recordings": len(uma), **uma_info},
            "sisfall": None if sis_info is None else {"recordings": len(sis), "readme_constants": sis_info.get("constants")},
            "shipped_model": model_info, "tensorflow": tf.__version__, "seconds": round(time.time() - T0, 1),
            "notice": "Contains information from WEDA-FALL, which is made available under the ODC Attribution License."}
    (args.out / "fall_experiments.json").write_text(json.dumps({"meta": meta, **results}, indent=2) + "\n")
    print("METRICS " + json.dumps({"meta": meta, **results}), flush=True)
    return 0


def _weda_commit():
    try:
        import subprocess
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=fd.data_dir() / "weda_fall", capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return None


if __name__ == "__main__":
    sys.exit(main())
