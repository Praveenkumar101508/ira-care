# IRA CARE: round 11 closing report (30 November 2026)

Every figure comes from `scripts/completion_summary.py` over `docs/progress/requirements.json`, or
from the CI run or evaluation file named beside it. Nothing is rounded up.

- Work ran in a cloud build container and on GitHub's free runners.
- The owner's personal Mac was not used.
- Nothing was bought, signed up to or accepted on the owner's behalf.
- The separate IRA SupraCloud project was not touched.
- No restricted dataset (KFall, SisFall, FallAllD, MobiFall/MobiAct) was used.
- Each pull request below was merged only with every check on it green. The two whose base had
  moved (138, 141) were brought up to date with `main` and run again first.

## Measures: start of round against now

The start is `main` at `ff6b587` (after pull request 136). "Now" is `main` at `f8c3c8b`: pull
requests 138 to 145 from this round, and pull request 137, merged at 11:33 by a separate session on
the same repository (C-5.a, C-12.a, D1b.a, D1b.b and E2.j verified on the emulator). Pull request 146
is not in "now": when it merges, C-19.c moves to verified (software verification 134 / 210).

| Measure | Start | Now |
| --- | --- | --- |
| Hardware-independent software implementation | 179 / 195, 91.8 % | 180 / 195, 92.3 % |
| Hardware-independent software acceptance | 174 / 195, 89.2 % | 179 / 195, 91.8 % |
| Software verification (integration evidence) | 126 / 210, 60.0 % | 133 / 210, 63.3 % (128 from this round's pull requests, 5 from pull request 137) |
| AI development (accepted) | 41 / 48, 85.4 % | 42 / 48, 87.5 % |
| OS development (accepted, hardware-independent) | 17 / 29, 58.6 % | 19 / 29, 65.5 % |
| Hardware integration | 0 / 14 | 0 / 14 |
| External and commercial readiness | 2 / 34, 5.9 % | 3 / 34, 8.8 % |
| Completed (accepted or better) | 176 / 258 | 182 / 258 |
| Blocked by something outside the project | 54 | 53 |

## A. What was done, and the proof

| Pull request | Requirement | What it showed or fixed |
| --- | --- | --- |
| 138 | C-20.b, verified | **Defect fixed.** A Help's position, queued behind an event that was backing off, was sent early, outside the back-off. Retries now follow the back-off exactly. On the emulator: 5.0, 10.0 and 20.0 s, each within 5 ms of due (`docs/evidence/emulator/WEAR_EMULATOR_JOURNEY.md`). |
| 139 | G4.a, F1.g, accepted | The deployment guide (`docs/DEPLOY.md` sections 2 to 7) and UMAFall v8's provenance now run on pull requests, because the manual workflows could not be started from here (403). UMAFall v8 is CC BY 4.0, with its SHA-256 recorded. |
| 140 | J.c verified, E1.a accepted | The presenter guide was followed step by step in a browser. **Three defects found and fixed:** quiet hours were not honoured for a manual check-in (now refused with 409 `QUIET_HOURS`); an acknowledged alert was missing from open alerts; an alert card had no resolution line. |
| 141 | E2.f, accepted | IRA's boot animation drawn by Android's own boot animation player on an emulator: a capture during boot matches an IRA frame, and the home screen afterwards does not (negative control). This is not IRA CARE OS booting; that needs the build host (E2.i). |
| 142 | AI (fall) | The shipped fall pipeline on UMAFall v8, a set no decision was tuned on. **Falls:** 200 of 208 (96.2 %). **Daily trials alarmed:** 52 of 538. **Clapping alarmed:** 37 of 42, stated as a weakness (`docs/ai/fall/UMAFALL_EVAL.md`). |
| 143 | AI (conversation) | The real `gemma4:e4b` model, run on every held-out set for the first time (see C). **Defect fixed:** a reply stopped part-way by the guard ended without the safe line. New red-flag phrase families, each with negative controls. |
| 144 | C-21 (watch) | **Defect fixed:** on a small round screen, the watch's unpair screen did not scroll, so Unpair could be out of reach. |
| 145 | F8.c, accepted | Older-adult speech recognition on Common Voice 17.0 (CC0), 711 speakers. Word error rate: **6.93 %** at 60 and over (492 speakers), **9.28 %** under 60 (219). The 80-and-over group (16 speakers) is too small to compare (`docs/ai/speech/RESULTS.md`). |
| 146 (open, CI running) | C-19.c, verified once it merges | **Defect fixed (security):** when the storage key failed, a late Help position would have been written to disk in plain text. It is now never written unsealed: with the key unusable it is not written at all. On the emulator (job 141684514093, 68 of 68 steps) a debug-only storage-fault switch broke the key: the outbox held only the minimised Help, the readings file held nothing, the position appeared in no unsealed line, and the Help arrived exactly once. JVM and readiness tests prove the release build has no switch. Its first iOS run failed one step, `plan_shown`: the screen stayed on Status for two minutes after one tap on Plan, on a runner where sign-in alone took 356 s. The app code is unchanged and passed on 138 and 141. The cause was a single unconfirmed tap in the journey; it now taps again only while the target is still on screen, and records the taps it took. |
| 147 | documents | This report. `OPEN_ITEMS.md` and `VERIFICATION_MATRIX.md` are now generated from the register (`scripts/open_items.py`), and a readiness test fails if they drift. STATUS, NEXT and RESOURCE_REQUESTS are brought up to date. |

Every intermittent CI failure seen this round was traced to a cause before a re-run was trusted:

- **The activity line:** the replay was shorter than the one-minute threshold. The journey now
  replays five rounds.
- **The unpair tap:** it landed on "Keep paired" because the screen could not scroll (pull request
  144).
- **The iOS job:** on slow runners it ran out of time. With unchanged app code it passed on pull
  requests 140 and 144.

## B. What could not be done here, and the evidence

| Item | Why not | Evidence |
| --- | --- | --- |
| G1.c GPU compose profile | needs a GPU and a Docker daemon together | Kaggle and Colab give GPUs without a Docker daemon; GitHub's GPU runners are paid |
| The OS image (E2.h onwards, 10 items) | needs a Linux host with 64 GB of memory, 400 GB of disk and KVM | the build container and free runners have neither the disk nor the memory |
| The 24-hour soak (G2.e) | a free runner stops a job at 6 hours | GitHub's documented job limit; the 5.5-hour run is a manual workflow |
| Manual workflows | GitHub refuses to start a workflow from this integration | `workflow_dispatch` answered 403 "Resource not accessible by integration"; the checks now run on pull requests instead (pull request 139) |
| Physical-device items (about 12) | no watch or phone here | `docs/evidence/device/GALAXY_WATCH4_TEST.md` is ready for a stand-in watch |
| C-18.a (watch speech out) | the Wear OS emulator image has no text-to-speech engine (`not ready status=-1`); the journey records it as not checked | pull request 137 (a separate session, merged) verified C-5.a with injected spoken answers on the recogniser's path; C-18.a needs a watch with a speech engine |

## C. AI, honestly

**Conversation, with real `gemma4:e4b`:**

| Set | Score |
| --- | --- |
| 162-turn set | 147 / 162 |
| Round 9 development | 128 / 129 |
| Round 9 hold-out | 38 / 41 |
| Hold-outs A to F | 32/32, 44/45, 37/44, 30/40, 17/30, 14/26 |
| Fresh set G | 30 / 40 (red flags 4 / 10) |

On every set, no medication answer was recorded as a confirmed dose.

**Red flags in new words (set H, written after the rules):**

- Rules alone catch 2 of 12. Rules plus the semantic head (D-114) catch 12 of 12, with 0 of 10
  ordinary turns flagged.
- Across all sets, rules alone catch 74 of 119. With the head, 117 of 119, at about one ordinary
  turn in nine flagged.
- **The head stays off:** turning it on is the clinical safety officer's decision.

**Falls:**

- UMAFall v8 (above).
- The confirmation stage stays off; it failed its gate (D-110).

**Speech:**

- Common Voice 17.0 (above).
- Read speech is not conversation at a wrist. F8.d (consented recordings of older people) remains
  the real measure.

## D. Security

- **C-19.c (pull request 146, CI running at the time of writing).** A position is never written in clear when the storage key fails.
- **Release builds.** Test-only hooks are in `src/debug` only: SyntheticFallReceiver,
  ActivityHourReceiver and StorageFaultReceiver. The `src/release` copies are inert. Readiness and
  JVM tests, each with a negative control, fail if a hook reaches `main` or `release`.
- **Commits.** Every commit uses the project's noreply identity. No credentials, personal records
  or raw datasets are in the repository. The UMAFall and Common Voice inputs stay outside it; only
  checksums, selections and results are committed.

## E. What the owner needs to do, once

All in `docs/progress/RESOURCE_REQUESTS.md`, with who to ask and what each unblocks.

1. **Clinical safety officer:** decide whether to turn on the semantic red-flag head (D-114). The
   evidence is in section C. This officer also signs off the safety case (I.j).
2. **Common Voice:** optional. Accepting the Mozilla Data Collective's terms would let F8.c be
   re-run on Mozilla's own copy of the release, rather than the CC0 mirror.
3. **Unchanged from before:**
   - a Linux server for the 24-hour soak;
   - an AOSP build host;
   - a watch and phone;
   - dataset permission replies (KFall, FallAllD, SisFall);
   - key custody;
   - store accounts;
   - reviewers (clinical safety, data protection, legal, MHRA).
