/**
 * The person's own health readings on their own phone (patient mode, D-142).
 *
 * Read from the phone's health store: Health Connect on Android, where Samsung Health writes the
 * Galaxy Watch's steps, heart rate, sleep and blood oxygen. HealthKit on iPhone is a later
 * `HealthStore` of the same shape; nothing here is Android-only. IRA counts nothing itself: every
 * number is what the store holds, with the app that wrote it.
 *
 * Only what the person chose to share goes to IRA's server, and the server checks that again.
 * Blood oxygen is a wellness reading, not for medical use, and drives nothing.
 */

export type HealthKind = 'steps' | 'heart_rate' | 'resting_heart_rate' | 'sleep_minutes' | 'spo2' | 'active_minutes';

export const HEALTH_KINDS: HealthKind[] = ['steps', 'active_minutes', 'sleep_minutes', 'heart_rate', 'resting_heart_rate', 'spo2'];

export const KIND_WORDS: Record<HealthKind, { label: string; unit: string; period: 'day' | 'sample' }> = {
  steps: { label: 'Steps', unit: 'steps', period: 'day' },
  active_minutes: { label: 'Active minutes', unit: 'min', period: 'day' },
  sleep_minutes: { label: 'Sleep', unit: 'min', period: 'day' },
  heart_rate: { label: 'Heart rate', unit: 'bpm', period: 'sample' },
  resting_heart_rate: { label: 'Resting heart rate', unit: 'bpm', period: 'day' },
  spo2: { label: 'Blood oxygen', unit: '%', period: 'sample' },
};

export const SPO2_NOTE = 'A wellness reading, not for medical use. IRA does not raise alerts from it.';

/** One reading as the store gives it; `app` is the app that wrote it ("Samsung Health"). */
export interface StoreReading { kind: HealthKind; value: number; at: Date; app: string }

export type StoreState = 'ready' | 'not_installed' | 'needs_update' | 'not_supported';

/** A phone's health store. Never throws: a failure is an empty answer. */
export interface HealthStore {
  /** Stored as the reading's origin on the server. */
  origin: 'health_connect' | 'apple_health';
  state(): Promise<StoreState>;
  /** Shows the store's own permission screen; resolves with the kinds the person allowed. */
  ask(kinds: HealthKind[]): Promise<HealthKind[]>;
  allowed(): Promise<HealthKind[]>;
  read(kinds: HealthKind[], from: Date, to: Date): Promise<StoreReading[]>;
  /** Opens the store's own settings, where the person can change what IRA may read. */
  openSettings(): void;
}

/** Package names of apps that write to Health Connect, as people know them. */
const APPS: Record<string, string> = {
  'com.sec.android.app.shealth': 'Samsung Health',
  'com.google.android.apps.fitness': 'Google Fit',
  'com.google.android.apps.healthdata': 'Health Connect',
  'com.fitbit.FitbitMobile': 'Fitbit',
  'care.ira.watch': 'IRA watch',
};

export function appName(packageName: string | undefined): string {
  if (!packageName) return '';
  return APPS[packageName] ?? packageName;
}

export function sourceWords(origin: HealthStore['origin'], app: string): string {
  if (origin === 'apple_health') return 'Apple Health';
  return app ? `${app} via Health Connect` : 'Health Connect';
}

const dayKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

export interface DayValue { day: string; value: number }

/** One value per day: a day kind's largest total, a sample kind's average (rounded). */
export function daily(readings: StoreReading[], kind: HealthKind): DayValue[] {
  const byDay = new Map<string, number[]>();
  for (const r of readings) if (r.kind === kind) byDay.set(dayKey(r.at), [...(byDay.get(dayKey(r.at)) ?? []), r.value]);
  return [...byDay.keys()].sort().map((day) => {
    const vs = byDay.get(day)!;
    const value = KIND_WORDS[kind].period === 'day' ? Math.max(...vs) : Math.round(vs.reduce((a, b) => a + b, 0) / vs.length);
    return { day, value };
  });
}

export function latest(readings: StoreReading[], kind: HealthKind): StoreReading | undefined {
  return readings.filter((r) => r.kind === kind).sort((a, b) => b.at.getTime() - a.at.getTime())[0];
}

export type Range = 'day' | 'week' | 'month';
export const RANGE_DAYS: Record<Range, number> = { day: 1, week: 7, month: 30 };

/** The days a trend covers, oldest first, ending today; a day with nothing shows as null, never 0. */
export function trend(readings: StoreReading[], kind: HealthKind, range: Range, now: Date): { day: string; value: number | null }[] {
  const have = new Map(daily(readings, kind).map((d) => [d.day, d.value]));
  const out: { day: string; value: number | null }[] = [];
  for (let i = RANGE_DAYS[range] - 1; i >= 0; i -= 1) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
    out.push({ day: dayKey(d), value: have.get(dayKey(d)) ?? null });
  }
  return out;
}

export function valueWords(kind: HealthKind, value: number): string {
  if (kind === 'sleep_minutes') return `${Math.floor(value / 60)} h ${Math.round(value % 60)} min`;
  if (kind === 'steps') return `${Math.round(value).toLocaleString('en-GB')} steps`;
  return `${Math.round(value)} ${KIND_WORDS[kind].unit}`;
}

/** What goes to the server: only shared kinds, a day kind as one total per day, grouped by the app
 *  that wrote it (the server records one app per batch). */
export function toSend(readings: StoreReading[], shared: HealthKind[]): { app: string; readings: { kind: HealthKind; value: number; recorded_at: string }[] }[] {
  const keep = readings.filter((r) => shared.includes(r.kind));
  const groups = new Map<string, Map<string, { kind: HealthKind; value: number; recorded_at: string }>>();
  for (const r of keep) {
    const g = groups.get(r.app) ?? new Map();
    groups.set(r.app, g);
    if (KIND_WORDS[r.kind].period === 'day') {
      const start = new Date(r.at.getFullYear(), r.at.getMonth(), r.at.getDate());
      const key = `${r.kind}|${start.toISOString()}`;
      const prev = g.get(key);
      if (!prev || r.value > prev.value) g.set(key, { kind: r.kind, value: r.value, recorded_at: start.toISOString() });
    } else {
      g.set(`${r.kind}|${r.at.toISOString()}`, { kind: r.kind, value: r.value, recorded_at: r.at.toISOString() });
    }
  }
  return [...groups.entries()].map(([app, g]) => ({ app, readings: [...g.values()].slice(0, 2000) }));
}

/** Read what the person shares and send it. Kinds not shared are never read for sending. */
export async function shareNow(store: HealthStore, shared: HealthKind[], send: (app: string, readings: ReturnType<typeof toSend>[number]['readings']) => Promise<unknown>,
                               now: Date = new Date(), days = 7): Promise<{ sent: number; skipped: string | null }> {
  if (shared.length === 0) return { sent: 0, skipped: 'nothing_shared' };
  if ((await store.state()) !== 'ready') return { sent: 0, skipped: 'no_store' };
  const allowed = (await store.allowed()).filter((k) => shared.includes(k));
  if (allowed.length === 0) return { sent: 0, skipped: 'not_allowed' };
  const readings = await store.read(allowed, new Date(now.getTime() - days * 86_400_000), now);
  let sent = 0;
  for (const g of toSend(readings, allowed)) {
    if (g.readings.length === 0) continue;
    await send(g.app, g.readings);
    sent += g.readings.length;
  }
  return { sent, skipped: sent === 0 ? 'no_readings' : null };
}
