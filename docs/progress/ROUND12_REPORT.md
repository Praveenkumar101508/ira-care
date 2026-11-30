# IRA CARE: round 12 report (30 November 2026)

Every figure comes from `scripts/completion_summary.py` over `docs/progress/requirements.json`, or
from the CI run or evaluation file named beside it. Nothing is rounded up.

- Work ran in the build container and on GitHub's free runners. The owner's personal Mac was not
  used, nothing was bought, and no terms were accepted on the owner's behalf.
- Every pull request merged with all its checks green.
- No requirement was removed. No failed experiment is reported as a success.

## Measures

The start is `main` at `4bce5d6`, the round 11 close. "Now" is `main` after this round's pull
requests.

| Measure | Start | Now |
| --- | --- | --- |
| Hardware-independent software implementation | 180 / 195, 92.3 % | 180 / 195, 92.3 % |
| Hardware-independent software acceptance | 179 / 195, 91.8 % | 179 / 195, 91.8 % |
| Software verification | 134 / 210, 63.8 % | 135 / 210, 64.3 % |
| AI development (accepted) | 42 / 48, 87.5 % | 42 / 48, 87.5 % |
| OS development (accepted, hardware-independent) | 19 / 29, 65.5 % | 19 / 29, 65.5 % |
| Hardware integration | 0 / 14 | 0 / 14 |
| External and commercial readiness | 3 / 34, 8.8 % | 3 / 34, 8.8 % |
| Completed (accepted or better) | 182 / 258 | 182 / 258 |

**By state, now:** 23 implemented, 47 accepted, 135 verified, 0 device-validated, 53 blocked by
something outside the project. No state was set to failed: the one failed experiment (D-116) was a
candidate, not a requirement.

## What was done, by phase

| Phase | Pull request | Result |
| --- | --- | --- |
| 8, evidence integrity | 149 | E1.a, E2.f, J.c and F8.c checked against their evidence. None exceeds the register's rules, so no state changed. Each now says what its evidence does not show: J.c is an automated walkthrough, not a human presentation; E2.f is a stock emulator boot, not IRA CARE OS. |
| 6, production image | 150 | The API image left out the test suite (11 MB), the inherited assistant's documents and 12 packages and files that its entry points can never import. A static over-approximation of every import decided what goes, and CI checks the built image. |
| 2, emergency recognition | 151 | Two hold-out sets, I and J, each written and frozen before the approach it tests. A retrained talk head was **rejected** on set I: worse, and it lost a suicide-note warning and an intruder (D-116). The conversation model as judge caught **30 of 30** emergencies on set J with no false alarms of its own; the shipped head caught 25 of 30 with 11 false alarms. Recommended to the clinical safety officer and not switched on (D-117). |
| 3, real AI performance | 151 | At production time budgets on a 4-core CPU: the first model sentence takes about 1.2 s with one or two people, 7 to 10 s with four; with eight, 37.5 % of replies fall back to the template line. Emergency recognition in conversation is the keyword rules' alone at any load. |
| 7, product vision | 153 | The owner's 19 areas, one by one: kept, partial, not on this hardware, or missing. Two new-scope proposals are kept outside the register. |
| 1, application verification | 152 | **A product defect fixed:** the watch could not see a speech engine or recogniser outside the system image on Android 11 and later (no `<queries>`). With the fix and an open engine on the emulator, **C-18.a verified**: engine ready, each sentence within its limit, one at a time, volume put back. |

Three more weaknesses in the test journeys were found on slow runners and fixed, each retry bounded
and recorded: a hung `simctl launch`, a hung screen read, and a lost tap.

## Not done, and why

| Item | Why | What it needs |
| --- | --- | --- |
| D1.a (watch check-in by voice), C-17.a (recogniser lifecycle) | The emulator has no speech recogniser. The manifest now allows one to be seen, but none is on the image. | An open recogniser for the emulator image, or a physical watch |
| C-13.a, C-13.b (phone speech), C-15.a (push token on sign-out) | Phone speech and push tokens need a device and Firebase or APNs | A physical phone and push credentials |
| Fall model v4 (phase 4) | Every licensed fall set has been used, Erciyes and UMAFall now as hold-outs. A new candidate would have no independent test. | A new commercially usable fall dataset, or a permission reply (KFall, FallAllD, SisFall) |
| Raw PPG through Samsung's sensor SDK (phase 5) | It needs a Samsung developer account and partner approval, terms only the owner can accept, and a compatible Galaxy Watch. An adapter written without the SDK would not move F3.d. | The owner's decision on the SDK terms, and a Galaxy Watch |
| Inherited code still reachable (agents, memory, reasoning, voice), through lazy imports in privacy erasure, identity and app start-up | Removing it means changing that code, with its own tests | A careful change of its own |
| A re-audit of the 66 verified requirements whose evidence files do not name them | A heuristic, not a finding: most tests are named by behaviour | Review one by one |
| The model judge switched on | A clinical decision, and capacity: on a shared 4-core CPU it would time out under load | The clinical safety officer, and its own capacity or a timeout rule that asks the person first |

Each external dependency, with what to ask for and from whom: `docs/progress/RESOURCE_REQUESTS.md`.
