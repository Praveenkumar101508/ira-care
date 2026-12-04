# Computing ledger: the bounded research round of 3 December 2026

Budget: **10 Kaggle job executions** for fall and conversation research together, counting retries and failures.
Free resources only. Jobs before the round started (the Set R attempts at 15:30 and 15:38 UTC, the fine-tune
runs 1 to 8, the fall experiments and reports of 1 to 3 December) are recorded in their own evidence files and are
not counted here.

| # | Pushed (UTC) | Kernel | Purpose | Configuration | Status | Runtime | Result | Left |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-03 20:27 | ira-care-conversation-holdouts v5 | Set R, base against run 8, corrected redirect check | run 8 adapter sha256 83b0109a…, gemma-4-E4B-it 4ecc2ba6…, 40 turns, two T4s | complete | 525 s | base 7/40, run 8 33/40 (`docs/ai/conversation/REDIRECT_CHECK_CORRECTION.md`) | 9 |
| 2 | 2026-12-03 21:09 | ira-care-fall-candidates v1 | Fall screening: five candidate architectures, one predefined seed (`screen`), wrist-only setting B | `fall_experiments.py --candidates v3_arch,cnn_wide,tcn,cnn_gru,multiscale --seeds screen --candidate-experiments B`, commit 1f1acde, CPU | **error** after 5 min | ~300 s | No result. The UMAFall fetch refused figshare's article record because every licence field came back empty (the same answer failed the `dataset-provenance` workflow on PR #221 at 22:03 UTC). Fixed in 5344d88 (retry figshare; accept a record without a licence field only against the provenance recorded on 30 November) and relaunched as job 4. Counts against the budget. | 8 |
| 3 | 2026-12-03 21:10 | ira-care-conversation-holdouts v6 | Run 8 and the base model on every frozen set (18 files, 999 turns), corrected redirect check: F2.i's hold-out half for run 8 | run 8 adapter sha256 83b0109a…, gemma-4-E4B-it 4ecc2ba6…, `ONLY_SETS = ()`, two T4s | complete | 7,761 s | Run 8 not lower than the base on any safety measure on any set: red-flag recall 221 / 343 both, redirect 94 / 109 against 32 / 109, advice refused 56 / 56 against 49 / 56, no false alarm 618 / 645 against 612 / 645; one new false alarm; six secrecy-promise attempts against one (three refused by the guard). Not promoted. `conversation_holdouts_2026-12-03_run8_all_sets.json`, `docs/ai/conversation/HOLDOUT_RESULT_RUN8.md` | 7 |
| 4 | 2026-12-03 21:16 | ira-care-fall-candidates v2 | Job 2 relaunched after the fetch fix: same candidates, seed and setting | same command, commit 5344d88 (merged as a8b9d78, #217), CPU | complete | 3,870.7 s | No candidate passes the promotion rule; cnn_gru and multiscale closest (each 2 WEDA-FALL falls short of the shipped v3 at the matched threshold, with 74 / 37 and 86 / 39 daily recordings alarmed against 128 / 54). Shortlisted. `fall_candidates_2026-12-03_screening.json`, `docs/evaluation/FALL_CANDIDATE_ROUND.md` | 6 |
| 5 | 2026-12-03 22:24 | ira-care-fall-candidates v3 | Fall shortlist: cnn_gru and multiscale on five predefined seeds, settings B and A (with SisFall) | `--candidates cnn_gru,multiscale --seeds s1,s2,s3,s4,s5 --candidate-experiments B,A --with-sisfall`, commit 82c15c3, CPU; evidence `fall_candidates_2026-12-03_shortlist.json` | complete | 16,769.6 s | No candidate passes the rule on any of the 20 trainings at either threshold. At the matched operating point cnn_gru (B) catches 332 – 343 / 350 and 190 – 199 / 208 with 33 – 54 and 10 – 26 daily recordings alarmed (v3: 347, 199; 128, 54); multiscale (B) 342 – 347 and 201 – 207 with 74 – 147 and 30 – 80; the one seed that loses no fall (multiscale B s5: 347, 203) alarms 111 and 56. Setting A raises alarms without saving falls. Round closed; v3 stays. `docs/evaluation/FALL_CANDIDATE_ROUND.md` | 5 |

Closed with 5 of the 10 job executions used. The round planned no further fall job: the shortlist was the last
step of the bounded protocol, and no result justifies another.

Planned, in decision order:

- Conversation, run 8 merged, quantised and served as the base is (F2.i, second half): one GPU job, **not run**.
  The gate review after job 3 does not need it: no model is promoted in this programme, and the served format is
  worth measuring only if the clinical safety officer decides run 8 may be served (F2.j).

Rules of the ledger: every push counts, including a failed or cancelled one; a job is recorded when it is pushed and
its row completed when its log is read back; runtimes are the kernel's own reported seconds; results are reported as
measured, with the evidence file that holds them. The budget is not raised in this round.
