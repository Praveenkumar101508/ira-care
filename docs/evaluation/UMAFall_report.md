# IRA CARE – Evaluation of a wrist-worn fall-detection model on UMAFall

3 December 2026. Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom).

## 1. Purpose

IRA CARE is an early-stage smartwatch care platform for older people who live independently: the watch reminds them of routines and medication, lets them ask for help, and alerts the people who look after them when it detects a possible fall. It is in development, has not been deployed to real users, and is not a medical device. This report describes how a wrist-worn fall-detection model behaves on UMAFall, as one input to that development. It is not a clinical validation.

## 2. Data used

- **Dataset:** UMAFall, version 8 on figshare (doi:10.6084/m9.figshare.4214283.v8), the sensor-trace archive `UMAFall_Dataset.zip`, SHA-256 `99b9705f8776165372521969576418cd62b7488ee8c82611b2f27d19a9175929` (MD5 `5ea9f4cb6277272d2f5f3f94e8ed456f`, as figshare publishes it). The video archives were not downloaded for this work.
- **Subjects:** every participant with wrist recordings; falls and daily activities as the dataset labels them.
- **Sensors:** **only the wrist sensor** (the sensor each file's header names WRIST); every other body position is ignored. Accelerometer in g; gyroscope loaded (deg/s) but not used by the model.
- **Placement:** Only the wrist sensor was used, to match the IRA CARE watch.
- **Preprocessing:** resampled to 50 Hz by linear interpolation (the IRA CARE watch's fall-model rate); acceleration in g; 4 s windows aligned at the peak of each candidate impact (the first sample at or above 1.6 g, the watch's own candidate level); labels fall / daily activity with the dataset's own activity code.

## 3. Method

- **Model:** the IRA CARE watch's fall-model architecture: a small 1-D convolutional network (three convolution layers of 16, 32 and 32 filters, a 16-unit dense layer and one output: 6,705 parameters) on the x, y and z acceleration and its magnitude in a 4 s window. It is trained from scratch here. The model shipped in the watch is a different instance of this architecture, trained on other data, and is not changed by this work.
- **Training:** Adam, learning rate 0.001, 12 epochs, batch 128; falls augmented by random rotation and small time shifts; classes weighted by their counts. Seed 20261202.
- **Threshold:** chosen on validation subjects held out of each training set (never on test data): the highest threshold at which the validation falls are caught at least as often as the watch's rule-based detector catches them, plus 0.05, capped at 0.95. No hyperparameter was tuned on test data.
- **Splits:** subject-wise only: no person is in both the training and the test data of any model.
- **Evaluations:**
  1. *within-dataset*: 5-fold subject-wise cross-validation on this dataset alone;
  2. *cross-dataset*: trained on the other datasets, tested on all of this one;
  3. *combined*: trained on the other datasets plus this dataset's training subjects, tested on its held-out subjects (5 folds).
- **Scoring, per recording:** a fall recording is caught when an alarm falls in the annotated fall (WEDA-FALL, with 1 s either side) or anywhere in the recording (UMAFall, SisFall). A daily-activity recording with any alarm is a false positive. AUC uses each recording's highest model score. Detection latency is not measured: recordings are scored whole.

## 4. Results

**Per-fold mean ± standard deviation (within-dataset):** sensitivity 0.952 ± 0.066, specificity 0.938 ± 0.060, precision 0.886 ± 0.095, F1 0.914 ± 0.059, AUC 0.991 ± 0.010.

**Per-fold mean ± standard deviation (combined):** sensitivity 0.916 ± 0.086, specificity 0.928 ± 0.013, precision 0.835 ± 0.059, F1 0.873 ± 0.067, AUC 0.978 ± 0.018.

**Pooled results and confusion matrices** (counts of recordings; a fall caught is a true positive):

| Evaluation | Sensitivity | Specificity | Precision | F1 | AUC | TP | FN | FP | TN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 0.957 | 0.935 | 0.850 | 0.900 | 0.984 | 199 | 9 | 35 | 501 |
| Cross-dataset: trained on WEDA-FALL + SisFall | 0.928 | 0.901 | 0.785 | 0.850 | 0.968 | 193 | 15 | 53 | 483 |
| Combined model, 5 folds (pooled) | 0.938 | 0.933 | 0.844 | 0.888 | 0.978 | 195 | 13 | 36 | 500 |

| Evaluation | Subjects tested | Fall recordings | Daily-activity recordings | Candidate windows in fall recordings | Candidate windows in daily activities | Daily-activity hours | False alarms | False alarms per hour |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 19 | 208 | 536 | 258 | 958 | 2.206 | 36 | 16.3 |
| Cross-dataset: trained on WEDA-FALL + SisFall | 19 | 208 | 536 | 258 | 958 | 2.206 | 65 | 29.5 |
| Combined model, 5 folds (pooled) | 19 | 208 | 536 | 258 | 958 | 2.206 | 42 | 19.0 |

**Per-activity breakdown** (the dataset's own codes):

**Within-dataset, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): forwardFall 4/71, backwardFall 3/73, lateralFall 2/64

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): Aplausing 9/41, HandsUp 8/43, LyingDown_OnABed 6/57, Hopping 3/53, Walking 3/63, Sitting_GettingUpOnAChair 2/64, Bending 1/59, GoDownstairs 1/20, Jogging 1/27, OpeningDoor 1/43

**Cross-dataset: trained on WEDA-FALL + SisFall**

Falls missed, by the dataset's fall code (missed / recordings): backwardFall 6/73, lateralFall 6/64, forwardFall 3/71

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): Aplausing 21/41, HandsUp 16/43, LyingDown_OnABed 5/57, Hopping 4/53, Bending 2/59, Walking 2/63, GoDownstairs 1/20, MakingACall 1/46, Sitting_GettingUpOnAChair 1/64

**Combined model, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): backwardFall 5/73, lateralFall 5/64, forwardFall 3/71

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): Aplausing 14/41, HandsUp 7/43, Hopping 5/53, LyingDown_OnABed 5/57, Jogging 2/27, OpeningDoor 2/43, Sitting_GettingUpOnAChair 1/64

## 5. Findings

- Within UMAFall (wrist sensor only, 5 subject-wise folds) the model caught 199 of 208 falls (sensitivity 0.952 ± 0.066 across folds), with 35 of 536 daily-activity recordings raising an alarm (specificity 0.938 ± 0.061).
- The 2 December run of the same comparison caught 176 of 208 with 7 alarms. Nothing in the method changed: the seeded random state is shared across the datasets in order, and with SisFall present WEDA-FALL's extra cross-dataset training consumed it first, so the UMAFall folds trained differently and chose thresholds of 0.30 to 0.91 instead of 0.95. These estimates move a long way with random state alone; quote them with their run.
- The false alarms came most from clapping (9 of 41), hands up (8 of 43) and lying down on a bed (6 of 57).
- Trained on WEDA-FALL and SisFall only, the model caught 193 of 208 UMAFall falls, with 53 alarms. The combined model caught 195, with 36 alarms.

## 6. Limitations

- The falls are simulated by volunteers onto a mattress, in laboratory conditions. They are not real falls of older people, and real falls differ in how they start, how hard they land and what follows.
- Sensors and placement differ between datasets and from the IRA CARE watch: device, sampling rate, axes, range and body position.
- Recordings are short and scored whole; a day of real wear contains far more ordinary movement than these recordings, so false-alarm rates here are not a day-long rate.
- No real-world validation has been done. These results do not show that the product detects falls in use.

## 7. Attribution

E. Casilari, J. A. Santoyo-Ramón, "UMAFall: Fall Detection Dataset (Universidad de Malaga)", figshare, 2018, doi:10.6084/m9.figshare.4214283.v8.

E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García, "UMAFall: A Multisensor Dataset for the Research on Automatic Fall Detection", *Procedia Computer Science* 110 (2017) 32-39.
