import React from 'react';
import renderer, { act } from 'react-test-renderer';
import type { Person } from '../api/types';
import { daily, shareNow, sourceWords, toSend, trend, type HealthKind, type HealthStore, type StoreReading } from '../health/health';
import { makeHealthConnect, sumPerDay, toReadings, type HcModule } from '../health/healthConnect';
import { MyHealthScreen, type HealthApi } from '../screens/MyHealthScreen';

/** Patient mode (D-142): permission handling, missing data, each source, and sharing honoured. */

const NOW = new Date(2026, 11, 9, 15, 0);
const ago = (h: number) => new Date(NOW.getTime() - h * 3_600_000);
const SH = 'Samsung Health';
const readings: StoreReading[] = [
  { kind: 'steps', value: 4200, at: new Date(2026, 11, 9, 12), app: SH },
  { kind: 'steps', value: 6100, at: new Date(2026, 11, 8, 12), app: SH },
  { kind: 'spo2', value: 97, at: ago(2), app: SH },
  { kind: 'spo2', value: 95, at: ago(30), app: 'IRA watch' },
  { kind: 'heart_rate', value: 72, at: ago(1), app: SH },
];

function fakeStore(over: Partial<HealthStore> = {}, allowed: HealthKind[] = ['steps', 'spo2', 'heart_rate']) {
  const reads: HealthKind[][] = [];
  const store: HealthStore = {
    origin: 'health_connect',
    state: async () => 'ready',
    ask: async () => allowed,
    allowed: async () => allowed,
    read: async (kinds) => { reads.push(kinds); return readings.filter((r) => kinds.includes(r.kind)); },
    openSettings: () => {},
    ...over,
  };
  return { store, reads };
}

test('a day kind is one total a day, a sample kind the day average; an empty day is null, never 0', () => {
  expect(daily(readings, 'steps')).toEqual([{ day: '2026-12-08', value: 6100 }, { day: '2026-12-09', value: 4200 }]);
  const week = trend(readings, 'steps', 'week', NOW);
  expect(week).toHaveLength(7);
  expect(week[6]).toEqual({ day: '2026-12-09', value: 4200 });
  expect(week[0].value).toBeNull();
  expect(trend(readings, 'steps', 'month', NOW)).toHaveLength(30);
});

test('where a number came from is said in words', () => {
  expect(sourceWords('health_connect', SH)).toBe('Samsung Health via Health Connect');
  expect(sourceWords('health_connect', '')).toBe('Health Connect');
  expect(sourceWords('apple_health', '')).toBe('Apple Health');
});

test('only shared kinds are sent, grouped by the app that wrote them, a day kind once a day', () => {
  const out = toSend(readings, ['spo2', 'steps']);
  expect(out.map((g) => g.app).sort()).toEqual(['IRA watch', SH]);
  const sh = out.find((g) => g.app === SH)!.readings;
  expect(sh.filter((r) => r.kind === 'steps')).toHaveLength(2);
  expect(sh.some((r) => r.kind === 'heart_rate')).toBe(false);
});

test('sharing is honoured end to end: a kind not shared is never read for sending', async () => {
  const { store, reads } = fakeStore();
  const sent: { app: string; kinds: string[] }[] = [];
  const out = await shareNow(store, ['spo2'], async (app, rs) => { sent.push({ app, kinds: rs.map((r) => r.kind) }); }, NOW);
  expect(reads).toEqual([['spo2']]);
  expect(sent.flatMap((s) => s.kinds)).toEqual(['spo2', 'spo2']);
  expect(out.sent).toBe(2);
});

test('nothing shared, no store, or no permission: nothing is read and nothing is sent', async () => {
  const send = jest.fn();
  expect(await shareNow(fakeStore().store, [], send, NOW)).toEqual({ sent: 0, skipped: 'nothing_shared' });
  expect(await shareNow(fakeStore({ state: async () => 'not_installed' }).store, ['steps'], send, NOW)).toEqual({ sent: 0, skipped: 'no_store' });
  expect(await shareNow(fakeStore({}, []).store, ['steps'], send, NOW)).toEqual({ sent: 0, skipped: 'not_allowed' });
  expect(await shareNow(fakeStore({ read: async () => [] }).store, ['steps'], send, NOW)).toEqual({ sent: 0, skipped: 'no_readings' });
  expect(send).not.toHaveBeenCalled();
});

test('Health Connect records become readings with the app that wrote them; interval kinds are summed per day', () => {
  const md = { metadata: { dataOrigin: 'com.sec.android.app.shealth' } };
  const steps = toReadings('steps', [
    { count: 1000, startTime: '2026-12-09T08:00:00Z', endTime: '2026-12-09T09:00:00Z', ...md },
    { count: 2000, startTime: '2026-12-09T10:00:00Z', endTime: '2026-12-09T11:00:00Z', ...md },
  ]);
  expect(steps[0].app).toBe(SH);
  expect(sumPerDay(steps)).toHaveLength(1);
  expect(sumPerDay(steps)[0].value).toBe(3000);
  const sleep = toReadings('sleep_minutes', [{ startTime: '2026-12-08T23:00:00Z', endTime: '2026-12-09T06:30:00Z', ...md }]);
  expect(sleep[0].value).toBe(450);
  expect(toReadings('spo2', [{ percentage: 96, time: '2026-12-09T09:00:00Z', ...md }])[0].value).toBe(96);
  expect(toReadings('heart_rate', [{ samples: [{ beatsPerMinute: 70, time: '2026-12-09T09:00:00Z' }, { beatsPerMinute: 75, time: '2026-12-09T09:05:00Z' }], ...md }])).toHaveLength(2);
  expect(toReadings('spo2', [{ percentage: 'x', time: 'bad' }])).toEqual([]);
});

function fakeHc(granted: string[], status = 3, fail = false): HcModule & { asked: string[] } {
  const asked: string[] = [];
  return {
    asked,
    getSdkStatus: async () => status,
    initialize: async () => true,
    requestPermission: async (p) => { asked.push(...p.map((x) => x.recordType)); return []; },
    getGrantedPermissions: async () => granted.map((recordType) => ({ accessType: 'read', recordType })),
    readRecords: async (type) => { if (fail) throw new Error('SecurityException'); return { records: type === 'OxygenSaturation' ? [{ percentage: 97, time: '2026-12-09T09:00:00Z' }] : [] }; },
    openHealthConnectSettings: () => {},
  };
}

test('the Health Connect store: state, read-only permissions asked, granted kinds, and a refused read answers empty', async () => {
  expect(makeHealthConnect(null)).toBeNull();
  expect(await makeHealthConnect(fakeHc([], 1))!.state()).toBe('not_installed');
  expect(await makeHealthConnect(fakeHc([], 2))!.state()).toBe('needs_update');
  const hc = fakeHc(['OxygenSaturation', 'Steps', 'BloodPressure']);
  const store = makeHealthConnect(hc)!;
  expect(await store.state()).toBe('ready');
  expect((await store.allowed()).sort()).toEqual(['spo2', 'steps']);
  await store.ask(['spo2', 'sleep_minutes']);
  expect(hc.asked).toEqual(['OxygenSaturation', 'SleepSession']);
  expect((await store.read(['spo2'], ago(48), NOW))[0].value).toBe(97);
  expect(await makeHealthConnect(fakeHc(['Steps'], 3, true))!.read(['steps'], ago(48), NOW)).toEqual([]);
});

// ── The screen ───────────────────────────────────────────────────────────────

const person = { id: 'p1', display_name: 'Praveen Kamineti', preferred_name: 'Praveen' } as unknown as Person;
const flush = async () => { await act(async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); }); };
const textOf = (r: renderer.ReactTestRenderer) => JSON.stringify(r.toJSON());

function api(shared: HealthKind[] = []) {
  const calls: string[] = [];
  const a: HealthApi = {
    healthSharing: async () => ({ shared }),
    setHealthSharing: async (_p, kinds) => { calls.push(`set:${kinds.join(',')}`); shared = kinds; return { shared: kinds }; },
    sendHealth: async (_p, origin, app, rs) => { calls.push(`send:${origin}:${app}:${rs.map((r) => r.kind).join(',')}`); return {}; },
  };
  return { a, calls };
}

async function screen(store: HealthStore | null, a: HealthApi) {
  let r!: renderer.ReactTestRenderer;
  await act(async () => { r = renderer.create(<MyHealthScreen person={person} store={store} api={a} onHelp={() => {}} onTalk={() => {}} onBack={() => {}} now={() => NOW} />); });
  await flush();
  return r;
}

test('no Health Connect on the phone: the screen says so in words, and Help is still there', async () => {
  const r = await screen(null, api().a);
  expect(r.root.findAll((n) => n.props.testID === 'health-no-store').length).toBeGreaterThan(0);
  expect(r.root.findAll((n) => n.props.testID === 'health-help').length).toBeGreaterThan(0);
  const r2 = await screen(fakeStore({ state: async () => 'needs_update' }).store, api().a);
  expect(textOf(r2)).toContain('needs an update');
});

test('permission refused: the person is asked once, told what happened, and nothing is shown or sent', async () => {
  const { store } = fakeStore({}, []);
  const { a, calls } = api(['steps']);
  const r = await screen(store, a);
  const allow = r.root.findAll((n) => n.props.testID === 'health-allow' && typeof n.props.onPress === 'function')[0];
  await act(async () => { allow.props.onPress(); });
  await flush();
  expect(textOf(r)).toContain('was not allowed to read anything');
  expect(calls.filter((c) => c.startsWith('send'))).toEqual([]);
});

test('today shows the last blood oxygen with its time, source and the wellness note; only shared kinds are sent', async () => {
  const { store } = fakeStore();
  const { a, calls } = api(['spo2']);
  const r = await screen(store, a);
  const t = textOf(r);
  expect(t).toContain('97');
  expect(t).toContain('Samsung Health via Health Connect');
  expect(r.root.findAll((n) => n.props.testID === 'spo2-note').length).toBeGreaterThan(0);
  expect(t).toContain('not for medical use');
  expect(calls).toEqual(['send:health_connect:Samsung Health:spo2', 'send:health_connect:IRA watch:spo2']);
});

test('switching a kind on is the person\'s own choice, saved on the server', async () => {
  const { a, calls } = api([]);
  const r = await screen(fakeStore().store, a);
  const sw = r.root.findAll((n) => n.props.testID === 'share-steps' && typeof n.props.onValueChange === 'function')[0];
  await act(async () => { sw.props.onValueChange(true); });
  await flush();
  expect(calls[0]).toBe('set:steps');
  expect(textOf(r)).toContain('Steps is now shared with your family.');
});
