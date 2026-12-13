# IRA CARE: Status

**What is built, how it is proved, and what is not** (updated 13 December 2026, after the safety and risk audit). Nothing
here is rounded up. The measures come from `scripts/completion_summary.py` over the requirements
register (`docs/progress/requirements.json`), run on 13 December 2026. Further detail:

- the safety and risk audit (R1 to R47) and its fixes, D-154 to D-170: [docs/safety/RISK_AUDIT.md](docs/safety/RISK_AUDIT.md)
  (33 Handled, 11 Partly handled, 0 Missing, 2 not a code issue, 1 needing a real watch) and
  [docs/safety/SAFETY_REPORT.md](docs/safety/SAFETY_REPORT.md) (the ten end-to-end safety scenarios);
- what each open item waits for: [docs/progress/OPEN_ITEMS.md](docs/progress/OPEN_ITEMS.md)
  (generated from the register);
- the closure report of the final completion programme: [docs/progress/CLOSURE_REPORT_2026-12-11.md](docs/progress/CLOSURE_REPORT_2026-12-11.md); what every outstanding requirement waits for: [docs/progress/REQUIREMENTS_RECONCILIATION_2026-12-11.md](docs/progress/REQUIREMENTS_RECONCILIATION_2026-12-11.md); what only the founders can do: [docs/launch/FOUNDER_HANDOVER.md](docs/launch/FOUNDER_HANDOVER.md);
- the round-11 report: [docs/progress/ROUND11_REPORT.md](docs/progress/ROUND11_REPORT.md);
- every decision: [docs/DECISIONS.md](docs/DECISIONS.md);
- technology readiness per part, with the EU definitions and the gap to each next level:
  [docs/trl/TRL_ASSESSMENT.md](docs/trl/TRL_ASSESSMENT.md); the 12-month roadmap, evidence index
  and budget inputs: [docs/endorsement/](docs/endorsement/); the pilot pack: [docs/pilot/](docs/pilot/).

## The measures

| Measure | Now |
| --- | --- |
| Hardware-independent software implementation | 184 / 200, 92.0 % |
| Hardware-independent software acceptance | 183 / 200, 91.5 % |
| Software verification (integration evidence: database, browser, emulator, model evaluation, device) | 143 / 215, 66.5 % |
| AI development (accepted) | 44 / 51, 86.3 % |
| OS development (accepted, hardware-independent) | 19 / 29, 65.5 % |
| Hardware integration | 0 / 14 |
| External and commercial readiness | 3 / 34, 8.8 % |
| Completed requirements (accepted or better) | 186 / 263 |

## What runs, and where it was proved

| Part | State | Proof |
| --- | --- | --- |
| Care backend (people, circle, check-ins, alerts and SOS tiers, medication, reports, consent, retention, audit) | Built, tested | about 5,800 unit and 4,500 database tests against a real PostgreSQL with forced row-level security |
| Wear OS watch app | Runs on the emulator | the care journey on GitHub's runner: medication, check-in, fall countdown, Help, offline queue, reboot, permissions, storage, server errors with retries at 5.0, 10.0 and 20.0 s (C-20.b, pull request 138), crash, unpair and pair again, accessibility (`docs/evidence/emulator/WEAR_EMULATOR_JOURNEY.md`) |
| Family phone app, Android | Runs on the emulator | the authenticated journey, 18 of 18 (run 45990580023; again on run 46100618011 with the Talk-only-for-the-wearer checks) |
| Family phone app, in a browser | Runs (its web build) | the stale-wrist rule (after a fix), reminders, visits, appearance across devices and an expired sign-in renewed, 5 of 5 (`docs/evidence/browser/ROUND10_PHONE_WEB.md`) |
| Family phone app, iOS | Runs in the simulator | the authenticated journey, 16 of 16 (run 46106258647): sign-in, record, plan, Help acknowledged, appearance across a restart, offline and recovery, secure sign-out, the wearer's Talk, the carer's home (`docs/evidence/builds/IOS_SIMULATOR.md`) |
| Carer dashboard | Runs in a browser | the deployment-administration journey, 4 of 4 in Chromium against a running server (`docs/evidence/browser/DEPLOYMENT_ADMIN_BROWSER.md`); demo pages refused in production, the monitoring-paused warning, wrist status never guessed, unavailable measurements refused, an expired sign-in renewed, an axe accessibility check of six pages and their contrast in light, dark and high-contrast appearances, the activity trend only under consent, 8 of 8, after fixing unnamed form controls and colour-only links the check found (`docs/evidence/browser/ROUND10_VERIFICATION_BROWSER.md`) |
| Step-up authentication for deployment administrators | Built, verified | database and browser tests, including the two-person factory reset |
| Server memory over time | 1-hour soak passes (1.996 % an hour against 5 %) | `docs/evidence/soak/WALLCLOCK_1H_ROUND9.md`; a 5.5-hour run is available on a free runner (`.github/workflows/soak.yml`) |
| IRA conversation and safety rules | Built, measured with the real model | real `gemma4:e4b`: 162-turn set 147 of 162, held-out G 30 of 40; in new words, rules alone catch 74 of 119 emergencies, rules plus the semantic head (off, a clinical safety officer's decision) 117 of 119 (`docs/ai/conversation/ROUND11_CONVERSATION.md`) |
| Fall detection on the watch (low-impact setting, D-115) | Shipped model v3 (trained on BITS-2 and UCI HAR) | on UMAFall v8, a set nothing was tuned on: 200 of 208 falls, 52 of 538 daily trials alarmed, clapping 37 of 42 (`docs/ai/fall/UMAFALL_EVAL.md`); the optional confirmation stage **failed** its gate and stays off (D-110) |
| Licence registers | Re-read at source | 45 sources agree, none differ (`docs/legal/LICENCE_SOURCE_CHECK.md`); non-commercial weights refused in the commercial edition (D-109) |
| Operations runbooks | Drilled | the worker-stopped and key-rotation sections run against the production server and worker, 10 of 10, after making the deployment's backups private (`docs/evidence/ops/DRILLS_ROUND10.md`) |
| Safety and risk audit (47 risks) | Carried through to code; 33 Handled, 11 Partly handled, 0 Missing | every row with its code and test in `docs/safety/RISK_AUDIT.md`; the ten end-to-end safety scenarios run as database tests (`tests/tenancy/test_care_safety_scenarios_db.py`); **none of it has run on a real watch** |
| IRA CARE OS (AOSP product layer) | Host-checked; boot animation shown on an emulator | 76 host tests; the boot animation drawn by Android's own player (`docs/evidence/os/BOOT_ANIMATION_EMULATOR_RUN.md`); **the IRA image has not been built or booted** |

## Not done, and why

What to ask for, from whom, for each item below: `docs/progress/RESOURCE_REQUESTS.md`.


- **The 24-hour soak (G2.e):** a free runner stops a job at 6 hours and the build container stops
  its daemons when idle; it needs a Linux server that stays up for a day. The owner's personal Mac
  is ruled out for all testing (storage).
- **The OS image (E2.h onwards):** needs a Linux host with about 64 GB of memory, 400 GB of disk
  and KVM.
- **Physical devices:** a watch and a phone for about ten items (speech, Keystore, screen readers,
  battery).
- **Datasets:** permission replies (KFall, FallAllD, WEDA-FALL). SisFall is in use since 3 December
  (`docs/evaluation/SISFALL_EXPERIMENTS.md`). The older-speaker speech
  test ran on a CC0 mirror of Common Voice 17.0 (6.93 % word error rate at 60 and over); a Mozilla
  Data Collective account is optional now.
- **Accounts and keys:** signing keys, Google Play and Apple developer accounts.
- **Reviewers:** clinical safety, data protection and legal sign-off of the written documents.
- **Money:** hosting, providers, a monitoring centre and hardware; nothing has been bought.
- **No text messages or calls are sent:** the providers log until keys are configured.
