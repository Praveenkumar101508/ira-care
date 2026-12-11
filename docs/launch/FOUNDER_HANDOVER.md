# Founder handover (11 December 2026)

The one list of what only the founders can do, grouped by what each item costs. It supersedes the fragmented task
lists; `OWNER_TODO.md` stays for its history and its detailed steps, and nothing on it is lost (section G maps it).
**No engineering work is on this page.** Everything an agent could do without a founder, a device, spend or an
approval has been done or is recorded as a limitation in `docs/progress/CLOSURE_REPORT_2026-12-11.md`.

Rules while doing any of this: never paste a password, token, key or key file anywhere (not in chat, not in an issue,
not in this repository); report results exactly as they happened, failures included; fictional care records and
consenting founder testers only; never a real fall, never a dropped watch.

## A. Zero cost, can start today

| # | Do | Send back | Unblocks |
| --- | --- | --- | --- |
| A1 | Run `docs/device/ANDROID_PHONE_FIRST_TEST_GUIDE.md` tests 1 to 22 on your own Galaxy Watch from an Android phone (debug build from the CI artefact; no Mac, no release key). Start with test 1 (model and Wear OS version: confirms or corrects "SM-R870") | the evidence files the guide names, under `docs/evidence/device/` | D1.j, C-5.b, C-17.b, C-19.b, C-21.d, C-23.e (TalkBack), F4.g (synthetic falls only), F7.k, J.f, K.h |
| A2 | Endurance test **A** (24 hours on the wrist, local; `docs/ops/ENDURANCE_TESTS.md`) and test **B** (a connected session of up to 5 hours with the test-server workflow) | the diagnostics report and `scripts/device/endurance_check.py` output | D20; G2.e stays open (test C needs hosting) |
| A3 | Read and decide the three-band proposal (`docs/ai/review/THREE_BAND_EMERGENCY_RESEARCH_PROPOSAL.md`): build-and-measure, or leave as shipped. Nothing runs for real users either way | a line in the decision table | I.j input |
| A4 | Check this page's account of the Ripcord meeting (`docs/endorsement/RIPCORD_ROADMAP_INPUTS.md` section 1) against your notes; correct any figure | an edit | business plan, endorsement |
| A5 | Decide whether the dataset permission requests (KFall, FallAllD, SisFall; drafted in `docs/legal/`) are sent, and send them from your own address | the replies, filed in `docs/legal/` | F1.c, F1.d, F1.e, F1.f |
| A6 | Choose the hosting provider and region from `docs/ops/HOSTING_PROPOSAL.md` (deciding costs nothing; renting is C/E) | a line in the proposal | G4.b |

## B. Needs your consent or an account, small or no cost

| # | Do | Guard rails already in place | Unblocks |
| --- | --- | --- | --- |
| B1 | Open an SMS provider trial account and run the **notification trial** on your own phones: `docs/ops/NOTIFICATION_TRIAL.md` (dry run first; then the workflow with the variable, the environment, the phrase and your own numbers) | off by default; approved numbers only; max 5 messages; never a call; never 999/112/911; three separate records | G3.e (partly; a live pilot provider is still C) |
| B2 | Download the Samsung Health Sensor SDK **yourself** (accepting its terms is your decision), create a **private** repository, and run the restricted build (`docs/security/SAMSUNG_SDK_STATUS.md` steps 1 to 6). Test on your watch in developer mode | the template refuses a public repository and keeps artefacts 3 days; no SDK file ever enters this repository | blood oxygen on the watch as a wellness reading |
| B3 | Decide whether to make the **watch release key** now, on your own encrypted laptop (Windows or Linux is fine): `docs/security/SIGNING_READINESS.md`, `SIGNING_KEYS_STEP_BY_STEP.md` section 1 | the key never enters a cloud machine or this repository; only its fingerprint is recorded | D1b.c, Samsung certificate registration |
| B4 | Confirm the check-in frequency the product should promise (every 15 to 20 minutes while awake, or a few times a day): `INTENDED_PURPOSE.md` item 1 | | intended purpose, pilot protocol |

## C. Needs a specialist (your choice of adviser; their fee is yours)

Give each the entry page `docs/compliance/SPECIALIST_REVIEW_PACK.md`; it says what to read and which decisions are theirs.

| # | Who | Decides | Unblocks |
| --- | --- | --- | --- |
| C1 | Regulatory adviser | the non-medical track as written; the seven borderline features (heart-rate rule first); whether a pilot is a clinical investigation | I.i, I.k, D-148 lift or removal, D-142 |
| C2 | Clinical Safety Officer | hazard log H1 to H24; which emergency language layers run; the fall model in the alert path | I.j, I.c |
| C3 | Data protection officer | DPIA incl. speech recognition; lawful basis; retention | I.d, C-13.d |
| C4 | Independent security tester | penetration test; review of `docs/security/ASSURANCE_2026-12-11.md` | C-22.d |
| C5 | Care organisation | pilot protocol, ethics route, staff and resident research (`docs/evaluation/USABILITY_AUDIT_2026-12-11.md` section 4) | I.e, F8.d, F8.e, F3.e |

## D. Needs physical hardware you do not yet have

| # | What | Why not now |
| --- | --- | --- |
| D1 | A second commercial watch for comparison, chosen after the supplier replies to the enquiry drafts (`docs/hardware/SUPPLIER_ENQUIRY_DRAFTS.md`, **not sent**; send only if you choose to) | purchases are your decision; no watch is qualified yet (`WEARABLE_COMPATIBILITY_MATRIX.md`) |
| D2 | An iPhone and a Mac or paid cloud build, for the iOS family app on a device and VoiceOver | spend; the app stays simulator-tested |
| D3 | An ECG reference and consenting participants for heart-rate accuracy (F3.e) | ethics and a care organisation (C5) |

## E. Needs future funding

| # | What | Figure | Source |
| --- | --- | --- | --- |
| E1 | A rented server in a UK region, monitored, with backups rehearsed; then endurance test C and the capacity test | `docs/ops/hosting_prices.json` | G1.e, G2.e, G2.f, G4.d |
| E2 | Google Play and Apple developer accounts; store listings | account fees | D2.j, D2.k |
| E3 | A GPU host for the local model chain and the emergency judge | `docs/ai/conversation/ROUND13_JUDGE_GPU.md` | G1.c |
| E4 | Custom wearable (Phase 4): prototype electronics and software **about £100,000 to £150,000** and compliance testing **about £20,000**, as the design house estimated at the meeting of 10 December, **not quotations**; mechanical, enclosure, waterproofing, tooling and manufacturing additional and unpriced | `RIPCORD_ROADMAP_INPUTS.md` | H1–H4.h to j |
| E5 | Monitoring-centre contract | | G3.f |

## F. Deferred by your decision (preserved, not deleted)

Custom OS and custom hardware work (`os/`, `hardware/`, the MCU route, platform and verified-boot keys): paused after the
Ripcord alignment; its tests keep running in CI; nothing is started or removed. The learned heart-rate and blood
oxygen interpretation stays internal research. Run 10 of the conversation model is not promoted; no training starts
without your approval. Listed row by row in `docs/progress/REQUIREMENTS_RECONCILIATION_2026-12-11.md` (DEFERRED and
INVEST).

## G. Where the old list went

| `OWNER_TODO.md` section | Now |
| --- | --- |
| 1 Talk to IRA on the watch; 2 the help loop on the wrist; 3 I'm OK with no question; 4 the Save button on the round edge; 8 guided items; 9 IRA's voice | A1 (phone guide tests 8, 9, 12, 13, 16, 19) |
| 5 Accounts, secrets and payments | B1, B3, E1, E2 |
| 6 Wake-word battery | A1 test 21, A2 (the feature stays off by default) |
| 7 Samsung Health and SpO2 | B2 |
| 10 After the audit of 11 December | C1 to C3, B4 |
| Done | unchanged |
