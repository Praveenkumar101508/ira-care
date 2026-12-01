# Fall models and the datasets they were trained or evaluated on

Licences and conditions: `LICENCES.md`. A model is listed with every dataset it touched. Kinds of use:
**trained** (its weights learned from the data), **tuned** (a threshold or setting chosen on it), **evaluated**
(only scored on it).

| Model | Status | Trained on | Evaluated on |
| --- | --- | --- | --- |
| Fall model v3 (`watch/app/src/main/assets/fall_model.tflite`) | **Shipped** in every build | BITS-2 (CC BY 4.0), UCI HAR (CC BY 4.0). Candidate 1.6 g and threshold tuned on BITS-2 and UCI HAR, confirmed once on Erciyes (D-115) | WEDA-FALL (held out, F4.f, 26 November 2026); Erciyes (held out); IPqM-Fall (held out). Also UMAFall, before it was withdrawn on 1 December 2026; the record is kept, the evaluation no longer runs |
| Fall model v1 | In **no build** since D-082 (its hash is refused by `FallModelReleaseTest`) | An **unofficial** SisFall copy (Zenodo re-upload) and UCI HAR | – |
| Fall gate v4 | **Rejected** (D-119) | UMAFall (withdrawn 1 December 2026: not cleared) | IPqM-Fall |
| Experiment B model (`scripts/training/fall_experiments.py`) | Research only, not in any build | WEDA-FALL young participants, subject-wise folds | Held-out WEDA-FALL young participants; WEDA-FALL older participants (daily activities) |
| Experiment A model | Research only, not in any build; **not yet run** (needs the official SisFall zip) | Official SisFall (all subjects) + WEDA-FALL young participants, subject-wise folds | The same as Experiment B |

**A model trained on SisFall** may enter a release build only after the SisFall authors have been told in writing
about that release. The watch build enforces this: `SISFALL_RELEASE_NOTIFIED` in `watch/gradle.properties`.

## Citations and notices

- **WEDA-FALL:** J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3), 1146,
  doi:10.3390/s23031146. *Contains information from WEDA-FALL, which is made available under the ODC Attribution
  License.*
- **SisFall:** A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", *Sensors*
  2017, 17(1), 198, doi:10.3390/s17010198. CC BY 2.5.
- **BITS-2:** P. Nandi and K.R. Anupama, "BITS-2 Dataset for Fall Detection", Zenodo, 2023, doi:10.5281/zenodo.10013090.
  CC BY 4.0.
- **UCI HAR:** D. Anguita, A. Ghio, L. Oneto, X. Parra, J. L. Reyes-Ortiz, "Human Activity Recognition Using
  Smartphones", UCI Machine Learning Repository, 2012, doi:10.24432/C54S4K. CC BY 4.0.
