#!/usr/bin/env python3
"""Render docs/evaluation/<dataset>_report.md (and a PDF of each) from the summary of scripts/training/fall_reports.py.

    python3 scripts/eval/render_fall_reports.py --results docs/evidence/training/fall_reports_2026-12-01.json \
        --findings docs/evaluation/findings.json [--pdf]
    python3 scripts/eval/render_fall_reports.py --ipqm docs/ai/fall/ipqm_eval.json [--pdf]     # the IPqM-Fall appendix

Only aggregate numbers are rendered: no data, no raw signals, no participant identifiers. The findings for each
dataset are written by a person after reading the results (findings.json) and placed under their own heading.
PDF: pandoc (Markdown to HTML), then the preinstalled Chromium (HTML to PDF).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "evaluation"
AUTHORS = "Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom)"
PURPOSE = ("IRA CARE is an early-stage smartwatch care platform for older people who live independently: the watch "
           "reminds them of routines and medication, lets them ask for help, and alerts the people who look after them "
           "when it detects a possible fall. It is in development, has not been deployed to real users, and is not a "
           "medical device. This report describes how a wrist-worn fall-detection model behaves on {name}, as one input "
           "to that development. It is not a clinical validation.")
DATA = {
    "weda_fall": {
        "file": "WEDA-FALL_report",
        "version": "the first author's repository (https://github.com/joaojtmarques/WEDA-FALL) at commit "
                   "`39e3eff7c8dbd9d114ae59bbd0d9656932cd3576`; its ODC-By 1.0 LICENSE verified by SHA-256 "
                   "`11a6d83734845ad09d809667aa219857a5b985b28c258a2eebf5677668a6bd3b`",
        "sensors": "the Fitbit Sense on the wrist: accelerometer (m/s², converted to g), as the dataset's 50 Hz files; the "
                   "gyroscope is loaded (rad/s converted to deg/s) but the model does not use it",
        "subjects": "the 14 young participants (users 1-14: 8 fall types and 11 daily activities) for training and testing; "
                    "the 11 older participants (users 21-31, aged 77 to 95, daily activities only) as a separate evaluation "
                    "group that no model is trained on",
        "placement": "Wrist-worn, as the IRA CARE watch is.",
        "citation": "J. Marques and P. Moreno, \"Online Fall Detection Using Wrist Devices\", *Sensors* 2023, 23(3), 1146, "
                    "doi:10.3390/s23031146.\n\nContains information from WEDA-FALL, which is made available under the ODC "
                    "Attribution License.",
    },
    "umafall": {
        "file": "UMAFall_report",
        "version": "version 8 on figshare (doi:10.6084/m9.figshare.4214283.v8), the sensor-trace archive "
                   "`UMAFall_Dataset.zip`, SHA-256 `99b9705f8776165372521969576418cd62b7488ee8c82611b2f27d19a9175929` "
                   "(MD5 `5ea9f4cb6277272d2f5f3f94e8ed456f`, as figshare publishes it). The video archives were not "
                   "downloaded for this work",
        "sensors": "**only the wrist sensor** (the sensor each file's header names WRIST); every other body position is "
                   "ignored. Accelerometer in g; gyroscope loaded (deg/s) but not used by the model",
        "subjects": "every participant with wrist recordings; falls and daily activities as the dataset labels them",
        "placement": "Only the wrist sensor was used, to match the IRA CARE watch.",
        "citation": "E. Casilari, J. A. Santoyo-Ramón, \"UMAFall: Fall Detection Dataset (Universidad de Malaga)\", figshare, "
                    "2018, doi:10.6084/m9.figshare.4214283.v8.\n\nE. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García, "
                    "\"UMAFall: A Multisensor Dataset for the Research on Automatic Fall Detection\", *Procedia Computer "
                    "Science* 110 (2017) 32-39.",
    },
    "sisfall": {
        "file": "SisFall_report",
        "version": "the official release from the authors (its checksum, a zip SHA-256 or for an unpacked upload a manifest digest of every file, is recorded in docs/datasets/LICENCES.md)",
        "sensors": "the ADXL345 accelerometer (converted to g) and ITG3200 gyroscope (deg/s, not used by the model), with "
                   "the rate and conversion read from the release's Readme",
        "subjects": "all participants (young and older adults), with the dataset's own fall and activity codes",
        "placement": "SisFall is **waist-worn**; the IRA CARE watch is wrist-worn. The waist signals were used as they are "
                     "(no attempt to simulate a wrist), so this report measures how a wrist-oriented model behaves on "
                     "waist data, and what waist data adds when it is used to train one.",
        "citation": "A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, \"SisFall: A Fall and Movement Dataset\", *Sensors* 2017, "
                    "17(1), 198, doi:10.3390/s17010198.",
    },
}


def fmt(x, nd=3):
    return "–" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def ms(d):
    return "–" if not d else (f"{d['mean']:.3f} ± {d['sd']:.3f}" if d.get("sd") is not None else f"{d['mean']:.3f}")


def metrics_table(rows):
    out = ["| Evaluation | Sensitivity | Specificity | Precision | F1 | AUC | TP | FN | FP | TN |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for label, r in rows:
        c = r["confusion"]
        out.append(f"| {label} | {fmt(r['sensitivity'])} | {fmt(r['specificity'])} | {fmt(r['precision'])} | "
                   f"{fmt(r['f1'])} | {fmt(r['auc'])} | {c['tp']} | {c['fn']} | {c['fp']} | {c['tn']} |")
    return "\n".join(out)


def counts_table(rows):
    out = ["| Evaluation | Subjects tested | Fall recordings | Daily-activity recordings | Candidate windows in fall recordings | Candidate windows in daily activities | Daily-activity hours | False alarms | False alarms per hour |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for label, r in rows:
        out.append(f"| {label} | {r['subjects']} | {r['fall_recordings']} | {r['adl_recordings']} | "
                   f"{r['fall_recordings_candidate_windows']} | {r['adl_candidate_windows']} | {fmt(r['adl_hours'])} | "
                   f"{r['false_alarms']} | {fmt(r['false_alarms_per_hour'], 1)} |")
    return "\n".join(out)


def breakdown(label, r):
    miss = r["falls_missed_by_activity"] or {}
    fa = r["adl_recordings_with_alarm_by_activity"] or {}
    lines = [f"**{label}**", "",
             "Falls missed, by the dataset's fall code (missed / recordings): " +
             (", ".join(f"{a} {v}" for a, v in sorted(miss.items(), key=lambda kv: -int(kv[1].split('/')[0]))) or "none"),
             "",
             "Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): " +
             (", ".join(f"{a} {v}" for a, v in sorted(fa.items(), key=lambda kv: -int(kv[1].split('/')[0]))) or "none")]
    return "\n".join(lines)


def render(key, rep, meta, findings, date):
    d = DATA[key]
    name = rep["name"]
    w = rep["within"]
    rows = [("Within-dataset, 5 folds (pooled)", w["pooled"])]
    if "cross" in rep:
        rows.append((f"Cross-dataset: trained on {' + '.join(rep['cross']['trained_on'])}", rep["cross"]["result"]))
    if "combined" in rep:
        rows.append(("Combined model, 5 folds (pooled)", rep["combined"]["pooled"]))
    interim = (not meta["sisfall_present"]) and key != "sisfall"
    s = [f"# IRA CARE – Evaluation of a wrist-worn fall-detection model on {name}", "",
         f"{date}. {AUTHORS}.", "",
         "## 1. Purpose", "", PURPOSE.format(name=name), ""]
    if interim:
        s += ["> **Interim report.** SisFall is not yet in these runs. The cross-dataset model is trained on the other "
              "available dataset only, and the combined model on the two available datasets. Both are re-run with all "
              "three datasets once SisFall is prepared, and the figures here will change.", ""]
    s += ["## 2. Data used", "",
          f"- **Dataset:** {name}, {d['version']}.",
          f"- **Subjects:** {d['subjects']}.",
          f"- **Sensors:** {d['sensors']}.",
          f"- **Placement:** {d['placement']}",
          f"- **Preprocessing:** resampled to {meta['rate_hz']} Hz by linear interpolation (the IRA CARE watch's fall-model "
          f"rate); acceleration in g; {meta['window_s']:.0f} s windows aligned at the peak of each candidate impact (the "
          f"first sample at or above {meta['candidate_g']} g, the watch's own candidate level); labels fall / daily "
          "activity with the dataset's own activity code.", "",
          "## 3. Method", "",
          "- **Model:** the IRA CARE watch's fall-model architecture: a small 1-D convolutional network (three convolution "
          "layers of 16, 32 and 32 filters, a 16-unit dense layer and one output: 6,705 parameters) on the x, y and z "
          "acceleration and its magnitude in a 4 s window. It is trained from scratch here. The model shipped in the "
          "watch is a different instance of this architecture, trained on other data, and is not changed by this work.",
          f"- **Training:** Adam, learning rate 0.001, {meta['epochs']} epochs, batch 128; falls augmented by random "
          "rotation and small time shifts; classes weighted by their counts. "
          f"Seed {meta['seed']}.",
          "- **Threshold:** chosen on validation subjects held out of each training set (never on test data): the highest "
          "threshold at which the validation falls are caught at least as often as the watch's rule-based detector catches "
          "them, plus 0.05, capped at 0.95. No hyperparameter was tuned on test data.",
          "- **Splits:** subject-wise only: no person is in both the training and the test data of any model.",
          "- **Evaluations:**",
          "  1. *within-dataset*: 5-fold subject-wise cross-validation on this dataset alone;",
          "  2. *cross-dataset*: trained on the other datasets, tested on all of this one;",
          "  3. *combined*: trained on the other datasets plus this dataset's training subjects, tested on its held-out "
          "subjects (5 folds).",
          "- **Scoring, per recording:** a fall recording is caught when an alarm falls in the annotated fall (WEDA-FALL, "
          "with 1 s either side) or anywhere in the recording (UMAFall, SisFall). A daily-activity recording with any "
          "alarm is a false positive. AUC uses each recording's highest model score. Detection latency is not measured: "
          "recordings are scored whole.", "",
          "## 4. Results", "",
          "**Per-fold mean ± standard deviation (within-dataset):** "
          f"sensitivity {ms(w['per_fold_mean_sd']['sensitivity'])}, specificity {ms(w['per_fold_mean_sd']['specificity'])}, "
          f"precision {ms(w['per_fold_mean_sd']['precision'])}, F1 {ms(w['per_fold_mean_sd']['f1'])}, "
          f"AUC {ms(w['per_fold_mean_sd']['auc'])}."]
    if "combined" in rep:
        c = rep["combined"]["per_fold_mean_sd"]
        s += ["", "**Per-fold mean ± standard deviation (combined):** "
              f"sensitivity {ms(c['sensitivity'])}, specificity {ms(c['specificity'])}, precision {ms(c['precision'])}, "
              f"F1 {ms(c['f1'])}, AUC {ms(c['auc'])}."]
    s += ["", "**Pooled results and confusion matrices** (counts of recordings; a fall caught is a true positive):", "",
          metrics_table(rows), "", counts_table(rows), ""]
    if key == "weda_fall":
        o = [("Within-dataset (5 fold models, summed)", w.get("older_participants")),
             ("Cross-dataset", (rep.get("cross") or {}).get("older_participants")),
             ("Combined (5 fold models, summed)", (rep.get("combined") or {}).get("older_participants"))]
        s += ["**Older participants' daily activities** (never trained on):", "",
              "| Model | False alarms | Hours of daily activity | False alarms per hour |", "| --- | --- | --- | --- |"]
        for label, r in o:
            if r:
                hrs = r.get("adl_hours_summed", r.get("adl_hours"))
                s.append(f"| {label} | {r['false_alarms']} | {fmt(hrs)} | {fmt(r['false_alarms'] / hrs if hrs else None, 1)} |")
        s.append("")
    s += ["**Per-activity breakdown** (the dataset's own codes):", ""]
    for label, r in rows:
        s += [breakdown(label, r), ""]
    s += ["## 5. Findings", ""] + [f"- {f}" for f in findings] + ["",
          "## 6. Limitations", "",
          "- The falls are simulated by volunteers onto a mattress, in laboratory conditions. They are not real falls of "
          "older people, and real falls differ in how they start, how hard they land and what follows.",
          "- Sensors and placement differ between datasets and from the IRA CARE watch: device, sampling rate, axes, range "
          "and body position.",
          "- Recordings are short and scored whole; a day of real wear contains far more ordinary movement than these "
          "recordings, so false-alarm rates here are not a day-long rate.",
          "- No real-world validation has been done. These results do not show that the product detects falls in use.", "",
          "## 7. Attribution", "", d["citation"], ""]
    return "\n".join(s)


IPQM = {
    "file": "IPqM-Fall_report",
    "citation": "Torkst, Soares, Bezerra, Rangel, Brandão, Venturini, Oliveira, \"IPqM-Fall: Multi-Sensor Wearable Dataset for "
                "Military Activities and Falls\", Zenodo, doi:10.5281/zenodo.20431609, CC BY 4.0.",
}


def render_ipqm(ev: dict, proto: dict, date: str) -> str:
    """Appendix D: the shipped pipeline and the frozen v4 candidate on IPqM-Fall (docs/ai/fall/ipqm_eval.json)."""
    sh, v4 = ev["shipped"], ev["v4"]
    name = "IPqM-Fall"
    def share(a, b):
        return f"{a:,} / {b:,} ({a / b:.3f})" if b else "–"
    def pair_rows(block, label_key=None):
        rows = []
        for k in sorted(block, key=lambda x: (int(x) if str(x).isdigit() else 0, str(x))):
            a, b = block[k]["shipped"], block[k]["v4"]
            rows.append(f"| {label_key(k) if label_key else k} | {share(a['falls_caught'], a['fall_recordings'])} | "
                        f"{share(b['falls_caught'], b['fall_recordings'])} | {a['adl_false_alarms']} / {a['adl_recordings']} | "
                        f"{b['adl_false_alarms']} / {b['adl_recordings']} | {a['mo_false_alarms']} / {a['mo_recordings']} | "
                        f"{b['mo_false_alarms']} / {b['mo_recordings']} |")
        return ["| Group | Falls caught, shipped | Falls caught, v4 | Daily alarms, shipped | Daily alarms, v4 | "
                "Military-operation alarms, shipped | Military-operation alarms, v4 |", "| --- | --- | --- | --- | --- | --- | --- |"] + rows
    ds = proto["dataset"]
    s = [f"# IRA CARE – Evaluation of the shipped fall pipeline and the v4 candidate on {name}", "",
         f"{date}. {AUTHORS}.", "",
         "## 1. Purpose", "", PURPOSE.format(name=name), "",
         "This dataset was the frozen hold-out for the v4 candidate gate (D-119): the protocol was written before any IRA CARE "
         "detector was run on it, and the evaluation was run once. It is also the first measurement of the shipped pipeline "
         "on a Galaxy Watch 4, the watch model IRA CARE builds on, worn on both wrists.", "",
         "## 2. Data used", "",
         f"- **Dataset:** {ds['name']}, {ds['record']} (doi:{ds['doi']}), {ds['version_used']}; archive SHA-256 `{ds['sha256']}`, "
         f"MD5 `{ds['md5']}`; {ds['kept']}.",
         f"- **Subjects:** {proto['what_the_data_is']['participants']}.",
         f"- **Devices and signal:** {proto['what_the_data_is']['devices']}; {proto['what_the_data_is']['signal']}; gravity "
         f"{proto['what_the_data_is']['gravity'].split(':')[0].lower()}.",
         f"- **Labels:** {proto['what_the_data_is']['labels']}.",
         f"- **Ethics (as published):** {ds['ethics']}.",
         f"- **Recordings scored:** {ev['recordings']:,} wrist recordings; {sh['fall_recordings']:,} falls, {sh['adl_recordings']:,} daily "
         f"activities, {sh['mo_recordings']:,} military operations.", "",
         "## 3. Method", "",
         f"- **Protocol:** `{ev['protocol']}`, frozen before the run; {ev['what']}.",
         f"- **Shipped pipeline:** the watch's rule detector and fall model v3 (TFLite SHA-256 `{ev['model']['tflite_sha256'][:12]}…`, "
         f"runtime {ev['model']['runtime']}) at the D-115 setting, replayed over each recording.",
         f"- **v4 candidate:** a six-feature logistic gate on top of the shipped pipeline ({', '.join(ev['gate']['features'])}; "
         f"threshold {ev['gate']['threshold']:.3f}; hard rule: {ev['gate']['hard_rule']}), frozen before this run.",
         "- **Promotion gate:** v4 must lose no fall the shipped pipeline catches and raise fewer daily-activity false alarms.",
         "- **Scoring, per recording:** a fall recording is caught when any alarm falls in it; a daily-activity or military-operation "
         "recording with any alarm counts as an alarm. False alarms per hour are over the recordings' own duration.", "",
         "## 4. Results", "",
         "| | Shipped pipeline | v4 candidate |", "| --- | --- | --- |",
         f"| Falls caught | {share(sh['falls_caught'], sh['fall_recordings'])} | {share(v4['falls_caught'], v4['fall_recordings'])} |",
         f"| Daily-activity recordings with a false alarm | {sh['adl_false_alarms']} / {sh['adl_recordings']:,} ({sh['adl_false_alarms_per_hour']} / h) | "
         f"{v4['adl_false_alarms']} / {v4['adl_recordings']:,} ({v4['adl_false_alarms_per_hour']} / h) |",
         f"| Military-operation recordings with an alarm | {sh['mo_false_alarms']} / {sh['mo_recordings']} | {v4['mo_false_alarms']} / {v4['mo_recordings']} |",
         f"| Promotion gate | – | no fall lost: {ev['promotion_gate']['no_fall_lost']}; fewer daily false alarms: "
         f"{ev['promotion_gate']['fewer_adl_false_alarms']}; **passed: {ev['promotion_gate']['passed']}** |", "",
         f"**Falls the v4 candidate lost** ({len(ev['falls_lost_by_v4'])}): " +
         ", ".join(f"participant {f['participant']} {f['wrist'].lower()} {f['code']}" for f in ev["falls_lost_by_v4"]) + ".", "",
         "**Per wrist:**", ""] + pair_rows(ev["per_wrist"], lambda k: k.title()) + ["",
         "**Armed (carrying a rifle) and unarmed:**", ""] + pair_rows(ev["armed"], lambda k: "armed" if k == "True" else "unarmed") + ["",
         "**Per participant** (the dataset's own IDs; both wrists):", ""] + pair_rows(ev["per_participant"], lambda k: f"ID{k}") + ["",
         "**Per activity code** (the dataset's own codes):", ""] + pair_rows(ev["per_code"]) + ["",
         "## 5. Findings", "",
         f"- The shipped pipeline caught {share(sh['falls_caught'], sh['fall_recordings'])} falls on a watch of the same model as the product's, "
         f"on wrists it never trained on, with {sh['adl_false_alarms_per_hour']} false alarms an hour of daily-activity recording.",
         f"- v4 cut daily false alarms from {sh['adl_false_alarms']} to {v4['adl_false_alarms']} recordings but lost {len(ev['falls_lost_by_v4'])} falls the "
         "shipped pipeline caught, so it failed the gate and was rejected (D-119, `docs/ai/fall/V4_IPQM_RESULT.md`, `V4_LIMITS.md`).",
         f"- Military-operation recordings (running, crawling, jumping with equipment) alarm often ({sh['mo_false_alarms']} of {sh['mo_recordings']}); "
         "they are not daily activities of the people IRA CARE serves and are reported separately.", "",
         "## 6. Limitations", ""] + [f"- {l}." for l in ev["limits"]] + [
         "- Falls are simulated in a test setting; no real fall of an older person is measured.",
         f"- The run took {ev['seconds_to_run']} s on a build machine, not on a watch; no watch latency is measured.", "",
         "## 7. Attribution", "", IPQM["citation"], ""]
    return "\n".join(s)


def to_pdf(md: Path) -> Path:
    html = md.with_suffix(".html")
    css = ("body{font-family:Helvetica,Arial,sans-serif;font-size:10.5pt;line-height:1.4;max-width:17cm;margin:auto}"
           "table{border-collapse:collapse;font-size:8.5pt;margin:6px 0}td,th{border:1px solid #999;padding:3px 5px}"
           "h1{font-size:17pt}h2{font-size:13pt;margin-top:16px}blockquote{border-left:3px solid #999;margin:8px 0;"
           "padding:2px 10px;color:#333}")
    subprocess.run(["pandoc", str(md), "-f", "gfm", "-t", "html5", "-s", "--metadata", f"pagetitle={md.stem}",
                    "-V", f"header-includes=<style>{css}</style>", "-o", str(html)], check=True)
    pdf = md.with_suffix(".pdf")
    script = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage();"
              f"await p.goto('file://{html}');await p.pdf({{path:'{pdf}',format:'A4',margin:{{top:'15mm',bottom:'15mm',"
              "left:'12mm',right:'12mm'}});await b.close();})();")
    subprocess.run(["node", "-e", script], check=True)
    html.unlink()
    return pdf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, help="fall_reports evidence (renders WEDA-FALL, UMAFall, SisFall)")
    ap.add_argument("--findings", type=Path, help="findings.json for --results")
    ap.add_argument("--ipqm", type=Path, help="docs/ai/fall/ipqm_eval.json (renders the IPqM-Fall appendix)")
    ap.add_argument("--date", default="1 December 2026")
    ap.add_argument("--pdf", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.ipqm:
        ev = json.loads(args.ipqm.read_text())
        proto = json.loads((ROOT / ev["protocol"]).read_text())
        md = OUT / f"{IPQM['file']}.md"
        md.write_text(render_ipqm(ev, proto, args.date), encoding="utf-8")
        print(md)
        if args.pdf:
            print(to_pdf(md))
    if not args.results:
        return 0
    if not args.findings:
        ap.error("--findings is required with --results")
    res = json.loads(args.results.read_text())
    res = res.get("metrics", res)
    findings = json.loads(args.findings.read_text())
    for key in ("weda_fall", "umafall", "sisfall"):
        if key not in res:
            continue
        md = OUT / f"{DATA[key]['file']}.md"
        md.write_text(render(key, res[key], res["meta"], findings.get(key, []), args.date), encoding="utf-8")
        print(md)
        if args.pdf:
            print(to_pdf(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
