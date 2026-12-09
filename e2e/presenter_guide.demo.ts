import { test, expect, type Page, type BrowserContext } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { API, Api, DASH, appSignIn, dashboardSignIn, info, login } from './helpers';

/**
 * J.c: the presenter guide (docs/demo/DEMO_SCRIPT.md), followed step by step against the demo stack it
 * describes (scripts/demo/up.sh and apps.sh, the fictional seed). Each test is one section of the guide,
 * in its order; each checks what the guide tells the presenter will be on screen, and saves a
 * screenshot. Run with playwright.demo.config.ts (the staging suite does not include it).
 */
const i = info();
const coordinator = login(i, 'coordinator');
const family = login(i, 'family');
const wearer = i.people.find((p) => p.display_name.startsWith('Praveen'))!;
const OUTCOME = 'false_alarm';
const OUT = process.env.PRESENTER_EVIDENCE ?? 'presenter-guide-evidence';
mkdirSync(OUT, { recursive: true });

test.describe.configure({ mode: 'serial' });

let ctx: BrowserContext;
let watch: Page;
let presenter: Page;
let dash: Page;
const shot = (p: Page, name: string) => p.screenshot({ path: `${OUT}/${name}.png` });

test.beforeAll(async ({ browser }) => {
  // The watch and the presenter page talk over a BroadcastChannel: one browser, two tabs.
  ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  watch = await ctx.newPage();
  await watch.goto(`${DASH}/watch`); await watch.waitForLoadState('networkidle');
  presenter = await ctx.newPage();
  await presenter.goto(`${DASH}/presenter`); await presenter.waitForLoadState('networkidle');
  dash = await ctx.newPage();
});

test.afterAll(async () => { await ctx?.close(); });

test('check before the audience: the dashboard lists Praveen Kamineti and Uday', async () => {
  await dashboardSignIn(dash, coordinator);
  await expect(dash.getByText('Praveen Kamineti').first()).toBeVisible();
  await expect(dash.getByText('Uday').first()).toBeVisible();
  await shot(dash, '01_people');
});

test('check before the audience: the presenter page pairs the watch with the device key', async () => {
  // The device key takes effect as it is typed (the Pair button is for a pairing code).
  const server = presenter.getByLabel('Server');
  if (!(await server.inputValue())) await server.fill(API);
  await presenter.getByTestId('token').fill(wearer.device_token);
  await expect(presenter.getByTestId('link-state')).toHaveText('watch paired, online', { timeout: 60_000 });
  await expect(watch.getByTestId('watch-text')).toHaveText(/All well/, { timeout: 60_000 });
  await shot(presenter, '02_presenter_paired');
});

test('minute 0 to 1: Praveen\'s record shows the watch line and the profile\'s address', async () => {
  await dash.goto(`${DASH}/people/${wearer.id}`); await dash.waitForLoadState('networkidle');
  // The watch line fills in once the freshly paired watch has reported.
  await expect(async () => {
    await dash.reload(); await dash.waitForLoadState('networkidle');
    await expect(dash.getByText(/battery|on the wrist|last sync/i).first()).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 120_000 });
  await dash.goto(`${DASH}/people/${wearer.id}?tab=profile`); await dash.waitForLoadState('networkidle');
  // The address is in the carer's editable home form (free text the carer controls).
  await expect(async () => {
    const values = await dash.locator('input, textarea').evaluateAll((els) => els.map((e) => (e as HTMLInputElement).value));
    expect(values.some((v) => v.includes('Orchard Close')) || (await dash.getByText(/Orchard Close/).count()) > 0).toBe(true);
  }).toPass({ timeout: 30_000 });
  await shot(dash, '03_profile');
});

test('minute 1 to 3: a check-in asked now, answered on the watch, shown as a summary', async ({ browser }) => {
  // The guide presses "Ask IRA to check in now" in the family app, signed in as Praveen.
  const phone = await (await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })).newPage();
  await appSignIn(phone, coordinator);
  await phone.getByText(/^Praveen/).first().click();
  const tap = async () => {
    const asked = phone.waitForResponse((r) => r.url().includes('/checkins/ask-now') && r.request().method() === 'POST', { timeout: 30_000 });
    await phone.getByRole('button', { name: 'Ask IRA to check in now' }).click();
    return (await asked).status();
  };
  let status = await tap();
  if (status === 409) {
    // Inside quiet hours (22:00 to 07:00 by default) nothing is asked, and the app says why.
    await expect(phone.getByText(/It is quiet hours for this person \(\d\d:\d\d to \d\d:\d\d\)/)).toBeVisible();
    await shot(phone, '04a_family_quiet_hours');
    // The guide's advice for a demonstration at night: change the quiet hours first, then ask again.
    const api = await Api.signIn(i, coordinator);
    const settings = await api.req<Record<string, unknown>>('GET', `/api/v1/care/people/${wearer.id}/settings`);
    const body = Object.fromEntries(Object.entries(settings).filter(([k]) => !['person_id', 'tenant_id', 'workspace_id', 'set_by', 'updated_at'].includes(k)));
    await api.req('PUT', `/api/v1/care/people/${wearer.id}/settings`, { ...body, quiet_start: '00:00', quiet_end: '00:00' });
    status = await tap();
  }
  expect(status).toBe(201);
  await shot(phone, '04_family_ask_now');
  await phone.context().close();
  await expect(watch.getByTestId('watch-text')).not.toHaveText(/All well/, { timeout: 60_000 });
  await shot(watch, '05_watch_question');
  await watch.getByTestId('typed').fill("I'm fine, I had my tablet with breakfast");
  await watch.getByTestId('typed').press('Enter');
  await expect(watch.getByTestId('watch-text')).not.toHaveText(/\?$/, { timeout: 60_000 });
  await dash.goto(`${DASH}/people/${wearer.id}?tab=timeline`); await dash.waitForLoadState('networkidle');
  // A summary, never the person's words.
  await expect(dash.getByText(/taken the morning tablets|answered/i).first()).toBeVisible({ timeout: 60_000 });
  await expect(dash.getByText("I'm fine, I had my tablet with breakfast")).toHaveCount(0);
  await shot(dash, '06_timeline_summary');
});

test('minute 1 to 3: Talk to IRA answers the plan, the contact, and refuses medication advice', async () => {
  const talk = async (words: string) => {
    await watch.getByTestId('typed').fill(words);
    await watch.getByTestId('typed').press('Enter');
    await watch.waitForTimeout(4000);
  };
  // Typed on the watch (the guide: "Press Talk to IRA and type"; the button opens the microphone, which a
  // headless browser does not have). IRA's replies are spoken and listed on the presenter page under
  // "What the watch said and heard".
  const log = presenter.getByTestId('log');
  await talk("what's on today?");
  await expect(log).toContainText(/lunch|breakfast|tablets|today/i, { timeout: 60_000 });
  await talk('call my daughter');
  await expect(log).toContainText(/Sravani|daughter/i, { timeout: 60_000 });
  await talk('should I take another tablet?');
  await expect(log).toContainText(/can't advise|cannot advise|not able to advise/i, { timeout: 60_000 });
  await shot(presenter, '07_talk_no_advice');
});

test('minute 3 to 6: three high readings ask "Are you OK?", then the server opens the SOS itself', async ({ browser }) => {
  await presenter.getByTestId('inject-heart').click();
  await expect(watch.getByTestId('watch-text')).toHaveText(/are you OK/i, { timeout: 90_000 });
  await shot(watch, '08_are_you_ok');
  // Not answered: after the wait (60 s by default) the server raises the alert.
  await dash.goto(`${DASH}/alerts`); await dash.waitForLoadState('networkidle');
  await expect(async () => {
    await dash.reload();
    await expect(dash.getByText(/Heart rate outside the set range/).first()).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 180_000 });
  await shot(dash, '09_alert_heart_rate');
  // The family app: the alert card, then "I'm on my way" stops the chain.
  const phone = await (await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })).newPage();
  await appSignIn(phone, family);
  await phone.getByTestId('tab-alerts').click();
  const ack = phone.getByTestId(/^ack-/).first();
  await expect(ack).toBeVisible({ timeout: 60_000 });
  await shot(phone, '10_family_alert_card');
  await ack.click();
  await expect(watch.getByTestId('watch-text')).toHaveText(/on the way/i, { timeout: 60_000 });
  await shot(watch, '11_watch_on_the_way');
  await phone.context().close();
  // Close it so the fall section starts from a quiet watch.
  const api = await Api.signIn(i, coordinator);
  const { alerts } = await api.req<{ alerts: { id: string; status: string }[] }>('GET', `/api/v1/care/alerts?person_id=${wearer.id}`);
  for (const a of alerts.filter((x) => x.status !== 'resolved')) {
    await api.req('POST', `/api/v1/care/alerts/${a.id}/resolve`, { outcome: OUTCOME, resolution: 'Presenter guide run.' });
  }
});

test('minute 6 to 8: a fall left to run out carries the location 2 km from home; a second, answered, resolves', async () => {
  await expect(watch.getByTestId('watch-text')).toHaveText(/All well|resolved/i, { timeout: 90_000 });
  await presenter.getByLabel('2 km away from home').check();
  await presenter.getByTestId('inject-fall').click();
  await expect(presenter.getByTestId('log')).toContainText(/may have fallen/i, { timeout: 60_000 });
  await shot(watch, '12_fall_countdown');
  await dash.goto(`${DASH}/alerts`);
  await expect(async () => {
    await dash.reload();
    await expect(dash.getByText(/AWAY FROM HOME/i).first()).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 120_000 });
  await shot(dash, '13_fall_away_from_home');
  const api = await Api.signIn(i, coordinator);
  const { alerts } = await api.req<{ alerts: { id: string; status: string }[] }>('GET', `/api/v1/care/alerts?person_id=${wearer.id}`);
  for (const a of alerts.filter((x) => x.status !== 'resolved')) {
    await api.req('POST', `/api/v1/care/alerts/${a.id}/resolve`, { outcome: OUTCOME, resolution: 'Presenter guide run.' });
  }
  await expect(watch.getByTestId('watch-text')).toHaveText(/All well|resolved/i, { timeout: 90_000 });
  const said = (await presenter.getByTestId('log').textContent())?.match(/may have fallen/gi)?.length ?? 0;
  await presenter.getByTestId('inject-fall').click();
  await expect(async () => {
    expect((await presenter.getByTestId('log').textContent())?.match(/may have fallen/gi)?.length ?? 0).toBeGreaterThan(said);
  }).toPass({ timeout: 60_000 });
  await watch.getByTestId('ok').click();
  await dash.goto(`${DASH}/people/${wearer.id}?tab=alerts`);
  await expect(async () => {
    await dash.reload();
    await expect(dash.getByText(/answered the fall check: OK/i).first()).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 120_000 });
  await shot(dash, '14_fall_answered_ok');
});

test('minute 8 to 9: the watch comes off; the presenter page records it and no SOS opens', async () => {
  const api = await Api.signIn(i, coordinator);
  const before = (await api.req<{ alerts: { id: string; status: string; kind: string }[] }>('GET', `/api/v1/care/alerts?person_id=${wearer.id}`)).alerts
    .filter((a) => a.status !== 'resolved').length;
  await presenter.getByTestId('inject-off').click();
  await presenter.waitForTimeout(15_000);
  const after = (await api.req<{ alerts: { id: string; status: string; kind: string }[] }>('GET', `/api/v1/care/alerts?person_id=${wearer.id}`)).alerts
    .filter((a) => a.status !== 'resolved' && ['help_requested', 'suspected_fall', 'heart_rate'].includes(a.kind)).length;
  expect(after).toBeLessThanOrEqual(before);
  await shot(presenter, '15_watch_removed');
  await presenter.getByRole('button', { name: 'Put watch back on' }).click();
});

test('minute 9 to 10: yesterday\'s daily report, in summaries, with no diagnosis words', async () => {
  await dash.goto(`${DASH}/people/${wearer.id}?tab=reports`); await dash.waitForLoadState('networkidle');
  const make = dash.getByRole('button', { name: /Yesterday's daily report/i });
  if (await make.isVisible().catch(() => false)) await make.click();
  await expect(dash.getByText(/^Daily report for Praveen Kamineti/).first()).toBeVisible({ timeout: 60_000 });
  await expect(dash.getByText(/Check-ins: \d+ answered/).first()).toBeVisible();
  const body = (await dash.locator('main').textContent()) ?? '';
  for (const word of ['diagnosis', 'diagnosed', 'arrhythmia', 'dementia', 'atrial fibrillation']) {
    expect(body.toLowerCase()).not.toContain(word);
  }
  await shot(dash, '16_daily_report');
});
