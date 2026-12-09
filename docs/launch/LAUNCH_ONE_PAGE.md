# Getting IRA CARE onto Google Play: the owner's steps, on one page

Everything else is built. These are the steps only the owner can do. Details are in the file named.

1. **Choose the server and set its address.** `SERVER_HOSTING.md`. Start with the free Oracle option once
   the Arm build is confirmed; otherwise the cheapest small VM. Point a domain at it. Then GitHub,
   Settings, Secrets and variables, Actions, **Variables**: `IRA_CARE_API_BASE_URL` = `https://…`.
2. **Make the upload key** on your own computer with `keytool`, and keep it safe and private.
   `PLAY_RELEASE.md` §1.
3. **Add the four secrets** to GitHub yourself (`IRA_UPLOAD_KEYSTORE_BASE64`,
   `IRA_UPLOAD_KEYSTORE_PASSWORD`, `IRA_UPLOAD_KEY_ALIAS`, `IRA_UPLOAD_KEY_PASSWORD`). Never paste them
   into a chat, an email or a file in the repository. `PLAY_RELEASE.md` §2.
4. **Run the workflow**: Actions, **Release bundles (Play)**, Run workflow. Check the summary says
   "signed with the upload key" for both bundles and the 64-bit rule is met; download the two `.aab` files.
5. **Open a Google Play developer account** (a one-time registration fee, paid by you). An
   **organisation** account (needs a D-U-N-S number for the company) skips the 12-tester rule in step 9;
   a **personal** account is quicker to open but must run that closed test.
6. **Publish the privacy policy** at a public https address once it has been reviewed:
   `PRIVACY_POLICY.md`, with your name, address, ICO number and contact filled in. Any free public page
   works (for example a Google Sites page).
7. **Create the two apps** in Play Console, upload each `.aab` to **Internal testing**, accept Play App
   Signing, and fill in App content from `DATA_SAFETY.md` and `HEALTH_DECLARATIONS.md` and the store
   listing from `STORE_LISTING.md` (pick the screenshots listed there from the emulator runs). Record the
   short foreground-service video on the watch (`HEALTH_DECLARATIONS.md` §3).
8. **Internal test**: add testers by email and go down the checklist in `PLAY_RELEASE.md` §5.
9. **Closed test** (personal accounts only): at least 12 testers opted in for 14 days in a row, then
   apply for production. `PLAY_RELEASE.md` §6.

Open items on the build side, not the owner's: the phone app's target API level (`PLAY_REQUIREMENTS.md`),
the Arm build of the server images (`SERVER_HOSTING.md`), and the 48 dp question for the watch's smaller
buttons if review raises it.
