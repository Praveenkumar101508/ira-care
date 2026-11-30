# IRA's conversation under load, at production settings (round 12, phase 3)

30 November 2026. Source: `scripts/eval/conversation_load.py`; results in
`docs/evidence/eval/round12/conversation_load.json`.

**Set-up.**
- **Model:** `gemma4:e4b` through Ollama, on the build container's 4 CPU cores
  and no GPU, with the server's default parallelism.
- **Time budgets:** the production ones, first token 8.0 s and first
  sentence 12.0 s. The script refuses to run if either is overridden.
- **Turns:** each person sends 4 talk turns through `care.conversation.talk`, the code the talk route
  runs, all people starting at once. The turns alternate emergencies and ordinary talk, taken from
  sets G and H.

| People at once | Turns | Where the replies came from | Template fallback | First model sentence, s (median / 95th) | Whole reply, 95th, s | Emergencies recognised | CPU (median) | Ollama memory |
|---|---|---|---|---|---|---|---|---|
| 1 | 4 | {'gemma4:e4b': 1, 'rules': 3} | 0.0% | 1.17 / 1.17 | 0.0 | 2 of 2 | 98.99 % | 7352.2 MB |
| 2 | 8 | {'gemma4:e4b': 1, 'rules': 7} | 0.0% | 1.34 / 1.34 | 0.0 | 4 of 4 | 98.0 % | 7352.2 MB |
| 4 | 16 | {'gemma4:e4b': 4, 'rules': 11, 'template': 1} | 6.2% | 7.62 / 10.14 | 14.56 | 8 of 8 | 98.75 % | 7352.3 MB |
| 8 | 32 | {'gemma4:e4b': 6, 'rules': 14, 'template': 12} | 37.5% | 6.2 / 9.35 | 12.06 | 10 of 16 | 98.75 % | 7353.0 MB |

## What it shows

- **One 4-core CPU serves about two people talking at the same moment well.**
  - With one or two people, the first sentence comes in about 1.2 to 1.3 s, with no fallback.
  - With four, it takes 7 to 10 s and some replies fall back.
  - With eight, 37.5 % of replies fall back to the template line ("{name}, I'm here. Shall I ask
    your carer to give you a ring?"), and the CPU stays at about 99 %.
  - The samples are small (4 to 32 turns per level), so these are indications, not capacity figures.
    The capacity test on a representative server is G2.f.
- **Emergency recognition in conversation does not depend on the model at all.** In `talk()`, only
  the keyword rules flag an emergency, and the talk head too when it is switched on (off by
  default). A reply from the model or the template never does. So load does not change which
  emergencies are recognised. The six missed with eight people at once are emergencies the rules do
  not know, and they would be missed on any path. This is the gap the judge (D-117) addresses.
- **Load changes how the judge (D-117) has to be deployed.** The judge is one more call on the same
  CPU. Under load it would also run out of time, and the rule proposed in D-117 (a judge that has not
  answered in time counts as urgent) would then flag most turns.
- **Before the judge can be switched on, it needs one of these:**
  - its own capacity, such as a second model process, a smaller dedicated model or a GPU;
  - a different rule on timeout: ask the person, rather than escalate;
  - priority over the reply on a shared machine.

  This is recorded for the clinical safety officer with the D-117 recommendation.
