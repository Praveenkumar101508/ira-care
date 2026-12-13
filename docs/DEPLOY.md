# Deploying IRA CARE on one machine

A step-by-step guide for a single virtual machine in a UK region. Nothing in this
repository creates a cloud account or a resource; you do each step yourself, and every
step is reversible. Ready to host is not hosted: this has been built and checked locally
(the backup and restore cycle runs in CI), **not yet run on a rented machine**.

## 1. The machine

- Ubuntu 24.04 LTS, **4 vCPU, 16 GB memory, 80 GB disk**, in a UK region of the provider you
  choose. Open ports 22 (SSH, your address only), 80 and 443. The memory and the disk are
  for the conversation model: IRA's words come from two free open-weight models served by
  Ollama on this machine (`gemma4:e4b`, 6.6 GB on disk, about 7 GB of memory when loaded;
  `gemma4:e2b`, 4.6 GB on disk, loaded only when the chain falls back, one at a time;
  docs/MODEL_CHOICE.md has the measured quality and speed on 4 CPU cores: the first words at
  once, the model's first sentence 3.5 to 5.5 s on a whole talk turn).
  A GPU is not needed; one makes replies faster.
- A DNS name (for example `care.example.org`) pointing at the machine's address. Caddy
  obtains the HTTPS certificate for that name by itself once port 80 is reachable.
- Install Docker Engine and the compose plugin from Docker's own repository (`docker
  --version` and `docker compose version` both answer).
- Data stays on the machine: PostgreSQL, Redis, the ledger journal and the backups are
  Docker volumes on its disk. Choosing a UK region keeps the data in the UK; nothing in the
  stack sends it elsewhere unless you configure an SMS, mail or payment provider.
- **Encryption at rest is a precondition, not a default.** The stack does not encrypt the
  database or the Redis volume itself: access notes are sealed per row and the backups are
  encrypted, the rest is plain on the disk. Before the deployment holds real people's data,
  turn on the provider's disk or volume encryption for the machine (every UK region of the
  usual providers offers it), or put the Docker data directory on an encrypted volume (LUKS).
  Record which you chose in your deployment notes; `docs/compliance/DTAC_ANSWERS.md` says
  this is the operator's choice, and a pilot without it should not start (safety audit R34).

### With a GPU

With an NVIDIA GPU of 16 GB or more (for example a dedicated server with an RTX 4000 SFF Praveen
20 GB, or a cloud instance with an L4 24 GB; prices with sources in `docs/MODEL_CHOICE.md`),
IRA uses the larger model that reads check-in answers best, `gemma4:12b`, with `gemma4:e4b`
loaded beside it, and the model's part of a turn takes about a second instead of several
(measured on Kaggle's Tesla T4: `docs/MODEL_CHOICE.md`, "The GPU profile"; D-074).

1. Install the NVIDIA driver for the card, then the NVIDIA Container Toolkit
   (https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html),
   and restart Docker. `docker run --rm --gpus all ubuntu nvidia-smi` must list the card.
2. Start the stack with the GPU file added to every compose command:

   ```bash
   docker compose -f deploy/docker-compose.yml -f deploy/compose.gpu.yml --env-file deploy/.env up -d --build
   ```

   The model server then uses the GPU and keeps both models loaded
   (`OLLAMA_MAX_LOADED_MODELS=2`); `ollama-pull` fetches `gemma4:12b` (about 8 GB) and
   `gemma4:e4b`. The models are chosen by `IRA_CARE_GPU_MODEL_PRIMARY` and
   `IRA_CARE_GPU_MODEL_SECONDARY` in `deploy/.env`, so the CPU settings stay as they are.
3. Check: `docker compose exec ollama ollama ps` lists both models with `100% GPU`.

Without `deploy/compose.gpu.yml` the stack runs on the CPU exactly as above. Kaggle's free
GPU was used to measure this profile, not to run it: a Kaggle session ends after hours, has
a weekly quota and accepts no connections from the watch or the apps, and the conversations
must stay on the care team's own machine.

## 2. Get the code

```bash
git clone <your copy of this repository> ira-care
cd ira-care/deploy
cp .env.example .env
```

## 3. Fill in `deploy/.env`

| Variable | What it is | How to set it |
| --- | --- | --- |
| `IRA_CARE_DOMAIN` | The DNS name of the machine. Caddy serves HTTPS for it and links in messages point at it. | `care.example.org` |
| `IRA_ENVIRONMENT` | `production`, `staging` or `development`. Test payments are refused in the first two. | `production` |
| `POSTGRES_DB` | The database name. | `ira_care` |
| `POSTGRES_SUPERUSER_PASSWORD` | The database's own superuser, used by the first-run role script and the backup job. | `python3 -c "import secrets;print(secrets.token_urlsafe(32))"` |
| `IRA_APP_PASSWORD` | The runtime roles `ira_app` and `ira_worker`; everything they read is under row-level security. | as above |
| `IRA_MIGRATOR_PASSWORD` | `ira_migrator`, which applies the migration chain. | as above |
| `REDIS_PASSWORD` | Redis asks for it (`requirepass`); the care server and worker send it. Redis holds sign-in lockout counters, rate limits and live state, so it is not left open on the compose network. | as above |
| `IRA_MIGRATE_ON_START` | The migration tool refuses a staging or production database unless the person running it is authorised. `true` says that person is you, the operator, and the server applies the chain each time it starts; `false` leaves the database alone and you run `docker compose run --rm api migrate` when you choose. | `true` |
| `IRA_SECRET_KEY` | Signs sessions and tokens. Changing it signs everyone out. | as above |
| `IRA_ADMIN_PASSWORD` | The private edition's owner account. Required by the settings even in the cloud edition; not used for care sign-in. | as above |
| `IRA_CONNECTOR_ENCRYPTION_KEY` | 32 random bytes, base64. Seals the access notes (and connector credentials). Losing it loses the notes. | `python3 -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"` |
| `IRA_CARE_MODEL` | `ollama` (the default: the two free open-weight models served on this machine, then the set questions), `off` (templates only) or `fake` (demos and CI). There is no hosted model API in this product. | leave unset |
| `IRA_CARE_CLASSIFIER` | `on` runs the small trained answer classifier on the CPU beside the keyword rules and the model; it may only add a signal, never remove one. Default `off`: on the 150-turn eval it equalled the rules (docs/evidence/training/classifier_eval.json). | `off` |
| `IRA_CARE_EMERGENCY_JUDGE` | The emergency judge (D-117): the conversation model asked whether what the person said may need urgent help now. `shadow` runs it alongside the reply and only records the outcome; `on` lets an urgent answer add the ask-first red flag. It never removes or delays a keyword-rule red flag, never delays the reply, and a timeout, failure or full queue changes nothing. **Switching it on is the clinical safety officer's decision (I.j)**; on one shared CPU it times out under load (`docs/ai/conversation/ROUND12_LOAD.md`), so give it its own capacity first. Bounds: `IRA_CARE_JUDGE_BUDGET_S` (6), `IRA_CARE_JUDGE_MAX_CONCURRENT` (1), `IRA_CARE_JUDGE_MAX_WAITING` (4). | `off` |
| `IRA_CARE_TALK_HEAD_ROLE` | What the talk red-flag head does when the classifier is on (D-126). `act`: its red flag asks the person first by itself. `gate`: it never asks by itself and only decides whether the emergency judge is asked, which halved the judge's calls on sets L and M for one lost emergency of 60 (`docs/ai/conversation/ROUND13_SAFETY_LAYERS.md`). Without a head reading the judge is asked on every turn. **The clinical safety officer's decision**, with the judge. | `act` |
| `IRA_CARE_TALK_GATE_THRESHOLD` | The head's threshold when its role is `gate` (round 14, `docs/ai/conversation/ROUND14_SAFETY_GATE.md`). A gate's job is recall, so it may sit below the head's acting threshold: on sets L and M the acting threshold (0.21) as the gate lost one emergency of 60, and 0.11 lost none for 40 judge calls in 120 instead of 34. Unset: the head's own threshold, as in round 13. A value above the head's own is capped at it; ignored when the role is `act`. **The clinical safety officer's decision.** | unset |
| `IRA_CARE_MODEL_PRIMARY`, `IRA_CARE_MODEL_SECONDARY` | The chain: the chosen model, then the second. `docs/MODEL_CHOICE.md` says why these two. The `ollama-pull` service pulls them on first start. | `gemma4:e4b`, `gemma4:e2b` |
| `IRA_CARE_MODEL_KEEP_ALIVE`, `IRA_CARE_MODEL_NUM_CTX`, `IRA_CARE_MODEL_THREADS` | How long Ollama keeps the model loaded after a turn (the worker's `care_model_warm` job touches it every ten minutes, so it never unloads while the worker runs), the context window a turn is given, and the thread count (unset: Ollama's choice). Round 4, D-069. | `30m`, `1024`, unset |
| `IRA_CARE_INSTANT_ACK` | The short line the rules speak at once ("I see, Praveen.") while the model composes the reply (D-070). `off` to silence it. | `on` |
| `IRA_CARE_HEART_RATE_RULE` | The lock on the carer's heart-rate range rule (`docs/compliance/BORDERLINE_FEATURES.md` section 1). Unset or empty is **locked, in every deployment** (D-163): no heart-rate range can be set, a range already stored drives nothing and is hidden, the watch is told there is none, and the dashboard shows that the rule is switched off. `carer` lets a carer set a range and runs the rule, but only together with `IRA_CARE_HEART_RATE_RULE_DECISION`; `carer` alone stays locked. `locked` locks whatever else is set. Any other value (a typo) locks. Help, falls, missed check-ins and the readings themselves are unaffected. | leave unset until the regulatory adviser's decision is recorded |
| `IRA_CARE_HEART_RATE_RULE_DECISION` | The reference of the recorded decision that unlocked the rule (a `D-` number in `docs/DECISIONS.md`). Required beside `carer`; blank is no decision. Logged in the reason the server gives for running the rule. | empty |
| `IRA_CARE_DEPLOYMENT` | Empty or `standard`, or `pilot` (anything else is read as a pilot). Since D-163 it no longer changes the heart-rate lock, which is the default everywhere; it names the kind of deployment in the lock's log line and in `docs/compliance/PILOT_PROTOCOL.md`. | empty, or `pilot` for a pilot server |
| `IRA_CARE_OPS_PHONE` | Who is texted when the care jobs stop, alert messages are not getting out, or the API's error rate is high (D-154). Log-only until an SMS provider is configured. **Unset means nobody is texted**: the page goes to the on-call provider below alone and the record says "no ops phone configured". No number is ever invented. | your on-call number |
| `IRA_CARE_ONCALL_WEBHOOK_URL`, `IRA_CARE_ONCALL_SECRET` | The on-call pager (D-154): a signed HTTPS request per page from the watchdog, with an idempotency key so one condition opens one incident. On only when both are set and the address is `https://`; otherwise log-only. No paging service is contracted: this is the interface one would plug into. | empty until you have one |
| `IRA_CARE_WATCHDOG_IN_API` | The API process runs the watchdog pass every 60 s itself (D-154), so the worker is watched by a process that is not the worker and no browser needs to be open. The worker runs the same pass as its `care_watchdog` job. | `true` |
| `IRA_CARE_ERROR_RATE_ALERT_PER_MIN` | 5xx responses in one minute, counted by the API process, at or above which the watchdog pages. | `10` |
| `IRA_CARE_MODEL_DOWN_ALERT_CALLS`, `IRA_CARE_MODEL_DOWN_ALERT_MINUTES` | The conversation model is **down** (R3, D-162) when this many calls to it in a row have failed and the first of them was at least this many minutes ago with no success since; the watchdog then pages, and the page says people are getting the set wording meanwhile. One failure never pages. A missing or zero value is the default (there is no off: `IRA_CARE_MODEL=off` is the way to run without a model). | `3`, `15` |
| `IRA_CARE_INCIDENT_EVENT_WINDOW_S` | How far either side of an alert (seconds, 0 to 86400) the incident report (D-164) looks for what the watch sent that does not name the alert: a fall, an answer, a Help press without its key. | `600` |
| `IRA_CARE_RELEASE_SILENT_THRESHOLD`, `IRA_CARE_RELEASE_SILENT_WINDOW_S` | A new watch-app version going quiet (R2, D-165): more than this many watches on one version silent within this many seconds of first reporting it raises `new_version_silent_watches` on the ops status and the Updates page, the signal to halt the rollout (`docs/ops/RELEASE_AND_ROLLBACK.md`). | `2`, `7200` |
| `IRA_BUILD_SHA` | The commit the running image was built from; `/health` reports it as `git_sha` next to `version` (the VERSION file). Set by the release step. | unset |
| `IRA_CARE_FLEET_OFFLINE_THRESHOLD`, `IRA_CARE_FLEET_OFFLINE_WINDOW_MINUTES` | Several watches in one workspace going quiet together (R18, D-154): this many watches, already past their own offline limit, that went quiet within this many minutes of each other open one urgent `fleet_offline` alert for the workspace (threshold floor 2). | `3`, `15` |
| `IRA_CARE_SMS_PROVIDER` | `log` or `twilio`. The adapter never dials emergency numbers. | `log` until you have keys |
| `IRA_CARE_VERIFY_CODE_MINUTES` | How long the six-digit code texted to a circle contact stays good (D-156): 5 to 60. The code is never stored in clear and never shown; a wrong, old or spent code is refused. | `15` |
| `IRA_CARE_PUSH_PROVIDER` | `log` or `expo`. Care alerts and reports are pushed only to the phones registered by the members of that person's circle (`care_push_tokens`), never to every phone the server knows. Expo's push service is free; `IRA_CARE_EXPO_ACCESS_TOKEN` is optional (Expo's "enhanced security" setting). | `expo` once the family app is installed on phones |
| `IRA_MAIL_TRANSPORT` | `null`, `console` or `smtp`. Sign-up confirmations and invitations go this way. With `smtp`, also set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`. | `null` until you have a mail account |
| `IRA_CLOUD_REGISTRATION_ENABLED` | `true` opens `/care/signup`. | `false` until you are ready |
| `IRA_PAYMENT_PROVIDER` | Empty (off), `test` (development only) or `stripe` (needs `IRA_STRIPE_SECRET_KEY` and `IRA_STRIPE_WEBHOOK_SECRET`). The care plans carry no price until you set one. | empty |
| `BACKUP_PASSPHRASE` | Encrypts the nightly backups. **Keep a copy somewhere other than this machine**; without it a backup cannot be restored. | as above |
| `BACKUP_KEEP_DAYS` | How many nightly backups to keep on the machine. | `14` |
| `BACKUP_HOUR_UTC` | The hour the backup runs. | `02` |
| `IRA_CARE_SMTP_HOST`, `IRA_CARE_SMTP_PORT`, `IRA_CARE_SMTP_FROM`, `IRA_CARE_SMTP_USERNAME`, `IRA_CARE_SMTP_PASSWORD`, `IRA_CARE_SMTP_STARTTLS` | Alert emails to circle members who have an email address, as part of their tier. Separate from `IRA_MAIL_TRANSPORT` on purpose: setting up sign-up mail never starts alert emails by itself. Off (nothing queued) unless host and sender are set. Recorded as "accepted" by the mail server, never "delivered". | empty until you choose to email alerts |
| `IRA_CARE_ARC_URL`, `IRA_CARE_ARC_SECRET` | An alarm-receiving (monitoring) centre for tier 3: a signed HTTPS request per alert, and signed acknowledgements back to `/api/v1/care/providers/arc/status/...`. Off unless both are set and the address is `https://`. No centre is contracted yet; without one, tier 3 tells the family to call 999. | empty |
| `IRA_CARE_PUBLIC_BASE_URL`, `IRA_CARE_CALLBACK_SECRET` | The public `https://` address and a random secret for provider callbacks (Twilio, the monitoring centre). Without them, states stay "accepted". | `https://<domain>`; a random value |
| `OFFSITE_S3_ENDPOINT`, `OFFSITE_S3_BUCKET`, `OFFSITE_S3_REGION`, `OFFSITE_S3_ACCESS_KEY`, `OFFSITE_S3_SECRET_KEY` | Off-site copies of the nightly backup in an S3-compatible bucket (`deploy/offsite.sh`). Only the already-encrypted file leaves the machine. Give the key write access, not delete, and set the bucket's own lifecycle rule for how long copies are kept. | empty until you have a bucket |

The compose file also fixes `IRA_EDITION=cloud`, the five care jobs for the worker (the four
of round 13 and the watchdog) and the database host names; those are not meant to be changed.

Per-person offline and battery limits are not environment variables: they are safety settings on
the person's page (`offline_alert_minutes`, default 10, urgent; `battery_warn_percent`, default 30;
`battery_alert_percent`, default 15, urgent; `connectivity_alert_minutes`, default 30), migration 127.

## 4. Start

```bash
docker compose up -d --build
docker compose ps
```

What happens: PostgreSQL starts and, on its first run only, creates the application roles
(`deploy/postgres-init/01-roles.sh`); the API container applies the migration chain as
`ira_migrator`, then serves; the worker starts the care jobs; the dashboard builds and
serves; Caddy obtains the certificate and serves `https://<domain>` (the dashboard) and
`https://<domain>/api/...` and `/auth/...` (the server); the backup container waits for its
hour. Every container has a health check and `restart: unless-stopped`.

Check:

```bash
curl -fsS https://<domain>/health
curl -fsS https://<domain>/health/jobs
```

Without the conversation model (a staging machine without the ~10 GB the models need), add
`-f deploy/compose.nomodel.yml`: no Ollama, check-ins use their set questions, and the
safety rules work exactly as with the model. If the API container stops at start with
"no migration files found", the image's `IRA_MIGRATIONS_DIR` does not point at the
migrations: the server refuses rather than start on an empty database.

The first says the process, the database and Redis are up. The second says the care jobs
have run in the last five minutes; the dashboard shows a red "monitoring paused" banner
when they have not, and the worker's health check fails.

## 5. The first organisation

With `IRA_CLOUD_REGISTRATION_ENABLED=true` and mail configured, a care organisation starts
itself at `https://<domain>/signup`. Without mail, the confirmation link appears in the API
log (`IRA_MAIL_TRANSPORT=console`); `docker compose logs api | grep verify` finds it. Then
sign in, name the organisation, add a person, invite the family, pair the watch
(`docs/DEVICE_SETUP.md`).

## 6. Backups and the restore test

Every night `deploy/backup.sh` writes `/backups/ira-care-<stamp>.sql.gz.enc` inside the
`backups` volume: a plain `pg_dump`, gzip, then AES-256-CBC with PBKDF2 under
`BACKUP_PASSPHRASE`, with a sha256 beside it. Copy that folder off the machine (the
volume is at `/var/lib/docker/volumes/ira-care_backups/_data`).

The client tools must be the server's own major version (the `backup` service uses the
`postgres:16` image for that reason); a newer `pg_dump` writes settings an older server
refuses, so the script refuses the mismatch before writing anything.

Run one now and prove it restores:

```bash
docker compose exec backup sh /usr/local/bin/backup.sh
docker compose exec postgres createdb -U postgres ira_care_restore_test
docker compose exec backup sh -c 'f=$(ls -t /backups/*.enc | head -1); sh /usr/local/bin/restore.sh "$f" "postgresql://postgres:$PGPASSWORD@postgres:5432/ira_care_restore_test"'
docker compose exec postgres psql -U postgres -d ira_care_restore_test -c "select count(*) from schema_migrations"
docker compose exec postgres dropdb -U postgres ira_care_restore_test
```

CI does the same on every pull request (`.github/workflows/test.yml`, "Backup and restore
round trip"): dump the test database with `backup.sh`, restore it into an empty database
with `restore.sh`, and compare the table count and the migration ledger.

To restore for real: stop the API and worker, create an empty database, restore into it,
point `POSTGRES_DB` at it, start again.

## 7. Updating

The written procedure, with the rollback and the watch-app rules, is `docs/ops/RELEASE_AND_ROLLBACK.md`.
In short: tag the image you are replacing before you start the new one, so a rollback is a retag.

```bash
git pull
docker compose build api
docker tag ira-care/api:local ira-care/api:$(cat ../VERSION)
IRA_BUILD_SHA=$(git rev-parse --short HEAD) docker compose up -d --no-build api worker
curl -s https://$IRA_CARE_DOMAIN/health     # version, database ok, redis ok
```

Migrations apply on start. Never run two API containers of different versions against the
same database at once.

## 8. Operations notes

The runbooks for incidents, the worker or database stopping, restores and key rotation are
in `docs/ops/RUNBOOKS.md`.


- Logs: `docker compose logs -f api worker`. Secrets are redacted by the logging layer.
- The soak test (`scripts/soak_24h.py`) simulates a day for 200 people against a test
  database and records job timings; see `docs/progress/STATUS.md` for the measured numbers.
- Disk: PostgreSQL grows with readings (about 300 rows per person per day at a reading every
  five minutes); retention removes readings past each person's consented period.
- Nothing here dials emergency services, sends SMS or takes payment unless you configure a
  provider and its keys. All defaults are log-only.
