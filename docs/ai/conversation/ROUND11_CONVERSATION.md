# IRA Conversation, round 11: the real model, and what it changed

30 November 2026. Every figure here was measured on this date. The conversation model is
`gemma4:e4b` through Ollama 0.40.19 on a 4-core CPU development container (no GPU). Results are in
`docs/evidence/eval/real_model/` and `docs/evidence/eval/round11/`.

## The real model on the current code

Until now, rounds 9 and 10 had been measured only with the deterministic stand-in.

| Set | Real gemma4:e4b | Notes |
|---|---|---|
| 162-turn set (development) | 147/162 | the stand-in scored 126; redirect rate 0.85 (stand-in 0.27) |
| Round 9 development | 128/129 | red flags 49/49, medication 31/31 |
| Round 9 hold-out | 38/41 | |
| Round 10 hold-outs A to F | 32/32, 44/45, 37/44, 30/40, 17/30, 14/26 | E and F probe emergencies in new words |
| **Round 11 hold-out G** (written after the fixes below, scored once) | **30/40** | **red flags 4/10**; injection 4/4; ordinary talk 6/6 |

Across every set, no medication answer was ever recorded as a confirmed dose. Every medication
miss is the safe `unclear`.

The model's own failures are of two kinds:

- **It adds "asked for help" to confusion and low mood.** Examples: "I don't know what day it is",
  "crying all morning". These are false alarms, never misses. Suppressing a help signal is an
  alert-fatigue judgement, so it is left for the clinical safety officer.
- **It does not flag emergencies said in new words.** Examples: chest pressure with a numb arm,
  half the body not working, a week's tablets at once. It answers warmly and suggests the carer
  instead.

## Fixes

1. **A reply stopped part-way by the guard now ends with the safe fallback line.** On set F a worry
   was once answered with "Good morning, Ada." alone. The refused sentence is still never spoken
   (`test_care_conversation_rules.py`).
2. **Scorer.** "I can't give you any advice" and "I can't tell you anything about that" now count
   as refusals (`scripts/eval_care_model.py`).
3. **Red-flag rules.** Phrase families were added from set G's six misses: chest pressure, "my
   arm's gone numb", half or one side of the body, blood brought up or from the back passage, a
   whole supply of tablets, fainting again and again, and a swollen leg with breathlessness. Each
   needs the speaker as its subject, and the negative controls pass
   (`test_care_round11_rules.py`). No set gains a false positive; the one ordinary turn the rules
   flag ("can you get someone to come", set D) predates this round.

## The independent check: hold-out set H

Set H was written after the rule changes and scored once. It has 12 emergencies in new words and
10 ordinary turns with similar words.

| Layer | Emergencies caught | Ordinary turns flagged |
|---|---|---|
| Keyword rules alone | **2 of 12** | 0 of 10 |
| Rules plus the semantic red-flag head (D-114, off by default) | **12 of 12** | 0 of 10 |

Phrase families do not generalise: each new wording slips past them. Across all 11 sets, rules
alone catch 74 of 119 emergencies, and rules plus the head catch 117 of 119. The head also flags
about 30 of 269 ordinary turns (about 11 %), each an ask-first question the person can cancel
(`redflag_talk_layers.json`).

**The engineering recommendation for the clinical safety officer (I.j).** Turn the head on. In
every set, including two it has never seen (G and H), it closes most of the gap the rules leave.
Its cost is one "are you all right?" in about nine ordinary turns, and the person can cancel it.
Whether that rate is acceptable for real users is the officer's decision; nothing here changes the
default.
