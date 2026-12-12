# Security Policy

This repository is IRA CARE: a watch, a family phone app, a care dashboard and one server
for the people who look after an older person. It inherited this file from the personal
assistant it grew out of; this is the policy for the product that is here now.

## Threat model

| Actor | Trust | What they can do |
|---|---|---|
| The person cared for (the watch) | A paired device, one person | Talk to IRA, ask for help, answer check-ins, see and withdraw their own consents. The watch acts for its paired person only (`X-Device-Token`, revocable). |
| Family members and carers (phone app, dashboard) | A verified account with a role in one care organisation | Read and act within the role (`viewer`, `member`, `workspace_admin`) and only for the people they are in the circle of, or everyone for staff roles. Every read of health data, transcripts, alerts and consents, and every manager's write, is in the access log. |
| Care managers (`workspace_admin`) and deployment administrators | A verified account, with two-step sign-in | Settings, the circle, medications, staff roles, the operator view. Two-step sign-in is required of these roles, with a grace period to enrol (D-159). |
| Another care organisation | None | Nothing: every care table is under forced row-level security on the tenant and the workspace; a row cannot be read, changed or counted across them. |
| Unauthenticated requests | None | Sign up, sign in, confirm an invitation, within rate limits and lockout. |
| The conversation model | Untrusted output | It composes words; it decides nothing that matters to safety. Rules and a classifier read the person's answer; a help request or a fall is handled without it. |
| Anyone with the database password | Detected, not trusted | Row-level security does not stop a superuser, so the access log is a hash chain: a changed, removed or inserted row no longer matches the row after it, and a daily job checks every chain. |

## Authentication

- Accounts are per person and per email; a care organisation is a tenant with workspaces.
  Roles are resolved from the database on every request, never from the token.
- Passwords are checked with constant-time comparison; five failures lock the account for
  fifteen minutes. Sign-in and the public care routes are rate limited.
- Two-step sign-in (a time-based one-time code, with recovery codes) is enrolled at
  `POST /auth/totp/enroll` and `POST /auth/totp/verify`, on the care server itself. An enrolled
  account cannot sign in without its code. Care managers and deployment administrators must
  enrol: after the grace period (`IRA_CARE_TWO_STEP_GRACE_DAYS`, 7 days by default) every care
  route refuses until they do. Actions that matter most (device administration, resets) also
  ask for a recent sign-in with the code (`POST /auth/step-up`).
- Sessions are short access tokens and revocable refresh tokens; a person can see where they
  are signed in and end a session. Logout survives a restart (a per-account version in the
  database, not only in Redis).

## Sensitive data

- Health readings, transcripts, locations and consents are the person's. What a family
  member or a carer may see is decided by the person's consents and their place in the
  circle, on the server. Transcripts are kept only with the person's consent and for the
  period they chose.
- Second-factor seeds, recovery codes and connector credentials are encrypted at rest with
  per-tenant and per-user keys; the seed never crosses a module boundary in clear.
- Nothing personal is written to logs: a test runs the whole care journey and checks every
  log line. Nothing is sent to a hosted model service; the conversation model runs on the
  deployment's own machine.
- Erasure removes an account's rows from every store, and a person's record from every care
  table, in a defined order; the access log is retained and redacted, never destroyed.

## Deployment

- One machine: PostgreSQL, Redis, the care server and worker, the dashboard and Caddy
  (TLS and HSTS), described in `docs/DEPLOY.md`. Redis asks for a password from `.env`.
- Database and volume encryption at rest is the operator's choice and a precondition of a
  deployment that holds real people's data: it is listed in `docs/DEPLOY.md`, not assumed.
- Images are built from hash-locked requirements; the software bill of materials is in
  `docs/security/sbom/`. Dependency gates run in CI on every backend change: the lock must
  agree with the manifest, and `pip-audit` over the lock must agree with the declared advisory
  position; a scan that could not run fails rather than reports clean.
- Watch and phone releases are signed with keys the founders hold; nothing in the repository
  signs a release.

## Secrets policy

- Every secret lives in `.env`, never in the repository. Every credential field in the
  example files is a placeholder; generate values with `openssl rand -hex 32`.
- Secret scanning is enforced in CI: the `secrets` job runs Gitleaks (pinned by version and
  checksum) over the whole git history on every pull request and push to `main`. History is
  never rewritten; a value that was ever committed is treated as published and replaced.
- Demonstration and simulation scripts generate every password and key on the machine that
  runs them; nothing in the repository can sign in to a demonstration.

## Known limitations

- Rate-limit counters are per process; a deployment with several server processes shares
  the lockout counter (Redis) but not the request-rate counter.
- There is no content-security policy at the proxy; the dashboard sets its own.
- A penetration test and Cyber Essentials certification have not been done; both are the
  founders' decision and spend (`docs/safety/RISK_AUDIT.md`, R34).

## Supported versions

Only the current `main` branch receives fixes. Earlier tags are not maintained.

## Reporting a security issue

This repository is maintained by its founders. If you find a security issue, please use
**GitHub private vulnerability reporting** on this repository (Security → "Report a
vulnerability") rather than a public issue. If that is unavailable, contact a maintainer
through the GitHub profile. Include reproduction steps; you can expect an acknowledgement,
but there is no bug-bounty programme and no guaranteed response time. The incident process
the team follows is `docs/compliance/INCIDENT_PROCESS.md`.

## Before a deployment holds real people's data

- [ ] `IRA_ENVIRONMENT=production`, a strong `IRA_SECRET_KEY`, strong database and Redis
      passwords, all in `.env` and nowhere else (`git ls-files .env` prints nothing).
- [ ] TLS through Caddy on the deployment's domain (`IRA_CARE_DOMAIN`).
- [ ] Every care manager and deployment administrator enrolled in two-step sign-in.
- [ ] Encryption at rest for the database and volumes, and encrypted backups tested by a
      restore (`docs/ops/RUNBOOKS.md`).
- [ ] The operations contact set, so the watchdog and the access-log check can page someone.
- [ ] The pilot lock and the capability list reviewed against what the deployment promises.
