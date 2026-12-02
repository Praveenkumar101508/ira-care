# Datasets surveyed for IRA CARE's own models

Round 3, phase 5. Searched on 23 November 2026 through the Kaggle API, the Hugging Face
datasets API, PhysioNet, the UCI repository and Zenodo. "Licence" is what the source
states; a Kaggle re-upload's licence does not override the original author's terms, so the
original is what counts. **Only rows marked "commercial use allowed" may train anything that
ships.** None of these datasets names an identifiable person; the sensor sets are anonymised
subject ids, and the dialogue sets are crowd-written.

**Re-verified on 25 November 2026 (completion register item F1).** Every row below was checked
again on that date against the source named in its "Verified (2026-11-25)" cell. Where the
original source could not be reached from the build environment, the cell says
**not verified: source unreachable from the build environment** and gives the URL to check.
Nothing in a "not verified" cell is a finding: it is the address to read. The weights of the
models the product ships or downloads are in [`docs/ai/MODEL_WEIGHTS.md`](ai/MODEL_WEIGHTS.md).
Permission and licence-confirmation drafts, for the founders to send, are in
[`docs/legal/dataset_permission_requests/`](legal/dataset_permission_requests/); the requests already
sent (SisFall, KFall, UMAFall and WEDA-FALL, 26 November 2026; WEDA-FALL answered on 30 November 2026, the others awaited) are recorded beside
that folder as `docs/legal/*_PERMISSION_REQUEST_2026-11-26.md`.

How the cells are read (and checked by
`supracloud-jarvis/ira/tests/readiness/test_dataset_register.py`):

- **Commercial use**: `yes` (the licence the original source states allows it), `no` (the
  source says non-commercial or research only), or `unclear` (the original terms were not
  readable from here, conflict, or come only from a re-upload). `unclear` is treated as `no`
  for training until confirmed.
- **Used for**: what the repository does with it. `shipped model: training` means weights
  trained on it ship in the product. A row whose use mentions training must have a licence and
  a verification date. A row used for a shipped model may not say `no`, and if it says
  `unclear` it must name the confirmation draft that is waiting to be sent.

## What changed on 26 November 2026

Read at the original sources this time (publisher pages and PubMed Central):

- **FallAllD**: the IEEE DataPort page (doi:10.21227/bnya-mn34) reads "License: Creative Commons
  Attribution", linking to CC BY 4.0. Commercial use with attribution is therefore **permitted**.
  Downloading the files needs a free IEEE DataPort login (owner action). Once downloaded, FallAllD
  can serve as the second wrist dataset for the cross-dataset fall evaluation (F4.f). No author
  email is printed on the page; the courtesy confirmation goes through DataPort's "Send Author a
  Private Message".
- **KFall**: the authors' page (<https://sites.google.com/view/kfalldataset>) confirms access by
  request form after identity and affiliation checks, "© 2021. All Rights Reserved.", and "Readers
  are not allowed to transfer the KFall dataset to any third-parties". The CC BY licence on the
  Frontiers article covers the paper, not the data. Commercial use needs the authors' explicit
  permission. Corresponding author, as printed by Frontiers: Shuping Xiong, KAIST.
- **SisFall**: the paper (PMC5298771) is CC BY 4.0, but that covers the article only. The dataset
  page at the University of Antioquia did not resolve. Corresponding author, as printed in the
  paper: José David López. SisFall stays out of every build (D-077, D-082) whatever the answer.
- **UMAFall**: the figshare page returned a browser challenge, so its licence field still could not
  be read. Prof. Eduardo Casilari, University of Málaga, is the contact (as printed in a related
  open-access paper, PMC7085732).

Permission requests for all four were drafted in the founders' Gmail. *(26 November 2026: SisFall,
KFall and UMAFall were sent at the founders' instruction, as was WEDA-FALL; FallAllD waits on the
founders' DataPort login. Replies are awaited and nothing changes in this register until they are
recorded.)*

## What changed on 25 November 2026

- **SisFall**: the Zenodo record 22212281 states CC BY 4.0, but it names no creator (the
  creator field is "None"), has no description, and was published on 31 August 2026. It is a
  re-upload by an unnamed account, **not** demonstrably the authors' record, as this file said
  before. The authors' own terms (Universidad de Antioquia, SISTEMIC) could not be read from
  here. Commercial use is therefore `unclear`. The shipped watch fall model was trained on it,
  so a confirmation request to the authors was drafted and, on 26 November 2026, **sent**
  ([`SISFALL_PERMISSION_REQUEST_2026-11-26.md`](legal/SISFALL_PERMISSION_REQUEST_2026-11-26.md)); a
  reply is awaited, and the owner had to decide
  whether to keep shipping that model until the answer arrives. *(Later the same day the owner
  decided: the SisFall-trained model is in no build of any kind, debug included (D-077, D-082);
  every build carries fall model v3, trained only on BITS-2 and UCI HAR (D-080).)*
- **KFall**: restricted, per the owner. Access is by request and approval on the authors' page,
  and passing the data on to a third party is not allowed (reported by a search-engine index
  of the official page; the page itself was unreachable). Permission draft written.
- **FallAllD**: the original IEEE DataPort page could not be read; no licence was found for
  the dataset in any reachable source. Commercial use `unclear`; permission draft written.
- **UMAFall**: the owner reports figshare version 8 as CC BY 4.0. A search-engine index of a
  University of Málaga repository record lists *Attribution-NonCommercial 4.0* for an UMAFall
  item; it is not clear whether that record is the dataset or the paper. Neither page was
  reachable from here, so commercial use is `unclear` and a short confirmation draft is
  written.
- **MobiFall**: a search-engine index of the laboratory's page says the data is given on
  request "for non-commercial, research and educational purposes only", after a signed
  database usage agreement. Recorded as `no` (with the caveat that the page itself was not
  read); it was never used.
- **MIMIC-III waveform (matched)**: the licence is the **Open Data Commons Open Database
  License (ODbL) v1.0**, not a generic "Open Data Commons" licence.
- **HARTH, UNIUD, Falls vs Normal Activities**: still allowed, but no script in this
  repository uses them; they were described as if in use. Corrected to "candidate, not used".
- **UNIUD**: uploaded to Kaggle by the authors' laboratory account (MITEL-UNIUD), so the Kaggle
  page is the original source. The phone was worn at the arm, in a pocket and at the wrist, not
  only at the wrist.
- **Wearable PPG, ACC and ECG** (Kaggle): CC BY 4.0, but its own description says "intended
  for research and educational use", and it names no study or institution. `unclear`.
- **BIDSleep epochs** (Kaggle): a reduction of the PhysioNet BIDSleep dataset v1.0.1, which is
  Open Data Commons Attribution License v1.0. The PhysioNet citations are now listed.
- Dataset citations (DOIs and the citation text the sources ask for) were added wherever the
  source gives one. The existing PPG-DaLiA citation is kept.

## Cleared on 1 December 2026 (owner's record; `docs/datasets/LICENCES.md`)

**How this sits with the datasets used before it (reconciled 2 December 2026).** The three-dataset rule governs
new fall training and evaluation from 1 December 2026. It does not rewrite what was done before, and nothing
here is erased:
- **BITS-2 and UCI HAR** (both CC BY 4.0) trained the shipped fall model v3, which stays in every build.
- **Erciyes** (CC BY 4.0) was the shipped pipeline's held-out test (D-113, D-115).
- **IPqM-Fall** (CC BY 4.0) was the frozen hold-out that rejected fall v4 (D-119).
- **UMAFall** was used before the 1 December confirmation for evaluation and v4 development (its row).
- **SisFall:** the v1 model trained on the Zenodo re-upload is in no build (D-082).
Each row keeps its licence, its exact version and what it was used for. A model trained under the new rule is
compared against v3 and must pass the same safety gates before it could replace it.

- **WEDA-FALL, SisFall and UMAFall (version 8) are the only fall datasets cleared for training and evaluation.**
  - WEDA-FALL: ODC-By 1.0, confirmed by its first author on 30 November 2026.
  - SisFall: CC BY 2.5, the official release only, confirmed by Prof. J. D. López on 26 November 2026; the written
    notice was sent on 1 December 2026.
  - UMAFall version 8: CC BY 4.0, confirmed by Prof. E. Casilari on 1 December 2026, covering commercial use,
    training, deployment of trained models, evaluation and cloud processing (respecting data-protection rules).
    Only its sensor traces are used, never its videos.
- **KFall is not cleared**, whatever its row below says. It is not downloaded, loaded or referenced in any code
  until its authors reply.

## Added on 26 November 2026

- **WEDA-FALL** (fall table): its author added an ODC-By 1.0 licence on 20 November 2026, which
  allows commercial use with attribution. Used to evaluate the shipped fall pipeline on another
  dataset (F4.f), not to train anything.
- **WEDA-FALL provenance caveat (26 November 2026).** The owner reports that a separate review
  of the dataset's page in a browser found no clear licence, while the clone used here (commit
  `9bf15151131644e26403eadd11ecd7949e917740`) holds an ODC-By 1.0 `LICENSE` file and a README
  licence statement, both added by the author on 20 November 2026. Until that difference is
  settled with the authors: the F4.f results are kept as a historical record of a run already
  made; **no further commercial training or evaluation uses WEDA-FALL** until the authors confirm
  permission; and no WEDA-FALL data is redistributed (none is in the repository, and none may be
  added). Commercial use is therefore `unclear` in the row below, as this register's own rule
  asks when sources conflict. A permission request was sent to the dataset's contact address on
  26 November 2026 (`docs/legal/WEDA_FALL_PERMISSION_REQUEST_2026-11-26.md`); the caveat stays until
  the reply is recorded here.
- **WEDA-FALL licence confirmed by the authors (reply of 30 November 2026, recorded 1 December 2026).**
  The first author, João Marques, replied in writing with the co-author, Prof. Plinio Moreno, copied.
  The dataset is released under ODC-By v1.0, as its `LICENSE` and README say. In answer to the six
  questions:
  1. the licence covers the whole dataset, including the older participants' recordings;
  2. commercial companies may use it to evaluate fall-detection software;
  3. models may be trained on it for a commercial product, and the trained weights deployed in that product;
  4. the citation already used is fine;
  5. ODC-By does not restrict redistribution as long as attribution is kept (none is intended);
  6. there are no other conditions and no fee; the only requirement is citing the paper.

  The 26 November caveat is therefore settled: commercial use is `yes`, and WEDA-FALL may be used for
  training and evaluation with the citation and the ODC-By notice. The reply itself is kept with the
  company's legal records, not in this repository. Nothing about the data handling changes: copies
  stay outside the repository, and no WEDA-FALL data is committed.
- **GalaxyPPG** (heart table): CC BY 4.0 on the authors' Zenodo record. Used to evaluate the heart
  research pipeline independently, not to train anything.

## Fall detection and daily activity (wrist or body accelerometer and gyroscope)

| Dataset | Where (original source) | Contents | Licence | Commercial use | Used for | Verified (2026-11-25) | Citation and conditions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SisFall | The official release from the authors (SISTEMIC, Universidad de Antioquia): a zip sent by Prof. J. D. López through a link tied to the owner's address, kept unchanged in the owner's private, access-restricted storage. The Zenodo re-upload (record 22212281) is **not** the authors' release and is not used | Waist-worn board: ADXL345 and MMA8451Q accelerometers and ITG3200 gyroscope; 15 fall types and 19 daily activities; 38 subjects (23 young adults, 15 older adults). Rate, resolutions and ranges are read from the release's own Readme by `scripts/training/fall_datasets.py` | CC BY 2.5 (the official release; not CC BY 4.0) | yes | training (fall experiments, `scripts/training/fall_experiments.py`), once the owner gives the zip's path; never in a release build until `SISFALL_RELEASE_NOTIFIED=true` (`docs/datasets/LICENCES.md`). The earlier v1 model trained on the Zenodo copy is in no build (D-082); that script is removed | Confirmed in writing by Prof. J. D. López on 26 November 2026 (owner's record, 1 December 2026): commercial training and deployment of trained weights allowed, cloud processing with team-only access allowed, no fee. The written notice the authors asked for was sent on 1 December 2026. The zip's SHA-256 is recorded in `docs/datasets/LICENCES.md` when it is prepared | Cite: A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", *Sensors* 2017, 17(1), 198, doi:10.3390/s17010198. Only the authors may redistribute the data: never committed, uploaded or shared |
| BITS-2 Dataset for Fall Detection | [Zenodo 10013090](https://zenodo.org/records/10013090), DOI 10.5281/zenodo.10013090; the authors' own record (creators Purab Nandi and K.R. Anupama, BITS Pilani Goa; the same account published the earlier version, record 8082667, whose archive holds the authors' git checkout) | 26 MB zip; custom **left-wrist** band, MPU6500 accelerometer (±8 g) and gyroscope; 16 daily activities and 8 simulated falls, 5 trials each; 41 volunteers, ages not stated. Rate not stated on the record: 50 Hz inferred from the files (timestamps saved truncated); user1 is about 6 Hz and excluded | CC BY 4.0 (stated on the record) | yes | shipped model: training (fall model v3, in every release build of the watch: `scripts/training/fall_model_v3.py`, `docs/ai/fall/MODEL_CARD_V3.md`, D-080); earlier, the v2 candidate, which did not pass its gate (`docs/ai/fall/MODEL_CARD_V2.md`). Data downloaded outside the repository, never committed | Zenodo API read for records 10013090 and 8082667: licence cc-by-4.0, creators as above. The linked preprints (10.20944/preprints202305.0917.v2, 202306.0804.v1) could not be opened from the build environment | Cite: P. Nandi and K.R. Anupama, "BITS-2 Dataset for Fall Detection", Zenodo, 2023, doi:10.5281/zenodo.10013090. Attribution required in the app's licence notices if a model trained on it ships |
| Simulated Falls and Daily Living Activities (Erciyes) | [UCI 455](https://archive.ics.uci.edu/dataset/455/simulated+falls+and+daily+living+activities+data+set), doi:10.24432/C52028; creators A.T. Özdemir and B. Barshan | 1.2 GB zip of RAR archives; six Xsens MTw IMUs (head, chest, waist, **right wrist** 340537, thigh, ankle), accelerometer in m/s², gyroscope, magnetometer, 25 Hz; 20 simulated fall types and 16 daily activities, about 5 repetitions; 17 volunteers (10 men, 7 women in this archive), adults in their twenties per the info files | CC BY 4.0 (stated on the UCI page: "for any purpose, provided that the appropriate credit is given") | yes | **evaluation only, held out:** the shipped pipeline's out-of-sample test (`scripts/eval/fall_erciyes_eval.py`, `docs/ai/fall/ERCIYES_EVAL.md`, D-113); nothing trained or tuned on it. Fetched and unpacked outside the repository; never committed | UCI page read 28 November 2026 (licence, sensors, citation); `Information.pdf` in the archive (sensor codes, rates) | Cite: Özdemir, A.T. & Barshan, B. (2014), UCI, doi:10.24432/C52028, and *Sensors* 2014, 14, 10691-10708. CC BY 4.0: credit in every publication of results (`ERCIYES_EVAL.md` carries it) |
| WEDA-FALL (Wrist Elderly Daily Activity and Fall) | [GitHub joaojtmarques/WEDA-FALL](https://github.com/joaojtmarques/WEDA-FALL), the first author's own repository; commit used `9bf15151131644e26403eadd11ecd7949e917740` (20 November 2026, "Adds LICENSE and citation") | 168 MB repository; Fitbit Sense on the wrist, accelerometer (m/s², ±4 g per axis), gyroscope and orientation, 50 Hz (fall files actually 40 Hz), with 40, 25, 10 and 5 Hz copies and hand-marked fall intervals; 14 young volunteers (8 fall types onto a mattress, 350 falls; 11 daily activities, 462 recordings) and 11 older adults aged 77 to 95 (daily activities only, 157 recordings) | Open Data Commons Attribution License (ODC-By) v1.0. `LICENSE` in the clone is the ODC-By 1.0 text (SHA-256 `11a6d83734845ad09d809667aa219857a5b985b28c258a2eebf5677668a6bd3b`). README, exactly: "The data in this project is licensed under the [Open Data Commons Attribution License (ODC-By) v1.0](https://opendatacommons.org/licenses/by/1-0/). You are free to share, modify, and use the data, including for commercial purposes, provided you give appropriate attribution by citing the paper above." **Confirmed by the authors in writing (reply of 30 November 2026, see the note above the table):** the licence covers the whole dataset; commercial evaluation, commercial training and deployment of trained weights are allowed; no fee or other condition beyond citing the paper. (The 26 November caveat, a browser review that found no clear licence, is settled by that reply.) | yes | so far, evaluation only: the cross-dataset test of the shipped fall pipeline, nothing trained on it (`scripts/eval/fall_cross_weda.py`, `docs/ai/fall/CROSS_DATASET_WEDA.md`, requirement F4.f). Data cloned outside the repository and deleted after the run; only results are kept. Training and further evaluation are allowed from 30 November 2026; data copies stay outside the repository | Read in the clone on 2026-11-26: `LICENSE` (ODC-By 1.0) and the README's licence section, both added by the author on 2026-11-20 (the data files date from 2022) | Cite: J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3), 1146. ODC-By 4.3: publicly used results carry the notice "Contains information from WEDA-FALL, which is made available under the ODC Attribution License", with both links (in `CROSS_DATASET_WEDA.md` and its JSON) |
| IPqM-Fall | [Zenodo 20431609](https://zenodo.org/records/20431609), doi:10.5281/zenodo.20431609 (record of 1 June 2026); the archive's SHA-256 is fixed in `docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json` | Samsung Galaxy Watch 4 on each wrist, 90 Hz; falls (including armed variants), daily activities and military operations; 15 military personnel, 3,231 recordings | CC BY 4.0 (stated on the record) | yes | **evaluation only, held out, once:** the frozen hold-out for fall v4 (`scripts/eval/fall_ipqm_eval.py`, `docs/ai/fall/V4_IPQM_RESULT.md`, `docs/ai/fall/ipqm_eval.json`, D-119, 1 December 2026): v4 rejected, the shipped pipeline caught 1023 of 1131 fall recordings. Now spent as a hold-out (a further candidate needs a further independent set). Not one of the three datasets cleared for new training; nothing was trained on it. Data fetched outside the repository; never committed | Zenodo record read when the protocol was frozen (licence, version, files); listed as accepted in `docs/legal/DATASET_CANDIDATES_2026-11-26.md` | Cite the Zenodo record, doi:10.5281/zenodo.20431609, as the record asks. CC BY 4.0: credit in every publication of results (`V4_IPQM_RESULT.md`) |
| KFall | Original: the authors' page, <https://sites.google.com/view/kfalldataset> (Korea Advanced Institute of Science and Technology). Re-upload seen: [Kaggle usmanabbasi2002/kfall-dataset](https://www.kaggle.com/datasets/usmanabbasi2002/kfall-dataset) | 148 MB; low-back IMU (accelerometer, gyroscope, Euler angles), 100 Hz; 15 fall types, 21 activities; 32 young adults | Restricted: access by request and approval on the authors' page (owner's correction; the page itself not read here). The Kaggle copy says MIT, which does not override the authors' terms; no until permission is granted | no | not used (was listed as a possible cross-dataset check; no script uses it) | Kaggle page read (licence field: MIT; uploader Usman Abbasi, not an author). Authors' page **not verified: source unreachable from the build environment**; check <https://sites.google.com/view/kfalldataset>. A search-engine index of that page reports: requests are reviewed with the requester's identity and affiliation, access is granted by email, and the data may not be passed to any third party. Permission request (sent 26 November 2026, reply awaited): `docs/legal/KFALL_PERMISSION_REQUEST_2026-11-26.md` | Cite: X. Yu, J. Jang, S. Xiong, "A Large-Scale Open Motion Dataset (KFall) and Benchmark Algorithms for Detecting Pre-impact Fall of the Elderly Using Wearable Inertial Sensors", *Frontiers in Aging Neuroscience* 2021, doi:10.3389/fnagi.2021.692865 (as indexed; the article page was unreachable; use the citation format the KFall page gives). Do not use the Kaggle copy |
| MobiFall v2.0 | Original: Biomedical Informatics Laboratory, Hellenic Mediterranean University, <https://bmi.hmu.gr/> . Re-upload seen: [Kaggle sha0401/mobifall-dataset-v2-0](https://www.kaggle.com/datasets/sha0401/mobifall-dataset-v2-0) | 95 MB; smartphone in a trouser pocket, accelerometer + gyroscope, up to 100 Hz; 24 subjects | Original: given on request for non-commercial, research and educational purposes only, after a signed database usage agreement (search-engine index of the laboratory's page). The Kaggle copy says Apache 2.0, which does not override that | no | not used | Kaggle page read (licence field: Apache 2.0; uploader "Sha-Bytes", not an author). Laboratory page **not verified: source unreachable from the build environment**; check <https://bmi.hmu.gr/?p=1642>. **Laboratory page read in a browser by the owner on 27 November 2026** (the link now goes to <https://bmi.hmu.gr/el/the-mobifall-and-mobiact-datasets/>): no open licence; the data is given by email to bmi@hmu.gr for non-commercial, research and educational purposes only, after a signed database usage agreement. The register's "no" stands | Cite: G. Vavoulas, M. Pediaditis, C. Chatzaki, E. G. Spanakis, M. Tsiknakis, "The MobiFall Dataset" (2014), as the laboratory asks (as indexed; check the full reference on the laboratory page). No permission draft: research-only terms, and it is not needed |
| UMAFall | Original: figshare, <https://figshare.com/articles/dataset/UMA_ADL_FALL_Dataset_zip/4214283> (version 8, DOI 10.6084/m9.figshare.4214283.v8), Universidad de Málaga | 85 MB; smartphone + 4 wearable IMUs (one at the wrist), 20 Hz (wearables); 17 subjects | CC BY 4.0: the figshare record, version 8 (posted 1 December 2025), states it (read in a browser by the owner on 27 November 2026). The University of Málaga repository record that lists Attribution-NonCommercial 4.0 was not re-read; the figshare version is the one to use | yes | **corrected on 2 December 2026 (it said "not used"):** (1) evaluation of the shipped pipeline on its wrist traces, held out (`scripts/eval/fall_umafall_eval.py`, `docs/ai/fall/UMAFALL_EVAL.md`, 30 November 2026), from `UMAFall_Dataset_corrected_version.zip`; (2) development of the rejected v4 candidate, leave-one-subject-out (`scripts/training/fall_v4_train.py`, D-119, 1 December 2026), from the same archive; (3) the fall experiments and per-dataset reports (`scripts/training/fall_experiments.py`, `scripts/training/fall_reports.py`, 1 December 2026), from `UMAFall_Dataset.zip`. The two archives were not mixed within any run; each run's archive is named in its evidence. Sensor traces only, never the videos | figshare and the Málaga repository: **not verified: source unreachable from the build environment**; check <https://figshare.com/articles/dataset/UMA_ADL_FALL_Dataset_zip/4214283> (licence field of version 8). Confirmation request (sent 26 November 2026, reply awaited): `docs/legal/UMAFALL_PERMISSION_REQUEST_2026-11-26.md`. **figshare page read in a browser by the owner on 27 November 2026:** CC BY 4.0, version 8, DOI 10.6084/m9.figshare.4214283; publications that use it must cite the figshare page and either Santoyo-Ramón et al., *Sensors* 18(4):1155 (2018) or Casilari et al., *Procedia Computer Science* 110:32-39 (2017). **University of Málaga research portal** (<https://portaldelainvestigacion.uma.es/documentos/67a9c7ce19544708f8c73222>, reported by the owner's research on 27 November 2026; the page is not reachable from the build machine): UMAFall version 8, released 1 December 2025, DOI 10.6084/m9.figshare.4214283.v8, CC BY 4.0. Two official records now give CC BY 4.0 for version 8. The earlier Attribution-NonCommercial listing (<https://riuma.uma.es/xmlui/handle/10630/41001>, seen only through a search index) could not be opened, so whether it describes an earlier release or the paper is still unknown; only version 8 is approved, and only once its file is downloaded with its checksum recorded | Cite: the figshare record (DOI 10.6084/m9.figshare.4214283.v8) and either J. A. Santoyo-Ramón, E. Casilari, J. M. Cano-García, *Sensors* 18(4):1155 (2018), or E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García, "UMAFall: A Multisensor Dataset for the Research on Automatic Fall Detection", *Procedia Computer Science* 110 (2017) 32-39, as the record asks |
| FallAllD (derived) | Original: IEEE DataPort, <https://ieee-dataport.org/open-access/fallalld-comprehensive-dataset-human-falls-and-activities-daily-living> . Derived copy seen: [Kaggle sankalpsinghvishen/derived-fallalld-dataset](https://www.kaggle.com/datasets/sankalpsinghvishen/derived-fallalld-dataset) | 569 MB; wrist, waist and neck IMUs, 238 Hz; 15 subjects | CC BY 4.0: the IEEE DataPort page reads "License: Creative Commons Attribution" (read 2026-11-26) | yes | not used | Kaggle page read (licence field: CC0; uploader Sankalp Singh). IEEE DataPort page and its terms **not verified: source unreachable from the build environment**; check the dataset page above and <https://ieee-dataport.org/ieee-dataport-terms-use>. Permission draft: `docs/legal/dataset_permission_requests/FALLALLD.md`  IEEE DataPort page read on 2026-11-26: licence CC BY 4.0; download needs a free IEEE DataPort login. | Cite: M. Saleh, M. Abbas, R. L. B. Jeannès, "FallAllD: An Open Dataset of Human Falls and Activities of Daily Living for Classical and Deep Learning Applications", *IEEE Sensors Journal*, doi:10.1109/JSEN.2020.3018335 (as given in the derived Kaggle copy's description; check on the DataPort page) |
| Falls vs Normal Activities | [Kaggle enricogrimaldi/falls-vs-normal-activities](https://www.kaggle.com/datasets/enricogrimaldi/falls-vs-normal-activities) (the collector's own upload) | 1.3 MB; accelerometer + gyroscope, 20 Hz, 242 observations of 20 s | MIT (stated) | yes | not used (too small and featurised to train on; no script uses it) | Kaggle page read, <https://www.kaggle.com/datasets/enricogrimaldi/falls-vs-normal-activities>: licence field MIT, creator Enrico Grimaldi | MIT: keep the copyright and licence notice with any copy. No paper is named |
| UCI HAR (smartphones) | [UCI 240](https://archive.ics.uci.edu/dataset/240/human+activity+recognition+using+smartphones), DOI 10.24432/C54S4K | 10,299 windows; waist smartphone accelerometer + gyroscope, 50 Hz; six activities, no falls; 30 subjects, 19 to 48 | CC BY 4.0 (stated on the page) | yes | shipped model: training (daily-activity negatives for the watch fall model: walking, sitting, lying, stairs) | UCI page read, <https://archive.ics.uci.edu/dataset/240/human+activity+recognition+using+smartphones>: CC BY 4.0, "sharing and adaptation of the datasets for any purpose, provided that the appropriate credit is given" | Cite: J. Reyes-Ortiz, D. Anguita, A. Ghio, L. Oneto, X. Parra (2013), Human Activity Recognition Using Smartphones [Dataset], UCI Machine Learning Repository, doi:10.24432/C54S4K; and D. Anguita, A. Ghio, L. Oneto, X. Parra, J. L. Reyes-Ortiz, "A Public Domain Dataset for Human Activity Recognition using Smartphones", ESANN 2013 |
| WISDM Smartphone and Smartwatch Activity and Biometrics | [UCI 507](https://archive.ics.uci.edu/dataset/507/wisdm+smartphone+and+smartwatch+activity+and+biometrics+dataset), DOI 10.24432/C5HK59 | 310 MB zip; LG G Watch on the dominant wrist and a phone in the pocket, accelerometer (m/s²) and gyroscope (rad/s), nominal 20 Hz; 18 activities of 3 minutes each, no falls; 51 adult volunteers, ages not stated | CC BY 4.0 (stated on the page) | yes | shipped model: training (IRA Care Activity, on the watch: `watch/app/src/main/assets/activity_model.json`, with its CC BY notice beside it; watch accelerometer and gyroscope only, never the phone files; the subject id kept each person in one fold and was never used to identify anyone; `scripts/training/activity_wisdm.py`, `docs/ai/activity/MODEL_CARD.md`). The estimate stays on the watch; nothing alerts on it. Data downloaded outside the repository, never committed | UCI page read, <https://archive.ics.uci.edu/dataset/507/wisdm+smartphone+and+smartwatch+activity+and+biometrics+dataset>: "licensed under a Creative Commons Attribution 4.0 International (CC BY 4.0) license. This allows for the sharing and adaptation of the datasets for any purpose"; archive SHA-256 6e0147f1…5469 | Cite: G. Weiss (2019), WISDM Smartphone and Smartwatch Activity and Biometrics Dataset [Dataset], UCI Machine Learning Repository, doi:10.24432/C5HK59. Attribution required in the licence notices if a model trained on it ships |
| HARTH | [UCI 779](https://archive.ics.uci.edu/dataset/779/harth), DOI 10.24432/C5NC90 | 6.46 M samples; two accelerometers (thigh, lower back), 50 Hz; 12 free-living activities, no falls; 22 subjects | CC BY 4.0 (stated on the page) | yes | not used (candidate for free-living negatives) | UCI page read, <https://archive.ics.uci.edu/dataset/779/harth>: CC BY 4.0 | Cite: A. Logacjov, A. Kongsvold, K. Bach, H. B. Bårdstu, P. J. Mork, HARTH [Dataset], UCI Machine Learning Repository, doi:10.24432/C5NC90; and "HARTH: A Human Activity Recognition Dataset for Machine Learning" (Logacjov, Bach, Kongsvold, Bårdstu, Mork, 2021) |
| UNIUD daily activities (UNIUD DA-AD) | [Kaggle vdellamea/uniud-daily-activities-accelerometer-dataset](https://www.kaggle.com/datasets/vdellamea/uniud-daily-activities-accelerometer-dataset) (uploaded by the authors' laboratory account, MITEL-UNIUD) | 1.6 MB; smartphone accelerometer at the arm, in a pocket and at the wrist; 8 household activities; 10 subjects | CC BY 4.0 (stated) | yes | not used (candidate for wrist daily-activity negatives) | Kaggle page read: licence field CC BY 4.0, creator MITEL-UNIUD | Cite (the page asks for it): V. Della Mea, O. Quattrin, M. Parpinel, "A feasibility study on smartphone accelerometer-based recognition of household activities and influence of smartphone position", *Informatics for Health and Social Care* 42:4 (2017) 321-334, doi:10.1080/17538157.2016.1255214 |

## Heart rate and PPG

| Dataset | Where (original source) | Contents | Licence | Commercial use | Used for | Verified (2026-11-25) | Citation and conditions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PPG-DaLiA | [UCI 495](https://archive.ics.uci.edu/dataset/495/ppg+dalia), DOI 10.24432/C53890 | 8.3 M samples; wrist PPG 64 Hz, wrist accelerometer 32 Hz, chest ECG reference; 15 subjects, daily activities | CC BY 4.0 (stated on the page) | yes | shipped model: training (IRA Care Heart learned candidate selector, `supracloud-jarvis/ira/care/models/heart_selector.json`, trained on all 15 subjects) and evaluation (F3: leave-one-subject-out evaluation of it and of the classical estimator, `scripts/training/heart_ppg_dalia.py`, results and model card in `docs/ai/heart/`). Downloaded outside the repository; the shipped JSON holds tree weights only. One 300 s excerpt of subject S1 (237 KB, `supracloud-jarvis/ira/care/research_samples/ppg_dalia_s1_excerpt.json`) is redistributed for research mode (D-086) with attribution and a statement of the changes, in the file and in `NOTICE`, as CC BY 4.0 requires; nothing else from the dataset is committed | UCI page read, <https://archive.ics.uci.edu/dataset/495/ppg+dalia>: CC BY 4.0, "sharing and adaptation ... for any purpose, provided that the appropriate credit is given". Re-read 2026-11-25 for the learned model: the page still states CC BY 4.0 (link to the 4.0 legal code); UCI API record 495 gives DOI 10.24432/C53890; archive SHA-256 `5772387956e3...a1f3` matched. Re-downloaded 2026-11-26 from the same URL for the research fallback rule (D-094, `scripts/training/heart_fallback_rule.py` and the held-out re-run); SHA-256 matched; deleted afterwards | Cite: A. Reiss, I. Indlekofer, P. Schmidt, K. Van Laerhoven, "Deep PPG: Large-Scale Heart Rate Estimation with Convolutional Neural Networks", *Sensors* 2019, 19(14), 3079; and the dataset, Reiss, A., Indlekofer, I., Schmidt, P. (2019), PPG-DaLiA [Dataset], UCI Machine Learning Repository, doi:10.24432/C53890 |
| GalaxyPPG | [Zenodo 14635823](https://zenodo.org/records/14635823), DOI 10.5281/zenodo.14635823, the authors' own record (Sangjun Park, Dejiang Zheng, Uichin Lee, KAIST); archive MD5 `d9a48bfcd07928fb22b96dc40cf2e7d4` | 482 MB zip (1.9 GB unpacked); Galaxy Watch 5 green PPG 25 Hz and accelerometer (m/s²), Empatica E4 BVP 64 Hz and accelerometer 32 Hz (1/64 g), Polar H10 chest ECG 130 Hz with its own heart rate and RR; 24 adults aged 20 to 29 (no Galaxy Watch data or events for P01); baseline, stress tasks, typing, standing, walking, jogging, running and rests | CC BY 4.0 (the Zenodo record's licence field: `cc-by-4.0`) | yes | evaluation only: an independent test of the heart research pipeline and the shipped learned selector, nothing trained on it (`scripts/eval/heart_cross_galaxyppg.py`, `docs/ai/heart/CROSS_DATASET_GALAXYPPG.md`). Read from the archive outside the repository and deleted after the run; only results are kept | Zenodo API read on 2026-11-26, <https://zenodo.org/api/records/14635823>: licence `cc-by-4.0`, creators as above, published 2025-01-20, version 1.0.0 | Cite: S. Park, D. Zheng, U. Lee, "GalaxyPPG: A PPG Signal Dataset Collected in Semi-Naturalistic Settings Using Galaxy Watch", Zenodo, 2025, doi:10.5281/zenodo.14635823, and the data descriptor in *Scientific Data* (2025), doi:10.1038/s41597-025-05152-z (as given; the article page was not opened). CC BY 4.0 requires credit |
| Wearable PPG, ACC and ECG heart rate | [Kaggle antonjuk/wearable-ppg-acc-and-ecg-heart-rate-dataset](https://www.kaggle.com/datasets/antonjuk/wearable-ppg-acc-and-ecg-heart-rate-dataset) | 347 MB; 62 sessions, 27,636 ten-second windows of wrist PPG + accelerometer with ECG-derived heart rate | CC BY 4.0 (licence field), but the description says "intended for research and educational use"; no study, institution or ethics approval named | unclear | not used (reference only) | Kaggle page read: licence field CC BY 4.0, uploader "antonjuk" | No citation given. Provenance and consent unknown: do not train on it |
| MIMIC-III waveform (matched) | [PhysioNet mimic3wdb-matched 1.0](https://physionet.org/content/mimic3wdb-matched/1.0/), DOI 10.13026/c2294b | very large; bedside monitor waveforms; hospital patients | Open Data Commons Open Database License (ODbL) v1.0; open access | yes | not used (not relevant to a wrist device) | PhysioNet page read, <https://physionet.org/content/mimic3wdb-matched/1.0/>: ODbL v1.0, open access | ODbL: attribution, share-alike for a public adapted database. Cite: B. Moody, G. Moody, M. Villarroel, G. D. Clifford, I. Silva (2020), MIMIC-III Waveform Database Matched Subset (version 1.0), PhysioNet; A. E. W. Johnson et al., "MIMIC-III, a freely accessible critical care database", *Scientific Data* 3, 160035 (2016); and the PhysioNet standard citation (Pollard et al., 2026, *Nature Health*) |

## Sleep

| Dataset | Where (original source) | Contents | Licence | Commercial use | Used for | Verified (2026-11-25) | Citation and conditions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Sleep-EDF Expanded | [PhysioNet sleep-edfx 1.0.0](https://physionet.org/content/sleep-edfx/1.0.0/), DOI 10.13026/C2X676 | 8.1 GB; polysomnography (EEG, EOG, EMG), 100 Hz, with sleep stages; 197 nights, 20 to 101 years | Open Data Commons Attribution License v1.0 (stated) | yes | not used (reference; a watch has no EEG) | PhysioNet page read, <https://physionet.org/content/sleep-edfx/1.0.0/>: ODC Attribution v1.0, open access | Cite (the page asks for it): B. Kemp, A. H. Zwinderman, B. Tuk, H. A. C. Kamphuisen, J. J. L. Oberyé, "Analysis of a sleep-dependent neuronal feedback loop: the slow-wave microcontinuity of the EEG", *IEEE-BME* 47(9):1185-1194 (2000); and the PhysioNet standard citation (Pollard et al., 2026, *Nature Health*, doi:10.1038/s44360-026-00096-z) |
| BIDSleep Apple Watch sleep epochs | Kaggle reduction [menes97/bidsleep-apple-watch-sleep-epochs](https://www.kaggle.com/datasets/menes97/bidsleep-apple-watch-sleep-epochs) of the original [PhysioNet bidsleep-dataset 1.0.1](https://physionet.org/content/bidsleep-dataset/1.0.1/), DOI 10.13026/rees-1092 | 12 MB; 30 s epochs of Apple Watch heart rate and accelerometer with expert-corrected Dreem 2 stages; 47 adults, 253 nights | Open Data Commons Attribution License v1.0 (original, on PhysioNet; the Kaggle reduction states the same) | yes | not used (candidate for a later wrist sleep model) | PhysioNet page read, <https://physionet.org/content/bidsleep-dataset/1.0.1/>: ODC Attribution v1.0, open access. Kaggle page read: ODC-By | Cite: T. Song, Y. Zhang, Z. Zhou, J. Dutta (2026), A Multi-Night Instantaneous Heart Rate and Accelerometry Dataset with EEG Sleep Stage Labels (version 1.0.1), PhysioNet, doi:10.13026/rees-1092; T.-A. Song et al., "AI-driven sleep staging using instantaneous heart rate and accelerometry: Insights from an Apple Watch study", *IEEE Transactions on Biomedical Engineering* (2025), doi:10.1109/TBME.2025.3612158; and the PhysioNet standard citation. The authors ask for subject-level splits |

## Empathetic, elderly and care conversations

| Dataset | Where (original source) | Contents | Licence | Commercial use | Used for | Verified (2026-11-25) | Citation and conditions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EmpatheticDialogues | [Hugging Face facebook/empathetic_dialogues](https://huggingface.co/datasets/facebook/empathetic_dialogues) | 25 k crowd-written emotional situations and empathetic replies | CC BY-NC 4.0 (stated) | no | not used (for anything that ships); the Kaggle re-upload (CC BY-NC-SA) is the same | Hugging Face API read, <https://huggingface.co/api/datasets/facebook/empathetic_dialogues>: `license: cc-by-nc-4.0` | Cite if ever used for research: H. Rashkin, E. M. Smith, M. Li, Y.-L. Boureau, "Towards Empathetic Open-domain Conversation Models: a New Benchmark and Dataset", ACL 2019 (the citation in the Hugging Face dataset card) |
| Empathetic conversational model benchmark | [Kaggle thedevastator/empathetic-conversational-model-benchmark](https://www.kaggle.com/datasets/thedevastator/empathetic-conversational-model-benchmark) | 4.7 MB; a re-packaging of the above | CC0 on Kaggle, but derived from a CC BY-NC source, which the re-uploader cannot relicense | no | not used | Kaggle page read: licence field CC0, description names Hugging Face `empathetic_dialogues` as the source | As above |
| Mental health conversational training data | [Kaggle nguyenletruongthien/mental-health](https://www.kaggle.com/datasets/nguyenletruongthien/mental-health) | 97 MB; "510,000+" counsellor-style exchanges, community discussions and synthetic conversations from several sources | CC BY 4.0 (licence field); provenance mixed and not itemised | unclear | not used (medical-adjacent advice is exactly what IRA must not learn) | Kaggle page read: licence field CC BY 4.0, creator Nguyen Le Truong Thien | The sources it combines are not named, so their own terms cannot be checked |
| Elderly or care-specific conversation sets | searched "elderly care conversation", "medication reminder dialogue" on Kaggle and Hugging Face (23 November 2026) | — | none found | — | — | not repeated | — |

**Conversation training therefore uses no public dialogue dataset.** The fine-tuning set is
synthetic: care conversations generated by the chosen base model from the care context
(check-in kinds, routines, medication due, the person's preferred name) and filtered by the
product's own rules (no diagnosis words, no advice, warm, short, one question), plus the
hand-written evaluation turns' categories as prompts. The whole generation is a script in
this repository (`scripts/training/`), so it can be repeated and audited.
Version 1.1.0 of that set is committed (`docs/ai/conversation/dataset/`, 522 examples, every label
checked against the product's own readers, no held-out item nearly copying a train item, nothing nearly
copying the product evaluation set); its datasheet is
[`docs/ai/conversation/DATASET_CARD.md`](ai/conversation/DATASET_CARD.md). The base model's own
terms (Gemma 4, Apache 2.0) are recorded in [`docs/ai/MODEL_WEIGHTS.md`](ai/MODEL_WEIGHTS.md).

## Speech recognition (evaluation)

| Dataset | Where (original source) | Contents | Licence | Commercial use | Used for | Verified (2026-11-25) | Citation and conditions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LibriSpeech test-clean | Original: OpenSLR SLR12, <https://www.openslr.org/12> (not reachable from the build machine). Copy used: Hugging Face `openslr/librispeech_asr`, `all/test.clean/0000.parquet` | 2,620 utterances of read English audiobook speech, 40 speakers; ages not recorded | CC BY 4.0 (stated on the Hugging Face card; OpenSLR states CC BY 4.0) | yes | evaluation only: the speech-recognition accuracy harness (F8.b), `scripts/eval/speech_wer.py`; never trained on. Downloaded outside the repository, never committed | Hugging Face API read for `openslr/librispeech_asr`: `license: cc-by-4.0`, not gated. Original page **not verified: source unreachable from the build environment**; check <https://www.openslr.org/12>. **OpenSLR page read in a browser by the owner on 27 November 2026** (<https://openslr.org/12/>): CC BY 4.0, audio from LibriVox public-domain audiobooks; cite Panayotov et al., ICASSP 2015. The original and the copy used agree | Cite: V. Panayotov, G. Chen, D. Povey, S. Khudanpur, "Librispeech: an ASR corpus based on public domain audio books", ICASSP 2015 |
| Mozilla Common Voice | Mozilla Data Collective, <https://datacollective.mozillafoundation.org> (since October 2025 the only source; the Hugging Face repositories now hold a notice, not data) | crowd-sourced read speech with self-reported age bands, including sixties, seventies and eighties | CC0 1.0: Mozilla's dataset catalogue lists Common Voice Scripted Speech 27.0, English, as CC0-1.0 (MP3, about 88.43 GB); Mozilla's documentation states CC0 for its language datasets and forbids attempts to identify speakers | yes | not used: downloading needs an account that accepts the Data Collective's terms, which is the owner's to accept; the site was also unreachable from the build machine. Wanted for F8.c, recognition accuracy on older speakers | Hugging Face API read for `mozilla-foundation/common_voice_17_0`: two files, a README pointing to the Data Collective. Data Collective **not verified: source unreachable from the build environment**. **Data Collective homepage read in a browser by the owner on 27 November 2026** (the link now goes to <https://mozilladatacollective.com/>): no licence on the homepage; each dataset carries its own terms, set by its uploader (open, community-governed or paid). The Common Voice release's own page is still to be read before use. **Mozilla catalogue** (<https://commonvoice.mozilla.org/en/datasets>) and **documentation** (<https://common-voice.github.io/common-voice-docs/en/datasets/data-rights/>), reported by the owner's research on 27 November 2026; the page is not reachable from the build machine. The download itself still needs a Data Collective account whose terms the owner accepts; only the English subset with self-reported ages of sixties and over, plus a matched comparison set, would be fetched, to a remote machine, never the whole 88 GB | Cite per the Data Collective's terms when used |

## Blocked here, for the owner

- From the build environment on 25 November 2026 these hosts could not be reached (the
  network proxy refused them, or they did not resolve): `sistemic.udea.edu.co`,
  `sites.google.com`, `figshare.com`, `api.figshare.com`, `riuma.uma.es`,
  `ieee-dataport.org`, `bmi.hmu.gr`, `www.mdpi.com`, `doi.org`, `www.frontiersin.org`,
  `pmc.ncbi.nlm.nih.gov` and `ai.google.dev`. The original terms of SisFall, KFall, MobiFall,
  UMAFall and FallAllD were therefore not read; each row says which page to open.
  Search-engine summaries of some of those pages were used only to find the right page and
  contact route, never as verification.
- Reachable and read: `archive.ics.uci.edu`, `zenodo.org`, `physionet.org`, `huggingface.co`,
  `www.kaggle.com` (each dataset page's embedded metadata), `ollama.com` and
  `registry.ollama.ai`.
- Kaggle notebook output files download through `www.kaggleusercontent.com`, which is not
  allowed either; training results are read back through the notebook log instead (see
  `docs/MODEL_CHOICE.md`), which is enough for metrics and for a small TensorFlow Lite model
  carried as text.
- **SisFall (decided).** The SisFall-trained v1 is in no build of any kind (D-077, D-082); every
  build carries fall model v3, trained only on BITS-2 and UCI HAR (D-080). SisFall stays out of
  every build until its original rights are established; the confirmation request to the
  authors was drafted, and sent on 26 November 2026.

**Re-read at source, 27 November 2026.** Every row with a published source was read again where its licence is stated, by `scripts/legal/verify_licence_sources.py`; the results, and the sources that could not be reached from the build machine, are in `docs/legal/LICENCE_SOURCE_CHECK.md`. No row disagreed with its source.

## Owner's browser check, 29 November 2026

The six sources this environment cannot reach, read by the owner in a browser on 29 November 2026.
Nothing was downloaded and no terms were accepted.

| Row | What the page says | What it changes |
|---|---|---|
| SisFall | Down: both <http://sistemic.udea.edu.co/en/investigacion/proyectos/english-falls/> and <https://sistemic.udea.edu.co/> give a browser error (also down on 27 November) | nothing: the authors' own terms are still unread, so SisFall stays excluded from commercial training and from every build (D-077, D-082), and F1.a stays short of accepted |
| MobiFall v2.0 | Still by request only: email bmi@hmu.gr; non-commercial, research and educational use only; a signed usage agreement | confirms the register's "no": excluded from commercial training; nothing depends on it |
| UMAFall | CC BY 4.0 on figshare version 8 (posted 1 December 2025, DOI 10.6084/m9.figshare.4214283.v8); version 7 (2018) is also CC BY 4.0. The non-commercial record <https://riuma.uma.es/xmlui/handle/10630/41001> now says "No item found for the identifier", and a RIUMA search for "UMAFall" finds nothing | the conflicting non-commercial listing no longer exists; every figshare version read says CC BY 4.0. **Approved for training and evaluation, with attribution (30 November 2026):** version 8's four files were downloaded on a runner, each matched figshare's MD5, and the SHA-256 of each was recorded (`docs/evidence/dataset_provenance/umafall_v8_provenance.json`; F1.g accepted). No data is kept in the repository |
| LibriSpeech test-clean | CC BY 4.0 (<https://www.openslr.org/12>, "License: CC BY 4.0") | agrees with the register and the Hugging Face copy used |
| Mozilla Common Voice | "Common Voice Scripted Speech 27.0 - English" (dataset ID `cmu5jplf300nwmh07iqvk9leo`, `cv-corpus-27.0-2026-09-11`, released 17 September 2026, 88.43 GB) is CC0-1.0. Conditions on the page: do not try to identify speakers; do not re-host or re-share the dataset ("By downloading this data you agree to not determine the identity of speakers"). Download is on mozilladatacollective.com, behind a sign-in. Speakers who gave their age: 917 in their sixties, 365 in their seventies, 55 in their eighties, 12 in their nineties. A British English subset (6.97 GB, CC0-1.0, version 26.0) is also published | the exact release is now recorded. F8.c (accuracy on older speakers) is possible with it; downloading means signing in and agreeing to those conditions, which is the owner's decision |
| Gemma 4 | <https://ai.google.dev/gemma/docs/gemma_4_license> redirects to <https://gemma.ai/resources/apache-2/>: Apache License 2.0. The separate "Gemma Terms of Use" (<https://gemma.ai/resources/terms/>, last modified 1 April 2026) applies only to the models in its appendix (Gemma 1 to 3, Gemma 3n and others) and says "For Gemma 4 terms, see the Gemma 4 license" | confirms Apache 2.0 for every Gemma 4 model IRA CARE ships. The Gemma 3 and 3n models named in IRA's inherited model layer (`reasoning/model_profiles.py`) are under the Terms of Use: IRA CARE's conversation now refuses them by name and no longer hands `IRA_CARE_MODEL=local` to that layer (`care/conversation.py`, `licence_refused`) |

