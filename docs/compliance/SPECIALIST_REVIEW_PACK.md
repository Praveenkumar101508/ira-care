# IRA CARE: consolidated specialist review pack (11 December 2026)

One entry point for the people who must decide what engineering cannot: the regulatory adviser, the Clinical Safety
Officer (CSO), the data protection officer (DPO), an independent security tester, the care organisation, and the
founders. It replaces nothing; it says what to read, what changed since those documents were written, and **which
decision belongs to whom**.

**What this pack does not do.** It does not declare IRA CARE a medical device or not a medical device (the founders
chose the non-medical track, D-144, and that is a position awaiting the adviser, not a finding). It records no
sign-off, because none has been given. It makes no clinical-accuracy claim. Readiness is TRL 4.

## 1. The documents, and what to read first

| For | Read | Then |
| --- | --- | --- |
| Regulatory adviser | `INTENDED_PURPOSE.md`, `BORDERLINE_FEATURES.md` (7 features, options 1 to 4 each), `MHRA_ADVISER_QUESTIONS.md` (questions 1 to 10) | `CLAIMS_REGISTER.md`, `AI_REGULATION.md` |
| Clinical Safety Officer | `CLINICAL_SAFETY_CASE.md` (hazards H1 to H24), `docs/ai/review/REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md` | `docs/ai/review/THREE_BAND_EMERGENCY_RESEARCH_PROPOSAL.md`, `docs/ai/fall/MODEL_CARD_V3.md`, `PILOT_PROTOCOL.md` section 7 (stopping rules) |
| Data protection officer | `DPIA.md` (including section 8, speech recognition), `DTAC_ANSWERS.md` | `docs/ops/NOTIFICATION_TRIAL.md` (a real-SMS procedure for founders' own phones only) |
| Independent security tester | `docs/security/THREAT_MODEL.md`, `docs/security/REVIEW.md`, `docs/security/ASSURANCE_2026-12-11.md` | `docs/security/SIGNING_READINESS.md`, `docs/security/SAMSUNG_SDK_STATUS.md` |
| Care organisation | `PILOT_PROTOCOL.md`, `docs/evaluation/USABILITY_AUDIT_2026-12-11.md` | `docs/hardware/WEARABLE_COMPATIBILITY_MATRIX.md` (what the watch can and cannot do) |
| Founders | `docs/launch/FOUNDER_HANDOVER.md` | this table, section 3 |

## 2. What changed since the compliance documents were last written

| Change (date) | Effect on the documents | Where it is now recorded |
| --- | --- | --- |
| Heart-rate rule pilot lock (D-148, 11 Dec) hardened (D-149): a pilot starts locked unless a decision is named; a typo locks; the setting reaches the containers; the dashboard shows no range form; a locked save keeps a stored range | `INTENDED_PURPOSE.md` still lists the range rule among the three events; read it as "unless locked". `BORDERLINE_FEATURES.md` section 1, `PILOT_PROTOCOL.md` section 2 and `CLAIMS_REGISTER.md` now say so | D-149 |
| "All well" on the overview (found by the usability audit, 11 Dec) | H20 updated; overview cards say "Needs a look" or "Cannot confirm" when a watch is stale, monitoring is paused or messages are not getting out | `USABILITY_AUDIT_2026-12-11.md` |
| Bounded notification trial (D-150) | New and off by default; real SMS only to founder-approved numbers, three separate records (accepted, delivered, acknowledged). Not a pilot channel. Pilot precondition G3.e is unchanged | `docs/ops/NOTIFICATION_TRIAL.md` |
| Endurance tests split (D-151) | `GALAXY_WATCH4_TEST_GUIDE.md` D20 now points to three tests; none is claimed met | `docs/ops/ENDURANCE_TESTS.md` |
| Samsung Health Sensor SDK review (D-152) | Blood oxygen on the watch only exists in a restricted private build; the claims register keeps `spo2` "not claimed"; **no partner approval has been requested or given** | `docs/security/SAMSUNG_SDK_STATUS.md` |
| Three-band emergency language chain | Analysis only, not built, not enabled | `THREE_BAND_EMERGENCY_RESEARCH_PROPOSAL.md` |
| Two dependency advisories published after the 3 Dec audit (filelock raised to 4.5.0; orjson has no fix and is declared with a reachability argument) | H-log unchanged; security record updated | `docs/security/ASSURANCE_2026-12-11.md` |

Not changed, deliberately: the intended purpose, the non-medical position, the hazard log's controls apart from H20,
the fall model v3 with its deterministic backstop, and the learned heart-rate and blood oxygen interpretation (kept as
internal research, not shown as a product claim, not removed).

## 3. Decisions, and who owns each

"Needs" is who must decide. "Engineering can" is what is already prepared. Nothing in the last column has been
decided.

| # | Decision | Needs | Engineering can (done) | Requirement rows |
| --- | --- | --- | --- | --- |
| 1 | Is the non-medical track tenable as written (intended purpose, claims, wording)? | Regulatory adviser | Questions 1 to 10 prepared; feature-by-feature options written | I.k |
| 2 | Heart-rate rule: keep, reword, change, or remove (`BORDERLINE_FEATURES.md` section 1) | Regulatory adviser, then founders | Lock built, tested and fail-safe; pilot cannot start with the rule on by accident | D-148, D-149 |
| 3 | Blood oxygen and wellness readings shared from the phone (section 2) | Regulatory adviser, then founders | Wellness label, consent, no alert reads it | D-142 |
| 4 | The "clinician" role and "set by a carer or clinician" wording (section 3) | Regulatory adviser | Options written | |
| 5 | Heart-rate research page (section 4), medication question (section 5) | Regulatory adviser | Options written | D-086 |
| 6 | Trained fall model in the alert path (section 6) | Regulatory adviser and CSO | Model card, deterministic backstop kept, no clinical-accuracy claim from simulated falls | H4, H21 |
| 7 | Language model conversation (section 7); which emergency language layers run | CSO | Review pack with measured options; three-band proposal | I.j, H8, H22 |
| 8 | Hazard log review and acceptance of residuals H1 to H24 | CSO | Log traceability test; H20 updated | I.j |
| 9 | Speech recognition: server-side route, misheard OK and yes (H23, H24), consent, retention | DPO and CSO | DPIA section 8; controls in the hazard log | C-13.d |
| 10 | DPIA sign-off, lawful basis, roles | DPO | DPIA complete | I.d |
| 11 | Whether the pilot counts as research and needs ethics review | Care organisation with the adviser | Protocol written | |
| 12 | Whether a pilot is a clinical investigation | Regulatory adviser | Protocol is a supervised pilot with stopping rules | I.k |
| 13 | Independent security test (this is not a penetration test; see the assurance record) | Independent security tester | Self-assurance record with its limits; items listed for the tester | |
| 14 | Real SMS and call provider live and tested | Founders (accounts, spend) | Trial procedure, mock and log-only paths tested | G3.e |
| 15 | Samsung partner application; any distribution using the Samsung sensor SDK | Founders | Draft application text; company details unconfirmed; not submitted | |
| 16 | Release signing keys, Google Play, Apple | Founders | Procedures; no key generated here | D1b.c |
| 17 | Which watch is used in a pilot | Founders, after the supplier answers the enquiry drafts | Compatibility matrix; no watch declared qualified | |
| 18 | Hosting region, backups rehearsed, monitored deployment | Founders and operator | Runbooks, drills, restore proven in CI | G1.e, G4.d |
| 19 | Whether and when custom hardware or OS work resumes | Founders (investment) | Work preserved; paused | |

## 4. Limits of what is in front of the reviewer

* No real-device evidence exists for the watch in this repository except three owner-reported observations (pairing,
  Help opening an SOS, readings arriving; 8 December), recorded as owner-reported and not independently verified.
* The watch model is reported as SM-R870 and is unconfirmed; the device guides have **not been run**.
* No older adult, family carer, care worker or care organisation has used the product for research.
* The fall detector's real-world accuracy is unmeasured; simulated falls by young volunteers are not older adults.
* The emergency language sets are 120 typed turns by one writer.
* A self-assurance record is not an independent assessment.

## 5. How to record a decision

For each row you decide, write one line in this table, commit it, and add a `docs_only` evidence entry as the
documents describe (a `docs_only` entry never counts as acceptance by itself). Do not edit a requirement's state to
"verified" on the strength of this pack.

| # | Reviewer | Role | Date | Decision | Conditions |
| --- | --- | --- | --- | --- | --- |
| | | | | | |
