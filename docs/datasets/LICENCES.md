# Fall-detection datasets cleared for training: licences and conditions

The owner's record of 1 December 2026. The written replies themselves are kept with the company's legal records,
not in this repository. The full register of every dataset considered is `docs/DATASETS.md`.

**Only the three datasets below may be used for fall-detection training or evaluation.**

| Dataset | Licence | Confirmed by, and when | Commercial use | Conditions |
| --- | --- | --- | --- | --- |
| WEDA-FALL | ODC-By 1.0 | João Marques (first author), in writing, 30 November 2026; Prof. Plinio Moreno copied | Evaluation, training, and deployment of trained weights allowed. Covers the whole dataset, including the older participants. No fee | Cite the paper. Carry the ODC-By notice |
| SisFall | CC BY 2.5 (the official release; **not** CC BY 4.0) | Prof. J. D. López, in writing, 26 November 2026 | Training and deployment of trained weights allowed. Cloud processing allowed with team-only access. No fee | Cite the paper. Inform the authors in writing (done 1 December 2026). Only the authors may redistribute the data |
| UMAFall, **version 8 only** | CC BY 4.0 | Prof. E. Casilari, in writing, 1 December 2026 | Commercial use, training, deployment of trained models, evaluation, and cloud processing allowed, respecting data-protection rules. No fee | Cite both the figshare record and the 2017 paper |
| KFall | – | **Not cleared**: awaiting the authors' reply | **No** | Never download, load or reference in any code |

## WEDA-FALL

- **Source:** the first author's own repository, linked from the paper, <https://github.com/joaojtmarques/WEDA-FALL>.
- **Pinned commit:** `39e3eff7c8dbd9d114ae59bbd0d9656932cd3576` (30 November 2026, "Adds Prof. Plinio Moreno
  email contact"). `scripts/fetch_weda_fall.py` checks it out and verifies the ODC-By 1.0 `LICENSE` file
  (SHA-256 `11a6d83734845ad09d809667aa219857a5b985b28c258a2eebf5677668a6bd3b`).
- **Citation:** J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3), 1146,
  doi:10.3390/s23031146.
- **Notice:** "Contains information from WEDA-FALL, which is made available under the ODC Attribution License."

## SisFall

- **Source:** the official release, a zip sent by the authors through a link tied to the owner's address.
  - The owner keeps it unchanged in private, access-restricted storage.
  - It is never committed, never uploaded as a public dataset, and the link is never shared.
- **Zip SHA-256:** <!-- sisfall-zip-sha256 -->not yet recorded. `scripts/prepare_sisfall.py --record` writes it
  here the first time it runs.
- **In the training environment since 3 December 2026:** the owner's private Kaggle dataset `sisfall`, uploaded
  unpacked (so there is no zip checksum). It holds 4,700 files and 4,505 recordings, with manifest sha256
  `de20fb04e820a57ae6c769722c72df45b336a37ca5ca79c9398732836e519846` (every file's path and sha256, sorted).
  It was first used for `docs/evaluation/SISFALL_EXPERIMENTS.md`; no model trained on it is promoted.
- **Citation:** A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", *Sensors*
  2017, 17(1), 198, doi:10.3390/s17010198.
- **The unofficial copy:** a third-party re-upload on Zenodo (record 22212281, labelled CC BY 4.0) was used once
  in November 2026 for fall model v1. v1 has been in no build since D-082, and its hash is refused by
  `FallModelReleaseTest`.
  - That copy is not the authors' release and must not be used.
  - The code that downloaded it is removed (`scripts/training/kaggle_fall_model.py`).
  - No data derived from it remains in this repository or the build environment.
  - The historical record of that run (`docs/evidence/training/fall.json`) is kept as provenance, not for use.
- **Release gate:** see "Release builds" below. The owner sets `SISFALL_RELEASE_NOTIFIED=true` only after writing to
  Prof. López before the release.

## UMAFall (version 8)

- **Source:** figshare, doi:10.6084/m9.figshare.4214283.v8 (Universidad de Málaga).
- **What is fetched:** `scripts/fetch_umafall.py` downloads **only** a sensor-trace archive (the corrected one by
  default, see below) into `$IRACARE_DATA_DIR/umafall/<corrected|plain>`, checks it and unpacks it.
  - Recorded checksums for version 8 (30 November 2026; `docs/evidence/dataset_provenance/umafall_v8_provenance.json`):
    SHA-256 `99b9705f8776165372521969576418cd62b7488ee8c82611b2f27d19a9175929`, MD5
    `5ea9f4cb6277272d2f5f3f94e8ed456f`, 78,563,663 bytes.
  - The video archives (`videos_ADL.zip`, `videos_FALL.zip`) show the participants and are never downloaded.
  - No attempt is made to identify any participant.
- **Wrist only:** the main watch model uses only the sensor that each file's header calls WRIST. The other body
  positions are ignored.
- **The corrected archive:** version 8 also holds `UMAFall_Dataset_corrected_version.zip`
  (SHA-256 `927be970946c7ab2cd203ca0ab466dc3f513d7000ae774bad8116904c570bcbc`). The earlier evaluation of the
  shipped pipeline (`scripts/eval/fall_umafall_eval.py`) used it. The training pipeline uses `UMAFall_Dataset.zip`, as
  the owner specified on 1 December 2026.
  - **Decision (2 December 2026, the owner's direction, now established): the corrected archive is used for future
    training and evaluation.**
    - Licence and provenance: the same record's, version 8, CC BY 4.0, figshare MD5 matched.
    - Suitability: the provenance workflow compared the two archives member by member
      (`docs/evidence/dataset_provenance/umafall_v8_archive_comparison.json`). 726 of 746 files are identical. The 20
      that differ are all participant 13's daily-activity trials, reprocessed: every header line and every data row
      changed, with the same number of rows. Nothing is added or removed.
    - `scripts/fetch_umafall.py` fetches the corrected archive by default; `IRACARE_UMAFALL_ARCHIVE=plain` fetches the
      plain one. Each is unpacked in its own folder (`umafall/corrected`, `umafall/plain`), and the loader reads one
      only and records which, so **the two are never mixed**.
    - The 1 December fall experiments and reports used the plain archive: they stand as recorded, with that archive
      named. They are re-run on the corrected archive with the SisFall runs.
- **Citations:**
  - E. Casilari, J. A. Santoyo-Ramón, "UMAFall: Fall Detection Dataset (Universidad de Malaga)", figshare, 2018,
    doi:10.6084/m9.figshare.4214283.v8.
  - E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García, "UMAFall: A Multisensor Dataset for the Research on
    Automatic Fall Detection", *Procedia Computer Science* 110 (2017) 32-39.

## KFall

Not cleared. It is not downloaded, loaded or referenced in any code: `scripts/training/fall_datasets.py` names it
only to refuse it, and `tests/readiness/test_fall_datasets.py` fails if any script refers to it.

## Release builds

- No model trained on SisFall is bundled into a release build unless `SISFALL_RELEASE_NOTIFIED=true` is set in
  `watch/gradle.properties`.
- Every release build must carry, in each flavour's `THIRD_PARTY_NOTICES.txt` (shown under About), the citation of
  each dataset its fall model names as training data, and for WEDA-FALL the ODC-By notice.
  `watch/app/build.gradle.kts` fails the release build when one is missing.

## Handling (every dataset)

- Every dataset is read from `$IRACARE_DATA_DIR`, outside the repository. Data directories, zips and processed
  arrays are in `.gitignore`.
- No dataset is uploaded, published or redistributed anywhere: no public Kaggle or Hugging Face dataset, no GitHub
  release, no CI artefact holding raw data.
- Results are published as summary numbers only, with the citations and the ODC-By notice.
