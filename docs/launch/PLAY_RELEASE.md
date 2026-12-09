# Google Play: keys, the release workflow, and testing

What the owner does, once, to get both apps into Google Play's internal testing, and what the build
does for them. The owner's own steps are summarised on one page in `LAUNCH_ONE_PAGE.md`.

## 1. The upload key (once, on the owner's own computer)

Google Play signs the apps people install with an **app signing key** that Google keeps (Play App
Signing, required for new apps). We sign what we upload with an **upload key** that the owner keeps.
If the upload key is lost or leaked, Google can reset it; the app signing key is never at risk.

One upload key serves both apps. On the owner's computer, with a Java JDK installed:

```bash
keytool -genkeypair -v -keystore ira-upload.jks -alias ira-upload -keyalg RSA -keysize 4096 -validity 10000
```

`keytool` asks for a key store password, a key password and a name. Choose long passwords, write
them in a password manager, and keep `ira-upload.jks` off this repository and off any shared drive. A
second copy belongs somewhere safe offline (an encrypted USB stick).

Then turn the key store into one line of text for GitHub:

```bash
base64 -w0 ira-upload.jks > ira-upload.jks.b64
```

(On a Mac: `base64 -i ira-upload.jks -o ira-upload.jks.b64`.)

## 2. The GitHub secrets and the server address

On GitHub: the repository, **Settings**, **Secrets and variables**, **Actions**.

**Secrets** (only the owner types these; nobody else is ever told them):

| Name | What to paste |
|---|---|
| `IRA_UPLOAD_KEYSTORE_BASE64` | the whole contents of `ira-upload.jks.b64` |
| `IRA_UPLOAD_KEYSTORE_PASSWORD` | the key store password |
| `IRA_UPLOAD_KEY_ALIAS` | `ira-upload` (or the alias chosen above) |
| `IRA_UPLOAD_KEY_PASSWORD` | the key password |

Then delete `ira-upload.jks.b64`. The `.jks` file itself stays in the safe places above.

**Variable** (the **Variables** tab, not a secret, because the address is public):

| Name | Value |
|---|---|
| `IRA_CARE_API_BASE_URL` | the care server's address, `https://…` (see `SERVER_HOSTING.md`) |

## 3. Making the bundles

GitHub, **Actions**, **Release bundles (Play)**, **Run workflow**. It builds:

- `ira-watch-wearos-<version>`: the watch app's Android App Bundle (Wear OS flavour);
- `ira-care-phone-<version>`: the phone app's Android App Bundle.

Each is attached to the run as an artifact (kept 90 days). The run's summary page says which key
signed each bundle and the upload certificate's SHA-256 fingerprint (public; Play shows the same one).

**Before the secrets exist** the run still works: it signs both bundles with a debug key and says so
in large letters. Play refuses a debug-signed bundle, so nothing can reach anyone by mistake. This is
how the build proves itself before the owner adds the key.

What the workflow never does: print a password or the key, write the key anywhere but the runner's
temporary folder (deleted at the end of the job), or upload to Play by itself.

## 4. Play Console, first time

1. Create the developer account (see `LAUNCH_ONE_PAGE.md` for the choice between a personal and an
   organisation account; it changes the testing rule in section 6).
2. **Create app** twice: "IRA CARE" (phone, package `care.ira.family`) and "IRA CARE Watch" (the watch,
   package `care.ira.watch`). The Wear OS app can also be listed as part of one app; two listings keep
   the watch's review separate from the phone's, and the watch works on its own (`PLAY_REQUIREMENTS.md`).
3. For each: **Test and release**, **Testing**, **Internal testing**, **Create new release**. Play
   offers Play App Signing; accept it. Upload the matching `.aab` from the workflow run.
4. Fill the **App content** pages from `DATA_SAFETY.md`, `HEALTH_DECLARATIONS.md` and
   `PRIVACY_POLICY.md`, and the **Main store listing** from `STORE_LISTING.md`.

## 5. Internal testing checklist (up to 100 testers, no review wait)

Do these in order; each line is a yes or a no.

- [ ] The workflow run says "signed with the upload key" for both bundles.
- [ ] `IRA_CARE_API_BASE_URL` is set, and the run does not say "not set".
- [ ] Both releases uploaded to **Internal testing**, with the release notes from `RELEASE_NOTES.md`.
- [ ] Testers added by email list; each opened the opt-in link on the phone.
- [ ] The phone app installs from Play on a tester's phone and signs in to the real server.
- [ ] The watch app installs from Play on the Galaxy Watch 4 (Play Store on the watch, **Apps on your
      phone**, or the web Play Store's "install on" device list).
- [ ] The watch pairs with the code the phone shows, and **Help** on the watch reaches the phone.
- [ ] A fall drill (the guided test, `docs/evidence/device/FEATURE_TEST_2026-12.md`) runs on the
      Play-installed apps, not a sideloaded build.
- [ ] My health on the phone asks Health Connect for permission with the reasons in
      `HEALTH_DECLARATIONS.md`, and shares nothing until a switch is turned on.
- [ ] The **Pre-launch report** in Play Console (automatic, on Google's test devices) has no crash.
- [ ] Nothing in the store listing or the app says "medical", "diagnose" or "clinically validated".

## 6. Closed testing, then production

Google asks new **personal** developer accounts to run a **closed test with at least 12 testers who stay
opted in for 14 days in a row** before production can be requested. **Organisation** accounts are not
asked to do this. (Google's rule as known at the time of writing; Play Console states the current
numbers on the app's dashboard under **Production**.)

For a personal account:

1. **Closed testing**, create a track, add the same bundles (or a later version), and a testers list of
   at least 12 people with Google accounts. Family members, carers in the pilot, friends.
2. Each tester opts in and keeps the app installed for 14 days. Leaving and re-joining restarts that
   tester's count.
3. Collect what they say; fix; upload a new version (raise `VERSION`, add a section here, run the
   workflow).
4. After 14 days, **Apply for production** answers Google's questions about the test.
