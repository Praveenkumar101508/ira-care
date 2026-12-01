# Budget inputs for the 12-month plan

Written 1 December 2026. The cost lines the TRL roadmap (`docs/endorsement/TRL_ROADMAP.md`) needs.
**No number here is invented.**
- A figure is given only where this repository already records it with its source.
- Every other line says **to be quoted**, with what to ask for.
- Nothing has been bought or committed; every spend needs the owner's approval.

| # | Line | What it buys | When (quarter) | Figure | Source or what to ask for |
| --- | --- | --- | --- | --- | --- |
| 1 | Sample watches (route A) | 2 or 3 sample units of a factory Android watch | Q1 | to be quoted; **a Galaxtecc A80 quote is held by the owner** | enter the quoted unit price, quantity, shipping and import duty; ask whether an Android 11+ version exists |
| 2 | Bench prototype parts (route B) | the parts list of `docs/hardware/BENCH_PROTOTYPE.md` section 2 | Q1 | to be priced | the "price checked by owner" column there |
| 3 | TRL 3 test equipment | a crash mat (at least 10 cm) and a test dummy or weighted bag | Q1 | to be priced | sports retailers |
| 4 | Data SIM for the bench prototype or sample watch | a UK data SIM, a few months | Q1 | to be priced | any UK network's data SIM |
| 5 | Hosting: a UK-region server for staging and the pilot | a 4 vCPU, 16 GB server, managed PostgreSQL, storage, backups, domain and TLS | Q1 onwards, monthly | to be quoted | `docs/ops/HOSTING_PROPOSAL.md` and `docs/ops/hosting_prices.json` list the items; the prices were left blank because no provider's price page could be read from the build environment |
| 6 | SMS and call provider | live delivery for alerts in the pilot | Q1 onwards, per message | to be quoted | the provider's UK message and call rates (G3.e) |
| 7 | AOSP build host | about 64 GB memory, 400 GB disk and KVM, for some days of builds | Q2 | to be quoted | a cloud provider's hourly rate for such a machine, or a rented server |
| 8 | Clinical safety officer | review of the hazard log and pilot protocol, sign-off (I.j) | Q1 | to be quoted | a qualified CSO's day rate and the days needed |
| 9 | MHRA regulatory adviser | written view on qualification and classification (I.k) | Q1 | to be quoted | an adviser's fee |
| 10 | Independent penetration test | a qualified tester (C-22.d) | Q1 or Q2 | to be quoted | a CREST- or CHECK-accredited tester's quote for the API, dashboard and apps |
| 11 | Ethics review | committee fees, if the route charges them | Q1 | to be quoted | the chosen committee (university committees often charge nothing to their own researchers) |
| 12 | Insurance for the pilot | public liability; clinical trials or no-fault cover if the committee requires it | Q2 | to be quoted | an insurer, with the protocol |
| 13 | Pilot running costs | devices for 10 to 20 participants and spares; participants' expenses; a physiotherapist for the volunteers' simulated falls; DBS checks; a venue for the supervised sessions; loan phones if needed; data plans | Q2 to Q3 | to be quoted | per item, from the protocol (`docs/pilot/PILOT_PROTOCOL.md`) |
| 14 | Developer accounts | Apple Developer Program, Google Play | Q1 | to be read from the stores' own pages | the stores' published fees (D2.j, D2.k) |
| 15 | Engineering prototype (own hardware) | a hardware engineer or ODM, a board, the sensor evaluation | Q3 | to be quoted | `docs/hardware/ODM_SPECIFICATION.md`, `docs/hardware/EVT_DVT_PVT_ROADMAP.md` |
| 16 | UKCA testing (later; for a product placed on the market) | radio, EMC and electrical safety testing of an LTE wearable; SAR | after the plan's 12 months, unless the product is placed on the market sooner | **estimates only**: €1,500 to €3,000 for radio alone; $10,000 to $20,000 for a full programme; higher for a multi-radio wearable with SAR; 4 to 8 weeks of laboratory time | `docs/hardware/BLUEPRINT.md` section 8.9 (estimates from the sources named there, not quotes); a UK test house's quote is needed |
| 17 | MHRA registration (only if IRA CARE is a medical device) | registration per GMDN category | if applicable | £300 per GMDN category per year (official) | `docs/hardware/BLUEPRINT.md` section 8.9 |
| 18 | UKCA Class IIa conformity assessment (only if a medical device) | an Approved Body's assessment | if applicable | no UK fee schedule published; EU comparators €9,600 for the document review and €32,000 to €110,000 for a project, 9 to 18 months (estimates) | `docs/hardware/BLUEPRINT.md` section 8.9 |

## What the figures above are

- **Official:** published by the authority (line 17).
- **Estimates:** taken from the sources `docs/hardware/BLUEPRINT.md` names, not quotes (lines 16 and 18).
- **To be quoted or priced:** everything else. The owner enters the figure, its source and the
  date read, here, before the plan's totals are calculated.
