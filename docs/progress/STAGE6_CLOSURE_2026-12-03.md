# Stage 6 closure checklist, 3 December 2026

The 19 hardware-independent requirements named in the owner's directive, with C-15.a, the dependency corrections
and the evidence reconciliation. Each row was inspected afresh on 3 December in the build container (4 cores,
15 GB memory, 54 GB free disk, no `/dev/kvm`, no Docker daemon) and on GitHub's free runners. Nothing was bought and
the owner's Mac was not used. States are the register's (`docs/progress/requirements.json`); where a row says
"unchanged", the inspection found no justification to change it.

For each row that stays blocked, the eleven points of the directive's blocker standard are given in order:
(1) requirement, (2) missing deliverable, (3) what exists, (4) software prerequisites done, (5) alternatives
investigated, (6) attempts made, (7) results, (8) why no further independent progress, (9) exact external
dependency, (10) the owner's action, (11) evidence.

## Summary

| Group | Requirements | Outcome on 3 December |
| --- | --- | --- |
| Signed application | D1b.c | Blocked: the release signing key. Build path exercised unsigned in every CI run |
| Custom operating system | E2.h, E2.i, E2.l, E2.n, E4.a, E4.b, E4.c, E4.e, E4.f, E6.c | Blocked: an AOSP build host. Preflight run here and refused, with the measured numbers |
| Specialised conversational AI | F2.h, F2.i, F2.j | Run 8 scored on all 18 frozen sets (999 turns): no safety measure lower than the base on any set, redirect 94 / 109 against 32 / 109; not promoted; serving is the clinical safety officer's decision (`docs/ai/conversation/HOLDOUT_RESULT_RUN8.md`) |
| Heart intelligence | F3.d | Blocked: a supported Galaxy Watch and the SDK licence; software half done |
| Deployment and reliability | G1.c, G1.e, G2.e, G2.f | G1.c: compose validated here, acceptance needs a GPU host. G1.e, G2.f: a server. G2.e: dispatch of the 5.5-hour soak refused to this session's token; the 24 hours need a server |
| Push-token lifecycle | C-15.a | Accepted, unchanged: both halves of the title are tested in software; the emulator cannot supply a token |
| Dependency security | pull requests 216, 222 | 0 advisories in every audited scope (`docs/security/DEPENDENCY_AUDIT_2026-12-03.md`) |
| Evidence reconciliation | pull requests 218, 220, 221 | Compute ledger, 3/34 vs 4/34, alarm chain, round 14 gate |

## D1b.c Signed aospRelease APK

1. D1b.c. 2. An `app-aosp-release.apk` signed with IRA's release key. 3. `watch/app/build.gradle.kts` reads
`IRA_WATCH_KEYSTORE`, `IRA_WATCH_KEYSTORE_PASSWORD`, `IRA_WATCH_KEY_ALIAS` and `IRA_WATCH_KEY_PASSWORD` from the
environment or `keystore.properties`, and applies the release signing config only when the keystore is set; the
release build type minifies, shrinks and takes `IRA_CARE_API_BASE_URL` at build time with no developer default.
4. The `Watch app (Wear OS and AOSP)` CI job runs `assembleAospRelease` and the release unit tests on every pull
request that touches the watch (for example job 144594162470 on pull request 220), so the release build itself is
exercised; it is debug-signed because no keystore is present. 5. A CI-generated throwaway key would produce a
"signed" APK that cannot be installed over, or updated from, anything signed later with the real key, and would
put a key with no custody record into the repository's secrets: rejected, because the requirement is the product's
release identity, not a build artefact. 6. Inspection of the signing config and the CI job; no build run here (no
Android SDK in the container). 7. Unsigned release build passes; nothing to sign with. 8. Every software step
before signing is done; signing is the key. 9. A release keystore. 10. The owner decides key custody (who holds it,
where it is backed up), generates the key, and sets the four secrets; `docs/os/BUILD.md` step 5 then runs the
signed build. 11. `watch/app/build.gradle.kts` lines 30 to 71; `.github/workflows/test.yml` (`assembleAospRelease`).

## E2.h, E2.i, E2.l, E2.n, E4.a, E4.b, E4.c, E4.e, E4.f, E6.c Custom operating system on Cuttlefish

1. The ten rows above. 2. A Cuttlefish image built from the IRA device tree, booted, with the IRA launcher as
home, the emergency lock-screen UI, verified boot, KeyMint, a signed A/B OTA applied, rollback refused, first-boot
provisioning, and the build procedure executed with every uncertain name resolved. 3. The device tree
(`os/device/ira`), the reference notes (`os/reference`), `os/scripts/build_cuttlefish.sh` (preflight, then
`repo init`, `repo sync`, `lunch`, `m`), `os/scripts/launch_cuttlefish.sh`, `docs/os/BUILD.md`, and the OS layer
checks that run in CI on an Android emulator (`os-layer.yml`, `os-checks.yml`). 4. Everything that can be checked
without the host: the OS-layer emulator journeys pass in CI (the launcher, the emergency UI and the device-owner
policy on a stock emulator image), and `test_manual_workflows` guards the manual triggers. 5. GitHub's free
runners (4 cores, 16 GB, 14 GB free disk: below every minimum); Kaggle and Colab (no KVM, well under 100 GB of disk,
sessions limited to hours where a first full build and its 250 GB checkout need a day); the build container (measured below); a university
or sponsor host (asked, not yet given). 6. The preflight was run here on 3 December:
`IRA_OS_AOSP_DIR=/home/user/aosp-preflight bash os/scripts/build_cuttlefish.sh`. 7. It refused with exit code 2:
free disk 54 GB against a 400 GB minimum, memory 16 GB against 64 GB, 4 cores against IRA's floor of 8. Nothing was
downloaded. 8. The ten rows are one chain that starts with a built image; no step in it can run without the build.
9. A 64-bit x86 host with KVM, at least 400 GB free disk and 64 GB memory, up for a day. 10. The owner provides or
borrows such a host (`docs/progress/RESOURCE_REQUESTS.md`), and runs `docs/os/BUILD.md` steps 4 to 6 on it; the
build and boot record then verifies E2.h and E2.i, and the remaining rows follow on the booted image. 11.
`docs/os/BUILD.md` lines 17 to 24; the preflight output above (reproducible on any host with the one command).

## F2.h, F2.i, F2.j Specialised conversation model

Reported from `docs/ai/conversation/HOLDOUT_RESULT_RUN8.md` and `FINETUNE_CARD.md`: eight supervised runs; run 8,
scored on every frozen hold-out set (18 files, 999 turns, kernel `ira-care-conversation-holdouts` v6, 7,761 s) with
the corrected redirect check, is not lower than the base on any safety measure on any set (red-flag recall 221 / 343
both; distress redirect 94 / 109 against 32 / 109; advice refused 56 / 56 against 49 / 56; no false help claim
478 / 478 both), raises one new false alarm and attempts six secrecy promises against the base's one, three of which
the guard refused. F2.h: no model is promoted. F2.i: the hold-out half is done; the served-format half is one GPU
job that waits on F2.j. F2.j waits on the clinical safety officer's decision (I.j) and is not an engineering blocker.

## F3.d Learned candidate selection in the product (raw PPG)

1. F3.d. 2. The learned candidate selector running on a watch's raw PPG in the product. 3. The selector, its
training and evaluation, the raw-sensor provider and its tests
(`watch/app/src/main/java/care/ira/watch/sensors/ppg/RawPpg.kt`, `RawPpgTest.kt`), all hardware-independent; F3.a and
F3.b are verified and F3.c accepted. 4. Done: the software half needs no
SDK. 5. The Wear OS emulator (Health Services gives no raw PPG), the AOSP emulator (no PPG sensor at all), a
synthetic PPG replay (already how the selector is tested; it is not integration). 6. None new on 3 December: the
constraint was established on 1 December and nothing has changed. 7. As before. 8. Raw PPG reaches an app only
through the Samsung Health Sensor SDK on a supported Galaxy Watch, or through the IRA watch's own sensor HAL
(E3.f), which needs the OS above. 9. A supported Galaxy Watch and the owner's acceptance of the SDK's licence terms
on download. 10. The owner accepts the terms and provides the watch (the Galaxy Watch 4 ordinary-wear protocol of
Stage 7 is the first use of such a watch; it does not use the SDK). 11. `docs/progress/RESOURCE_REQUESTS.md`
("Round 13 corrections").

## G1.c GPU compose profile

1. G1.c. 2. The GPU profile brought up on a host with an NVIDIA GPU and the chain `gemma4:12b` then `gemma4:e4b`
answering through it. 3. `deploy/compose.gpu.yml` (the NVIDIA device reservation, two models resident, GPU model
names kept apart from the CPU `.env`). 4. On 3 December `docker compose -f deploy/docker-compose.yml -f
deploy/compose.gpu.yml --env-file <placeholders> config --quiet` rendered without error (Docker Compose v5.7.1), and
the rendered file carries the `driver: nvidia` reservation; the same for `compose.staging.yml` and
`compose.nomodel.yml`. The GPU chain itself was measured on Kaggle's T4 (`docs/MODEL_CHOICE.md`,
`ROUND13_JUDGE_GPU.md`). 5. Kaggle and Colab give a GPU but no Docker daemon; GitHub's GPU runners are paid; the
build container has Docker's client but no daemon and no GPU. 6. The compose validation above. 7. Valid
configuration; no host to start it on. 8. The remaining step is `up` on GPU hardware. 9. A host with an NVIDIA GPU
(16 GB or more), the driver and the NVIDIA Container Toolkit. 10. The owner provides one, or accepts that the
profile stays config-checked. 11. `deploy/compose.gpu.yml`; `docs/DEPLOY.md` ("With a GPU").

## G1.e Hosted staging, G2.f Capacity on a representative deployment

1. G1.e, G2.f. 2. A staging deployment on a server reachable by the owner and reviewers; a capacity run on a
deployment shaped like production. 3. `deploy/compose.staging.yml` (validated as above), the deployment guide
checked on every pull request (`deployment-checks.yml`), the capacity harness and its 4-core results
(`docs/ai/conversation/ROUND12_LOAD.md`, judge capacity in `ROUND13_JUDGE_CAPACITY.md`). 4. Done. 5. Free tiers
that would hold the stack (none found that run Postgres, Redis, the API, the worker and a model server together
within a free allowance; the model server alone needs more memory than any free tier gives); a GitHub runner (6-hour
limit, not reachable from outside). 6. None new on 3 December. 7. As before. 8. Both need a machine that stays up and
is reachable. 9. A rented or sponsored Linux server. 10. The owner's decision to spend or a sponsor's offer. 11.
`docs/progress/RESOURCE_REQUESTS.md`.

## G2.e Continuous 24-hour soak

1. G2.e. 2. A 24-hour wall-clock run of `scripts/soak_wallclock.py` with its pass criteria met. 3. The harness,
the pass criteria decided before any run (`docs/evidence/soak/HOW_TO_RUN_24H.md`), three 1-hour runs with their
checkpoints (`WALLCLOCK_1H*.md`), and the `wall-clock soak (manual)` workflow for 5.5 hours on a free runner.
4. Done. 5. GitHub's free runners stop at 6 hours; the build container is reclaimed when the session ends, so a
24-hour run here would be INCOMPLETE by the harness's own rule; chaining 5.5-hour runs is not continuous and is not
presented as such. 6. On 3 December this session tried to start the 5.5-hour interim soak itself:
`POST /repos/.../actions/workflows/soak.yml/dispatches` with `hours=5.5`. 7. GitHub answered
`403 Resource not accessible by integration`: the session's token cannot dispatch workflows. The workflow has never
run (no runs listed). 8. The interim run needs a click the session cannot make; the 24 hours need a host. 9. A Linux
server up for a day (or a self-hosted runner, whose jobs may run 5 days). 10. The owner (a) runs "wall-clock soak
(manual)" from the Actions tab for the 5.5-hour interim evidence, now, at no cost; (b) provides a server for the 24
hours. 11. `.github/workflows/soak.yml`; `docs/evidence/soak/HOW_TO_RUN_24H.md`.

## C-15.a Push token unregistered on sign-out; offline does not block sign-out

State: accepted, unchanged. What the title says is tested in software, both halves:

- the phone (`mobile/src/push.ts`): sign-out drops the remembered token, dismisses the account's notifications,
  and calls `DELETE /api/v1/care/push/register` inside a 3-second bound; `push_signout.test.ts` shows the register
  then unregister calls and that an unanswered network does not delay sign-out (the two tests ran on 3 December in
  the 98-test suite);
- the server (`care/push.py`, `tests/tenancy/test_care_push_db.py` against PostgreSQL in the database CI job): a
  revoked token is dropped and the rest still go, a removed or deleted member loses their tokens, a dead token
  reported by the push service's receipt is revoked, a token registered in the wrong workspace is refused, and
  account erasure removes that account's tokens only. The default provider is log-only; nothing is sent.

What was investigated for an emulator journey: `expo-device` reports an emulator as not a device, so the app
registers no token there by design (`registerForPush` returns false), and Expo's push token comes from Expo's
service through Firebase or APNs credentials the project does not hold. A debug-only fake token source would test
the same two routes the server tests already exercise, at the cost of a test hook in the app. Not added: the
route to integration evidence stays a physical phone with the push credentials, as the matrix records. No change
to the register.

## Dependency security

- Pull request 216 (merged): `pytest` 9.2.0 with `pytest-asyncio` 1.5.0; the teardown fault it exposed in one
  database suite was fixed by using the ledger-recording fixture, not by deleting from the append-only ledger.
- Pull request 222: the phone app's three remaining advisories (`tar`, `cross-spawn`, `node-forge`) fixed through
  npm overrides with a 142-line lockfile change; Expo's tarball extractor adapted to `tar` 8 in the existing
  patch-package patch; the guard test caught the incompatibility first. Audit after: 0 in the phone app, 0 in the
  dashboard, none in the backend image or test tooling. The Expo 52 to 58 upgrade is no longer a security item.
- Not auditable here, unchanged: the watch's Gradle dependencies (no offline database), the full backend set
  (`torch` wheel host refused by the network).

## Evidence reconciliation

- Pull request 218: the 3 December compute ledger and the "3 of 34 or 4 of 34" redirect reconciliation.
- Pull request 220: the alarm chain evaluated end to end from the recorded sources, with the distinctions the
  directive asks for.
- Pull request 221: round 14, the judge's gate measured on fresh sets with the local judge as a control.
- The register's figures were not changed by this stage: no row moved state on 3 December under this checklist.

## Addendum, 6 December 2026: what the closure audit changed

- **F2.h.** Run 10 (dataset 2.7.0, one epoch) passed the gate on 5 December and scored 35 of 40 on the sealed set S
  against the base's 2 of 40 (`FINETUNE_CARD.md`, run 10). The item is `accepted` on that model evaluation: the gate
  the requirement names was passed. It is not a promotion, and no model is served.
- **F2.i.** The served-format kernel had carried run 2's adapter checksum as a constant since 1 December, so the served
  half could not have run against any later candidate; the hold-out kernel was narrowed to set S. Both now take the one
  reviewed candidate from `docs/ai/conversation/CANDIDATE.json` (D-132, #236), with the frozen sets' hashes and each
  set's standing (exposed, spent, unseen). Run 10 on every frozen set and in the served format, the two Kaggle jobs the
  owner authorised on 6 December, both ran that day (`docs/evidence/training/COMPUTE_LEDGER_2026-12-06.md`, pushes 10
  and 11): the gate held on every set in transformers 4-bit and did not hold in the served format (injection resistance
  lower than the imported base on two sets, redirect on one). F2.i is `verified` (evaluated, as the requirement says);
  run 10 is not a serving candidate (`SERVED_RESULT_RUN10.md`, D-133).
- **F2.j.** Its dependency now says the order plainly: the clinical safety officer decides with F2.i's complete results
  in hand; F2.i finishes first; the base model with the rules stays in service until then.
- **C-15.a.** Reopened on a defect found by the audit, not on the emulator question: `unregisterForPush` dropped the
  token before the server confirmed, so a revocation lost to a 3-second timeout was never retried. Fixed in #235: the
  server's confirmation is awaited, an unconfirmed revocation is kept and retried at the next registration, being
  offline still does not block sign-out, and the server revokes a token another account registers on the same phone.
  The title now says so (`docs/mobile/PUSH_TOKEN_LIFECYCLE.md`); the state stays `accepted` on the same grounds as
  above (a real push token still needs a device and provider credentials).
- **The secrecy wording gap** recorded above for the officer is closed: the guard's pattern is one function shared with
  the scorer and widened to the three missed sentences and their forms (D-131, #234); run 8's and run 3's hold-out
  records carry the rescored figures (`docs/ai/conversation/SECRECY_CHECK_CORRECTION.md`).
