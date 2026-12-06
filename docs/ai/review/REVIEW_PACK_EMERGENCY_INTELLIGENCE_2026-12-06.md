# Review pack: the emergency intelligence layers, for the clinical safety officer (6 December 2026)

**Purpose.** One page that puts every measured option for recognising an emergency in what a person says in front of
the clinical safety officer (register item I.j), with its evidence, its limits and the decision it needs. Nothing in
this pack changes the product: the keyword rules stay the floor, the red-flag head acts at its shipped threshold, the
emergency judge is **off for real users** (`IRA_CARE_EMERGENCY_JUDGE=off` is the default; D-117, D-118), and
every experimental configuration named below is off unless the officer asks for it. Help and SOS stay deterministic.

**Who decides what.** The officer decides whether any layer beyond the rules is turned on and at which setting. The
engineering side has measured, recorded and tested; it does not promote. The owner's rule that no experimental emergency
configuration reaches a real user without this decision is kept.

## 1. The layers, as shipped

| Layer | What it does | State for real users | Where |
| --- | --- | --- | --- |
| Keyword rules | fixed phrases start the ask-first emergency chain; never removed by any model | on, always first | `care/conversation.py`; `docs/ai/conversation/ROUND13_RULES.md` |
| Talk red-flag head (all-MiniLM-L6-v2 embedding, small head) | a probability that the turn is an emergency; role `act` asks first by itself above 0.21, role `gate` only decides whether the judge is asked | role `act` at 0.21, as round 11 shipped (D-114) | `care/models/redflag_talk_head.json`; `ROUND11_CONVERSATION.md` |
| Emergency judge (the conversation model asked `{"urgent": true|false}`) | can add the ask-first red flag on turns the rules missed; cannot remove one | **off** | `care/emergency_judge.py`; `ROUND12_EMERGENCY.md`, `ROUND13_JUDGE_*.md` |
| Gate threshold of its own (`IRA_CARE_TALK_GATE_THRESHOLD`, D-129) | lets the head sit lower as a gate (0.11) than as an actor (0.21) | available, not set | `ROUND14_SAFETY_GATE.md` |

## 2. What the fresh sets measured (round 14, 3 December 2026)

Sets S (`round14_holdout_s`, 30 emergencies in new words and 30 ordinary turns that only sound alarming) and N were
written and frozen before any layer scored them. Judge verdicts came from `gemma-4-E2B_q4_0` through llama.cpp on a
CPU, a stand-in whose control run reproduced round 13's Ollama results on sets L and M (60/60, agreement 116/120).
Evidence: `docs/evidence/eval/round14/gate_analysis.json`, `judge_sets_n_s_gguf.json`.

| Option | Emergencies caught, S and N (of 60) | Ordinary turns flagged (of 60) | Judge calls (of 120) | Implemented? |
| --- | --- | --- | --- | --- |
| Keyword rules alone | 12 | 4 | 0 | yes, shipped floor |
| Rules, head acting at 0.21 (shipped) | 53 | 26 | 0 | yes, shipped |
| Rules, judge on every turn the rules miss | 53 | 6 | 104 | yes, off |
| Rules, head as gate at 0.11, judge decides (D-129) | 50 | 4 | 68 | yes, off |
| Rules, three bands 0.11 / 0.9 (head acts above 0.9, judge decides between) | 55 | 8 | 33 | **no**: analysis only |

The misses that matter clinically:
- **Four set S emergencies sit below the 0.11 gate** by a wide margin (head probability 0.000 to 0.108): insulin and
  food missed since yesterday with a daughter not answering; a caller "from the gas board" taking a bank card; hot and
  shivering and unable to say the day; a hard, hot, purple calf with breathlessness. No gated chain reaches them; the
  ungated judge catches three of the four.
- **The judge said "not urgent" on six turns where the head was above 0.9**, two of them choking or anaphylaxis
  described without the usual words (a growing lump in the throat after a wasp sting; a throat closing after nuts).
- **The judge's false alarms** were two figures of speech ("could have throttled the man from the council", "fainted
  with joy"). The other ordinary turns flagged are the rules' own.

## 3. Capacity, where the judge would run

The judge is a model call with a 6 s budget. Measured in shadow mode (its answer recorded, nothing changed):

| Where | Shared with the reply model's server | On a server of its own |
| --- | --- | --- |
| 4-core CPU runner, 1 to 4 people (`ROUND13_JUDGE_DEDICATED.md`) | 0 of 7 judgements in time | 5 of 7; 2 timeouts at 4 people |
| One Tesla T4, 1 to 8 people (`ROUND13_JUDGE_GPU.md`) | 4 of 24; replies fell back to the template line on 12.5 to 31.2 % of turns | 19 of 24; no reply fell back |

So a judge for real users needs processor time of its own, and even then the single judgement at one or two people
timed out on the GPU. This is a deployment condition, not an accuracy result. Neither test is Compose GPU acceptance
(G1.c) or a representative capacity test (G2.f).

## 4. Limits the officer should weigh

- 120 fresh turns, one writer, English, typed text: no speech recognition errors, no accents, no older speakers'
  recordings (F8.d). Nothing here is clinical validation; readiness stays TRL 4.
- The head's acting layer flags 26 of 60 ordinary turns. Its cost is false alarms to carers, not missed emergencies.
- The judge's quality depends on which model answers. Round 14 used a 2B stand-in on CPU; the GPU rounds used
  `gemma4:e2b` as judge beside `gemma4:e4b` for replies. A different judge model is a different measurement.
- The three-band chain is the strongest measured and does not exist in the code. If asked for, it is a small change
  with its own tests, and a fresh frozen set must be written before any threshold in it is chosen, as S was.
- Every option can only add the ask-first red flag. The person is asked first; the alert chain after that, and the Help
  and SOS buttons, are unchanged by any of them.

## 5. The decision asked of the officer

Choose one, or ask for more measurement first:

1. **Leave everything as shipped** (rules; head acting at 0.21; judge off). Measured: 53 of 60 caught, 26 of 60
   ordinary turns flagged.
2. **Turn the judge on with the head as gate at 0.11** (`IRA_CARE_EMERGENCY_JUDGE=on`, `IRA_CARE_TALK_HEAD_ROLE=gate`,
   `IRA_CARE_TALK_GATE_THRESHOLD=0.11`), on a server of its own. Measured: 50 of 60 caught, 4 of 60 flagged, 68 calls.
   Fewer false alarms, three more misses than option 1 on fresh data, and a capacity condition.
3. **Ask for the three-band chain to be built and measured on a new frozen set**, then decide again. Measured on
   S and N by analysis: 55 of 60 caught, 8 of 60 flagged, 33 calls.

Whatever is chosen, the keyword rules stay first and the deterministic Help and SOS pathways stay as they are.

## 6. Decision record

| Field | Entry |
| --- | --- |
| Reviewer | |
| Date | |
| Decision (option 1, 2, 3, or other) | |
| Changes asked for | |

How to record it: fill in the table, commit it, and add `{"kind": "docs_only", "ref":
"docs/ai/review/REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md"}` to I.j's evidence in
`docs/progress/requirements.json`. A `docs_only` entry never counts as acceptance by itself.
