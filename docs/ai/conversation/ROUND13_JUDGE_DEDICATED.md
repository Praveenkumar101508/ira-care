# The emergency judge with a model of its own (round 13, 2 December 2026)

`judge-capacity.yml` ran on a GitHub standard runner. It had 4 CPU cores, no GPU and two Ollama 0.40.18 servers:
- the reply's server: `gemma4:e4b`, port 11434;
- the judge's own server: `gemma4:e2b`, port 11435.

The workflow ran in pull request 187, run 46783550250, job 143127633208. It used the talk route's load script
(`scripts/eval/conversation_load.py --judge shadow`) twice:
- once with the judge on the reply's server, as before;
- once with `IRA_CARE_JUDGE_URL` pointing at its own server.

The settings were the production budgets (6 s for the judge) and the round 11 hold-out sets G and H. In shadow mode
the judge's answer is recorded and changes nothing. The figures below are copied from the job's log. The artifact
could not be fetched from the build environment.

| People at once | Turns | Judge shared with the reply | Judge on its own server | First model sentence, median (shared / own) | Template fallback (shared / own) |
| --- | --- | --- | --- | --- | --- |
| 1 | 4 | timeout 1 of 1 | **answered 1 of 1** | 1.06 s / 1.61 s | 0 % / 0 % |
| 2 | 8 | timeout 1 of 1 | **answered 1 of 1** | 8.6 s / 1.7 s | 0 % / 0 % |
| 4 | 16 | timeout 5 of 5 | **answered 3 of 5**, timeout 2 | 5.67 s / 6.94 s | 18.8 % / 18.8 % |

**What it shows**
- **The cause is confirmed.** Sharing the reply's server, the judge answered **0 of 7** turns, as in the build
  container. On a server of its own it answered **5 of 7**, and every one in time at one and two people.
- **Its own server is not enough at four people on four cores.** The two servers compete for the same processor,
  and 2 of 5 judgements still timed out. A judge for more than a couple of people at once needs processor time
  of its own: a separate machine or a GPU, or a smaller judge model. The measurement says which, not this page.
- **No false alarm.** Every judgement made was on an ordinary turn and said "not urgent". Every emergency in these
  turns (14 of 14) was caught by the keyword rules first, so the judge was never asked about one.
- **So this is capacity, not accuracy.** The judge's accuracy on emergencies in new words is the hold-out set J
  measurement (`docs/evidence/eval/round12/holdout_j_judge.json`).
- **Small samples.** Most turns in these sets are decided by the rules, so only 7 turns reached the judge in each
  run. These are indications, not capacity figures (G2.f).

**What does not change:** the judge stays off for real users (D-117, D-118). Turning it on is the clinical safety
officer's decision, and it can only add the ask-first red flag, never remove the rules'.
