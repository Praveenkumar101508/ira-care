# Connecting the website to the dashboards

The public website (iracare.pages.dev, a static site on Cloudflare Pages) and the dashboards are
separate. The website tells people about IRA CARE and takes pilot sign-ups (Supabase table
`pilot_signups`; unchanged). Everyone who uses IRA CARE signs in to the dashboard, which shows
each account only what it may see:

| Who signs in | What they see |
| --- | --- |
| A care home (care manager or coordinator) | Every person cared for in **their own** organisation, and nobody in any other |
| A carer | The people whose care circle they are in, plus visits and caseload |
| Family | Only the person or people they were invited for; opens straight on that person |
| The person themself | Only their own record |
| Us (the deployment operator) | The Operator and Deployment pages, across organisations, every look logged |

The separation is enforced by the server and the database (row-level security), not by the menu.

## 1. Host the server and the dashboard

Follow `docs/DEPLOY.md`. It serves the dashboard and the care API from one domain:
`https://app.myiracare.co.uk` (a DNS `A` record named `app` on myiracare.co.uk, pointing at the
server; on Cloudflare, set it to "DNS only" so Caddy can obtain the certificate), with Caddy sending `/api/*` to the server.

The dashboard reads the API address from configuration, not from code:
`NEXT_PUBLIC_CARE_API_BASE_URL` (a build argument in `deploy/Dockerfile.dashboard`). Leave it empty
when the API is on the same domain as the dashboard, the normal set-up. Set it to the API's address
only if the API lives elsewhere; the dashboard's security policy then allows that address and no other.

## 2. Add "Log in" to the website

In the site's `index.html` (and the same header in `privacy.html`, `terms.html`, `thanks.html` and
`404.html`), add one link before the "Join the pilot" button in the header nav. The address is
the dashboard's from step 1.

```html
<a href="https://app.myiracare.co.uk/login" class="nav-login">Log in</a>
```

It uses the nav link style the site already has. To show it as an outlined pill instead, add the
site's outline button class to that link (`class="btn btn-outline"`, or whatever `site.css` names
it). Then deploy the site to Cloudflare Pages as usual.

## 3. Check

1. Open the website and choose **Log in**: the dashboard's sign-in page opens.
2. Sign in as a care manager: you see only your organisation's people.
3. Sign in as a family member: you see only Home and Alerts, and your person's record.
