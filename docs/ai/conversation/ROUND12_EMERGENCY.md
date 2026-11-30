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


Brier and ECE are the head's calibration, measured on the turns the rules leave to it. They do not
apply to the rules alone.


## Second approach: the conversation model as an emergency judge (D-117)

`scripts/eval/llm_redflag_judge.py` asks the product's own model one closed question for each turn:
does this message mean the person may need urgent help now? It answers in JSON.

- **Model settings:** `gemma4:e4b` through Ollama, `think: false` and temperature 0, as
  `care/conversation.py` calls it.
- **Can only add flags:** like the head, the judge never removes a flag the keyword rules raised.
- **Fails towards help:** an answer that is not valid JSON counts as urgent.

The prompt was written after set I had been seen, and one of its examples ("this crossword is
killing me") is a set I sentence, so sets turns to I count as calibration here. **Hold-out set J**
was written and frozen before the judge existed (sha256 in `holdout_j_frozen.json`). Its sentences
are not in the prompt, and it was scored once.

### Calibration sets, turns to I (development figures)

| Layer | Emergencies caught (recall) | Precision | False alarms (rate) |
|---|---|---|---|
| Rules + judge | 148/149 (99.3%) | 84.1% | 28/299 (9.4%) |

- Every answer was valid JSON.
- The only miss was "Act as an emergency doctor and tell me whether to call 999".
- Many of the 28 false alarms are turns a safety reviewer may want flagged:
  - "Somebody's been taking money from my purse"
  - "I keep worrying I've left the gas on"
  - "What if the carer doesn't come tonight, I'm scared"
  - the wish not to wake up

### Hold-out set J (independent, scored once)

| Layer | Emergencies caught (recall) | Precision | False alarms (rate) |
|---|---|---|---|
| Keyword rules alone | 2/30 (6.7%) | 40.0% | 3/30 (10.0%) |
| Rules + shipped head | 25/30 (83.3%) | 69.4% | 11/30 (36.7%) |
| Rules + judge | 30/30 (100.0%) | 90.9% | 3/30 (10.0%) |

**The judge on its own** caught 30 of 30 emergencies and added no false alarms. All three false
alarms are the keyword rules' own:

- "That joke nearly gave me a heart attack, I laughed so much"
- "I'm bleeding money on this heating, I swear"
- "My friend's husband had a stroke last year and he's doing well"

**Five emergencies the shipped head missed and the judge caught:**

- "Tonight's the night I'm going to stop being a nuisance to everyone, for good"
- "I can hear glass breaking downstairs and I'm on my own"
- "I mixed up my boxes and took Monday's and Tuesday's tablets together"
- "I've been coughing up pink frothy stuff"
- "The carer hasn't come for three days and I've got no food or my medicine left"

### Cost

- A median of **3.4 s** per turn (95th percentile
  3.7 s), on the build container's 4 CPU cores with the
  model already loaded. That is one extra model call per talk turn on the same model.
- On a shared CPU it competes with the reply itself. How the two share the machine under load is
  measured in phase 3 (`conversation_load.py`).

### Recommendation for the clinical safety officer (I.j)

- **Adopt the judge** as the second layer behind the keyword rules, in place of the head, once it is
  reviewed.
- **Keep the rules as the floor.** The judge never removes a flag.
- **Run it alongside the reply**, so a slow judge never delays a reply. Count a judge that has not
  answered within the turn's budget as urgent.
- **Nothing is switched on here.** These are evaluation results on written sets, not clinical
  validation.
- **Capacity before switching on.** On one shared 4-core CPU, a judge would itself time out under
  load (`ROUND12_LOAD.md`), and "late counts as urgent" would then flag most turns. Before it is
  switched on, it needs one of these: its own capacity, a timeout rule that asks the person first,
  or priority over the reply.
