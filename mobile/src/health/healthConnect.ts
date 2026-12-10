/**
 * Health Connect on Android (react-native-health-connect, MIT), shaped as a `HealthStore`.
 *
 * Loaded behind a guard like the voice modules: the web build, the tests, an iPhone and a phone
 * without Health Connect get `null` and the screen says so. Every call that fails answers empty.
 * Read access only: IRA never writes to the person's health store.
 */
import { appName, type HealthKind, type HealthStore, type StoreReading, type StoreState } from './health';

/** The Health Connect record each kind is read from. Active minutes are exercise sessions. */
export const RECORD: Record<HealthKind, string> = {
  steps: 'Steps',
  heart_rate: 'HeartRate',
  resting_heart_rate: 'RestingHeartRate',
  sleep_minutes: 'SleepSession',
  spo2: 'OxygenSaturation',
  active_minutes: 'ExerciseSession',
};

type Rec = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
export type HcModule = {
  getSdkStatus(): Promise<number>;
  initialize(): Promise<boolean>;
  requestPermission(p: { accessType: 'read'; recordType: string }[]): Promise<{ accessType: string; recordType: string }[]>;
  getGrantedPermissions(): Promise<{ accessType: string; recordType: string }[]>;
  readRecords(type: string, options: Rec): Promise<{ records: Rec[]; pageToken?: string }>;
  openHealthConnectSettings(): void;
};

function load(): HcModule | null {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mod = require('react-native-health-connect') as HcModule;
    return typeof mod?.getSdkStatus === 'function' ? mod : null;
  } catch {
    return null;
  }
}

const KIND_OF: Record<string, HealthKind> = Object.fromEntries(Object.entries(RECORD).map(([k, v]) => [v, k as HealthKind]));
const minutes = (a: string, b: string) => Math.max(0, (Date.parse(b) - Date.parse(a)) / 60_000);

/** Records of one kind as readings. Interval kinds (steps, sleep, exercise) become one reading per
 *  record dated at its end; `sumPerDay` then makes one total a day. */
export function toReadings(kind: HealthKind, records: Rec[]): StoreReading[] {
  const app = (r: Rec) => appName(r?.metadata?.dataOrigin);
  const out: StoreReading[] = [];
  for (const r of records) {
    try {
      switch (kind) {
        case 'steps': out.push({ kind, value: Number(r.count), at: new Date(r.endTime), app: app(r) }); break;
        case 'sleep_minutes': out.push({ kind, value: minutes(r.startTime, r.endTime), at: new Date(r.endTime), app: app(r) }); break;
        case 'active_minutes': out.push({ kind, value: minutes(r.startTime, r.endTime), at: new Date(r.endTime), app: app(r) }); break;
        case 'resting_heart_rate': out.push({ kind, value: Number(r.beatsPerMinute), at: new Date(r.time), app: app(r) }); break;
        case 'spo2': out.push({ kind, value: Number(r.percentage), at: new Date(r.time), app: app(r) }); break;
        case 'heart_rate':
          for (const s of (r.samples ?? []) as Rec[]) out.push({ kind, value: Number(s.beatsPerMinute), at: new Date(s.time), app: app(r) });
          break;
      }
    } catch { /* a malformed record is skipped */ }
  }
  return out.filter((x) => Number.isFinite(x.value) && !Number.isNaN(x.at.getTime()));
}

/** Interval kinds arrive as many records a day; the day's total is their sum, kept per app. Heart
 *  rate samples are thinned to one every 15 minutes (the latest), which is plenty for a trend. */
export function sumPerDay(readings: StoreReading[]): StoreReading[] {
  const out: StoreReading[] = [];
  const totals = new Map<string, StoreReading>();
  const thinned = new Map<string, StoreReading>();
  for (const r of readings) {
    if (r.kind === 'steps' || r.kind === 'sleep_minutes' || r.kind === 'active_minutes') {
      const d = new Date(r.at.getFullYear(), r.at.getMonth(), r.at.getDate(), 12);
      const key = `${r.kind}|${r.app}|${d.toDateString()}`;
      const t = totals.get(key);
      totals.set(key, t ? { ...t, value: t.value + r.value } : { ...r, at: d });
    } else if (r.kind === 'heart_rate') {
      const key = `${r.app}|${Math.floor(r.at.getTime() / 900_000)}`;
      const t = thinned.get(key);
      if (!t || r.at > t.at) thinned.set(key, r);
    } else {
      out.push(r);
    }
  }
  return [...out, ...totals.values(), ...thinned.values()];
}

export function makeHealthConnect(mod: HcModule | null = load()): HealthStore | null {
  if (!mod) return null;
  let ready = false;
  const init = async () => { if (!ready) ready = await mod.initialize().catch(() => false); return ready; };
  const allowed = async (): Promise<HealthKind[]> => {
    if (!(await init())) return [];
    try {
      const got = await mod.getGrantedPermissions();
      return [...new Set(got.filter((p) => p.accessType === 'read' && KIND_OF[p.recordType]).map((p) => KIND_OF[p.recordType]))];
    } catch { return []; }
  };
  return {
    origin: 'health_connect',
    async state(): Promise<StoreState> {
      try {
        const s = await mod.getSdkStatus();
        return s === 3 ? 'ready' : s === 2 ? 'needs_update' : 'not_installed';
      } catch { return 'not_supported'; }
    },
    async ask(kinds) {
      if (!(await init())) return [];
      try {
        await mod.requestPermission(kinds.map((k) => ({ accessType: 'read' as const, recordType: RECORD[k] })));
      } catch { /* the person closed the screen */ }
      return allowed();
    },
    allowed,
    async read(kinds, from, to) {
      if (!(await init())) return [];
      const out: StoreReading[] = [];
      for (const kind of kinds) {
        let pageToken: string | undefined;
        for (let page = 0; page < 20; page += 1) {
          try {
            const res = await mod.readRecords(RECORD[kind], {
              timeRangeFilter: { operator: 'between', startTime: from.toISOString(), endTime: to.toISOString() }, pageSize: 1000, pageToken,
            });
            out.push(...toReadings(kind, res.records ?? []));
            pageToken = res.pageToken || undefined;
            if (!pageToken) break;
          } catch { break; } // not allowed, or the store is busy: this kind answers empty
        }
      }
      return sumPerDay(out);
    },
    openSettings() { try { mod.openHealthConnectSettings(); } catch { /* ignore */ } },
  };
}
