// Record three device videos from the running demo stack: the watch, the family phone and the
// coordinator's laptop, each showing IRA CARE's core journey on that device, with the moments
// marked for captions. Companion of record_scenes.mjs (the film); same stack, same pages.
//
//   node scripts/film/record_devices.mjs            # writes docs/demo/footage/raw/<device>.webm + .json + photos/*.png
//
// Expects the demo API (IRA_CARE_API, default http://127.0.0.1:8000), the dashboard built with
// NEXT_PUBLIC_IRA_DEMO_PAGES=1 (DASHBOARD_URL, default http://localhost:3000) and the family app's
// web build (FAMILY_URL, default http://localhost:8081), and .demo/demo.local.json from seed_demo.py.
// Everything shown is sample data; the watch is the browser watch page; no real message leaves the
// machine. make_device_videos.py turns the recordings into captioned MP4s.
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');
import { readFileSync, writeFileSync, mkdirSync, renameSync, rmSync, existsSync } from 'node:fs';
import { join } from 'node:path';

const API = process.env.IRA_CARE_API ?? 'http://127.0.0.1:8000';
const DASH = process.env.DASHBOARD_URL ?? 'http://localhost:3000';
const FAMILY = process.env.FAMILY_URL ?? 'http://localhost:8081';
const OUT = process.env.FOOTAGE_RAW ?? 'docs/demo/footage/raw';
const PHOTOS = process.env.FOOTAGE_PHOTOS ?? 'docs/demo/footage/photos';
const ONLY = (process.env.FOOTAGE_DEVICES ?? '').split(',').filter(Boolean);
const info = JSON.parse(readFileSync(process.env.IRA_DEMO_INFO ?? '.demo/demo.local.json', 'utf8'));
const coordinator = info.logins.find((l) => l.role === 'workspace_admin');
const family = info.logins.find((l) => l.key === 'family') ?? info.logins.find((l) => l.role === 'member');
const person = info.people[0];
mkdirSync(OUT, { recursive: true }); mkdirSync(PHOTOS, { recursive: true });

const ZOOM = 1.5;
const WATCH_ZOOM = 2;
const DESK = { width: 1280, height: 720 };
const WATCH = { width: 540, height: 540 };   // drawn at WATCH_ZOOM: 1080 x 1080
const PHONE = { width: 390, height: 720 };
const px = (v) => ({ width: Math.round(v.width * ZOOM), height: Math.round(v.height * ZOOM) });
const pause = (p, ms) => p.waitForTimeout(ms);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function api(login) {
  const form = new URLSearchParams({ email: login.email, password: login.password });
  const r = await fetch(`${API}/auth/cloud/login`, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: form.toString() });
  const t = await r.json();
  const headers = { Authorization: `Bearer ${t.access_token}`, 'X-Workspace-ID': info.workspace_id, 'Content-Type': 'application/json' };
  return async (method, path, body) => { const x = await fetch(`${API}${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) }); if (!x.ok) throw new Error(`${method} ${path} ${x.status} ${await x.text()}`); return x.status === 204 ? null : x.json(); };
}
const deviceHeaders = { 'X-Device-Token': person.device_token, 'Content-Type': 'application/json' };
const dev = async (method, path, body) => { const r = await fetch(`${API}${path}`, { method, headers: deviceHeaders, body: body === undefined ? undefined : JSON.stringify(body) }); return r.ok ? r.json() : null; };
const ANSWERS = { medication: 'Yes, I have taken it', meal: 'Yes, I have eaten, thank you', safety: 'I am OK' };
async function answerDue() {
  for (let i = 0; i < 5; i++) {
    const d = await dev('GET', '/api/v1/care/devices/me/checkins/due');
    if (!d?.checkin) return;
    await dev('POST', `/api/v1/care/devices/me/checkins/${d.checkin.id}/answer`, { text: ANSWERS[d.checkin.question_kind] ?? 'I am fine, thank you', via: 'voice' });
  }
}
async function quietWatch() {
  await answerDue();
  for (let i = 0; i < 70; i++) { const s = await dev('GET', '/api/v1/care/devices/me/sos'); if (!s || s.state === 'idle') return; await sleep(10000); }
}
const co = await api(coordinator);
const fam = await api(family);
async function quietAlerts() {
  const open = await co('GET', '/api/v1/care/alerts?open_only=true&limit=100');
  for (const a of open.alerts ?? []) await co('POST', `/api/v1/care/alerts/${a.id}/resolve`, { resolution: 'Before the recording.', outcome: 'all_well' }).catch(() => null);
}
async function dashboardSignIn(page) {
  await page.goto(`${DASH}/login`); await page.waitForLoadState('networkidle');
  await page.getByText('Advanced').click();
  for (let a = 0; a < 12; a++) { await page.getByLabel('Care server').fill(API); await page.getByLabel('Username').fill(coordinator.email); await page.getByLabel('Password').fill(coordinator.password); if (!(await page.getByRole('button', { name: /sign in/i }).isDisabled())) break; await pause(page, 500); }
  await page.getByRole('button', { name: /sign in/i }).click();
  await page.waitForURL((u) => !u.pathname.includes('login'), { timeout: 30000 });
}
/** The web export is a release build, so the care-server field is hidden and the app talks to the
    address it was built for (app.json extra.careApiBaseUrl, the Android emulator's host alias). The
    browser context sends those requests to the demo API instead; no file is changed. */
const BUILT_FOR = 'http://10.0.2.2:8000';
async function routeToDemoApi(context) {
  await context.route(`${BUILT_FOR}/**`, (r) => r.continue({ url: r.request().url().replace(BUILT_FOR, API) }));
}
async function appSignIn(page, login) {
  await page.goto(FAMILY); await page.waitForLoadState('networkidle'); await pause(page, 1500);
  for (let a = 0; a < 12; a++) { await page.getByTestId('username').fill(login.email); await page.getByTestId('password').fill(login.password); if ((await page.getByTestId('sign-in').getAttribute('aria-disabled')) !== 'true') break; await pause(page, 500); }
  await page.getByTestId('sign-in').click(); await pause(page, 3000);
}
const CATCH_SPEECH = () => {
  if (!location.pathname.startsWith('/watch')) return;
  window.__spoken = [];
  const synth = window.speechSynthesis;
  const fake = { speak: (u) => window.__spoken.push({ at: Date.now(), text: u.text }), cancel: () => {}, pause: () => {}, resume: () => {}, getVoices: () => (synth ? synth.getVoices() : []), speaking: false, pending: false };
  Object.defineProperty(window, 'speechSynthesis', { value: fake, configurable: true });
};
const DRAW_LARGER = (zoom) => {
  const apply = () => {
    if (!document.body || !document.head) { requestAnimationFrame(apply); return; }
    document.body.style.zoom = String(zoom);
    const css = document.createElement('style');
    css.textContent = `.watch-page { min-height: calc(100vh / ${zoom}) !important; }`;
    document.head.appendChild(css);
  };
  apply();
};

const browser = await chromium.launch();
let marks = null; let sceneStart = 0; let scenePage = null; let photoN = 0; let sceneName = '';
const mark = (what, extra = {}) => marks.push({ t: +((Date.now() - sceneStart) / 1000).toFixed(2), what, ...extra });
/** A caption for the viewer from this moment until the next caption; also a photograph of the moment. */
async function say(text, page = scenePage) {
  mark('caption', { text });
  photoN += 1;
  const file = join(PHOTOS, `${sceneName}-${String(photoN).padStart(2, '0')}.png`);
  await page.screenshot({ path: file }).catch(() => null);
}
async function zoomOn(page, locator, { fill = 0.55, max = 2.4, ms = 900 } = {}) {
  const box = await locator.first().boundingBox().catch(() => null);
  if (!box) return;
  const vp = page.viewportSize();
  const s = Math.max(1.2, Math.min(max, (vp.height * fill) / box.height, (vp.width * 0.9) / box.width));
  await page.evaluate(([b, s, ms, vw, vh]) => {
    const el = document.documentElement;
    const cx = b.x + b.width / 2 + window.scrollX, cy = b.y + b.height / 2 + window.scrollY;
    el.style.transition = `transform ${ms}ms cubic-bezier(.4,0,.2,1)`;
    el.style.transformOrigin = `${cx}px ${cy}px`;
    el.style.transform = `translate(${vw / 2 - (b.x + b.width / 2)}px, ${vh / 2 - (b.y + b.height / 2)}px) scale(${s})`;
  }, [box, s, ms, vp.width, vp.height]);
  await pause(page, ms);
}
async function zoomOut(page, ms = 800) {
  await page.evaluate((ms) => { const el = document.documentElement; el.style.transition = `transform ${ms}ms cubic-bezier(.4,0,.2,1)`; el.style.transform = 'none'; }, ms);
  await pause(page, ms);
}
async function scene(name, opts, fn) {
  if (ONLY.length && !ONLY.includes(name)) return;
  const dir = join(OUT, `_${name}`); rmSync(dir, { recursive: true, force: true });
  const vp = opts.viewport ?? DESK;
  const zoom = opts.zoom ?? ZOOM;
  const size = { width: Math.round(vp.width * zoom), height: Math.round(vp.height * zoom) };
  const context = await browser.newContext({ viewport: size, isMobile: opts.isMobile, hasTouch: opts.isMobile, recordVideo: { dir, size } });
  await context.addInitScript(CATCH_SPEECH);
  await routeToDemoApi(context);
  await context.addInitScript(DRAW_LARGER, zoom);
  marks = []; photoN = 0; sceneName = name;
  const page = await context.newPage(); scenePage = page;
  sceneStart = Date.now();
  await page.goto(`${DASH}/watch`); await page.evaluate(() => window.localStorage.removeItem('ira_care_simulator'));
  try { await fn(page, context); } catch (e) { console.error(`scene ${name} failed:`, e.message); mark('error', { text: e.message }); }
  const spoken = await page.evaluate(() => window.__spoken ?? []).catch(() => []);
  const video = await page.video()?.path();
  await context.close();
  const seconds = Math.round((Date.now() - sceneStart) / 1000);
  if (video && existsSync(video)) {
    renameSync(video, join(OUT, `${name}.webm`));
    const said = spoken.map((s) => ({ t: +((s.at - sceneStart) / 1000).toFixed(2), text: s.text }));
    writeFileSync(join(OUT, `${name}.json`), JSON.stringify({ scene: name, seconds, size, said, marks }, null, 1));
    console.log('scene', name, seconds, 's;', said.length, 'lines spoken by IRA;', marks.filter((m) => m.what === 'caption').length, 'captions');
  }
  rmSync(dir, { recursive: true, force: true });
}
/** The watch page lays itself out at the full viewport height (min-height: 100vh); drawn larger, that
 *  centres the watch below the middle. Pin the page to the window instead (a style on the element,
 *  because hydration drops a style tag added before it). */
const FIT_WATCH = (zoom) => { const el = document.querySelector('.watch-page'); if (el) { el.style.setProperty('min-height', `calc(100vh / ${zoom})`, 'important'); el.style.setProperty('height', `calc(100vh / ${zoom})`, 'important'); el.style.setProperty('box-sizing', 'border-box', 'important'); } };
async function pairWatch(page, context) {
  await page.goto(`${DASH}/watch`); await page.waitForLoadState('networkidle');
  await page.evaluate(FIT_WATCH, WATCH_ZOOM);
  const presenter = await context.newPage();
  await presenter.goto(`${DASH}/presenter`); await presenter.waitForLoadState('networkidle');
  for (let a = 0; a < 12; a++) { await presenter.getByTestId('token').fill(person.device_token); await pause(page, 800); if ((await page.getByTestId('watch-face').textContent())?.includes('All well')) break; }
  await page.bringToFront();
  return presenter;
}
const watchText = (page) => page.getByTestId('watch-text');
const first = (page, re, ms = 30000) => watchText(page).filter({ hasText: re }).waitFor({ timeout: ms }).catch(() => null);

// Quiet before the recordings: no open alerts, no quiet hours, and no heart-rate range (the rule is not
// part of these videos: D-163 locks it until a recorded decision).
await quietAlerts();
const settings = await co('GET', `/api/v1/care/people/${person.id}/settings`);
await co('PUT', `/api/v1/care/people/${person.id}/settings`, { ...settings, heart_rate_min: null, heart_rate_max: null, quiet_start: '00:00', quiet_end: '00:00' });

// ===================================================================================== THE WATCH
await quietWatch();
await scene('watch', { viewport: WATCH, zoom: WATCH_ZOOM }, async (page, context) => {
  const presenter = await pairWatch(page, context);
  await pause(page, 1500);
  await say('The IRA CARE watch, paired to the care team’s own server. All well.');
  await pause(page, 4000);
  // A check-in: the question is spoken aloud; Praveen answers in his own words.
  await co('POST', `/api/v1/care/people/${person.id}/checkins/ask-now`, { kind: 'wellbeing' });
  await watchText(page).filter({ hasNotText: 'All well' }).waitFor({ timeout: 60000 }).catch(() => null);
  await say('Through the day IRA checks in. The question is spoken aloud; he answers by voice or with one tap.');
  await zoomOn(page, page.getByTestId('watch-face'), { fill: 0.9, max: 1.35 }); await pause(page, 4500); await zoomOut(page);
  await page.getByTestId('typed').fill('Yes, all done, thank you. I slept nicely too'); await pause(page, 1500);
  const asked = await watchText(page).textContent();
  await page.getByTestId('typed').press('Enter');
  await watchText(page).filter({ hasNotText: asked ?? '' }).waitFor({ timeout: 60000 }).catch(() => null);
  await say('His words stay private; the care record keeps a short summary, never a transcript, unless he agrees.');
  await pause(page, 6000);
  // Talk to IRA.
  await page.getByTestId('typed').fill('I think I will sit in the garden this afternoon'); await pause(page, 1200);
  await page.getByTestId('typed').press('Enter');
  await say('He can talk to IRA whenever he likes. IRA’s first words come at once; a guard checks every sentence before it is spoken.');
  await pause(page, 8000);
  // Medication reminder.
  await answerDue();
  const meds = await co('GET', `/api/v1/care/people/${person.id}/medications`);
  const med = (meds.medications ?? [])[0];
  if (med) {
    await co('POST', `/api/v1/care/people/${person.id}/reminders`, { text: '', due_at: new Date(Date.now() - 5000).toISOString(), kind: 'medication', medication_id: med.id });
    await first(page, /tablet|medic|taken|time for/i, 90000);
    await say('Medicines: IRA asks when a dose is due. Only a clear answer is recorded; an unclear one is asked again.');
    await zoomOn(page, page.getByTestId('watch-face'), { fill: 0.9, max: 1.35 }); await pause(page, 4000); await zoomOut(page);
    await page.getByTestId('typed').fill('Yes, I have taken it'); await pause(page, 1000); await page.getByTestId('typed').press('Enter');
    await pause(page, 5000);
  }
  // A suspected fall: the countdown, then I'm OK.
  await answerDue();
  await first(page, /All well/i, 30000);
  await presenter.getByTestId('inject-fall').click(); await page.bringToFront();
  await first(page, /fall|OK/i, 20000);
  await say('A suspected fall. IRA asks first and counts down; one tap on I’m OK ends it and nothing is sent.');
  await pause(page, 5000);
  await page.getByTestId('ok').click();
  await pause(page, 4000);
  // Help from the wrist, and the family's answers back on the wrist.
  await first(page, /All well/i, 40000);
  await page.getByTestId('help').click();
  await first(page, /received/i, 30000);
  await say('One press of the Help button. The wrist is told at once that the request was received, and the care circle is told who and where.');
  await zoomOn(page, watchText(page), { fill: 0.4 }); await pause(page, 4000); await zoomOut(page);
  const open = await co('GET', '/api/v1/care/alerts?open_only=true&limit=20');
  const alert = (open.alerts ?? []).find((a) => a.kind === 'help_requested') ?? (open.alerts ?? [])[0];
  if (alert) {
    await fam('POST', `/api/v1/care/alerts/${alert.id}/acknowledge`, { kind: 'on_my_way', note: '' });
    await first(page, /on the way/i, 40000);
    await say('Sravani taps I’m on my way on her phone. The wrist says so within seconds.');
    await zoomOn(page, watchText(page), { fill: 0.4 }); await pause(page, 4500); await zoomOut(page);
    await fam('POST', `/api/v1/care/alerts/${alert.id}/acknowledge`, { kind: 'arrived', note: '' });
    await first(page, /arrived|here/i, 40000);
    await say('When she arrives she says so, and closes the alert with what she found.');
    await pause(page, 4000);
    await fam('POST', `/api/v1/care/alerts/${alert.id}/resolve`, { resolution: 'Found Praveen well; a dizzy spell, sitting down now.', outcome: 'all_well' });
    await first(page, /resolved/i, 40000);
    await pause(page, 4000);
  }
  // A visit, expected and then here.
  const start = new Date(Date.now() + 20 * 60 * 1000);
  const visit = await co('POST', `/api/v1/care/people/${person.id}/visits`, { planned_start: start.toISOString(), planned_end: new Date(start.getTime() + 3600000).toISOString(), carer_name: family.name ?? 'Sravani Perni', tasks: ['Breakfast', 'Medication', 'A walk'] }).catch(() => null);
  if (visit) {
    await answerDue();
    await page.locator('.watch-visit').waitFor({ timeout: 60000 }).catch(() => null);
    await say('Visits are planned on the record, and the watch knows who is coming and when.');
    await pause(page, 4000);
    await fam('POST', `/api/v1/care/visits/${visit.id}/arrive`).catch(() => null);
    await first(page, /is here/i, 60000);
    await say('The carer records that they have arrived; the watch says so, and the check-ins pause while someone is there.');
    await pause(page, 5000);
    await fam('POST', `/api/v1/care/visits/${visit.id}/depart`, { outcome: 'all_well', handover: 'Ate well, in good spirits. Walked to the end of the road.', tasks_done: [] }).catch(() => null);
  }
  await say('IRA CARE is not a medical device and makes no diagnosis. Sample people, a browser watch, no real messages.');
  await pause(page, 3000);
  await presenter.close();
});

// ===================================================================================== THE PHONE
await quietWatch(); await quietAlerts();
await scene('phone', { viewport: PHONE, isMobile: true }, async (page) => {
  await appSignIn(page, family);
  await say('Sravani’s phone: the family app. Home shows the people she cares for and what needs her.');
  await pause(page, 4000);
  await page.getByTestId('tab-care').click().catch(() => null); await pause(page, 1500);
  await say('Care: the plan, the medicines, the next visit and today’s readings, in the order a carer needs them.');
  await pause(page, 4500);
  await page.evaluate(() => window.scrollTo(0, 600)).catch(() => null); await pause(page, 2500);
  await page.evaluate(() => window.scrollTo(0, 0)).catch(() => null);
  await page.getByTestId('tab-alerts').click().catch(() => null); await pause(page, 1500);
  await say('Alerts. Praveen presses Help on his wrist…');
  await dev('POST', '/api/v1/care/devices/me/help', { via: 'button', location: { latitude: 51.5072, longitude: -0.1276, accuracy_m: 5 } });
  const ack = page.getByTestId(/^ack-/).first();
  for (let i = 0; i < 20 && !(await ack.count()); i++) { await page.getByTestId('tab-home').click().catch(() => null); await pause(page, 800); await page.getByTestId('tab-alerts').click().catch(() => null); await pause(page, 1500); }
  await say('…and within seconds the alert is on her phone, with where he is and how to get in.');
  await zoomOn(page, ack, { fill: 0.25, max: 1.6 }); await pause(page, 3500);
  await ack.click(); await zoomOut(page);
  await say('I’m on my way. The wrist is told, and so is everyone else in the circle.');
  await pause(page, 4000);
  const arrived = page.getByTestId(/^arrived-/).first();
  if (await arrived.count()) { await arrived.click(); await say('She has arrived. Praveen’s watch says so.'); await pause(page, 3500); }
  const resolve = page.getByTestId(/^resolve-/).first();
  if (await resolve.count()) { await resolve.click(); await say('The alert is closed with what she found. Every alert ends with an outcome on the record.'); await pause(page, 4000); }
  await page.getByTestId('tab-home').click().catch(() => null); await pause(page, 1500);
  const health = page.getByTestId('home-health').first();
  if (await health.count()) { await health.click(); await pause(page, 1500); await say('Readings and trends are shared only with the person’s consent, and never used for a diagnosis.'); await pause(page, 4500); }
  await page.getByTestId('tab-settings').click().catch(() => null); await pause(page, 1500);
  await say('Settings: trusted contacts, what this phone is told, and privacy: what is shared, with whose consent, and what IRA remembers.');
  await pause(page, 4000);
  await page.getByTestId('settings-privacy').click().catch(() => null); await pause(page, 1500);
  await say('No conversation leaves the care team’s machine. The person decides who may read what they say.');
  await pause(page, 4500);
  await say('Sample people and a web build of the app. No real message is sent.');
  await pause(page, 2500);
});

// ===================================================================================== THE LAPTOP
await scene('laptop', {}, async (page) => {
  await dashboardSignIn(page);
  await page.getByRole('link', { name: new RegExp((person.preferred_name || person.display_name || 'Praveen').split(' ')[0]) }).first().waitFor({ timeout: 20000 }).catch(() => null);
  await pause(page, 1500);
  await say('The care coordinator’s dashboard: everyone at a glance, who needs attention and why.');
  await pause(page, 5000);
  await page.goto(`${DASH}/people/${person.id}?tab=overview`); await pause(page, 2500);
  await say('One person’s record, in the order a carer reads it: the watch, the last check-in, today’s readings.');
  await pause(page, 5000);
  await page.goto(`${DASH}/people/${person.id}?tab=health`); await pause(page, 2500);
  await say('Readings with the time they were taken and the time they arrived. No diagnosis is made.');
  await pause(page, 5000);
  await page.goto(`${DASH}/people/${person.id}?tab=timeline`); await pause(page, 2500);
  await say('The timeline of the day: check-ins, readings, visits and alerts, in summaries, never the person’s own words.');
  await pause(page, 5000);
  await page.goto(`${DASH}/people/${person.id}?tab=care`); await pause(page, 2500);
  await say('The care plan, kept as versions so nothing is overwritten; the medicines and the visits.');
  await pause(page, 5000);
  // A Help press from the wrist while the coordinator watches the alert board.
  await page.goto(`${DASH}/alerts`); await pause(page, 2500);
  await say('The alert board. Praveen presses Help on his wrist…');
  await pause(page, 2000);
  await dev('POST', '/api/v1/care/devices/me/help', { via: 'button', location: { latitude: 51.5072, longitude: -0.1276, accuracy_m: 5 } });
  const row = page.getByText(/asked for help|help requested/i).first();
  await row.waitFor({ timeout: 45000 }).catch(() => null);
  await pause(page, 1500);
  await say('…and the board shows it within seconds: who, where, what the wrist was told, and the escalation clock.');
  await pause(page, 5000);
  const open = await co('GET', '/api/v1/care/alerts?open_only=true&limit=20');
  const alert = (open.alerts ?? []).find((a) => a.kind === 'help_requested') ?? (open.alerts ?? [])[0];
  if (alert) {
    await fam('POST', `/api/v1/care/alerts/${alert.id}/acknowledge`, { kind: 'on_my_way', note: '' });
    await page.getByText(/on the way|on my way/i).first().waitFor({ timeout: 45000 }).catch(() => null);
    await pause(page, 1000);
    await say('Sravani answers from her phone: I’m on my way. The board, the wrist and the rest of the circle all see it.');
    await pause(page, 5000);
    await fam('POST', `/api/v1/care/alerts/${alert.id}/acknowledge`, { kind: 'arrived', note: '' });
    await pause(page, 1500);
    await fam('POST', `/api/v1/care/alerts/${alert.id}/resolve`, { resolution: 'Found Praveen well; a dizzy spell, sitting down now.', outcome: 'all_well' });
    await page.goto(`${DASH}/people/${person.id}?tab=alerts`); await pause(page, 2500);
    await say('Every alert ends with an outcome and who answered, and an incident report sits behind it.');
    await pause(page, 5500);
  }
  await page.goto(`${DASH}/people/${person.id}?tab=reports`); await pause(page, 2500);
  await page.getByRole('button', { name: /daily report/i }).click().catch(() => null);
  await pause(page, 3000);
  await say('Each morning the server writes the day’s report for the carers; a coordinator can also make one now.');
  const report = page.locator('div.card:has(pre)').first();
  if (await report.count()) { await zoomOn(page, report, { fill: 0.8, max: 1.8 }); await pause(page, 6000); await zoomOut(page); } else { await pause(page, 4000); }
  await page.goto(`${DASH}/visits`); await pause(page, 2500);
  await say('The visit plan: who is going where, and the handover written down after each visit.');
  await pause(page, 4500);
  await page.goto(`${DASH}/team`); await pause(page, 2500);
  await say('The caseload: the team sees only the people and records they are allowed to see.');
  await pause(page, 4500);
  await page.goto(`${DASH}/people/${person.id}?tab=ira`); await pause(page, 2500);
  await say('Private by design: what IRA may remember, who may read what was said, and consent on the record.');
  await pause(page, 5500);
  await page.goto(`${DASH}/people/${person.id}?tab=access`); await pause(page, 3000);
  await say('The access log: every time anyone read this person’s record, and every refusal, with who and when.');
  await pause(page, 5500);
  await say('A working software prototype with sample people. Not a medical device; the hardware is still to be funded.');
  await pause(page, 3000);
});
await browser.close();
