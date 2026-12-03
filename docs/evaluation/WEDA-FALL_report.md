# IRA CARE – Evaluation of a wrist-worn fall-detection model on WEDA-FALL

3 December 2026. Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom).

## 1. Purpose

IRA CARE is an early-stage smartwatch care platform for older people who live independently: the watch reminds them of routines and medication, lets them ask for help, and alerts the people who look after them when it detects a possible fall. It is in development, has not been deployed to real users, and is not a medical device. This report describes how a wrist-worn fall-detection model behaves on WEDA-FALL, as one input to that development. It is not a clinical validation.

## 2. Data used

- **Dataset:** WEDA-FALL, the first author's repository (https://github.com/joaojtmarques/WEDA-FALL) at commit `39e3eff7c8dbd9d114ae59bbd0d9656932cd3576`; its ODC-By 1.0 LICENSE verified by SHA-256 `11a6d83734845ad09d809667aa219857a5b985b28c258a2eebf5677668a6bd3b`.
- **Subjects:** the 14 young participants (users 1-14: 8 fall types and 11 daily activities) for training and testing; the 11 older participants (users 21-31, aged 77 to 95, daily activities only) as a separate evaluation group that no model is trained on.
- **Sensors:** the Fitbit Sense on the wrist: accelerometer (m/s², converted to g), as the dataset's 50 Hz files; the gyroscope is loaded (rad/s converted to deg/s) but the model does not use it.
- **Placement:** Wrist-worn, as the IRA CARE watch is.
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

**Per-fold mean ± standard deviation (within-dataset):** sensitivity 0.835 ± 0.073, specificity 0.978 ± 0.023, precision 0.968 ± 0.034, F1 0.894 ± 0.037, AUC 0.982 ± 0.011.

**Per-fold mean ± standard deviation (combined):** sensitivity 0.813 ± 0.069, specificity 0.956 ± 0.027, precision 0.935 ± 0.036, F1 0.868 ± 0.036, AUC 0.975 ± 0.008.

**Pooled results and confusion matrices** (counts of recordings; a fall caught is a true positive):

| Evaluation | Sensitivity | Specificity | Precision | F1 | AUC | TP | FN | FP | TN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 0.840 | 0.976 | 0.964 | 0.898 | 0.979 | 294 | 56 | 11 | 451 |
| Cross-dataset: trained on UMAFall + SisFall | 0.837 | 0.892 | 0.854 | 0.846 | 0.944 | 293 | 57 | 50 | 412 |
| Combined model, 5 folds (pooled) | 0.809 | 0.957 | 0.934 | 0.867 | 0.974 | 283 | 67 | 20 | 442 |

| Evaluation | Subjects tested | Fall recordings | Daily-activity recordings | Candidate windows in fall recordings | Candidate windows in daily activities | Daily-activity hours | False alarms | False alarms per hour |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 14 | 350 | 462 | 717 | 1225 | 1.758 | 11 | 6.3 |
| Cross-dataset: trained on UMAFall + SisFall | 14 | 350 | 462 | 717 | 1225 | 1.758 | 51 | 29.0 |
| Combined model, 5 folds (pooled) | 14 | 350 | 462 | 717 | 1225 | 1.758 | 20 | 11.4 |

**Older participants' daily activities** (never trained on):

| Model | False alarms | Hours of daily activity | False alarms per hour |
| --- | --- | --- | --- |
| Within-dataset (5 fold models, summed) | 0 | 2.360 | 0.0 |
| Cross-dataset | 8 | 0.472 | 16.9 |
| Combined (5 fold models, summed) | 15 | 2.360 | 6.4 |

**Per-activity breakdown** (the dataset's own codes):

**Within-dataset, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): F08 13/56, F03 11/42, F06 8/42, F04 7/42, F05 5/42, F07 5/42, F02 4/42, F01 3/42

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D05 4/42, D07 3/42, D08 3/42, D09 1/42

**Cross-dataset: trained on UMAFall + SisFall**

Falls missed, by the dataset's fall code (missed / recordings): F08 18/56, F04 9/42, F03 8/42, F02 7/42, F07 6/42, F06 5/42, F05 4/42

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D08 18/42, D09 13/42, D05 10/42, D06 3/42, D07 2/42, D11 2/42, D03 1/42, D04 1/42

**Combined model, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): F05 13/42, F06 10/42, F08 10/56, F07 9/42, F04 8/42, F02 7/42, F01 5/42, F03 5/42

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D08 6/42, D05 5/42, D09 4/42, D07 2/42, D02 1/42, D06 1/42, D11 1/42

## 5. Findings

- Within WEDA-FALL (5 subject-wise folds) the model caught 294 of 350 falls (sensitivity 0.835 ± 0.073 across folds), with 11 of 462 daily-activity recordings raising an alarm (specificity 0.978 ± 0.023) and AUC 0.982 ± 0.011. That is the same as on 1 December: this comparison does not involve SisFall.
- The most missed fall types were F08 (lateral fall while sitting, 13 of 56) and F03 (backward fall while walking after a slip, 11 of 42). The 11 older participants raised no alarm.
- Trained on UMAFall and SisFall only and tested on all of WEDA-FALL, the model caught 293 of 350 falls, but 50 of 462 daily-activity recordings alarmed (specificity 0.892), as did 8 of the older participants' 157 recordings (17.0 an hour).
- Adding UMAFall and SisFall to WEDA-FALL's own training subjects (the combined model) caught 283 of 350, fewer than WEDA-FALL alone (294), with 20 daily-activity alarms. On this dataset, pooling did not help.

## 6. Limitations

- The falls are simulated by volunteers onto a mattress, in laboratory conditions. They are not real falls of older people, and real falls differ in how they start, how hard they land and what follows.
- Sensors and placement differ between datasets and from the IRA CARE watch: device, sampling rate, axes, range and body position.
- Recordings are short and scored whole; a day of real wear contains far more ordinary movement than these recordings, so false-alarm rates here are not a day-long rate.
- No real-world validation has been done. These results do not show that the product detects falls in use.

## 7. Attribution

J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3), 1146, doi:10.3390/s23031146.

Contains information from WEDA-FALL, which is made available under the ODC Attribution License.
