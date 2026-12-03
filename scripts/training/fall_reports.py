# IRA CARE: the evaluations behind the per-dataset reports (docs/evaluation/<dataset>_report.md).
#
# For each licence-cleared dataset D that is available (WEDA-FALL, UMAFall wrist, SisFall official):
#   1. within-dataset: 5-fold subject-wise cross-validation on D alone (mean and standard deviation across folds,
#      and the pooled confusion matrix);
#   2. cross-dataset: trained on the other available datasets (all their subjects), tested on all of D;
#   3. combined: trained on the other available datasets plus D's training subjects, tested on D's held-out
#      subjects (5 subject-wise folds over D).
#   WEDA-FALL's older participants (daily activities only) are never trained on and are scored by every model.
# With SisFall absent, (2) and (3) use what is available and are marked interim in the output.
#
# The model, preprocessing, windows and threshold rule are those of scripts/training/fall_experiments.py (fixed
# before any result was seen): the shipped architecture on the accelerometer at 50 Hz, the shipped candidate level,
# a threshold chosen on validation subjects inside the training subjects only. Per recording: a fall is caught when an
# alarm lies in its annotated interval (WEDA-FALL, 1 s either side) or anywhere in it (UMAFall, SisFall); a
# daily-activity recording is a false positive if it raises any alarm. AUC uses each recording's highest model score
# (0 when it has no candidate window). Detection latency is not measured: recordings are scored whole.
# Seed 20261202. Output: summary numbers only, never data.
#
#   IRACARE_DATA_DIR=/private/data python3 -I scripts/training/fall_reports.py --out <dir>
from __future__ import annotations

import argparse
import collections
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fall_datasets as fd
import fall_experiments as fe

SEED = 20261202
MANIFEST = Path(__file__).resolve().parents[2] / "docs/ai/fall/split_manifest_reports.json"
K = 5
NAMES = {"weda_fall": "WEDA-FALL", "umafall": "UMAFall", "sisfall": "SisFall"}
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:7.1f}s] {m}", flush=True)


def auc(pos, neg):
    """Probability that a fall recording scores above a daily-activity one (ties count half)."""
    if not len(pos) or not len(neg):
        return None
    p, n = np.asarray(pos)[:, None], np.asarray(neg)[None, :]
    return float(((p > n).sum() + 0.5 * (p == n).sum()) / (p.size * n.size))


def outcome(items, item_scores, thr):
    """Per-recording confusion, AUC and the per-activity breakdown at threshold thr (scalar or one per item)."""
    thr = np.broadcast_to(np.asarray(thr, dtype=float), (len(items),))
    tp = fn = fp = tn = 0
    pos, neg = [], []
    missed, falls_by, alarm_rec_by, adl_by, alarms_by = (collections.Counter() for _ in range(5))
    hours, alarms = 0.0, 0
    windows = {"fall_recordings_candidate_windows": 0, "adl_candidate_windows": 0}
    for it, s, t in zip(items, item_scores, thr):
        top = float(s.max()) if len(s) else 0.0
        hit = s >= t
        if it["kind"] == "fall":
            windows["fall_recordings_candidate_windows"] += len(s)
            pos.append(top)
            falls_by[it["activity"]] += 1
            lo, hi = it["fall_window"]
            if any(h and lo <= p < hi for h, p in zip(hit, it["peaks"])):
                tp += 1
            else:
                fn += 1
                missed[it["activity"]] += 1
        else:
            windows["adl_candidate_windows"] += len(s)
            neg.append(top)
            adl_by[it["activity"]] += 1
            hours += it["seconds"] / 3600
            alarms += int(hit.sum())
            alarms_by[it["activity"]] += int(hit.sum())
            if hit.any():
                fp += 1
                alarm_rec_by[it["activity"]] += 1
            else:
                tn += 1
    r = lambda x: None if x is None else round(float(x), 4)
    sens = tp / (tp + fn) if tp + fn else None
    spec = tn / (tn + fp) if tn + fp else None
    prec = tp / (tp + fp) if tp + fp else None
    f1 = 2 * prec * sens / (prec + sens) if prec and sens else (0.0 if (tp + fn) else None)
    return {"confusion": {"tp": tp, "fn": fn, "fp": fp, "tn": tn}, "sensitivity": r(sens), "specificity": r(spec),
            "precision": r(prec), "f1": r(f1), "auc": r(auc(pos, neg)), "subjects": len({it["subject"] for it in items}),
            "fall_recordings": tp + fn, "adl_recordings": fp + tn, **windows,
            "adl_hours": round(hours, 3), "false_alarms": alarms, "false_alarms_per_hour": r(alarms / hours) if hours else None,
            "falls_missed_by_activity": {a: f"{missed[a]}/{falls_by[a]}" for a in sorted(falls_by) if missed[a]},
            "adl_recordings_with_alarm_by_activity": {a: f"{alarm_rec_by[a]}/{adl_by[a]}" for a in sorted(adl_by) if alarm_rec_by[a]},
            "alarms_by_activity": {a: alarms_by[a] for a in sorted(alarms_by) if alarms_by[a]}}


def spread(folds, keys=("sensitivity", "specificity", "precision", "f1", "auc")):
    out = {}
    for k in keys:
        v = [f[k] for f in folds if f.get(k) is not None]
        out[k] = {"mean": round(float(np.mean(v)), 4), "sd": round(float(np.std(v, ddof=1)), 4) if len(v) > 1 else None,
                  "folds": v} if v else None
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=fe.MAX_EPOCHS,
                    help="the epoch budget; training stops earlier when the validation loss stops improving")
    ap.add_argument("--patience", type=int, default=fe.PATIENCE)
    ap.add_argument("--manifest", type=Path, default=MANIFEST, help="the participant split manifest (fall_repro.py)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(args.manifest.read_text())
    if fe.repro.manifest_digest(manifest) != manifest["sha256"] or manifest["folds"] != K or manifest["base_seed"] != SEED:
        raise SystemExit(f"{args.manifest} does not match this script's K/SEED or its own digest")
    rng = None   # every fit draws from its own seeded generators (fall_repro); nothing is shared between fits

    recs, info = [], {}
    for name, loader in (("weda_fall", fd.load_weda), ("umafall", fd.load_umafall), ("sisfall", fd.load_sisfall)):
        try:
            got, inf = loader()
        except SystemExit as e:          # SisFall not prepared: its absence is reported, never guessed around
            got, inf = [], {"absent": str(e)}
        recs += got
        info[name] = {"recordings": len(got), **{k: v for k, v in inf.items() if k != "constants"}}
    items = [fe.prepare(r) for r in recs]
    present = [d for d in NAMES if any(it["dataset"] == d for it in items)]
    log(f"present: {present}; {info}")

    import tensorflow as tf
    tf.config.experimental.enable_op_determinism()
    spec, infer, shipped_info = fd.weda_eval.load_shipped()
    mu_s, sd_s = np.array(spec["mean"], np.float32), np.array(spec["std"], np.float32)
    shipped_fn = lambda ws: np.array([infer((w - mu_s) / sd_s) for w in ws])

    def subj(ds):
        """D's subjects in the manifest's order, after checking the loaded subjects are the manifest's. WEDA-FALL: the
        young participants only (the older ones are a separate evaluation group, never trained on)."""
        s = {it["subject"] for it in items if it["dataset"] == ds and (ds != "weda_fall" or it["group"] == "young")}
        return fe.repro.check_subjects(manifest, ds, s)

    def val_split(subjects):
        return set(subjects[:2]), [s for s in subjects[2:]]

    older = [it for it in items if it["dataset"] == "weda_fall" and it["group"] == "older"]
    results = {"meta": {"seed": SEED, "folds": K, "epoch_budget": args.epochs, "patience": args.patience, "rate_hz": fd.RATE_HZ,
                        "candidate_g": fe.CANDIDATE_G, "window_s": fe.WIN / fd.RATE_HZ, "datasets": info,
                        "sisfall_present": "sisfall" in present,
                        "seeding": "independent per dataset, setting, fold and stage (fall_repro.seed_for)",
                        "split_manifest": {"path": str(args.manifest.relative_to(fe.ROOT)), "sha256": manifest["sha256"]},
                        "shipped_model_file": fe.repro.file_digest(fe.ROOT / "watch/app/src/main/assets/fall_model.tflite"),
                        "shipped_model": shipped_info}}
    for d in present:
        dsub = subj(d)
        test_pool = lambda S: [it for it in items if it["subject"] in S and not (it["dataset"] == "weda_fall" and it["group"] == "older")]
        others = [o for o in present if o != d]
        rep = {"name": NAMES[d], "subjects": len(dsub)}
        # 1. within-dataset, 5-fold
        folds, pooled_items, pooled_scores, pooled_thr, older_folds, finfo = [], [], [], [], [], []
        for k in range(K):
            test_s = set(dsub[k::K])
            rest = [s for s in dsub if s not in test_s]
            val_s, trn_s = val_split(rest)
            fn, thr, rule_val, tinfo = fe.fit(tf, rng, [it for it in items if it["subject"] in trn_s],
                                              [it for it in items if it["subject"] in val_s], args.epochs,
                                              seed_keys=(d, "within", "fold", k), max_epochs=args.epochs,
                                              patience=args.patience, shipped_fn=shipped_fn)
            test = test_pool(test_s)
            sc = fe.scores(fn, test)
            folds.append(outcome(test, sc, thr))
            pooled_items += test; pooled_scores += sc; pooled_thr += [thr] * len(test)
            if d == "weda_fall":
                older_folds.append(outcome(older, fe.scores(fn, older), thr))
            finfo.append({"fold": k, "test_subjects": len(test_s), "threshold": thr, **tinfo})
            log(f"{d} within fold {k}: thr {thr}")
        rep["within"] = {"per_fold_mean_sd": spread(folds), "pooled": outcome(pooled_items, pooled_scores, pooled_thr),
                         "folds": finfo}
        if older_folds:
            rep["within"]["older_participants"] = {"false_alarms": sum(f["false_alarms"] for f in older_folds),
                                                   "adl_hours_summed": round(sum(f["adl_hours"] for f in older_folds), 3),
                                                   "per_fold_false_alarms_per_hour": [f["false_alarms_per_hour"] for f in older_folds]}
        # 2. cross-dataset: the other available datasets -> all of D
        if others:
            pool = [it for it in items if it["dataset"] in others and not (it["dataset"] == "weda_fall" and it["group"] == "older")]
            val_s = set()
            for o in others:
                val_s |= set(subj(o)[:2])
            fn, thr, rule_val, tinfo = fe.fit(tf, rng, [it for it in pool if it["subject"] not in val_s],
                                              [it for it in pool if it["subject"] in val_s], args.epochs,
                                              seed_keys=(d, "cross"), max_epochs=args.epochs,
                                              patience=args.patience, shipped_fn=shipped_fn)
            test = test_pool(set(dsub))
            rep["cross"] = {"trained_on": [NAMES[o] for o in others], "threshold": thr, **tinfo,
                            "interim_without_sisfall": "sisfall" not in present,
                            "result": outcome(test, fe.scores(fn, test), thr)}
            if d == "weda_fall":
                rep["cross"]["older_participants"] = outcome(older, fe.scores(fn, older), thr)
            log(f"{d} cross: thr {thr}")
        # 3. combined: others + D's training subjects -> D's held-out subjects, 5 folds
        if others:
            pool_o = [it for it in items if it["dataset"] in others and not (it["dataset"] == "weda_fall" and it["group"] == "older")]
            folds, pooled_items, pooled_scores, pooled_thr, older_folds, finfo = [], [], [], [], [], []
            for k in range(K):
                test_s = set(dsub[k::K])
                rest = [s for s in dsub if s not in test_s]
                val_s, trn_s = val_split(rest)
                fn, thr, rule_val, tinfo = fe.fit(tf, rng, [it for it in items if it["subject"] in trn_s] + pool_o,
                                                  [it for it in items if it["subject"] in val_s], args.epochs,
                                                  seed_keys=(d, "combined", "fold", k), max_epochs=args.epochs,
                                                  patience=args.patience, shipped_fn=shipped_fn)
                test = test_pool(test_s)
                sc = fe.scores(fn, test)
                folds.append(outcome(test, sc, thr))
                pooled_items += test; pooled_scores += sc; pooled_thr += [thr] * len(test)
                if d == "weda_fall":
                    older_folds.append(outcome(older, fe.scores(fn, older), thr))
                finfo.append({"fold": k, "test_subjects": len(test_s), "threshold": thr, **tinfo})
                log(f"{d} combined fold {k}: thr {thr}")
            rep["combined"] = {"trained_on": [NAMES[o] for o in others] + [NAMES[d] + " training subjects"],
                               "interim_without_sisfall": "sisfall" not in present,
                               "per_fold_mean_sd": spread(folds), "pooled": outcome(pooled_items, pooled_scores, pooled_thr),
                               "folds": finfo}
            if older_folds:
                rep["combined"]["older_participants"] = {"false_alarms": sum(f["false_alarms"] for f in older_folds),
                                                         "adl_hours_summed": round(sum(f["adl_hours"] for f in older_folds), 3)}
        results[d] = rep
    results["meta"]["seconds"] = round(time.time() - T0, 1)
    results["meta"]["notice"] = "Contains information from WEDA-FALL, which is made available under the ODC Attribution License."
    (args.out / "fall_reports.json").write_text(json.dumps(results, indent=2) + "\n")
    print("METRICS " + json.dumps(results), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
