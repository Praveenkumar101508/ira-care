# IRA CARE Consolidated Fall Model Training and Evaluation Report

4 December 2026. Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom).

> IRA CARE is an early-stage smartwatch care platform for older people who live independently. It is in development, has not been deployed to real users, and is **not a medical device**. Nothing in this report is a clinical validation, an independent peer review or a statement of commercial readiness. Every figure is a measurement on recorded research datasets of simulated falls, reported exactly as measured.

## Executive summary

- **The shipped fall model is v3**: a 6,705-parameter one-dimensional convolutional network in an 18,216-byte TensorFlow Lite file, trained on BITS-2 (wrist) with UCI HAR negatives, run on the watch at a 1.6 g candidate level and threshold 0.9 (D-115). It has not changed in this programme.
- **On its own held-out participants** the v3 model path caught 241 / 316 (0.763) falls against the rule detector's 195 / 316 (0.617), with 9.85 alarms an hour of daily activity against 52.84.
- **On four independent datasets it never trained on**, the shipped pipeline caught 347 / 350 (0.991) WEDA-FALL falls, 199 / 208 (0.957) UMAFall wrist falls, 1,613 / 1,798 (0.897) SisFall falls (waist sensor) and 1,023 / 1,131 (0.905) IPqM-Fall wrist falls. Its false-alarm rate on recorded daily activity ranges from 2.2 an hour (IPqM-Fall) to 86.9 an hour (WEDA-FALL's older adults).
- **Every retrained candidate cut false alarms by losing falls.** Candidates A, B and C (3 December), v4 on IPqM-Fall (D-119) and the bounded candidate round below were each measured against the promotion rule (lose no fall the shipped pipeline catches, and raise fewer false alarms) and none met it; the candidate round's own verdict is in section 5.6.
- **What is measured here is laboratory recordings of simulated falls**, mostly by young volunteers. No real fall of an older person, no wear in a home and no watch of the product's own has been measured. Those are future physical-validation requirements, not results.

## 1. Purpose and scope

This report consolidates every fall-model training and evaluation result recorded in the repository up to 4 December 2026, from the versioned evidence files listed in section 9. It replaces no earlier report: the per-dataset reports (appendices A to D), the model cards and the decision records stay as written and are cited. The companion *IRA CARE Fall Model Safety and Release Decision Report* draws the release decision from the same evidence.

## 2. Datasets and licences

| Dataset | Sensor and placement | Participants | Recordings used | Licence | Use here |
| --- | --- | --- | --- | --- | --- |
| BITS-2 (Zenodo 10013090) | MPU6500, left wrist | 40 volunteers (user1 excluded) | 316 falls, 955 daily candidates | CC BY 4.0 | v3 training and its held-out gate |
| UCI HAR (UCI 240) | phone, waist | 30 | daily-activity windows only | CC BY 4.0 | v3 negatives; cross-dataset negatives |
| WEDA-FALL | Fitbit Sense, wrist | 14 young, 11 older (daily activities only) | 969 (refused: 2) | ODC-By 1.0 (author's written confirmation) | experiments, reports, shipped-model reference |
| UMAFall v8 | wrist sensor only | 19 | 744 (unit mismatch refused: 2) | CC BY 4.0 (author's written confirmation) | experiments, reports, shipped-model reference |
| SisFall (official release) | ADXL345, waist | 38 (young and older) | 4505 | CC BY 2.5 (author's written confirmation) | experiments A and G, reports, shipped-model reference |
| IPqM-Fall (Zenodo 20431609) | Galaxy Watch 4, both wrists | 15 military personnel | 3231 wrist recordings | CC BY 4.0 (Zenodo metadata, read 1 December 2026) | frozen hold-out for v4 (D-119); shipped-pipeline reference |

Licence conditions, confirmations and handling rules: `docs/datasets/LICENCES.md`; IPqM-Fall's frozen protocol: `docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json`. The one further dataset considered on 1 December 2026 is not licence-cleared and is not used (`docs/datasets/LICENCES.md`). No dataset is committed to the repository; every job fetches it afresh and verifies its digest.

## 3. The shipped model

![Architecture](figures/fall_architecture.png)

- **Input:** a 200-sample window at 50 Hz of ax, ay, az and |a| in g, standardised with the training mean and standard deviation stored in the model file.
- **Design (fixed before any held-out result):** model at or above the fold threshold; no 20 s stillness requirement; the watch's countdown asks first; threshold rule: per fold, the highest threshold at which validation falls are caught at least as often as the rule plus 0.05.
- **Watch setting (D-115):** candidate 1.6 g, threshold 0.9, chosen on Erciyes development data and confirmed once on held-out data (`docs/ai/fall/LOWIMPACT_CANDIDATE.md`).
- **File:** 18,216 bytes, 6,705 parameters; TensorFlow Lite agrees with Keras on 200/200 windows; two full training runs gave a byte-identical file (`docs/ai/fall/MODEL_CARD_V3.md`).

**Held-out gate on BITS-2** (`docs/ai/fall/results_v3.json`):

| Detector | Falls caught | Sensitivity | Alarms on daily activity | Alarms per hour | Precision |
| --- | --- | --- | --- | --- | --- |
| Rule detector (2.5 g, 20 s still) | 195 / 316 | 0.6171 | 118 of 1075 events | 52.84 | 0.623 |
| v3 model path | 241 / 316 | 0.7627 | 22 of 955 candidates | 9.85 | 0.9163 |

Falls caught by both 175, by v3 only 66, by the rule only 20, by neither 55. Cross-dataset negatives: 0/5847 UCI HAR windows flagged.

## 4. Method of the 3 December evaluations

- **Participant folds** are fixed in advance and committed: `split_manifest_experiments.json` (7 folds, digest `0b182cac2cfe…`) and `split_manifest_reports.json` (5 folds, digest `0a0ea164a0ae…`). No participant is in both the training and the test data of any model.
- **Seeds:** one seed per dataset, setting, fold and training stage, derived from the base seed and those names (`scripts/training/fall_repro.py`); the 3 December runs quoted in section 5 predate this correction and drew folds and weights from one random generator shared by the whole run, so a result depends on what ran before it (`docs/ai/fall/REPRODUCIBILITY.md`).
- **Training:** Adam 0.001, batch 128, class weights, rotation and time-shift augmentation of falls. The 3 December runs trained 12 epochs; the candidate round trains with a 50-epoch budget and early stopping on the validation participants' loss, keeping the best epoch.
- **Thresholds, frozen before any test recording is scored:** the rule-matching chooser (the highest threshold at which validation falls are caught at least as often as the rule detector, plus 0.05, capped at 0.95) and, in the candidate round, a second operating point matched to the shipped v3's sensitivity on the same validation falls.
- **Scoring is per recording:** a fall recording is caught if any alarm falls in it (WEDA-FALL: within 1 s of the annotated fall); a daily-activity recording with any alarm is a false positive; candidate impacts at 1.6 g. Detection latency within a recording is not measured.
- **ROC and precision-recall curves are not drawn.** The evidence files hold each setting's AUC and the validation score quantiles, not per-recording scores: the data never enters the repository and the jobs record summaries only. AUC is reported in every table where it was computed.

## 5. Results

### 5.1 The shipped pipeline on the datasets it never trained on

![False alarm rates](figures/fall_false_alarm_rates.png)

| Dataset | Falls caught | Sensitivity | Daily recordings with an alarm | Specificity | Precision | F1 | False alarms / h |
| --- | --- | --- | --- | --- | --- | --- | --- |
| WEDA-FALL, young | 347 / 350 (0.991) | 0.9914 | 128 / 462 | 0.7229 | 0.7305 | 0.8412 | 78.5 |
| WEDA-FALL, older adults (no falls recorded) | – | – | 36 / 157 | – | – | – | 86.9 |
| UMAFall, wrist | 199 / 208 (0.957) | 0.9567 | 54 / 536 | 0.8993 | 0.7866 | 0.8633 | 32.6 |
| SisFall, young (waist) | 1,613 / 1,798 (0.897) | 0.8971 | 260 / 1809 | 0.8563 | 0.8612 | 0.8788 | 32.0 |
| SisFall, older adults (waist, no falls) | – | – | 21 / 898 | – | – | – | 4.2 |
| IPqM-Fall, both wrists (full pipeline) | 1,023 / 1,131 (0.905) | 0.905 | 25 / 1495 | 0.983 | – | – | 2.2 |

### 5.2 Retrained candidates A, B and C against the shipped v3, same held-out people

![Candidates](figures/fall_candidates_vs_shipped.png)

| Model | WEDA-FALL falls caught | WEDA daily alarmed | WEDA alarms / h | WEDA older adults / h | UMAFall falls caught | UMAFall daily alarmed | UMAFall alarms / h |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Shipped v3 | 347 / 350 (0.991) | 128 / 462 | 78.5 | 86.9 | 199 / 208 (0.957) | 54 / 536 | 32.6 |
| A: SisFall + UMAFall + WEDA-FALL | 312 / 350 (0.891) | 32 / 462 | 18.2 | 5.8 | 187 / 208 (0.899) | 14 / 536 | 6.3 |
| B: UMAFall + WEDA-FALL | 321 / 350 (0.917) | 29 / 462 | 16.5 | 1.5 | 178 / 208 (0.856) | 8 / 536 | 3.6 |
| C: WEDA-FALL only | 275 / 350 (0.786) | 12 / 462 | 6.8 | 0.0 | 137 / 208 (0.659) | 15 / 536 | 7.7 |

Seed 20261201, 7 participant folds, 12 epochs; every fold of A, B and C chose the threshold ceiling 0.95 (`docs/ai/fall/REPRODUCIBILITY.md` explains why). Decision: no candidate promoted (`docs/evaluation/SISFALL_EXPERIMENTS.md`).

### 5.3 Generalisation: trained on two datasets, tested on the third

| Tested on | Trained on | Threshold | Falls caught | Daily recordings alarmed | Precision | F1 | Training windows (falls) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| weda_fall | sisfall + umafall | 0.05 | 335 / 350 (0.957) | 180 / 462 | 0.6505 | 0.7746 | 44,520 (23,172) |
| umafall | sisfall + weda_fall | 0.95 | 186 / 208 (0.894) | 27 / 536 | 0.8732 | 0.8836 | 47,292 (24,876) |
| sisfall | umafall + weda_fall | 0.95 | 1,058 / 1,798 (0.588) | young 127 / 1809, older 3 / 898 | 0.8928 | 0.7094 | 15,428 (6,696) |

A wrist model trained on two datasets catches about half of SisFall's waist-sensor falls, and the WEDA-FALL generalisation model's threshold fell to the 0.05 floor. Cross-device generalisation is the main open risk.

### 5.4 Per-dataset reports: within, cross and combined (5 folds)

![Cross-dataset](figures/fall_cross_dataset.png)

![Confusion matrices](figures/fall_confusion_matrices.png)

| Dataset | Setting | TP | FN | FP | TN | Sens. | Spec. | Prec. | F1 | AUC | Alarm events | Alarms / h | Sens. mean ± sd of folds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WEDA-FALL | within itself | 294 | 56 | 11 | 451 | 0.84 | 0.9762 | 0.9639 | 0.8977 | 0.9794 | 11 | 6.26 | 0.835 ± 0.073 |
| WEDA-FALL | trained on the other two (thr 0.81) | 293 | 57 | 50 | 412 | 0.8371 | 0.8918 | 0.8542 | 0.8456 | 0.9441 | 51 | 29.01 | – |
| WEDA-FALL | combined | 283 | 67 | 20 | 442 | 0.8086 | 0.9567 | 0.934 | 0.8668 | 0.9739 | 20 | 11.38 | 0.813 ± 0.069 |
| UMAFall | within itself | 199 | 9 | 35 | 501 | 0.9567 | 0.9347 | 0.8504 | 0.9005 | 0.9839 | 36 | 16.32 | 0.952 ± 0.066 |
| UMAFall | trained on the other two (thr 0.95) | 193 | 15 | 53 | 483 | 0.9279 | 0.9011 | 0.7846 | 0.8502 | 0.9677 | 65 | 29.47 | – |
| UMAFall | combined | 195 | 13 | 36 | 500 | 0.9375 | 0.9328 | 0.8442 | 0.8884 | 0.9784 | 42 | 19.04 | 0.916 ± 0.086 |
| SisFall | within itself | 1741 | 57 | 143 | 2564 | 0.9683 | 0.9472 | 0.9241 | 0.9457 | 0.995 | 165 | 11.35 | 0.965 ± 0.038 |
| SisFall | trained on the other two (thr 0.95) | 940 | 858 | 87 | 2620 | 0.5228 | 0.9679 | 0.9153 | 0.6655 | 0.9254 | 126 | 8.67 | – |
| SisFall | combined | 1717 | 81 | 49 | 2658 | 0.9549 | 0.9819 | 0.9723 | 0.9635 | 0.9973 | 49 | 3.37 | 0.956 ± 0.033 |

Seed 20261202, 5 folds, 12 epochs, 4 s windows. WEDA-FALL's older participants: within 0 alarms in 2.36 h summed over folds; cross 8 of 157 recordings; combined 15 alarms. Per-activity breakdowns are in appendices A to C.

**Historical runs kept as measured.** The 1 December run (no SisFall) and the 2 December run (UMAFall's corrected archive) are `fall_reports_2026-12-01.json` and `fall_reports_2026-12-02_corrected.json`. UMAFall within itself moved from 176 / 208 falls and 7 alarms on 2 December to 199 / 208 and 36 on 3 December with the same archive and method, which exposed the shared random-state defect fixed by `fall_repro.py` (`docs/ai/fall/REPRODUCIBILITY.md`).

### 5.5 IPqM-Fall: the frozen hold-out for v4, and the shipped pipeline's first unseen-watch test

![IPqM-Fall](figures/fall_ipqm_per_participant.png)

| Wrist recordings | Shipped pipeline | v4 candidate |
| --- | --- | --- |
| Falls caught | 1,023 / 1,131 (0.905) | 1,014 / 1,131 (0.897) |
| Daily-activity recordings with a false alarm | 25 / 1495 (2.24 / h) | 21 / 1495 (1.88 / h) |
| Military-operation recordings with an alarm | 171 / 605 | 149 / 605 |
| Left wrist falls caught | 499 / 562 (0.888) | 493 / 562 (0.877) |
| Right wrist falls caught | 524 / 569 (0.921) | 521 / 569 (0.916) |
| Armed (rifle) falls caught | 390 / 472 (0.826) | 390 / 472 (0.826) |
| Promotion gate | – | failed: no_fall_lost False, fewer_adl_false_alarms True, passed False |

v4 lost 9 falls the shipped pipeline caught, every one a fall where the wrist kept moving after the impact (`docs/ai/fall/V4_LIMITS.md`). Rejected, D-119. Limits recorded with the run: 15 young military personnel, not older adults: no elderly-care validation is claimed; falls performed on purpose in a test setting; 90 Hz resampled to 50 Hz without an anti-alias filter.

### 5.6 The bounded candidate round (3 December 2026)

Candidates: v3_arch, cnn_wide, tcn, cnn_gru, multiscale; seeds s1, s2, s3, s4, s5, screen; settings A, B (B: wrist only, UMAFall + WEDA-FALL; A: wrist + SisFall). Evidence: docs/evidence/training/fall_candidates_2026-12-03_screening.json, docs/evidence/training/fall_candidates_2026-12-03_shortlist.json.

| Candidate | Seed | Setting, threshold | WEDA-FALL falls caught | WEDA daily alarmed | WEDA older adults /h | UMAFall falls caught | UMAFall daily alarmed | Parameters | TFLite bytes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Shipped v3 (BITS-2 + UCI HAR) | – | – | 347 / 350 (0.991) | 128 / 462 | 86.9 | 199 / 208 (0.957) | 54 / 536 | – | – |
| v3_arch | screen | B, rule-matching | 310 / 350 (0.886) | 15 / 462 | 1.5 | 174 / 208 (0.837) | 4 / 536 | 6,705 | 32,480 |
|  | screen | B, matched to v3 | 343 / 350 (0.980) | 55 / 462 | 10.0 | 195 / 208 (0.938) | 24 / 536 | 6,705 | 32,480 |
| cnn_wide | screen | B, rule-matching | 313 / 350 (0.894) | 21 / 462 | 0.6 | 169 / 208 (0.812) | 10 / 536 | 8,497 | 40,304 |
|  | screen | B, matched to v3 | 335 / 350 (0.957) | 42 / 462 | 5.8 | 193 / 208 (0.928) | 29 / 536 | 8,497 | 40,304 |
| tcn | screen | B, rule-matching | 268 / 350 (0.766) | 18 / 462 | 0.9 | 142 / 208 (0.683) | 9 / 536 | 5,649 | 36,136 |
|  | screen | B, matched to v3 | 341 / 350 (0.974) | 126 / 462 | 47.5 | 200 / 208 (0.962) | 71 / 536 | 5,649 | 36,136 |
| cnn_gru | screen | B, rule-matching | 311 / 350 (0.889) | 21 / 462 | 1.5 | 182 / 208 (0.875) | 7 / 536 | 4,713 | 62,540 |
|  | screen | B, matched to v3 | 345 / 350 (0.986) | 74 / 462 | 22.7 | 200 / 208 (0.962) | 37 / 536 | 4,713 | 62,540 |
| cnn_gru | s1 | B, rule-matching | 310 / 350 (0.886) | 12 / 462 | 1.5 | 178 / 208 (0.856) | 3 / 536 | 4,713 | 62,540 |
|  | s1 | B, matched to v3 | 340 / 350 (0.971) | 46 / 462 | 9.1 | 195 / 208 (0.938) | 17 / 536 | 4,713 | 62,540 |
| cnn_gru | s1 | A, rule-matching | 314 / 350 (0.897) | 19 / 462 | 3.9 | 182 / 208 (0.875) | 15 / 536 | 4,713 | 62,540 |
|  | s1 | A, matched to v3 | 337 / 350 (0.963) | 89 / 462 | 19.7 | 191 / 208 (0.918) | 59 / 536 | 4,713 | 62,540 |
| cnn_gru | s2 | B, rule-matching | 309 / 350 (0.883) | 18 / 462 | 3.3 | 187 / 208 (0.899) | 4 / 536 | 4,713 | 62,540 |
|  | s2 | B, matched to v3 | 332 / 350 (0.949) | 41 / 462 | 11.8 | 199 / 208 (0.957) | 10 / 536 | 4,713 | 62,540 |
| cnn_gru | s2 | A, rule-matching | 314 / 350 (0.897) | 26 / 462 | 6.7 | 186 / 208 (0.894) | 8 / 536 | 4,713 | 62,540 |
|  | s2 | A, matched to v3 | 342 / 350 (0.977) | 82 / 462 | 23.6 | 199 / 208 (0.957) | 52 / 536 | 4,713 | 62,540 |
| cnn_gru | s3 | B, rule-matching | 317 / 350 (0.906) | 13 / 462 | 0.6 | 180 / 208 (0.865) | 4 / 536 | 4,713 | 62,540 |
|  | s3 | B, matched to v3 | 340 / 350 (0.971) | 33 / 462 | 4.8 | 190 / 208 (0.913) | 13 / 536 | 4,713 | 62,540 |
| cnn_gru | s3 | A, rule-matching | 307 / 350 (0.877) | 27 / 462 | 6.4 | 187 / 208 (0.899) | 14 / 536 | 4,713 | 62,540 |
|  | s3 | A, matched to v3 | 341 / 350 (0.974) | 76 / 462 | 19.7 | 197 / 208 (0.947) | 52 / 536 | 4,713 | 62,540 |
| cnn_gru | s4 | B, rule-matching | 321 / 350 (0.917) | 32 / 462 | 3.0 | 182 / 208 (0.875) | 5 / 536 | 4,713 | 62,540 |
|  | s4 | B, matched to v3 | 343 / 350 (0.980) | 48 / 462 | 9.7 | 196 / 208 (0.942) | 20 / 536 | 4,713 | 62,540 |
| cnn_gru | s4 | A, rule-matching | 299 / 350 (0.854) | 24 / 462 | 6.1 | 182 / 208 (0.875) | 8 / 536 | 4,713 | 62,540 |
|  | s4 | A, matched to v3 | 341 / 350 (0.974) | 66 / 462 | 14.5 | 195 / 208 (0.938) | 47 / 536 | 4,713 | 62,540 |
| cnn_gru | s5 | B, rule-matching | 299 / 350 (0.854) | 23 / 462 | 4.8 | 171 / 208 (0.822) | 3 / 536 | 4,713 | 62,540 |
|  | s5 | B, matched to v3 | 339 / 350 (0.969) | 54 / 462 | 13.0 | 198 / 208 (0.952) | 26 / 536 | 4,713 | 62,540 |
| cnn_gru | s5 | A, rule-matching | 332 / 350 (0.949) | 26 / 462 | 4.2 | 190 / 208 (0.913) | 17 / 536 | 4,713 | 62,540 |
|  | s5 | A, matched to v3 | 339 / 350 (0.969) | 58 / 462 | 11.5 | 199 / 208 (0.957) | 59 / 536 | 4,713 | 62,540 |
| multiscale | screen | B, rule-matching | 296 / 350 (0.846) | 16 / 462 | 0.6 | 164 / 208 (0.788) | 4 / 536 | 3,897 | 22,720 |
|  | screen | B, matched to v3 | 345 / 350 (0.986) | 86 / 462 | 8.5 | 199 / 208 (0.957) | 39 / 536 | 3,897 | 22,720 |
| multiscale | s1 | B, rule-matching | 279 / 350 (0.797) | 17 / 462 | 0.9 | 153 / 208 (0.736) | 4 / 536 | 3,897 | 22,720 |
|  | s1 | B, matched to v3 | 344 / 350 (0.983) | 147 / 462 | 84.1 | 201 / 208 (0.966) | 80 / 536 | 3,897 | 22,720 |
| multiscale | s1 | A, rule-matching | 284 / 350 (0.811) | 28 / 462 | 3.6 | 177 / 208 (0.851) | 16 / 536 | 3,897 | 22,720 |
|  | s1 | A, matched to v3 | 341 / 350 (0.974) | 127 / 462 | 18.5 | 201 / 208 (0.966) | 99 / 536 | 3,897 | 22,720 |
| multiscale | s2 | B, rule-matching | 278 / 350 (0.794) | 14 / 462 | 0.9 | 157 / 208 (0.755) | 6 / 536 | 3,897 | 22,720 |
|  | s2 | B, matched to v3 | 342 / 350 (0.977) | 74 / 462 | 7.0 | 201 / 208 (0.966) | 30 / 536 | 3,897 | 22,720 |
| multiscale | s2 | A, rule-matching | 293 / 350 (0.837) | 30 / 462 | 3.6 | 183 / 208 (0.880) | 16 / 536 | 3,897 | 22,720 |
|  | s2 | A, matched to v3 | 343 / 350 (0.980) | 114 / 462 | 20.9 | 204 / 208 (0.981) | 74 / 536 | 3,897 | 22,720 |
| multiscale | s3 | B, rule-matching | 292 / 350 (0.834) | 14 / 462 | 0.9 | 168 / 208 (0.808) | 8 / 536 | 3,897 | 22,720 |
|  | s3 | B, matched to v3 | 346 / 350 (0.989) | 90 / 462 | 11.8 | 201 / 208 (0.966) | 40 / 536 | 3,897 | 22,720 |
| multiscale | s3 | A, rule-matching | 290 / 350 (0.829) | 22 / 462 | 4.2 | 183 / 208 (0.880) | 23 / 536 | 3,897 | 22,720 |
|  | s3 | A, matched to v3 | 342 / 350 (0.977) | 140 / 462 | 17.6 | 204 / 208 (0.981) | 101 / 536 | 3,897 | 22,720 |
| multiscale | s4 | B, rule-matching | 285 / 350 (0.814) | 20 / 462 | 0.3 | 164 / 208 (0.788) | 4 / 536 | 3,897 | 22,720 |
|  | s4 | B, matched to v3 | 346 / 350 (0.989) | 105 / 462 | 19.4 | 207 / 208 (0.995) | 50 / 536 | 3,897 | 22,720 |
| multiscale | s4 | A, rule-matching | 309 / 350 (0.883) | 32 / 462 | 4.2 | 184 / 208 (0.885) | 26 / 536 | 3,897 | 22,720 |
|  | s4 | A, matched to v3 | 348 / 350 (0.994) | 167 / 462 | 20.0 | 203 / 208 (0.976) | 117 / 536 | 3,897 | 22,720 |
| multiscale | s5 | B, rule-matching | 280 / 350 (0.800) | 17 / 462 | 0.6 | 170 / 208 (0.817) | 8 / 536 | 3,897 | 22,720 |
|  | s5 | B, matched to v3 | 347 / 350 (0.991) | 111 / 462 | 20.3 | 203 / 208 (0.976) | 56 / 536 | 3,897 | 22,720 |
| multiscale | s5 | A, rule-matching | 306 / 350 (0.874) | 30 / 462 | 2.1 | 185 / 208 (0.889) | 21 / 536 | 3,897 | 22,720 |
|  | s5 | A, matched to v3 | 339 / 350 (0.969) | 115 / 462 | 16.9 | 206 / 208 (0.990) | 90 / 536 | 3,897 | 22,720 |

**Against the promotion rule, per setting and threshold:**

| Candidate | Seed | Setting | Threshold | Loses no fall v3 catches | Fewer daily alarms on both sets | Promotion rule |
| --- | --- | --- | --- | --- | --- | --- |
| v3_arch | screen | B | rule matching | no: 62 fewer falls caught | yes | fails |
| v3_arch | screen | B | matched shipped v3 | no: 8 fewer falls caught | yes | fails |
| cnn_wide | screen | B | rule matching | no: 64 fewer falls caught | yes | fails |
| cnn_wide | screen | B | matched shipped v3 | no: 18 fewer falls caught | yes | fails |
| tcn | screen | B | rule matching | no: 136 fewer falls caught | yes | fails |
| tcn | screen | B | matched shipped v3 | no: 5 fewer falls caught | no | fails |
| cnn_gru | screen | B | rule matching | no: 53 fewer falls caught | yes | fails |
| cnn_gru | screen | B | matched shipped v3 | no: 1 fewer falls caught | yes | fails |
| cnn_gru | s1 | B | rule matching | no: 58 fewer falls caught | yes | fails |
| cnn_gru | s1 | B | matched shipped v3 | no: 11 fewer falls caught | yes | fails |
| cnn_gru | s1 | A | rule matching | no: 50 fewer falls caught | yes | fails |
| cnn_gru | s1 | A | matched shipped v3 | no: 18 fewer falls caught | no | fails |
| cnn_gru | s2 | B | rule matching | no: 50 fewer falls caught | yes | fails |
| cnn_gru | s2 | B | matched shipped v3 | no: 15 fewer falls caught | yes | fails |
| cnn_gru | s2 | A | rule matching | no: 46 fewer falls caught | yes | fails |
| cnn_gru | s2 | A | matched shipped v3 | no: 5 fewer falls caught | yes | fails |
| cnn_gru | s3 | B | rule matching | no: 49 fewer falls caught | yes | fails |
| cnn_gru | s3 | B | matched shipped v3 | no: 16 fewer falls caught | yes | fails |
| cnn_gru | s3 | A | rule matching | no: 52 fewer falls caught | yes | fails |
| cnn_gru | s3 | A | matched shipped v3 | no: 8 fewer falls caught | yes | fails |
| cnn_gru | s4 | B | rule matching | no: 43 fewer falls caught | yes | fails |
| cnn_gru | s4 | B | matched shipped v3 | no: 7 fewer falls caught | yes | fails |
| cnn_gru | s4 | A | rule matching | no: 65 fewer falls caught | yes | fails |
| cnn_gru | s4 | A | matched shipped v3 | no: 10 fewer falls caught | yes | fails |
| cnn_gru | s5 | B | rule matching | no: 76 fewer falls caught | yes | fails |
| cnn_gru | s5 | B | matched shipped v3 | no: 9 fewer falls caught | yes | fails |
| cnn_gru | s5 | A | rule matching | no: 24 fewer falls caught | yes | fails |
| cnn_gru | s5 | A | matched shipped v3 | no: 8 fewer falls caught | no | fails |
| multiscale | screen | B | rule matching | no: 86 fewer falls caught | yes | fails |
| multiscale | screen | B | matched shipped v3 | no: 2 fewer falls caught | yes | fails |
| multiscale | s1 | B | rule matching | no: 114 fewer falls caught | yes | fails |
| multiscale | s1 | B | matched shipped v3 | no: 1 fewer falls caught | no | fails |
| multiscale | s1 | A | rule matching | no: 85 fewer falls caught | yes | fails |
| multiscale | s1 | A | matched shipped v3 | no: 4 fewer falls caught | no | fails |
| multiscale | s2 | B | rule matching | no: 111 fewer falls caught | yes | fails |
| multiscale | s2 | B | matched shipped v3 | no: 3 fewer falls caught | yes | fails |
| multiscale | s2 | A | rule matching | no: 70 fewer falls caught | yes | fails |
| multiscale | s2 | A | matched shipped v3 | no: -1 fewer falls caught | no | fails |
| multiscale | s3 | B | rule matching | no: 86 fewer falls caught | yes | fails |
| multiscale | s3 | B | matched shipped v3 | no: -1 fewer falls caught | yes | fails |
| multiscale | s3 | A | rule matching | no: 73 fewer falls caught | yes | fails |
| multiscale | s3 | A | matched shipped v3 | no: 0 fewer falls caught | no | fails |
| multiscale | s4 | B | rule matching | no: 97 fewer falls caught | yes | fails |
| multiscale | s4 | B | matched shipped v3 | no: -7 fewer falls caught | yes | fails |
| multiscale | s4 | A | rule matching | no: 53 fewer falls caught | yes | fails |
| multiscale | s4 | A | matched shipped v3 | yes | no | fails |
| multiscale | s5 | B | rule matching | no: 96 fewer falls caught | yes | fails |
| multiscale | s5 | B | matched shipped v3 | yes | no | fails |
| multiscale | s5 | A | rule matching | no: 55 fewer falls caught | yes | fails |
| multiscale | s5 | A | matched shipped v3 | no: 1 fewer falls caught | no | fails |

**No candidate setting passes the promotion rule on both sets.**

![Training curves](figures/fall_training_curves.png)

Training and validation loss per epoch for one fold of each candidate; the vertical line is the epoch kept.

![Seed and fold spread](figures/fall_seed_and_fold_spread.png)

### 5.7 Threshold comparison

![Thresholds](figures/fall_thresholds.png)

Every threshold is chosen on validation participants and frozen before the test participants are scored. The rule-matching chooser sits at its 0.95 ceiling whenever the validation falls score near 1 and the daily windows near 0; the operating point matched to the shipped v3's validation sensitivity is the fairer like-for-like comparison and is reported beside it.

### 5.8 Inference and deployment measurements

| Measure | Value | Where |
| --- | --- | --- |
| Model file | 18,216 bytes TensorFlow Lite, 6,705 parameters | `results_v3.json`, pinned by `FallModelReleaseTest` |
| One invoke, x86-64 build machine, one thread | median 0.011 ms, p95 0.030 ms over 2,000 windows | `docs/ai/fall/CROSS_DATASET_WEDA.md` |
| Decisions per candidate impact | one, 2 s after the peak | `RecoveringFallDetector.kt` |
| Input buffer | 200 samples × 4 channels (float32) | `fall_model_v2.json` |
| Latency on a watch CPU | **unmeasured**: no physical watch has run the model | Stage 7 protocol, `docs/device/ORDINARY_WEAR_PROTOCOL.md` |

## 6. Rejected model decisions

| Candidate | What it was | Why it was rejected | Record |
| --- | --- | --- | --- |
| v2 veto | the same network vetoing the rule's 2.5 g impacts | vetoed 5 of the 195 falls the rule caught on held-out subjects; superseded by v3 | D-077, D-080, `MODEL_CARD_V2.md` |
| Confirmation stage | a post-impact stillness check to remove hand-impact false alarms | lost 2 of the 217 falls the shipped pipeline caught and removed none of the 10 recorded false alarms; stays off | D-103, D-110, `recorded_confirmation.json` |
| v4 gate | six-feature logistic gate on top of v3 | lost 9 IPqM-Fall falls the shipped pipeline caught | D-119, `V4_IPQM_RESULT.md` |
| A, B, C (3 December) | v3's architecture retrained on SisFall, UMAFall and WEDA-FALL | each caught fewer falls than the shipped v3 on the same people | `SISFALL_EXPERIMENTS.md` |
| Candidate round | five architectures, predefined seeds, both frozen thresholds | see section 5.6 | `fall_candidates.py`, `COMPUTE_LEDGER_2026-12-03.md` |

## 7. The alarm chain

The model is stage 3 of a fifteen-stage chain from the accelerometer to the carer's acknowledgement, evaluated in `docs/evaluation/ALARM_CHAIN_EVALUATION.md` from `docs/evidence/eval/alarm_chain_2026-12-03.json`. A model false positive starts a 30 s countdown that asks the wearer first; a cancelled countdown reaches no carer. 104 watch unit tests cover the detectors, countdown, outbox and device API; the simulated-day soak escalated 20 of 200 people's alerts with 0 missing and 0 late. No message has been shown to reach a real phone through a production provider.

## 8. Limitations

- Simulated falls by volunteers onto mats, mostly young; older adults appear only in daily-activity recordings.
- Sensors, sampling rates and placements differ between datasets and from the product's watch; SisFall is waist-worn.
- Recordings are short and scored whole; false-alarm rates are per hour of protocol activity, not of ordinary wear.
- Per-recording scores are not retained, so ROC and precision-recall curves cannot be drawn from the evidence.
- The 3 December experiment and report runs shared one random generator (section 4); only the candidate round uses the corrected per-stage seeding.
- Nothing here is a measurement on the people IRA CARE is for, on the product's watch or in a home.

## 9. Reproducibility references

| Evidence | Path | SHA-256 (first 12) |
| --- | --- | --- |
| experiments | docs/evidence/training/fall_experiments_2026-12-03_sisfall.json | 3a470ed62bc8 |
| reports | docs/evidence/training/fall_reports_2026-12-03_sisfall.json | 213fe651c55a |
| reports_1dec | docs/evidence/training/fall_reports_2026-12-01.json | 92ac2d0f0bb4 |
| reports_2dec | docs/evidence/training/fall_reports_2026-12-02_corrected.json | 51ad90ea59c0 |
| ipqm | docs/ai/fall/ipqm_eval.json | c081590f024d |
| ipqm_protocol | docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json | d87637ebe60d |
| v3 | docs/ai/fall/results_v3.json | 50aa9781db11 |
| v3_model | docs/ai/fall/fall_model_v2.json | db7413dee732 |
| alarm_chain | docs/evidence/eval/alarm_chain_2026-12-03.json | 12400d760202 |
| manifest_experiments | docs/ai/fall/split_manifest_experiments.json | 9f51a6130523 |
| manifest_reports | docs/ai/fall/split_manifest_reports.json | a6b329be6d70 |
| ledger | docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md | 28fcace91ee0 |
| candidates 1 | docs/evidence/training/fall_candidates_2026-12-03_screening.json | 14985cc045eb |
| candidates 2 | docs/evidence/training/fall_candidates_2026-12-03_shortlist.json | 29bd3e9b9cf3 |

Kaggle kernels, commits, seeds and compute time per job: `docs/evidence/training/COMPUTE_LEDGER_2026-12-03.md` and `docs/evaluation/REPRODUCE.md`. Scripts: `scripts/training/fall_experiments.py`, `fall_reports.py`, `fall_candidates.py`, `fall_repro.py`, `scripts/eval/fall_ipqm_eval.py`, and this renderer.

## 10. Licensing and attribution

- WEDA-FALL: J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3), 1146. Contains information from WEDA-FALL, made available under the ODC Attribution License.
- UMAFall: E. Casilari and J. A. Santoyo-Ramón, figshare 2018, doi:10.6084/m9.figshare.4214283.v8; and *Procedia Computer Science* 110 (2017) 32-39.
- SisFall: A. Sucerquia, J. D. López and J. F. Vargas-Bonilla, *Sensors* 2017, 17(1), 198. CC BY 2.5; the authors were informed in writing.
- IPqM-Fall: Zenodo; Navy Research Institute (IPqM), Brazil, with CEFET-RJ; creators Torkst, Soares, Bezerra, Rangel, Brandão, Venturini, Oliveira, doi:10.5281/zenodo.20431609, CC BY 4.0.
- BITS-2 Dataset for Fall Detection: Zenodo 10013090, CC BY 4.0, the authors' own record. UCI HAR: UCI Machine Learning Repository 240, CC BY 4.0.
- Erciyes University fall dataset: used for one development decision (D-115), `docs/ai/fall/ERCIYES_EVAL.md`.

## Appendices (generated from the same evidence)

- A. `WEDA-FALL_report.md`  B. `UMAFall_report.md`  C. `SisFall_report.md`  D. `IPqM-Fall_report.md` (all in `docs/evaluation/`, with PDFs).
