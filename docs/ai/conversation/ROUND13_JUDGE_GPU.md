# Emergency judge capacity on a free GPU (round 13, 2 December 2026)

Measured on Kaggle's free GPU kernel (`scripts/training/kaggle_gpu_judge.py`, kernel `ira-care-gpu-judge`, version 4;
evidence `docs/evidence/training/gpu_judge.json` and `gpu_judge_load.json`). It asks the CPU question of
`ROUND13_JUDGE_DEDICATED.md` again on a GPU: same models (reply `gemma4:e4b`, judge `gemma4:e2b`), same load test
(`scripts/eval/conversation_load.py`), shadow mode, the production 6 s judge budget, 1, 2, 4 and 8 people at once.
Two Ollama 0.40.18 servers, both pinned to one Tesla T4 (15 GB). GPU use over the run: mean 22.3 %, peak 98 %,
at most 7,673 MB of memory.

The judge stays **off for real users** (D-118). This is **not** Docker Compose GPU acceptance (G1.c), **not** a
capacity test of a representative deployment (G2.f), and **not** evidence of the judge's accuracy.

## Judgements answered within the budget

| People at once | Shared server: answered / asked | Dedicated server: answered / asked |
| --- | --- | --- |
| 1 | 0 / 1 (1 timeout) | 0 / 1 (1 timeout) |
| 2 | 0 / 1 (1 timeout) | 0 / 1 (1 timeout) |
| 4 | 0 / 5 (5 timeouts) | 5 / 5 |
| 8 | 4 / 17 (8 timeouts, 5 shed) | 14 / 17 (3 shed) |
| **Total** | **4 / 24** | **19 / 24** |

## Replies

| People at once | Shared: template fallback, first sentence p50 / p95 | Dedicated: template fallback, first sentence p50 / p95 |
| --- | --- | --- |
| 1 | 25.0 %, no model sentence measured | 0 %, 0.24 s |
| 2 | 12.5 %, no model sentence measured | 0 %, 0.24 s |
| 4 | 31.2 %, no model sentence measured | 0 %, 1.28 / 1.35 s |
| 8 | 21.9 %, 8.56 / 10.92 s | 0 %, 3.74 / 4.68 s |

## What it shows, and what it does not

- With its own server on the same GPU, the judge answered 19 of 24 judgements in time and the replies never fell
  back to the template line. Sharing the reply model's server, it answered 4 of 24 and the replies fell back on
  12.5 % to 31.2 % of turns.
- The dedicated judge still timed out on the single judgement at 1 and at 2 people, and shed 3 of 17 at 8. The
  queue limits (1 running, 4 waiting) did their job: shed, never wait unbounded.
- In shadow mode the dedicated judge called **one ordinary turn urgent at 4 people and one at 8** (false alarms),
  and called 2 of the 16 emergency turns at 8 people urgent. The emergency turns were all caught first by the
  deterministic rules, as in every earlier run; the judge was never the only line.
- The numbers are a handful of judgements per level, one run. They show capacity, not reliability.

Runs that measured nothing, kept for the record: version 1 could not find the code dataset (Kaggle unpacks it);
version 2 could not import the backend (it was linked, not copied); version 3 ran both loads and then lost the
reports parsing two GPUs' samples. Each fix is in its own commit.
