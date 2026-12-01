# Fall experiments on WEDA-FALL, UMAFall and SisFall: results summary

Summary numbers only; no data. Run of 1 December 2026 on a private Kaggle kernel, CPU, 17 minutes. Kernel:
`scripts/training/kaggle_fall_experiments.py`, which runs `scripts/training/fall_experiments.py` at repository commit
`7226477`. Full record: `docs/evidence/training/fall_experiments_2026-12-01.json`.

**Data:**
- **WEDA-FALL** at commit `39e3eff7c8dbd9d114ae59bbd0d9656932cd3576`: 969 recordings read. Two gyroscope files
  were refused; their accelerometer data is kept.
- **UMAFall version 8,** `UMAFall_Dataset.zip`: SHA-256 `99b9705f…9175929` verified. Wrist sensor only: 744
  recordings (208 falls, 536 daily activities). Two files were refused because their accelerometer did not read
  about 1 g at rest. The UMAFall wrist gyroscope's median magnitudes (quartiles 5.5, 15.8, 47.7) are consistent
  with deg/s.
- **SisFall:** not yet used, because the official zip has not been prepared. Experiment A and the
  train-on-two, test-on-the-third checks are waiting on it.

**Protocol, fixed before any result was seen** (seed 20261201):
- **Folds:** 7 subject-wise folds over WEDA-FALL's 14 young participants and, separately, over UMAFall's
  participants. Fold k tests both datasets' fold-k subjects with a model that saw neither.
- **Threshold:** chosen on validation subjects inside each fold's training subjects.
- **Older participants:** WEDA-FALL's 11 older participants (aged 77 to 95, daily activities only) are never
  trained on, and every fold's model is scored on them.
- **Shared with the watch:** the shipped candidate level (1.6 g) and 4 s window. The model reads the
  accelerometer only, in g at 50 Hz.
- **Scoring is per recording:**
  - a fall is caught when an alarm falls inside its annotated interval with 1 s either side (WEDA-FALL), or
    anywhere in the recording (UMAFall, which has no annotation);
  - a daily-activity recording fails specificity if it raises any alarm.

## Results

**Held-out WEDA-FALL young participants** (350 falls, 462 daily-activity recordings, 1.76 h)

| Model | Sensitivity | Specificity | Precision | F1 | False alarms per hour |
| --- | --- | --- | --- | --- | --- |
| Shipped v3, unchanged (threshold 0.9; never trained on these datasets) | 0.991 (347) | 0.723 (334) | 0.731 | 0.841 | 78.5 (138) |
| B: UMAFall wrist + WEDA-FALL | 0.874 (306) | 0.968 (447) | 0.953 | 0.912 | 8.5 (15) |
| C: WEDA-FALL only | 0.849 (297) | 0.972 (449) | 0.958 | 0.900 | 7.4 (13) |
| A: SisFall + UMAFall + WEDA-FALL | not yet run | | | | |

**Held-out UMAFall wrist participants** (208 falls, 536 daily-activity recordings, 2.21 h)

| Model | Sensitivity | Specificity | Precision | F1 | False alarms per hour |
| --- | --- | --- | --- | --- | --- |
| Shipped v3, unchanged | 0.957 (199) | 0.897 (481) | 0.784 | 0.862 | 33.1 (73) |
| B: UMAFall wrist + WEDA-FALL | 0.813 (169) | 0.987 (529) | 0.960 | 0.880 | 3.2 (7) |
| C: WEDA-FALL only (UMAFall never trained on) | 0.697 (145) | 0.970 (520) | 0.901 | 0.786 | 7.7 (17) |

**WEDA-FALL older participants' daily activities** (157 recordings, 0.47 h; never trained on)

| Model | False alarms per hour | Count |
| --- | --- | --- |
| Shipped v3, unchanged | 86.9 | 41 alarms; 36 of 157 recordings |
| B | 1.2 | 4 alarms in 3.30 h, summed over the 7 folds' models |
| C | 0.3 | 1 alarm in 3.30 h, summed over the 7 folds' models |

## How to read this

- **The shipped model's alarms are questions to the person, not alerts.** On the watch every alarm first starts
  the 30 s countdown, which asks before anyone is told (D-080, D-092). Its sensitivity is high and its false alarms
  are many; B and C trade sensitivity for far fewer false alarms.
- **B and C are tested on people they never saw, but on datasets they were trained on.** That is usually
  optimistic. C's UMAFall row is the one true cross-dataset result here: trained on WEDA-FALL alone, it caught
  0.697 of UMAFall's falls.
- **Adding UMAFall (B against C)** caught 9 more WEDA-FALL falls and 24 more UMAFall falls, at 2 more false
  alarms on WEDA-FALL and 10 fewer on UMAFall.
- **Run-to-run spread is not small.** The same WEDA-FALL-only protocol run earlier the same day, with the random
  draws in a different order, caught 311 rather than 297 of the 350 WEDA-FALL falls. Differences of a few
  percentage points between B and C are within that spread.
- **The threshold rule hit its 0.95 cap in every fold.** It asks for at least the watch rule detector's
  validation sensitivity plus 0.05. The rule's 20 s stillness rarely completes on recordings this short, so the
  target was always met at the cap.
- **The older group is small** (0.47 h), and its recordings are short, deliberately vigorous tasks. Its rates are
  rough; the counts are given beside them.
- **No production setting was changed.**

## Proposals for the owner's review (not applied)

1. **Do not replace the shipped model on these results.**
   - The trained models miss 13 to 19 % of WEDA-FALL falls and 19 to 30 % of UMAFall falls; the shipped model
     misses 1 % and 4 %.
   - Any change needs an independent hold-out set never used here, and the clinical safety officer's view on
     trading missed falls for fewer questions.
2. **Investigate the shipped model's question rate on older people's daily activities** (about 87 per hour of
   these short, vigorous tasks) with day-long recordings from older wearers.
3. **Run Experiment A and the train-on-two, test-on-the-third checks** once the SisFall zip is prepared. They
   show whether waist-worn falls help a wrist model.

## Citations

- **WEDA-FALL:** J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3),
  1146, doi:10.3390/s23031146. Contains information from WEDA-FALL, which is made available under the ODC
  Attribution License.
- **UMAFall:** E. Casilari, J. A. Santoyo-Ramón, "UMAFall: Fall Detection Dataset (Universidad de Malaga)",
  figshare, 2018, doi:10.6084/m9.figshare.4214283.v8; and E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García,
  "UMAFall: A Multisensor Dataset for the Research on Automatic Fall Detection", *Procedia Computer Science* 110
  (2017) 32-39.
- **SisFall:** A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", *Sensors*
  2017, 17(1), 198, doi:10.3390/s17010198.
