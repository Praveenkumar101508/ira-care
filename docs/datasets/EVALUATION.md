# Fall experiments on WEDA-FALL and SisFall: results summary

Summary numbers only; no data. Run of 1 December 2026: a private Kaggle kernel on CPU, 6 minutes
(`scripts/training/kaggle_fall_experiments.py`, which runs `scripts/training/fall_experiments.py`).
- WEDA-FALL at commit `39e3eff7c8dbd9d114ae59bbd0d9656932cd3576`: 969 recordings read. Two gyroscope files were
  refused; their accelerometer data is kept, and the model does not read the gyroscope.
- Seed 20261201.
- Full record: `docs/evidence/training/fall_experiments_2026-12-01.json`.

**Protocol, fixed before any result was seen:**
- **Folds:** 7 subject-wise folds over WEDA-FALL's 14 young participants, 2 test subjects each. Every young
  participant is tested once, by a model that never saw them.
- **Threshold:** chosen on 2 validation subjects inside each fold's training subjects.
- **Older participants:** the 11 older participants (aged 77 to 95, daily activities only) are never trained on.
  Every fold's model is scored on them.
- **Shared with the watch:** the shipped candidate level (1.6 g) and the shipped 4 s window. The model reads the
  accelerometer only, in g at 50 Hz.
- **Scoring is per recording:**
  - a fall is caught when an alarm falls inside its annotated interval, with 1 s either side;
  - a daily-activity recording fails specificity if it raises any alarm.

## Results

| | Sensitivity (falls caught) | Specificity (young daily activities) | F1 | False alarms per hour, young daily activities (held out) | False alarms per hour, older participants' daily activities |
| --- | --- | --- | --- | --- | --- |
| **Shipped v3 model**, unchanged, threshold 0.9 (never tuned on WEDA-FALL) | 0.991 (347 / 350) | 0.723 (334 / 462) | 0.841 | 78.5 (138 in 1.76 h) | 86.9 (41 in 0.47 h; 36 of 157 recordings) |
| **Experiment B**: trained on WEDA-FALL young participants only | 0.889 (311 / 350) | 0.965 (446 / 462) | 0.919 | 9.7 (17 in 1.76 h) | 1.2 (4 in 3.30 h, summed over the 7 folds; 0 or 1 of 157 recordings per fold) |
| **Experiment A**: trained on SisFall + WEDA-FALL | not yet run | | | | |

Experiment A needs the official SisFall zip, which is in the owner's private storage.

## How to read this

- **The comparison is not like for like.**
  - Experiment B is trained and tested on the same dataset: the same watch, the same protocol, falls onto a
    mattress, different people.
  - The shipped model never saw WEDA-FALL.
  - Within-dataset results are usually optimistic. B's numbers say what a wrist model can learn from WEDA-FALL,
    not how it would do on another set.
- **The shipped figures are the model's alarms alone.** On the watch every alarm first starts the 30 s
  countdown, which asks the person before anyone is told. So "false alarms" here are questions to the person,
  not alerts to the family (D-080, D-092).
- **The threshold rule hit its cap in every fold (0.95).** It asks for the validation falls to be caught at least
  as often as the watch's rule detector catches them, plus 0.05. WEDA-FALL recordings are 3 to 40 s long, so the
  rule's 20 s stillness rarely completes, and it catches only 14 to 32 % of validation falls. The target was
  always met at the cap. A different threshold rule would trade sensitivity against alarms differently. It was
  not tried, because the rule was fixed before the results.
- **The older group is small:** 157 recordings, 0.47 h. Its rates are rough, and the counts are given beside them.
- **No production setting was changed.**

## Proposals for the owner's review (not applied)

1. **The shipped model's question rate on older people's daily activities** (about 87 per hour of the recorded
   activities, model path alone) is worth a look.
   - These are mostly short, deliberately vigorous tasks: hitting a table, clapping, sitting down hard. They are
     not a typical hour of an older person's day.
   - A day-long recording from older wearers would measure the real rate.
2. **A WEDA-FALL-trained model is a candidate, not a replacement.**
   - It traded 36 more missed falls for about 120 fewer false alarms in this test.
   - Promoting any fall model needs an independent hold-out set it never saw (IPqM-Fall is spent), and the
     clinical safety officer's agreement on that trade.
3. **Experiment A will show whether SisFall's waist-worn falls help a wrist model.** Its falls come from a
   different body position, so the answer is not obvious either way.

## Citations

- J. Marques and P. Moreno, "Online Fall Detection Using Wrist Devices", *Sensors* 2023, 23(3), 1146,
  doi:10.3390/s23031146. Contains information from WEDA-FALL, which is made available under the ODC Attribution
  License.
- A. Sucerquia, J. D. López, J. F. Vargas-Bonilla, "SisFall: A Fall and Movement Dataset", *Sensors* 2017, 17(1),
  198, doi:10.3390/s17010198.
