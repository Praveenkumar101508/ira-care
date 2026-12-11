# IRA CARE: next step

**11 December 2026, after the audit (D-148):** no new features. Next for the owner, in order, is
`docs/launch/OWNER_TODO.md` section 10: the Clinical Safety Officer's decision on the emergency layers, the check-in
frequency, the adviser's decision on the heart-rate rule, the watch's model number, the eleven waiting physical
rows, and deleting the seven reconciled branches. Next for the build: nothing until a decision or a physical
result arrives; the report's open items that need no owner are listed in `AUDIT_RECONCILIATION_2026-12-11.md`
section 9.

**11 December 2026, the bench firmware (D-147):** audio, heart rate and the release profile are written and host-tested;
nothing has run on parts. Next for the owner: the parts in `docs/hardware/BENCH_PROTOTYPE.md` rows 5, 10 and 11, then
`docs/hardware/TRL3_TEST_PROTOCOL.md` section 7; the decision on the device's manifest verifier (libsodium component, or a
second P-256 signature on the server); the eFuse step, which only the owner takes.

**10 December 2026, the track:** the founders chose the non-medical track (D-144). `docs/compliance/BORDERLINE_FEATURES.md`
lists the features for the founders to decide with the regulatory adviser; `docs/compliance/AI_REGULATION.md` lists what
AI regulation applies, with every unread statement marked [TO CONFIRM]. Pilot builds say "Trial, not for sale"
(`IRA_PILOT_BUILD=1`, `version.py --pilot`, `NEXT_PUBLIC_IRA_PILOT_BUILD=1`). The microcontroller watch route (D-145) and the
server's speech route (D-146) are done; next: the bench firmware's audio, heart rate and secure updates.

**Closure of 6 December 2026:** `docs/progress/CLOSURE_REPORT_2026-12-06.md` is the latest record (what was fixed,
what the two authorised Kaggle jobs found, the owner's checklist). **Round 13 closed on 2 December 2026.** What was done, the measures (expanded scope and the original
242-requirement scope side by side) and what is left are in `docs/progress/ROUND13_REPORT.md`. What each open item
waits for is in `docs/progress/OPEN_ITEMS.md`, generated from the register by `scripts/open_items.py`.

**Owner restriction: the owner's personal Mac is never used** for IRA CARE testing, hosting,
evaluation, datasets, Docker, AOSP or the soak. Everything runs on GitHub's free runners, the
build container, or a remote server.

## Rules for the next session

- Merge only with every check green on a branch that is up to date with `main`.
- After changing a requirement's state, run `python3 scripts/open_items.py` and
  `python3 scripts/completion_summary.py`.
- Test-only hooks go in `watch/app/src/debug`, with an inert copy in `src/release`, a readiness
  test and a negative control.
- The deployment guide and dataset provenance run on pull requests (`deployment-checks.yml`), so
  they no longer wait for anyone to start a workflow by hand.

## Owner actions, in order of use

1. **SisFall: done.** The owner uploaded the official release as a private Kaggle dataset; the experiments and the
   per-dataset reports ran on 3 December (pull request 207, `docs/evaluation/SISFALL_EXPERIMENTS.md`). No
   candidate beat the shipped v3.
2. **The clinical safety officer:** the emergency intelligence layers, with every measured option on one page
   (`docs/ai/review/REVIEW_PACK_EMERGENCY_INTELLIGENCE_2026-12-06.md`: the head's role and threshold, the judge off or
   on behind a gate, the unimplemented three-band chain); and F2.j, whether any fine-tune is served, with F2.i's complete
   results in hand: run 10 met the gate in transformers 4-bit on every set and did not meet it in the served format
   (`docs/ai/conversation/HOLDOUT_RESULT_RUN10.md`, `SERVED_RESULT_RUN10.md`, D-133). No serving candidate is proposed.
3. **Stand-in watch test (Galaxy Watch 4):** `docs/device/GALAXY_WATCH4_TEST_GUIDE.md`. Never a deliberate
   fall by anyone, and never drop the watch: falls are replayed as synthetic traces (item D18).
   - Create the repository secret `IRA_WATCH_TEST_DASHBOARD_PASSWORD`.
   - Run "watch device test server (manual)" and follow `docs/evidence/device/GALAXY_WATCH4_TEST.md`.
   - Record the results as `device` evidence labelled "stand-in device: Samsung Galaxy Watch 4"
     (D1.j, C-5.b, C-17.b, C-21.d, and the watch part of C-23.e).
4. **A Linux server for the 24-hour soak (G2.e).** Meanwhile, "wall-clock soak (manual)" gives
   5.5 hours on a free runner.
5. **The AOSP build host** (E2.h onwards): 64 GB of memory, 400 GB of disk, x86-64 and KVM.
6. **Datasets, devices, keys, accounts and reviewers:** `docs/progress/RESOURCE_REQUESTS.md`.

**Next engineering step for the conversation model** (`COMPLETION_REPORT_2026-12-02.md`, section 4): a change of
method, not more data. Separate adapters for talk and for the structured safety tasks, or preference pairs that
reward the named-person offer. It needs its own frozen evaluation and the same gate.

To continue in a new session: read `STATUS.md`, this file, `docs/BUILD_RULES.md` and
`docs/DECISIONS.md`, then carry on with the same rules.

---

## Round 10 record (kept for history)

Pull request 132 was merged on 28 November 2026 with its iOS journey failing. The fix passed
16 of 16 on pull request 133 (run 46106258647; `docs/evidence/builds/IOS_SIMULATOR.md`). Since
then, no pull request has been merged with a failing check.

---

## Round 4 record (kept for history)


**Round 4 (the polish) is complete** once pull request 40 merges: pull requests 37 to 40,
each squash-merged on green CI from the latest `main`. What was built and measured, and what
is left for the owner, is in `FINAL_REPORT.md` (section "Round 4"). The four phases:

1. `feat/fast-conversation` (R4-1): IRA's first words within 1.5 s and first sentence within
   3 s on 4 vCPU; the 162-turn evaluation re-run for every variant; `docs/MODEL_CHOICE.md`
   ("Round 4"), D-069 to D-071.
2. `fix/watch-design-renders` (R4-2): one product look (graphite case, coral Help button, the
   app's colours) across the Blender model, the eight renders, the turntable, the viewer and
   the browser watch; the exploded view in the right order with legible labels.
3. `feat/demo-film-polish` (R4-3): the film again at 1080p, 4 to 6 minutes, under 60 MB.
4. `docs/polish-final` (R4-4): the documents in line with the merged code; a dated round 4
   section in `FINAL_REPORT.md`; the truth check.

The state of each phase is in `STATUS.md` (table "Round 4"). To continue in a new session:
read `STATUS.md`, this file, `docs/BUILD_RULES.md` and `docs/DECISIONS.md`, then carry on with
the same rules.

---

## Round 3 record (kept for history)

**Round 3 (the completion run) is complete.** Phases 0 to 15 are merged (pull requests 20
to 35) and phase 16 is pull request 36, which merges on green CI. The state of every phase
is in `STATUS.md` (table "Round 3"); what was built, measured and left for the owner is in
`FINAL_REPORT.md` (section "Round 3").

Owner actions from round 3, in order of use:

1. Delete the merged branches `fix/remove-demo-state`, `fix/trustworthy-sos`,
   `fix/care-push-isolation`, `fix/responder-follow-up`, `feat/private-model`, `feat/own-models`,
   `feat/scheduled-care`, `feat/ira-personal`, `feat/watch-platform-layer`, `feat/hardware-blueprint`,
   `feat/one-mobile-app`, `feat/dashboard-care-record`, `feat/clean-product-ui`,
   `feat/founder-demo-data`, `feat/staging-proof-and-film`, `ci/cost-cuts` and, once pull
   request 36 is merged, `docs/truth-sweep-and-final` (this machine's network refuses branch
   deletes).
2. Read the Actions run for the push that merges pull request 36: it is the first run that
   can show the heavy jobs skipping on `main` for an identical tree (phase 15's rule, fixed in
   phase 16; `docs/evidence/ci/minutes.json`).
3. Build the two application images and start the stack with Caddy on a machine with a
   domain name (`docs/DEPLOY.md`); this machine could not build images, so staging ran
   everything the images run from the same files instead.
4. A hardware engineer verifies the rows of `docs/hardware/COMPONENTS.md` marked not verified
   (those manufacturers' sites refuse automated readers) and a regulatory adviser reviews
   `docs/hardware/BLUEPRINT.md` section 8 before any submission.
5. Decide the fate of `test_the_table_matches_a_fresh_scan_of_history` (D-004): bring the
   history-scanning script and the source project's history over, or retire the test.
6. Allow `api.figshare.com`, `ieee-dataport.org` and `www.kaggleusercontent.com` on the
   environment only if the original terms of UMAFall and FallAllD, the SisFall mirror or the
   Kaggle notebook output files are wanted; nothing shipped depends on them.
7. Then the "needs the owner" rows of `docs/READINESS.md`: devices, keys, reviews.

To continue in a new session: read `docs/progress/STATUS.md`, this file, `docs/BUILD_RULES.md`
and `docs/DECISIONS.md`, then carry on with the same rules.

---

## Round 2 record (kept for history)

**Round 2 is built.** Phases 1 to 4 are merged to `main` (pull requests 10 to 13). Phases 5
to 9 are open pull requests 14 to 18, each from `main`; `feat/final-readiness` (pull request
19) integrates all of them and is proved from a clean clone (`docs/READINESS.md`).

**State on 23 November 2026:** CI started again once the account's payment cleared (the
`startup_failure` runs from 21 November were GitHub refusing to start jobs after three
declined card payments, not the workflow and not the minutes). Pull requests 14 to 18 were
re-run, brought up to date with `main` one at a time, and squash-merged in order. One real
finding on the way: the runner image now ships the PostgreSQL 17 client, whose dump a 16
server refuses on restore; CI pins the 16 client and `deploy/backup.sh` refuses a dump tool
newer than the server (merged with pull request 16).

**Exact next step for the owner:**

1. Pull request 19 (this branch, updated from `main`) merges on green CI.
2. Delete the merged branches (the session could not); the list is in `FINAL_REPORT.md`.
3. Set the card as the default payment method on GitHub so the December charge does not
   stop CI again.
4. Then the "Needs the owner" list in `docs/READINESS.md`: devices, keys, reviews.

To continue in a new session: read `docs/progress/STATUS.md`, this file, `docs/BUILD_RULES.md`
and `docs/DECISIONS.md`, then carry on with the same rules.
