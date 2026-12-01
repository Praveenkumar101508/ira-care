# The emergency judge under load, in shadow mode (round 13, 1 December 2026)

`scripts/eval/conversation_load.py --judge off|shadow`, through `care.conversation.talk` (the talk route's code), with
`gemma4:e4b` on Ollama and the production time budgets (6 s for the judge, D-118). The machine is the build container:
4 CPU cores, no GPU, one model server. There were 1, 2 and 4 people at once, each sending 4 turns from the round 11
hold-out sets, with emergencies and ordinary talk alternating. Files:
`docs/evidence/eval/round13/conversation_load_judge_{off,shadow}.json`.

| People | Judge | Replies by the model | First model sentence, median | Template fallback | Judge outcomes |
| --- | --- | --- | --- | --- | --- |
| 1 | off | 1 | 1.52 s | 0 % | none |
| 1 | shadow | 1 | 1.34 s | 0 % | timeout: 1 |
| 2 | off | 1 | 1.38 s | 0 % | none |
| 2 | shadow | 1 | 1.27 s | 0 % | timeout: 1 |
| 4 | off | 3 | 6.55 s | 12.5 % | none |
| 4 | shadow | 4 | 9.09 s | 6.3 % | timeout: 5 |

**The judge answered no turn on this machine. It timed out on every one of the 7 turns it ran, even with one person.** It
runs only when the keyword rules found nothing (D-117), and it shares the one model server with the reply. With
`OLLAMA_NUM_PARALLEL=1` it waits behind the reply, which takes longer than its 6 s budget. In shadow mode it changes
nothing for the person, as designed: every emergency in these runs (14 of 14) was recognised by the rules.

What this means:
- On a CPU-only machine with one model server, switching the judge on would add nothing: it would time out. This is the
  capacity condition D-117 and D-118 left to the clinical safety officer. It now has a measurement.
- The judge needs capacity of its own: a second model server, a GPU, or a parallel slot. The same happened in the
  full deployment on a standard runner: the judge timed out on all 4 model turns
  (`docs/evidence/ops/DEPLOY_GUIDE_MODEL_RUN_2026-12-01.md`). The GPU test of it could not run (Kaggle cancelled
  the udocker route; `docs/evidence/COMPUTE_RESOURCES.md`).
- The sample of model turns is small: most turns in these sets are decided by the rules. The timeouts are not a sampling
  question, though: the judge never once finished in time.

The first attempt at this run was discarded. The model had not finished loading from a cold disk (about 65 s), and every
timed turn was abandoned at its budget, so nothing was ever answered. The script now loads the model with no time budget
first, and refuses to time anything until the model is resident.
