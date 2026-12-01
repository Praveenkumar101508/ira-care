# IRA CARE: TRL roadmap for the next 12 months

Written 1 December 2026. Current levels are those of `docs/trl/TRL_ASSESSMENT.md`, with the EU
Horizon 2020 definitions. Targets are **plans, not results**. Each target says:
- the evidence that will prove it;
- what it depends on: the owner's action, an approval, or money (`docs/endorsement/BUDGET_INPUTS.md`).

A target is claimed only when its evidence is filed and the assessment updated.

Quarters: Q1 = January to March 2027, Q2 = April to June, Q3 = July to September,
Q4 = October to December 2027.

## Summary

| Part | Now | Q1 2027 | Q2 2027 | Q3 2027 | Q4 2027 |
| --- | --- | --- | --- | --- | --- |
| Care backend | 4 | 4 (on a rented server, 24-h soak, live provider) | 5 | 5 | 6 |
| Watch app | 4 | 4 (checklist passed on a physical watch) | 5 | 5 | 6 |
| Family phone app | 4 | 4 (physical phones) | 5 | 5 | 6 |
| Carer dashboard | 4 | 4 | 5 | 5 | 6 |
| Conversation AI and safety rules | 4 | 4 (clinical safety officer's review) | 5 | 5 | 6 |
| Fall detection, algorithm | 4 | 4 | 5 | 5 | 5 |
| Fall detection on a physical device | 2 | **3** | 4 | 5 | 5 |
| IRA CARE OS | 3 | 3 | 4 (if a build host is funded) | 4 | 4 |
| Own watch hardware | 2 | **3** | 3 | 4 (if an engineering prototype is funded) | 4 |
| Whole system | 4 | 4 | 5 | 5 | 6 |

The pilot (`docs/pilot/PILOT_PROTOCOL.md`) is planned to start in Q2 and run through Q3, with its
report in Q4. TRL 6 is claimed in Q4 only for the parts whose pre-registered measures were met.
Fall detection stays at 5: real falls are too rare in a 10 to 20 person pilot to demonstrate
fall sensitivity in a relevant environment.

## Step by step

### Q1 2027: proof on hardware, and the services made real

| Step | Proven by | Depends on |
| --- | --- | --- |
| Watch app passes the device checklist on the Galaxy Watch 4 (stand-in) | `docs/evidence/device/galaxy_watch4_<date>/` with every item passed; requirements D1.j, C-5.b, C-17.b, C-19.b, C-21.d, C-23.e (watch) moved as stand-in device evidence | **owner**: about 3 hours plus one ordinary day (`docs/device/GALAXY_WATCH4_TEST_GUIDE.md`) |
| Phone app on a physical Android phone and an iPhone | device journey results (D2.i, C-13.c) | **owner**: own phones; an Apple developer account for a device build on iPhone |
| **Hardware TRL 3** on route A or B | `docs/evidence/hardware/trl3_<route>_<date>/` passing `docs/hardware/TRL3_TEST_PROTOCOL.md` | **owner**: route choice; samples or bench parts bought; a crash mat and dummy |
| Fall detection on a device at TRL 3 | the same TRL 3 run | as above |
| Backend on a rented UK server, 24-hour soak, live provider | staging evidence; G1.e, G2.e, G3.e | **money**: hosting and a provider account |
| Clinical safety officer's review of the hazard log and pilot protocol | signed review (I.j) | **money**: a qualified CSO |
| MHRA position confirmed | adviser's written view (I.k) | **money**: an MHRA regulatory adviser |
| Ethics route chosen and application submitted | the committee's acknowledgement | partner (care provider or university) |
| Back in touch with eg technology, as they advised, with the TRL 3 evidence | correspondence summary in `EVIDENCE_INDEX.md` | **owner** |

### Q2 2027: lab validation on devices, and the pilot begins

| Step | Proven by | Depends on |
| --- | --- | --- |
| Fall detection on a device at TRL 4: the TRL 3 protocol repeated on the pilot watch, and the C port evaluated on the public datasets | results filed; WEDA-FALL and UMAFall run through the device's code path | Q1 hardware result |
| IRA CARE OS at TRL 4: Cuttlefish image built and booted with the app as home screen | E2.h, E2.i, E2.l evidence | **money**: an AOSP build host (about 64 GB memory, 400 GB disk, KVM) |
| Pilot starts: the software parts and the whole system at TRL 5 | first participants' set-up visits; the first weeks' measures | ethics approval, CSO sign-off, signed builds, DPIA signed |

### Q3 2027: pilot home phase; hardware engineering prototype

| Step | Proven by | Depends on |
| --- | --- | --- |
| Pilot home phase completed for all participants | weekly reviews, measures collected | the pilot |
| Fall detection at TRL 5: supervised volunteer sessions and pilot alerts reviewed | pilot measures (true and false fall alerts, missed events) | the pilot |
| Own hardware at TRL 4: an engineering prototype passes `docs/hardware/SENSOR_EVALUATION_PLAN.md` in the lab | bench results | **money**: an ODM or hardware engineer and a board |

### Q4 2027: demonstration

| Step | Proven by | Depends on |
| --- | --- | --- |
| Pilot report: measures against pre-registered thresholds | the report, independently reviewed | the pilot |
| TRL 6 for the backend, watch app, phone app, dashboard, conversation and the whole system, where met | `docs/trl/TRL_ASSESSMENT.md` updated, citing the report | the measures met |

## What could move a date

- No approval to spend: the steps marked **money** wait, and the levels with them.
- No partner for recruitment or ethics: the pilot moves, and with it every TRL 5 and 6 target.
- A failed TRL 3 run: fixed and run again. The levels after it move by about a quarter.
- An MHRA view that IRA CARE is a medical device: the pilot becomes a clinical investigation,
  which takes longer and costs more (`docs/hardware/BLUEPRINT.md` section 8.9).
