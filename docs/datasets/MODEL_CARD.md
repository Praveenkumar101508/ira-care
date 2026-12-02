# Fall models and the datasets they were trained or evaluated on

Licences and conditions: `LICENCES.md`. A model is listed with every dataset it touched. Kinds of use:
**trained** (its weights learned from the data), **tuned** (a threshold or setting chosen on it), **evaluated**
(only scored on it).

| Model | Status | Trained on | Evaluated on |
| --- | --- | --- | --- |
| Fall model v3 (`watch/app/src/main/assets/fall_model.tflite`) | **Shipped** in every build | BITS-2 (CC BY 4.0), UCI HAR (CC BY 4.0). Candidate 1.6 g and threshold tuned on BITS-2 and UCI HAR, confirmed once on Erciyes (D-115) | WEDA-FALL (held out, F4.f, and the fall experiments); UMAFall version 8, wrist (held out); Erciyes (held out); IPqM-Fall (held out) |
| Fall model v1 | In **no build** since D-082 (its hash is refused by `FallModelReleaseTest`) | An **unofficial** SisFall copy (Zenodo re-upload) and UCI HAR | – |
| Fall gate v4 | **Rejected** (D-119) | UMAFall version 8, wrist | IPqM-Fall |
| Experiment A model (`scripts/training/fall_experiments.py`) | Research only, not in any build; **not yet run** (needs the official SisFall zip) | Official SisFall (all subjects) + UMAFall wrist + WEDA-FALL young participants, subject-wise folds | Held-out WEDA-FALL and UMAFall subjects; WEDA-FALL older participants |
| Experiment B model | Research only, not in any build | UMAFall wrist + WEDA-FALL young participants, subject-wise folds | The same as A |
| Experiment C model | Research only, not in any build | WEDA-FALL young participants only | The same as A |
| Generalisation models (three) | Research only; **not yet run** (need SisFall) | Two of the three datasets | The third |

**A model trained on SisFall** may enter a release build only after the SisFall authors have been told in writing
about that release. The watch build enforces this: `SISFALL_RELEASE_NOTIFIED` in `watch/gradle.properties`.
**Every release** must carry the citations below for each dataset its fall model was trained on, in the flavour's
`THIRD_PARTY_NOTICES.txt`. The release build fails otherwise (`checkFallModelAttribution`).

## Citations and notices

- **WEDA-FALL:** J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3), 1146,
  doi:10.3390/s23031146. *Contains information from WEDA-FALL, which is made available under the ODC Attribution
  License.*
- **SisFall:** A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", *Sensors*
  2017, 17(1), 198, doi:10.3390/s17010198. CC BY 2.5.
- **UMAFall:** E. Casilari, J. A. Santoyo-Ramón, "UMAFall: Fall Detection Dataset (Universidad de Malaga)", figshare,
  2018, doi:10.6084/m9.figshare.4214283.v8; and E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García, "UMAFall: A
  Multisensor Dataset for the Research on Automatic Fall Detection", *Procedia Computer Science* 110 (2017) 32-39.
  CC BY 4.0.
- **BITS-2:** P. Nandi and K.R. Anupama, "BITS-2 Dataset for Fall Detection", Zenodo, 2023, doi:10.5281/zenodo.10013090.
  CC BY 4.0.
- **UCI HAR:** D. Anguita, A. Ghio, L. Oneto, X. Parra, J. L. Reyes-Ortiz, "Human Activity Recognition Using
  Smartphones", UCI Machine Learning Repository, 2012, doi:10.24432/C54S4K. CC BY 4.0.
