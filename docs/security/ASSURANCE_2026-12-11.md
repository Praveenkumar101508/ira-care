# Security and operational assurance record, 11 December 2026

A self-assurance record: what was checked by automated means in a build container on 11 December 2026, what was
found, what was fixed, and what only an independent tester can settle. **This is not a penetration test** and does
not stand in for one (requirement C-22.d stays blocked on a contracted tester and the founders' approval to spend).
It follows `REVIEW.md` (25 November 2026) and `THREAT_MODEL.md`; it does not repeat the backup image inventory of
pull request 303.

## 1. What ran, and the result

| Area | Check | Result |
| --- | --- | --- |
| Whole backend suite | `pytest` over `supracloud-jarvis/ira` against PostgreSQL 16 with forced row-level security and pgvector | **9906 passed, 1 failed, 44 skipped, 1 expected failure** in 21 min. The failure is `test_public_url_allowed_by_egress_guard`: the container has no DNS, so a live lookup of `example.com` fails; it passes on main's CI. 16 of the 44 skips were then cleared here (Redis, destructive failover, four missing libraries, full git history: 169 further tests passed); 21 are Windows-only; 7 need large models, a dataset or an external gateway; 6 are shared-core tests whose target files are not in this repository |
| Authentication, session expiry, revocation | `test_global_logout_durable` (23), `test_care_watch_unpair_db`, `test_device_admin_step_up_db`, `test_logout_with_refresh_token_ends_session` | passed; a revoked device token is refused; sign-out ends every session of the account and nobody else's |
| Authorisation and tenant isolation | `test_care_isolation_rls`, `test_care_person_access_db`, `test_commercial_isolation_rls`, `test_ledger_tenant_binding` | passed; forced RLS, workspace roles, consent per role |
| Consent withdrawal | `test_care_health_db` (a revoked consent stops sharing both ways), `test_care_consent` | passed |
| Encrypted storage on the watch | `SecureStorageTest.kt`, `DegradedStorageTest.kt` (no plain-text fallback; a Help event still queues when the key fails) | **CI watch job only**: no Android SDK in this container |
| Secrets | `scripts/ci/check_staged_files.py --all` over 2763 tracked files; `test_signing_keys.py`; `test_published_credentials.py` over the full history (563 commits) | nothing found; no key material tracked; `*.aar`, `*.apk`, `*.aab` now refused by the staged-files guard |
| Dependency vulnerabilities | `pip-audit` on `requirements-api.lock` and `requirements.lock`; `npm audit` on dashboard and family app; `check_advisory_gate.py` | see section 2 |
| Licences and SBOM | `scripts/licence_check.py` (python 166, dashboard 24, family app 803, watch 109 packages); SBOM and notices updated for the one version change | passed |
| Backup and restore | `test_deploy_backup_private_db`; CI restores every pull request (H13); the runbook drills of round 10 are unchanged | passed here; the restore itself is CI's step |
| Audit log | `test_care_person_access_db`, `test_care_logs_no_personal_data_db` | passed; no message body or health detail in logs |
| Provider callback authentication | `test_care_delivery_db`: a signed callback moves state forward only; an unsigned or foreign callback changes nothing; a callback before the send is kept and not undone | passed |
| Rate limiting | `test_care_public_rate_limits` | passed |
| Monitoring health and "never presented as safe" | `test_ops_says_when_alert_messages_are_not_getting_out`; dashboard `view.test.ts`, `person_live.test.tsx`, `face.test.ts`, and the new `overview_never_all_well.test.tsx` (7) | passed; **defect found and fixed**: the overview card said "All well" when a watch was stale, monitoring paused or messages failing (`docs/evaluation/USABILITY_AUDIT_2026-12-11.md`, H20) |
| Worker, network and database failure | `test_care_outages_db` (the API says try again while the database is down; jobs survive the outage and escalate what waited; a pass that never reached the database writes no heartbeat); `test_concurrency_and_failover` (5, every backend killed) | passed |
| Duplicate alert prevention | `test_care_delivery_db::test_two_workers_at_once_send_each_message_exactly_once`, `test_a_queued_message_survives_a_crash_before_it_is_sent`, `test_care_fall_overlap_db` | passed |
| Heart-rate pilot lock | `test_care_continuous_rules`, `test_care_continuous_db` (lock everywhere, stored range kept), `test_pilot_lock_reaches_the_containers` | passed; **three defects found and fixed** (D-149) |
| Dashboard | 31 files, 217 tests; `tsc --noEmit`; axe on the alert card; contrast; no developer words | passed |
| Family app | 29 suites, 146 tests | passed (one worker did not exit cleanly after the run; no test failed) |
| Watch | Kotlin unit tests and both flavours' builds | **not run here** (no Android SDK); the pull request's native checks are the evidence, including the two Kotlin edits of D-152 |
| Container images | image build, scan and inventory | **not run here**; CI's deployment checks |

## 2. Dependency advisories

Published after the 3 December audit (`DEPENDENCY_AUDIT_2026-12-03.md`):

| Package | Where | Finding | Action |
| --- | --- | --- | --- |
| `filelock` 4.2.4 | API image (through huggingface-hub) | 30 advisories (CVE-2026-1443xx), fixed in 4.2.12 and 4.3.0 | **raised to 4.5.0** (no known vulnerabilities; MIT; Python 3.11+) in `requirements.txt`, both locks, the SBOMs and notices; the dependency gates and lock reconciliation pass |
| `orjson` 3.11.9 | API image (through langsmith and langgraph's Postgres store) | 3 advisories; **no fixed release exists** (the newest, 3.13.0, is affected by all four) | declared in `check_advisory_gate.py` with a reachability argument: the care server does not import it, FastAPI here serialises with the standard library, langgraph is used by the general agents only, langsmith sends nothing unless tracing is configured. Re-check on every orjson release; remove the entry when a fix ships |
| Family app (dev dependencies) | `npm audit` | 37 moderate/low, all in Expo, Metro and Jest tooling (`glob`, `minimatch`, `rimraf`, `tmp` chains); 22 remain with `--omit=dev` because Expo's own packages depend on them; **none in the shipped bundle**; fixing needs the Expo 52 → 58 upgrade | recorded, not changed: a forced `npm audit fix` moved 8,702 lockfile lines on 2 December and was reverted; the upgrade is a bounded piece of work for a later round, not a safety change |
| Dashboard | `npm audit` (all and `--omit=dev`) | 0 | none |

## 3. Monitoring failure is never "resident safe"

Checked in three places, each with a test: the person page headline (`view.ts::headline`), the overview card
(`view.ts::cardStatus`, new), and the watch face (`face.ts`, `FaceText.kt`). Each withholds "All well" when the
system cannot vouch for it (monitoring paused, messages queued too long or failed, the page not refreshed, the watch
offline or stale, the health check itself failing). An unknown health counts as **not** vouched for.

## 4. What only an independent tester can settle

| Item | Why it is outside this record |
| --- | --- |
| Penetration test of the API, dashboard and family app with an adversary's methods | C-22.d; needs a contracted, qualified tester and the founders' approval to spend |
| Hardware-backed keystore on the target watch (`keystore.test_key_security_level`) | needs the physical watch (C-19.b; phone guide) |
| TLS configuration of a real deployment | needs the rented server (G1.e) |
| Provider callback signatures against the real provider | needs the provider account (G3.e); the notification trial is the bounded route |
| Social-engineering, physical and insider threats | out of scope of software tests |
| Independent review of the threat model and this record | by definition |

## 5. Not done, deliberately

* No change to the test that fails for want of DNS; it belongs to the shared IRA core and passes in CI.
* No `npm audit fix --force`; no Expo upgrade.
* No new scanner or tool added to CI; the existing gates (gitleaks, staged-files guard, advisory gate, licence check,
  type gate) are the controls and all pass with the changes of this day.
