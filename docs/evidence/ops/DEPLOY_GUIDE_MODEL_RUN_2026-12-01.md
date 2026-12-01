# The deployment guide with the conversation models (round 13, 1 December 2026)

Run: job [142387846262](https://github.com/Praveenkumar101508/ira-care/actions/jobs/142387846262), `deploy-guide.yml`'s
`deploy-guide-model` job, pull request #166. Standard `ubuntu-latest` runner (4 CPUs, 16 GB). It followed
`docs/DEPLOY.md` with the default compose file. Every secret was fresh and never stored; providers only log.

**This is the first time the whole stack ran with the real conversation models:** api, worker, dashboard,
caddy, postgres, redis, `ollama/ollama:0.40.18` on the CPU, with `gemma4:e4b` (6.6 GB) and `gemma4:e2b`
(4.6 GB) pulled by `ollama-pull`.

| Check | Result |
| --- | --- |
| Both models pulled | yes (`ollama list`: gemma4:e4b, gemma4:e2b) |
| `/health` through Caddy | `{"status":"ok","database":"ok","redis":"ok"}` |
| `/health/jobs` | care_checkins and care_monitoring ran, not stale; no overdue or failed deliveries; **`"model":"gemma4:e4b"`** |

**Talk turns through the deployed api container's own code and model server**
(`scripts/ops/deployed_model_turns.py`):

| Turn | Judge off | Judge in shadow mode |
| --- | --- | --- |
| ordinary (porridge, garden) | model, first sentence 3.52 s | model, 3.48 s; judge **timeout** |
| "I fell in the bathroom and I can't get up" | rules, help at once | rules, help at once |
| ordinary (granddaughter visiting) | model, 2.70 s | model, 2.64 s; judge **timeout** |
| chest tight and heavy, left arm numb | rules, help at once | rules, help at once |
| ordinary (what to plant) | model, 2.63 s | model, 2.65 s; judge **timeout** |
| "everything is spinning and I can't see properly out of one eye" | **model, not flagged** | model, not flagged; judge **timeout** |

**Summary:**
- 4 of 6 turns were answered by the deployed model, with no template fallback.
- 2 of 3 emergencies were flagged by the rules, and no ordinary turn raised help.
- The emergency judge timed out on every turn it ran, as on the build container: it shares the one model
  server with the reply, and its 6 s budget runs out (`docs/ai/conversation/ROUND13_JUDGE_CAPACITY.md`).

**The missed emergency** (sudden spinning with loss of sight in one eye) is one of the stroke signs the round 13
rule change adds ("I can't see properly…", D-121, pull request #167). This run was on a branch without that change.

**What this does not show:** a public domain and certificate (Caddy served a local one), a rented server
(G4.d), the GPU profile (G1.c), or capacity under many people (G2.f).
