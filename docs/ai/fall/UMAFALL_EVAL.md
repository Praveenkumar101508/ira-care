# The shipped fall pipeline on UMAFall v8: an independent evaluation

30 November 2026. Run: <https://github.com/Praveenkumar101508/ira-care/actions/runs/46353914556/job/141633453094>.
Script: `scripts/eval/fall_umafall_eval.py`; results: `umafall_eval.json`.

**Why this set.** The Erciyes set informed the last detector decision (D-110), so it no longer gives
an independent figure. UMAFall version 8 (CC BY 4.0; licence and checksums recorded in
`docs/evidence/dataset_provenance/`) has informed no IRA CARE model, threshold or decision. The pipeline
ran **unchanged**: the rule detector and `RecoveringFallDetector` with the shipped `fall_model.tflite`.
Nothing is tuned on this result in the same change.

**Data.** 746 trials from 19 volunteers aged 14 to 68. Two volunteers are 60 or over (67 and 68),
and they performed daily activities only. The wrist sensor in every file is sensor 3, read from the
file's own header row (`MAC; Sensor_ID; Position; Model`). The data was sampled at about 20 Hz and
resampled to the pipeline's 50 Hz.

| | Result |
|---|---|
| **Simulated falls caught** | **200 of 208 (96.2 %)**: backward 70/73, forward 70/71, lateral 60/64 |
| **Daily-activity trials with an alarm** | **52 of 538 (9.7 %)**, over 2.2 hours |
| Clapping ("Aplausing") | **37 of 42 raise an alarm (88 %)**: the main source of false alarms |
| Lying down on a bed | 7 of 57 |
| Hands up / bending / stairs / jogging / getting up from a chair | 3/43, 2/59, 1/40, 1/28, 1/64 |
| Walking, hopping, making a call, opening a door | 0 of 205 |
| Volunteers 60 and over (daily activities) | 7 of 37 (18.9 %) |

**What it means.**

- **Sensitivity on simulated falls is high and close to the earlier figures.** The synthetic set gave
  90.8 % and Erciyes 87.6 to 90.8 %. Falls onto a mattress by young volunteers are not falls of older
  people, so this is a research figure, not a real-world accuracy.
- **Repeated sharp wrist impacts, such as clapping, look like a fall's impact to the detector.** An
  older person applauding at a concert or watching sport would be asked "Are you OK?". Every
  suspected fall asks first and the person can answer, so nothing escalates, but it is an
  interruption. The confirmation stage (D-110, off) was designed to dismiss a burst of impacts with
  the hand carrying on; it failed its recorded-data gate and stays off.
- **Next engineering step.** Any change to the impact rule or the confirmation stage needs a set
  other than UMAFall to choose it, and UMAFall or a newer set to check it. Tuning on this run
  would spend the only independent figure IRA Fall has.
