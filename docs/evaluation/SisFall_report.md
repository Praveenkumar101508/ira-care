# IRA CARE – Evaluation of a wrist-worn fall-detection model on SisFall

3 December 2026. Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom).

## 1. Purpose

IRA CARE is an early-stage smartwatch care platform for older people who live independently: the watch reminds them of routines and medication, lets them ask for help, and alerts the people who look after them when it detects a possible fall. It is in development, has not been deployed to real users, and is not a medical device. This report describes how a wrist-worn fall-detection model behaves on SisFall, as one input to that development. It is not a clinical validation.

## 2. Data used

- **Dataset:** SisFall, the official release from the authors (its checksum, a zip SHA-256 or for an unpacked upload a manifest digest of every file, is recorded in docs/datasets/LICENCES.md).
- **Subjects:** all participants (young and older adults), with the dataset's own fall and activity codes.
- **Sensors:** the ADXL345 accelerometer (converted to g) and ITG3200 gyroscope (deg/s, not used by the model), with the rate and conversion read from the release's Readme.
- **Placement:** SisFall is **waist-worn**; the IRA CARE watch is wrist-worn. The waist signals were used as they are (no attempt to simulate a wrist), so this report measures how a wrist-oriented model behaves on waist data, and what waist data adds when it is used to train one.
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

**Per-fold mean ± standard deviation (within-dataset):** sensitivity 0.965 ± 0.038, specificity 0.951 ± 0.066, precision 0.939 ± 0.079, F1 0.950 ± 0.034, AUC 0.997 ± 0.003.

**Per-fold mean ± standard deviation (combined):** sensitivity 0.956 ± 0.033, specificity 0.981 ± 0.014, precision 0.969 ± 0.027, F1 0.962 ± 0.011, AUC 0.998 ± 0.001.

**Pooled results and confusion matrices** (counts of recordings; a fall caught is a true positive):

| Evaluation | Sensitivity | Specificity | Precision | F1 | AUC | TP | FN | FP | TN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 0.968 | 0.947 | 0.924 | 0.946 | 0.995 | 1741 | 57 | 143 | 2564 |
| Cross-dataset: trained on WEDA-FALL + UMAFall | 0.523 | 0.968 | 0.915 | 0.665 | 0.925 | 940 | 858 | 87 | 2620 |
| Combined model, 5 folds (pooled) | 0.955 | 0.982 | 0.972 | 0.964 | 0.997 | 1717 | 81 | 49 | 2658 |

| Evaluation | Subjects tested | Fall recordings | Daily-activity recordings | Candidate windows in fall recordings | Candidate windows in daily activities | Daily-activity hours | False alarms | False alarms per hour |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Within-dataset, 5 folds (pooled) | 38 | 1798 | 2707 | 2748 | 6880 | 14.536 | 165 | 11.4 |
| Cross-dataset: trained on WEDA-FALL + UMAFall | 38 | 1798 | 2707 | 2748 | 6880 | 14.536 | 126 | 8.7 |
| Combined model, 5 folds (pooled) | 38 | 1798 | 2707 | 2748 | 6880 | 14.536 | 49 | 3.4 |

**Per-activity breakdown** (the dataset's own codes):

**Within-dataset, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): F13 15/120, F11 8/120, F07 7/120, F10 5/119, F15 5/120, F14 4/120, F03 3/120, F05 3/120, F08 3/120, F12 2/120, F04 1/120, F06 1/120

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D11 39/190, D08 19/190, D18 16/120, D05 15/190, D06 13/118, D19 13/120, D14 7/190, D04 5/36, D10 5/185, D17 5/189, D03 3/38, D02 1/38, D09 1/185, D13 1/120

**Cross-dataset: trained on WEDA-FALL + UMAFall**

Falls missed, by the dataset's fall code (missed / recordings): F05 96/120, F02 81/120, F13 76/120, F11 63/120, F03 61/120, F07 58/120, F04 55/120, F12 54/120, F01 53/119, F14 50/120, F06 48/120, F15 48/120, F10 44/119, F09 38/120, F08 33/120

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D19 72/120, D06 6/118, D18 5/120, D10 2/185, D11 2/190

**Combined model, 5 folds (pooled)**

Falls missed, by the dataset's fall code (missed / recordings): F13 22/120, F10 11/119, F05 10/120, F07 6/120, F11 5/120, F03 4/120, F06 4/120, F08 4/120, F15 4/120, F01 3/119, F04 3/120, F02 2/120, F12 2/120, F14 1/120

Daily activities that raised a false alarm, by the dataset's activity code (recordings with an alarm / recordings): D11 20/190, D19 13/120, D18 7/120, D06 4/118, D08 2/190, D14 2/190, D10 1/185

## 5. Findings

- Within SisFall (official release, 4,505 recordings, 5 subject-wise folds) the model caught 1,741 of 1,798 falls (sensitivity 0.965 ± 0.038 across folds), with 143 of 2,707 daily-activity recordings raising an alarm (specificity 0.951 ± 0.066) and AUC 0.997 ± 0.003.
- The most missed fall type was F13 (15 of 120); the most frequent false alarms came from D11 (39 of 190), D08 (19 of 190) and D18 (16 of 120). These are the release's own codes; their descriptions are in its Readme.txt.
- Trained on WEDA-FALL and UMAFall only and tested on all of SisFall, the model caught 940 of 1,798 falls (0.523). A wrist model trained on two datasets misses half of a third dataset's falls: cross-device generalisation is the main open risk.
- Adding WEDA-FALL and UMAFall to SisFall's own training subjects (the combined model) caught 1,717 of 1,798, with 49 alarms against 143 for SisFall alone.
- SisFall's sensors are worn at the waist, not the wrist; its falls are young volunteers' simulations. None of this shows accuracy for older adults or for the product's watch.

## 6. Limitations

- The falls are simulated by volunteers onto a mattress, in laboratory conditions. They are not real falls of older people, and real falls differ in how they start, how hard they land and what follows.
- Sensors and placement differ between datasets and from the IRA CARE watch: device, sampling rate, axes, range and body position.
- Recordings are short and scored whole; a day of real wear contains far more ordinary movement than these recordings, so false-alarm rates here are not a day-long rate.
- No real-world validation has been done. These results do not show that the product detects falls in use.

## 7. Attribution

A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", *Sensors* 2017, 17(1), 198, doi:10.3390/s17010198.
