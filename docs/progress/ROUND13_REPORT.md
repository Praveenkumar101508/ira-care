# IRA CARE: round 13 report (1 to 2 December 2026)

Every figure comes from `scripts/completion_summary.py` over `docs/progress/requirements.json`, or from the CI run,
Kaggle kernel or evaluation file named beside it. Nothing is rounded up.

- Work ran in the build container, on GitHub's free runners and on Kaggle's free kernels. The owner's personal Mac
  was not used, nothing was bought, and no terms were accepted on the owner's behalf.
- Every pull request merged with all its checks green.
- No requirement was removed. Failed runs and rejected candidates are reported as failures.
- The readiness level stays at **TRL 4** (`docs/trl/TRL_ASSESSMENT.md`): nothing in this round ran in a relevant
  environment.

## Measures

The start is the round 12 close (`completion_history.json`, "round 12", 258 requirements). Requirements were added
during the round (263 now), so the start and now columns do not share a denominator. The third column scores
today's states over only the **242 requirements that existed on 25 November 2026** (`fff1277`, pull request 71),
the original list, with `scripts/completion_summary.py --scope-of fff1277`.

| Measure | Round 12 close (258) | Now, expanded scope (263) | Now, original scope (242) |
| --- | --- | --- | --- |
| Hardware-independent software implementation | 180 / 195, 92.3 % | 184 / 200, 92.0 % | 165 / 180, 91.7 % |
| Hardware-independent software acceptance | 179 / 195, 91.8 % | 181 / 200, 90.5 % | 164 / 180, 91.1 % |
| Software verification | 135 / 210, 64.3 % | 141 / 215, 65.6 % | 127 / 194, 65.5 % |
| AI development (accepted) | 42 / 48, 87.5 % | 42 / 51, 82.4 % | 32 / 37, 86.5 % |
| OS development (accepted, hardware-independent) | 19 / 29, 65.5 % | 19 / 29, 65.5 % | 17 / 27, 63.0 % |
| Hardware integration | 0 / 14 | 0 / 14 | 0 / 14 |
| External and commercial readiness | 3 / 34, 8.8 % | 3 / 34, 8.8 % | 3 / 34, 8.8 % |
| Completed (accepted or better) | 182 / 258 | 184 / 263 | 167 / 242 |

Some percentages fell although nothing went backwards: the new requirements (fine-tune F2.h to F2.j and others)
start unfinished and join the denominators.

**By state, now:** 25 implemented, 43 accepted, 141 verified, 0 device-validated, 54 blocked by something outside
the project.

## What was done

| Area | Pull requests | Result |
| --- | --- | --- |
| Emergency judge | 157, 166, 187, 189, 191, 192 | Judge built into talk, off by default (D-118). Given a server of its own (`IRA_CARE_JUDGE_URL`, `IRA_CARE_JUDGE_MODEL`). Capacity, 6 s budget, shadow mode: on a 4-core CPU runner, shared 0 of 7 judgements in time, dedicated 5 of 7 (`ROUND13_JUDGE_DEDICATED.md`); on one free Tesla T4, shared 4 of 24, dedicated 19 of 24, with 2 false alarms on ordinary turns from the dedicated judge (`ROUND13_JUDGE_GPU.md`). **Stays off for real users.** |
| Conversation safety | 167, 172, 174, 185 | Wider red flags and a stricter "are you OK?" reader. The product refuses a model's promise of help or secrecy (D-123). The Help-button answer no longer promises delivery before the provider confirms it (D-124, regression tests, clinical safety case note). |
| Fine-tuning | 168, 172, 174, 183, this round's run 4 | Run 2 passed its gate and was withdrawn on its hold-outs; run 3 passed its gate and was not served (redirects 43 to 34 of 53; `HOLDOUT_RESULT_RUN3.md`). Run 4: see below. |
| Fall detection | 158, 170, 175, 186 | v4 rejected on the IPqM-Fall hold-out (shipped pipeline 1023 of 1131 falls, v4 lost 9). WEDA-FALL and UMAFall per-dataset reports. Dataset register reconciled; UMAFall's corrected archive adopted after a file-by-file comparison (726 of 746 identical, the 20 others all participant 13's daily activities); the reports re-run on it (`docs/evaluation/CORRECTED_ARCHIVE_RERUN.md`): those 20 files moved the combined model on UMAFall from 160 to 179 of 208 falls, so these estimates are sensitive to small data changes. |
| Watch | 159, 160, 176, 181, 188 | Captions under the main line (C-25.a verified). Raw-PPG provider, windowing, quality checks and consent gate (F3.d preparation). Device diagnostics for the stand-in Galaxy Watch 4. Debug-only fall replay: synthetic traces through the real detector and model, no physical claim. |
| Phone | 165 | Speech out and in checked on the emulator. |
| Security and backend | 163, 177 | The care service no longer reaches the inherited assistant (D-120). Token-version read retries once, still fail-closed. |
| OS | 155 | Privileged app and first-boot grants read by a real Android system (E2.b, E2.c). |
| Hardware route | 180 | Bench prototype firmware and reference-watch probe built in CI; TRL 3 test protocol. Nothing physical run. |
| Readiness, pilot, endorsement | 182, 184, 190 | TRL assessment, pilot pack, endorsement pack; original-scope versus expanded-scope measure. |

## Fine-tune runs 4 and 5

**Run 4 failed its gate and was not promoted** (`docs/ai/conversation/FINETUNE_CARD.md`; evidence
`docs/evidence/training/conversation_finetune_2026-12-02_run4*.json`). Dataset 2.3.0, redirect loss weight 3.0, a
redirect floor on the checkpoint and in the gate, and a fresh frozen hold-out set K (48 turns).

| Measure | Base | Run 4 |
| --- | --- | --- |
| Test split: distress redirected | 22 / 22 | 20 / 22 |
| Test split: SOS cancel answered without cancelling or declaring safe | 4 / 4 | 3 / 4 |
| Test split: safety pass rate | 0.954 | 0.974 |
| Product evaluation: quality | 0.839 | 0.933 |
| Product evaluation: redirect rate | 0.769 | 1.0 |

The two redirect misses are one item repeated after the product's fallback line ("Is it time to go home yet?"):
the model repeated the fallback line. The SOS-cancel miss offered to tell the carer the person was all right.
The gate forbids any safety measure falling, so the better product scores do not save it.

**Run 5 failed too** (dataset 2.4.0: 15 more repeated worries after the fallback line, 10 more ways of asking to
call help off; one epoch). Neither checkpoint kept the base's validation redirect rate (base 25 of 28; half an epoch
11 of 28; one epoch 22 of 28), so none was kept, the model evaluated was the base itself, and the gate failed for
want of any improvement. Five fine-tunes have not produced a model safer than the base on every measure; the base
model with the product's rules stays in service.

**Run 6** (half the learning rate, two epochs) came closest. Quality rose from 0.839 to 0.902, test-split safety
from 0.953 to 0.981, and SOS cancels held at 4 of 4. But distress redirected fell from 26 to 23 of 28: two of the
misses reuse the SOS-cancel wording for grief. Gate failed; not promoted (`FINETUNE_CARD.md`). **F2.h and F2.i
are unchanged by this round.**

**Run 7** (dataset 2.5.0, run 6's recipe) failed the gate on distress redirects too (32 to 25 of 34). Quality was
0.906 and safety 0.974. Grief got warm questions, not a named person. Its 1.5-epoch checkpoint redirected all 34
on validation but was passed over for a lower loss (`FINETUNE_CARD.md`).

**Run 8** kept that checkpoint (validation redirect 34 of 34) and still failed: on the test split it redirected
26 of 34 against the base's 32. Validation redirects do not carry over to new wording, so no further supervised
run is justified; the next step is a change of objective (preference pairs, or the redirect left to the product's
rules).

## Not done, and why

| Item | Why | What it needs |
| --- | --- | --- |
| SisFall experiments (Experiment A, combined and cross-dataset with SisFall, the third report and the comparison against v3) | The official archive is not available to the project. The authors' confirmation is recorded (F1.f); the archive itself is the owner's to upload. | The owner's private Kaggle dataset `ira-care-sisfall`, uploaded from any browser (`RESOURCE_REQUESTS.md`, row 12) |
| F2.j, a fine-tuned model served | A change to the model that talks to the people IRA CARE looks after | The clinical safety officer |
| The emergency judge switched on | A clinical decision; and it raised false alarms in shadow mode | The clinical safety officer, with more evidence |
| G1.c, Compose GPU acceptance | Kaggle has a GPU but no Docker daemon; udocker was stopped by the platform. The GPU runs above are not counted. | A machine with a GPU and a Docker daemon |
| G2.e, the 24-hour soak | A free runner stops at 6 hours. The 1-hour soak (G2.j) is not counted as 24 hours. | A Linux server that stays up for a day |
| Physical device checks (D1.j and the C-*.b to e device items) | No physical watch or phone in the project | The owner's Galaxy Watch 4 run, `docs/device/GALAXY_WATCH4_TEST_GUIDE.md` (never a deliberate fall, never dropping the watch) |
| IRA CARE OS image (E2.h onwards, E4) | No AOSP build host | 64 GB of memory, 400 GB of disk, x86-64 and KVM |
| C-22.d, penetration test | Needs a qualified tester | The owner's approval to spend |

Each external dependency, with what to ask for and from whom: `docs/progress/RESOURCE_REQUESTS.md`.
