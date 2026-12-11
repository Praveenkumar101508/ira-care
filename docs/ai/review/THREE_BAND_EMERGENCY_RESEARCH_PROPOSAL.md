# Three-band emergency intelligence: a bounded internal research proposal

Status: **proposal for internal research only**. Nothing in this document is active for any real user, nothing was
built or trained for it, and no new model training is asked for or approved. It follows
`docs/ai/review/REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md` (option 3 in section 5 there) and
`docs/ai/conversation/ROUND14_SAFETY_GATE.md`. Written 11 December 2026. The base conversation model is unchanged;
run 10 is not promoted; the rejected candidate is not promoted.

## 1. What is shipped today, and what the numbers are

| Layer | State |
| --- | --- |
| Keyword rules (the floor) | on, first, deterministic |
| Learned head acting at 0.21 | on (shipped) |
| Emergency judge (a model call) | **off** (D-122) |
| Help and SOS buttons, alert chain | deterministic, not touched by any of the above |

Measured on 120 fresh turns (sets S and N, round 14, one writer, typed English):

| Option | Emergencies caught (of 60) | Ordinary turns flagged (of 60) | Judge calls (of 120) |
| --- | --- | --- | --- |
| Rules alone | 12 | 4 | 0 |
| Rules + head acting at 0.21 (shipped) | 53 | 26 | 0 |
| Rules + head gate 0.11 + judge (D-129, off) | 50 | 4 | 68 |
| **Rules + three bands 0.11 / 0.9 (analysis only)** | **55** | **8** | **33** |

The three-band row was computed by analysis over already recorded head scores and judge verdicts. It was **never run
as a chain**, and the thresholds were chosen on the same sets that scored them, so its figures are optimistic by
construction. They justify a proper test; they are not a result.

## 2. The idea

Three bands on the learned head's probability `p`, after the keyword rules have had their say:

| Band | Rule | Action |
| --- | --- | --- |
| Low | `p < 0.11` | nothing added; the rules' answer stands |
| Middle | `0.11 <= p <= 0.9` | ask the judge; act only if it says urgent |
| High | `p > 0.9` | act directly (ask-first red flag) without waiting for the judge |

"Act" always means the existing **ask-first** red flag: the person is asked whether they are all right before any
alert chain starts. The three-band chain adds no new alert path.

## 3. Why it might be better

* The high band removes the six turns where the judge said "not urgent" although the head was above 0.9, two of them
  choking or anaphylaxis described without the usual words.
* The low band keeps the false-alarm saving of the gate (ordinary turns flagged 26 of 60 down to 8 in analysis).
* The judge is asked about roughly 28 % of turns instead of 57 % (33 of 120 against 68), which is the part that
  matters for capacity.

## 4. Failure modes the research must look for

| Failure | Why it matters | How the test exposes it |
| --- | --- | --- |
| Emergency below 0.11 | Nothing downstream can recover it. Four set S cases sit there (insulin and food missed with a daughter not answering; a caller "from the gas board" taking a bank card; hot, shivering and unable to say the day; a hard, hot, purple calf with breathlessness) | count and read every miss; keep a named list |
| Head over-confident on the wrong thing | the high band bypasses the judge, so false alarms rise | ordinary turns that sound alarming, written by someone who did not see the head |
| Judge says "not urgent" in the middle band | a miss that depends on one small model | report per judge model; a different judge is a different measurement |
| Judge too slow or absent | the middle band then has no answer | decide the fallback in advance: **fail toward asking**, never toward silence |
| Judge false alarms (figures of speech) | carer fatigue | count them separately from the rules' own false flags |
| Threshold chosen on the test set | inflates the result | freeze thresholds **before** the fresh set is scored |
| Speech recognition errors | the head and judge see recogniser text, not the words spoken | see section 6 |

## 5. Fresh independent evaluation (required before any decision)

1. A **new frozen set**, written by someone other than the set S/N author, who has not seen head scores or judge
   outputs. Emergency turns and ordinary-but-alarming turns in a stated ratio; at least 100 of each so one wrong turn
   moves a rate by under one point; free-text prompts only; no turn reused from sets L, M, S, N or training data.
2. Thresholds (0.11, 0.9) and the judge prompt **frozen in a commit before** the set is scored. Any change after
   scoring means a further new set.
3. The chain is built behind a switch that is off, with its own unit tests, and is run **offline** over the frozen
   set. It is not enabled for any person.
4. Results are reported as counts with the full list of misses, not a rate alone, and compared with the shipped row
   on the same turns.
5. Independent reading of every miss and every false alarm by a person with clinical safety training (section 8).

## 6. Speech recognition error scenarios

The sets so far are typed. Real input comes from the watch microphone through speech recognition. Before promotion
the same frozen turns must be run through each of these, and the three-band result compared with the typed result:

| Scenario | Example |
| --- | --- |
| Dropped negation or key word | "I can't breathe" heard as "I can breathe" |
| Homophone or near-word substitution | "fall" / "all", "chest" / "just" |
| Truncation | the person is cut off mid-sentence |
| Added background speech | television or a visitor |
| Slurred, slow or quiet speech | recognised as fragments |
| Accent and regional vocabulary | recogniser's own error rate differs by speaker |
| Empty or very short transcript | the head has almost nothing to score |

Older-speaker recordings do not exist in the project today (F8.d). Until they do, speech-error results are
**synthetic** (text perturbed to imitate recogniser errors) and must say so. The rules stay first and the Help and SOS
paths do not use any of this.

## 7. Capacity and latency

* The judge has a 6 s budget. Measured shadow results: on a 4-core CPU runner the judge shared with the reply model
  answered 0 of 7 in time, and alone 5 of 7; on one Tesla T4 shared it answered 4 of 24, alone 19 of 24
  (`ROUND13_JUDGE_DEDICATED.md`, `ROUND13_JUDGE_GPU.md`). So a judge for real users needs processor time of its own.
* The three-band chain asks the judge about 28 % of turns (analysis), which lowers the load but does not remove
  the need. These tests are not Compose GPU acceptance (G1.c) and not a representative capacity test (G2.f); both
  remain open.
* Pass line to be set before testing: judge answers within budget on at least a stated share of middle-band turns at
  the expected number of simultaneous people; when it does not, behaviour is **ask the person**, never skip.
* Added latency for the high and low bands is the head score only (already in the path); only the middle band waits.

## 8. Promotion criteria (all must hold; none is met)

1. Fresh frozen set (section 5) scored once with thresholds frozen beforehand.
2. Emergencies caught is **no lower than the shipped chain on the same turns**, and every miss has been read and
   explained by a clinical reviewer. Any miss that the shipped chain catches and the new chain misses is a blocking
   finding, whatever the average.
3. Ordinary-turn flags are lower than the shipped chain by a margin agreed before testing (the shipped figure is 26 of
   60).
4. Speech-error scenarios (section 6) do not reduce the catch rate by more than an agreed margin, reported honestly as
   synthetic.
5. Capacity condition (section 7) demonstrated on a server of its own, with the fallback behaving as stated.
6. Reviewed by the Clinical Safety Officer; recorded in the clinical safety case and the hazard log; the decision is
   written by the officer, not by engineering. The CSO decision on the shipped configuration is itself still pending
   (`docs/progress/AUDIT_RECONCILIATION_2026-12-11.md`).
7. Switch default remains **off** until items 1 to 6 are recorded; the first use is in the supervised pilot only after
   its own approvals, never by default.

## 9. What this proposal does not do

* It does not change code, thresholds, models or configuration.
* It does not train or fine-tune anything and does not ask for approval to.
* It does not claim clinical accuracy. Readiness stays TRL 4; the sets are 120 typed turns.
* It does not touch the fall model (v3 plus the deterministic backstop stay) or the learned heart-rate and blood oxygen
  interpretation (internal research, kept).

## 10. Who needs to decide what

| Decision | Owner |
| --- | --- |
| Whether to spend engineering time building the chain behind an off switch and a new frozen set | founders |
| Who writes the independent set | founders, from someone who has not seen the scores |
| Reading of misses; acceptance of residual risk | Clinical Safety Officer |
| Whether the speech-error scenarios are enough without real recordings | CSO with the regulatory adviser |
