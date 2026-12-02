# Fall reports re-run on UMAFall's corrected archive (2 December 2026)

The reports `WEDA-FALL_report.md` and `UMAFall_report.md` were computed on 1 December from UMAFall version 8's
original archive (`UMAFall_Dataset.zip`). The project has since adopted the corrected archive
(`UMAFall_Dataset_corrected_version.zip`; `docs/datasets/LICENCES.md`). The two differ only in participant 13's 20
daily-activity files, re-processed (`docs/evidence/dataset_provenance/umafall_v8_archive_comparison.json`). The
same code (`scripts/training/fall_reports.py`, seed 20261202, 12 epochs, 5 subject-wise folds) was run again on
the corrected archive alone; the archives were never mixed.

Evidence: `docs/evidence/training/fall_reports_2026-12-01.json` (original archive) and
`docs/evidence/training/fall_reports_2026-12-02_corrected.json` (corrected archive, Kaggle kernel
`ira-care-fall-reports` version 2, CPU, 1,166 s).

| Evaluation | Original archive: falls caught, daily recordings alarmed | Corrected archive |
| --- | --- | --- |
| UMAFall within itself | 172 / 208, 8 / 536 | 176 / 208, 7 / 536 |
| UMAFall, trained on WEDA-FALL only | 140 / 208, 11 / 536 | 140 / 208, 7 / 536 |
| UMAFall, combined model | 160 / 208, 9 / 536 | 179 / 208, 6 / 536 |
| WEDA-FALL within itself | 294 / 350, 11 / 462 | 294 / 350, 11 / 462 |
| WEDA-FALL, trained on UMAFall only | 294 / 350, 54 / 462 | 311 / 350, 74 / 462 |
| WEDA-FALL, combined model | 300 / 350, 16 / 462 | 305 / 350, 16 / 462 |

## What it shows

- WEDA-FALL within itself is identical to the last count, so the training is repeatable on identical data, and
  every change above comes from the 20 corrected files.
- Twenty daily-activity files of one participant moved the combined model on UMAFall from 160 to 179 falls caught,
  and the UMAFall-trained model's false alarms on WEDA-FALL from 54 to 74. The estimates are sensitive to small
  changes in training data. Differences of this size between candidates should not be read as real improvements
  without repeated runs.
- The combined model's improvement on UMAFall does not change the earlier finding that a model trained on one
  dataset's device misses falls recorded with another (UMAFall from WEDA-FALL alone: 140 of 208 either way).
- These are lab results on young volunteers and research sensors. Nothing here is a model in the product (the
  watch ships fall model v3), and SisFall is still absent (no archive).

The 1 December report files are kept as they were; this page records the corrected-archive figures beside them.
From now on, every UMAFall run uses the corrected archive.
