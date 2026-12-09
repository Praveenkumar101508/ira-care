# The operator console (SupraCloud staff)

Written 9 December 2026, before the code (Task 2). The console is for the people who run the IRA
CARE service, not for care homes or families: it shows how the service and the fleet are doing
across every organisation, without becoming a way to read anyone's care record.

## 1. Who is an operator

An operator is an account with a **live deployment-administrator grant**: a row in
`deployment_administrators` (migration 122) with no `revoked_at`. That is the grant already
behind the Deployment page (`dashboard/src/app/admin/devices`, `care/deviceadmin.py`, D-085), and
the console reuses it rather than inventing a second one:

- **Granted and revoked by the operator only**, with the migrator's credentials, outside the
  application: `python -m scripts.deployment_admin grant --user-id … --label "fleet on-call"` and
  `… revoke`. The runtime database roles can read the table and write nothing to it, so no
  request to the service, whatever its care role, can make anybody an operator.
- **No care role counts.** A care manager, coordinator, carer, viewer, family member, the person
  themself, a tenant owner and a principal flagged as the deployment owner are all refused with
  the same 403 as the Deployment page gives (`deviceadmin.REFUSED`); they learn nothing else.
- **Revocation takes effect on the next request.** The grant is read on every call; nothing is
  cached on the server.
- The ordinary sign-in and session apply (the console is a part of the carer dashboard, reached
  at `/admin`). Step-up authentication (D-095) is not required for the console because it only
  reads; the Deployment page keeps it for the actions that change a watch.

## 2. Reading across organisations without weakening row-level security

Every care table is behind forced row-level security keyed on `app.tenant_id` and
`app.workspace_id` (`postgres/099_care_foundation.sql`). The console does not add a role that
bypasses it, no `SECURITY DEFINER` function, and no policy change. Instead it reads the way the
care jobs already do (`care/checkin_cycle.py`, `care/escalation.py`):

1. list the organisations from the registry (`tenants`, which carries no row-level security
   because it is the registry, not tenant data), then
2. **bind one care team at a time** (`workspace_connection(target_principal(tenant, workspace))`,
   the same binding `care/deviceadmin.py` uses to name a watch) and run **aggregate** queries on
   that connection, then
3. put the per-team numbers together in memory.

No connection ever holds two organisations' rows in scope, and a query that forgets the binding
matches nothing rather than everything. The path is **read-only**: `care/operator.py` runs
`SELECT` statements only, and the one write it makes is its own audit row (section 3).

**Aggregates by default, no personal health data.** The console shows counts, states and
timestamps: how many people, how many watches and in which states, open alerts by age, app
versions, job heartbeats. It never returns a person's name, a reading, a check-in, a transcript,
an alert's details or a device's `person_id`. The one place a name appears is the organisation's
own name and its care teams' names, which the operator needs to find a customer. The **Support**
page finds an organisation by name or by a member's e-mail address; the e-mail address is not
stored in the audit row, only its hash and whether it matched. Looking at a person's care record
is **not** part of this console: when support genuinely needs it, the route is the existing one
(a care manager in that organisation invites the operator with a care role, every read of which
lands in that organisation's own `care_access_log`). D-137 records this.

## 3. What is logged

Every call to an operator route writes one row to **`operator_access_log`** (migration 124,
append-only like `care_access_log`: no `UPDATE` or `DELETE` for the runtime roles):

| column | what |
|---|---|
| `operator_user_id` | the account that looked |
| `page` | organisations, fleet, health, updates, support, audit |
| `action` | `view` or `lookup` |
| `reason` | the support reason typed (required for a lookup, at least ten characters; empty for a page view) |
| `query_hash` | sha256 of the lookup text, lower-cased, never the text itself |
| `tenant_ids` | the organisations the answer covered |
| `detail` | counts only: how many organisations, watches, matches |
| `at` | when |

The table carries no tenant data, so it has no tenant column; it is behind forced row-level
security with an insert policy that only the signed-in account can satisfy for itself, and a
select policy for the runtime role, because the only reader is the audited **Audit** page of the
console, which an operator uses to see what every operator did. The Deployment page's own
actions stay in `care_device_admin_events`, in the watch's care team, as before.

## 4. The pages (`/admin`)

| page | shows | source |
|---|---|---|
| Organisations | each care home and family: name, kind of plan and its state, care teams, people, watches by state, staff by role, open alerts | tenants, `tenant_subscriptions`, per-team aggregates |
| Watch fleet | every watch: model, app version, last sync, battery, paired or waiting or unpaired, pairing code expired, not synced for a long time | `care_devices` per team, no `person_id` |
| Service health | the database, the message store, the scheduler's jobs (`job_runs`, as `care/ops.py` reads them), open help alerts by age, messages queued or failed, which delivery providers are configured. Error rates are **not measured** here yet and the page says so | `care/ops.py`, `job_runs`, per-team alert and dispatch counts, `care/providers.py` |
| Updates | app versions in use, and the watch OS releases with their rollout state (`care/ota.py`, `os_releases`) | fleet aggregates, `os_releases` |
| Support | find an organisation by name or a member's e-mail, with a reason; view-only | the same aggregates, filtered |
| Audit | the last operator actions | `operator_access_log` |

Every page is refused for anyone without the grant (the server says so; the dashboard asks
`GET /care/deployment-admin/me` first and shows nothing else when the answer is no). The pages
use the dashboard's words: *organisation* for a tenant, *care team* for a workspace, *watch* for a
device; no identifiers, codes or paths on screen (`no_developer_words.test.ts`).

## 5. Routes

All under `/api/v1/care/operator/`, all behind the grant, all read-only except the audit row:

- `GET organisations`, `GET fleet`, `GET health`, `GET updates`, `GET audit`
- `POST support/lookups` body `{query, reason}`; rate-limited (`OPERATOR_LOOKUP_LIMIT`)

There are no unauthenticated operator routes. Tests (`tests/tenancy/test_operator_console_db.py`)
check that a care manager, coordinator, carer, viewer, family member, the person themself, a
tenant owner and an account without the grant are all refused on every route and leave no audit
row; that an operator sees both test families without any person's name; that a lookup without a
reason is refused; and that every answered call leaves exactly one audit row.

## 6. What is deliberately not here

- No actions on an organisation (suspend, delete, change plan): the console looks; changes stay
  with the operator tools and the billing provider.
- No reading of care records, readings, transcripts or alerts' details.
- No per-person data on the fleet page: a watch is a watch, with its care team's name.
