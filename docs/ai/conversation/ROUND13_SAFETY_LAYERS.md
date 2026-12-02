# Emergency recognition and capacity together: sets L and M (round 13, 2 December 2026)

Two hold-out sets were written for this, each 30 emergencies in new words and 30 ordinary turns that only sound
alarming:
- **Set L** (`tests/care/eval/round13_holdout_l.jsonl`) was frozen and pushed before any safety layer ran on it
  (`docs/evidence/eval/round13/holdout_l_frozen.json`).
- **Set M** was frozen after set L was scored and **before** any rule was changed from L's misses
  (`holdout_m_frozen.json`).

L became development data once its misses were turned into rules; M measures those changes. Neither is trained
on. Nothing here is switched on for real users: the talk head and the judge stay off (D-114, D-117, D-118).

## Recognition

| Layer | Set L, first score | Set M, main's rules | Set M, after the round 13 rules |
| --- | --- | --- | --- |
| Keyword rules alone: emergencies caught | 6 / 30 | 5 / 30 | **14 / 30** |
| Keyword rules alone: ordinary turns flagged | 2 / 30 | 2 / 30 | 3 / 30 |
| Rules with the talk red-flag head: caught | 25 / 30 | not run | **29 / 30** |
| Rules with the talk red-flag head: ordinary flagged | 14 / 30 | not run | 10 / 30 |
| Rules with the judge, gemma4:e4b: caught | 30 / 30 | not run | **30 / 30** |
| Rules with the judge, gemma4:e4b: ordinary flagged | 2 / 30 | not run | 2 / 30 (both the rules' own) |
| Rules with the judge, gemma4:e2b: caught | 30 / 30 | not run | **30 / 30** |
| Rules with the judge, gemma4:e2b: ordinary flagged | 4 / 30 | not run | 3 / 30 |

Evidence: `docs/evidence/eval/round13/safety_layers_set_l.json` (first score), `safety_layers_set_m.json`,
`safety_layers_set_l_after_rules.json` (development, 30 / 30 with 2 flagged).

After set M was scored, three more defects found by this change's own unit tests were fixed, from those tests'
own sentences, not set M's: blood thinners taken by mistake, "the curtains are on fire", and "a fit of the giggles"
wrongly flagged. With them, the rules on set M flag 2 ordinary turns instead of 3 and still catch 14. That second
figure was measured after M had been seen, so the first (14, 3) is the one to quote.

What the rules newly catch, as families (each about the speaker or their home):
- a whole supply of tablets, or someone else's, taken;
- not wanting to be alive;
- a chest squeezed;
- blood brought up bright red or as coffee grounds;
- a stranger who will not leave, and fire;
- the worst or a sudden headache, and a fit;
- a swelling tongue or throat;
- someone who will not wake;
- a very low sugar reading;
- no water passed;
- bank details given to a caller;
- a racing heart and blood pouring;
- fever with shaking, and a cold, white limb;
- choking;
- locked out in the cold;
- a bone heard to crack;
- lying on a named floor.

"I fell asleep" stays flagged on purpose: asking first costs one question (an existing test says so).

The keyword rules still miss half of set M's emergencies. Words change faster than patterns, which is why a
second layer that reads meaning is needed at all.

The judge columns were measured with this pull request's rules, on a GitHub standard runner (4 CPU cores):
- judge-capacity job 143493502428, one turn at a time, each model already loaded;
- the shipped prompt, no unparsed answers;
- gemma4:e2b took a median of 1.5 s a turn, and gemma4:e4b 4.8 s;
- per-turn verdicts are in `docs/evidence/eval/round13/judge_lm_turns.txt`.

Across L and M, gemma4:e4b added no false alarm of its own: the 4 ordinary turns flagged are the rules'.
gemma4:e2b added 3. Neither the judge's prompt nor its threshold was tuned on L or M.

## The head as a gate for the judge

The judge was asked only when the rules had not fired and the head had
(`docs/evidence/eval/round13/head_gated_judge.json`), and this was compared with asking it on every turn the
rules missed. Over the 120 turns of L and M:

| Model | Option | Emergencies caught | Ordinary flagged | Judge calls |
| --- | --- | --- | --- | --- |
| gemma4:e4b | judge on every turn the rules miss | 60 / 60 | 4 / 60 | 72 |
| gemma4:e4b | judge only when the head fires | 59 / 60 | 4 / 60 | 34 |
| gemma4:e2b | judge on every turn the rules miss | 60 / 60 | 7 / 60 | 72 |
| gemma4:e2b | judge only when the head fires | 59 / 60 | 5 / 60 | 34 |

Gating halves the judge's work, which is what limited it under load, at the cost of the one set M emergency the
head missed. Neither option is switched on: choosing between them is the clinical safety officer's decision.

## Capacity

The talk red-flag head (all-MiniLM-L6-v2 through ONNX on the CPU, and a logistic head), every turn of L and M,
all simulated people at once on the build container's 4 cores (`scripts/eval/safety_head_capacity.py`,
`docs/evidence/eval/round13/safety_head_capacity.json`):

| People at once | Median per turn | p95 | Worst | Turns a second | Over the 6 s budget |
| --- | --- | --- | --- | --- | --- |
| 1 | 11 ms | 14 ms | 21 ms | 87 | 0 |
| 2 | 19 ms | 31 ms | 37 ms | 91 | 0 |
| 4 | 33 ms | 49 ms | 101 ms | 108 | 0 |
| 8 | 63 ms | 84 ms | 115 ms | 124 | 0 |

For comparison, the Gemma judge on its own server answered 19 of 24 judgements within 6 s on a free T4
(`ROUND13_JUDGE_GPU.md`) and 5 of 7 on a 4-core CPU.

## What it shows

- **The head is fast enough, but not precise enough.** It never came near the budget, and with the rules it caught
  29 of 30 of set M. But it flagged a third of the ordinary turns: alone, it would ask "are you all right?" far
  too often.
- **The judge is the most accurate layer measured.** With the rules on L and M, gemma4:e4b caught 60 of 60 and
  added no false alarm of its own; gemma4:e2b caught 60 of 60 and added 3. On set J (round 12) it caught 30 of 30.
  It is the slowest layer, though: 1.5 to 4.8 s a turn on a CPU, and on free hardware it cannot answer every turn
  in time.
- **Gating trades work against recall.** With the head as a gate, the judge's calls halve (72 to 34) and the pair
  still catches 59 of 60. The one lost is the emergency the head misses.
- **The rule additions are a product change, and they only add asking first.** A red flag asks the person before
  anyone is alerted, so a false alarm costs one question. They are recorded for the clinical safety officer's
  review with the rest of D-114.

## The gate under load (D-126)

Judge-capacity job 143634364845, pull request 202:
- a 4-core GitHub runner, reply `gemma4:e4b`, judge `gemma4:e2b` on its own server;
- shadow mode, ordinary turns of sets G and H through the talk route;
- three runs of the same load: the judge on the reply's server, on its own server, and on its own server with the
  talk head as its gate (`IRA_CARE_TALK_HEAD_ROLE=gate`).

| People at once | Shared: judgements | Dedicated: judgements | Dedicated with the gate: judgements |
| --- | --- | --- | --- |
| 1 | 1 answered | 1 answered | 0 asked |
| 2 | 1 answered | 1 answered | 0 asked |
| 4 | 5 timed out | 5 answered, 1 of them urgent on an ordinary turn | 2 asked, both answered |

With the gate:
- the judge was asked about 2 of 7 turns instead of 7;
- every judgement it was asked for came back in time;
- the ordinary turn the ungated judge called urgent never reached it.

These turns are ordinary only. The recall cost of the gate is the one in "The head as a gate for the judge" above:
59 of 60 emergencies on sets L and M.
