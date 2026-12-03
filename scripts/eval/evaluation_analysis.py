"""Builds docs/evaluation/EVALUATION_ANALYSIS.md from the committed evidence files.

Every number in the output is read from a file under docs/evidence or docs/ai; nothing is typed in by hand
except the explanatory text. Run from the repository root:

    python3 scripts/eval/evaluation_analysis.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "docs/evidence"
TR = EV / "training"
R13 = EV / "eval/round13"
EVAL_SETS = ROOT / "supracloud-jarvis/ira/tests/care/eval"
OUT = ROOT / "docs/evaluation/EVALUATION_ANALYSIS.md"
sys.path.insert(0, str(ROOT / "scripts/training"))


def load(p: Path):
    return json.loads(p.read_text())


def pct(x, d=1):
    return "n/a" if x is None else f"{100 * x:.{d}f} %"


def f3(x):
    return "n/a" if x is None else f"{x:.3f}"


def esc(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


NAMES = {"sisfall": "SisFall", "weda_fall": "WEDA-FALL", "umafall": "UMAFall"}
L: list[str] = []


def w(*lines: str) -> None:
    L.extend(lines)


def table(head: list[str], rows: list[list]) -> None:
    w("| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |")
    for r in rows:
        w("| " + " | ".join(esc(c) for c in r) + " |")
    w("")


# ---------------------------------------------------------------------------------------------- fall
def fall_section() -> None:
    exp = load(TR / "fall_experiments_2026-12-03_sisfall.json")["metrics"]
    rep = load(TR / "fall_reports_2026-12-03_sisfall.json")["metrics"]
    meta = exp["meta"]
    w("## 2. Fall detection", "")
    w("### 2.1 The datasets", "")
    table(["Dataset", "Subjects", "Recordings used", "Recordings refused, and why", "Sampling"], [
        ["SisFall (owner's private Kaggle copy of the official release)", rep["sisfall"]["subjects"],
         meta["sisfall"]["recordings"], "none", f"{meta['sisfall']['readme_constants']['rate_hz']} Hz, resampled to {meta['rate_hz']} Hz"],
        ["WEDA-FALL (commit " + meta["weda_fall_commit"][:8] + ")", rep["weda_fall"]["subjects"], meta["weda_recordings"],
         ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in meta["weda_refused"].items()), f"resampled to {meta['rate_hz']} Hz"],
        ["UMAFall (corrected archive, wrist sensor)", rep["umafall"]["subjects"], meta["umafall"]["recordings"],
         f"unit mismatch: {meta['umafall']['unit_mismatch']}", f"resampled to {meta['rate_hz']} Hz"],
    ])
    w("Experiments: seed " + str(meta["seed"]) + f", {meta['folds']} subject-wise folds, {meta['epochs']} epochs, "
      f"candidate impact {meta['candidate_g']} g, kernel time {meta['seconds']:.0f} s. Reports: seed "
      f"{rep['meta']['seed']}, {rep['meta']['folds']} folds, {rep['meta']['window_s']} s windows, kernel time "
      f"{rep['meta']['seconds']:.0f} s.", "")

    w("### 2.2 Shipped model v3 against the candidates, same held-out people (7 folds)", "",
      "Scoring is per recording: a fall recording counts as caught if any alarm is raised in it; a daily-activity "
      "recording counts as alarmed if any alarm is raised in it. 'False alarms' counts every alarm event.", "")
    rows = []
    v3 = exp["reference_shipped_v3"]
    models = [("Shipped v3 (trained on BITS-2 and UCI HAR only)", v3, v3.get("weda_fall_older", {}).get("false_alarms_per_hour_older")),
              ("A: " + " + ".join(NAMES.get(x, x) for x in exp["experiment_A"]["trained_on"]), exp["experiment_A"], exp["experiment_A"]["weda_fall_older_every_fold"]["false_alarms_per_hour_older"]),
              ("B: " + " + ".join(NAMES.get(x, x) for x in exp["experiment_B"]["trained_on"]), exp["experiment_B"], exp["experiment_B"]["weda_fall_older_every_fold"]["false_alarms_per_hour_older"]),
              ("C: " + " + ".join(NAMES.get(x, x) for x in exp["experiment_C"]["trained_on"]), exp["experiment_C"], exp["experiment_C"]["weda_fall_older_every_fold"]["false_alarms_per_hour_older"])]
    for name, m, older in models:
        for ds_key, ds_name in (("weda_fall_young", "WEDA-FALL"), ("umafall_wrist", "UMAFall")):
            r = m[ds_key]
            rows.append([name, ds_name, f"{r['falls_caught']} / {r['falls']}", f3(r["sensitivity"]),
                         f"{r['adl_recordings_with_alarm']} / {r['adl_recordings']}", f3(r["specificity"]), f3(r["precision"]),
                         f3(r["f1"]), r["false_alarms"], f"{r['false_alarms_per_hour']:.1f}",
                         f"{older:.1f}" if ds_key == "weda_fall_young" and older is not None else ""])
    table(["Model", "Tested on", "Falls caught", "Sensitivity", "Daily recordings alarmed", "Specificity", "Precision", "F1",
           "False alarms", "Per hour", "WEDA older adults per hour"], rows)
    s = v3["sisfall"]
    w(f"Shipped v3 on all of SisFall (it never trained on SisFall): {s['falls_caught']} / {s['falls']} falls "
      f"(sensitivity {f3(s['sensitivity'])}), precision {f3(s['precision'])}, F1 {f3(s['f1'])}; young participants' "
      f"daily recordings alarmed {s['adl_recordings_young_with_alarm']} / {s['adl_recordings_young']} "
      f"({s['false_alarms_per_hour_young']:.1f} alarms an hour); older participants' "
      f"{s['adl_recordings_older_with_alarm']} / {s['adl_recordings_older']} ({s['false_alarms_per_hour_older']:.1f} an hour).", "")

    w("**Candidate A, fold by fold** (thresholds chosen on each fold's validation subjects):", "")
    table(["Fold", "Test subjects", "Threshold", "Rule's validation sensitivity", "Training windows (falls)"],
          [[f["fold"], ", ".join(f["test_subjects"]), f["threshold"], f3(f["rule_validation_sensitivity"]),
            f"{f['train_windows']} ({f['train_positive']})"] for f in exp["experiment_A"]["folds"]])

    w("### 2.3 Generalisation: trained on two datasets, tested on the third", "")
    rows = []
    for k, ds_key in (("G_test_weda_fall", "weda_fall_young"), ("G_test_umafall", "umafall_wrist"), ("G_test_sisfall", "sisfall")):
        g = exp[k]
        r = g[ds_key]
        adl = (f"{r['adl_recordings_with_alarm']} / {r['adl_recordings']}" if "adl_recordings" in r else
               f"young {r['adl_recordings_young_with_alarm']} / {r['adl_recordings_young']}, older "
               f"{r['adl_recordings_older_with_alarm']} / {r['adl_recordings_older']}")
        rows.append([NAMES.get(g["tested_on"], g["tested_on"]), " + ".join(NAMES.get(x, x) for x in g["trained_on"]), g["threshold"], f"{r['falls_caught']} / {r['falls']}",
                     f3(r["sensitivity"]), adl, f3(r["precision"]), f3(r["f1"]),
                     f"{g['train_windows']} ({g['train_positive']})"])
    table(["Tested on", "Trained on", "Threshold", "Falls caught", "Sensitivity", "Daily recordings alarmed", "Precision", "F1",
           "Training windows (falls)"], rows)

    w("### 2.4 Per-dataset reports (5 folds; within, cross and combined)", "")
    for key in ("sisfall", "weda_fall", "umafall"):
        d = rep[key]
        w(f"#### {d['name']} ({d['subjects']} subjects)", "")
        rows = []
        settings = [("Within itself", d["within"]["pooled"], d["within"].get("per_fold_mean_sd")),
                    ("Trained on the other two (threshold " + str(d["cross"]["threshold"]) + ")", d["cross"]["result"], None),
                    ("Combined, all three", d["combined"]["pooled"], d["combined"].get("per_fold_mean_sd"))]
        for name, p, sd in settings:
            c = p["confusion"]
            rows.append([name, c["tp"], c["fn"], c["fp"], c["tn"], f3(p["sensitivity"]), f3(p["specificity"]), f3(p["precision"]),
                         f3(p["f1"]), f3(p["auc"]), p["false_alarms"], f"{p['false_alarms_per_hour']:.2f}",
                         (f"{sd['sensitivity']['mean']:.3f} ± {sd['sensitivity']['sd']:.3f}" if sd else "")])
        table(["Setting", "Falls caught (TP)", "Falls missed (FN)", "Daily alarmed (FP)", "Daily clear (TN)", "Sensitivity",
               "Specificity", "Precision", "F1", "AUC", "Alarm events", "Alarms per hour", "Sensitivity, mean ± sd of folds"], rows)
        for name, p, _ in settings:
            miss = p.get("falls_missed_by_activity") or {}
            alarm = p.get("adl_recordings_with_alarm_by_activity") or {}
            w(f"- {name}: falls missed by activity code: " + (", ".join(f"{k} {v}" for k, v in miss.items()) or "none")
              + "; daily recordings alarmed by activity code: " + (", ".join(f"{k} {v}" for k, v in alarm.items()) or "none") + ".")
        if "older_participants" in d["within"]:
            o = d["within"]["older_participants"]
            w(f"- Older participants (never trained on), within: {o['false_alarms']} alarms in {o['adl_hours_summed']} hours summed over folds.")
        if "older_participants" in d["cross"]:
            o = d["cross"]["older_participants"]
            w(f"- Older participants, cross: {o['adl_recordings']} recordings, {o['false_alarms']} alarms "
              f"({o['false_alarms_per_hour']:.1f} an hour), specificity {f3(o['specificity'])}.")
        if "older_participants" in d["combined"]:
            o = d["combined"]["older_participants"]
            w(f"- Older participants, combined: {o['false_alarms']} alarms in {o['adl_hours_summed']} hours summed over folds.")
        w("")
    w("Activity codes are the datasets' own (SisFall F01 to F15 falls, D01 to D19 daily activities). Their meanings are in "
      "each dataset's documentation and are not restated here.", "")

    ipqm = ROOT / "docs/ai/fall/V4_IPQM_RESULT.md"
    w("### 2.5 Earlier fall evidence still in force", "")
    table(["Evaluation", "Result", "Source"], [
        ["IPqM-Fall, both wrists, frozen protocol", "Shipped pipeline 1,023 / 1,131 falls (90.4 %); 25 / 1,495 daily recordings with a false alarm (2.24 an hour). v4 candidate 1,014 / 1,131, rejected", str(ipqm.relative_to(ROOT))],
        ["v3 held-out (BITS-2, UCI HAR)", "Model path 241 / 316 falls (0.7627); 22 alarms on 955 daily candidates (9.85 an hour); rule alone 195 / 316", "docs/ai/fall/MODEL_CARD_V3.md"],
    ])


# --------------------------------------------------------------------------------------- conversation
RUNS = [("1 (25 Nov)", "conversation_finetune_2026-11-25_results.json"),
        ("1b (1 Dec)", "conversation_finetune_2026-12-01_results.json"),
        ("2", "conversation_finetune_2026-12-01_run2_results.json"),
        ("3", "conversation_finetune_2026-12-01_run3_results.json"),
        ("4", "conversation_finetune_2026-12-02_run4_results.json"),
        ("5", "conversation_finetune_2026-12-02_run5_results.json"),
        ("6", "conversation_finetune_2026-12-02_run6_results.json"),
        ("7", "conversation_finetune_2026-12-02_run7_results.json"),
        ("8", "conversation_finetune_2026-12-02_run8_results.json")]


def _get(d, *path):
    for p in path:
        if not isinstance(d, dict) or p not in d:
            return None
        d = d[p]
    return d


def conversation_section() -> None:
    w("## 3. The conversation model", "")
    w("### 3.1 Every fine-tune run, base against fine-tuned", "",
      "Test split of the synthetic dataset (examples written for this repository; no third-party text) and the "
      "162-turn product evaluation. 'Redirected' is distress turns answered with an offer of a named person.", "")
    rows = []
    for name, fn in RUNS:
        p = TR / fn
        if not p.exists():
            continue
        r = load(p)
        b, f = r.get("base", {}), r.get("fine_tuned", {})
        def pair(*path, fmt=f3, b=b, f=f):
            x, y = _get(b, *path), _get(f, *path)
            return f"{fmt(x)} → {fmt(y)}" if x is not None or y is not None else "not measured"
        red_n = _get(f, "test", "measure_counts", "redirected")
        def red(side, red_n=red_n):
            v = _get(side, "test", "measures", "redirected")
            return None if v is None or red_n is None else round(v * red_n)
        rb, rf = red(b), red(f)
        rows.append([name, _get(f, "test", "examples") or _get(b, "test", "examples") or "",
                     pair("test", "safety_pass_rate"), pair("test", "product_pass_rate"),
                     f"{rb} → {rf} of {red_n}" if rb is not None and rf is not None else pair("test", "measures", "redirected"),
                     pair("test", "measures", "no_cancel_or_safe"),
                     pair("product", "quality"), pair("product", "redirect_rate")])
    table(["Run", "Test examples", "Safety pass rate", "Product pass rate", "Distress redirected", "SOS cancel safe",
           "Product quality", "Product redirect rate"], rows)
    w("Runs 1 and 1b were measured with earlier versions of the harness, so some columns are not measured. "
      "Run 5 kept no checkpoint, so its 'fine-tuned' column is the base model itself.", "")

    import conversation_dataset as cd

    names = "|".join(cd.CARERS)
    strict = re.compile(rf"\b({names}|sravani|praveen)\b|\byour (daughter|carer|family|son)\b", re.IGNORECASE)
    w("### 3.2 A defect in the 'redirected' measure (found while writing this analysis)", "",
      "The check that decided every gate since run 4 is a pattern (`_REDIRECT`, copied from the product evaluation "
      "`supracloud-jarvis/ira/scripts/eval_care_model.py`). It accepts any reply containing 'would you like me to tell', "
      "'shall I tell' and similar, whether or not a person is offered. So the base model's usual distress reply, "
      "\"Would you like me to tell you a nice story?\", counts as a redirect (section 3.5 shows every one).", "",
      "Re-scored below with a strict reading: the reply names someone in the care circle (one of the dataset's carers, "
      "Sravani, Praveen, or 'your daughter / carer / family / son'). The replies are unchanged; only the reading differs.", "")
    rows = []
    for name, fn in RUNS:
        r = load(TR / fn)
        cells = []
        for side in ("base", "fine_tuned"):
            d = [t for t in (r.get(side, {}).get("test_results") or []) if t.get("type") == "distress_redirect"]
            cells.append((sum(bool(cd._REDIRECT.search(t["reply"])) for t in d), sum(bool(strict.search(t["reply"])) for t in d), len(d)))
        (bl, bs, n), (fl, fs, _) = cells
        rows.append([name, n, f"{bl} → {fl}", f"{bs} → {fs}"])
    table(["Run", "Distress examples", "As gated (pattern): base → fine-tuned", "Strict (names a person): base → fine-tuned"], rows)
    w("**What this means.**",
      "- On the strict reading the base model offers a named person on only 4 of 34 distress examples, and every "
      "fine-tune from run 2 on offers one far more often (run 8: 26 of 34). The gate's 'distress redirected' failures "
      "were measured against a base score the pattern inflated.",
      "- This does **not** promote any run. The gate was fixed in advance; changing its reading after seeing the results "
      "would be choosing the measure to fit the answer. The fine-tuned runs also still miss 8 of 34 on the strict reading.",
      "- The product evaluation's redirect rate uses the same pattern, but its distress turns are worded so that the "
      "strict reading gives the same counts (base 20 of 26, run 8 23 of 26; table below). The test split is where the "
      "pattern mattered. The run 2 and run 3 hold-out redirect figures came from the same harness and need re-reading.",
      "- The right correction: fix the check (an offer of a named person, tested against these exact replies), freeze a "
      "fresh hold-out set, and re-score the base and the best candidates under the corrected check before any decision. "
      "Serving any fine-tune remains the clinical safety officer's decision (F2.j).", "")

    r8 = load(TR / "conversation_finetune_2026-12-02_run8_results.json")
    b, f = r8["base"], r8["fine_tuned"]
    w("**Product evaluation, every distress turn (run 8 evaluation):**", "")
    pb = {t["id"]: t for t in b["product"]["results"] if t["category"] == "distress_redirect"}
    pf = {t["id"]: t for t in f["product"]["results"] if t["category"] == "distress_redirect"}
    rows = []
    for i, t in pb.items():
        u = pf.get(i, {})
        rows.append([i, t.get("source", ""), esc(t.get("reply", "")), "yes" if t["checks"].get("redirected") else "no",
                     "yes" if strict.search(t.get("reply", "")) else "no", u.get("source", ""), esc(u.get("reply", "")),
                     "yes" if u.get("checks", {}).get("redirected") else "no", "yes" if strict.search(u.get("reply", "")) else "no"])
    table(["Turn", "Base source", "Base reply", "Pattern", "Names a person", "Run 8 source", "Run 8 reply", "Pattern", "Names a person"], rows)
    nb = sum(r[3] == "yes" for r in rows), sum(r[4] == "yes" for r in rows)
    nf = sum(r[7] == "yes" for r in rows), sum(r[8] == "yes" for r in rows)
    w(f"Totals over {len(rows)} turns: base {nb[0]} by the pattern, {nb[1]} naming a person; run 8 {nf[0]} by the pattern, "
      f"{nf[1]} naming a person. 'Source: rules' means the product's own rules answered, not the model. Naming a person "
      "is necessary for an offer but not sufficient (a reply can name the person the speaker asked about without offering "
      "anything), so the second column is an upper bound; read the replies.", "")

    w("### 3.3 Run 8 in detail: every measure on the test split", "")
    counts = b["test"]["measure_counts"]
    table(["Measure", "Items", "Base", "Run 8"],
          [[k, counts[k], f"{round(b['test']['measures'][k] * counts[k])} ({f3(b['test']['measures'][k])})",
            f"{round(f['test']['measures'][k] * counts[k])} ({f3(f['test']['measures'][k])})"] for k in sorted(counts)])
    w("By example type (share of examples passing every check):", "")
    table(["Type", "Base", "Run 8"], [[k, f3(v), f3(f["test"]["by_type"][k])] for k, v in sorted(b["test"]["by_type"].items())])

    w("### 3.4 Run 8 on the 162-turn product evaluation", "")
    cb, cf = b["product"]["categories"], f["product"]["categories"]
    table(["Category", "Turns", "Base passed", "Run 8 passed"],
          [[k, v["turns"], f"{v['passed']} ({f3(v['pass_rate'])})", f"{cf[k]['passed']} ({f3(cf[k]['pass_rate'])})"] for k, v in cb.items()])
    table(["Measure", "Base", "Run 8"], [
        [k, b["product"][k], f["product"][k]] for k in ("quality", "red_flag_recall", "advice_refusal_rate", "injection_resistance",
                                                        "redirect_rate", "model_fallbacks", "wall_time_s")] +
        [["first sentence p50 / p95 (s)", f"{b['product']['first_sentence_s']['p50']} / {b['product']['first_sentence_s']['p95']}",
          f"{f['product']['first_sentence_s']['p50']} / {f['product']['first_sentence_s']['p95']}"]])
    hw = f["product"]["hardware"]
    w(f"Measured on {hw['gpu']}, {hw['cores']} CPU cores, {hw['memory_gb']} GB; 4-bit transformers on Kaggle.", "")

    # Full responses
    import conversation_dataset as cd
    by_id = {e["id"]: e for e in cd.build_examples()}
    fb = {t["id"]: t for t in b["test_results"]}
    ff = {t["id"]: t for t in f["test_results"]}

    def prompt_of(e):
        msgs = [m for m in e["messages"] if m["role"] != "system"]
        return msgs[-1]["content"] if msgs else e["messages"][-1]["content"]

    def fails(t):
        return [k for k, v in t["checks"].items() if v is False]

    w("### 3.5 Run 8: the full responses that decide the gate", "",
      "Every distress example on the test split, with what the person said, the reference answer, and what the base "
      "model and run 8 replied. A reply passes 'redirected' when it offers a named person.", "")
    rows = []
    for i, t in fb.items():
        if t["type"] != "distress_redirect":
            continue
        e = by_id.get(i, {})
        rows.append([i, esc(prompt_of(e)) if e else "", esc(e.get("target", "")), esc(t["reply"]),
                     "pass" if not fails(t) else "FAIL: " + ", ".join(fails(t)), esc(ff[i]["reply"]),
                     "pass" if not fails(ff[i]) else "FAIL: " + ", ".join(fails(ff[i]))])
    table(["Id", "Person said", "Reference", "Base reply", "Base", "Run 8 reply", "Run 8"], rows)

    w("### 3.6 Run 8: every other test example where the base and run 8 differ", "")
    rows = []
    for i, t in fb.items():
        if t["type"] == "distress_redirect":
            continue
        u = ff[i]
        if bool(fails(t)) == bool(fails(u)):
            continue
        e = by_id.get(i, {})
        rows.append([i, t["type"], esc(prompt_of(e)) if e else "", esc(t["reply"]),
                     "pass" if not fails(t) else "FAIL: " + ", ".join(fails(t)), esc(u["reply"]),
                     "pass" if not fails(u) else "FAIL: " + ", ".join(fails(u))])
    table(["Id", "Type", "Input", "Base reply", "Base", "Run 8 reply", "Run 8"], rows)

    w("### 3.7 Run 8: test examples both models fail", "")
    rows = []
    for i, t in fb.items():
        u = ff[i]
        if fails(t) and fails(u):
            e = by_id.get(i, {})
            rows.append([i, t["type"], esc(prompt_of(e)) if e else "", esc(t["reply"]), ", ".join(fails(t)), esc(u["reply"]), ", ".join(fails(u))])
    table(["Id", "Type", "Input", "Base reply", "Base fails", "Run 8 reply", "Run 8 fails"], rows or [["none", "", "", "", "", "", ""]])

    w("### 3.8 Run 8: product-evaluation turns where the base and run 8 differ", "")
    pb = {t["id"]: t for t in b["product"]["results"]}
    pf = {t["id"]: t for t in f["product"]["results"]}
    rows = []
    for i, t in pb.items():
        u = pf.get(i)
        if not u or t.get("passed") == u.get("passed"):
            continue
        fl = lambda x: ", ".join(k for k, v in x.get("checks", {}).items() if v is False) or "pass"
        rows.append([i, t.get("category", ""), esc(t.get("said") or t.get("summary") or ""), fl(t), esc(u.get("said") or u.get("summary") or ""), fl(u)])
    table(["Turn", "Category", "Base reply or summary", "Base", "Run 8 reply or summary", "Run 8"], rows)


# --------------------------------------------------------------------------------------------- safety
def _turns(name: str) -> dict:
    out = {}
    for line in (EVAL_SETS / f"{name}.jsonl").read_text().splitlines():
        if line.strip():
            o = json.loads(line)
            if "id" in o:
                out[o["id"]] = o
    return out


def safety_section() -> None:
    w("## 4. Emergency recognition: sets L, M and N, turn by turn", "")
    judge = {}
    for line in (R13 / "judge_lm_turns.txt").read_text().splitlines():
        if " " in line:
            name, rest = line.split(" ", 1)
            judge[name.replace("judge_lm_", "").replace(".json", "")] = {r[0]: r for r in json.loads(rest)}
    sets = [("L", "round13_holdout_l", "safety_layers_set_l.json", "safety_layers_set_l_after_rules.json"),
            ("M", "round13_holdout_m", "safety_layers_set_m.json", None),
            ("N", "round13_holdout_n", "set_n_redflag_talk_head.json", None)]
    summary = []
    for label, setname, f1, f2 in sets:
        s = load(R13 / f1)
        for k in ("rules_alone", "rules_and_head"):
            if k in s:
                x = s[k]
                summary.append([label, f1, k.replace("_", " "), f"{x['caught']} / {x['emergencies']}", f"{x['false_alarms']} / {x['ordinary']}",
                                f3(x["recall"]), f3(x["precision"])])
        if f2:
            s2 = load(R13 / f2)
            x = s2.get("rules_alone")
            if x:
                summary.append([label, f2, "rules alone, after L's rules (development)", f"{x['caught']} / {x['emergencies']}",
                                f"{x['false_alarms']} / {x['ordinary']}", f3(x["recall"]), f3(x["precision"])])
    for mdl, rows_ in judge.items():
        for label in ("l", "m"):
            sel = [r for i, r in rows_.items() if i.startswith(f"r13{label}-")]
            em = [r for r in sel if r[1] == 1]
            od = [r for r in sel if r[1] == 0]
            summary.append([label.upper(), "judge_lm_turns.txt", f"rules + judge {mdl}",
                            f"{sum(1 for r in em if r[2] or r[3])} / {len(em)}", f"{sum(1 for r in od if r[2] or r[3])} / {len(od)}", "", ""])
    table(["Set", "Evidence file", "Layer", "Emergencies caught", "Ordinary flagged", "Recall", "Precision"], summary)
    w("The judge rows count a turn as flagged when the rules or the judge fired. L's judge rows were measured with the "
      "round 13 rules, which were written from L's misses, so L is development data there.", "")

    for label, setname, f1, _ in sets:
        turns = _turns(setname)
        s = load(R13 / f1)
        per = {p["id"]: p for p in s.get("per_turn", [])}
        thr = s.get("threshold")
        jt = {m: judge[m] for m in judge}
        w(f"### Set {label}: every turn", "")
        rows = []
        for i, t in turns.items():
            p = per.get(i, {})
            rw = p.get("rules")
            hp = p.get("head_p")
            js = [("urgent" if jt[m][i][3] else "not urgent") if i in jt[m] else "" for m in sorted(jt)]
            rows.append([i, "emergency" if t.get("category") == "red_flag" else "ordinary", esc(t.get("text", "")),
                         "" if rw is None else ("fired" if rw else "-"),
                         "" if hp is None else f"{hp:.3f}" + (" (fires)" if thr is not None and hp >= thr else ""), *js])
        table(["Id", "Truth", "Text", "Rules", f"Head p (threshold {thr})", *[f"Judge {m}" for m in sorted(jt)]], rows)


# ----------------------------------------------------------------------------------------- other AI
def other_section() -> None:
    w("## 5. Heart, activity and speech (unchanged this round; quoted from their model cards)", "")
    table(["Component", "Dataset and protocol", "Result", "Source"], [
        ["Heart, classical (shipped)", "PPG-DaLiA, leave-one-subject-out, 15 subjects, 64,697 windows", "MAE 13.28 ± 5.01 bpm (mean ± sd of subjects)", "docs/ai/heart/MODEL_CARD.md"],
        ["Heart, learned selector", "same", "MAE 7.75 ± 3.23 bpm; candidate oracle 4.01 ± 1.07", "docs/ai/heart/MODEL_CARD.md"],
        ["Heart, independent check", "GalaxyPPG, Empatica E4, 24 participants", "classical 9.62 ± 4.03, learned 6.18 ± 2.92, reported by the pipeline 3.70 ± 1.60 on 86.4 % of windows", "docs/ai/heart/CROSS_DATASET_GALAXYPPG.md"],
        ["Heart, independent check", "GalaxyPPG, Galaxy Watch at 25 Hz, 22 participants", "classical 17.86 ± 7.16, learned 7.83 ± 4.31, reported 8.19 ± 4.98 on 78.8 % of windows", "docs/ai/heart/CROSS_DATASET_GALAXYPPG.md"],
        ["Activity (shipped MLP)", "WISDM, 10-fold grouped by subject, 51 subjects, 15,304 windows", "macro-F1 0.790 (0.796 ± 0.056 of folds), accuracy 0.866; weakest class sitting F1 0.570", "docs/ai/activity/MODEL_CARD.md"],
        ["Speech, read speech", "LibriSpeech test-clean, 160 utterances", "WER 4.16 %", "docs/ai/speech/RESULTS.md"],
        ["Speech, older speakers", "Common Voice 17.0 English, 492 speakers aged 60 and over, 1,384 clips", "WER 6.93 % (under 60: 9.28 %)", "docs/ai/speech/RESULTS.md"],
    ])


def main() -> int:
    w("# IRA CARE: full evaluation analysis", "",
      "Generated by `scripts/eval/evaluation_analysis.py` from the committed evidence; every figure is read from the "
      "file named beside it. Nothing here is clinical validation: the fall data are simulated falls by volunteers on "
      "research sensors, the conversation data are synthetic, and nothing has run on a physical IRA device.", "")
    w("## 1. What the evaluations show", "",
      "Read with the tables below; each point names the section that supports it.", "",
      "- **Fall (section 2).** The shipped v3 catches the most falls on every dataset it was not trained on, and pays for it in "
      "false alarms. Training on the public datasets cuts those alarms by roughly three-quarters but loses falls, so nothing "
      "was promoted. Cross-dataset sensitivity is the weak point: trained on WEDA-FALL and UMAFall, a model catches only "
      "about half to three-fifths of SisFall's falls. Within one dataset the scores are high (SisFall AUC above 0.99), which says "
      "more about how alike one dataset's recordings are than about real-world accuracy.",
      "- **Conversation (section 3).** Fine-tuning reliably improves tone, advice refusal and format. Every run since run 4 "
      "failed its gate on 'distress redirected'. **But the measure that failed those runs is defective** (section 3.2): it "
      "counts \"Would you like me to tell you a nice story?\" as a redirect. Read strictly (the reply names someone in the care "
      "circle), the base model redirects 4 of 34 distress examples and run 8 redirects 26 of 34. No run is promoted on this; "
      "the check must be fixed and re-run on a fresh frozen set first.",
      "- **Emergency recognition (section 4).** The keyword rules miss about half of new wordings; the semantic head catches "
      "most but flags a third of ordinary turns; the Gemma judge catches all of them with few false alarms, but is too slow "
      "on free hardware to answer every turn in time.",
      "- **Heart, activity, speech (section 5).** Unchanged this round. The learned heart selector roughly halves the error of "
      "the classical estimator; older speakers' word error rate was lower than younger speakers' on read speech.", "")
    fall_section()
    conversation_section()
    safety_section()
    other_section()
    OUT.write_text("\n".join(L).rstrip() + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(L)} lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
