# Closure report: final engineering completion, validation preparation and founder handover (11 December 2026)

Pull request: [Praveenkumar101508/ira-care#304](https://github.com/Praveenkumar101508/ira-care/pull/304), branch
`praveen/wonderful-johnson-um5e6f` (the branch name the session was assigned; no history was rewritten), on top of
main `224db204c5be3c32afbee766e1db745a4ff6d50a` (PR 303). The merge commit on `main` is recorded in
`docs/progress/STATUS.md` once the pull request has merged; this file cannot name a commit that does not yet exist.

## 1. Executive summary

Every engineering, documentation, testing and validation-preparation task that could genuinely be finished without a
founder, a physical device, spend or an external approval was finished, tested and committed. Three defects that
could have let a pilot run the heart-rate rule by accident were found and fixed (D-149); one truthfulness defect on
the overview was found by the usability audit and fixed (D-153); one dependency with 30 new advisories was raised and
one with no fix was declared with its reach. The notification trial, endurance split, Samsung SDK route, device guide,
compatibility matrix, three-band research proposal, specialist review pack, signing readiness, security assurance,
Ripcord roadmap inputs, requirements reconciliation and founder handover exist as documents and tested code, all off by
default and none sending, buying, accepting or claiming anything. **Software completion is not declared 100 %**: the
register's own measures stand at 92.0 % implementation and 91.5 % acceptance of hardware-independent software, 66.5 %
integration verification, and **zero** physical-device validation. No requirement row was added, removed or moved.

## 2. Baseline and commits

Baseline verified on 11 December: main `224db204`, 263 requirements (143 verified, 43 accepted, 24 implemented, 53
blocked_external), no open pull requests, only `main` and this branch. Commits on the branch, in order:

| Commit | What |
| --- | --- |
| `e73b813` | Pilot lock fails safe; reaches the containers; dashboard shows no range (D-149) |
| `42e0977` | Bounded notification trial, off by default (D-150) |
| `c16e62a` | Endurance split A/B/C (D-151); SpO2 status and policy-error handling in Kotlin (D-152) |
| `45fe823` | Samsung SDK facts, restricted private build template, `*.aar`/`*.apk`/`*.aab` guard (D-152) |
| `37dc14b` | Android-phone-first guide, endurance and notification procedures, compatibility matrix, unsent supplier drafts |
| `afc4c82` | Three-band research proposal (analysis only) |
| `813cc99` | Overview never says "All well" without the system vouching for it; usability audit (D-153) |
| `a5884d3` | filelock 4.5.0; orjson declared; security assurance record; signing readiness |
| `3491192` | Compliance documents reconciled; specialist review pack |
| `f8f0246` | Requirements reconciliation script, document and test; Ripcord roadmap inputs |
| `b38fc9b` | D-149 to D-153 recorded; founder handover; status pages |
| (this) | Closure report |

## 3. Architecture review findings (integration boundaries)

Reviewed by reading code and running the integration tests, not by rewriting. Boundaries checked: watch, family app
and dashboard to server; device authentication (`X-Device-Token`); session renewal and revocation; care-circle
permissions; tenant isolation (forced RLS); consent enforcement and withdrawal; idempotency (`X-Idempotency-Key` on
Help); offline queue recovery (watch outbox); background-service recovery; transactions in the outbox; alert
acknowledgement and closure; stale or missing sensor data; monitoring failure. Findings:

| # | Finding | Severity | Fixed |
| --- | --- | --- | --- |
| A-1 | `IRA_CARE_HEART_RATE_RULE` read only the exact word `locked`; a pilot with the setting unset or mistyped ran the rule | high (pilot safety) | yes, D-149 |
| A-2 | `deploy/docker-compose.yml` never forwarded the lock to the API or worker containers, so a `.env` value did nothing | high | yes, D-149 + test |
| A-3 | A dashboard save of other settings while locked erased a stored range; the form still offered range fields | medium | yes, D-149 |
| A-4 | Overview card said "All well" for a stale watch, paused monitor or failing messages | medium (truthfulness, H20) | yes, D-153 |
| A-5 | Device event kinds are a closed set (`help, fall_started, fall_ok, checkin_answer, checkin_missed`); no API creates an arbitrary alert kind, so no direct call bypasses the lock | sound | n/a |
| A-6 | Outbox: exactly-once with two workers; a crash before send is recovered; a resolved alert's message is not sent; callbacks must be signed and move state forward only | sound | n/a |
| A-7 | Outage: API says "try again" while the database is down; jobs resume and escalate what waited; a pass that never reached the database writes no heartbeat | sound | n/a |

No other defect was reproduced. That is a statement about what was checked, listed in
`docs/security/ASSURANCE_2026-12-11.md`.

## 4. Issues fixed, with root causes

| Issue | Root cause | Fix | Regression test |
| --- | --- | --- | --- |
| A-1 | one-word comparison with no deployment context | `RuleState` with deployment, rule and decision; fail-safe table | `test_care_continuous_rules.py` (default-off standard; unrecognised locks; pilot starts locked; warning once) |
| A-2 | the `x-care-env` anchor listed every other setting but not this one | three variables added as `${NAME:-}` | `test_pilot_lock_reaches_the_containers.py` (3) |
| A-3 | `put_settings` saved the body's values verbatim while hiding the range | stored range re-read and kept when locked | `test_care_continuous_db.py::…keeps_the_stored_range` |
| A-4 | the card only looked at open alerts | `cardStatus()` with ops status, attention and stale lists | `overview_never_all_well.test.tsx` (7) |
| filelock advisories | upstream disclosures after the last audit | 4.2.4 → 4.5.0 in manifest, both locks, SBOMs, notices | dependency gates, lock reconciliation, `pip-audit` clean for it |
| orjson advisories | no fixed release exists | declared in the advisory gate with reach; re-check each release | `check_advisory_gate.py` passes and will fail on a count change |
| Dataset name in a script | my reconciliation script named a dataset that code may not name (rule of 1 December) | reworded | `test_fall_datasets.py` |

## 5. Tests executed, with results

| Suite | Passed | Failed | Skipped | Not run | Note |
| --- | --- | --- | --- | --- | --- |
| Backend, full (`pytest` with PostgreSQL 16 + pgvector, forced RLS) | 9906 | 1 | 44 (+1 xfail) | | 21 min. Failure: `test_public_url_allowed_by_egress_guard`, live DNS of `example.com`, no DNS in the container; passes on main's CI; shared-core file, not changed |
| Skips then cleared locally | 169 | 0 | | | Redis and CI's throwaway credentials (23), destructive failover against the throwaway cluster (5), matplotlib/scipy/ai-edge-litert/pdftoppm/tesseract installed (98), full git history fetched (43) |
| Skips remaining | | | 28 | | 21 Windows-only (`pwsh`); TensorFlow, torch, pinned whisper model and voice files, livekit, Cortex gateway, dataset checkout, affect flag, browser integration, one inverse skip; **6 shared-core tests whose target files are not in this repository** (skip everywhere) |
| Readiness and governance (`tests/readiness`) | 1148 | 0 | 39 | | after one fix (dataset name) |
| Dashboard (vitest, 31 files) + `tsc --noEmit` | 217 | 0 | 0 | | includes 11 new tests |
| Family app (jest, 29 suites) | 146 | 0 | 0 | | one worker did not exit cleanly after the run |
| Watch Kotlin unit tests and both flavours | CI: **passed** (`Watch app (Wear OS and AOSP)`, head `a835fd1`) | | | not run in the container (no Android SDK) | the two Kotlin edits of D-152 compile and their tests pass |
| Container image builds and scans | CI: **passed** (`Container images build`, amd64 and arm64; both deployment-guide runs) | | | not run in the container | |
| Emulator and browser journeys, iOS simulator | CI: **passed** (AOSP, Wear OS and Wear OS simulated-sensor emulator journeys; family app on the phone emulator; iOS simulator build; backend unit and database jobs; dashboard; family app; gitleaks; readiness truth; dataset provenance) | CI: 1 (`phone-emulator-android15`) | | | the one failure was Maven Central answering HTTP 429 (rate limit) to the runner during Gradle dependency resolution, three attempts; the same family-app build passed in two other jobs of the same run, and this pull request changes nothing under `mobile/` (section 22) |
| `open_items.py --check`, `check_docs_truth.py`, `reconcile_requirements.py --check`, `licence_check.py`, `check_advisory_gate.py`, `check_dependency_gates.py`, `reconcile_locks.py --check`, `check_staged_files.py --all` (2763 files) | all pass | | | | |
| `pip-audit` (both locks), `npm audit` (dashboard 0; family app 37 dev-tooling advisories, none shipped) | | | | | section 2 of the assurance record |

Nothing was weakened: the one changed existing assertion (the old "`off` is unlocked") was replaced by the D-149
fail-safe behaviour, with the standard-deployment default proved unchanged.

## 6. Requirement-level completion

`docs/progress/REQUIREMENTS_RECONCILIATION_2026-12-11.md` (generated; `--check` enforced by a test). Register measures
(unchanged, from `scripts/completion_summary.py`): software implementation 184/200 (92.0 %), acceptance 183/200
(91.5 %), integration verification 143/215 (66.5 %), AI 44/51, OS 19/29, hardware 0/14, external 3/34. The 120
outstanding rows: 29 complete-as-accepted, 16 wait for a device, 9 for a founder, 15 for a specialist, 5 for a supplier,
4 for infrastructure, 3 for investment, 39 deferred. **Agent-completable rows that are not already accepted: none.**
Physical-device validation: 0 rows carry device evidence; the three owner-reported observations of 8 December (pairing,
Help opened an SOS, readings arrived) are preserved as owner-reported, not independently verified; watch model SM-R870
reported and unconfirmed.

## 7. AI assessment

Base conversation model kept; run 10 not promoted; the rejected candidate not promoted; no training run. Three-band
chain: `docs/ai/review/THREE_BAND_EMERGENCY_RESEARCH_PROPOSAL.md`, research only (current shipped: 53/60 caught, 26/60
ordinary flagged; three bands by analysis 55/60, 8/60, 33 judge calls; thresholds chosen on the same sets, so
optimistic; a fresh frozen set, speech-error scenarios, capacity on a dedicated server and CSO review are the promotion
criteria). Fall model v3 with the deterministic backstop retained; no clinical-accuracy claim from simulated falls.
Learned heart-rate and blood oxygen interpretation stays internal research, not removed.

## 8. Samsung SDK status

`docs/security/SAMSUNG_SDK_STATUS.md`. Facts from search digests only (the developer portal was unreachable), labelled.
Code corrected from documentation, **not compiled against the library**. Private-repository build template with
guards. Exact founder dependency: download the SDK and accept its terms themselves; create the private repository; run
the build; test in developer mode; the partner application needs a release certificate that does not exist. Nothing
accepted, submitted or claimed; no continuous background blood oxygen claimed.

## 9. Compatibility matrix and supplier drafts

`docs/hardware/WEARABLE_COMPATIBILITY_MATRIX.md`: every cell confirmed / restricted / unavailable / unverified with its
source; no watch declared qualified; two named candidates' identities unconfirmed. `SUPPLIER_ENQUIRY_DRAFTS.md` not
sent; no purchase, no contact.

## 10. Device guide

`docs/device/ANDROID_PHONE_FIRST_TEST_GUIDE.md`: 22 tests, each with steps, expected result, pass/fail, evidence file,
limitations, requirement IDs and troubleshooting; Android-phone route (Bugjaeger / Wear Installer 2), debug builds, no
Mac, no release key; synthetic falls only. **Not run**; the evidence files do not yet exist.

## 11. Notification procedure

`docs/ops/NOTIFICATION_TRIAL.md`, `care/notification_trial.py`, `scripts/ops/notification_trial.py`,
`notification-trial.yml` (disabled by a repository variable, protected environment, confirmation phrase). Dry run
verified here with the log-only provider; the real path refused without the gates (verified). Provider trial rules
recorded with sources and marked unverified where they are. No account, no message, no charge.

## 12. Endurance procedure

`docs/ops/ENDURANCE_TESTS.md`, `scripts/device/endurance_check.py` (6 tests). A (24 h local), B (≤5 h connected), C
(24 h connected: **blocked** on a free runner; dependency is hosting). No short runs combined; no limit bypassed.

## 13. Security and deployment

`docs/security/ASSURANCE_2026-12-11.md` (not a penetration test; lists what only an independent tester can settle),
`docs/security/SIGNING_READINESS.md` (immediate: debug signing suffices; pre-distribution: watch release key, Samsung
certificate, Play upload key, Apple; deferred: OS/AVB/OTA/MCU keys). **No key generated anywhere; none exposed.**

## 14. Regulatory pack

`docs/compliance/SPECIALIST_REVIEW_PACK.md`: 19 decisions assigned to the regulatory adviser, CSO, DPO, independent
tester, care organisation or founders; what changed since each document was written; limits. `BORDERLINE_FEATURES.md`,
`PILOT_PROTOCOL.md`, `CLAIMS_REGISTER.md`, `CLINICAL_SAFETY_CASE.md` (H20) reconciled. Non-medical status is a
position awaiting the adviser, not declared; no sign-off fabricated.

## 15. Ripcord reconciliation

`docs/endorsement/RIPCORD_ROADMAP_INPUTS.md`: Phases 1 to 4; the £100,000 to £150,000 and about £20,000 figures recorded
as meeting estimates, not quotations, with mechanical, tooling and manufacturing unpriced; custom hardware and OS work
preserved and paused; no partner commitment invented.

## 16. Exact founder actions

`docs/launch/FOUNDER_HANDOVER.md`, groups A to F. First three: A1 run the phone guide (test 1 confirms the watch model);
B1 the notification trial on their own phones; C1 to C3 hand the specialist pack to the adviser, CSO and DPO.

## 17. External dependencies

Regulatory adviser, CSO, DPO, independent security tester, care organisation (ethics), SMS provider account, Samsung
SDK terms and partner approval, dataset owners' permissions, hosting provider, Google Play and Apple accounts, a
supplier's answers on watches, investment for Phase 4.

## 18. Deferred work

Custom OS and hardware rows (39 DEFERRED + 3 INVEST), the specialised conversation model, learned heart-rate candidate
selection, new sensors, the Expo 52 → 58 upgrade (dev-tooling advisories only), endurance test C, capacity test.

## 19. Evidence links

Every document named above is in this pull request; test names are in sections 4 and 5 and in the assurance record;
CI results for the watch, images, emulators and simulators are the check runs of PR 304.

## 20. Risk register (top items)

| Risk | Likelihood | Impact | Mitigation in place | Owner |
| --- | --- | --- | --- | --- |
| Fall detector's real-world accuracy unknown | certain until measured | high | disclosed in product words; deterministic backstop; synthetic-fall test in the guide | founders, CSO |
| Emergency language misses (7 of 60 typed) | measured | high | rules floor; ask-first; CSO decision pending; research proposal | CSO |
| Speech recognition errors on older speakers unmeasured | certain | high | H23/H24 controls; F8.d open | care organisation |
| Pilot run with the heart-rate rule on by mistake | low after D-149 | medium | fail-safe lock, tested to the container | founders |
| Monitoring failure read as safety | low after D-153 | high | three screens withhold "All well"; tests | engineering |
| Dependency advisory with no fix (orjson) | present | low (not reached by care routes) | declared; re-check each release | engineering |
| Samsung SDK terms or approval refused | unknown | medium | blood oxygen stays "not claimed"; product works without it | founders |
| No release key; debug builds only | certain today | medium | founder-only procedure, no cloud generation | founders |
| Hosting not rented | certain today | high for pilot | proposal costed; endurance C and capacity wait | founders |

## 21. Readiness decisions

| Scope | Decision | Conditions |
| --- | --- | --- |
| Engineering demonstration (emulators, browser, seeded data) | **GO** | CI green on PR 304 |
| Founder physical-device proof of concept | **CONDITIONAL GO** | debug builds, own watch and phone, the guide's 22 tests, fictional records, synthetic falls only; evidence filed |
| Care-home demonstration and market validation | **CONDITIONAL GO** | demonstration only, no resident wears a watch; "Trial, not for sale" label; the adviser's view on wording before any claim is made in a room |
| Supervised resident pilot | **NO-GO** | adviser, CSO, DPO, ethics route, live provider, signed builds, hosting, a qualified watch, device evidence from A1 |
| Commercial software deployment | **NO-GO** | a completed pilot and its review; the above |
| Custom hardware development | **DEFER** | investment; Phases 1 to 3 first |

## 22. What was not done, and why

**CI incident on head `a835fd1`.** 22 of 23 checks passed. `phone-emulator-android15` failed because Maven Central returned
HTTP 429 to the runner while several Gradle jobs resolved dependencies at once; the identical build passed in
`phone-emulator` and `Family app Android build` in the same run. The session's GitHub App token has no `actions: write`
permission, so the one permitted re-run of the failed job was refused (HTTP 403 on both re-run endpoints). Rather than
push an empty commit, which the repository forbids, this report was completed with the CI outcomes above and pushed as a
real change; the checks run again on that head.

**Second CI run (head `359a8b1`).** `phone-emulator-android15` failed the same way, which made the rate limit a reproducible
weakness rather than a one-off: the existing retry script switches Maven Central to a mirror from the second try, but
the React Native settings plugin's classpath reaches Central **through the Gradle plugin portal's redirect**
(`plugins.gradle.org/m2` answers 301 to `repo.maven.apache.org` for what it does not host), and the mirror rewrite never
saw Central's address. Fix: `scripts/ci/maven_central_mirror.init.gradle` now points a portal repository at the mirror
too and re-adds the portal after it for plugins only the portal hosts; proved on a probe build here (the portal entry
becomes the mirror, the portal follows it, the artifact resolves) and in `test_gradle_retry.py`. In the same run
`deployment-guide / Follow the single-machine deployment guide` failed at its first `docker compose up` because port 443
was already in use on that GitHub-hosted VM before any of our containers started; the same job passed on the previous
head and the only difference was this report. Not reproducible from the repository; nothing to fix in the guide.

Watch Gradle, image builds and emulator journeys were not run in the container (no Android SDK, no staging stack);
CI runs them. One backend test fails for want of DNS here. The phone guide, endurance tests and notification trial are
written and not executed (device, founder). `FALL_DETECTION_REPORT.md` is not present in this checkout and was not
touched. No account was created, nothing sent, bought or accepted; no key generated; no history rewritten; the shared
SupraCloud core was not modified except for the dependency manifests and the advisory gate that the care server's image
installs.

## 23. Attribution

Per `CONTRIBUTING.md`, no development-tool name appears in commits, the pull request, branch or files; authorship is the
repository's configured author. The pull request was opened as a draft and is merged only when every check, the native checks included, has passed.

## 24. Definition of finished

Met for the bounded programme: every feasible task done or recorded as blocked with its root cause, dependency,
attempt and next action; tests run and reported with failures and skips named; the register untouched except by
evidence; one handover; one closure report. No further general development round is proposed.
