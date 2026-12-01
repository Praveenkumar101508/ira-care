# IRA CARE – Evaluation of a wrist-worn fall-detection model on UMAFall

1 December 2026. Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom).

## 1. Purpose

IRA CARE is an early-stage smartwatch care platform for older people who live independently: the watch reminds them of routines and medication, lets them ask for help, and alerts the people who look after them when it detects a possible fall. It is in development, has not been deployed to real users, and is not a medical device. This report describes how a wrist-worn fall-detection model behaves on UMAFall, as one input to that development. It is not a clinical validation.

> **Interim report.** SisFall is not yet in these runs. The cross-dataset model is trained on the other available dataset only, and the combined model on the two available datasets. Both are re-run with all three datasets once SisFall is prepared, and the figures here will change.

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

**Per-fold mean ± standard deviation (within-dataset):** sensitivity 0.844 ± 0.057, specificity 0.985 ± 0.012, precision 0.952 ± 0.037, F1 0.893 ± 0.018, AUC 0.981 ± 0.011.

**Per-fold mean ± standard deviation (combined):** sensitivity 0.780 ± 0.067, specificity 0.982 ± 0.017, precision 0.913 ± 0.125, F1 0.838 ± 0.073, AUC 0.980 ± 0.003.

**Pooled results and confusion matrices** (counts of recordings; a fall caught is a true positive):

| Evaluation | Sensitivity | Specificity | Precision | F1 | AUC | TP | FN | FP | TN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 0.827 | 0.985 | 0.956 | 0.887 | 0.980 | 172 | 36 | 8 | 528 |
| Cross-dataset: trained on WEDA-FALL | 0.673 | 0.980 | 0.927 | 0.780 | 0.974 | 140 | 68 | 11 | 525 |
| Combined model, 5 folds (pooled) | 0.769 | 0.983 | 0.947 | 0.849 | 0.979 | 160 | 48 | 9 | 527 |

| Evaluation | Subjects tested | Fall recordings | Daily-activity recordings | Candidate windows in fall recordings | Candidate windows in daily activities | Daily-activity hours | False alarms | False alarms per hour |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 19 | 208 | 536 | 258 | 936 | 2.206 | 8 | 3.6 |
| Cross-dataset: trained on WEDA-FALL | 19 | 208 | 536 | 258 | 936 | 2.206 | 11 | 5.0 |
| Combined model, 5 folds (pooled) | 19 | 208 | 536 | 258 | 936 | 2.206 | 9 | 4.1 |

**Per-activity breakdown** (the dataset's own codes):

**Within-dataset, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): backwardFall 13/73, forwardFall 12/71, lateralFall 11/64

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): Aplausing 1/41, Bending 1/59, GoUpstairs 1/20, HandsUp 1/43, Hopping 1/53, Jogging 1/27, LyingDown_OnABed 1/57, Walking 1/63

**Cross-dataset: trained on WEDA-FALL**

Falls missed, by the dataset's fall code (missed / recordings): backwardFall 25/73, lateralFall 22/64, forwardFall 21/71

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): Aplausing 7/41, Bending 1/59, GoUpstairs 1/20, Hopping 1/53, Walking 1/63

**Combined model, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): backwardFall 19/73, forwardFall 16/71, lateralFall 13/64

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): Aplausing 4/41, Hopping 2/53, Bending 1/59, GoDownstairs 1/20, GoUpstairs 1/20

## 5. Findings

- Within UMAFall (wrist sensor only, 5 subject-wise folds) the model caught 172 of 208 falls (sensitivity 0.844 ± 0.057 across folds) with 8 of 536 daily-activity recordings raising an alarm (specificity 0.985 ± 0.012); AUC 0.981 ± 0.011.
- Missed falls were spread evenly across the three fall types: backward 13 of 73, forward 12 of 71, lateral 11 of 64. The 8 false alarms came from 8 different activities, one recording each.
- Trained on WEDA-FALL only and tested on all of UMAFall, sensitivity fell to 0.673 (140 of 208) while specificity held (0.980). A wrist model trained on one device's data misses many falls recorded with another.
- Adding WEDA-FALL to the training data (the combined model) lowered sensitivity on UMAFall to 0.769 (160 of 208), below UMAFall alone (0.827), and its precision varied widely across folds (0.913 ± 0.125). Pooling these two datasets did not help here.
- Weakness: UMAFall's wrist sensor samples at about 20 Hz and was resampled to 50 Hz, which cannot restore the sharpest part of an impact; UMAFall gives no fall time, so a fall counts as caught when any alarm falls anywhere in its recording. The threshold reached its 0.95 cap in every within-dataset fold, as on WEDA-FALL.

## 6. Limitations

- The falls are simulated by volunteers onto a mattress, in laboratory conditions. They are not real falls of older people, and real falls differ in how they start, how hard they land and what follows.
- Sensors and placement differ between datasets and from the IRA CARE watch: device, sampling rate, axes, range and body position.
- Recordings are short and scored whole; a day of real wear contains far more ordinary movement than these recordings, so false-alarm rates here are not a day-long rate.
- No real-world validation has been done. These results do not show that the product detects falls in use.

## 7. Attribution

E. Casilari, J. A. Santoyo-Ramón, "UMAFall: Fall Detection Dataset (Universidad de Malaga)", figshare, 2018, doi:10.6084/m9.figshare.4214283.v8.

E. Casilari, J. A. Santoyo-Ramón, J. M. Cano-García, "UMAFall: A Multisensor Dataset for the Research on Automatic Fall Detection", *Procedia Computer Science* 110 (2017) 32-39.
