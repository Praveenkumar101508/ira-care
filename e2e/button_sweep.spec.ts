import { test, expect, type Page, type ConsoleMessage, type Response } from '@playwright/test';
import { writeFileSync } from 'node:fs';
import { API, DASH, dashboardSignIn, info, login, type Login } from './helpers';

/**
 * The button sweep (December 2026): every page and tab of the care dashboard, as each role, with
 * every enabled button and link pressed once and every form submitted empty and then filled in.
 *
 * A control fails when pressing it produces a console error, an unhandled page error, a request the
 * server refused (4xx) or could not serve (5xx) that the sweep did not expect, an error banner, or
 * no visible effect at all (nothing on the page changed, no request went out, no navigation, no
 * dialog). A refused request after an empty or deliberately wrong submission is expected only when
 * the page tells the person what was wrong.
 *
 * Every control's result goes to button-sweep.json and button-sweep.md, which the evidence file
 * docs/evidence/BUTTON_SWEEP_2026-12.md carries, as measured.
 */

type Row = {
  app: 'dashboard'; role: string; page: string; control: string; kind: 'link' | 'button' | 'form:empty' | 'form:filled' | 'form:read-only';
  expected: string; actual: string; ok: boolean; problems: string[];
};

const i = info();
const ROLES: { key: string; words: string; login: Login }[] = [
  { key: 'coordinator', words: 'care manager', login: login(i, 'coordinator') },
  { key: 'family', words: 'team member (family and carer)', login: login(i, 'family') },
  { key: 'viewer', words: 'viewer', login: i.logins.find((l) => l.key === 'viewer') ?? i.logins.find((l) => l.role === 'viewer')! },
];
const TABS = ['overview', 'profile', 'plan', 'health', 'care', 'timeline', 'alerts', 'ira', 'reports', 'search', 'access'];
const person = i.people[0];

function pagesFor(role: string): string[] {
  const pages = ['/', '/alerts', '/visits', '/team', '/search', ...TABS.map((t) => `/people/${person.id}?tab=${t}`)];
  if (role === 'coordinator') pages.push('/billing', '/research/heart', '/admin/devices');
  return pages;
}

/** Controls the sweep never presses blindly: they end the session or leave the page's own story. */
const NEVER_PRESS = [/^sign out$/i, /^open$/i, /^unpair/i, /^revoke/i, /^factory reset/i, /^delete/i, /^archive/i, /^remove/i, /^leave/i];
/** Links that leave the dashboard. */
const EXTERNAL = /^(https?:)?\/\//;

const rows: Row[] = [];

class Watch {
  consoleErrors: string[] = []; pageErrors: string[] = []; failed: string[] = []; requests = 0; dialogs = 0;
  constructor(private page: Page) {
    page.on('console', (m: ConsoleMessage) => { if (m.type() === 'error' && !/favicon|ERR_BLOCKED|hydrat/i.test(m.text())) this.consoleErrors.push(m.text().slice(0, 200)); });
    page.on('pageerror', (e) => this.pageErrors.push(String(e).slice(0, 200)));
    page.on('request', (r) => { if (r.url().startsWith(API)) this.requests += 1; });
    page.on('response', (r: Response) => { if (r.url().startsWith(API) && r.status() >= 400) this.failed.push(`${r.request().method()} ${r.url().replace(API, '')} -> ${r.status()}`); });
    page.on('dialog', (d) => { this.dialogs += 1; void d.accept(); });
  }
  mark() { return { c: this.consoleErrors.length, p: this.pageErrors.length, f: this.failed.length, r: this.requests, d: this.dialogs }; }
  since(m: ReturnType<Watch['mark']>) {
    return { consoleErrors: this.consoleErrors.slice(m.c), pageErrors: this.pageErrors.slice(m.p), failed: this.failed.slice(m.f), requests: this.requests - m.r, dialogs: this.dialogs - m.d };
  }
}

/** The page's own error messages: paragraphs and lists styled as errors, and alert-role lines. Not the
 *  red words inside an ordinary line (an alert's "nobody has responded" is a status, not a page error),
 *  and not the top bar (the monitoring banner has its own test id and is checked by the status pages). */
async function errorBanners(page: Page): Promise<string[]> {
  const texts = await page.locator('p.error, ul.error, p[role="alert"], span[role="alert"], li[role="alert"]').allInnerTexts();
  return texts.map((t) => t.trim()).filter(Boolean);
}

/** Console lines that only repeat a failed request (the request itself is recorded with its status). */
function consoleProblems(d: { consoleErrors: string[] }): string[] {
  return d.consoleErrors.filter((e) => !/Failed to load resource/.test(e)).map((e) => `console: ${e}`);
}

/** Refusals the page expects and explains: transcripts are consent-gated (care/consent.py) and the IRA tab
 *  says so in words when the server answers 403. Everything else that failed stays a problem. */
async function unexpectedFailures(page: Page, failed: string[]): Promise<string[]> {
  const privateWords = failed.some((f) => /transcripts.*-> 403/.test(f)) && (await page.getByText('Transcripts are private').count()) > 0;
  return failed.filter((f) => !(privateWords && /transcripts.*-> 403/.test(f)) && !/-> 401/.test(f));
}

/** Is this link's target the page already open (the current tab or nav entry)? */
function sameAddress(href: string, current: string): boolean {
  try {
    const a = new URL(href, current); const b = new URL(current);
    return a.pathname === b.pathname && a.search === b.search;
  } catch { return false; }
}

async function settle(page: Page) {
  await page.waitForLoadState('networkidle', { timeout: 15_000 }).catch(() => {});
  await page.waitForTimeout(600);
}

async function visit(page: Page, path: string) {
  await page.goto(`${DASH}${path}`); await settle(page);
}

function record(row: Omit<Row, 'ok'> & { ok?: boolean }) {
  const ok = row.ok ?? row.problems.length === 0;
  rows.push({ ...row, ok });
}

/** A value that fits the field, from what the field says about itself. */
function valueFor(hint: string, type: string): string {
  const h = hint.toLowerCase();
  if (type === 'email' || /e-?mail/.test(h)) return 'sweep.contact@example.com';
  if (type === 'tel' || /phone|\+44/.test(h)) return '+447700900099';
  if (/max|high|upper|most/.test(h) && (type === 'number' || /bpm|minutes|percent/.test(h))) return '120';
  if (/min|low|lower|least/.test(h) && (type === 'number' || /bpm|minutes|percent/.test(h))) return '45';
  if (type === 'number' || /51\.5|-0\.12|latitude|longitude|radius|metres|bpm|minutes|percent/.test(h)) return '50';
  if (type === 'date') return new Date().toISOString().slice(0, 10);
  if (type === 'time' || /times|when|08:00|hh:mm/.test(h)) return '08:00';
  if (type === 'datetime-local') return new Date(Date.now() + (/to|end|until/.test(h) ? 2 : 1) * 3_600_000).toISOString().slice(0, 16);
  if (/code shown|k7p/.test(h)) return 'AAA-AAA';
  if (/dose/.test(h)) return '1 tablet';
  if (/search/.test(h)) return 'tablet';
  if (/relationship/.test(h)) return 'neighbour';
  if (/full name|their name|^name$|preferred/.test(h)) return 'Sweep Contact';
  if (/medication/.test(h)) return 'Sweep tablets';
  if (/routine|what/.test(h)) return 'Sweep routine';
  if (/address/.test(h)) return '1 Example Street, Lowbridge';
  if (/notes|reason|note/.test(h)) return 'Button sweep: a note written by the test.';
  if (/server|url/.test(h)) return API;
  return 'Sweep text';
}

async function fillForm(page: Page, form: ReturnType<Page['locator']>) {
  const inputs = form.locator('input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=submit]):not([type=button]), textarea');
  const n = await inputs.count();
  for (let k = 0; k < n; k++) {
    const el = inputs.nth(k);
    if (!(await el.isVisible()) || !(await el.isEnabled())) continue;
    const type = (await el.getAttribute('type')) ?? 'text';
    const hint = [await el.getAttribute('placeholder'), await el.getAttribute('aria-label'), await el.getAttribute('name'), await el.getAttribute('id')].filter(Boolean).join(' ');
    const label = await el.evaluate((e) => (e as HTMLInputElement).labels?.[0]?.textContent ?? '');
    await el.fill(valueFor(`${hint} ${label}`, type)).catch(() => {});
  }
  const selects = form.locator('select');
  const s = await selects.count();
  for (let k = 0; k < s; k++) {
    const sel = selects.nth(k);
    if (!(await sel.isVisible())) continue;
    const options = await sel.locator('option').all();
    for (const o of options) { const v = await o.getAttribute('value'); if (v) { await sel.selectOption(v).catch(() => {}); break; } }
  }
}

function formName(labelled: string, submitText: string, idx: number) {
  return labelled || submitText || `form ${idx + 1}`;
}

async function sweepPage(page: Page, watch: Watch, role: string, path: string) {
  await visit(page, path);
  const title = path.replace(person.id, '{person}');
  // The page itself: it must load without errors, as the role.
  const base = watch.mark();
  await settle(page);
  const banners = await errorBanners(page);
  // A record this role may not see is refused in words, once, and nothing else on the page may be wrong (D-135).
  // The refusal is the right outcome; the same banner carrying a status number, or any other problem, is not.
  const refusedInWords = banners.length > 0 && banners.every((b) => /not available to this account/.test(b) && !/answered \d{3}/.test(b));
  const loadProblems = [...consoleProblems(watch.since(base)), ...watch.since(base).pageErrors.map((e) => `page error: ${e}`),
    ...(await unexpectedFailures(page, watch.since(base).failed)).map((f) => `request ${f}`), ...(refusedInWords ? [] : banners.map((b) => `banner: ${b}`))];
  record({ app: 'dashboard', role, page: title, control: '(page load)', kind: 'link', expected: 'loads with no console error, no refused request and no error banner, or refuses the record in words',
    actual: loadProblems.length ? loadProblems.join('; ') : refusedInWords ? `refused in words: ${banners.join(' ')}` : 'loaded cleanly', problems: loadProblems });

  // Links inside the dashboard (not the tab strip of the page itself, which the page list already covers).
  const links = await page.locator('main a[href], nav a[href], header a[href]').all();
  const seenLinks = new Set<string>();
  for (const a of links.slice(0, 40)) {
    const href = await a.getAttribute('href'); const text = ((await a.innerText().catch(() => '')) || href || '').trim().slice(0, 60);
    if (!href || EXTERNAL.test(href) || href.startsWith('mailto:') || href.startsWith('tel:') || seenLinks.has(href) || !(await a.isVisible())) continue;
    seenLinks.add(href);
    const before = watch.mark(); const urlBefore = page.url();
    const here = sameAddress(href, urlBefore);
    await a.click({ timeout: 5_000 }).catch((e) => watch.pageErrors.push(`click failed: ${String(e).slice(0, 80)}`));
    await settle(page);
    const d = watch.since(before);
    const problems = [...consoleProblems(d), ...d.pageErrors.map((e) => `page error: ${e}`), ...(await unexpectedFailures(page, d.failed)).map((f) => `request ${f}`), ...(await errorBanners(page)).map((b) => `banner: ${b}`)];
    const moved = page.url() !== urlBefore;
    if (!moved && !here) problems.push('the link did not change the page');
    if (moved && here) problems.push('a link to the page already open moved away from it');
    record({ app: 'dashboard', role, page: title, control: `link "${text}"`, kind: 'link', expected: here ? 'the page already open: stays' : `opens ${href}`,
      actual: moved ? `opened ${page.url().replace(DASH, '')}` : here ? 'stayed, as it should' : 'stayed on the page', problems });
    await visit(page, path);
  }

  // Buttons outside forms: each is pressed once; the result is anything visible.
  const buttons = await page.locator('main button, header button').all();
  const seenButtons = new Set<string>();
  for (let k = 0; k < Math.min(buttons.length, 40); k++) {
    const b = page.locator('main button, header button').nth(k);
    if (!(await b.isVisible().catch(() => false)) || !(await b.isEnabled().catch(() => false))) continue;
    const inForm = await b.evaluate((e) => !!e.closest('form') && (e as HTMLButtonElement).type === 'submit');
    const text = ((await b.innerText().catch(() => '')) || (await b.getAttribute('aria-label')) || '').trim().slice(0, 60);
    if (inForm || !text || seenButtons.has(text) || NEVER_PRESS.some((re) => re.test(text))) continue;
    seenButtons.add(text);
    const before = watch.mark(); const urlBefore = page.url(); const textBefore = await page.locator('main').innerText().catch(() => '');
    await b.click({ timeout: 5_000 }).catch((e) => watch.pageErrors.push(`click failed: ${String(e).slice(0, 80)}`));
    await settle(page);
    const d = watch.since(before);
    const textAfter = await page.locator('main').innerText().catch(() => '');
    const changed = page.url() !== urlBefore || textAfter !== textBefore || d.requests > 0 || d.dialogs > 0;
    const failed = await unexpectedFailures(page, d.failed);
    const problems = [...consoleProblems(d), ...d.pageErrors.map((e) => `page error: ${e}`), ...failed.map((f) => `request ${f}`)];
    const banners = await errorBanners(page);
    // Words after the press with no failed request are the page saying what is missing (a validation
    // message): a visible result. Words with a failed request are an error the press caused.
    const explained = banners.length > 0 && failed.length === 0;
    if (banners.length && !explained) problems.push(...banners.map((x) => `banner: ${x}`));
    if (!changed) problems.push('pressing it changed nothing: no request, no navigation, no change on the page');
    record({ app: 'dashboard', role, page: title, control: `button "${text}"`, kind: 'button', expected: 'something visible happens, with no error',
      actual: changed ? `${page.url() !== urlBefore ? 'navigated; ' : ''}${textAfter !== textBefore ? 'the page changed; ' : ''}${d.requests ? `${d.requests} request(s); ` : ''}${d.dialogs ? 'dialog; ' : ''}${explained ? `said: ${banners.join(' | ').slice(0, 100)}` : ''}`.trim() : 'nothing changed', problems });
    await visit(page, path);
  }

  // Forms: submitted empty (the page must refuse politely), then filled in (the server must accept or explain).
  const forms = await page.locator('main form').all();
  for (let f = 0; f < Math.min(forms.length, 12); f++) {
    const form = page.locator('main form').nth(f);
    if (!(await form.isVisible().catch(() => false))) continue;
    const submit = form.locator('button[type=submit], input[type=submit]').first();
    const labelled = (await form.getAttribute('aria-label')) ?? (await form.getAttribute('data-testid')) ?? '';
    const submitText = ((await submit.innerText().catch(() => '')) || '').trim().slice(0, 50);
    const name = formName(labelled, submitText, f);
    // A form whose every field is disabled is read-only for this role (the profile and safety settings for
    // a family member): the expected state, recorded once, not a dead submit.
    const fields = form.locator('input:not([type=hidden]):not([type=submit]):not([type=button]), textarea, select');
    const nFields = await fields.count();
    let enabledFields = 0;
    for (let k = 0; k < nFields; k++) if (await fields.nth(k).isEnabled().catch(() => false)) enabledFields++;
    if (nFields > 0 && enabledFields === 0) {
      record({ app: 'dashboard', role, page: title, control: `form "${name}"`, kind: 'form:read-only', expected: 'read-only for this role: every field disabled, nothing to submit',
        actual: `${nFields} field(s), all disabled${(await submit.count()) ? (await submit.isEnabled().catch(() => false)) ? '; submit enabled' : '; submit disabled' : '; no submit button'}`,
        problems: (await submit.count()) && (await submit.isEnabled().catch(() => false)) ? ['a read-only form offers an enabled submit button'] : [] });
      continue;
    }
    if (/sign out|search/i.test(name) && role !== 'coordinator' && /search/i.test(name)) { /* search is swept filled only */ }
    // Empty submission.
    {
      const before = watch.mark();
      const disabled = !(await submit.isEnabled().catch(() => false));
      if (!disabled) { await submit.click({ timeout: 5_000 }).catch(() => {}); await settle(page); }
      const d = watch.since(before);
      const banners = await errorBanners(page);
      const failed = await unexpectedFailures(page, d.failed);
      const problems = [...consoleProblems(d), ...d.pageErrors.map((e) => `page error: ${e}`), ...failed.filter((x) => /-> 5\d\d/.test(x)).map((x) => `request ${x}`)];
      const refusedWithoutWords = failed.some((x) => /-> 4\d\d/.test(x)) && banners.length === 0;
      if (refusedWithoutWords) problems.push(`refused (${d.failed.join(', ')}) with no words on the page`);
      const accepted = !disabled && d.requests > 0 && d.failed.length === 0 && banners.length === 0;
      record({ app: 'dashboard', role, page: title, control: `form "${name}"`, kind: 'form:empty', expected: 'the button is disabled, or the page says what is missing; never a silent refusal or a 5xx',
        actual: disabled ? 'submit disabled while empty' : accepted ? `accepted empty (${d.requests} request(s))` : banners.length ? `refused with words: ${banners.join(' | ').slice(0, 120)}` : d.failed.length ? `refused: ${d.failed.join(', ')}` : 'nothing happened', problems });
      await visit(page, path);
    }
    // Filled submission.
    {
      const form2 = page.locator('main form').nth(f);
      if (!(await form2.isVisible().catch(() => false))) continue;
      await fillForm(page, form2);
      const submit2 = form2.locator('button[type=submit], input[type=submit]').first();
      const before = watch.mark(); const textBefore = await page.locator('main').innerText().catch(() => '');
      const enabled = await submit2.isEnabled().catch(() => false);
      if (enabled) { await submit2.click({ timeout: 5_000 }).catch(() => {}); await settle(page); }
      const d = watch.since(before);
      const banners = await errorBanners(page);
      const textAfter = await page.locator('main').innerText().catch(() => '');
      const failed = await unexpectedFailures(page, d.failed);
      const problems = [...consoleProblems(d), ...d.pageErrors.map((e) => `page error: ${e}`), ...failed.filter((x) => /-> 5\d\d/.test(x)).map((x) => `request ${x}`)];
      if (!enabled) problems.push('submit stayed disabled after every field was filled');
      else if (d.requests === 0 && textAfter === textBefore) problems.push('submitting changed nothing: no request and no change on the page');
      if (failed.some((x) => /-> 4\d\d/.test(x)) && banners.length === 0) problems.push(`refused (${failed.join(', ')}) with no words on the page`);
      // A refusal explained only by a status number is developer wording, not an explanation (D-135).
      if (failed.some((x) => /-> 4\d\d/.test(x)) && banners.some((b) => /The server answered \d{3}/.test(b))) problems.push(`refused with a status number instead of words: ${banners.join(' | ').slice(0, 100)}`);
      record({ app: 'dashboard', role, page: title, control: `form "${name}"`, kind: 'form:filled', expected: 'accepted and shown on the page, or refused with words',
        actual: !enabled ? 'submit disabled' : d.failed.length ? `refused: ${d.failed.join(', ')}${banners.length ? ` | ${banners.join(' | ').slice(0, 100)}` : ''}` : d.requests ? `accepted (${d.requests} request(s))${textAfter !== textBefore ? ', page changed' : ''}` : 'nothing happened', problems });
      await visit(page, path);
    }
  }
}

test.describe.configure({ mode: 'serial' });
test.setTimeout(1_500_000);

for (const role of ROLES) {
  test(`every control of the dashboard, as the ${role.words}`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    const watch = new Watch(page);
    await dashboardSignIn(page, role.login);
    for (const path of pagesFor(role.key)) {
      await sweepPage(page, watch, role.key, path);
    }
    // Sign out, deliberately and last: it must end the session.
    await visit(page, '/');
    const before = watch.mark();
    await page.getByRole('button', { name: 'Sign out' }).click();
    await page.waitForURL(/login/, { timeout: 15_000 }).catch(() => {});
    const d = watch.since(before);
    const out = /login/.test(page.url());
    record({ app: 'dashboard', role: role.key, page: '/', control: 'button "Sign out"', kind: 'button', expected: 'returns to the sign-in page', actual: out ? 'sign-in page shown' : page.url(), problems: [...(out ? [] : ['did not return to the sign-in page']), ...d.pageErrors.map((e) => `page error: ${e}`)] });
    await ctx.close();
  });
}

test('the unauthenticated pages refuse politely', async ({ page }) => {
  const watch = new Watch(page);
  for (const path of ['/login', '/signup', '/join']) {
    await visit(page, path);
    const forms = await page.locator('form').count();
    const problems: string[] = [];
    if (forms === 0 && path !== '/join') problems.push('no form on the page');
    for (let f = 0; f < forms; f++) {
      const form = page.locator('form').nth(f);
      const submit = form.locator('button[type=submit]').first();
      const before = watch.mark();
      const disabled = !(await submit.isEnabled().catch(() => false));
      if (!disabled) { await submit.click({ timeout: 5_000 }).catch(() => {}); await settle(page); }
      const d = watch.since(before);
      const banners = await errorBanners(page);
      if (d.failed.some((x) => /-> 5\d\d/.test(x))) problems.push(`5xx: ${d.failed.join(', ')}`);
      if (!disabled && d.failed.some((x) => /-> 4\d\d/.test(x)) && !banners.length) problems.push('refused with no words');
      problems.push(...d.pageErrors.map((e) => `page error: ${e}`));
      record({ app: 'dashboard', role: 'nobody', page: path, control: `form ${f + 1} (empty)`, kind: 'form:empty', expected: 'disabled or refused with words', actual: disabled ? 'submit disabled' : banners.length ? `refused with words: ${banners.join(' | ').slice(0, 100)}` : d.failed.length ? `refused: ${d.failed.join(', ')}` : 'nothing happened', problems: [...problems] });
      problems.length = 0;
    }
  }
});

test.afterAll(() => {
  writeFileSync('button-sweep.json', JSON.stringify({ api: API, dashboard: DASH, taken: new Date().toISOString(), rows }, null, 1));
  const lines = ['| App | Role | Page | Control | Expected | Actual | Result |', '| --- | --- | --- | --- | --- | --- | --- |'];
  for (const r of rows) lines.push(`| ${r.app} | ${r.role} | \`${r.page}\` | ${r.control.replace(/\|/g, '\\|')} | ${r.expected} | ${r.actual.replace(/\|/g, '\\|').slice(0, 160)} | ${r.ok ? 'pass' : `**fail**: ${r.problems.join('; ').replace(/\|/g, '\\|').slice(0, 200)}`} |`);
  writeFileSync('button-sweep.md', lines.join('\n') + '\n');
  const failed = rows.filter((r) => !r.ok);
  console.log(JSON.stringify({ controls: rows.length, failed: failed.length, failures: failed.map((r) => `${r.role} ${r.page} ${r.control}: ${r.problems.join('; ')}`) }, null, 1));
  // The sweep reports; the fixes are separate PRs with their own failing-first tests. Until every row
  // passes, the suite fails here so the result is never mistaken for green.
  expect(failed, 'every control passes').toEqual([]);
});
