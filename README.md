# IRA CARE

IRA CARE is a companion for older people who live on their own. A watch worn all day runs IRA,
which starts short, warm conversations by itself (meals, medication, mood, plans), notices when
the person does not answer or does not move, and makes sure a real person is told and goes to
check. Family use a phone app; carers and care organisations use a web dashboard. Conversations
stay private unless the person agrees to share them.

IRA CARE is on the **non-medical** track (D-144): it does not diagnose, it does not give medical
advice, and it is never described as clinically validated.

## Where it stands (13 December 2026)

**Built and tested in software; not yet run on a real watch, and not yet hosted.**

- Every part has automated tests, run on every pull request: about 7,500 backend unit tests,
  3,200 database tests against real PostgreSQL with forced row-level security, 400 watch tests,
  250 dashboard tests and 150 phone-app tests, and journeys on the Wear OS, AOSP and Android phone
  emulators and the iOS simulator.
- The **safety and risk audit** (47 risks, R1 to R47) has been carried through to code. Today:
  **33 Handled, 11 Partly handled, 0 Missing**, 2 not a code issue and 1 needing a real watch.
  Every row, its proof and what is still open: [docs/safety/RISK_AUDIT.md](docs/safety/RISK_AUDIT.md);
  the ten end-to-end safety scenarios and what a founder should confirm:
  [docs/safety/SAFETY_REPORT.md](docs/safety/SAFETY_REPORT.md).
- Nothing has been tried on a Galaxy Watch, or with a real text-message, call or payment provider.
  What only the founders can do is listed below.

Further detail: [STATUS.md](STATUS.md) (what is proved, with the measures),
[docs/progress/STATUS.md](docs/progress/STATUS.md) (the build log, newest first),
[docs/READINESS.md](docs/READINESS.md) (every feature as works, needs hardware, or needs the owner)
and [docs/DECISIONS.md](docs/DECISIONS.md) (every decision, D-001 to D-170).

## How it keeps someone safe

- **Check-ins.** Every 15 to 20 minutes while the person is awake (outside quiet hours) the server
  schedules a short question. The watch speaks it, listens, asks again louder with vibration, and
  posts the answer or that nobody answered. A missed check-in leads to a check of the watch's own
  sensors.
- **Help.** The Help button asks "Do you need help?" for 10 seconds (each person's setting, 0 to
  30) and sends when nobody answers; Yes, or a second tap, sends at once. Only "No, I'm fine"
  cancels, and that is recorded with who and when. Spoken help, Help on a fall screen and a press
  during an open alert are never questioned (D-169).
- **Falls.** A suspected fall starts a countdown on the wrist ("Did you fall? Are you OK?"); no
  answer, or Help, opens an alert with the last known position. "I'm OK" is followed up later.
- **Silence.** A watch that goes quiet is an urgent "IRA is offline" alert; low battery, no
  network or no SIM, off the wrist at night and no movement all day are watched for too. Several
  watches in one home going quiet together is one alert (D-154, D-155, D-168).
- **Escalation.** An alert goes to the family and carer (push, text, call), then the care
  organisation, then shows "call 999 now" until somebody answers "I'm on my way". IRA never dials
  999 itself, and there is no monitoring-centre contract yet.
- **No signal.** Help and falls are kept on the watch and retried until the server has them, in
  order and with their original time. After 120 seconds the watch hands them to a fallback channel
  as well; today that channel only records it, and a real second route (an SMS) is a founder
  decision (D-170).
- **The Help button is tested.** Every 30 days, by day, the watch asks the person to press Help as
  a test. A test that is not passed is a notice to the circle (D-169).
- **Medication.** One schedule per medicine, asked once at the right local time (also across the
  clock change), and a dose is recorded as taken only once the person confirms it (D-158).

Readings, check-ins, alerts and medication answers feed a daily carer report and a weekly family
report, in summaries only.

## What is here

| Path | What it holds |
| --- | --- |
| `supracloud-jarvis/ira/care/` | The care server: people, circle, check-ins, alerts and escalation, falls, the Help confirm step and test, medication, consent, reports, retention, the access log, the conversation service, and the worker |
| `supracloud-jarvis/postgres/` | The database: the care chain is migrations `099` to `140`, every table scoped to a tenant and workspace with forced row-level security, each migration with a rollback script and a recorded hash |
| `watch/` | The watch app (Kotlin, Compose for Wear OS), in two builds: `wearos` for Wear OS watches and `aosp` for our own watch on plain Android. See [watch/README.md](watch/README.md) |
| `mobile/` | The family and patient phone app (Expo, TypeScript), Android and iOS. See [mobile/README.md](mobile/README.md) |
| `dashboard/` | The carer dashboard (Next.js, TypeScript). See [dashboard/README.md](dashboard/README.md) |
| `os/` and `hardware/` | The IRA CARE OS product layer (AOSP) and the bench prototypes. The OS image has not been built or booted |
| `deploy/` and [docs/DEPLOY.md](docs/DEPLOY.md) | Containers for the server, worker and dashboard, HTTPS, nightly encrypted backups with a restore proved in CI, and the guide for one UK-region machine |
| `scripts/` | The demo, the emulator journeys, the safety scenarios, CI helpers and the requirement measures |
| `docs/safety/` | The safety and risk audit, the safety report and the architecture map |
| `docs/compliance/`, `docs/legal/`, `docs/store/` | Intended purpose, clinical safety case and hazard log, DPIA, privacy notice and terms: all drafts for review by a qualified person |
| `docs/` | Product specification, build rules, decisions, evidence and progress reports |

The foundation under `supracloud-jarvis/` (conversation, memory, scheduler, notifier, logins and
roles, approval and privacy, multi-tenant isolation) comes from **IRA by SupraCloud**;
[docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md) shows how the care features sit on it.

The conversation runs on two free open-weight models served on the same machine (`gemma4:e4b`,
then `gemma4:e2b`), with set questions as the last fallback ([docs/MODEL_CHOICE.md](docs/MODEL_CHOICE.md)).
No hosted model API is used. The model only chooses words: help requests, falls and every safety
decision are handled by rules, never by the model.

## Running the tests

Backend (Python 3.12):

```bash
cd supracloud-jarvis/ira
python3.12 -m venv ../.venv
../.venv/bin/pip install -r requirements-test.txt
../.venv/bin/python -m pytest -q
```

The database suites need PostgreSQL 16 with pgvector, the roles from
`supracloud-jarvis/postgres/provisioning/001_database_roles.sql`, the migrations applied with
`python -m scripts.migrate apply` as `ira_migrator`, and `IRA_TEST_DATABASE_DSN` (as `ira_app`)
and `IRA_TEST_ADMIN_DSN` (as `postgres`) set. `.github/workflows/test.yml` shows the exact steps.

Watch, dashboard and phone app:

```bash
cd watch && ./gradlew assembleWearosDebug assembleAospDebug testWearosDebugUnitTest testAospDebugUnitTest
cd dashboard && npm ci && npm run typecheck && npm test
cd mobile && npm ci && npm run typecheck && npm test
```

How to work on the code, and the rules every change follows: [CONTRIBUTING.md](CONTRIBUTING.md).
How to report a security problem: [SECURITY.md](SECURITY.md).

## What only the founders can do

- Test on a **real watch** (a Galaxy Watch with LTE) and a real phone: the Help question, the
  fall countdown, speech and battery life have only run on emulators.
- Choose a **second route for Help** when there is no data signal: an SMS needs a SIM in the watch,
  a number and a decision on cost.
- Provide **text and call provider** keys (the adapter stays off without them) and a
  **monitoring-centre** contract for the last tier.
- Get the **clinical safety case** reviewed by a qualified clinical safety officer, and regulatory
  advice before sale.
- Apply the **branch ruleset** on `main` so GitHub enforces the safety reviews
  ([docs/security/BRANCH_PROTECTION_PROPOSAL.md](docs/security/BRANCH_PROTECTION_PROPOSAL.md)).
- Approve any **spending**: a server, a 24-hour soak, a penetration test.

The full list, and what each item waits for: [docs/launch/FOUNDER_HANDOVER.md](docs/launch/FOUNDER_HANDOVER.md)
and [docs/progress/OPEN_ITEMS.md](docs/progress/OPEN_ITEMS.md).

## The team

IRA CARE is built by three people, each owning their part of the work:

- **Praveen Kamineti** ([@Praveenkumar101508](https://github.com/Praveenkumar101508)): the product
  and its architecture; the watch, phone and dashboard apps; the conversation and fall models; the
  OS layer and the bench prototypes; and the watch-side safety fixes: the watch's own reports, the
  Help confirm step and test, and the fallback channel.
- **Sravani Perni** ([@sravaniperni](https://github.com/sravaniperni)): the safety and risk audit
  and the safety report with its ten end-to-end scenarios; and trust: consent before monitoring,
  two-step sign-in, the tamper-evident access log, release safety and the safety gate, incident
  reports and the heart-rate rule.
- **Uday Kumar Dandaveni** ([@UdayKumar08](https://github.com/UdayKumar08)): the safety engine:
  offline and battery alerts with an independent watchdog, fall follow-up and inactivity,
  escalation and proved contacts, the medication schedule, distress and unclear speech, model
  health, and the emulator journeys.

## Licence

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
