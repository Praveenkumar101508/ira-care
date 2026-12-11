# The notification trial: one real end-to-end text, safely (D-150)

Written 11 December 2026. **Status: prepared, not run. No account was created, no message was sent, nothing was
bought.** The care server's providers log by default, and the watch test-server workflow deliberately **refuses** any
messaging setting (`watch-device-test.yml`, guarded by `tests/care/test_care_notification_trial.py`). That protection is
unchanged. This page is the separate, narrow, founder-authorised way to find out whether a text reaches a real phone.

## What it can and cannot do

| It does | It never does |
|---|---|
| Send at most **5** (default 3) fixed "TEST ONLY … a fictional alert … Nobody needs help" texts | Read a care record or name a real person |
| Send only to numbers listed in the secret `IRA_TRIAL_RECIPIENTS` (founder-approved, E.164 format) | Message anyone else, however the number was reached |
| Retry one message at most **2** times (default 1) | Loop, queue or schedule |
| Stop when its authorisation (at most **24 h**, the workflow sets 1 h) ends | Run without a named authoriser |
| Refuse emergency numbers (999, 112, 911 and the others in `care/providers.py`) even if someone lists one | Place a call: calls are not part of a trial |
| Print numbers masked and never print a credential or provider reference | Put a phone number in a public log: the repository and its logs are **public**, so the recipients are a secret and are masked |

## Three separate facts

The ledger records, per message, and never lets one stand in for another:

1. **Provider acceptance:** the provider took the message (`accepted`), or only logged it (`logged_only`), or refused or failed.
2. **Delivery status:** read afterwards from the provider's own record (`queued`, `sent`, `delivered`, `undelivered`, `failed`, or `unknown` when nothing was read).
3. **Human acknowledgement:** a person says they saw it. The job cannot know this.

`end_to_end` is `passed` only if at least one message was accepted **and** reported delivered **and** acknowledged by a
person. Otherwise it names the missing stage ("incomplete: accepted but delivery not confirmed", "incomplete:
delivered but no human acknowledgement recorded", "not_real: the provider only logs"). A failure is reported with the
stage and the provider's own status text.

## What the free trial allows (read 11 December 2026; confirm at sign-up)

These are Twilio's own trial rules as summarised from its documentation pages
([trial limits](https://support.twilio.com/hc/en-us/articles/360036052753),
[how to use your free trial](https://www.twilio.com/docs/messaging/guides/how-to-use-your-free-trial-account),
[global SMS on trial accounts](https://support.twilio.com/hc/en-us/articles/223134087-Twilio-s-Global-SMS-on-trial-accounts)).
The project could read them only through search summaries, so **re-read them when you sign up**:

- A trial can message **verified numbers only** (up to 5; the sign-up number is verified automatically).
- Trial texts start with "Sent from a Twilio Trial account." until the account is upgraded.
- Alphanumeric sender IDs and RCS are **not available** on a trial; the trial uses a shared Twilio number.
- Messages to non-US numbers need that destination enabled in the account's geographic permissions.
- Reported free allowances (for example 100 texts, 30-day expiry): **unverified**; check the console.
- US 10DLC registration applies to US senders; the project found no UK-specific rule and **did not verify one**.
- A card is not stated to be required for sign-up in the pages read; **unverified**. Do not add a card or upgrade.

If any of that has changed, or a card is demanded, **stop**: the trial is no longer zero cost, and that is a founder decision.
Another provider is not recommended here because none was verified.

## Minimum steps for one real end-to-end test (founder; about 20 minutes)

1. **Create a Twilio trial account** with the founder's own details (your account, your terms; the project will not do this).
   Verify **only your own** test phone(s). Note the Account SID, Auth Token and the trial phone number. Never paste them in chat.
2. GitHub, repository **Settings → Secrets and variables → Actions**. **Secrets:** `IRA_TRIAL_TWILIO_ACCOUNT_SID`,
   `IRA_TRIAL_TWILIO_AUTH_TOKEN`, `IRA_TRIAL_TWILIO_FROM` (the trial number), `IRA_TRIAL_RECIPIENTS` (your verified numbers,
   comma-separated, `+447…`). **Variables:** `IRA_TRIAL_AUTHORISED_BY` (your name) and `IRA_NOTIFICATION_TRIAL_ENABLED` = `true`.
   Optional: **Settings → Environments → notification-trial → Required reviewers** (yourself) for a second confirmation.
3. **Actions → notification trial (manual, off by default) → Run workflow**, mode **dry-run** first. It proves the gates and reaches nobody.
4. Run again, mode **real**, and type exactly `I AUTHORISE A REAL TEXT TO MY OWN TEST PHONES`. Up to 3 texts reach your phone.
5. Read the job summary: acceptance and delivery. Ask yourself whether you saw the text. Record yes or no and the time in
   `docs/evidence/device/NOTIFICATION_TRIAL_RESULT.md` (create it from the ledger; do not paste numbers or tokens).
6. **Set `IRA_NOTIFICATION_TRIAL_ENABLED` back to false** and delete the three Twilio secrets (or the account) when done.

A phone that is not listed, a wrong confirmation phrase, a missing secret or a missing authoriser each stop the run **before**
anything is sent, and the summary says which.

## What this does not establish

A text arriving on a founder's phone shows the **provider path** works once, in good conditions. It does not show that a
care-circle member will see an alert in time, that delivery is reliable across networks, or that a monitoring centre
(tier 3) works; those are G3.e, the pilot, and a contract (G3.f). No automated call to the emergency services is built
or tested, deliberately.

## Evidence in the repository

`supracloud-jarvis/ira/care/notification_trial.py` (gates, bounds, ledger), `scripts/ops/notification_trial.py` (runner, delivery read),
`.github/workflows/notification-trial.yml` (manual, off by default, pinned actions, 15-minute limit),
`tests/care/test_care_notification_trial.py` (15 tests with mock and log-only providers; none can send),
`tests/readiness/test_manual_workflows.py` (manual-only, pinned, time-limited). The real Twilio path (delivery read) was **not**
exercised: it needs the founder's account.
