# Fall-detection datasets cleared for training: licences and conditions

The owner's record of 1 December 2026. The written replies themselves are kept with the company's legal records,
not in this repository. The full register of every dataset considered is `docs/DATASETS.md`.

**Only the two datasets below may be used for fall-detection training or evaluation.**

| Dataset | Licence | Confirmed by, and when | Commercial use | Conditions |
| --- | --- | --- | --- | --- |
| WEDA-FALL | ODC-By 1.0 | João Marques (first author), in writing, 30 November 2026; Prof. Plinio Moreno copied | Evaluation, training, and deployment of trained weights allowed. Covers the whole dataset, including the older participants. No fee | Cite the paper. Carry the ODC-By notice |
| SisFall | CC BY 2.5 (the official release; **not** CC BY 4.0) | Prof. J. D. López, in writing, 26 November 2026 | Training and deployment of trained weights allowed. Cloud processing allowed with team-only access. No fee | Cite the paper. Inform the authors in writing (done 1 December 2026). Only the authors may redistribute the data |
| UMAFall | – | **Not cleared**: awaiting the authors' reply | **No** | Never download, load or reference in training code |
| KFall | – | **Not cleared**: awaiting the authors' reply | **No** | Never download, load or reference in training code |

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
- **Citation:** A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", *Sensors*
  2017, 17(1), 198, doi:10.3390/s17010198.
- **The unofficial copy:** a third-party re-upload on Zenodo (record 22212281, labelled CC BY 4.0) was used once
  in November 2026 for fall model v1. v1 has been in no build since D-082, and its hash is refused by
  `FallModelReleaseTest`.
  - That copy is not the authors' release and must not be used.
  - The code that downloaded it is removed (`scripts/training/kaggle_fall_model.py`).
  - No data derived from it remains in this repository or the build environment.
  - The historical record of that run (`docs/evidence/training/fall.json`) is kept as provenance, not for use.
- **Release gate:** no model trained on SisFall is bundled into a release build unless `SISFALL_RELEASE_NOTIFIED=true`
  is set in `watch/gradle.properties`. The owner sets it after writing to Prof. López before the release.

## Handling (every dataset)

- Every dataset is read from `$IRACARE_DATA_DIR`, outside the repository. Data directories, zips and processed
  arrays are in `.gitignore`.
- No dataset is uploaded, published or redistributed anywhere: no public Kaggle or Hugging Face dataset, no GitHub
  release, no CI artefact holding raw data.
- Results are published as summary numbers only, with the citations and the ODC-By notice.
