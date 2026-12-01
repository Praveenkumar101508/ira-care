# IRA CARE – Evaluation of a wrist-worn fall-detection model on WEDA-FALL

1 December 2026. Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom).

## 1. Purpose

IRA CARE is an early-stage smartwatch care platform for older people who live independently: the watch reminds them of routines and medication, lets them ask for help, and alerts the people who look after them when it detects a possible fall. It is in development, has not been deployed to real users, and is not a medical device. This report describes how a wrist-worn fall-detection model behaves on WEDA-FALL, as one input to that development. It is not a clinical validation.

> **Interim report.** SisFall is not yet in these runs. The cross-dataset model is trained on the other available dataset only, and the combined model on the two available datasets. Both are re-run with all three datasets once SisFall is prepared, and the figures here will change.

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

**Per-fold mean ± standard deviation (combined):** sensitivity 0.855 ± 0.031, specificity 0.966 ± 0.025, precision 0.951 ± 0.035, F1 0.900 ± 0.022, AUC 0.981 ± 0.011.

**Pooled results and confusion matrices** (counts of recordings; a fall caught is a true positive):

| Evaluation | Sensitivity | Specificity | Precision | F1 | AUC | TP | FN | FP | TN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 0.840 | 0.976 | 0.964 | 0.898 | 0.979 | 294 | 56 | 11 | 451 |
| Cross-dataset: trained on UMAFall | 0.840 | 0.883 | 0.845 | 0.842 | 0.947 | 294 | 56 | 54 | 408 |
| Combined model, 5 folds (pooled) | 0.857 | 0.965 | 0.949 | 0.901 | 0.980 | 300 | 50 | 16 | 446 |

| Evaluation | Subjects tested | Fall recordings | Daily-activity recordings | Candidate windows in fall recordings | Candidate windows in daily activities | Daily-activity hours | False alarms | False alarms per hour |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 14 | 350 | 462 | 717 | 1225 | 1.758 | 11 | 6.3 |
| Cross-dataset: trained on UMAFall | 14 | 350 | 462 | 717 | 1225 | 1.758 | 55 | 31.3 |
| Combined model, 5 folds (pooled) | 14 | 350 | 462 | 717 | 1225 | 1.758 | 16 | 9.1 |

**Older participants' daily activities** (never trained on):

| Model | False alarms | Hours of daily activity | False alarms per hour |
| --- | --- | --- | --- |
| Within-dataset (5 fold models, summed) | 0 | 2.360 | 0.0 |
| Cross-dataset | 22 | 0.472 | 46.6 |
| Combined (5 fold models, summed) | 3 | 2.360 | 1.3 |

**Per-activity breakdown** (the dataset's own codes):

**Within-dataset, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): F08 13/56, F03 11/42, F06 8/42, F04 7/42, F05 5/42, F07 5/42, F02 4/42, F01 3/42

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D05 4/42, D07 3/42, D08 3/42, D09 1/42

**Cross-dataset: trained on UMAFall**

Falls missed, by the dataset's fall code (missed / recordings): F08 18/56, F05 11/42, F07 10/42, F03 6/42, F02 5/42, F06 4/42, F04 2/42

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D09 24/42, D08 16/42, D05 7/42, D06 3/42, D07 3/42, D03 1/42

**Combined model, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): F03 13/42, F08 12/56, F05 7/42, F02 5/42, F07 5/42, F04 4/42, F06 4/42

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D07 5/42, D09 5/42, D08 3/42, D05 2/42, D06 1/42

## 5. Findings

- Within WEDA-FALL (5 subject-wise folds) the model caught 294 of 350 falls (sensitivity 0.835 ± 0.073 across folds) with 11 of 462 daily-activity recordings raising an alarm (specificity 0.978 ± 0.023); AUC 0.982 ± 0.011.
- About one fall in six was missed. The most missed fall types were F08 (lateral fall while sitting, 13 of 56) and F03 (backward fall while walking after a slip, 11 of 42).
- On the older participants' daily activities, which no model was trained on, the within-dataset models raised no false alarm in 2.36 hours (summed over the five fold models). The combined models raised 3 (1.3 per hour). The model trained on UMAFall only raised 22 in 0.47 hours (46.7 per hour): a model trained on another device's data alarms far more often on these activities.
- Trained on UMAFall only and tested on all of WEDA-FALL, the model kept the same sensitivity (0.840) but its specificity fell to 0.883 (54 of 462 daily-activity recordings alarmed). That is the gap between the two datasets' devices and protocols.
- Weakness: the threshold rule (validation falls caught at least as often as the watch's rule detector, plus 0.05) reached its 0.95 cap in every within-dataset fold and in the cross-dataset model, so the threshold was not tuned to balance missed falls against false alarms. The falls are young volunteers falling onto a mattress.

## 6. Limitations

- The falls are simulated by volunteers onto a mattress, in laboratory conditions. They are not real falls of older people, and real falls differ in how they start, how hard they land and what follows.
- Sensors and placement differ between datasets and from the IRA CARE watch: device, sampling rate, axes, range and body position.
- Recordings are short and scored whole; a day of real wear contains far more ordinary movement than these recordings, so false-alarm rates here are not a day-long rate.
- No real-world validation has been done. These results do not show that the product detects falls in use.

## 7. Attribution

J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3), 1146, doi:10.3390/s23031146.

Contains information from WEDA-FALL, which is made available under the ODC Attribution License.
