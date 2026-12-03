# Reproducing the per-dataset fall evaluation reports

The reports `WEDA-FALL_report.md` and `UMAFall_report.md` (and their PDFs) come from one run on 1 December 2026.
The SisFall report and the all-three-dataset versions of the cross-dataset and combined evaluations follow once the
official SisFall zip is in its private Kaggle dataset.

## The run

| | |
| --- | --- |
| Where | Private Kaggle kernel `Praveen0116/ira-care-fall-reports`, CPU only (no GPU), pushed 2026-12-01 15:35 UTC, 22 minutes |
| Repository commit | `f28d0e6e45865193301f8cec32326f0117f7afcd` (branch `feature/fall-datasets-weda-sisfall`) |
| Code | `scripts/training/kaggle_fall_reports.py` → `scripts/fetch_weda_fall.py`, `scripts/fetch_umafall.py`, `scripts/training/fall_reports.py` |
| WEDA-FALL | commit `39e3eff7c8dbd9d114ae59bbd0d9656932cd3576`, ODC-By LICENSE verified |
| UMAFall | version 8, `UMAFall_Dataset.zip`, SHA-256 `99b9705f8776165372521969576418cd62b7488ee8c82611b2f27d19a9175929` verified |
| SisFall | absent in this run |
| Seeds | `fall_reports.py` SEED 20261202 (subject orders and training); TensorFlow seeded with the same and op determinism on |
| Seeds, from 3 December 2026 | one seed per dataset, setting, fold and training stage, derived from SEED and those names (`scripts/training/fall_repro.py`); participant folds from `docs/ai/fall/split_manifest_reports.json`; a 50-epoch budget with early stopping on the validation participants' loss. The runs above used the shared seed and are kept as measured (`docs/ai/fall/REPRODUCIBILITY.md`) |
| Folds, epochs | 5 subject-wise folds; 12 epochs |
| Environment | Kaggle's Python image of 1 December 2026, TensorFlow 2.21.0, NumPy as installed there |
| Output | `docs/evidence/training/fall_reports_2026-12-03_sisfall.json` (3 December 2026, with SisFall; the 1 and 2 December runs are kept) (summary numbers only; read back from the kernel log) |

## Commands

The data stays outside the repository and never enters the kernel's saved output.

```bash
# On the private Kaggle kernel (what run_kaggle.py pushes and runs):
python3 scripts/training/run_kaggle.py fall_reports             # without SisFall
python3 scripts/training/run_kaggle.py fall_reports --with-sisfall   # with the owner's private dataset sisfall (unpacked release)

# By hand, on any machine with TensorFlow, with the data in a private directory:
export IRACARE_DATA_DIR=/private/fall-data
python3 -I scripts/fetch_weda_fall.py
python3 -I scripts/fetch_umafall.py
python3 -I scripts/prepare_sisfall.py /private/SisFall_dataset.zip   # optional: the official zip, never downloaded
python3 -I scripts/training/fall_reports.py --out /private/fall-reports

# Render the reports and PDFs from the summary (pandoc, and Chromium through Playwright):
python3 scripts/eval/render_fall_reports.py --results docs/evidence/training/fall_reports_2026-12-03_sisfall.json \
    --findings docs/evaluation/findings.json --pdf
```

`docs/evaluation/findings.json` holds each report's findings, written by a person after reading the results.

## Determinism

With the seeds above and op determinism on, a rerun on the same image gives the same subject splits. Training
results can still differ slightly across TensorFlow versions or CPU types. Two runs of the same protocol, with the
random draws in a different order, differed by 14 of 350 WEDA-FALL falls caught (`docs/datasets/EVALUATION.md`).
