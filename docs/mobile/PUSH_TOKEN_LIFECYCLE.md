# The phone's push token: registration, sign-out and the window that remains (C-15.a)

A family or carer phone registers an Expo push token with `POST /api/v1/care/push/register`; the server ties it to
the account's circle memberships (`care_push_tokens`, migration 107) and pushes a care alert only to the tokens of
the members it is for. On sign-out the phone asks the server to revoke the token (`DELETE /api/v1/care/push/register`).

## The defect found on 6 December 2026

`mobile/src/push.ts` cleared its remembered token before the server had confirmed the revocation, swallowed a failure,
and kept nothing to retry. A phone that signed out offline, or whose sign-in had already expired, left its token
active on the server: the account's later alerts would still reach that phone. The existing test proved only that
an offline sign-out returns promptly. No notification reaching a signed-out phone was reproduced; the gap was in the
code path.

## What the phone does now (`mobile/src/push.ts`, `mobile/src/storage.ts`)

- **Registration** keeps the token on the phone (`ira_care_push_token`, secure store), so a sign-out after an app
  restart knows which token to revoke.
- **Sign-out** writes a pending revocation first (`ira_care_push_pending_revocation`: server, account name, token,
  time; no credential), clears the account's notifications from the screen, then asks the server with a bounded wait
  (3 s). Only the server's confirmation clears the pending record. A timeout, a network failure or a 401 leaves it.
  Sign-out itself never waits longer than the bound and always completes locally.
- **Retry.** The next time the same account signs in on the same server, the pending revocation is sent with that
  sign-in's own credentials before the phone registers again. A pending revocation for another server, or for an
  account that has not signed in again, is kept.
- **Another account on the same phone.** Registering the phone's token for a new account makes the server revoke
  every other account's active rows for that token in the workspace (`handed_over` in the registration's answer).
  The pending record for that token is then cleared.

## What the server does now (`supracloud-jarvis/ira/care/push.py`)

- `register` revokes active rows of the same token that belong to other accounts
  ("the phone registered this token for another account"), so a previous account's alerts never follow the phone to
  the next one.
- `unregister` is idempotent: a retried revocation revokes nothing more and still succeeds.
- Unchanged: a token the push service reports gone is revoked by the receipts pass; a member removed from a circle or
  erased takes their tokens with them.

## The window that remains, stated plainly

A phone that signs out while offline, or after its sign-in has expired, still holds an active token on the server
until one of these happens: the same account signs in again on that phone (the retry), another account registers
that phone, the push service reports the device gone, or the member is removed from the circle. During that window
the server would still push that account's alerts to the phone. The alert is delivered to the phone's notification
tray by the operating system; the signed-out app cannot stop it. This is reported, not hidden; the design does not
claim immediate remote revocation while the phone has no connection, because no request can reach the server then.

Not done, and why: revoking the account's push tokens from `/auth/logout` would close the window for an online
sign-out whose `DELETE` was lost, but `care_push_tokens` is under forced workspace row-level security and the sign-out
endpoint runs without a workspace, so it would need a privileged, cross-workspace path through the identity layer.
The bounded `DELETE` with its retry covers the same case with the credentials the phone already has.

## Evidence

- Phone: `mobile/src/__tests__/push_signout.test.ts` (9 tests: online confirmation; offline sign-out returns at once
  and keeps the revocation; expired sign-in keeps it; the same account's next sign-in revokes before registering;
  another account's registration hands the token over; another server's record is left alone; the token kept on the
  phone survives a restart; nothing registered means nothing recorded; a failed retry keeps the record).
- Server: `supracloud-jarvis/ira/tests/tenancy/test_care_push_db.py` (11 tests against PostgreSQL, two new: a retried
  revocation is idempotent and the token stays dead; another account registering the same phone revokes the first
  account's token, and the first account's later retry does not touch the second's).
- Not shown in software: the phone obtaining a real token from Firebase or APNs and the operating system delivering
  a push; both need a physical device and push credentials (C-15.a stays accepted on software evidence, not
  device-validated).
