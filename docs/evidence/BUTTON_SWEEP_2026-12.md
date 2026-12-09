# Every button pressed: the dashboard, the watch and the phone app (8 and 9 December 2026)

A machine pressed every control of the three apps and failed anything that did nothing, logged a console
error, failed a request the page did not expect, or showed an error banner. Fictional people only, on the
build machine: the demonstration care server (`scripts/demo/api.py`, PostgreSQL, Redis), the production
dashboard build (Next.js 15.5.29), headless Chromium (Playwright 1.63.0). Numbers are as measured; nothing
was dropped from a run after the fact.

**The pass or fail per control is in the tables below.** The last dashboard run (run 4), against the fixed
build, is the table that stands; the earlier runs are kept with every failure classified, because the sweep's own
mistakes are part of the record.

## 1. Dashboard: `e2e/button_sweep.spec.ts`

The sweep signs in as the care manager, a team member (family and carer) and a viewer, visits every page
and every tab of a person's record, and presses every link, button, tab and form, filling forms with
plausible values (a time two hours on for an end, 120 for a "max", a +44 number for a phone, an
`example.com` address for an email). A fourth pass visits the signed-out pages. A control fails when:

- a link opens nothing new (and is not a link to the page already open);
- a button changes nothing visible and makes no request;
- a form's submit stays disabled after every field is filled (unless every field is read-only for this role);
- a request fails with a status the page does not expect (a consent-gated transcript request the IRA tab
  explains in words, and a lapsed sign-in, are expected);
- an error banner appears, except one that says in words what the form still needs;
- the browser logs a console error;
- a refusal is shown as a status number ("The server answered 422.") instead of words (D-135).

### 1.1 The four runs

| Run | Taken (UTC) | Dashboard build | Controls | Passed | Failed |
|---|---|---|---|---|---|
| 1 | 2026-12-08 23:31:59 | `feat/ira-watch-shows-code` (ba5498d), unfixed | 659 | 511 | 148 |
| 2 | 2026-12-09 00:05:12 | same, with the sweep's own mistakes corrected | 666 | 621 | 45 |
| 3 | 2026-12-09 00:39:56 | `fix/ira-dashboard-refusal-words` (4e16169, #244), dashboard and API | 666 | 654 | 12 |
| 4 | 2026-12-09 01:14:19 | same build; the sweep accepts a record refused in words | 668 | 668 | 0 |

The control count differs between runs because the sweep itself adds records (a visit, a circle member, a
reminder) that the next run then finds and presses.

### 1.2 Run 1: 148 failures, classified

94 of the 148 failing rows carried more than one problem; each row is counted once below, by the first of
these that applies (dashboard bug, then expected refusal, then sweep mistake).

| Rows | What was seen | Verdict |
|---|---|---|
| 11 | viewer, every tab of a person outside the caseload: "The server answered 404. Not connected: this record could not be loaded. Trying again." | **dashboard bug**: a final refusal shown as a connection problem and asked again every 30 s (#244) |
| 53 | `GET …/transcripts -> 403` after opening a person | **expected refusal**: transcripts are consent-gated and these people withhold them; the sweep did not yet accept it. (Run 2 showed the request was also being made on tabs that never show transcripts; #244 second commit) |
| 37 | banner "· nobody has responded" | sweep mistake: that note uses the `.error` class; it is a status, not an error |
| 32 | "the link did not change the page" | sweep mistake: a link to the page already open rightly changes nothing |
| 6 | banner "IRA CARE" | sweep mistake: the page header matched the banner selector |
| 6 | console "Failed to load resource" only | sweep mistake: the browser's echo of a request already counted |
| 2 | "submit stayed disabled after every field was filled" | sweep mistake: every field of the form is read-only for this role |
| 1 | "Say why the plan is changing. The plan is empty: write at least one section." | expected: the form said in words what it still needed |

So run 1 found one dashboard bug (11 rows) and 137 rows of the sweep's own making or of refusals it did not
yet understand. Reading the run-1 banners also showed forms refused as "The server answered 422." passing
as "refused": the rule that a refusal must be in words (D-135) was added for run 2.

Every failing row of run 1:

| Role | Page | Control | What was seen | Why it failed | Kind |
|---|---|---|---|---|---|
| coordinator | / | (page load) | banner: · nobody has responded; banner: · nobody has responded | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | / | link "People" | stayed on the page | banner: · nobody has responded; banner: · nobody has responded; the link did not change the page | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | / | link "Praveen" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | / | link "Uday" | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /alerts | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /alerts | link "Alerts" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /visits | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /visits | link "Visit plan" | stayed on the page | banner: IRA CARE; the link did not change the page | sweep: the page header matched the banner selector |
| coordinator | /visits | form "Plan a visit" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) | sweep: the browser's echo of a request already counted |
| coordinator | /team | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /team | link "Caseload" | stayed on the page | banner: IRA CARE; the link did not change the page | sweep: the page header matched the banner selector |
| coordinator | /team | link "Praveen" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /team | link "Uday" | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /search | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /search | link "Search" | stayed on the page | banner: IRA CARE; the link did not change the page | sweep: the page header matched the banner selector |
| coordinator | /people/{person}?tab=overview | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=overview | link "Overview" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=overview | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=profile | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=profile | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=profile | link "Profile" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=profile | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=plan | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=plan | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=plan | link "Care plan" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=plan | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=plan | button "Write the care plan" | the page changed; | banner: Say why the plan is changing. The plan is empty: write at least one section. | expected: the form said in words what was missing |
| coordinator | /people/{person}?tab=health | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=health | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=health | link "Health and wellbeing" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=health | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=health | form "Pair this watch" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/devices/claim -> 404 \| The server answered 404. | console: Failed to load resource: the server responded with a status of 404 (Not Found) | sweep: the browser's echo of a request already counted |
| coordinator | /people/{person}?tab=care | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=care | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=care | link "Visits and medication" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=care | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=care | form "Plan the visit" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) | sweep: the browser's echo of a request already counted |
| coordinator | /people/{person}?tab=care | form "Save settings" | refused: PUT /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/settings -> 422 \| The server answered 422. | console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) | sweep: the browser's echo of a request already counted |
| coordinator | /people/{person}?tab=timeline | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=timeline | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=timeline | link "Timeline" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=timeline | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=alerts | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=alerts | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=alerts | link "Alerts" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=alerts | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=ira | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=ira | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=ira | link "IRA" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=ira | form "Save how IRA speaks" | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/t | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=ira | form "Save how IRA speaks" | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/t | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=ira | form "Add the reminder" | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/t | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=reports | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=reports | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=reports | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=reports | link "Reports" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=search | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=search | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=search | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=search | link "Search" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /people/{person}?tab=access | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /people/{person}?tab=access | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=access | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| coordinator | /people/{person}?tab=access | link "Access" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /billing | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /billing | link "Plan" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /research/heart | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| coordinator | /research/heart | link "Research" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| coordinator | /admin/devices | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | / | (page load) | banner: · nobody has responded; banner: · nobody has responded | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | / | link "People" | stayed on the page | banner: · nobody has responded; banner: · nobody has responded; the link did not change the page | sweep: the response-pending note uses the `.error` class; not an error |
| family | / | link "Praveen" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | / | link "Uday" | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /alerts | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /alerts | link "Alerts" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /visits | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /visits | link "Visit plan" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /visits | form "Plan a visit" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) | sweep: the browser's echo of a request already counted |
| family | /team | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /team | link "Caseload" | stayed on the page | banner: IRA CARE; the link did not change the page | sweep: the page header matched the banner selector |
| family | /search | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /search | link "Search" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=overview | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=overview | link "Overview" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=overview | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=profile | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=profile | link "Search" | opened /search | banner: IRA CARE | sweep: the page header matched the banner selector |
| family | /people/{person}?tab=profile | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=profile | link "Profile" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=profile | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=profile | form "form 1" | submit disabled | submit stayed disabled after every field was filled | sweep: a read-only form for this role (now `form:read-only`) |
| family | /people/{person}?tab=plan | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=plan | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=plan | link "Care plan" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=plan | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=health | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=health | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=health | link "Health and wellbeing" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=health | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=care | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=care | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=care | link "Visits and medication" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=care | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=care | form "Plan the visit" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) | sweep: the browser's echo of a request already counted |
| family | /people/{person}?tab=care | form "form 2" | submit disabled | submit stayed disabled after every field was filled | sweep: a read-only form for this role (now `form:read-only`) |
| family | /people/{person}?tab=timeline | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=timeline | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=timeline | link "Timeline" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=timeline | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=alerts | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=alerts | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=alerts | link "Alerts" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=alerts | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=ira | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=ira | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=ira | link "IRA" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=ira | button "Done" | the page changed; 17 request(s); | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=ira | form "Save how IRA speaks" | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/t | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=ira | form "Save how IRA speaks" | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/t | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=ira | form "Add the reminder" | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/t | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=reports | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=reports | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=reports | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=reports | link "Reports" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=search | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=search | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=search | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=search | link "Search" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| family | /people/{person}?tab=access | link "People" | opened / | banner: · nobody has responded; banner: · nobody has responded | sweep: the response-pending note uses the `.error` class; not an error |
| family | /people/{person}?tab=access | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| family | /people/{person}?tab=access | link "IRA" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/tr | expected: transcripts are consent-gated; the IRA tab says so (#244 stops the request on other tabs) |
| viewer | / | link "People" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| viewer | /alerts | link "Alerts" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| viewer | /visits | link "Visit plan" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| viewer | /team | link "Visit plan" | opened /visits | banner: IRA CARE | sweep: the page header matched the banner selector |
| viewer | /team | link "Caseload" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| viewer | /search | link "Search" | stayed on the page | the link did not change the page | sweep: a link to the page already open is expected to stay |
| viewer | /people/{person}?tab=overview | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=profile | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=plan | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=health | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=care | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=timeline | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=alerts | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=ira | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=reports | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=search | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=access | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |

### 1.3 Run 2: 45 failures, every one traced

| Count | What was seen | Cause | Fix |
|---|---|---|---|
| 28 | a link to a person's record, then `GET …/transcripts -> 403` | the record asked for transcripts on the overview tab, where nothing shows them, and consent withholds them for these people | #244 second commit: asked for on the IRA tab only |
| 11 | viewer: "The server answered 404. Not connected… Trying again." | a final refusal treated as a connection problem and retried | #244: said once in words, not retried |
| 3 | Plan a visit, Save settings: "The server answered 422." | the envelope's words were not read | #244: the server's message, fields named in words |
| 1 | Pair this watch: "The server answered 404." | same | #244 |
| 1 | Send the invitation: "The server answered 400." | the server's "the invitation could not be issued" (the same address had been invited in run 1) was not shown | #244 shows the words; the server's reason stays as terse as before |
| 1 | Clear this day: `DELETE …/memory/2026-12-08 -> 403`, "The server answered 403." | the care manager is in this circle as a carer; only the person, their representative or an administrator may clear what IRA remembers, and the button was offered anyway | #244 second commit: the memory list says who may change it; the button is shown only to them |

Every failing row of run 2:

| Role | Page | Control | What was seen | Why it failed | Kind |
|---|---|---|---|---|---|
| coordinator | / | link "Praveen" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | / | link "Sweep Contact" | opened /people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0 | request GET /api/v1/care/people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | / | link "Uday" | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /visits | form "Plan a visit" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | refused with a status number instead of words: The server answered 422. | bug: refusal shown as a status number (#244) |
| coordinator | /team | link "Praveen" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /team | link "Uday" | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=profile | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=profile | form "Send the invitation" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/invitations -> 400 \| The server answered 400. | refused with a status number instead of words: The server answered 400. | bug: refusal shown as a status number (#244) |
| coordinator | /people/{person}?tab=plan | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=health | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=health | form "Pair this watch" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/devices/claim -> 404 \| The server answered 404. | refused with a status number instead of words: The server answered 404. | bug: refusal shown as a status number (#244) |
| coordinator | /people/{person}?tab=care | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=care | form "Save settings" | refused: PUT /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/settings -> 422 \| The server answered 422. | refused with a status number instead of words: The server answered 422. | bug: refusal shown as a status number (#244) |
| coordinator | /people/{person}?tab=timeline | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=alerts | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=ira | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=ira | button "Clear this day" | the page changed; 1 request(s); | request DELETE /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/memory/2026-12-08 -> 403; banner: The server answered 403. | bug: a button the server always refuses for this account (#244, second commit) |
| coordinator | /people/{person}?tab=reports | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=search | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| coordinator | /people/{person}?tab=access | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | / | link "Praveen" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | / | link "Uday" | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | / | link "Praveen" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /visits | form "Plan a visit" | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | refused with a status number instead of words: The server answered 422. | bug: refusal shown as a status number (#244) |
| family | /people/{person}?tab=profile | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=plan | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=health | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=care | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=timeline | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=alerts | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=ira | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=reports | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=search | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| family | /people/{person}?tab=access | link "Overview" | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | expected refusal made where nothing shows it (#244, second commit) |
| viewer | /people/{person}?tab=overview | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=profile | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=plan | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=health | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=care | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=timeline | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=alerts | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=ira | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=reports | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=search | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |
| viewer | /people/{person}?tab=access | (page load) | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | bug: a final 404 shown as a connection problem and retried (#244) |

### 1.4 Run 3: against the fixed build, 12 failures

| Rows | What was seen | Verdict |
|---|---|---|
| 11 | viewer, every tab of a person outside the caseload: "Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given." | **the fix works**: a final refusal, in words, said once (the page no longer asked again). The sweep still counted the banner as an error; from run 4 a page that refuses the record in words, with no status number and nothing else wrong, passes as "refused in words". |
| 1 | care manager, Show entry instructions: the browser logged "Access to fetch … /access-notes … has been blocked by CORS policy" | **server bug**: the sealed entry instructions had been written by the API process started earlier with another encryption key; `AccessNotesUnavailable` escaped the route as a 500, and because Starlette answers an unhandled error outside the CORS layer, the browser saw a CORS error instead of the status. Fixed in #247: a 503 in words ("sealed with a key this server does not hold"), and an unhandled error keeps its CORS headers and request id (D-136). |

Every failing row of run 3:

| Role | Page | Control | What was seen | Why it failed | Kind |
|---|---|---|---|---|---|
| coordinator | /people/{person}?tab=profile | button "Show entry instructions" | the page changed; 1 request(s); | console: Access to fetch at 'http://127.0.0.1:8000/api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/access-notes' from origin 'http://localhost:3000' has | server bug: sealed notes, 500 without CORS headers (#247) |
| viewer | /people/{person}?tab=overview | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=profile | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=plan | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=health | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=care | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=timeline | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=alerts | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=ira | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=reports | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=search | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |
| viewer | /people/{person}?tab=access | (page load) | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or a | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | the fix works; accepted by the sweep from run 4 |

### 1.5 Run 4: the table that stands

668 controls, 668 passed, 0 failed. Every control of the dashboard, as each role, did what it promised or refused in words.



## 2. Watch: `scripts/emulator/watch_smoke.py`, group `buttons`

The journey gained a `buttons` group, run before `unpair` so the watch is still paired when its buttons are
pressed. Every step asserts what is visible on the screen afterwards, from the accessibility tree.

| Step | Screen | Press | Visible result asserted |
|---|---|---|---|
| `test_server_screen_opened` | Pairing (debug build) | Test server… | the "Test server" title and the "Now: …" line |
| `test_server_keyboard_answers` | Test server | the address field | the on-watch keyboard appears and types |
| `test_server_refuses_bad_address` | Test server | Save, with `http://example.com/not-the-server` | one of the eight refusals in `ServerAddress.kt`, in words; the address unchanged |
| `test_server_back_changes_nothing` | Test server | Back | the pairing screen, same address |
| `test_server_saved_same_address` | Test server | Save, with the address already set | back on the pairing screen, "Now:" unchanged |
| `about_shown` | Face | About | "Open-source licences" and Back |
| `about_back_to_face` | About | Back | the face ("I'm OK") |
| `talk_button_answers` | Face | Talk to IRA | "Talking…", the caption "I'm listening.", then "I didn't catch that. Press Talk and try again." (the emulator image has no speech recogniser, so the reply itself is not exercised; the step records that) |
| `medication_not_today_recorded` | Reminder | Not today | the reminder's status is `skipped` on the server, its summary starts "Pressed Not today on the watch.", one skipped dose |

The accessibility check (`journey_accessibility`, every control at least 44 dp) now covers 15 screens,
including the pairing, test-server and about screens. It found three controls under 44 dp on the debug
pairing and test-server screens (Test server… 32 dp, Save 40 dp, Back 36 dp), fixed in #245. On the real Wear OS
image it then found the text field itself (the pairing code and the test-server address) 84 px tall at 320 dpi,
42 dp: a Compose `BasicTextField` gets no minimum touch size. Fixed in #245 too (a 44 dp minimum).

**Run on the build machine, API-only** (no emulator here; `ApiWrist` stands in for the screen, so this
checks the server side and the step logic, not the Compose screens): 9 of 9 steps ok, 8 December 2026
23:33 UTC (`--steps buttons` against the local care server). As recorded:

| Step | Result | Recorded |
|---|---|---|
| `before_buttons_face_quiet` | ok | visible: All well, I'm OK, Help, Talk to IRA, Unpair watch… |
| `about_shown` | ok | tapped About; visible: Open-source licences, Back |
| `about_back_to_face` | ok | tapped Back |
| `talk_button_answers` | ok, 4.0 s | talking, listening and not-heard all seen; captions "I'm listening." then "I didn't catch that. Press Talk and try again."; `reply_exercised: false` |
| `medication_not_today_recorded` | ok, 36.3 s | reminder status `skipped`; "Pressed Not today on the watch. Said not today to the reminder."; skipped doses 1, taken 0 |

The pairing-screen steps need the real screen and run only on the emulator.

**On the emulator (CI, `wear-emulator` and `aosp-emulator` jobs):** the `buttons` and `accessibility` groups run only in the `wear-emulator` job (the `aosp-emulator` job runs the AOSP platform steps, the simulated job the sensor groups). Every run of the job on this branch, as recorded:

| Head | Run | Result |
|---|---|---|
| d9bbdf1, ef55a7e, 029eb0a | 48194635791, 48195325017, 48198865088 | cancelled by the next push before the group was reached (CI cancels an in-progress run of the same branch) |
| 177f5e1 | [48204489053](https://github.com/Praveenkumar101508/ira-care/actions/runs/48204489053) | 73 steps, 70 ok, 3 failed: `test_server_screen_opened` (the "Now: …" line is below the fold on the 454 px face, so the journey never saw it and skipped the four test-server steps after it: the journey's mistake, fixed in c5ba38b), `about_shown` (About was drawn on the round face's bottom edge and the tap there opened nothing, so About, Talk and Not today were skipped: the journey's mistake, fixed in c5ba38b), `accessibility_touch_targets` (the test-server address field 84 px, 42 dp, under the 44 dp rule: the app's fault, fixed in #245 a8247dd; this branch does not carry #245, so the step stays red here until #245 merges) |
| c5ba38b | 48212842741 | cancelled by the next push |
| 827a434 | [48217125002](https://github.com/Praveenkumar101508/ira-care/actions/runs/48217125002) | cut off by the job's 60-minute limit after 73 steps, before the accessibility check: 71 ok, 2 failed. The four test-server steps after the Now line now ran; `test_server_refuses_bad_address` failed because the refusal is written on the message line below Back, off the bottom of the 454 px face (the app's: the line now sits above the field, #245 f335104; the journey also reads it wherever it is, 7b4c4c4); `about_shown` failed because About is laid out past the bottom of a face column that does not scroll, with empty bounds, so no tap can reach it (the app's: the face now scrolls, #245 f335104). The job limit is now 80 minutes (7b4c4c4) |
| 7b4c4c4 | 48225499014 | cancelled by the next push |
| b4fb3b6 | [48227769496](https://github.com/Praveenkumar101508/ira-care/actions/runs/48227769496) | 50 minutes, inside the new limit: 70 steps, 67 ok, 3 failed. The five test-server steps all passed, the refusal read where the build draws it ("Only the server's address, nothing after it."). `about_shown`: About has no place on the screen (empty bounds), so the journey now reports it unreachable instead of tapping the middle of the face (the app's, #245 f335104); About, Back, Talk and Not today were therefore not pressed on this build. `unpair_warning_shown`: the stricter rule called Unpair watch…, drawn at the face's bottom edge, unreachable too (the journey's mistake, fixed in the next commit). `accessibility_touch_targets`: the text field 84 px (the app's, #245 a8247dd) |
| 4bb9e70 (this PR's head) | [48234285434](https://github.com/Praveenkumar101508/ira-care/actions/runs/48234285434) | 51 minutes: **77 steps, 75 ok, 2 failed**, both the app's and both fixed in #245, which this branch does not carry, so they stay red here until #245 merges. `about_shown`: About is drawn past the bottom of a face column that does not scroll (empty bounds), so no tap can reach it; the journey reports it unreachable rather than tapping blind (fixed in #245 f335104, the face scrolls). About, Back, Talk and Not today were therefore not pressed on this build. `accessibility_touch_targets`: the test-server address field is 84 px, 42 dp, under the 44 dp rule (fixed in #245 a8247dd). Everything else passed: pairing, I'm OK, Help and its journey, Unpair watch… and its warning (reachable again after 4bb9e70), all five test-server steps with the refusal read where the build draws it |

## 3. Phone app: `scripts/emulator/phone_smoke.py`

The journey presses every listed control as each account and, for each press, requires that the screen
changed, that what the control promises came up (its target test id), and that no crash words appeared
(`control_outcome` in `scripts/emulator/adbkit.py`): 42 presses in all, as carer (5: the Care, Alerts,
Home and Settings tabs, Account), as family (31: the second person's chip on the home, every tab, Ask now, the Settings tab, appearance including the
light and system modes, accessibility contrast and motion both ways, notifications and push registration,
contacts, privacy, watch set-up, licences and back) and as the wearer (6: Talk from home, read aloud,
speak, Sharing and privacy from home, the Care tab, open Talk). A press that only changes which choice is
selected (Light, Follow the phone) counts as a change; a control drawn under the tab bar is scrolled clear
before it is tapped. The readiness test `test_the_phone_journey_presses_every_listed_control_as_each_account`
checks every test id in those lists against the app's source, so a renamed control fails before an emulator
is started.

**On the emulator (CI, `phone-emulator` job):** every run of the job on this branch, as recorded:

| Head | Run | carer | family | wearer |
|---|---|---|---|---|
| d9bbdf1 | 48194635791 | cancelled by the next push | | |
| ef55a7e | 48195325017 | not reached: Gradle could not fetch from Maven Central (HTTP 429) | | |
| 029eb0a | [48198865088](https://github.com/Praveenkumar101508/ira-care/actions/runs/48198865088) | 5 of 5 ok | 31 pressed, 15 not found: the list pressed "Sharing and privacy" (`home-sharing`), a card only the wearer's home has, so the 13 settings controls after it were looked for on the home screen; and "Back to settings" on the licences screen sits under 1,157 paragraphs of notices, beyond four swipes. The list's mistake, fixed in 177f5e1 | 5 of 5 ok |
| 177f5e1 | [48204489053](https://github.com/Praveenkumar101508/ira-care/actions/runs/48204489053) | 5 of 5 ok | 31 pressed, 12 failed: Light and Follow the phone change only which choice is selected, which the check did not compare (2); Back to settings in Appearance came on screen under the tab bar, so the tap hit the Alerts tab and the 10 settings controls after it were looked for on the wrong screen. The check's mistake, fixed in 815a184. Licences and its Back now pass | 6 of 6 ok, Sharing and privacy included |
| c5ba38b | [48212842741](https://github.com/Praveenkumar101508/ira-care/actions/runs/48212842741) | 5 of 5 ok | 31 pressed, 6 failed: High contrast and Less motion change only their checked state, which the check did not compare (4); Follow the phone was called dead although Light, pressed just before, had changed the selection (the dump lagged); Register this phone changed nothing in words. The first five are the check's mistake, fixed in 827a434; the last is the app's, fixed in #248 | 6 of 6 ok |
| 827a434 | [48217125002](https://github.com/Praveenkumar101508/ira-care/actions/runs/48217125002) | 5 of 5 ok | 31 pressed, 30 ok, 1 failed: `register-push` (the app's, fixed in #248). Every other control did what it promised | 6 of 6 ok |
| b4fb3b6 | [48227769496](https://github.com/Praveenkumar101508/ira-care/actions/runs/48227769496) | 5 of 5 ok | 31 pressed, 29 ok, 2 failed: `register-push` (the app's, #248) and `mode-system` (the emulator dropped the single tap on Light just before, so Follow the phone had nothing to change; the journey now asks for the promised selection and taps once more if the first tap was lost, 14fb675) | 6 of 6 ok |
| 4bb9e70 (this PR's head) | [48234285434](https://github.com/Praveenkumar101508/ira-care/actions/runs/48234285434) | **5 of 5 ok** | **31 pressed, 30 ok, 1 failed: `register-push`** (Register this phone changes nothing on screen: on the emulator the phone cannot register and the app said nothing, fixed in #248; this branch does not carry #248, so the row stays red here until it merges; the journey pressed it twice to be sure). Every other control, Light and Follow the phone with one tap each, both switches both ways, licences and its Back, did what it promised | **6 of 6 ok** |

Every press as the carer and the wearer passed in every run that reached them. The one open row on this head is the app's, not the journey's, and has its fix.

## 4. The owner's list

The owner's own list of broken buttons is still to come and will be added here when it does. Three items
the owner named in advance:

| Item | Where it is handled |
|---|---|
| "Talk doesn't reply" (Galaxy Watch 4) | Task 3a, with the `IraListen` log the owner is sending. On the emulator Talk answers (section 2); the emulator has no recogniser, so the reply path is not what fails there. |
| "IRA's voice sounds robotic" | Task E (a natural voice on the watch and the family app). Not a button failure; noted so it is not lost. |
| "Hey IRA doesn't exist yet" | Task E (design first, `docs/design/WAKE_WORD.md`, built only after approval). |
| iOS family app forgets the appearance setting after a restart | known; iOS work is deferred until the Android launch. The Android app's appearance presses pass in section 3. |

## 5. What this does not show

- The dashboard sweep fills forms with one set of plausible values; a form may still fail on other values.
  It does not drag, hover or use the keyboard alone (the record-and-phone accessibility run covers
  keyboard use of the record: `docs/evidence/browser/ROUND10_RECORD_AND_PHONE_A11Y.md`).
- A control that the server refuses with the right words passes; whether the words are the right words for
  the person reading them is a reading, not a measurement (Task C).
- The watch's Talk reply with a real recogniser is not exercised anywhere here (section 2, section 4).
- The emulator journeys ran in CI on the PR's branch, not on a Galaxy Watch 4 or a phone; the device run is
  Task 4's guided test.
- No run was repeated to make a number better. Run 4 is the one that stands because it is against the fixed
  build, not because it is the best of three.

## 6. Full table, run 4 (the one that stands)

Run: 2026-12-09T01:14:19.419Z against http://localhost:3000 (API http://127.0.0.1:8000). 668 controls; 668 passed, 0 failed.


### coordinator: 329 of 329 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| / | link "Plan" | opens /billing | opened /billing | pass |
| / | link "Research" | opens /research/heart | opened /research/heart | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | pass |
| / | link "Sweep Contact Sweep Contact · Europe/London ALL WELL" | opens /people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0 | opened /people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0 | pass |
| / | link "Sweep Contact Sweep Contact · Europe/London ALL WELL" | opens /people/c2d496e6-9551-469e-b698-7580d5200e6a | opened /people/c2d496e6-9551-469e-b698-7580d5200e6a | pass |
| / | link "Sweep Contact Sweep Contact · Europe/London ALL WELL" | opens /people/ec88f7c6-0481-49f4-a8f0-0cfc61ea7650 | opened /people/ec88f7c6-0481-49f4-a8f0-0cfc61ea7650 | pass |
| / | link "Sweep Contact Sweep Contact · Europe/London ALL WELL" | opens /people/a4ca2970-ef9a-4638-a178-8b9bd6bbc36d | opened /people/a4ca2970-ef9a-4638-a178-8b9bd6bbc36d | pass |
| / | form "Add" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| / | form "Add" | accepted and shown on the page, or refused with words | accepted (4 request(s)), page changed | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /alerts | link "Plan" | opens /billing | opened /billing | pass |
| /alerts | link "Research" | opens /research/heart | opened /research/heart | pass |
| /alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /visits | link "Plan" | opens /billing | opened /billing | pass |
| /visits | link "Research" | opens /research/heart | opened /research/heart | pass |
| /visits | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /visits | form "Plan a visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Choose a person and a start time. | pass |
| /visits | form "Plan a visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| Something in the form was not accepted: planned end. Check those and try | pass |
| /team | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /team | link "Plan" | opens /billing | opened /billing | pass |
| /team | link "Research" | opens /research/heart | opened /research/heart | pass |
| /team | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | pass |
| /team | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | link "Plan" | opens /billing | opened /billing | pass |
| /search | link "Research" | opens /research/heart | opened /research/heart | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=overview | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=overview | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=overview | link "Overview" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=overview | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=overview | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=overview | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=overview | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=overview | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=overview | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=overview | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=overview | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=overview | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=profile | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=profile | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=profile | link "Profile" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=profile | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=profile | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=profile | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=profile | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=profile | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=profile | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=profile | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=profile | button "Show entry instructions" | something visible happens, with no error | the page changed; 1 request(s); | pass |
| /people/{person}?tab=profile | button "Pair a new watch" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=profile | form "Add to circle (called first)" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=profile | form "Add to circle (called first)" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=profile | form "Send the invitation" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=profile | form "Send the invitation" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/invitations -> 400 \| the invitation could not be issued | pass |
| /people/{person}?tab=profile | form "Save" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=profile | form "Save" | accepted and shown on the page, or refused with words | accepted (13 request(s)) | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=plan | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=plan | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=plan | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=plan | link "Care plan" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=plan | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=plan | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=plan | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=plan | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=plan | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=plan | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=plan | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=plan | button "Write the care plan" | something visible happens, with no error | the page changed; said: Say why the plan is changing. The plan is empty: write at least one section. | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=health | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=health | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=health | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=health | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=health | link "Health and wellbeing" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=health | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=health | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=health | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=health | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=health | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=health | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=health | link "browser watch" | opens /watch | opened /watch | pass |
| /people/{person}?tab=health | button "Create a pairing code" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=health | form "Pair this watch" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=health | form "Pair this watch" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/devices/claim -> 404 \| No watch is showing that code. Check it, or open IRA CARE on the  | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=care | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=care | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=care | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=care | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=care | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=care | link "Visits and medication" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=care | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=care | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=care | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=care | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=care | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=care | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=care | button "Carer has arrived" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Add routine" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Add routine" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Add medication" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Add medication" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Save settings" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Save settings" | accepted and shown on the page, or refused with words | refused: PUT /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/settings -> 422 \| Something in the form was not accepted: fall impact g, fall still thres | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=timeline | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=timeline | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=timeline | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=timeline | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=timeline | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=timeline | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=timeline | link "Timeline" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=timeline | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=timeline | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=timeline | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=timeline | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=timeline | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=alerts | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=alerts | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=alerts | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=alerts | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=alerts | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=alerts | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=alerts | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=alerts | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=alerts | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=alerts | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=alerts | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=ira | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=ira | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=ira | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=ira | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=ira | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=ira | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=ira | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=ira | link "IRA" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=ira | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=ira | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=ira | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=ira | button "Done" | something visible happens, with no error | the page changed; 17 request(s); | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Add the reminder" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=ira | form "Add the reminder" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=reports | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=reports | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=reports | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=reports | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=reports | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=reports | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=reports | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=reports | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=reports | link "Reports" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=reports | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=reports | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=reports | button "Yesterday's daily report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=reports | button "Last week's family report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=search | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=search | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=search | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=search | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=search | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=search | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=search | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=search | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=search | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=search | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=search | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=search | form "Search" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=access | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=access | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=access | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=access | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=access | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=access | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=access | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=access | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=access | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=access | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=access | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=access | link "Access" | the page already open: stays | stayed, as it should | pass |
| /billing | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /billing | link "People" | opens / | opened / | pass |
| /billing | link "Alerts" | opens /alerts | opened /alerts | pass |
| /billing | link "Visit plan" | opens /visits | opened /visits | pass |
| /billing | link "Caseload" | opens /team | opened /team | pass |
| /billing | link "Search" | opens /search | opened /search | pass |
| /billing | link "Plan" | the page already open: stays | stayed, as it should | pass |
| /billing | link "Research" | opens /research/heart | opened /research/heart | pass |
| /research/heart | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /research/heart | link "People" | opens / | opened / | pass |
| /research/heart | link "Alerts" | opens /alerts | opened /alerts | pass |
| /research/heart | link "Visit plan" | opens /visits | opened /visits | pass |
| /research/heart | link "Caseload" | opens /team | opened /team | pass |
| /research/heart | link "Search" | opens /search | opened /search | pass |
| /research/heart | link "Plan" | opens /billing | opened /billing | pass |
| /research/heart | link "Research" | the page already open: stays | stayed, as it should | pass |
| /research/heart | button "Run" | something visible happens, with no error | the page changed; 1 request(s); | pass |
| /admin/devices | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /admin/devices | link "People" | opens / | opened / | pass |
| /admin/devices | link "Alerts" | opens /alerts | opened /alerts | pass |
| /admin/devices | link "Visit plan" | opens /visits | opened /visits | pass |
| /admin/devices | link "Caseload" | opens /team | opened /team | pass |
| /admin/devices | link "Search" | opens /search | opened /search | pass |
| /admin/devices | link "Plan" | opens /billing | opened /billing | pass |
| /admin/devices | link "Research" | opens /research/heart | opened /research/heart | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### family: 237 of 237 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /visits | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /visits | form "Plan a visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Choose a person and a start time. | pass |
| /visits | form "Plan a visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| Something in the form was not accepted: planned end. Check those and try | pass |
| /team | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=overview | link "Overview" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=overview | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=overview | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=overview | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=overview | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=overview | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=overview | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=overview | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=overview | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=profile | link "Profile" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=profile | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=profile | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=profile | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=profile | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=profile | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=profile | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=profile | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | form "form 1" | read-only for this role: every field disabled, nothing to submit | 6 field(s), all disabled; no submit button | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=plan | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=plan | link "Care plan" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=plan | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=plan | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=plan | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=plan | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=plan | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=plan | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=health | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=health | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=health | link "Health and wellbeing" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=health | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=health | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=health | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=health | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=health | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=health | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | link "browser watch" | opens /watch | opened /watch | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=care | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=care | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=care | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=care | link "Visits and medication" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=care | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=care | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=care | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=care | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=care | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=care | button "Carer has arrived" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "form 2" | read-only for this role: every field disabled, nothing to submit | 28 field(s), all disabled; no submit button | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=timeline | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=timeline | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=timeline | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=timeline | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=timeline | link "Timeline" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=timeline | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=timeline | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=timeline | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=timeline | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=alerts | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=alerts | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=alerts | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=alerts | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=alerts | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=alerts | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=alerts | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=alerts | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=ira | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=ira | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=ira | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=ira | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=ira | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=ira | link "IRA" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=ira | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=ira | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=ira | button "Done" | something visible happens, with no error | the page changed; 17 request(s); | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Add the reminder" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=ira | form "Add the reminder" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=reports | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=reports | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=reports | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=reports | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=reports | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=reports | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=reports | link "Reports" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=reports | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=reports | button "Yesterday's daily report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=reports | button "Last week's family report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=search | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=search | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=search | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=search | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=search | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=search | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=search | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=search | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=search | form "Search" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=access | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=access | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=access | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=access | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=access | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=access | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=access | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=access | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=access | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### viewer: 99 of 99 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /team | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner, or refuses the record | refused in words: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been  | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### nobody: 3 of 3 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| /login | form 1 (empty) | disabled or refused with words | submit disabled | pass |
| /signup | form 1 (empty) | disabled or refused with words | submit disabled | pass |
| /join | form 1 (empty) | disabled or refused with words | submit disabled | pass |

## 7. Full tables, runs 1 to 3

<details><summary>Run 1, every control</summary>

Run: 2026-12-08T23:31:59.729Z against http://localhost:3000 (API http://127.0.0.1:8000). 659 controls; 511 passed, 148 failed.


### coordinator: 252 of 321 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | banner: · nobody has responded; banner: · nobody has responded | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| / | link "People" | opens / | stayed on the page | FAIL: banner: · nobody has responded; banner: · nobody has responded; the link did not change the page |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| / | link "Plan" | opens /billing | opened /billing | pass |
| / | link "Research" | opens /research/heart | opened /research/heart | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | pass |
| / | form "Add" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| / | form "Add" | accepted and shown on the page, or refused with words | accepted (4 request(s)), page changed | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /alerts | link "Alerts" | opens /alerts | stayed on the page | FAIL: the link did not change the page |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /alerts | link "Plan" | opens /billing | opened /billing | pass |
| /alerts | link "Research" | opens /research/heart | opened /research/heart | pass |
| /alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | opens /visits | stayed on the page | FAIL: banner: IRA CARE; the link did not change the page |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /visits | link "Plan" | opens /billing | opened /billing | pass |
| /visits | link "Research" | opens /research/heart | opened /research/heart | pass |
| /visits | form "Plan a visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Choose a person and a start time. | pass |
| /visits | form "Plan a visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | FAIL: console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | opens /team | stayed on the page | FAIL: banner: IRA CARE; the link did not change the page |
| /team | link "Search" | opens /search | opened /search | pass |
| /team | link "Plan" | opens /billing | opened /billing | pass |
| /team | link "Research" | opens /research/heart | opened /research/heart | pass |
| /team | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /team | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | opens /search | stayed on the page | FAIL: banner: IRA CARE; the link did not change the page |
| /search | link "Plan" | opens /billing | opened /billing | pass |
| /search | link "Research" | opens /research/heart | opened /research/heart | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=overview | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=overview | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=overview | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=overview | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=overview | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=overview | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=overview | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=overview | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=overview | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=overview | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=overview | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=overview | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=profile | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=profile | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=profile | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=profile | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=profile | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=profile | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=profile | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=profile | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=profile | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=profile | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=profile | button "Show entry instructions" | something visible happens, with no error | the page changed; 1 request(s); | pass |
| /people/{person}?tab=profile | button "Pair a new watch" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=profile | form "Add to circle (called first)" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=profile | form "Add to circle (called first)" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=profile | form "Send the invitation" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=profile | form "Send the invitation" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=profile | form "Save" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=profile | form "Save" | accepted and shown on the page, or refused with words | accepted (13 request(s)) | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=plan | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=plan | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=plan | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=plan | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=plan | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=plan | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=plan | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=plan | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=plan | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=plan | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=plan | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=plan | button "Write the care plan" | something visible happens, with no error | the page changed; | FAIL: banner: Say why the plan is changing. The plan is empty: write at least one section. |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=health | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=health | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=health | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=health | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=health | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=health | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=health | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=health | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=health | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=health | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=health | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=health | link "browser watch" | opens /watch | opened /watch | pass |
| /people/{person}?tab=health | button "Create a pairing code" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=health | form "Pair this watch" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=health | form "Pair this watch" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/devices/claim -> 404 \| The server answered 404. | FAIL: console: Failed to load resource: the server responded with a status of 404 (Not Found) |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=care | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=care | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=care | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=care | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=care | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=care | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=care | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=care | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=care | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=care | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=care | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=care | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=care | form "Plan the visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Plan the visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | FAIL: console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) |
| /people/{person}?tab=care | form "Add routine" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Add routine" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Add medication" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Add medication" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Save settings" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Save settings" | accepted and shown on the page, or refused with words | refused: PUT /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/settings -> 422 \| The server answered 422. | FAIL: console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=timeline | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=timeline | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=timeline | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=timeline | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=timeline | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=timeline | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=timeline | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=timeline | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=timeline | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=timeline | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=timeline | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=timeline | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=timeline | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=alerts | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=alerts | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=alerts | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=alerts | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=alerts | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=alerts | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=alerts | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=alerts | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=alerts | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=alerts | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=alerts | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=ira | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=ira | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=ira | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=ira | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=ira | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=ira | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=ira | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=ira | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=ira | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=ira | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=ira | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403) with no wor |
| /people/{person}?tab=ira | form "Save how IRA speaks" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403) with no wor |
| /people/{person}?tab=ira | form "Add the reminder" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=ira | form "Add the reminder" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403) with no wor |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=reports | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=reports | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=reports | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=reports | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=reports | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=reports | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=reports | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=reports | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=reports | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=reports | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=reports | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=reports | button "Yesterday's daily report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=reports | button "Last week's family report" | something visible happens, with no error | the page changed; 14 request(s); | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=search | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=search | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=search | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=search | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=search | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=search | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=search | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=search | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=search | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=search | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=search | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=search | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=search | form "Search" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=access | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=access | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=access | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=access | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=access | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=access | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=access | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=access | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=access | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=access | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=access | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=access | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | stayed on the page | FAIL: the link did not change the page |
| /billing | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /billing | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /billing | link "Alerts" | opens /alerts | opened /alerts | pass |
| /billing | link "Visit plan" | opens /visits | opened /visits | pass |
| /billing | link "Caseload" | opens /team | opened /team | pass |
| /billing | link "Search" | opens /search | opened /search | pass |
| /billing | link "Plan" | opens /billing | stayed on the page | FAIL: the link did not change the page |
| /billing | link "Research" | opens /research/heart | opened /research/heart | pass |
| /research/heart | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /research/heart | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /research/heart | link "Alerts" | opens /alerts | opened /alerts | pass |
| /research/heart | link "Visit plan" | opens /visits | opened /visits | pass |
| /research/heart | link "Caseload" | opens /team | opened /team | pass |
| /research/heart | link "Search" | opens /search | opened /search | pass |
| /research/heart | link "Plan" | opens /billing | opened /billing | pass |
| /research/heart | link "Research" | opens /research/heart | stayed on the page | FAIL: the link did not change the page |
| /research/heart | button "Run" | something visible happens, with no error | the page changed; 1 request(s); | pass |
| /admin/devices | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /admin/devices | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /admin/devices | link "Alerts" | opens /alerts | opened /alerts | pass |
| /admin/devices | link "Visit plan" | opens /visits | opened /visits | pass |
| /admin/devices | link "Caseload" | opens /team | opened /team | pass |
| /admin/devices | link "Search" | opens /search | opened /search | pass |
| /admin/devices | link "Plan" | opens /billing | opened /billing | pass |
| /admin/devices | link "Research" | opens /research/heart | opened /research/heart | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### family: 174 of 236 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | banner: · nobody has responded; banner: · nobody has responded | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| / | link "People" | opens / | stayed on the page | FAIL: banner: · nobody has responded; banner: · nobody has responded; the link did not change the page |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /alerts | link "Alerts" | opens /alerts | stayed on the page | FAIL: the link did not change the page |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | opens /visits | stayed on the page | FAIL: the link did not change the page |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /visits | form "Plan a visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Choose a person and a start time. | pass |
| /visits | form "Plan a visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | FAIL: console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | opens /team | stayed on the page | FAIL: banner: IRA CARE; the link did not change the page |
| /team | link "Search" | opens /search | opened /search | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | opens /search | stayed on the page | FAIL: the link did not change the page |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=overview | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=overview | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=overview | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=overview | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=overview | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=overview | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=overview | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=overview | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=overview | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | FAIL: banner: IRA CARE |
| /people/{person}?tab=profile | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=profile | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=profile | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=profile | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=profile | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=profile | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=profile | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=profile | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=profile | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | form "form 1" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=profile | form "form 1" | accepted and shown on the page, or refused with words | submit disabled | FAIL: submit stayed disabled after every field was filled |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=plan | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=plan | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=plan | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=plan | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=plan | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=plan | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=plan | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=plan | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=health | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=health | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=health | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=health | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=health | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=health | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=health | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=health | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=health | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | link "browser watch" | opens /watch | opened /watch | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=care | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=care | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=care | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=care | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=care | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=care | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=care | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=care | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=care | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=care | form "Plan the visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Plan the visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | FAIL: console: Failed to load resource: the server responded with a status of 422 (Unprocessable Content) |
| /people/{person}?tab=care | form "form 2" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=care | form "form 2" | accepted and shown on the page, or refused with words | submit disabled | FAIL: submit stayed disabled after every field was filled |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=timeline | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=timeline | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=timeline | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=timeline | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=timeline | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=timeline | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=timeline | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=timeline | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=timeline | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=timeline | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=alerts | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=alerts | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=alerts | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=alerts | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=alerts | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=alerts | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=alerts | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=alerts | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=ira | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=ira | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=ira | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=ira | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=ira | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=ira | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=ira | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=ira | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=ira | button "Done" | something visible happens, with no error | the page changed; 17 request(s); | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=ira | form "Save how IRA speaks" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403) with no wor |
| /people/{person}?tab=ira | form "Save how IRA speaks" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403) with no wor |
| /people/{person}?tab=ira | form "Add the reminder" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=ira | form "Add the reminder" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); refused (GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403) with no wor |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=reports | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=reports | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=reports | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=reports | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=reports | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=reports | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=reports | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=reports | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=reports | button "Yesterday's daily report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=reports | button "Last week's family report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=search | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=search | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=search | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=search | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=search | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=search | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=search | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=search | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=search | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | stayed on the page | FAIL: the link did not change the page |
| /people/{person}?tab=search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=search | form "Search" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | FAIL: banner: · nobody has responded; banner: · nobody has responded |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=access | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=access | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=access | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=access | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=access | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=access | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=access | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | FAIL: console: Failed to load resource: the server responded with a status of 403 (Forbidden); request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=access | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=access | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### viewer: 82 of 99 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| / | link "People" | opens / | stayed on the page | FAIL: the link did not change the page |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | opens /alerts | stayed on the page | FAIL: the link did not change the page |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | opens /visits | stayed on the page | FAIL: the link did not change the page |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | FAIL: banner: IRA CARE |
| /team | link "Caseload" | opens /team | stayed on the page | FAIL: the link did not change the page |
| /team | link "Search" | opens /search | opened /search | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | opens /search | stayed on the page | FAIL: the link did not change the page |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### nobody: 3 of 3 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| /login | form 1 (empty) | disabled or refused with words | submit disabled | pass |
| /signup | form 1 (empty) | disabled or refused with words | submit disabled | pass |
| /join | form 1 (empty) | disabled or refused with words | submit disabled | pass |

</details>

<details><summary>Run 2, every control</summary>

Run: 2026-12-09T00:05:12.206Z against http://localhost:3000 (API http://127.0.0.1:8000). 666 controls; 621 passed, 45 failed.


### coordinator: 305 of 325 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| / | link "Plan" | opens /billing | opened /billing | pass |
| / | link "Research" | opens /research/heart | opened /research/heart | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| / | link "Sweep Contact" | opens /people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0 | opened /people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0 | FAIL: request GET /api/v1/care/people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0/transcripts?limit=500 -> 403 |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | FAIL: request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | pass |
| / | form "Add" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| / | form "Add" | accepted and shown on the page, or refused with words | accepted (4 request(s)), page changed | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /alerts | link "Plan" | opens /billing | opened /billing | pass |
| /alerts | link "Research" | opens /research/heart | opened /research/heart | pass |
| /alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /visits | link "Plan" | opens /billing | opened /billing | pass |
| /visits | link "Research" | opens /research/heart | opened /research/heart | pass |
| /visits | form "Plan a visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Choose a person and a start time. | pass |
| /visits | form "Plan a visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | FAIL: refused with a status number instead of words: The server answered 422. |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /team | link "Plan" | opens /billing | opened /billing | pass |
| /team | link "Research" | opens /research/heart | opened /research/heart | pass |
| /team | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /team | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | FAIL: request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | link "Plan" | opens /billing | opened /billing | pass |
| /search | link "Research" | opens /research/heart | opened /research/heart | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=overview | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=overview | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=overview | link "Overview" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=overview | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=overview | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=overview | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=overview | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=overview | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=overview | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=overview | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=overview | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=overview | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=profile | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=profile | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=profile | link "Profile" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=profile | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=profile | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=profile | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=profile | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=profile | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=profile | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=profile | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=profile | button "Show entry instructions" | something visible happens, with no error | the page changed; 1 request(s); | pass |
| /people/{person}?tab=profile | button "Pair a new watch" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=profile | form "Add to circle (called first)" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=profile | form "Add to circle (called first)" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=profile | form "Send the invitation" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=profile | form "Send the invitation" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/invitations -> 400 \| The server answered 400. | FAIL: refused with a status number instead of words: The server answered 400. |
| /people/{person}?tab=profile | form "Save" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=profile | form "Save" | accepted and shown on the page, or refused with words | accepted (13 request(s)) | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=plan | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=plan | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=plan | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=plan | link "Care plan" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=plan | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=plan | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=plan | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=plan | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=plan | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=plan | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=plan | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=plan | button "Write the care plan" | something visible happens, with no error | the page changed; said: Say why the plan is changing. The plan is empty: write at least one section. | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=health | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=health | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=health | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=health | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=health | link "Health and wellbeing" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=health | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=health | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=health | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=health | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=health | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=health | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=health | link "browser watch" | opens /watch | opened /watch | pass |
| /people/{person}?tab=health | button "Create a pairing code" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=health | form "Pair this watch" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=health | form "Pair this watch" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/devices/claim -> 404 \| The server answered 404. | FAIL: refused with a status number instead of words: The server answered 404. |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=care | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=care | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=care | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=care | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=care | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=care | link "Visits and medication" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=care | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=care | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=care | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=care | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=care | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=care | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=care | form "Plan the visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Plan the visit" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Add routine" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Add routine" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Add medication" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Add medication" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Save settings" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Save settings" | accepted and shown on the page, or refused with words | refused: PUT /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/settings -> 422 \| The server answered 422. | FAIL: refused with a status number instead of words: The server answered 422. |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=timeline | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=timeline | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=timeline | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=timeline | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=timeline | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=timeline | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=timeline | link "Timeline" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=timeline | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=timeline | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=timeline | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=timeline | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=timeline | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=alerts | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=alerts | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=alerts | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=alerts | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=alerts | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=alerts | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=alerts | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=alerts | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=alerts | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=alerts | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=alerts | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=ira | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=ira | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=ira | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=ira | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=ira | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=ira | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=ira | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=ira | link "IRA" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=ira | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=ira | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=ira | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=ira | button "Done" | something visible happens, with no error | the page changed; 17 request(s); | pass |
| /people/{person}?tab=ira | button "Change" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | button "Clear this day" | something visible happens, with no error | the page changed; 1 request(s); | FAIL: request DELETE /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/memory/2026-12-08 -> 403; banner: The server answered 403. |
| /people/{person}?tab=ira | form "Save how IRA speaks" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Add the reminder" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=ira | form "Add the reminder" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=reports | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=reports | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=reports | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=reports | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=reports | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=reports | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=reports | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=reports | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=reports | link "Reports" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=reports | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=reports | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=reports | button "Yesterday's daily report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=reports | button "Last week's family report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=search | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=search | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=search | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=search | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=search | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=search | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=search | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=search | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=search | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=search | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=search | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=search | form "Search" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=access | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=access | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=access | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=access | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=access | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=access | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=access | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=access | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=access | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=access | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=access | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=access | link "Access" | the page already open: stays | stayed, as it should | pass |
| /billing | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /billing | link "People" | opens / | opened / | pass |
| /billing | link "Alerts" | opens /alerts | opened /alerts | pass |
| /billing | link "Visit plan" | opens /visits | opened /visits | pass |
| /billing | link "Caseload" | opens /team | opened /team | pass |
| /billing | link "Search" | opens /search | opened /search | pass |
| /billing | link "Plan" | the page already open: stays | stayed, as it should | pass |
| /billing | link "Research" | opens /research/heart | opened /research/heart | pass |
| /research/heart | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /research/heart | link "People" | opens / | opened / | pass |
| /research/heart | link "Alerts" | opens /alerts | opened /alerts | pass |
| /research/heart | link "Visit plan" | opens /visits | opened /visits | pass |
| /research/heart | link "Caseload" | opens /team | opened /team | pass |
| /research/heart | link "Search" | opens /search | opened /search | pass |
| /research/heart | link "Plan" | opens /billing | opened /billing | pass |
| /research/heart | link "Research" | the page already open: stays | stayed, as it should | pass |
| /research/heart | button "Run" | something visible happens, with no error | the page changed; 1 request(s); | pass |
| /admin/devices | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /admin/devices | link "People" | opens / | opened / | pass |
| /admin/devices | link "Alerts" | opens /alerts | opened /alerts | pass |
| /admin/devices | link "Visit plan" | opens /visits | opened /visits | pass |
| /admin/devices | link "Caseload" | opens /team | opened /team | pass |
| /admin/devices | link "Search" | opens /search | opened /search | pass |
| /admin/devices | link "Plan" | opens /billing | opened /billing | pass |
| /admin/devices | link "Research" | opens /research/heart | opened /research/heart | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### family: 225 of 239 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | FAIL: request GET /api/v1/care/people/83bc4742-e46c-4fa3-bab9-27500cd5046b/transcripts?limit=500 -> 403 |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /visits | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /visits | form "Plan a visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Choose a person and a start time. | pass |
| /visits | form "Plan a visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| The server answered 422. | FAIL: refused with a status number instead of words: The server answered 422. |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=overview | link "Overview" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=overview | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=overview | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=overview | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=overview | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=overview | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=overview | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=overview | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=overview | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=profile | link "Profile" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=profile | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=profile | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=profile | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=profile | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=profile | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=profile | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=profile | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | form "form 1" | read-only for this role: every field disabled, nothing to submit | 6 field(s), all disabled; no submit button | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=plan | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=plan | link "Care plan" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=plan | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=plan | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=plan | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=plan | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=plan | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=plan | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=health | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=health | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=health | link "Health and wellbeing" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=health | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=health | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=health | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=health | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=health | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=health | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | link "browser watch" | opens /watch | opened /watch | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=care | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=care | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=care | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=care | link "Visits and medication" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=care | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=care | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=care | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=care | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=care | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=care | button "Carer has arrived" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "form 2" | read-only for this role: every field disabled, nothing to submit | 28 field(s), all disabled; no submit button | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=timeline | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=timeline | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=timeline | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=timeline | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=timeline | link "Timeline" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=timeline | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=timeline | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=timeline | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=timeline | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=alerts | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=alerts | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=alerts | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=alerts | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=alerts | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=alerts | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=alerts | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=alerts | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=ira | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=ira | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=ira | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=ira | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=ira | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=ira | link "IRA" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=ira | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=ira | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=ira | button "Done" | something visible happens, with no error | the page changed; 17 request(s); | pass |
| /people/{person}?tab=ira | button "Change" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | button "Clear this day" | something visible happens, with no error | the page changed; 17 request(s); | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Add the reminder" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=ira | form "Add the reminder" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=reports | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=reports | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=reports | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=reports | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=reports | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=reports | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=reports | link "Reports" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=reports | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=reports | button "Yesterday's daily report" | something visible happens, with no error | the page changed; 14 request(s); | pass |
| /people/{person}?tab=reports | button "Last week's family report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=search | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=search | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=search | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=search | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=search | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=search | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=search | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=search | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=search | form "Search" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | FAIL: request GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 |
| /people/{person}?tab=access | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=access | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=access | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=access | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=access | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=access | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=access | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=access | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=access | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### viewer: 88 of 99 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | banner: The server answered 404. Not connected: this record could not be loaded. Trying again. | FAIL: banner: The server answered 404. Not connected: this record could not be loaded. Trying again. |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### nobody: 3 of 3 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| /login | form 1 (empty) | disabled or refused with words | submit disabled | pass |
| /signup | form 1 (empty) | disabled or refused with words | submit disabled | pass |
| /join | form 1 (empty) | disabled or refused with words | submit disabled | pass |

</details>

<details><summary>Run 3, every control</summary>

Run: 2026-12-09T00:39:56.545Z against http://localhost:3000 (API http://127.0.0.1:8000). 666 controls; 654 passed, 12 failed.


### coordinator: 326 of 327 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| / | link "Plan" | opens /billing | opened /billing | pass |
| / | link "Research" | opens /research/heart | opened /research/heart | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | pass |
| / | link "Sweep Contact Sweep Contact · Europe/London ALL WELL" | opens /people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0 | opened /people/4a8ecbb0-2c46-447e-aaaf-3216a3f98ba0 | pass |
| / | link "Sweep Contact Sweep Contact · Europe/London ALL WELL" | opens /people/c2d496e6-9551-469e-b698-7580d5200e6a | opened /people/c2d496e6-9551-469e-b698-7580d5200e6a | pass |
| / | form "Add" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| / | form "Add" | accepted and shown on the page, or refused with words | accepted (4 request(s)), page changed | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /alerts | link "Plan" | opens /billing | opened /billing | pass |
| /alerts | link "Research" | opens /research/heart | opened /research/heart | pass |
| /alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /visits | link "Plan" | opens /billing | opened /billing | pass |
| /visits | link "Research" | opens /research/heart | opened /research/heart | pass |
| /visits | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /visits | form "Plan a visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Choose a person and a start time. | pass |
| /visits | form "Plan a visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| Something in the form was not accepted: planned end. Check those and try | pass |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /team | link "Plan" | opens /billing | opened /billing | pass |
| /team | link "Research" | opens /research/heart | opened /research/heart | pass |
| /team | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | pass |
| /team | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | link "Plan" | opens /billing | opened /billing | pass |
| /search | link "Research" | opens /research/heart | opened /research/heart | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=overview | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=overview | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=overview | link "Overview" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=overview | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=overview | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=overview | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=overview | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=overview | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=overview | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=overview | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=overview | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=overview | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=profile | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=profile | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=profile | link "Profile" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=profile | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=profile | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=profile | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=profile | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=profile | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=profile | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=profile | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=profile | button "Show entry instructions" | something visible happens, with no error | the page changed; 1 request(s); | FAIL: console: Access to fetch at 'http://127.0.0.1:8000/api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/access-notes' from origin 'http://localhost:3000' has been blocked by CORS policy: No 'Access |
| /people/{person}?tab=profile | button "Pair a new watch" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=profile | form "Add to circle (called first)" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=profile | form "Add to circle (called first)" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=profile | form "Send the invitation" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=profile | form "Send the invitation" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/invitations -> 400 \| the invitation could not be issued | pass |
| /people/{person}?tab=profile | form "Save" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=profile | form "Save" | accepted and shown on the page, or refused with words | accepted (13 request(s)) | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=plan | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=plan | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=plan | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=plan | link "Care plan" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=plan | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=plan | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=plan | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=plan | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=plan | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=plan | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=plan | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=plan | button "Write the care plan" | something visible happens, with no error | the page changed; said: Say why the plan is changing. The plan is empty: write at least one section. | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=health | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=health | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=health | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=health | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=health | link "Health and wellbeing" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=health | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=health | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=health | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=health | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=health | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=health | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=health | link "browser watch" | opens /watch | opened /watch | pass |
| /people/{person}?tab=health | button "Create a pairing code" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=health | form "Pair this watch" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=health | form "Pair this watch" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/devices/claim -> 404 \| No watch is showing that code. Check it, or open IRA CARE on the  | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=care | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=care | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=care | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=care | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=care | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=care | link "Visits and medication" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=care | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=care | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=care | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=care | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=care | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=care | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=care | button "Carer has arrived" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Add routine" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Add routine" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Add medication" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=care | form "Add medication" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "Save settings" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Save settings" | accepted and shown on the page, or refused with words | refused: PUT /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/settings -> 422 \| Something in the form was not accepted: fall impact g, fall still thres | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=timeline | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=timeline | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=timeline | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=timeline | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=timeline | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=timeline | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=timeline | link "Timeline" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=timeline | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=timeline | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=timeline | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=timeline | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=timeline | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=alerts | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=alerts | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=alerts | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=alerts | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=alerts | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=alerts | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=alerts | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=alerts | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=alerts | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=alerts | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=alerts | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=ira | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=ira | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=ira | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=ira | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=ira | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=ira | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=ira | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=ira | link "IRA" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=ira | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=ira | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=ira | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=ira | button "Done" | something visible happens, with no error | the page changed; 17 request(s); | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Add the reminder" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=ira | form "Add the reminder" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=reports | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=reports | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=reports | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=reports | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=reports | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=reports | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=reports | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=reports | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=reports | link "Reports" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=reports | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=reports | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=reports | button "Yesterday's daily report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=reports | button "Last week's family report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=search | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=search | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=search | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=search | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=search | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=search | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=search | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=search | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=search | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=search | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=search | link "Access" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=access | pass |
| /people/{person}?tab=search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=search | form "Search" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | link "Plan" | opens /billing | opened /billing | pass |
| /people/{person}?tab=access | link "Research" | opens /research/heart | opened /research/heart | pass |
| /people/{person}?tab=access | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=access | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=access | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=access | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=access | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=access | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=access | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=access | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=access | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=access | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=access | link "Access" | the page already open: stays | stayed, as it should | pass |
| /billing | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /billing | link "People" | opens / | opened / | pass |
| /billing | link "Alerts" | opens /alerts | opened /alerts | pass |
| /billing | link "Visit plan" | opens /visits | opened /visits | pass |
| /billing | link "Caseload" | opens /team | opened /team | pass |
| /billing | link "Search" | opens /search | opened /search | pass |
| /billing | link "Plan" | the page already open: stays | stayed, as it should | pass |
| /billing | link "Research" | opens /research/heart | opened /research/heart | pass |
| /research/heart | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /research/heart | link "People" | opens / | opened / | pass |
| /research/heart | link "Alerts" | opens /alerts | opened /alerts | pass |
| /research/heart | link "Visit plan" | opens /visits | opened /visits | pass |
| /research/heart | link "Caseload" | opens /team | opened /team | pass |
| /research/heart | link "Search" | opens /search | opened /search | pass |
| /research/heart | link "Plan" | opens /billing | opened /billing | pass |
| /research/heart | link "Research" | the page already open: stays | stayed, as it should | pass |
| /research/heart | button "Run" | something visible happens, with no error | the page changed; 1 request(s); | pass |
| /admin/devices | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /admin/devices | link "People" | opens / | opened / | pass |
| /admin/devices | link "Alerts" | opens /alerts | opened /alerts | pass |
| /admin/devices | link "Visit plan" | opens /visits | opened /visits | pass |
| /admin/devices | link "Caseload" | opens /team | opened /team | pass |
| /admin/devices | link "Search" | opens /search | opened /search | pass |
| /admin/devices | link "Plan" | opens /billing | opened /billing | pass |
| /admin/devices | link "Research" | opens /research/heart | opened /research/heart | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### family: 237 of 237 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2 | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=visits | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=alerts | pass |
| / | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| / | link "Uday" | opens /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | opened /people/83bc4742-e46c-4fa3-bab9-27500cd5046b?tab=health | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /visits | link "Praveen" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /visits | form "Plan a visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Choose a person and a start time. | pass |
| /visits | form "Plan a visit" | accepted and shown on the page, or refused with words | refused: POST /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/visits -> 422 \| Something in the form was not accepted: planned end. Check those and try | pass |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=overview | link "Overview" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=overview | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=overview | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=overview | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=overview | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=overview | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=overview | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=overview | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=overview | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=profile | link "Profile" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=profile | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=profile | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=profile | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=profile | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=profile | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=profile | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=profile | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=profile | form "form 1" | read-only for this role: every field disabled, nothing to submit | 6 field(s), all disabled; no submit button | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=plan | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=plan | link "Care plan" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=plan | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=plan | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=plan | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=plan | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=plan | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=plan | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=health | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=health | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=health | link "Health and wellbeing" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=health | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=health | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=health | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=health | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=health | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=health | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=health | link "browser watch" | opens /watch | opened /watch | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=care | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=care | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=care | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=care | link "Visits and medication" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=care | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=care | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=care | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=care | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=care | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=care | button "Carer has arrived" | something visible happens, with no error | the page changed; 13 request(s); | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | accepted empty (13 request(s)) | pass |
| /people/{person}?tab=care | form "Carer has left: record the visit" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=care | form "form 2" | read-only for this role: every field disabled, nothing to submit | 28 field(s), all disabled; no submit button | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=timeline | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=timeline | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=timeline | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=timeline | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=timeline | link "Timeline" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=timeline | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=timeline | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=timeline | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=timeline | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=alerts | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=alerts | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=alerts | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=alerts | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=alerts | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=alerts | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=alerts | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=alerts | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=alerts | button "Record the outcome" | something visible happens, with no error | the page changed; | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=ira | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=ira | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=ira | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=ira | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=ira | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=ira | link "IRA" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=ira | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=ira | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=ira | button "Done" | something visible happens, with no error | the page changed; 17 request(s); | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Save how IRA speaks" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=ira | form "Add the reminder" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | nothing happened | pass |
| /people/{person}?tab=ira | form "Add the reminder" | accepted and shown on the page, or refused with words | refused: GET /api/v1/care/people/a426215b-c9a2-462a-b19d-e49208a0b2f2/transcripts?limit=500 -> 403 | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=reports | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=reports | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=reports | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=reports | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=reports | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=reports | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=reports | link "Reports" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=reports | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| /people/{person}?tab=reports | button "Yesterday's daily report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=reports | button "Last week's family report" | something visible happens, with no error | 14 request(s); | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=search | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=search | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=search | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=search | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=search | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=search | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=search | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=search | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /people/{person}?tab=search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | submit disabled while empty | pass |
| /people/{person}?tab=search | form "Search" | accepted and shown on the page, or refused with words | accepted (13 request(s)), page changed | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | link "Overview" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=overview | pass |
| /people/{person}?tab=access | link "Profile" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=profile | pass |
| /people/{person}?tab=access | link "Care plan" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=plan | pass |
| /people/{person}?tab=access | link "Health and wellbeing" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=health | pass |
| /people/{person}?tab=access | link "Visits and medication" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=care | pass |
| /people/{person}?tab=access | link "Timeline" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=timeline | pass |
| /people/{person}?tab=access | link "Alerts" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=alerts | pass |
| /people/{person}?tab=access | link "IRA" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=ira | pass |
| /people/{person}?tab=access | link "Reports" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=reports | pass |
| /people/{person}?tab=access | link "Search" | opens /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | opened /people/a426215b-c9a2-462a-b19d-e49208a0b2f2?tab=search | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### viewer: 88 of 99 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| / | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| / | link "People" | the page already open: stays | stayed, as it should | pass |
| / | link "Alerts" | opens /alerts | opened /alerts | pass |
| / | link "Visit plan" | opens /visits | opened /visits | pass |
| / | link "Caseload" | opens /team | opened /team | pass |
| / | link "Search" | opens /search | opened /search | pass |
| /alerts | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /alerts | link "People" | opens / | opened / | pass |
| /alerts | link "Alerts" | the page already open: stays | stayed, as it should | pass |
| /alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /alerts | link "Caseload" | opens /team | opened /team | pass |
| /alerts | link "Search" | opens /search | opened /search | pass |
| /visits | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /visits | link "People" | opens / | opened / | pass |
| /visits | link "Alerts" | opens /alerts | opened /alerts | pass |
| /visits | link "Visit plan" | the page already open: stays | stayed, as it should | pass |
| /visits | link "Caseload" | opens /team | opened /team | pass |
| /visits | link "Search" | opens /search | opened /search | pass |
| /team | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /team | link "People" | opens / | opened / | pass |
| /team | link "Alerts" | opens /alerts | opened /alerts | pass |
| /team | link "Visit plan" | opens /visits | opened /visits | pass |
| /team | link "Caseload" | the page already open: stays | stayed, as it should | pass |
| /team | link "Search" | opens /search | opened /search | pass |
| /search | (page load) | loads with no console error, no refused request and no error banner | loaded cleanly | pass |
| /search | link "People" | opens / | opened / | pass |
| /search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /search | link "Visit plan" | opens /visits | opened /visits | pass |
| /search | link "Caseload" | opens /team | opened /team | pass |
| /search | link "Search" | the page already open: stays | stayed, as it should | pass |
| /search | form "Search" | the button is disabled, or the page says what is missing; never a silent refusal or a 5xx | refused with words: Type at least two letters. | pass |
| /search | form "Search" | accepted and shown on the page, or refused with words | accepted (1 request(s)), page changed | pass |
| /people/{person}?tab=overview | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=overview | link "People" | opens / | opened / | pass |
| /people/{person}?tab=overview | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=overview | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=overview | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=overview | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=profile | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=profile | link "People" | opens / | opened / | pass |
| /people/{person}?tab=profile | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=profile | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=profile | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=profile | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=plan | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=plan | link "People" | opens / | opened / | pass |
| /people/{person}?tab=plan | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=plan | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=plan | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=plan | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=health | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=health | link "People" | opens / | opened / | pass |
| /people/{person}?tab=health | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=health | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=health | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=health | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=care | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=care | link "People" | opens / | opened / | pass |
| /people/{person}?tab=care | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=care | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=care | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=care | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=timeline | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=timeline | link "People" | opens / | opened / | pass |
| /people/{person}?tab=timeline | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=timeline | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=timeline | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=timeline | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=alerts | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=alerts | link "People" | opens / | opened / | pass |
| /people/{person}?tab=alerts | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=alerts | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=alerts | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=alerts | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=ira | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=ira | link "People" | opens / | opened / | pass |
| /people/{person}?tab=ira | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=ira | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=ira | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=ira | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=reports | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=reports | link "People" | opens / | opened / | pass |
| /people/{person}?tab=reports | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=reports | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=reports | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=reports | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=search | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=search | link "People" | opens / | opened / | pass |
| /people/{person}?tab=search | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=search | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=search | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=search | link "Search" | opens /search | opened /search | pass |
| /people/{person}?tab=access | (page load) | loads with no console error, no refused request and no error banner | banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. | FAIL: banner: Person not found. This record is not available to this account. It may belong to another care organisation, or access to it may not have been given. |
| /people/{person}?tab=access | link "People" | opens / | opened / | pass |
| /people/{person}?tab=access | link "Alerts" | opens /alerts | opened /alerts | pass |
| /people/{person}?tab=access | link "Visit plan" | opens /visits | opened /visits | pass |
| /people/{person}?tab=access | link "Caseload" | opens /team | opened /team | pass |
| /people/{person}?tab=access | link "Search" | opens /search | opened /search | pass |
| / | button "Sign out" | returns to the sign-in page | sign-in page shown | pass |

### nobody: 3 of 3 passed

| Page | Control | Expected | Actual | Result |
|---|---|---|---|---|
| /login | form 1 (empty) | disabled or refused with words | submit disabled | pass |
| /signup | form 1 (empty) | disabled or refused with words | submit disabled | pass |
| /join | form 1 (empty) | disabled or refused with words | submit disabled | pass |

</details>
