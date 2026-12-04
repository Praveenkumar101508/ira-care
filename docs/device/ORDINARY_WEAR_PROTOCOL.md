# Ordinary-wear protocol for the stand-in watch (Samsung Galaxy Watch 4)

**Frozen on 3 December 2026, before any wearing day is recorded under it.** This extends the one-day device
checklist (`GALAXY_WATCH4_TEST_GUIDE.md`, items D14 and D15) to several ordinary days, and fixes in advance what is
counted, how it is scored and what it may be called. Nothing here changes once a day has been recorded; a change
is a new protocol version with a new date.

## What it measures, and what it cannot

Ordinary wear gives evidence of **false alarms, reliability and battery** on a physical wrist. It gives **no
evidence of fall sensitivity**: nobody falls, nothing is dropped, and a day without a fall says nothing about a day
with one. Fall sensitivity remains the laboratory datasets' evidence (`docs/ai/fall/`) and, later, controlled
physical fall testing with suitable equipment and safeguards, which is a separate requirement.

- **Never fall on purpose. Never drop, throw or strike the watch.** Software-pathway checks use the synthetic
  broadcasts of items D7, D8 and D18, which run the detector and countdown on replayed traces.
- **The experimental app is not emergency protection.** The wearer keeps whatever means of calling for help they
  already have. The test server uses fictional care records and the providers that log instead of sending.

## Setup (once per protocol run)

1. Install the debug build and pair it to the test server (guide sections 1 to 3).
2. Start diagnostics (guide item D1). This clears the wear-event record and starts the 15-minute battery sampler.
   The start time is the protocol's start.
3. Record `watch_model`, `wear_os_version`, `app_build` and the test-server run in the results file.

## Each wearing day

Wear the watch unplugged through an ordinary day, from getting dressed to bedtime. Charge overnight (the sampler
records charging and excludes it from the drain). Do nothing for the test except:

- answer check-ins when asked, as you normally would;
- if the watch asks "did you fall?" in ordinary life, answer truthfully ("I'm OK", or tap it) and note the time
  and what you were doing in the day's row (a false alarm's cause is the most useful thing recorded here);
- note any time the watch was off the wrist for more than 15 minutes, with the reason.

At bedtime, run the diagnostics report (guide item D16) and keep the file: `ira_diagnostics_<time>.json`. Its
`wear_events` section carries the day's counts since the protocol started.

## What the report counts (`wear_events`, report version 2)

| Field | Meaning | Source |
| --- | --- | --- |
| `suspectedFalls` | the detector raised and a countdown started | `WearEvents.SUSPECTED_FALL` at `ReportFallStarted` |
| `countdownsCancelled` | the wearer answered or tapped and the countdown stopped | `COUNTDOWN_CANCELLED` at `ReportFallOk` |
| `fallsEscalated` | a countdown reached zero and a help request was sent | `FALL_ESCALATED` |
| `helpPressed` | Help pressed or asked for by voice (not from a countdown) | `HELP_PRESSED` |
| `urgentDelivered`, `urgentWaiting` | urgent events the server acknowledged; events left waiting for a connection | the outbox drain |
| `serviceStarts` | the care service started (first start, reboots, restarts after a kill) | `SERVICE_STARTED` |
| `wearingHours`, `dataGaps`, `dataGapHours` | elapsed time less gaps over 45 minutes between battery samples (watch off, app not running) | the sampler |
| `suspectedFallsPerWearingHour`, `suspectedFallsPerDay`, `fallsEscalatedPerDay` | the rates the scoring uses | derived |

Only the kind of event and its time are recorded: no sensor reading, position, words or name
(`watch/app/src/main/java/care/ira/watch/core/WearEvents.kt`; the sink exists in debug builds only).

## Scoring (fixed now)

Each is reported as measured; the criteria say what the number means, not whether the product is accepted.

| Measure | Reported as | Reading |
| --- | --- | --- |
| False alarms | `suspectedFalls` with the wearer's note for each, per wearing hour and per day | the laboratory comparison is the shipped v3's alarms per hour on the datasets (`docs/evaluation/EVALUATION_ANALYSIS.md`); a physical day is a different thing and is reported beside them, not pooled |
| False alerts reaching a carer | `fallsEscalated` not caused by a fall | each one is a defect to read: countdown length, speech, or detection |
| Cancellations | `countdownsCancelled` / `suspectedFalls`, split by voice and tap from the server's incident records | whether the wearer could stop a wrong alarm |
| Reliability | `serviceStarts` beyond the first and reboots; `background_kills_since_start`; `dataGaps` | a day should show 0 background kills and 0 unexplained gaps |
| Delivery | `urgentWaiting` against `urgentDelivered`; the dashboard's incident times | an event left waiting at bedtime is a failure of the day |
| Battery | `battery_drain.per_hour`, start and end percentages | 6 % an hour or less lasts a 16-hour day (guide item D15) |

Minimum record for a result: **three wearing days of at least 12 wearing hours each.** Fewer days are reported as
a partial record.

## What the result may be called

- "Stand-in device: Samsung Galaxy Watch 4 (SM-R8xx), Wear OS, ordinary wear, N days", with the counts.
- Evidence for D1.j (watch app on a physical watch) and F7.k as a stand-in battery figure, under the guide's
  rules (section 6). **Not** evidence of fall sensitivity, not IRA watch validation, not a clinical pilot.

## Results file

Copy `docs/evidence/device/WEAR_RESULTS_TEMPLATE.json`, one entry per wearing day, and attach each day's
diagnostics file. Filed as `docs/evidence/device/galaxy_watch4_wear_<start-date>/`.
