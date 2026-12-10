# A real, permanent address for the care server, at the lowest cost

The release apps talk to one server, fixed when they are built (`IRA_CARE_API_BASE_URL`, https only).
Until the owner decides to spend money the budget is **£0**. This page says what the server needs, the
options from cheapest up, and what is still unknown. It builds on `docs/ops/HOSTING_PROPOSAL.md`
(measured load test, tiers) and its cost script `scripts/hosting_cost.py`.

## Prices: not read

The build environment could not open any provider's price page on 25 November or on 9 December 2026
(Hetzner, Fly.io, DigitalOcean and AWS Lightsail did not resolve; Oracle's page refused the request).
**No price on this page was read from a provider.** Where a cost is given as £0 it is because the
option is a free allowance by its nature; every other cost is left for the owner to read on the day and
put into `docs/ops/hosting_prices.json`, from which `scripts/hosting_cost.py` works out the month.

## What the server needs, by what is switched on

| Set-up | Needs | Source |
|---|---|---|
| The care stack without a conversation model (`deploy/compose.nomodel.yml`): PostgreSQL, Redis, API, worker, dashboard, Caddy for HTTPS, backups. Check-ins use their set questions; safety does not depend on the model. | The measured run used 4 CPUs and 15 GB shared with other builds; the API used most of **one** core at 118 requests a second. A pilot of a few people should fit in 2 cores and 4 GB, **not yet measured**. 25 GB disk or more. | `HOSTING_PROPOSAL.md` |
| Plus IRA's own voice (Kokoro, on the CPU) | About 330 MB for the voice files, plus memory while speaking | D-141 |
| Plus the conversation model (Ollama, `gemma4:e4b`) | About 7 GB more memory when loaded; 4 vCPU / 16 GB is the tested shape | `docs/DEPLOY.md` |

## Options, cheapest first

| Option | Cost | Fits | Watch out for |
|---|---|---|---|
| **A. Oracle Cloud "Always Free" Arm VM, UK South (London)** | **£0** while within the free allowance (a card is still needed to open the account) | The stack without the model, and probably the voice. whether it fits depends on the cores and memory Oracle's free allowance gives today: **read them on Oracle's page**, which refused this build, before choosing | Our images have only been built for x86 (`linux/amd64`); an Arm build of the API image is **untested**. Free Arm capacity in a region is often unavailable at the moment of asking; retrying later usually works. Oracle can reclaim idle free VMs; the care server is never idle. |
| **B. The cheapest small VM from a provider with a UK or EU region** (Hetzner, DigitalOcean London, AWS Lightsail London and similar), 2 vCPU / 4 GB | Monthly, read on the day | The stack without the model, and the voice | x86, so our images run unchanged. An EU region is lawful for UK personal data (adequacy), but `docs/compliance/DPIA.md` section 6 says UK; choosing EU means updating the DPIA. |
| **C. The pilot tier in `HOSTING_PROPOSAL.md`**: one UK VM, 4 vCPU / 16 GB, 100 GB disk, off-site backups | Monthly, read on the day | Everything, the model included | The configuration every drill passed on. |

Also needed whichever is chosen:

- **A domain name** (yearly fee, read on the day) for the https address. Caddy fetches the certificate
  itself, free (Let's Encrypt).
- **Off-site backups** to a bucket in the same region (`deploy/offsite.sh`); small at pilot size.
- **Texts and calls** to carers, if switched on, are paid per message to the provider chosen; off by
  default.

## Recommendation

Start with **A** at £0 for internal and closed testing: it is the only option that costs nothing.
Before that, the Arm build of the images must be made and checked (a build-only task for the next
development round, no owner step). If Arm capacity is not available, or the Arm build fails, **B** is the
cheapest paid route and needs no code change. Move to **C** when the conversation model is wanted or
the pilot grows past a handful of people.

Whatever is chosen, the owner then sets the address once, as the repository variable
`IRA_CARE_API_BASE_URL` (`PLAY_RELEASE.md`, section 2), and runs the release workflow again.
