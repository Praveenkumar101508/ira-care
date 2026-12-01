# Fall v4 on IPqM-Fall: rejected (round 13, 1 December 2026)

The frozen protocol (`IPQM_FALL_FROZEN_PROTOCOL.json`, commit `f035975`) was committed before any
detector ran on the data. The candidate's gate (`fall_v4_gate.json`, commit `5e1ecb7`) was chosen
on UMAFall by leave-one-subject-out cross-validation in CI and committed before it ran here. The
hold-out was then run once: `scripts/eval/fall_ipqm_eval.py`, output `ipqm_eval.json`. The archive's
sha256 matched the protocol's. Nothing was changed after the run.

## Result

| Wrist recordings (both wrists) | Shipped pipeline | v4 candidate |
| --- | --- | --- |
| Falls caught | **1023 / 1131 (90.4 %)** | 1014 / 1131 (89.7 %) |
| Daily-activity recordings with a false alarm | 25 / 1495 (2.24 an hour) | 21 / 1495 (1.88 an hour) |
| Military-operation recordings with an alarm | 171 / 605 | 149 / 605 |

**Promotion gate: failed.** v4 lost 9 falls that the shipped pipeline caught (participants 2, 6,
10 and 12; FALL1, FALL3 and FALL4, both wrists), so condition 1 ("loses no fall") fails, although
condition 2 ("fewer false alarms") holds. On UMAFall, its development data, it had lost none.

**Decision (D-119): v4 is rejected. The shipped fall pipeline is unchanged.** By the protocol's
own rule, a further candidate needs a further independent data set; IPqM-Fall is now used.

## What this run also shows about the shipped pipeline

This is the shipped pipeline's first evaluation on wrist data from people and watches it was never
developed on (Galaxy Watch 4, 15 participants, 3,231 recordings):

- 90.4 % of fall recordings raise. The misses gather in the armed variants (FALL1R 138/166,
  FALL3R 124/164, FALL4R 128/142): a rifle held in both hands changes what the wrist feels.
- Daily activities: 25 of 1,495 recordings raise, 2.24 an hour; ADL1 is most of them (10 of 28).
- Military operations raise often (171 of 605; MO9, dropping from a run to prone, 35 of 35). They are
  deliberate drops to the ground, close to a fall by design, and not activities of the people IRA
  CARE is for.

## Limits

- 15 young military personnel performing falls on purpose. **No validation for older adults is
  claimed.**
- 90 Hz resampled to 50 Hz by linear interpolation without an anti-alias filter (as frozen).
- A recording counts as caught if the pipeline raises at least once anywhere in it.

Per wrist, per activity code, per participant and armed or not: `ipqm_eval.json`.
