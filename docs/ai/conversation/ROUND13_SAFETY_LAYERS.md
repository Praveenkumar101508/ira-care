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
| Rules with the emergency judge (gemma4:e2b, gemma4:e4b) | in CI on this pull request | | |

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
- **The judge is accurate but slow.** On set J (round 12) it caught 30 of 30 with no false alarms of its own, but
  it cannot answer every turn in time on free hardware.
- **Their strengths are complementary:** the head as a fast first pass, and the judge asked only when the head
  fires and the rules have not. That would put far fewer turns in the judge's queue. Whether the pair keeps the
  judge's precision is measured by this pull request's judge step on L and M, not assumed.
- **The rule additions are a product change, and they only add asking first.** A red flag asks the person before
  anyone is alerted, so a false alarm costs one question. They are recorded for the clinical safety officer's
  review with the rest of D-114.
