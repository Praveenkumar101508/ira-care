# IRA CARE: architecture map for the safety audit

Written 11 December 2026 from the repository at `main` commit `d77b4c3`, by reading the code, not the
documents. It says where each safety function lives, which test proves it, and how the parts talk to
each other. The risk-by-risk judgement is in `docs/safety/RISK_AUDIT.md`. Paths are repository paths;
`watch` means `watch/app/src/main/java/care/ira/watch/`, `care` means `supracloud-jarvis/ira/care/`,
`tests` means `supracloud-jarvis/ira/tests/` (the repository has no top-level `tests/` folder).

## 1. The parts and how they talk

| Part | Where | Language, framework | Talks to |
|---|---|---|---|
| Watch app | `watch/` (one Gradle module `:app`, flavours `wearos` and `aosp`, source sets `spo2` / `nospo2`) | Kotlin, Jetpack Compose for Wear, WorkManager, TensorFlow Lite | The care API over HTTPS with an `X-Device-Token` header and an `X-Idempotency-Key` on every urgent event (`watch/api/CareApi.kt`) |
| Care API | `supracloud-jarvis/ira/care/` mounted by `supracloud-jarvis/ira/care/server.py` under `/api/v1/care` | Python, FastAPI, asyncpg | PostgreSQL 16 with forced row-level security, Redis (token revocation, rate limits are in-process), the local Ollama model server, the message providers |
| Worker | same code, `care/scheduler.py` (`care_checkins` and `care_monitoring` every 60 s, `care_reports` hourly, `care_retention` daily) | Python | PostgreSQL; the providers through `care/delivery.py` |
| Family phone app | `mobile/` | React Native, Expo | The care API with a bearer token; Expo push |
| Carer dashboard | `dashboard/` | Next.js, TypeScript | The care API with a bearer token and `X-Workspace-ID` |
| Database | `supracloud-jarvis/postgres/099_care_foundation.sql` to `126_care_device_health_report.sql`, down-migrations in `supracloud-jarvis/postgres/rollback/` | SQL | Every care table has `ENABLE` and `FORCE` row-level security on tenant and workspace |
| Model server | Ollama in `deploy/docker-compose.yml`, `IRA_CARE_MODEL` (`ollama` default, `fake`, `off`) | local only, never a hosted model (D-056) | Called by the check-in and talk code only; no alert path waits on it |
| Notification providers | `care/providers.py` (SMS, call, email, monitoring centre), `care/push.py` (Expo push) | Python | Default is log-only everywhere; Twilio, SMTP, the monitoring-centre webhook and Expo switch on only when their environment variables are set |
| Deployment | `deploy/docker-compose.yml`, Caddy for TLS, nightly encrypted backups (`deploy/backup.sh`, `deploy/restore.sh`) | Docker | One machine; not yet run on a rented server |
| Custom OS and hardware | `os/`, `hardware/` | AOSP overlays, ESP32 bench firmware | Paused (`docs/launch/FOUNDER_HANDOVER.md` §F); the OTA server side is `care/ota.py` |

The watch drives the conversation and the server keeps the clock (D-012): the watch polls
`GET /devices/me/checkins/due` every 60 s, posts answers, misses, falls and Help, and syncs a device
report (battery, on-wrist, app version, outbox depth) every `reading_upload_interval_s` (60 s default)
with a WorkManager safety net every 15 minutes. Urgent events are written to an on-disk outbox first
and replayed with backoff (5 s doubling to 5 min) until the server confirms them.

## 2. Where each safety function lives

| Function | Watch | Server | Phone and dashboard | Proof |
|---|---|---|---|---|
| Help (SOS) button | `watch/ui/WatchButtons.kt`, `watch/checkin/CheckinController.kt` (`helpPressed`), `watch/service/CareForegroundService.kt` (`RequestHelp`, 2 s location wait, outbox kind `help`) | `POST /devices/me/help` → `care/repository.py` `record_help_request`, kind `help_requested`, severity `sos`, escalates at once | Phone can also raise Help: `POST /people/{id}/help` | `CheckinControllerTest`, `OutboxTest`, `DegradedStorageTest`, `tests/tenancy/test_care_sos_db.py` |
| Fall detection | `watch/sensors/FallDetector.kt` (rule), `watch/sensors/RecoveringFallDetector.kt` with the pinned `fall_model.tflite` v3, `watch/checkin/FallCountdown.kt` ("Are you OK?", default 30 s, vibrates, auto-sends Help at zero), `watch/outbox/FallOutbox.kt` | `care/falls.py`: an `asking` alert with deadline `fall_countdown_s` + 10 s; `care/askfirst.py` promotes it to SOS when the deadline passes | Alert card words in `dashboard/src/lib/view.ts`, `mobile/src/model/alerts.ts` | `FallDetectorTest`, `FallCountdownTest`, `FallCountdownOverlapTest`, `tests/tenancy/test_care_fall_db.py`, `tests/tenancy/test_care_fall_overlap_db.py` |
| Check-ins | `watch/checkin/CheckinController.kt` (repeat 60 s, miss 120 s; safety question 20 s / 25 s) | `care/checkin_cycle.py` (every 15–20 min outside quiet hours 22:00–07:00, morning check at wake time + grace), `care/checkins.py` (question choice, answer reading) | "Check in now" on the person page | `tests/care/test_care_checkin_rules.py`, `tests/tenancy/test_care_checkins_db.py` |
| Reminders and medication | `watch/checkin/ReminderButtons.kt` (Done / Later / Skip) | `care/personal.py` (`care_reminders`, two-step dose confirmation, snooze 10 min, two asks then missed), `care/checkins.py` (`read_dose_answer`, only a clear yes records a dose), `care/repository.py` `write_medication_event` (unique dose per time, corrections kept) | Medication list and events on the person page | `tests/tenancy/test_care_safety_answers_db.py`, `tests/tenancy/test_care_reminder_buttons_db.py`, `tests/care/test_care_personal_rules.py` |
| Alert creation | — | `care/monitoring.py` (pure rules: no answer and no movement → SOS; three misses → urgent; off-wrist, low battery, no sync → notice), `care/escalation.py` `open_from_observation` (one open alert per kind) | — | `tests/care/test_care_monitoring_rules.py`, `tests/tenancy/test_care_escalation_db.py` |
| Escalation and acknowledgement | The wrist shows received / on the way / arrived / closed from `GET /devices/me/sos/stream` | `care/escalation.py`: tier 1 circle, tier 2 care organisation, tier 3 monitoring centre or "call 999 now" repeated every `ack_wait_minutes` (5) with no end; `POST /alerts/{id}/acknowledge` (`on_my_way`, `arrived`, `false_alarm`, …), `/resolve` needs an outcome; `care/followup.py` chases a responder who said "on my way" | `dashboard/src/components/AlertCard.tsx`, `mobile/src/screens/AlertsScreen.tsx` | `tests/tenancy/test_care_escalation_db.py`, `tests/tenancy/test_care_follow_up_db.py`, `dashboard/src/__tests__/alertcard.test.tsx` |
| Notifications | — | `care/delivery.py` (durable outbox, lease 2 min, 3 tries, exactly-once), `care/providers.py`, `care/push.py`; provider callbacks `POST /providers/twilio/status/...`, `/providers/arc/status/...`; emergency numbers refused | Push registration `mobile/src/push.ts`; delivery state on the alert card | `tests/tenancy/test_care_delivery_db.py`, `tests/care/test_care_delivery_rules.py`, `tests/care/test_care_monitoring_rules.py` (`test_the_system_never_dials_the_emergency_services`) |
| Heartbeat (device report) | `watch/service/SyncWorker.kt`, `CareForegroundService.mainLoop` | `POST /devices/me/report` → `care_devices.last_sync_at`; `no_sync` notice after `sync_alert_minutes` (30) | Stale watches on the overview; fleet page for operators | `CareApiTest`, `tests/care/test_care_monitoring_rules.py` |
| Battery and on-wrist | `watch/service/BatteryLevel.kt`; off-body sensor in both flavours (`HealthServicesSensorSource.kt`, `SensorManagerSensorSource.kt`) | `low_battery` notice at `battery_alert_percent` (15); `off_wrist` notice after 30 min, `off_wrist_night` after 60 min, `off_wrist_during_check` SOS | "battery N %" and the wrist state on the person page | `BatteryLevelTest`, `PlatformLayerTest`, `tests/tenancy/test_care_continuous_db.py` |
| Location | `watch/sensors/LocationSource.kt` (one fix per Help or fall, with accuracy) | `care/location.py` (`whereabouts`, at-home radius) | Map link and access notes on the alert | `LocationProviderOrderTest`, `tests/tenancy/test_care_location_db.py` |
| Conversation and guardrails | `watch/voice/` (Android speech recogniser, text only) | `care/conversation.py` (rules first, `RED_FLAGS`, the guard that refuses advice, diagnosis, promises and place claims; timeouts 8 s first token, 12 s first sentence; template fallback), `care/emergency_judge.py` (off), `care/classifier.py` (off), `care/listen.py` (server recogniser, off, audio in memory only) | Talk screen on the phone | `tests/care/test_care_advice_guard_corpus.py`, `tests/care/test_care_conversation_rules.py`, `tests/care/test_care_round10_rules.py`, `tests/care/eval/` |
| Authentication | Device token per watch (`require_device`) | `supracloud-jarvis/ira/auth/routes.py`: `POST /auth/cloud/login` (5/min, lockout), JWT 30 min + refresh 7 days, two-step sign-in (a time-based code) enrolled on the care server (`/auth/totp/*`) and required of care managers and deployment administrators after a grace (`supracloud-jarvis/ira/care/twostep.py`, D-159), step-up for deployment administrators (`supracloud-jarvis/ira/security/stepup.py`) | `dashboard/src/app/login/page.tsx` (code step), `dashboard/src/app/two-step/page.tsx`, `mobile/src/screens/LoginScreen.tsx` | `tests/tenancy/test_p205_mfa_enforcement.py`, `tests/tenancy/test_care_two_step_login_db.py`, `tests/test_step_up_authentication.py`, `tests/test_account_lockout.py` |
| Roles and permissions | — | `care/authz.py`: `workspace_admin`, `member`, `viewer`; read / act / manage levels; a non-manager sees only the people whose circle they are in (D-076); `person_guard` on every person route; forced RLS by tenant and workspace | UI reads `GET /me/permissions` | `tests/tenancy/test_care_person_access_db.py`, `tests/tenancy/test_care_isolation_rls.py`, `tests/care/test_care_person_guard.py` |
| Audit logging | — | `care/audit.py` → `care_access_log` (append-only by trigger; reads of health data, erasure); `operator_access_log`; `care_device_admin_events`; alert lifecycle in `care_alerts`, `care_alert_attempts`, `care_alert_attempt_events`, `care_acknowledgements` | `GET /people/{id}/access-log` (managers) | `tests/care/test_care_audit_coverage.py`, `tests/tenancy/test_care_isolation_rls.py` |
| Encryption | AES-256-GCM files with an Android Keystore key (`watch/storage/SecureFiles.kt`); no cleartext traffic in release | TLS by Caddy with HSTS; access notes sealed at field level (`care/accessnotes.py`); backups AES-256-CBC; database and volume encryption not configured | Dashboard CSP and headers in `dashboard/src/middleware.ts` | `SecureStorageTest`, `DegradedStorageTest`, `tests/readiness/test_watch_cleartext.py`, `dashboard/src/__tests__/csp.test.ts` |
| Backups | — | `deploy/backup.sh` nightly at `BACKUP_HOUR_UTC`, keep 14 days, `deploy/restore.sh`, optional off-site `deploy/offsite.sh` | — | CI step "Backup and restore round trip" in `.github/workflows/test.yml`, `tests/readiness/test_backup_restore.py` |
| Update and release | Play bundle from `.github/workflows/release-bundles.yml` (manual; debug-signed until a key exists); `app_version` in every report | `git pull; docker compose up -d --build` (`docs/DEPLOY.md` §7); OTA for the custom OS only (`care/ota.py`, staged by `rollout_percent`, never a lower index) | Operator "Updates" page lists versions in use | `tests/readiness/test_play_release.py`, `tests/care/test_ota.py` |
| Self-monitoring | — | `care/ops.py`: job heartbeats in `job_runs`, stale after 300 s; `/health`, `/health/jobs` (503 when paused); an SMS to `IRA_CARE_OPS_PHONE` only when the dashboard polls `/ops/status`, log-only by default | "Monitoring paused" banner | `tests/tenancy/test_care_continuous_db.py`, `tests/tenancy/test_care_outages_db.py` |

## 3. What runs without the model, the cloud or the network

- **Without the model:** Help, falls, check-in scheduling, misses, device rules, escalation and
  delivery call no model. Check-in answers are read by keyword rules first; the model can only add
  a help reading, never remove one (`care/conversation.py` `merge`). `IRA_CARE_MODEL=off` is the
  simple mode: templates only.
- **Without the server:** the watch keeps detecting falls and runs its own countdown; Help and fall
  events wait in the outbox on disk and are replayed; the face says "Offline: saving for later". The
  server opens a fall alert even when the watch was offline at the countdown
  (`tests/tenancy/test_care_fall_db.py`). There is no SMS or call from the watch itself.
- **Without the watch:** the server notices silence through `no_sync` (30 min, notice), the missed
  check-in path (SOS when there is no answer and no movement) and the morning check.

## 4. Known seams the audit leans on

- The two schedule sources for medication: `care_medications.times` feeds the rotating check-in
  question; `care_reminders` is a separate list created by talk, the API or the hydration routine.
- Notices (`notice` severity) are told to tier 1 once and never escalate; SOS and urgent alerts
  escalate through the tiers. Which kinds are notices decides who finds out about a dead battery or
  a silent watch.
- Pairing a watch (`care/repository.py` `create_device`, `pair_device`) does not read `care_consents`.
- The conversation prompt said "Never say you are a program" until D-160; it now says IRA is a computer
  helper when asked and never a person, the rules answer "who are you" themselves, and the guard refuses
  both unprompted machine talk (`care/conversation.py` `_SELF_AS_MACHINE`) and any claim to be a person
  or a relative (`_CLAIMS_TO_BE_HUMAN`).
- The ops alert is computed only when `GET /ops/status` is polled, and its repeat throttle lives in
  process memory.
