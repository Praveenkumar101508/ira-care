# IRA CARE – Evaluation of the shipped fall pipeline and the v4 candidate on IPqM-Fall

3 December 2026. Praveen Kamineti, Sravani Perni, Uday Kumar Dandaveni (IRA CARE, United Kingdom).

## 1. Purpose

IRA CARE is an early-stage smartwatch care platform for older people who live independently: the watch reminds them of routines and medication, lets them ask for help, and alerts the people who look after them when it detects a possible fall. It is in development, has not been deployed to real users, and is not a medical device. This report describes how a wrist-worn fall-detection model behaves on IPqM-Fall, as one input to that development. It is not a clinical validation.

This dataset was the frozen hold-out for the v4 candidate gate (D-119): the protocol was written before any IRA CARE detector was run on it, and the evaluation was run once. It is also the first measurement of the shipped pipeline on a Galaxy Watch 4, the watch model IRA CARE builds on, worn on both wrists.

## 2. Data used

- **Dataset:** IPqM-Fall: Multi-Sensor Wearable Dataset for Military Activities and Falls, https://zenodo.org/records/20431609 (doi:10.5281/zenodo.20431609), the record of 2026-06-01, the latest at 1 December 2026; archive SHA-256 `59841bdc7c4170291b1b811944f5dbeba1c5f38f907d484de58feae7171859d4`, MD5 `1ba43281b40ccabb3bc053798be37b0e (matches Zenodo's published checksum)`; outside the repository; never committed.
- **Subjects:** 15 military personnel, about 23 years old for ID1 (per-participant README); not older adults, so no claim of elderly-care validation is made from it.
- **Devices and signal:** Samsung Galaxy Watch 4 on each wrist (LEFT, RIGHT folders); LG Velvet phone in the chest pocket (CHEST, not used); ax, ay, az in m/s², resampled by the authors to a uniform 90 Hz (median interval measured: 90.9 Hz); gravity included, despite the description's 'linear acceleration'.
- **Labels:** folder codes per recording: FALL1 to FALL5 (falls; the authors' mapping names backward, frontal, lateral left, lateral right), ADL1 to ADL13 (daily activities), MO1 to MO9 (military operations: sweeps, crawling, dropping from a run to prone); a trailing R is read as the armed (rifle) variant.
- **Ethics (as published):** Ethics Committee of the Naval Hospital Marcílio Dias, CAAE 75570623.3.0000.5256; written informed consent (Zenodo description).
- **Recordings scored:** 3,231 wrist recordings; 1,131 falls, 1,495 daily activities, 605 military operations.

## 3. Method

- **Protocol:** `docs/ai/fall/IPQM_FALL_FROZEN_PROTOCOL.json`, frozen before the run; shipped pipeline and frozen v4 candidate on IPqM-Fall, wrists, by the frozen protocol; run once.
- **Shipped pipeline:** the watch's rule detector and fall model v3 (TFLite SHA-256 `2cab7c9bcbf6…`, runtime ai-edge-litert) at the D-115 setting, replayed over each recording.
- **v4 candidate:** a six-feature logistic gate on top of the shipped pipeline (post_sd_g, turn_deg, impacts, pre_sd_g, peak_g, post_offset_g; threshold 0.452; hard rule: post_sd_g < 0.15: always kept), frozen before this run.
- **Promotion gate:** v4 must lose no fall the shipped pipeline catches and raise fewer daily-activity false alarms.
- **Scoring, per recording:** a fall recording is caught when any alarm falls in it; a daily-activity or military-operation recording with any alarm counts as an alarm. False alarms per hour are over the recordings' own duration.

## 4. Results

| | Shipped pipeline | v4 candidate |
| --- | --- | --- |
| Falls caught | 1,023 / 1,131 (0.905) | 1,014 / 1,131 (0.897) |
| Daily-activity recordings with a false alarm | 25 / 1,495 (2.24 / h) | 21 / 1,495 (1.88 / h) |
| Military-operation recordings with an alarm | 171 / 605 | 149 / 605 |
| Promotion gate | – | no fall lost: False; fewer daily false alarms: True; **passed: False** |

**Falls the v4 candidate lost** (9): participant 10 left FALL1, participant 12 left FALL3, participant 2 left FALL4, participant 6 left FALL1, participant 6 left FALL3, participant 6 right FALL1, participant 6 right FALL1, participant 6 right FALL3, participant 8 left FALL1.

**Per wrist:**

| Group | Falls caught, shipped | Falls caught, v4 | Daily alarms, shipped | Daily alarms, v4 | Military-operation alarms, shipped | Military-operation alarms, v4 |
| --- | --- | --- | --- | --- | --- | --- |
| Left | 499 / 562 (0.888) | 493 / 562 (0.877) | 15 / 747 | 14 / 747 | 122 / 303 | 109 / 303 |
| Right | 524 / 569 (0.921) | 521 / 569 (0.916) | 10 / 748 | 7 / 748 | 49 / 302 | 40 / 302 |

**Armed (carrying a rifle) and unarmed:**

| Group | Falls caught, shipped | Falls caught, v4 | Daily alarms, shipped | Daily alarms, v4 | Military-operation alarms, shipped | Military-operation alarms, v4 |
| --- | --- | --- | --- | --- | --- | --- |
| unarmed | 633 / 659 (0.961) | 624 / 659 (0.947) | 20 / 1101 | 16 / 1101 | 35 / 35 | 19 / 35 |
| armed | 390 / 472 (0.826) | 390 / 472 (0.826) | 5 / 394 | 5 / 394 | 136 / 570 | 130 / 570 |

**Per participant** (the dataset's own IDs; both wrists):

| Group | Falls caught, shipped | Falls caught, v4 | Daily alarms, shipped | Daily alarms, v4 | Military-operation alarms, shipped | Military-operation alarms, v4 |
| --- | --- | --- | --- | --- | --- | --- |
| ID1 | 80 / 81 (0.988) | 80 / 81 (0.988) | 0 / 115 | 0 / 115 | 20 / 42 | 16 / 42 |
| ID2 | 71 / 83 (0.855) | 70 / 83 (0.843) | 0 / 106 | 0 / 106 | 16 / 40 | 15 / 40 |
| ID3 | 70 / 79 (0.886) | 70 / 79 (0.886) | 3 / 113 | 1 / 113 | 16 / 42 | 16 / 42 |
| ID4 | 77 / 80 (0.963) | 77 / 80 (0.963) | 4 / 78 | 3 / 78 | 9 / 38 | 8 / 38 |
| ID6 | 64 / 77 (0.831) | 59 / 77 (0.766) | 3 / 112 | 3 / 112 | 8 / 42 | 8 / 42 |
| ID7 | 76 / 80 (0.950) | 76 / 80 (0.950) | 2 / 107 | 2 / 107 | 10 / 43 | 10 / 43 |
| ID8 | 36 / 76 (0.474) | 35 / 76 (0.461) | 1 / 111 | 1 / 111 | 10 / 44 | 10 / 44 |
| ID9 | 77 / 80 (0.963) | 77 / 80 (0.963) | 1 / 107 | 1 / 107 | 10 / 43 | 10 / 43 |
| ID10 | 72 / 78 (0.923) | 71 / 78 (0.910) | 1 / 114 | 1 / 114 | 15 / 48 | 13 / 48 |
| ID11 | 76 / 79 (0.962) | 76 / 79 (0.962) | 4 / 111 | 4 / 111 | 15 / 46 | 12 / 46 |
| ID12 | 70 / 80 (0.875) | 69 / 80 (0.863) | 2 / 114 | 2 / 114 | 14 / 47 | 12 / 47 |
| ID13 | 82 / 86 (0.953) | 82 / 86 (0.953) | 2 / 112 | 2 / 112 | 13 / 47 | 10 / 47 |
| ID14 | 86 / 86 (1.000) | 86 / 86 (1.000) | 2 / 112 | 1 / 112 | 6 / 47 | 3 / 47 |
| ID15 | 86 / 86 (1.000) | 86 / 86 (1.000) | 0 / 83 | 0 / 83 | 9 / 36 | 6 / 36 |

**Per activity code** (the dataset's own codes):

| Group | Falls caught, shipped | Falls caught, v4 | Daily alarms, shipped | Daily alarms, v4 | Military-operation alarms, shipped | Military-operation alarms, v4 |
| --- | --- | --- | --- | --- | --- | --- |
| ADL1 | – | – | 10 / 28 | 10 / 28 | 0 / 0 | 0 / 0 |
| ADL10 | – | – | 0 / 84 | 0 / 84 | 0 / 0 | 0 / 0 |
| ADL10R | – | – | 1 / 78 | 1 / 78 | 0 / 0 | 0 / 0 |
| ADL11 | – | – | 1 / 84 | 0 / 84 | 0 / 0 | 0 / 0 |
| ADL12 | – | – | 0 / 83 | 0 / 83 | 0 / 0 | 0 / 0 |
| ADL13 | – | – | 4 / 64 | 2 / 64 | 0 / 0 | 0 / 0 |
| ADL1R | – | – | 2 / 26 | 2 / 26 | 0 / 0 | 0 / 0 |
| ADL2 | – | – | 1 / 28 | 1 / 28 | 0 / 0 | 0 / 0 |
| ADL3 | – | – | 1 / 83 | 0 / 83 | 0 / 0 | 0 / 0 |
| ADL4 | – | – | 0 / 84 | 0 / 84 | 0 / 0 | 0 / 0 |
| ADL4R | – | – | 1 / 77 | 1 / 77 | 0 / 0 | 0 / 0 |
| ADL5 | – | – | 0 / 78 | 0 / 78 | 0 / 0 | 0 / 0 |
| ADL5R | – | – | 0 / 63 | 0 / 63 | 0 / 0 | 0 / 0 |
| ADL6 | – | – | 0 / 68 | 0 / 68 | 0 / 0 | 0 / 0 |
| ADL6R | – | – | 0 / 72 | 0 / 72 | 0 / 0 | 0 / 0 |
| ADL7 | – | – | 2 / 166 | 2 / 166 | 0 / 0 | 0 / 0 |
| ADL8 | – | – | 1 / 168 | 1 / 168 | 0 / 0 | 0 / 0 |
| ADL9 | – | – | 0 / 83 | 0 / 83 | 0 / 0 | 0 / 0 |
| ADL9R | – | – | 1 / 78 | 1 / 78 | 0 / 0 | 0 / 0 |
| FALL1 | 148 / 155 (0.955) | 143 / 155 (0.923) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| FALL1R | 138 / 166 (0.831) | 138 / 166 (0.831) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| FALL2 | 173 / 174 (0.994) | 173 / 174 (0.994) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| FALL3 | 161 / 174 (0.925) | 158 / 174 (0.908) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| FALL3R | 124 / 164 (0.756) | 124 / 164 (0.756) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| FALL4 | 119 / 120 (0.992) | 118 / 120 (0.983) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| FALL4R | 128 / 142 (0.901) | 128 / 142 (0.901) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| FALL5 | 32 / 36 (0.889) | 32 / 36 (0.889) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| MO1R | – | – | 0 / 0 | 0 / 0 | 4 / 28 | 3 / 28 |
| MO2R | – | – | 0 / 0 | 0 / 0 | 0 / 82 | 0 / 82 |
| MO3R | – | – | 0 / 0 | 0 / 0 | 0 / 84 | 0 / 84 |
| MO4R | – | – | 0 / 0 | 0 / 0 | 5 / 84 | 5 / 84 |
| MO5R | – | – | 0 / 0 | 0 / 0 | 0 / 53 | 0 / 53 |
| MO6R | – | – | 0 / 0 | 0 / 0 | 32 / 83 | 32 / 83 |
| MO7R | – | – | 0 / 0 | 0 / 0 | 47 / 83 | 46 / 83 |
| MO8R | – | – | 0 / 0 | 0 / 0 | 48 / 73 | 44 / 73 |
| MO9 | – | – | 0 / 0 | 0 / 0 | 35 / 35 | 19 / 35 |

## 5. Findings

- The shipped pipeline caught 1,023 / 1,131 (0.905) falls on a watch of the same model as the product's, on wrists it never trained on, with 2.24 false alarms an hour of daily-activity recording.
- v4 cut daily false alarms from 25 to 21 recordings but lost 9 falls the shipped pipeline caught, so it failed the gate and was rejected (D-119, `docs/ai/fall/V4_IPQM_RESULT.md`, `V4_LIMITS.md`).
- Military-operation recordings (running, crawling, jumping with equipment) alarm often (171 of 605); they are not daily activities of the people IRA CARE serves and are reported separately.

## 6. Limitations

- 15 young military personnel, not older adults: no elderly-care validation is claimed.
- falls performed on purpose in a test setting.
- 90 Hz resampled to 50 Hz without an anti-alias filter.
- Falls are simulated in a test setting; no real fall of an older person is measured.
- The run took 22.7 s on a build machine, not on a watch; no watch latency is measured.

## 7. Attribution

Torkst, Soares, Bezerra, Rangel, Brandão, Venturini, Oliveira, "IPqM-Fall: Multi-Sensor Wearable Dataset for Military Activities and Falls", Zenodo, doi:10.5281/zenodo.20431609, CC BY 4.0.
