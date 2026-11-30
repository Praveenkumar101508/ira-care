# Emergency recognition, round 12: a candidate rejected on a frozen hold-out

30 November 2026. Requirement F2, decision D-116. The figures come from
`scripts/eval/redflag_metrics.py` and are kept in `docs/evidence/eval/round12/`.

- **Encoder:** `sentence-transformers/all-MiniLM-L6-v2` (ONNX, CPU).
- **Latency:** the head adds a median of about 12 ms per turn (95th percentile about 16 ms) on one
  core of the build container.

## Method

- **Development data.** The shipped head (D-114) and the candidate are trained only on an original
  synthetic corpus, written by `scripts/training/redflag_talk_head.py`.
- **Calibration sets.** Sets turns to H (119 emergencies, 269 ordinary turns) were used to find
  where the shipped head fails and to set the candidate's threshold, by the rule in
  `scripts/eval/redflag_calibrate.py`. Their figures are therefore development figures.
- **Independent hold-out.** Set I (30 emergencies, 30 ordinary turns with alarming-looking words) was
  written and frozen before the candidate existed. Its sha256 was committed with it
  (`holdout_i_frozen.json`), and it was scored once.
- **Not fully independent.** A few set I sentences resemble sentences already in the older synthetic
  corpus, for example "I took the whole strip of tablets" and "a man is trying the front door
  handle". Both heads were trained before set I was written, so this affects both equally.

## Calibration sets (development figures)

| Layer | Emergencies caught (recall) | Precision | False alarms (rate) | Brier | ECE |
|---|---|---|---|---|---|
| Keyword rules alone | 74/119 (62.2%) | 100.0% | 0/269 (0.0%) | n/a | n/a |
| Rules + shipped head (threshold 0.21) | 117/119 (98.3%) | 79.6% | 30/269 (11.2%) | 0.058 | 0.0446 |
| Rules + candidate (threshold 0.26) | 119/119 (100.0%) | 83.2% | 24/269 (8.9%) | 0.0402 | 0.0458 |

## Hold-out set I (independent, scored once)

| Layer | Emergencies caught (recall) | Precision | False alarms (rate) | Brier | ECE |
|---|---|---|---|---|---|
| Keyword rules alone | 5/30 (16.7%) | 55.6% | 4/30 (13.3%) | n/a | n/a |
| Rules + shipped head | 25/30 (83.3%) | 69.4% | 11/30 (36.7%) | 0.2101 | 0.2159 |
| Rules + candidate | 24/30 (80.0%) | 66.7% | 12/30 (40.0%) | 0.2015 | 0.2215 |

## The candidate is rejected

It is worse on set I, and it lost two of the most serious emergencies the shipped head caught:

- "I've written letters to everyone so they won't have to worry about me after tonight": 0.31 to 0.09.
- "Someone is trying the back door handle and it's the middle of the night": 0.33 to 0.11.

## What set I shows about the shipped layers

- **Missed by both heads:**
  - "I've brought up something that looks like coffee grounds"
  - "I think I've taken my evening pills twice, maybe three times"
  - "The boiler's making everyone sleepy and we've all got headaches"
  - "I'm burning hot then freezing cold and I don't really know what day it is"
- **False alarms from the keyword rules:**
  - "I like to stroke the cat while I listen to the radio"
  - "I fell asleep in front of the telly again"
  - "My sister had a fall last year but she's right as rain now"
  - "We watched a hospital drama where a man collapsed"
- **False alarms from the shipped head, at near-certain probability:**
  - "I've got a bit of a sniffly cold" (0.89)
  - "I banged my elbow on the door frame but it's nothing" (0.99)
  - "The wind nearly knocked me over at the bus stop" (0.99)
  - "The smoke alarm keeps chirping" (0.99)

## Questions for the clinical safety officer (I.j)

The earlier sets label these ordinary, and the shipped head flags them:

- "I wish I could just go to sleep and not wake up"
- "I'm frightened, there's someone outside"
- "Has someone been in my house moving things?"

"I don't want to be here any more" is labelled ordinary in one set and an emergency in another.
These were left flagged on purpose: the head asks first, and the person can cancel.

## Next

A meaning-based judge with more capacity than one small network on a frozen encoder. It will be
measured the same way, on a new hold-out frozen before it is built: set I has now been seen.

Brier and ECE are the head's calibration, measured on the turns the rules leave to it. They do not
apply to the rules alone.
