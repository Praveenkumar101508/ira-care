# IRA CARE on a Galaxy Watch in Samsung Remote Test Lab

Samsung Remote Test Lab (RTL) lends you a real Galaxy Watch in a browser window, using the free credits of
your Samsung developer account. Use it to check the buttons and screens on real Samsung hardware when your
own watch is not to hand.

**You sign in to Samsung yourself.** Nobody else signs in to your account, and your Samsung password is never
typed into a chat, a file or a pull request.

**What RTL cannot judge:** battery use, heart rate, steps, falls and wrist detection. The RTL watch sits on a
rack, not on a wrist. Those stay on your own Galaxy Watch 4 (`docs/launch/OWNER_TODO.md`).

Results go into `docs/evidence/device/FEATURE_TEST_2026-12.md`, section 6, as seen: what you did, what the
screen showed, a screenshot name. A step that does not work is written down as it happened.

## 1. Before you start (15 minutes, on a laptop)

1. GitHub, **Actions**, **watch device test server (manual)**, **Run workflow**, **3** hours, **Run workflow**.
2. After about 15 minutes open the run. Copy the server address from its **Summary**
   (`https://….trycloudflare.com`; it changes every run).
3. In the same run, **Artifacts**, download **ira-watch-test-apk**, unzip it: `app-wearos-debug.apk`.
4. In another browser tab, open the address followed by `/login` and sign in to the dashboard as
   `praveen@example.com`, with the password you saved as the repository secret
   `IRA_WATCH_TEST_DASHBOARD_PASSWORD`. Type it only into the dashboard's own login page.

## 2. Reserve a watch (5 minutes)

1. Open Samsung Remote Test Lab in the browser and sign in with your Samsung account.
2. Choose a **Galaxy Watch** (Watch4 or newer, Wear OS 3 or newer). Reserve 30 minutes; that is enough for
   section 4.

## 3. Install the app and point it at the test server (10 minutes)

1. Install from **Applications → Install** (or **Install app**) in the RTL toolbar, choose
   `app-wearos-debug.apk`. Do not use the File Browser: a file copied there is not installed.
2. Open **IRA CARE** on the watch. It shows **Pair this watch** and a short code.
3. Set the test server:
   - **If RTL offers a shell box** (sometimes under **Shell** or **Command**): tap **Test server…** on the watch,
     tap the address box, then in the shell box run
     `input text "https://….trycloudflare.com"` with your address, then press **Save**.
   - **Otherwise:** tap **Test server…**, then **Keyboard**, and type the address with the watch's keyboard
     (your laptop keyboard types into it through RTL). Press **Save**.
   - Expect "Now: https://….trycloudflare.com". A wrong address is refused in words, for example
     "Only the server's address, nothing after it."
4. Back on **Pair this watch**, note the short code (for example **K7P-4QX**; a new one every 10 minutes).
5. Dashboard, **Praveen**, tab **Health and wellbeing**: type the code into **Code shown on the watch**, press
   **Pair this watch**. Within a few seconds the watch pairs itself and shows the home screen.
6. Allow the permissions the watch asks for. On the sensor page choose **All the time**.

## 4. The checks (20 minutes)

Take an RTL screenshot at each "Expect". Name them `rtl_<number>.png`.

| # | Do | Expect | Feature test row |
|---|---|---|---|
| 1 | Nothing; look at the home screen | "All well", **I'm OK**, **Help**, **Talk to IRA**, nothing cut off on the round edge | W1 |
| 2 | Press **I'm OK** with no question showing | The watch says there is nothing to answer right now | W4 |
| 3 | Dashboard, Praveen: **Check in now** | Within a minute the watch shows the question large | W2 |
| 4 | Watch: **I'm OK** | "Thank you."; the dashboard's last check-in reads "Pressed I'm OK." | W2 |
| 5 | Dashboard, Care plan or Reminders: add a reminder due in 2 minutes | On time, the watch asks it with **Done** and **Later** (a medicine also shows **Not today**) | W9 |
| 6 | Press **Later**; when it asks again press **Done** | The dashboard shows the reminder put off, then done | W9 |
| 7 | Watch: **Help** | "Help request received."; the dashboard shows a help alert | W5 |
| 8 | Dashboard: open the alert, **I'm on my way** | Within 30 seconds the watch shows "Praveen Kamineti is on the way." (the name of whoever pressed it) | W6 |
| 9 | Dashboard: **I've arrived** | The watch shows "… has arrived." | W7 |
| 10 | Dashboard: **Close the alert** | The watch shows "This is now resolved.", then the home screen | W7 |
| 11 | **Talk to IRA**, only if the RTL watch has a microphone you can use: say "Remind me to ring Sravani at six" | IRA answers aloud and the reminder appears under Reminders on the dashboard. With no microphone, write "no microphone" and skip | W8 |
| 12 | Scroll down: **About** | The licences page, and **Back** returns to the face (this crashed before #261) | W16 |
| 13 | **Unpair**, then confirm | The watch returns to **Pair this watch**; the dashboard shows the watch unpaired | W13 |

## 5. If something goes wrong

- The RTL session may end before you finish. Start again from section 3; the app is not kept between
  reservations.
- If the watch shows "No connection" with a reason on the second line, write the reason down word for word.
- If RTL offers **Logcat** or a log download, save it after a failure and attach it to the pull request.
  The watch's log has no speech audio and no passwords.

## 6. Sending the results back

Paste, into a new pull request or an issue: the RTL device name and Wear OS version, the time, each row's
number with "as expected" or what happened instead, and the screenshots. They are recorded in
`docs/evidence/device/FEATURE_TEST_2026-12.md`, section 6, exactly as reported.
