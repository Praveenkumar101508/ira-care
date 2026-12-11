# Roadmap inputs after the Ripcord Designs meeting (10 December 2026)

Prepared 11 December 2026 as inputs to the business plan, the 36-month financial model and the Innovator Founder
endorsement case. It reconciles the repository's hardware work with the strategy the founders took away from that
meeting. **Nothing here is a quotation, an offer, a contract or a commitment by Ripcord Designs or anyone else.** The
agent that wrote this was not at the meeting: the meeting facts below are the founders' account, given in the
engineering brief of 11 December 2026, and should be checked by the founders against their own notes before any figure
is quoted onward. No supplier has been contacted by this work; `docs/hardware/RIPCORD_BRIEF.md` and
`docs/hardware/SUPPLIER_ENQUIRY_DRAFTS.md` are drafts, **not sent**.

## 1. What was said at the meeting, as the founders report it

| Item | As reported | Status of the figure |
| --- | --- | --- |
| Prototype electronics and software for a custom wearable | about £100,000 to £150,000 | Ripcord's **indicative estimate at the meeting**, not a quotation; no scope document exists |
| Compliance testing (radio, safety, EMC and similar) | about £20,000 | Indicative estimate at the meeting; depends on the final radio design, markets and the regulatory route; not a quotation |
| Mechanical design, enclosure, waterproofing, tooling and manufacturing | additional, not priced at the meeting | **Unpriced**; do not put a number in a plan without a quote |
| Phased programme with a first feasibility study | discussed | See `docs/hardware/EVT_DVT_PVT_ROADMAP.md` (feasibility study months 0 to 1); no study commissioned |

The repository's own hardware cost model (`docs/hardware/BLUEPRINT.md`, `docs/endorsement/BUDGET_INPUTS.md`) was written
before the meeting and is the founders' estimate, not Ripcord's. The two must not be blended into one figure: show the
design-house estimate and the repository estimate side by side with their sources.

## 2. The four phases

| Phase | What | Money | Gate to the next phase |
| --- | --- | --- | --- |
| **1. Existing smartwatch proof of concept** | The software running on a commercial Wear OS watch the founders already have (Galaxy Watch4 class), with debug builds. Android phone first: `docs/device/ANDROID_PHONE_FIRST_TEST_GUIDE.md` (22 tests), `GALAXY_WATCH4_TEST_GUIDE.md`, endurance tests A, B, C (`docs/ops/ENDURANCE_TESTS.md`) | None beyond what the founders already hold | Founders complete the guide and record the evidence; blockers are named |
| **2. Commercial wearable qualification, regulated boundaries, supervised pilot preparation** | Choose and qualify a commercial watch; settle the regulatory position; prepare a supervised pilot with a care organisation | Watch purchases and supplier samples (not authorised; founders' decision); adviser fees; hosting and SMS accounts | Adviser's written view; CSO review; DPO sign-off; a watch that passes the matrix's open cells with the supplier's written answers |
| **3. Commercial deployment after validation** | Software service on qualified commercial wearables for care organisations | Hosting, support, insurance, certification as advised | A completed supervised pilot with the stopping rules respected; evidence reviewed |
| **4. Custom wearable** | The design house's route: microcontroller watch, own enclosure, own certification | Investment (the figures in section 1, plus the unpriced items) | Investment secured; software already deployed commercially, so hardware serves a proven service |

Phases 1 to 3 need no custom hardware. Phase 4 is subject to investment and is **not** a precondition for anything
else.

## 3. What happens to the existing hardware, firmware and OS work

**Preserved, paused, not deleted.** The directories and documents stay in the repository and keep their tests running
in CI so the work stays usable when funding arrives: `hardware/` (bench prototype firmware, board notes), `os/` (AOSP
device configuration), the MCU route documents (`docs/hardware/MCU_ROUTE.md`, `BLUEPRINT.md`,
`EVT_DVT_PVT_ROADMAP.md`, `RIPCORD_BRIEF.md`), the sensor and boot-animation work. **No new custom-hardware or OS
development is started** by this programme; the requirement rows for them are categorised "deferred" (not "blocked on
an agent") in `docs/progress/REQUIREMENTS_RECONCILIATION_2026-12-11.md`.

Two reasons this is consistent with the earlier decisions: the MCU route (D-145) was already framed as "ask the design
house for a phased quote" rather than "build it ourselves", and the custom OS and key work (AVB, OTA, platform keys)
is only needed for a distributed OS image that does not exist (`docs/security/SIGNING_READINESS.md`).

## 4. Inputs for the business plan and financial model

| Input | Use | Caution |
| --- | --- | --- |
| Phases 1 to 4 and their gates | The plan's milestone structure; each gate is an evidence event, not a date | Dates depend on founder actions in `docs/launch/FOUNDER_HANDOVER.md` |
| The £100,000 to £150,000 and £20,000 estimates | A high and low case for the "custom wearable" line, **only in Phase 4** | Mark as "indicative, from a meeting, unquoted"; state that mechanical, tooling and manufacturing are additional and unpriced |
| Phase 1 and 2 costs | Mostly founders' time, adviser fees, hosting, SMS, a few watches | `docs/ops/HOSTING_PROPOSAL.md` and `hosting_prices.json` carry hosting numbers; adviser fees and watch prices are unquoted |
| Commercial-watch software route | The Phase 3 revenue case can start without hardware capital | Needs a watch that passes the open cells in `WEARABLE_COMPATIBILITY_MATRIX.md`; none is yet qualified |
| Regulatory cost | MHRA registration (GMDN category fee) **only if** the adviser decides it is a device | Not a cost on the non-medical track |

## 5. Inputs for the Innovator Founder endorsement case

What can be evidenced today, and what cannot (see `docs/endorsement/EVIDENCE_INDEX.md` and `TRL_ROADMAP.md`):

| Evidence | State |
| --- | --- |
| Working server, dashboard, family app, watch app with a test suite | Yes, verified in CI |
| Fall model, language safety layers, measured and documented limits | Yes, with stated limits (simulated falls; typed sets) |
| Physical-device proof on a real watch | **Owner-reported only** (3 observations); the guides are written and not yet run |
| A supervised pilot or any care-organisation use | No |
| Custom hardware | A bench prototype design and a design-house brief; nothing built by the design house |

The honest endorsement narrative is "a complete, tested software service seeking its first physical-device and pilot
evidence on commercial wearables, with a costed route to its own hardware once validated", not "a hardware company".

## 6. What this document deliberately does not do

* Quote or imply any Ripcord commitment, availability, price or timetable beyond the meeting estimates in section 1.
* Start, resume or cancel any custom hardware, firmware or OS work.
* Contact any supplier, buy anything or create any account.
* Declare any watch qualified.
