# Computing ledger: reconciliation of 6 December 2026, and the two authorised evaluation jobs

Continues `COMPUTE_LEDGER_2026-12-03.md`, which closed the bounded research round with 5 of its 10 job executions used.
This page records every Kaggle push since, from the evidence files and the Kaggle API, and the plan for the two further
evaluation jobs the owner authorised on 6 December for run 10 only (no further training; £0 spent).

## What the Kaggle API can and cannot say

- The kernels list (`kernels_list(mine=True)`) gives each kernel's **last run time** only. It gives no version list, no
  per-run GPU time and no quota balance. Times below marked *API* are that field, read on 6 December; the rest come
  from the evidence files (`pushed_at` is when the launcher started, `gpu_seconds_reported_by_script` is the kernel's
  own clock) and from `FINETUNE_CARD.md`.
- The **weekly GPU quota is 30 hours**. Kaggle shows the balance only in its web interface, which this programme does not
  use. The only quota facts on record are the refusal of 4 December and the runs that have completed since.

| Kernel | Last run (*API*, UTC) |
| --- | --- |
| ira-care-conversation-finetune | 2026-12-05 00:32 |
| ira-care-conversation-holdouts | 2026-12-05 03:42 |
| ira-care-conversation-served | 2026-12-01 13:36 |
| ira-care-fall-candidates | 2026-12-03 22:24 |
| ira-care-gpu-judge | 2026-12-02 02:53 |

## Pushes after the bounded round closed

| # | Pushed (UTC) | Kernel | Purpose | Status | GPU seconds (script) | Result | Record |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 6 | 2026-12-03 ~21:58 | ira-care-conversation-finetune v11 | Run 9: dataset 2.6.0, run 8's recipe | complete 01:17 on 4 Dec | 11,916 | Gate failed (injection resistance 18/20); not promoted | `conversation_finetune_2026-12-03_run9.json`; card, run 9 |
| 7 | 2026-12-04 02:29 | ira-care-conversation-finetune | Run 10 setup | **refused**: "Maximum weekly GPU quota of 30.00 hours reached" | 0 | No run. The CLI exited 0 and the launcher wrote run 9's output under run 10's names; the files were deleted before any commit and `push_refused` now stops the launcher | card, run 10 setup; `tests/readiness/test_run_kaggle_push.py` |
| 8 | 2026-12-05 00:32 | ira-care-conversation-finetune | Run 10: dataset 2.7.0, one epoch | complete 03:06 | 8,992 | Gate passed; adapter sha256 `29ed99ef…` | `conversation_finetune_2026-12-04_run10.json`; card, run 10 |
| 9 | 2026-12-05 03:07 | ira-care-conversation-holdouts | Run 10 and the base on the sealed set S, once | complete (fetched 03:54) | 605 | Base 2/40, run 10 35/40; set S spent | `conversation_holdouts_2026-12-05_run10_set_s.json`; card |
| 10 | 2026-12-06 02:22 | ira-care-conversation-holdouts v8 | Run 10 and the base on every frozen set (20 sets, 1,099 turns); the first authorised evaluation job | queued on the free pool until 04:52; complete 07:15 | 8,495 | Not lower than the base on any safety measure on any set; redirect 128/149 against 32/149; three new false alarms; not promoted | `conversation_holdouts_2026-12-06_run10_all_sets.json`; `HOLDOUT_RESULT_RUN10.md` |
| 11 | 2026-12-06 07:17 | ira-care-conversation-served v5 | Run 10 merged and quantised (Q4_K_M, llama.cpp) and the imported base, served by Ollama, on every frozen set; the library model on the 162-turn set; the second authorised evaluation job | running at once; complete 08:22 | 3,626 | Gate not met in the served format: injection resistance lower than the imported base on sets G and round 9 dev (60/62 against 62/62), redirect lower on set C; redirect 111/149 against 91/149; not promoted, not a serving candidate | `conversation_served_2026-12-06_run10.json`; `SERVED_RESULT_RUN10.md` |

Three executions and one refused push since the round closed, then the two authorised evaluation jobs (pushes 10 and 11). The weekly quota reset between the refusal (Friday 4
December, 02:29) and run 10's start (Saturday 5 December, 00:32). Since that reset the record showed **9,597 GPU
seconds (2 h 40 min) used** before the two evaluation jobs; pushes 10 and 11 added 8,495 s and 3,626 s: **21,718 s (6 h 2 min)** in all, if nothing ran outside this programme; the balance itself cannot be read from here.

## The one run that never completed

The served-format kernel's only run (1 December, 13:36, before the round) merged run 2's adapter into the base's files
(255 s), imported both the base and the merged model into Ollama through llama.cpp (879 s and 574 s) and then stopped
with "the ira-care-finetune-code dataset is not attached": it looked for the code as a tarball and Kaggle serves a
dataset's tar.gz unpacked. About 29 minutes of GPU were spent and no set was scored. The kernel now takes either layout
(D-132), and it still pinned run 2's checksum until 6 December, so it could not have evaluated run 10 at all.

## The two jobs the owner authorised (6 December 2026)

Both evaluate run 10 only, through `scripts/training/run_kaggle.py`, which now takes the candidate from
`docs/ai/conversation/CANDIDATE.json` and stops if the manifest disagrees with the card, the dataset or the frozen sets.

| Order | Job | What it measures | Estimate | Basis |
| --- | --- | --- | --- | --- |
| 1 | `conversation_holdouts` | run 10 and the base on **every** frozen set (20 sets, 1,099 turns, both arms), transformers 4-bit, two T4s; the complete regression evaluation | about 8,500 s (2 h 25 min) | run 8's all-sets run: 7,761 s for 999 turns on 18 sets |
| 2 | `conversation_served` | run 10 merged and quantised as the base is, served by Ollama, on every frozen set in both arms, plus the library model on the 162-turn set; the deployment format | about 3 to 4 h: 30 min to merge and import, then about 2,360 turns at the GPU profile's Ollama speed | the 1 December log (merge and imports); `gpu_eval.json`, 1,682 s for the 162-turn set across its variants |

Estimated together at about 6 hours against a weekly allowance of 30; measured, 8,495 s and 3,626 s (3 h 22 min), the served job faster than the estimate because Ollama answered in about 0.3 s a turn on the T4. The hold-out job runs
first because its result is needed whatever the served run finds; the served job is pushed only after the hold-out job
has been read back. A refused push is recorded here as a push, with Kaggle's words, and nothing is retried the same
day. If either job is refused for quota, that is the result recorded, and the register keeps F2.i as it stands.

Rules of the ledger as before: every push counts, including a failed or cancelled one; runtimes are the kernel's own
reported seconds; results are reported as measured, with the evidence file that holds them.
