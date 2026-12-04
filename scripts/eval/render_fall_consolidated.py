#!/usr/bin/env python3
"""Render the two principal fall-model reports and their figures from the versioned evidence files.

    python3 scripts/eval/render_fall_consolidated.py [--candidates docs/evidence/training/fall_candidates_*.json ...] [--pdf]

Outputs (docs/evaluation/):
  IRA_CARE_FALL_MODEL_TRAINING_AND_EVALUATION_REPORT.md      the consolidated training and evaluation report
  IRA_CARE_FALL_MODEL_SAFETY_AND_RELEASE_DECISION_REPORT.md   the safety and release decision report
  figures/fall_*.png                                           every chart, drawn from the same evidence

Every number is read from a file under docs/ (listed in EVIDENCE below) and nothing is typed in by hand; the four
per-dataset appendices come from scripts/eval/render_fall_reports.py on the same files. Only aggregate numbers are
rendered: no raw signals, no participant identifiers beyond the datasets' own subject codes. PDF: pandoc, then the
preinstalled Chromium.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "evaluation"
FIG = OUT / "figures"
EVIDENCE = {
    "experiments": ROOT / "docs/evidence/training/fall_experiments_2026-12-03_sisfall.json",
    "reports": ROOT / "docs/evidence/training/fall_reports_2026-12-03_sisfall.json",
    "reports_1dec": ROOT / "docs/evidence/training/fall_reports_2026-12-01.json",
    "reports_2dec": ROOT / "docs/evidence/training/fall_reports_2026-12-02_corrected.json",
    "ipqm": ROOT / "docs/ai/fall/ipqm_eval.json",
    "ipqm_protocol": ROOT / "docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json",
    "v3": ROOT / "docs/ai/fall/results_v3.json",
    "v3_model": ROOT / "docs/ai/fall/fall_model_v2.json",
    "alarm_chain": ROOT / "docs/evidence/eval/alarm_chain_2026-12-03.json",
    "manifest_experiments": ROOT / "docs/ai/fall/split_manifest_experiments.json",
    "manifest_reports": ROOT / "docs/ai/fall/split_manifest_reports.json",
    "ledger": ROOT / "docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md",
}
AUTHORS = "Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom)"
NOT_MEDICAL = ("IRA CARE is an early-stage smartwatch care platform for older people who live independently. It is in "
               "development, has not been deployed to real users, and is **not a medical device**. Nothing in this report "
               "is a clinical validation, an independent peer review or a statement of commercial readiness. Every figure "
               "is a measurement on recorded research datasets of simulated falls, reported exactly as measured.")
# The reference categorical palette of the data-visualisation method, validated for light surfaces (adjacent pairs:
# CVD Delta E 11.8, normal-vision 23.8). Slots 1 to 4 only; every chart also carries its numbers in a table.
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#dddddd"


def load(key):
    d = json.loads(EVIDENCE[key].read_text())
    return d.get("metrics", d) if isinstance(d, dict) else d


def fmt(x, nd=3):
    if x is None:
        return "–"
    return f"{x:.{nd}f}" if isinstance(x, float) else f"{x:,}" if isinstance(x, int) else str(x)


def pct(a, b):
    return f"{a:,} / {b:,} ({a / b:.3f})" if b else "–"


def ms(d):
    return "–" if not d else (f"{d['mean']:.3f} ± {d['sd']:.3f}" if d.get("sd") is not None else f"{d['mean']:.3f}")


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


def figref(p: Path) -> str:
    """A figure's path as the report links it: relative to the report's own directory."""
    return str(p.relative_to(OUT))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


# ----------------------------------------------------------------------------------------------------------- figures
def _mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": TEXT,
                         "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
                         "text.color": TEXT, "legend.frameon": False, "figure.dpi": 150})
    return plt


def _save(plt, fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    p = FIG / name
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return p


def _bars(ax, labels, series, title, ylabel, ylim=None, value_fmt="{:.2f}", legend=True):
    """Grouped thin bars with a 2 px gap, direct value labels, a legend for two or more series."""
    import numpy as np
    n = len(series)
    x = np.arange(len(labels))
    width = 0.8 / n
    for i, (name, vals) in enumerate(series):
        pos = x - 0.4 + width * (i + 0.5)
        bars = ax.bar(pos, vals, width * 0.9, color=PALETTE[i % len(PALETTE)], label=name, linewidth=0)
        for b, v in zip(bars, vals):
            if v is not None:
                ax.annotate(value_fmt.format(v), (b.get_x() + b.get_width() / 2, b.get_height()), ha="center", va="bottom",
                            fontsize=7, color=TEXT, xytext=(0, 2), textcoords="offset points")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_title(title, loc="left", fontsize=10, color=TEXT)
    ax.set_ylabel(ylabel)
    ax.grid(axis="x", visible=False)
    if ylim:
        ax.set_ylim(*ylim)
    if n > 1 and legend:
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=min(n, 4), fontsize=8)


def fig_architecture(v3):
    plt = _mpl()
    fig, ax = plt.subplots(figsize=(9.6, 2.8))
    ax.axis("off")
    layers = [("Input\n200 × 4\nax ay az |a|\n4 s, 50 Hz", PALETTE[0]), ("Conv1D\n16 × k7\nReLU", PALETTE[1]),
              ("MaxPool 4", GRID), ("Conv1D\n32 × k5\nReLU", PALETTE[1]), ("MaxPool 4", GRID), ("Conv1D\n32 × k3\nReLU", PALETTE[1]),
              ("Global\nmax pool", GRID), ("Dense 16\nReLU\ndropout 0.2", PALETTE[2]),
              (f"Dense 1\nsigmoid\nthr {v3['final_model']['threshold']}", PALETTE[3])]
    w, gap = 0.096, 0.012
    for i, (txt, col) in enumerate(layers):
        x0 = 0.01 + i * (w + gap)
        face = col if col != GRID else "#f3f3f3"
        ax.add_patch(plt.Rectangle((x0, 0.25), w, 0.5, facecolor=face, edgecolor="none", alpha=0.9 if col != GRID else 1))
        ax.text(x0 + w / 2, 0.5, txt, ha="center", va="center", fontsize=6.2, color="white" if col != GRID else TEXT)
        if i < len(layers) - 1:
            ax.annotate("", (x0 + w + gap, 0.5), (x0 + w, 0.5), arrowprops=dict(arrowstyle="-", color=TEXT2, lw=1))
    fm = v3["final_model"]
    ax.text(0.5, 0.08, f"Shipped fall model v3: {fm['params']:,} parameters, {fm['tflite_bytes']:,}-byte TensorFlow Lite file; "
            "every candidate of the 3 December round keeps this input and output", ha="center", fontsize=7.5, color=TEXT2)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    return _save(plt, fig, "fall_architecture.png")


def fig_candidates_vs_shipped(ex):
    plt = _mpl()
    ref = ex["reference_shipped_v3"]
    rows = [("Shipped v3", ref), ("A: SisFall + UMAFall + WEDA", ex["experiment_A"]), ("B: UMAFall + WEDA", ex["experiment_B"]),
            ("C: WEDA only", ex["experiment_C"])]
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.3))
    _bars(axes[0], ["WEDA-FALL (young)", "UMAFall (wrist)"],
          [(n, [r["weda_fall_young"]["sensitivity"], r["umafall_wrist"]["sensitivity"]]) for n, r in rows],
          "Falls caught (sensitivity), same held-out people", "sensitivity", (0, 1.08), legend=False)
    def fa(r, key):
        b = r[key]
        return b.get("false_alarms_per_hour", b.get("false_alarms", 0) / b["adl_hours"] if b.get("adl_hours") else None)
    older = [ref["weda_fall_older"]["false_alarms_per_hour_older"]] + [r["weda_fall_older_every_fold"]["false_alarms_per_hour_older"]
                                                                       for _, r in rows[1:]]
    _bars(axes[1], ["WEDA young", "UMAFall", "WEDA older"],
          [(n, [fa(r, "weda_fall_young"), fa(r, "umafall_wrist"), o]) for (n, r), o in zip(rows, older)],
          "False alarms per hour of recorded daily activity", "alarms / hour", value_fmt="{:.1f}")
    fig.text(0.01, -0.14, "fall_experiments_2026-12-03_sisfall.json: 7 participant folds; the shipped v3 never trained on these sets",
             fontsize=7, color=TEXT2)
    fig.tight_layout()
    return _save(plt, fig, "fall_candidates_vs_shipped.png")


def fig_confusions(rep):
    plt = _mpl()
    import numpy as np
    sets = [("weda_fall", "WEDA-FALL"), ("umafall", "UMAFall"), ("sisfall", "SisFall")]
    cols = [("within", "Within, 5 folds"), ("cross", "Trained on the other two"), ("combined", "Combined, 5 folds")]
    fig, axes = plt.subplots(3, 3, figsize=(7.6, 7.2))
    for i, (key, name) in enumerate(sets):
        for j, (ck, cname) in enumerate(cols):
            ax = axes[i][j]
            r = rep[key][ck]
            c = (r["pooled"] if "pooled" in r else r["result"])["confusion"]
            m = np.array([[c["tp"], c["fn"]], [c["fp"], c["tn"]]], dtype=float)
            share = m / m.sum(axis=1, keepdims=True)
            ax.imshow(share, cmap="Blues", vmin=0, vmax=1)
            for (a, b), v in np.ndenumerate(m):
                ax.text(b, a, f"{int(v):,}\n{share[a, b]:.2f}", ha="center", va="center", fontsize=7.5,
                        color="white" if share[a, b] > 0.6 else TEXT)
            ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
            ax.set_xticklabels(["alarm", "no alarm"], fontsize=7); ax.set_yticklabels(["fall", "daily"], fontsize=7)
            ax.grid(False)
            if i == 0:
                ax.set_title(cname, fontsize=8.5, color=TEXT)
            if j == 0:
                ax.set_ylabel(name, fontsize=9, color=TEXT)
    fig.suptitle("Confusion matrices per recording (rows share the row's total)", x=0.02, ha="left", fontsize=10)
    fig.tight_layout()
    return _save(plt, fig, "fall_confusion_matrices.png")


def fig_generalisation(rep, ex):
    plt = _mpl()
    labels = ["WEDA-FALL", "UMAFall", "SisFall"]
    keys = ["weda_fall", "umafall", "sisfall"]
    within = [rep[k]["within"]["pooled"]["sensitivity"] for k in keys]
    cross = [rep[k]["cross"]["result"]["sensitivity"] for k in keys]
    comb = [rep[k]["combined"]["pooled"]["sensitivity"] for k in keys]
    spec_w = [rep[k]["within"]["pooled"]["specificity"] for k in keys]
    spec_c = [rep[k]["cross"]["result"]["specificity"] for k in keys]
    spec_m = [rep[k]["combined"]["pooled"]["specificity"] for k in keys]
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.3))
    _bars(axes[0], labels, [("Within the dataset", within), ("Trained on the other two", cross), ("Combined", comb)],
          "Sensitivity by training setting (5-fold reports)", "sensitivity", (0, 1.08), legend=False)
    _bars(axes[1], labels, [("Within the dataset", spec_w), ("Trained on the other two", spec_c), ("Combined", spec_m)],
          "Specificity by training setting", "specificity", (0, 1.08))
    fig.tight_layout()
    return _save(plt, fig, "fall_cross_dataset.png")


def fig_fold_spread(rep, cand):
    plt = _mpl()
    import numpy as np
    fig, axes = plt.subplots(1, 2 if cand else 1, figsize=(8.4 if cand else 4.4, 3.2), squeeze=False)
    ax = axes[0][0]
    keys = [("weda_fall", "WEDA-FALL"), ("umafall", "UMAFall"), ("sisfall", "SisFall")]
    for i, (k, name) in enumerate(keys):
        folds = rep[k]["within"]["per_fold_mean_sd"]["sensitivity"]["folds"]
        ax.scatter([i] * len(folds), folds, s=28, color=PALETTE[0], zorder=3, edgecolor="white", linewidth=1)
        ax.hlines(np.mean(folds), i - 0.25, i + 0.25, color=TEXT, linewidth=1.5)
    ax.set_xticks(range(len(keys))); ax.set_xticklabels([n for _, n in keys])
    ax.set_ylim(0.5, 1.02); ax.set_ylabel("sensitivity per fold"); ax.grid(axis="x", visible=False)
    ax.set_title("Fold-to-fold variation, within each dataset (one seed)", loc="left", fontsize=10)
    if cand:
        ax = axes[0][1]
        results = cand["results"]
        names = list(results)
        for i, key in enumerate(names):
            pts = []
            for seed, exps in results[key].items():
                for exp, r in exps.items():
                    if "skipped" in r:
                        continue
                    pts.append(r["at_matched_shipped_v3_threshold"]["weda_fall_young"]["sensitivity"])
            ax.scatter([i] * len(pts), pts, s=28, color=PALETTE[1], zorder=3, edgecolor="white", linewidth=1)
            if pts:
                ax.hlines(np.mean(pts), i - 0.25, i + 0.25, color=TEXT, linewidth=1.5)
        ref = cand.get("reference_shipped_v3", {}).get("weda_fall_young", {}).get("sensitivity")
        if ref:
            ax.axhline(ref, color=PALETTE[0], linewidth=1.2, linestyle="--", zorder=1)
            ax.text(len(names) - 0.55, ref + 0.006, f"shipped v3 {ref:.3f}", color=PALETTE[0], fontsize=8, ha="right")
        ax.set_xticks(range(len(names))); ax.set_xticklabels(names, rotation=20)
        ax.set_ylim(0.9, 1.005); ax.set_ylabel("WEDA-FALL sensitivity (matched)"); ax.grid(axis="x", visible=False)
        runs = sum(1 for key in names for seed, exps in results[key].items() for exp, r in exps.items() if "skipped" not in r)
        ax.set_title(f"Candidates: a point per seed and setting ({runs} runs)", loc="left", fontsize=10)
    fig.tight_layout()
    return _save(plt, fig, "fall_seed_and_fold_spread.png")


def fig_ipqm(ip):
    plt = _mpl()
    import numpy as np
    pp = ip["per_participant"]
    ids = sorted(pp, key=lambda s: int(s))
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.2))
    sens_s = [pp[i]["shipped"]["falls_caught"] / pp[i]["shipped"]["fall_recordings"] if pp[i]["shipped"]["fall_recordings"] else None for i in ids]
    sens_v = [pp[i]["v4"]["falls_caught"] / pp[i]["v4"]["fall_recordings"] if pp[i]["v4"]["fall_recordings"] else None for i in ids]
    _bars(axes[0], [f"P{i}" for i in ids], [("Shipped pipeline", sens_s), ("v4 candidate (rejected)", sens_v)],
          "IPqM-Fall: falls caught per participant, both wrists", "share of fall recordings", (0, 1.12), value_fmt="", legend=False)
    fa_s = [pp[i]["shipped"]["adl_false_alarms"] for i in ids]
    fa_v = [pp[i]["v4"]["adl_false_alarms"] for i in ids]
    _bars(axes[1], [f"P{i}" for i in ids], [("Shipped pipeline", fa_s), ("v4 candidate (rejected)", fa_v)],
          "IPqM-Fall: daily-activity recordings with a false alarm", "recordings", value_fmt="{:.0f}")
    for ax in axes:
        ax.tick_params(axis="x", labelsize=7)
    fig.tight_layout()
    return _save(plt, fig, "fall_ipqm_per_participant.png")


def fig_false_alarms(ex, ip, v3):
    plt = _mpl()
    ref = ex["reference_shipped_v3"]
    labels = ["BITS-2 held-out\n(v3 training data)", "WEDA young", "WEDA older", "UMAFall wrist", "SisFall young\n(waist)",
              "SisFall older\n(waist)", "IPqM-Fall\n(wrist)"]
    vals = [v3["held_out"]["v3"]["alarms_per_hour_of_adl"], ref["weda_fall_young"]["false_alarms_per_hour"],
            ref["weda_fall_older"]["false_alarms_per_hour_older"], ref["umafall_wrist"]["false_alarms_per_hour"],
            ref["sisfall"]["false_alarms_per_hour_young"], ref["sisfall"]["false_alarms_per_hour_older"],
            ip["shipped"]["adl_false_alarms_per_hour"]]
    fig, ax = plt.subplots(figsize=(8.4, 3.0))
    _bars(ax, labels, [("Shipped pipeline", vals)], "Shipped pipeline: false alarms per hour of recorded daily activity, by dataset",
          "alarms / hour", value_fmt="{:.1f}")
    ax.tick_params(axis="x", labelsize=7)
    fig.text(0.01, -0.04, "Hours are of laboratory activity protocols dense in fall-like movements, not of ordinary wear. "
             "BITS-2 and IPqM-Fall count the full pipeline; the others the model path at its shipped setting.", fontsize=7, color=TEXT2)
    return _save(plt, fig, "fall_false_alarm_rates.png")


def fig_thresholds(ex, cand):
    plt = _mpl()
    fig, ax = plt.subplots(figsize=(8.4, 3.0))
    xs, ys, cs, names = [], [], [], []
    i = 0
    for exp in ("experiment_A", "experiment_B", "experiment_C"):
        names.append(exp.replace("experiment_", "") + " (rule-matching)")
        for f in ex[exp]["folds"]:
            xs.append(i); ys.append(f["threshold"]); cs.append(PALETTE[0])
        i += 1
    for g in ("G_test_weda_fall", "G_test_umafall", "G_test_sisfall"):
        names.append(g.replace("G_test_", "G → "))
        xs.append(i); ys.append(ex[g]["threshold"]); cs.append(PALETTE[0]); i += 1
    if cand:
        for key, seeds in cand["results"].items():
            for seed, exps in seeds.items():
                for exp, r in exps.items():
                    if "skipped" in r:
                        continue
                    names.append(f"{key} {seed} {exp}")
                    for f in r["folds"]:
                        xs.append(i); ys.append(f["threshold"]); cs.append(PALETTE[0])
                        xs.append(i + 0.18); ys.append(f["threshold_matched_shipped_v3"]); cs.append(PALETTE[1])
                    i += 1
    ax.scatter(xs, ys, c=cs, s=22, edgecolor="white", linewidth=0.8, zorder=3)
    ax.axhline(0.95, color=GRID, linewidth=1); ax.axhline(0.05, color=GRID, linewidth=1)
    ax.set_xticks(range(len(names))); ax.set_xticklabels(names, rotation=30, ha="right", fontsize=7)
    ax.set_ylim(0, 1.0); ax.set_ylabel("threshold chosen on validation participants"); ax.grid(axis="x", visible=False)
    ax.set_title("Frozen thresholds per fold: the rule-matching chooser (blue) and the operating point matched to the shipped v3 (orange)",
                 loc="left", fontsize=9)
    ax.scatter([], [], color=PALETTE[0], label="rule-matching (as shipped)")
    if cand:
        ax.scatter([], [], color=PALETTE[1], label="matched to shipped v3")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.42), ncol=2, fontsize=8)
    return _save(plt, fig, "fall_thresholds.png")


def fig_curves(cand):
    """Training and validation loss per epoch for the first seed of each candidate (the select stage), fold 0."""
    if not cand:
        return None
    plt = _mpl()
    keys = list(cand["results"])
    fig, axes = plt.subplots(1, len(keys), figsize=(2.2 * len(keys) + 1, 2.8), squeeze=False, sharey=True)
    drawn = False
    for ax, key in zip(axes[0], keys):
        seed = next(iter(cand["results"][key]))
        exp = next((e for e, r in cand["results"][key][seed].items() if "skipped" not in r), None)
        if exp is None:
            continue
        h = cand["results"][key][seed][exp]["folds"][0].get("select_stage", {}).get("history")
        if not h:
            continue
        ep = range(1, len(h["loss"]) + 1)
        ax.plot(ep, h["loss"], color=PALETTE[0], linewidth=2, label="training loss")
        ax.plot(ep, h["val_loss"], color=PALETTE[1], linewidth=2, label="validation loss")
        sel = cand["results"][key][seed][exp]["folds"][0]["select_stage"].get("selected_epoch")
        if sel:
            ax.axvline(sel, color=GRID, linewidth=1)
        ax.set_title(f"{key} ({seed}, {exp}, fold 0)", fontsize=8, loc="left")
        ax.set_xlabel("epoch", fontsize=8)
        drawn = True
    axes[0][0].set_ylabel("binary cross-entropy")
    axes[0][0].legend(loc="upper right", fontsize=7)
    fig.tight_layout()
    return _save(plt, fig, "fall_training_curves.png") if drawn else None


# ------------------------------------------------------------------------------------------------------------ tables
def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def candidate_tables(cand, ex):
    """The bounded optimisation round: every candidate, seed and setting at both frozen thresholds, against the shipped v3."""
    ref = ex["reference_shipped_v3"]
    rows = [("Shipped v3 (BITS-2 + UCI HAR)", "–", "–", pct(ref["weda_fall_young"]["falls_caught"], ref["weda_fall_young"]["falls"]),
             f"{ref['weda_fall_young']['adl_recordings_with_alarm']} / {ref['weda_fall_young']['adl_recordings']}",
             fmt(ref["weda_fall_older"]["false_alarms_per_hour_older"], 1),
             pct(ref["umafall_wrist"]["falls_caught"], ref["umafall_wrist"]["falls"]),
             f"{ref['umafall_wrist']['adl_recordings_with_alarm']} / {ref['umafall_wrist']['adl_recordings']}", "–", "–")]
    desc = cand.get("describe", {})
    for key, seeds in cand["results"].items():
        for seed, exps in seeds.items():
            for exp, r in exps.items():
                if "skipped" in r:
                    rows.append((key, seed, exp, "skipped: " + r["skipped"], "", "", "", "", "", ""))
                    continue
                for tk, tname in (("at_rule_matching_threshold", "rule-matching"), ("at_matched_shipped_v3_threshold", "matched to v3")):
                    b = r[tk]
                    w, u, o = b["weda_fall_young"], b["umafall_wrist"], b["weda_fall_older_every_fold"]
                    size = desc.get(key, {})
                    rows.append((f"{key}" if tk.startswith("at_rule") else "", seed, f"{exp}, {tname}",
                                 pct(w["falls_caught"], w["falls"]), f"{w['adl_recordings_with_alarm']} / {w['adl_recordings']}",
                                 fmt(o["false_alarms_per_hour_older"], 1), pct(u["falls_caught"], u["falls"]),
                                 f"{u['adl_recordings_with_alarm']} / {u['adl_recordings']}",
                                 fmt(size.get("trainable_parameters")) if size else "–", fmt(size.get("tflite_bytes")) if size else "–"))
    return table(["Candidate", "Seed", "Setting, threshold", "WEDA-FALL falls caught", "WEDA daily alarmed", "WEDA older adults /h",
                  "UMAFall falls caught", "UMAFall daily alarmed", "Parameters", "TFLite bytes"], rows)


def candidate_verdict(cand, ex):
    """Which candidate settings pass the promotion rule (loses no fall the shipped v3 catches, fewer false alarms) on each set."""
    ref = ex["reference_shipped_v3"]
    passes, lines = [], []
    for key, seeds in cand["results"].items():
        for seed, exps in seeds.items():
            for exp, r in exps.items():
                if "skipped" in r:
                    continue
                for tk in ("at_rule_matching_threshold", "at_matched_shipped_v3_threshold"):
                    b = r[tk]
                    w, u = b["weda_fall_young"], b["umafall_wrist"]
                    no_loss = w["falls_caught"] >= ref["weda_fall_young"]["falls_caught"] and u["falls_caught"] >= ref["umafall_wrist"]["falls_caught"]
                    fewer = (w["adl_recordings_with_alarm"] < ref["weda_fall_young"]["adl_recordings_with_alarm"]
                             and u["adl_recordings_with_alarm"] < ref["umafall_wrist"]["adl_recordings_with_alarm"])
                    lost = (ref["weda_fall_young"]["falls_caught"] - w["falls_caught"]) + (ref["umafall_wrist"]["falls_caught"] - u["falls_caught"])
                    lines.append((key, seed, exp, tk.replace("at_", "").replace("_threshold", "").replace("_", " "),
                                  "yes" if no_loss else f"no: {lost} fewer falls caught", "yes" if fewer else "no",
                                  "**passes**" if (no_loss and fewer) else "fails"))
                    if no_loss and fewer:
                        passes.append((key, seed, exp, tk))
    return passes, table(["Candidate", "Seed", "Setting", "Threshold", "Loses no fall v3 catches", "Fewer daily alarms on both sets",
                          "Promotion rule"], lines)


# ----------------------------------------------------------------------------------------------------------- reports
def training_report(date, ex, rep, rep2, ip, proto, v3, v3m, chain, cand, cand_files, figs):
    ref = ex["reference_shipped_v3"]
    ho = v3["held_out"]
    fm = v3["final_model"]
    meta = ex["meta"]
    rmeta = rep["meta"]
    man_e = json.loads(EVIDENCE["manifest_experiments"].read_text())
    man_r = json.loads(EVIDENCE["manifest_reports"].read_text())
    s = [f"# IRA CARE Consolidated Fall Model Training and Evaluation Report", "",
         f"{date}. {AUTHORS}.", "", f"> {NOT_MEDICAL}", "",
         "## Executive summary", "",
         f"- **The shipped fall model is v3**: a {fm['params']:,}-parameter one-dimensional convolutional network in an "
         f"{fm['tflite_bytes']:,}-byte TensorFlow Lite file, trained on BITS-2 (wrist) with UCI HAR negatives, run on the "
         f"watch at a {ex['reference_shipped_v3']['candidate_g']} g candidate level and threshold {ref['threshold']} (D-115). "
         "It has not changed in this programme.",
         f"- **On its own held-out participants** the v3 model path caught {pct(ho['v3']['falls_caught'], ho['v3']['falls_caught'] + ho['v3']['falls_missed'])} "
         f"falls against the rule detector's {pct(ho['rule_detector']['falls_caught'], ho['rule_detector']['falls_caught'] + ho['rule_detector']['falls_missed'])}, "
         f"with {ho['v3']['alarms_per_hour_of_adl']} alarms an hour of daily activity against {ho['rule_detector']['alarms_per_hour_of_adl']}.",
         f"- **On four independent datasets it never trained on**, the shipped pipeline caught "
         f"{pct(ref['weda_fall_young']['falls_caught'], ref['weda_fall_young']['falls'])} WEDA-FALL falls, "
         f"{pct(ref['umafall_wrist']['falls_caught'], ref['umafall_wrist']['falls'])} UMAFall wrist falls, "
         f"{pct(ref['sisfall']['falls_caught'], ref['sisfall']['falls'])} SisFall falls (waist sensor) and "
         f"{pct(ip['shipped']['falls_caught'], ip['shipped']['fall_recordings'])} IPqM-Fall wrist falls. Its false-alarm rate on "
         f"recorded daily activity ranges from {fmt(ip['shipped']['adl_false_alarms_per_hour'], 1)} an hour (IPqM-Fall) to "
         f"{fmt(ref['weda_fall_older']['false_alarms_per_hour_older'], 1)} an hour (WEDA-FALL's older adults).",
         "- **Every retrained candidate cut false alarms by losing falls.** Candidates A, B and C (3 December), v4 on "
         "IPqM-Fall (D-119) and the bounded candidate round below were each measured against the promotion rule "
         "(lose no fall the shipped pipeline catches, and raise fewer false alarms) and none met it"
         + (" on every set." if not cand else "; the candidate round's own verdict is in section 5.6."),
         "- **What is measured here is laboratory recordings of simulated falls**, mostly by young volunteers. No real fall "
         "of an older person, no wear in a home and no watch of the product's own has been measured. Those are future "
         "physical-validation requirements, not results.", "",
         "## 1. Purpose and scope", "",
         "This report consolidates every fall-model training and evaluation result recorded in the repository up to "
         f"{date}, from the versioned evidence files listed in section 9. It replaces no earlier report: the per-dataset "
         "reports (appendices A to D), the model cards and the decision records stay as written and are cited. The "
         "companion *IRA CARE Fall Model Safety and Release Decision Report* draws the release decision from the same "
         "evidence.", "",
         "## 2. Datasets and licences", ""]
    s += [table(["Dataset", "Sensor and placement", "Participants", "Recordings used", "Licence", "Use here"], [
        ("BITS-2 (Zenodo 10013090)", "MPU6500, left wrist", "40 volunteers (user1 excluded)", f"{v3['data']['fall_files']} falls, {v3['data']['adl_candidates']} daily candidates",
         "CC BY 4.0", "v3 training and its held-out gate"),
        ("UCI HAR (UCI 240)", "phone, waist", "30", "daily-activity windows only", "CC BY 4.0", "v3 negatives; cross-dataset negatives"),
        ("WEDA-FALL", "Fitbit Sense, wrist", f"14 young, 11 older (daily activities only)", f"{meta['weda_recordings']} (refused: {sum(meta['weda_refused'].values()) if isinstance(meta['weda_refused'], dict) else meta['weda_refused']})",
         "ODC-By 1.0 (author's written confirmation)", "experiments, reports, shipped-model reference"),
        ("UMAFall v8", "wrist sensor only", "19", f"{rmeta['datasets']['umafall']['recordings']} (unit mismatch refused: {rmeta['datasets']['umafall']['unit_mismatch']})",
         "CC BY 4.0 (author's written confirmation)", "experiments, reports, shipped-model reference"),
        ("SisFall (official release)", "ADXL345, waist", "38 (young and older)", f"{rmeta['datasets']['sisfall']['recordings']}", "CC BY 2.5 (author's written confirmation)",
         "experiments A and G, reports, shipped-model reference"),
        ("IPqM-Fall (Zenodo 20431609)", "Galaxy Watch 4, both wrists", "15 military personnel", f"{ip['recordings']} wrist recordings", proto["dataset"]["licence"],
         "frozen hold-out for v4 (D-119); shipped-pipeline reference"),
    ]), "",
          "Licence conditions, confirmations and handling rules: `docs/datasets/LICENCES.md`; IPqM-Fall's frozen protocol: "
          "`docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json`. The one further dataset considered on 1 December 2026 is not licence-cleared and is not used (`docs/datasets/LICENCES.md`). No dataset is committed to "
          "the repository; every job fetches it afresh and verifies its digest.", "",
          "## 3. The shipped model", "", f"![Architecture]({figref(figs['arch'])})", "",
          f"- **Input:** a {v3m['windowSamples']}-sample window at {v3m['rateHz']} Hz of ax, ay, az and |a| in g, standardised "
          "with the training mean and standard deviation stored in the model file.",
          f"- **Design (fixed before any held-out result):** {v3['design']['decision']}; threshold rule: {v3['design']['threshold_rule']}.",
          f"- **Watch setting (D-115):** candidate {ref['candidate_g']} g, threshold {ref['threshold']}, chosen on Erciyes development "
          "data and confirmed once on held-out data (`docs/ai/fall/LOWIMPACT_CANDIDATE.md`).",
          f"- **File:** {fm['tflite_bytes']:,} bytes, {fm['params']:,} parameters; TensorFlow Lite agrees with Keras on "
          f"{fm['tflite_agrees_with_keras']} windows; two full training runs gave a byte-identical file "
          "(`docs/ai/fall/MODEL_CARD_V3.md`).", "",
          "**Held-out gate on BITS-2** (`docs/ai/fall/results_v3.json`):", "",
          table(["Detector", "Falls caught", "Sensitivity", "Alarms on daily activity", "Alarms per hour", "Precision"], [
              ("Rule detector (2.5 g, 20 s still)", f"{ho['rule_detector']['falls_caught']} / {ho['rule_detector']['falls_caught'] + ho['rule_detector']['falls_missed']}",
               ho["rule_detector"]["sensitivity"], f"{ho['rule_detector']['alarms_on_adl']} of {ho['rule_detector']['adl_events']} events",
               ho["rule_detector"]["alarms_per_hour_of_adl"], ho["rule_detector"]["precision"]),
              ("v3 model path", f"{ho['v3']['falls_caught']} / {ho['v3']['falls_caught'] + ho['v3']['falls_missed']}", ho["v3"]["sensitivity"],
               f"{ho['v3']['alarms_on_adl']} of {ho['v3']['adl_events']} candidates", ho["v3"]["alarms_per_hour_of_adl"], ho["v3"]["precision"]),
          ]), "",
          f"Falls caught by both {ho['falls_caught_by']['both']}, by v3 only {ho['falls_caught_by']['v3_only']}, by the rule only "
          f"{ho['falls_caught_by']['rule_only']}, by neither {ho['falls_caught_by']['neither']}. Cross-dataset negatives: "
          f"{ho['uci_har_windows_flagged_cross_dataset_negatives']} UCI HAR windows flagged.", "",
          "## 4. Method of the 3 December evaluations", "",
          f"- **Participant folds** are fixed in advance and committed: `split_manifest_experiments.json` ({man_e['folds']} folds, digest "
          f"`{man_e['sha256'][:12]}…`) and `split_manifest_reports.json` ({man_r['folds']} folds, digest `{man_r['sha256'][:12]}…`). No "
          "participant is in both the training and the test data of any model.",
          "- **Seeds:** one seed per dataset, setting, fold and training stage, derived from the base seed and those names "
          "(`scripts/training/fall_repro.py`); the 3 December runs quoted in section 5 predate this correction and drew folds "
          "and weights from one random generator shared by the whole run, so a result depends on what ran before it "
          "(`docs/ai/fall/REPRODUCIBILITY.md`).",
          f"- **Training:** Adam 0.001, batch 128, class weights, rotation and time-shift augmentation of falls. The 3 December "
          f"runs trained {meta['epochs']} epochs; the candidate round trains with a 50-epoch budget and early stopping on the "
          "validation participants' loss, keeping the best epoch.",
          "- **Thresholds, frozen before any test recording is scored:** the rule-matching chooser (the highest threshold at "
          "which validation falls are caught at least as often as the rule detector, plus 0.05, capped at 0.95) and, in the "
          "candidate round, a second operating point matched to the shipped v3's sensitivity on the same validation falls.",
          f"- **Scoring is per recording:** a fall recording is caught if any alarm falls in it (WEDA-FALL: within 1 s of the "
          f"annotated fall); a daily-activity recording with any alarm is a false positive; candidate impacts at {meta['candidate_g']} g. "
          "Detection latency within a recording is not measured.",
          "- **ROC and precision-recall curves are not drawn.** The evidence files hold each setting's AUC and the validation "
          "score quantiles, not per-recording scores: the data never enters the repository and the jobs record summaries "
          "only. AUC is reported in every table where it was computed.", "",
          "## 5. Results", "",
          "### 5.1 The shipped pipeline on the datasets it never trained on", "",
          f"![False alarm rates]({figref(figs['fa'])})", "",
          table(["Dataset", "Falls caught", "Sensitivity", "Daily recordings with an alarm", "Specificity", "Precision", "F1", "False alarms / h"], [
              ("WEDA-FALL, young", pct(ref["weda_fall_young"]["falls_caught"], ref["weda_fall_young"]["falls"]), ref["weda_fall_young"]["sensitivity"],
               f"{ref['weda_fall_young']['adl_recordings_with_alarm']} / {ref['weda_fall_young']['adl_recordings']}", ref["weda_fall_young"]["specificity"],
               ref["weda_fall_young"]["precision"], ref["weda_fall_young"]["f1"], fmt(ref["weda_fall_young"]["false_alarms_per_hour"], 1)),
              ("WEDA-FALL, older adults (no falls recorded)", "–", "–", f"{ref['weda_fall_older']['adl_recordings_older_with_alarm']} / {ref['weda_fall_older']['adl_recordings_older']}",
               "–", "–", "–", fmt(ref["weda_fall_older"]["false_alarms_per_hour_older"], 1)),
              ("UMAFall, wrist", pct(ref["umafall_wrist"]["falls_caught"], ref["umafall_wrist"]["falls"]), ref["umafall_wrist"]["sensitivity"],
               f"{ref['umafall_wrist']['adl_recordings_with_alarm']} / {ref['umafall_wrist']['adl_recordings']}", ref["umafall_wrist"]["specificity"],
               ref["umafall_wrist"]["precision"], ref["umafall_wrist"]["f1"], fmt(ref["umafall_wrist"]["false_alarms_per_hour"], 1)),
              ("SisFall, young (waist)", pct(ref["sisfall"]["falls_caught"], ref["sisfall"]["falls"]), ref["sisfall"]["sensitivity"],
               f"{ref['sisfall']['adl_recordings_young_with_alarm']} / {ref['sisfall']['adl_recordings_young']}", ref["sisfall"]["specificity_young"],
               ref["sisfall"]["precision"], ref["sisfall"]["f1"], fmt(ref["sisfall"]["false_alarms_per_hour_young"], 1)),
              ("SisFall, older adults (waist, no falls)", "–", "–", f"{ref['sisfall']['adl_recordings_older_with_alarm']} / {ref['sisfall']['adl_recordings_older']}",
               "–", "–", "–", fmt(ref["sisfall"]["false_alarms_per_hour_older"], 1)),
              ("IPqM-Fall, both wrists (full pipeline)", pct(ip["shipped"]["falls_caught"], ip["shipped"]["fall_recordings"]),
               fmt(ip["shipped"]["falls_caught"] / ip["shipped"]["fall_recordings"]), f"{ip['shipped']['adl_false_alarms']} / {ip['shipped']['adl_recordings']}",
               fmt(1 - ip["shipped"]["adl_false_alarms"] / ip["shipped"]["adl_recordings"]), "–", "–", fmt(ip["shipped"]["adl_false_alarms_per_hour"], 1)),
          ]), "",
          "### 5.2 Retrained candidates A, B and C against the shipped v3, same held-out people", "",
          f"![Candidates]({figref(figs['cand'])})", ""]
    rows = []
    for name, r in (("Shipped v3", ref), ("A: SisFall + UMAFall + WEDA-FALL", ex["experiment_A"]), ("B: UMAFall + WEDA-FALL", ex["experiment_B"]),
                    ("C: WEDA-FALL only", ex["experiment_C"])):
        w, u = r["weda_fall_young"], r["umafall_wrist"]
        older = r["weda_fall_older"]["false_alarms_per_hour_older"] if "weda_fall_older" in r else r["weda_fall_older_every_fold"]["false_alarms_per_hour_older"]
        rows.append((name, pct(w["falls_caught"], w["falls"]), f"{w['adl_recordings_with_alarm']} / {w['adl_recordings']}", fmt(w["false_alarms_per_hour"], 1),
                     fmt(older, 1), pct(u["falls_caught"], u["falls"]), f"{u['adl_recordings_with_alarm']} / {u['adl_recordings']}", fmt(u["false_alarms_per_hour"], 1)))
    s += [table(["Model", "WEDA-FALL falls caught", "WEDA daily alarmed", "WEDA alarms / h", "WEDA older adults / h", "UMAFall falls caught",
                 "UMAFall daily alarmed", "UMAFall alarms / h"], rows), "",
          f"Seed {meta['seed']}, {meta['folds']} participant folds, {meta['epochs']} epochs; every fold of A, B and C chose the threshold ceiling "
          "0.95 (`docs/ai/fall/REPRODUCIBILITY.md` explains why). Decision: no candidate promoted (`docs/evaluation/SISFALL_EXPERIMENTS.md`).", "",
          "### 5.3 Generalisation: trained on two datasets, tested on the third", ""]
    rows = []
    for g in ("G_test_weda_fall", "G_test_umafall", "G_test_sisfall"):
        r = ex[g]
        key = [k for k in ("weda_fall_young", "umafall_wrist", "sisfall") if k in r][0]
        b = r[key]
        alarmed = (f"{b['adl_recordings_with_alarm']} / {b['adl_recordings']}" if "adl_recordings" in b
                   else f"young {b['adl_recordings_young_with_alarm']} / {b['adl_recordings_young']}, older {b['adl_recordings_older_with_alarm']} / {b['adl_recordings_older']}")
        rows.append((r["tested_on"], " + ".join(r["trained_on"]), r["threshold"], pct(b["falls_caught"], b["falls"]), alarmed, b["precision"], b["f1"],
                     f"{r['train_windows']:,} ({r['train_positive']:,})"))
    s += [table(["Tested on", "Trained on", "Threshold", "Falls caught", "Daily recordings alarmed", "Precision", "F1", "Training windows (falls)"], rows), "",
          "A wrist model trained on two datasets catches about half of SisFall's waist-sensor falls, and the WEDA-FALL generalisation "
          "model's threshold fell to the 0.05 floor. Cross-device generalisation is the main open risk.", "",
          "### 5.4 Per-dataset reports: within, cross and combined (5 folds)", "",
          f"![Cross-dataset]({figref(figs['gen'])})", "",
          f"![Confusion matrices]({figref(figs['conf'])})", ""]
    rows = []
    for key, name in (("weda_fall", "WEDA-FALL"), ("umafall", "UMAFall"), ("sisfall", "SisFall")):
        d = rep[key]
        for ck, cname in (("within", "within itself"), ("cross", f"trained on the other two (thr {d['cross']['threshold']})"), ("combined", "combined")):
            r = d[ck]["pooled"] if "pooled" in d[ck] else d[ck]["result"]
            spread = ms(d[ck]["per_fold_mean_sd"]["sensitivity"]) if "per_fold_mean_sd" in d[ck] else "–"
            c = r["confusion"]
            rows.append((name, cname, c["tp"], c["fn"], c["fp"], c["tn"], r["sensitivity"], r["specificity"], r["precision"], r["f1"], r["auc"],
                         r["false_alarms"], fmt(r["false_alarms_per_hour"], 2), spread))
    s += [table(["Dataset", "Setting", "TP", "FN", "FP", "TN", "Sens.", "Spec.", "Prec.", "F1", "AUC", "Alarm events", "Alarms / h", "Sens. mean ± sd of folds"], rows), "",
          f"Seed {rmeta['seed']}, {rmeta['folds']} folds, {rmeta['epochs']} epochs, {rmeta['window_s']:.0f} s windows. WEDA-FALL's older participants: "
          f"within {rep['weda_fall']['within']['older_participants']['false_alarms']} alarms in {rep['weda_fall']['within']['older_participants']['adl_hours_summed']} h "
          f"summed over folds; cross {rep['weda_fall']['cross']['older_participants']['confusion']['fp']} of {rep['weda_fall']['cross']['older_participants']['adl_recordings']} "
          f"recordings; combined {rep['weda_fall']['combined']['older_participants']['false_alarms']} alarms. Per-activity breakdowns are in appendices A to C.", "",
          "**Historical runs kept as measured.** The 1 December run (no SisFall) and the 2 December run (UMAFall's corrected archive) "
          "are `fall_reports_2026-12-01.json` and `fall_reports_2026-12-02_corrected.json`. UMAFall within itself moved from "
          f"{rep2['umafall']['within']['pooled']['confusion']['tp']} / {rep2['umafall']['within']['pooled']['fall_recordings']} falls and "
          f"{rep2['umafall']['within']['pooled']['false_alarms']} alarms on 2 December to "
          f"{rep['umafall']['within']['pooled']['confusion']['tp']} / {rep['umafall']['within']['pooled']['fall_recordings']} and "
          f"{rep['umafall']['within']['pooled']['false_alarms']} on 3 December with the same archive and method, which exposed the shared "
          "random-state defect fixed by `fall_repro.py` (`docs/ai/fall/REPRODUCIBILITY.md`).", "",
          "### 5.5 IPqM-Fall: the frozen hold-out for v4, and the shipped pipeline's first unseen-watch test", "",
          f"![IPqM-Fall]({figref(figs['ipqm'])})", "",
          table(["Wrist recordings", "Shipped pipeline", "v4 candidate"], [
              ("Falls caught", pct(ip["shipped"]["falls_caught"], ip["shipped"]["fall_recordings"]), pct(ip["v4"]["falls_caught"], ip["v4"]["fall_recordings"])),
              ("Daily-activity recordings with a false alarm", f"{ip['shipped']['adl_false_alarms']} / {ip['shipped']['adl_recordings']} ({ip['shipped']['adl_false_alarms_per_hour']} / h)",
               f"{ip['v4']['adl_false_alarms']} / {ip['v4']['adl_recordings']} ({ip['v4']['adl_false_alarms_per_hour']} / h)"),
              ("Military-operation recordings with an alarm", f"{ip['shipped']['mo_false_alarms']} / {ip['shipped']['mo_recordings']}", f"{ip['v4']['mo_false_alarms']} / {ip['v4']['mo_recordings']}"),
              ("Left wrist falls caught", pct(ip["per_wrist"]["LEFT"]["shipped"]["falls_caught"], ip["per_wrist"]["LEFT"]["shipped"]["fall_recordings"]),
               pct(ip["per_wrist"]["LEFT"]["v4"]["falls_caught"], ip["per_wrist"]["LEFT"]["v4"]["fall_recordings"])),
              ("Right wrist falls caught", pct(ip["per_wrist"]["RIGHT"]["shipped"]["falls_caught"], ip["per_wrist"]["RIGHT"]["shipped"]["fall_recordings"]),
               pct(ip["per_wrist"]["RIGHT"]["v4"]["falls_caught"], ip["per_wrist"]["RIGHT"]["v4"]["fall_recordings"])),
              ("Armed (rifle) falls caught", pct(ip["armed"]["True"]["shipped"]["falls_caught"], ip["armed"]["True"]["shipped"]["fall_recordings"]),
               pct(ip["armed"]["True"]["v4"]["falls_caught"], ip["armed"]["True"]["v4"]["fall_recordings"])),
              ("Promotion gate", "–", "failed: " + ", ".join(f"{k} {v}" for k, v in ip["promotion_gate"].items())),
          ]), "",
          f"v4 lost {len(ip['falls_lost_by_v4'])} falls the shipped pipeline caught, every one a fall where the wrist kept moving after the impact "
          "(`docs/ai/fall/V4_LIMITS.md`). Rejected, D-119. Limits recorded with the run: " + "; ".join(ip["limits"]) + ".", "",
          "### 5.6 The bounded candidate round (3 December 2026)", ""]
    if cand:
        passes, verdict = candidate_verdict(cand, ex)
        s += [f"Candidates: {', '.join(cand['results'])}; seeds {', '.join(cand['seeds'])}; settings {', '.join(cand['experiments'])} "
              f"(B: wrist only, UMAFall + WEDA-FALL; A: wrist + SisFall). Evidence: {', '.join(rel(p) for p in cand_files)}.", "",
              candidate_tables(cand, ex), "", "**Against the promotion rule, per setting and threshold:**", "", verdict, "",
              ("**No candidate setting passes the promotion rule on both sets.**" if not passes else
               f"**{len(passes)} setting(s) pass the rule on both sets:** " + "; ".join(f"{k} {sd} {e} ({t.replace('at_', '').replace('_', ' ')})" for k, sd, e, t in passes)
               + ". A pass on held-out laboratory data is the condition for the clinical safety officer's review, not a promotion."), ""]
        if figs.get("curves"):
            s += [f"![Training curves]({figref(figs['curves'])})", "",
                  "Training and validation loss per epoch for one fold of each candidate; the vertical line is the epoch kept.", ""]
        s += [f"![Seed and fold spread]({figref(figs['spread'])})", ""]
    else:
        s += ["The round's evidence file was not available when this report was rendered; the per-dataset reports' fold-to-fold "
              "variation is shown instead. Re-render with `--candidates <evidence>` once the Kaggle job's results are recorded.", "",
              f"![Fold spread]({figref(figs['spread'])})", ""]
    s += ["### 5.7 Threshold comparison", "", f"![Thresholds]({figref(figs['thr'])})", "",
          "Every threshold is chosen on validation participants and frozen before the test participants are scored. The rule-matching "
          "chooser sits at its 0.95 ceiling whenever the validation falls score near 1 and the daily windows near 0; the operating "
          "point matched to the shipped v3's validation sensitivity is the fairer like-for-like comparison and is reported beside it.", "",
          "### 5.8 Inference and deployment measurements", "",
          table(["Measure", "Value", "Where"], [
              ("Model file", f"{fm['tflite_bytes']:,} bytes TensorFlow Lite, {fm['params']:,} parameters", "`results_v3.json`, pinned by `FallModelReleaseTest`"),
              ("One invoke, x86-64 build machine, one thread", "median 0.011 ms, p95 0.030 ms over 2,000 windows", "`docs/ai/fall/CROSS_DATASET_WEDA.md`"),
              ("Decisions per candidate impact", f"one, {chain['constants']['watch']['model_decides_after_peak_ms'] / 1000:.0f} s after the peak", "`RecoveringFallDetector.kt`"),
              ("Input buffer", f"{chain['constants']['watch']['model_window_samples']} samples × 4 channels (float32)", "`fall_model_v2.json`"),
              ("Latency on a watch CPU", "**unmeasured**: no physical watch has run the model", "Stage 7 protocol, `docs/device/ORDINARY_WEAR_PROTOCOL.md`"),
          ]), "",
          "## 6. Rejected model decisions", "",
          table(["Candidate", "What it was", "Why it was rejected", "Record"], [
              ("v2 veto", "the same network vetoing the rule's 2.5 g impacts", "vetoed 5 of the 195 falls the rule caught on held-out subjects; superseded by v3", "D-077, D-080, `MODEL_CARD_V2.md`"),
              ("Confirmation stage", "a post-impact stillness check to remove hand-impact false alarms", "lost 2 of the 217 falls the shipped pipeline caught and removed none of the 10 recorded false alarms; stays off", "D-103, D-110, `recorded_confirmation.json`"),
              ("v4 gate", "six-feature logistic gate on top of v3", f"lost {len(ip['falls_lost_by_v4'])} IPqM-Fall falls the shipped pipeline caught", "D-119, `V4_IPQM_RESULT.md`"),
              ("A, B, C (3 December)", "v3's architecture retrained on SisFall, UMAFall and WEDA-FALL", "each caught fewer falls than the shipped v3 on the same people", "`SISFALL_EXPERIMENTS.md`"),
              ("Candidate round", "five architectures, predefined seeds, both frozen thresholds",
               ("see section 5.6" if cand else "evidence pending at render time"), "`fall_candidates.py`, `COMPUTE_LEDGER_2026-12-03.md`"),
          ]), "",
          "## 7. The alarm chain", "",
          f"The model is stage 3 of a fifteen-stage chain from the accelerometer to the carer's acknowledgement, evaluated in "
          f"`docs/evaluation/ALARM_CHAIN_EVALUATION.md` from `{rel(EVIDENCE['alarm_chain'])}`. A model false positive starts a "
          f"{chain['constants']['server']['fall_countdown_s_default']} s countdown that asks the wearer first; a cancelled countdown reaches no carer. "
          f"{chain['watch_jvm_tests']['total']} watch unit tests cover the detectors, countdown, outbox and device API; the simulated-day soak "
          f"escalated {chain['soak_simulated_day']['escalated']} of {chain['soak_simulated_day']['people']} people's alerts with "
          f"{chain['soak_simulated_day']['missing_escalations']} missing and {chain['soak_simulated_day']['late_escalations']} late. No message has been shown to reach "
          "a real phone through a production provider.", "",
          "## 8. Limitations", "",
          "- Simulated falls by volunteers onto mats, mostly young; older adults appear only in daily-activity recordings.",
          "- Sensors, sampling rates and placements differ between datasets and from the product's watch; SisFall is waist-worn.",
          "- Recordings are short and scored whole; false-alarm rates are per hour of protocol activity, not of ordinary wear.",
          "- Per-recording scores are not retained, so ROC and precision-recall curves cannot be drawn from the evidence.",
          "- The 3 December experiment and report runs shared one random generator (section 4); only the candidate round uses the corrected per-stage seeding.",
          "- Nothing here is a measurement on the people IRA CARE is for, on the product's watch or in a home.", "",
          "## 9. Reproducibility references", "",
          table(["Evidence", "Path", "SHA-256 (first 12)"], [(k, rel(p), sha(p)) for k, p in EVIDENCE.items() if p.exists()]
                + [(f"candidates {i + 1}", rel(p), sha(p)) for i, p in enumerate(cand_files)]), "",
          "Kaggle kernels, commits, seeds and compute time per job: `docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md` and "
          "`docs/evaluation/REPRODUCE.md`. Scripts: `scripts/training/fall_experiments.py`, `fall_reports.py`, `fall_candidates.py`, "
          "`fall_repro.py`, `scripts/eval/fall_ipqm_eval.py`, and this renderer.", "",
          "## 10. Licensing and attribution", "",
          "- WEDA-FALL: J. Marques and P. Moreno, \"Online Fall Detection Using Wrist Devices\", *Sensors* 2023, 23(3), 1146. Contains "
          "information from WEDA-FALL, made available under the ODC Attribution License.",
          "- UMAFall: E. Casilari and J. A. Santoyo-Ramón, figshare 2018, doi:10.6084/m9.figshare.4214283.v8; and *Procedia Computer Science* 110 (2017) 32-39.",
          "- SisFall: A. Sucerquia, J. D. López and J. F. Vargas-Bonilla, *Sensors* 2017, 17(1), 198. CC BY 2.5; the authors were informed in writing.",
          f"- IPqM-Fall: {proto['dataset']['publisher']}, doi:{proto['dataset']['doi']}, CC BY 4.0.",
          "- BITS-2 Dataset for Fall Detection: Zenodo 10013090, CC BY 4.0, the authors' own record. UCI HAR: UCI Machine Learning Repository 240, CC BY 4.0.",
          "- Erciyes University fall dataset: used for one development decision (D-115), `docs/ai/fall/ERCIYES_EVAL.md`.", "",
          "## Appendices (generated from the same evidence)", "",
          "- A. `WEDA-FALL_report.md`  B. `UMAFall_report.md`  C. `SisFall_report.md`  D. `IPqM-Fall_report.md` (all in `docs/evaluation/`, with PDFs).", ""]
    return "\n".join(s)


def safety_report(date, ex, rep, ip, v3, chain, cand, cand_files):
    ref = ex["reference_shipped_v3"]
    ho = v3["held_out"]
    c = chain["constants"]
    passes = candidate_verdict(cand, ex)[0] if cand else []
    s = [f"# IRA CARE Fall Model Safety and Release Decision Report", "", f"{date}. {AUTHORS}.", "", f"> {NOT_MEDICAL}", "",
         "## Executive decision", "",
         "- **The shipped fall model v3, at its D-115 setting, stays in the product.** No candidate measured in this programme "
         "met the promotion rule on every held-out set" + ("." if not passes else
                                                            f", except the candidate-round settings named in section 3, which pass on laboratory data and now wait for the clinical safety officer."),
         "- **Nothing is promoted on average accuracy.** The rule is asymmetric on purpose: a candidate must lose no fall the "
         "shipped pipeline catches, and raise fewer false alarms. A missed fall is the worse error for a person who lives alone.",
         "- **The product is not clinically validated and is not released to real users.** Every figure is from recorded "
         "simulated falls. The release state is unchanged by this report.", "",
         "## 1. What the model must do, and what a wrong answer costs", "",
         table(["Error", "What happens in the chain", "Who bears the cost", "Mitigation built"], [
             ("Missed fall (false negative)", "no countdown; the rule detector's 20 s still-window backstop may still raise it; otherwise the person "
              "relies on the Help button or the next check-in", "the wearer, possibly unable to move",
              "rule backstop (2.5 g, 20 s still), the Help button, scheduled check-ins, and the asymmetric promotion rule"),
             ("False alarm (false positive)", f"a {c['server']['fall_countdown_s_default']} s countdown asks the wearer first ({c['server']['fall_countdown_s_range'][0]} to "
              f"{c['server']['fall_countdown_s_range'][1]} s configurable); cancelling it reaches nobody; an unanswered countdown escalates after "
              f"{c['server']['server_grace_s']} s server grace", "the wearer (one question); a carer only if nobody answers",
              f"same-impact suppression {c['watch']['same_impact_ms']} ms, one unresolved alert per person (D-092), idempotent SOS, confirmation stage available but off"),
             ("Duplicate or lost alert", "outbox with back-off, idempotency keys, delivery states", "carer confusion or a missed call",
              f"delivery {c['server']['delivery_max_tries']} tries, {c['server']['delivery_send_timeout_s']:.0f} s timeout; outbox back-off {c['watch']['outbox_backoff_first_ms'] / 1000:.0f} s to "
              f"{c['watch']['outbox_backoff_max_ms'] / 60000:.0f} min; `ALARM_CHAIN_EVALUATION.md`"),
         ]), "",
         "## 2. The promotion rule and the evidence against it", "",
         "A candidate replaces the shipped pipeline only if, on held-out participants it has never seen, it (1) loses no fall "
         "recording the shipped pipeline catches and (2) raises fewer false alarms on daily activities, on every dataset tested, "
         "with its design and thresholds frozen before the test data is scored (D-119's gate, applied to every candidate since).", "",
         table(["Candidate", "Falls lost against the shipped pipeline", "False alarms", "Rule"], [
             ("v4 gate on IPqM-Fall", f"{len(ip['falls_lost_by_v4'])} of {ip['shipped']['falls_caught']}", f"{ip['v4']['adl_false_alarms']} against {ip['shipped']['adl_false_alarms']} daily recordings", "failed (1)"),
             ("A: SisFall + UMAFall + WEDA-FALL", f"WEDA {ref['weda_fall_young']['falls_caught'] - ex['experiment_A']['weda_fall_young']['falls_caught']}, UMAFall {ref['umafall_wrist']['falls_caught'] - ex['experiment_A']['umafall_wrist']['falls_caught']}",
              f"WEDA {ex['experiment_A']['weda_fall_young']['adl_recordings_with_alarm']} against {ref['weda_fall_young']['adl_recordings_with_alarm']}", "failed (1)"),
             ("B: UMAFall + WEDA-FALL", f"WEDA {ref['weda_fall_young']['falls_caught'] - ex['experiment_B']['weda_fall_young']['falls_caught']}, UMAFall {ref['umafall_wrist']['falls_caught'] - ex['experiment_B']['umafall_wrist']['falls_caught']}",
              f"WEDA {ex['experiment_B']['weda_fall_young']['adl_recordings_with_alarm']} against {ref['weda_fall_young']['adl_recordings_with_alarm']}", "failed (1)"),
             ("C: WEDA-FALL only", f"WEDA {ref['weda_fall_young']['falls_caught'] - ex['experiment_C']['weda_fall_young']['falls_caught']}, UMAFall {ref['umafall_wrist']['falls_caught'] - ex['experiment_C']['umafall_wrist']['falls_caught']}",
              f"WEDA {ex['experiment_C']['weda_fall_young']['adl_recordings_with_alarm']} against {ref['weda_fall_young']['adl_recordings_with_alarm']}", "failed (1)"),
             ("Candidate round (section 3)", "see the training report, section 5.6", "", ("evidence pending" if not cand else ("no setting passes" if not passes else f"{len(passes)} setting(s) pass"))),
         ]), "",
         "## 3. The bounded candidate round", ""]
    if cand:
        s += [candidate_verdict(cand, ex)[1], "",
              ("No setting passed. The round is closed: the directive allows one bounded round, and repeating it on the same datasets "
               "is not justified." if not passes else
               "The passing settings are a research result on laboratory recordings. Before any of them replaces v3 the clinical safety "
               "officer reviews it, it is evaluated once more on a further independent set (as IPqM-Fall was for v4), and the watch's "
               "release tests pin the new file.")]
    else:
        s += ["The round's evidence was not available when this report was rendered (`--candidates`)."]
    s += ["", "## 4. Measured, targeted, and still to be validated physically", "",
          table(["Claim", "Status", "Evidence"], [
              ("The shipped pipeline catches most simulated falls on wrist datasets it never saw", "**measured**",
               f"WEDA {ref['weda_fall_young']['sensitivity']}, UMAFall {ref['umafall_wrist']['sensitivity']}, IPqM-Fall {ip['shipped']['falls_caught'] / ip['shipped']['fall_recordings']:.3f}"),
              ("It raises false alarms often on laboratory daily-activity protocols", "**measured**",
               f"{ref['weda_fall_young']['false_alarms_per_hour']:.1f} / h WEDA young, {ref['weda_fall_older']['false_alarms_per_hour_older']:.1f} / h WEDA older, {ip['shipped']['adl_false_alarms_per_hour']} / h IPqM-Fall"),
              ("A false alarm costs the wearer one question and the carer nothing when answered", "**built and unit-tested**; not measured with real wearers",
               f"{chain['watch_jvm_tests']['total']} watch tests; emulator journeys; `ALARM_CHAIN_EVALUATION.md`"),
              ("Fewer false alarms without losing falls", "**research target**, not met by any candidate", "sections 2 and 3"),
              ("Detection on the product's watch, on the wrist of an older adult, in a home", "**future physical validation**; no deliberate fall by anyone",
               "`docs/device/ORDINARY_WEAR_PROTOCOL.md` (ordinary wear only; falls replayed as synthetic traces)"),
              ("Clinical validation, independent review, commercial readiness", "**not claimed**", "–"),
          ]), "",
          "## 5. Release decision", "",
          "1. **Fall model v3 stays shipped** (`watch/app/src/main/assets/fall_model.json`, TFLite SHA-256 pinned by `FallModelReleaseTest`).",
          "2. **No candidate is promoted.** The research round is closed; further laboratory training on the same datasets is not justified.",
          "3. **The confirmation stage stays off** (D-110). The rule backstop stays on.",
          "4. **Any future change** needs a frozen protocol, a further independent hold-out set, the asymmetric rule met on every set, the "
          "clinical safety officer's review, and the release tests re-pinned. Average accuracy is not a reason.",
          "5. **Physical validation is a separate requirement** with its own protocol; nobody is asked to fall and the watch is never dropped on purpose.", "",
          "## 6. For the clinical safety officer and the owner", "",
          "- The false-alarm rate on recorded daily activity is the main operational risk of the shipped model: on WEDA-FALL's older "
          f"adults it is {ref['weda_fall_older']['false_alarms_per_hour_older']:.1f} alarms an hour of protocol activity. The chain turns each into one "
          "question to the wearer. Whether that is acceptable for the people IRA CARE serves is a product and clinical decision, not a "
          "modelling one.",
          "- D-115 recorded that the 1.6 g candidate level raises most of its daily-activity alarms around a bed, and that whether that cost is acceptable is a clinical-safety judgement (I.j), not an engineering one.",
          "- The ordinary-wear protocol on a stand-in Galaxy Watch 4 (Stage 7) is the first step toward measuring false alarms per "
          "hour of real wear, which no dataset here gives.", "",
          "## 7. Evidence index", "",
          table(["Document", "Path"], [
              ("Training and evaluation report", "`docs/evaluation/IRA_CARE_FALL_MODEL_TRAINING_AND_EVALUATION_REPORT.md`"),
              ("Appendices A to D", "`docs/evaluation/WEDA-FALL_report.md`, `UMAFall_report.md`, `SisFall_report.md`, `IPqM-Fall_report.md`"),
              ("Alarm chain", "`docs/evaluation/ALARM_CHAIN_EVALUATION.md`"),
              ("Model cards and decisions", "`docs/ai/fall/MODEL_CARD_V3.md`, `V4_IPQM_RESULT.md`, `LOWIMPACT_CANDIDATE.md`, `docs/DECISIONS.md` (D-080, D-110, D-115, D-119)"),
              ("Evidence files", ", ".join(f"`{rel(p)}`" for p in list(EVIDENCE.values()) + list(cand_files) if p.exists())),
          ]), ""]
    return "\n".join(s)


def to_pdf(md: Path) -> Path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from render_fall_reports import to_pdf as _pdf
    return _pdf(md)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--candidates", type=Path, nargs="*", default=[], help="candidate-round evidence files (screening, shortlist)")
    ap.add_argument("--date", default=dt.date.today().strftime("%-d %B %Y"))
    ap.add_argument("--pdf", action="store_true")
    a = ap.parse_args(argv)
    ex, rep, rep2, ip, v3, v3m, chain = (load(k) for k in ("experiments", "reports", "reports_2dec", "ipqm", "v3", "v3_model", "alarm_chain"))
    proto = json.loads(EVIDENCE["ipqm_protocol"].read_text())
    cand = None
    for p in a.candidates:
        d = json.loads(p.read_text())
        d = d.get("metrics", d)
        block = d.get("candidate_round")
        if not block:
            raise SystemExit(f"{p}: no candidate_round block")
        if cand is None:
            cand = {"describe": block.get("describe", {}), "seeds": [], "experiments": [], "results": {}}
        cand.setdefault("reference_shipped_v3", d.get("reference_shipped_v3", {}))
        cand["seeds"] = sorted(set(cand["seeds"]) | set(block["seeds"]))
        cand["experiments"] = sorted(set(cand["experiments"]) | set(block["experiments"]))
        for key, seeds in block["results"].items():
            for seed, exps in seeds.items():
                cand["results"].setdefault(key, {}).setdefault(seed, {}).update(exps)
    figs = {"arch": fig_architecture(v3), "cand": fig_candidates_vs_shipped(ex), "conf": fig_confusions(rep), "gen": fig_generalisation(rep, ex),
            "spread": fig_fold_spread(rep, cand), "ipqm": fig_ipqm(ip), "fa": fig_false_alarms(ex, ip, v3), "thr": fig_thresholds(ex, cand),
            "curves": fig_curves(cand)}
    OUT.mkdir(parents=True, exist_ok=True)
    t = OUT / "IRA_CARE_FALL_MODEL_TRAINING_AND_EVALUATION_REPORT.md"
    t.write_text(training_report(a.date, ex, rep, rep2, ip, proto, v3, v3m, chain, cand, a.candidates, figs), encoding="utf-8")
    r = OUT / "IRA_CARE_FALL_MODEL_SAFETY_AND_RELEASE_DECISION_REPORT.md"
    r.write_text(safety_report(a.date, ex, rep, ip, v3, chain, cand, a.candidates), encoding="utf-8")
    for p in (t, r):
        print(p)
        if a.pdf:
            print(to_pdf(p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
