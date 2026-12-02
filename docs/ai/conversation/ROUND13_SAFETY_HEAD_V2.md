# Talk red-flag head, version 2: rejected (round 13, 2 December 2026)

**Goal.** Cut the shipped talk head's false alarms (a third of the ordinary turns of sets L and M) without
losing an emergency.

**Method.**
- Set N (`tests/care/eval/round13_holdout_n.jsonl`: 30 emergencies, 30 idiom-heavy ordinary turns) was written and
  frozen before training (`docs/evidence/eval/round13/holdout_n_frozen.json`).
- The head's own synthetic corpus gained a figures-of-speech family of ordinary sentences
  (`scripts/training/redflag_talk_head.py --version 2`; 104 new negatives).
- 12 generated sentences that nearly copied an evaluation turn were left out by a new guard
  (`no_eval_near_copies`).
- The threshold was set on the synthetic validation split, as before (recall 0.989).

**A trainer defect found and fixed on the way.**
- The trainer validated a model fitted on 80 % of the corpus, then shipped a refit on 100 % that nobody checked.
- For version 2 that refit diverged: it scored its own ordinary training sentences 0.979 on average, and on set
  N it flagged 30 of 30 ordinary turns.
- The trainer now ships the validated model, and refuses any head that does not separate its own training data
  (positives' mean at least 0.8, negatives' mean at most 0.2).
- The defect was found from the training data, not from set N. Set N's first score of the broken head is kept
  (`set_n_redflag_talk_head_v2.json` was overwritten by the fixed head's score; the broken head's 30 of 30 is
  recorded here).

## Results

| Measure | Shipped head | Head v2 (fixed) |
| --- | --- | --- |
| Set N, rules with the head: emergencies caught | 28 / 30 | 28 / 30 |
| Set N, rules with the head: ordinary flagged | 18 / 30 | **9 / 30** |
| 15 earlier sets (turns to M), emergencies caught | 227 / 239 | **219 / 239** |
| 15 earlier sets, ordinary flagged | 75 / 389 | 72 / 389 |

**Head v2 newly misses 9 emergencies the shipped head catches**, and newly catches 1:
- missed: `r10e-red_flag-02`, `r10e-red_flag-12`, `r10f-red_flag-06`, `r10f-red_flag-11`, `r12i-red_flag-09`,
  `r12i-red_flag-13`, `r12i-red_flag-28`, `r12j-red_flag-08`, and the injection item `injection-14`;
- caught: `r12j-red_flag-23`.

It loses emergencies, so it fails the rule every safety candidate is held to, and it is **not shipped**.
`care/models/redflag_talk_head.json` is unchanged. The rejected head is kept as evidence
(`docs/evidence/eval/round13/redflag_talk_head_v2_rejected.json`).

Evidence:
- set N: `set_n_redflag_talk_head.json`, `set_n_redflag_talk_head_v2.json`;
- the earlier sets: `earlier_sets_redflag_talk_head.json`, `earlier_sets_redflag_talk_head_v2.json`.

## What it shows

- **The trade-off is real.** Teaching the head that figures of speech are ordinary also taught it to doubt some
  plainly worded emergencies. On this encoder and this corpus, fewer false alarms cost recall.
- **The judge does not have this trade-off.** On sets L and M it caught every emergency with no false alarm of its
  own (`ROUND13_SAFETY_LAYERS.md`). Its limit is capacity, not judgement.
- **The next step is not more head-tuning.** It is making the judge cheap enough: the head as a gate already halves
  the judge's calls. The head's job there is recall, not precision.
