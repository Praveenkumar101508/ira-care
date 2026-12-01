# Evidence audit, round 13

The register has 67 verified requirements whose evidence files do not name their own ID.
That is not a fault in itself: most tests are named by behaviour. Each one was read against its
evidence here, lowest title-to-evidence word overlap first, to find links that do not show what
the title claims.

**Outcome:** no state changed. None of the 67 is unsupported. Five records had links corrected or added
(D3.a, D3.b, D3.c, D3.k, G2.j) and one claim was strengthened with a new test (C-21.c). Two limits
are now stated rather than implied (D3.c, F4.c).

Method: mechanical checks first (every referenced file exists; three refs name a job
or test function inside a file, and those exist), then each record by hand: the requirement's
title against the test names, assertions and recorded results.

| ID | Requirement | Verdict | What the evidence shows |
| --- | --- | --- | --- |
| D3.a | Dashboard overview of people, driven in a browser | Links corrected | The screenshot came from a scripted browser run; the staging browser run (`scripts/staging/clean_clone_proof.sh`) asserts the overview in the journey test (the added person appears in the people list), now linked with its recorded result (9 of 9 passed, 25 November). |
| D3.c | Dashboard alerts list and alert card | Links corrected, limit noted | The journey test asserts the alert card on the person's alerts tab (opened, answered, resolved); the organisation-wide /alerts page is only loaded and accessibility-checked in the browser, its content asserted by the unit test. |
| F2.b | Product conversation evaluation runner | Supported | The runner has its own unit test; the JSON is one run of it (fake model, which tests the runner, not a model). |
| J.b | Twelve-step browser demo re-run on the remediated stack, defects found and fixed | Supported | A recorded browser run (script, film) and the defects it found fixed in #64. |
| D3.h | Care plans as a separate, versioned object in the dashboard | Supported | Database tests for versioning and history; the dashboard editor in care_plan.test.tsx. |
| F5.b | Red-flag classifier heads trained and evaluated, kept off until they meet the bar | Supported | The evaluation file records the heads and the decision to keep them off; unit tests cover the loader. |
| G1.a | Stack from a clean clone: compose services, migrations, API, worker, dashboard, family app and the browser journey | Supported | The proof file lists every step from clone to the browser journey, all ok, at a named revision. |
| F3.g | Research-mode raw-PPG pipeline on recorded or simulated signals only (data contract, signal-quality rejection, learned selector, unavailable when it is unsure and classical only where it cannot run (D-094), confidence and provenance, care-manager endpoint and dashboard page), never stored and never reaching an alert | Supported | Database test that research readings are never stored or alerted; evaluations; route and dashboard tests. |
| F4.h | A wrist fall model on licensed data that loses no sensitivity against the rule detector ships in release builds | Supported | The held-out gate passed (sensitivity 0.763 against 0.617 for the rule, fewer alarms); release-build tests load the model. |
| F2.a | Care conversation model chosen by measurement (open models, local chain) | Supported | The measured chain and the decision document. |
| F5.a | Deterministic safety rules measured on the conversation evaluation set | Supported | The rules measured on the evaluation set, with the scenario tests. |
| G2.j | API resident memory grows no more than 5 % an hour over a complete 1-hour wall-clock soak with every other soak criterion met (the precondition of the 24-hour soak G2.e) | Links corrected | The 1-hour run (1.996 % an hour, every criterion met) is in WALLCLOCK_1H_ROUND9.md; its machine-readable summary is now linked. The database test linked before is the pool fix, not the soak. |
| C-22.a | Every person-scoped route is guarded (static check, D-076) | Supported | The static guard test is the claim itself; database tests show the refusals. |
| C-4.a | A doubtful or negative spoken answer never confirms a safety check; deadline unchanged (A4) | Supported | Test names and assertions match the title. |
| F4.b | Backend fall rules: countdown, SOS with location | Supported | Test names and assertions match the title. |
| F7.c | Activity model evaluated subject-independently | Supported | Leave-subject-out folds and per-subject results in the file. |
| F3.f | Learned heart-rate selector exported as plain JSON trees with a validated loader and a numpy-only evaluator that matches the trained model (not yet used by any product path) | Supported | Loader and evaluator tests against the trained model. |
| F4.c | Fall model trained and evaluated subject-independently on SisFall (research only) | Supported, licence noted | The evaluation file shows the subject-independent split. Research only: the copy used is an anonymous Zenodo re-upload marked CC BY 4.0 whose original terms are uncertain (`docs/DATASETS.md`), so the model is in no build of any kind (D-077, D-082) and SisFall is used for no new work, round 13 included. |
| D3.k | Staff roles care manager, carer and viewer: what each may do is served by /care/me/permissions and the dashboard shows only those actions | Links corrected | The dashboard half (a viewer is not offered visit actions; nothing is offered without the permissions answer) is person_roles.test.tsx, now linked. |
| C-1.c | For a dose the rules decide; the model and classifier can only make the answer more cautious, and said/dose/summary agree | Supported | Test names and assertions match the title. |
| C-21.c | Server kills the device token at unpair on every route and tells the circle once (migration 114) | Strengthened | The database test showed three routes refusing the token after unpair. A new static test checks that every /devices/me route authenticates through require_device, which accepts only a paired device, so "every route" is now checked rather than inferred. |
| D3.f | Audit trail of care actions | Supported | The static audit-coverage test plus the database tests that write the access log. |
| G3.b | Push adapter with receipts | Supported | Test names and assertions match the title. |
| F5.d | Round 9 scenario families (false reassurance, ambiguous and interrupted dose answers, repetition, help in an older person's idiom, disguised injection, privacy requests) with a hold-out set run once; the red-flag and dose rules extended for every development MUST case | Supported | Scenario tests and the development and hold-out runs. |
| C-3.b | Dose provenance (source, recorded_by) recorded and not claimable by a family member (A3d) | Supported | Test names and assertions match the title. |
| D3.b | Dashboard person record read in a coordinator's order, driven in a browser | Links corrected | The journey spec was linked; its recorded passing result now is too. |
| C-1.a | One conservative dose-answer reader (yes / later / skip / unclear) used by both check-ins and reminders | Supported | Test names and assertions match the title. |
| C-7.a | Only the wearer may talk as the person; family, carers, admins and other tenants are refused (A6) | Supported | Test names and assertions match the title. |
| F3.a | Classical heart-rate estimator with accelerometer suppression shipped in the backend | Supported | Test names and assertions match the title. |
| F4.a | Rule-based fall detector on the watch | Supported | Test names and assertions match the title. |
| F5.c | Ask-first rule: the person is asked before anyone is alerted, and only a clear OK resolves the question | Supported | Test names and assertions match the title. |
| F7.b | Activity model trained with a dated run | Supported | Test names and assertions match the title. |
| C-2.c | The medication-event route takes the source from the caller's role, never from the request (A3c) | Supported | Test names and assertions match the title. |
| F2.c | Previous QLoRA fine-tune evaluated against the base model (not adopted) | Supported | Evaluated and not adopted, as the title says. |
| F3.b | Leave-one-subject-out evaluation on all 15 PPG-DaLiA subjects | Supported | Test names and assertions match the title. |
| F6.e | Topic lists need the person's topics consent | Supported | Test names and assertions match the title. |
| J.a | Scripted night, fall and report scenarios re-run on the remediated stack against a real database | Supported | Test names and assertions match the title. |
| C-9.b | A queued message survives a crash; failures retry and are then recorded as failed; a slow provider holds up no one | Supported | Test names and assertions match the title. |
| C-24.c | Redis and database outages exercised end to end in a browser on staging | Supported | Test names and assertions match the title. |
| F7.j | No alert, escalation or check-in is raised from the activity estimate | Supported | Test names and assertions match the title. |
| G3.a | SMS and call provider adapter (Twilio) with delivery states | Supported | Test names and assertions match the title. |
| C-9.a | Concurrent dispatch workers send each message exactly once | Supported | Test names and assertions match the title. |
| D3.d | Scheduled visits: late and missed detection, visit record | Supported | Test names and assertions match the title. |
| F7.g | Activity ingestion, storage, consent check, retention and erasure on the server | Supported | Test names and assertions match the title. |
| G2.b | Backup and restore round trip keeps the security guarantees | Supported | Test names and assertions match the title. |
| F4.e | Wrist-specific fall model trained on commercially licensed wrist data | Supported | Test names and assertions match the title. |
| F6.d | Check-in answers kept out of the general memory store; old ones purged (migration 115) | Supported | Test names and assertions match the title. |
| C-8.a | Delivery states move forward only and say 'accepted', never 'delivered', until the provider reports it | Supported | Test names and assertions match the title. |
| C-24.b | Database outage: jobs survive, nothing is sent while down, alerts escalate once afterwards (E3, E4) | Supported | Test names and assertions match the title. |
| C-2.a | Check-in cycle writes a dose only to an unambiguous, bound medicine (REMEDIATION A3a) | Supported | Test names and assertions match the title. |
| C-2.b | A settled dose is not overwritten by a later 'not today' or a carer's different record (A3b) | Supported | Test names and assertions match the title. |
| C-22.b | All 62 person routes answer 404 for a person outside the caller's circle; lists show own people only | Supported | Test names and assertions match the title. |
| C-3.a | A check-in is bound to the dose it asked about (migration 112, A3e) | Supported | Test names and assertions match the title. |
| C-3.c | Dose corrections need a reason and keep the old values; UPDATE and DELETE refused to the app role (A3d) | Supported | Test names and assertions match the title. |
| C-8.b | Provider callbacks are accepted only with a valid Twilio signature; forged or other-message callbacks change nothing | Supported | Test names and assertions match the title. |
| C-8.c | Every delivery report is kept and an attempt is never rewritten | Supported | Test names and assertions match the title. |
| D2.a | Phone app: wearer, family and carer experiences from one app | Supported | Test names and assertions match the title. |
| D2.e | Family app: alerts and 'I'm on my way', driven in a browser | Supported | Test names and assertions match the title. |
| D2.g | Android native build of the phone app (APK / AAB) | Supported | Test names and assertions match the title. |
| D3.e | Daily carer report | Supported | Test names and assertions match the title. |
| E2.e | Boot animation specification | Supported | Test names and assertions match the title. |
| F6.a | A correction is kept and read back | Supported | Test names and assertions match the title. |
| F7.h | Daily and weekly activity trend for a person through the care API, person-level access only | Supported | Test names and assertions match the title. |
| G2.d | Behaviour under concurrency: ceilings hold, saturated pools shed load | Supported | Test names and assertions match the title. |
| J.d | The directive's 22-step care-journey demo, scripted end to end | Supported | Test names and assertions match the title. |
| J.g | Narrated film re-recorded on the remediated stack | Supported | Test names and assertions match the title. |
| K.b | Backend database suites on integrated main | Supported | Test names and assertions match the title. |
