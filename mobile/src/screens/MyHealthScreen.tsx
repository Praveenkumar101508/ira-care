import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Switch, View } from 'react-native';
import { Text } from '../appearance/Text';
import type { Person } from '../api/types';
import {
  HEALTH_KINDS, KIND_WORDS, SPO2_NOTE, daily, latest, shareNow, sourceWords, trend, valueWords,
  type HealthKind, type HealthStore, type Range, type StoreReading, type StoreState,
} from '../health/health';
import { BigButton, Body, Card, Muted, Screen, useColors } from '../ui';

export interface HealthApi {
  healthSharing(personId: string): Promise<{ shared: HealthKind[] }>;
  setHealthSharing(personId: string, kinds: HealthKind[]): Promise<{ shared: HealthKind[] }>;
  sendHealth(personId: string, origin: HealthStore['origin'], app: string, readings: { kind: HealthKind; value: number; recorded_at: string }[]): Promise<unknown>;
}

const STATE_WORDS: Record<Exclude<StoreState, 'ready'>, string> = {
  not_installed: 'Health Connect is not on this phone. Install Health Connect from the Play Store, then open Samsung Health once so it shares your watch’s readings.',
  needs_update: 'Health Connect needs an update. Please update it from the Play Store.',
  not_supported: 'This phone cannot share health data with IRA.',
};

const at = (d: Date) => d.toLocaleString('en-GB', { weekday: 'short', hour: '2-digit', minute: '2-digit' });
const shortDay = (day: string) => new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric' });

/**
 * The person's own health on their own phone (patient mode, D-142): today's totals, trends by day,
 * week and month, the last blood oxygen reading with its time, and what they share with family.
 * Read from Health Connect; IRA counts nothing itself. Help and Talk stay one tap away.
 */
export function MyHealthScreen({ person, store, api, onHelp, onTalk, onBack, now = () => new Date() }: {
  person: Person; store: HealthStore | null; api: HealthApi; onHelp: () => void; onTalk: () => void; onBack: () => void; now?: () => Date;
}) {
  const c = useColors();
  const [state, setState] = useState<StoreState | null>(store ? null : 'not_supported');
  const [allowed, setAllowed] = useState<HealthKind[]>([]);
  const [readings, setReadings] = useState<StoreReading[]>([]);
  const [shared, setShared] = useState<HealthKind[] | null>(null);
  const [range, setRange] = useState<Range>('week');
  const [kind, setKind] = useState<HealthKind>('steps');
  const [note, setNote] = useState('');

  const load = useCallback(async () => {
    if (!store) return;
    const s = await store.state();
    setState(s);
    if (s !== 'ready') return;
    const ok = await store.allowed();
    setAllowed(ok);
    const t = now();
    setReadings(ok.length ? await store.read(ok, new Date(t.getFullYear(), t.getMonth(), t.getDate() - 29), t) : []);
  }, [store, now]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    api.healthSharing(person.id).then((r) => setShared(r.shared)).catch(() => setShared(null));
  }, [api, person.id]);

  /** Reads and sends what is shared; resolves with how many readings went, or null on failure. */
  const send = async (kinds: HealthKind[]): Promise<number | null> => {
    if (!store) return 0;
    try {
      return (await shareNow(store, kinds, (app, rs) => api.sendHealth(person.id, store.origin, app, rs), now())).sent;
    } catch { return null; }
  };

  // Once, when the screen opens with something shared, what the person shares is brought up to date.
  const sentOnce = useRef(false);
  useEffect(() => {
    if (sentOnce.current || !shared || !shared.length || !allowed.length) return;
    sentOnce.current = true;
    void send(shared).then((n) => setNote(n === null ? 'Your readings could not be shared just now. IRA will try again next time.'
      : n ? `Shared ${n} reading${n === 1 ? '' : 's'} with your family.` : ''));
  }, [shared, allowed]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = async (k: HealthKind, on: boolean) => {
    sentOnce.current = true; // the person's own change sends what it needs; no catch-up on top of it
    const next = on ? [...(shared ?? []), k] : (shared ?? []).filter((x) => x !== k);
    try {
      const r = await api.setHealthSharing(person.id, next);
      setShared(r.shared);
      if (on) await send([k]);
      setNote(on ? `${KIND_WORDS[k].label} is now shared with your family.` : `${KIND_WORDS[k].label} is no longer shared.`);
    } catch { setNote('That change could not be saved. Please try again.'); }
  };

  const ask = async () => {
    if (!store) return;
    const ok = await store.ask(HEALTH_KINDS);
    setAllowed(ok);
    if (!ok.length) setNote('IRA was not allowed to read anything. You can allow it later here or in Health Connect.');
    await load();
  };

  const today = now();
  const todayKey = trend(readings, 'steps', 'day', today)[0].day;
  const tile = (k: HealthKind) => {
    const words = KIND_WORDS[k];
    if (words.period === 'day') {
      const v = daily(readings, k).find((d) => d.day === todayKey)?.value
        ?? (k === 'sleep_minutes' || k === 'resting_heart_rate' ? latest(readings, k)?.value : undefined);
      return (
        <View key={k} style={[styles.tile, { borderColor: c.border }]} testID={`health-tile-${k}`}>
          <Muted>{k === 'sleep_minutes' ? 'Sleep (last night)' : words.label}</Muted>
          <Text style={[styles.big, { color: c.text }]}>{v === undefined ? '—' : valueWords(k, v)}</Text>
        </View>
      );
    }
    const last = latest(readings, k);
    return (
      <View key={k} style={[styles.tile, { borderColor: c.border }]} testID={`health-tile-${k}`}>
        <Muted>{k === 'spo2' ? 'Last blood oxygen' : `Last ${words.label.toLowerCase()}`}</Muted>
        <Text style={[styles.big, { color: c.text }]}>{last ? valueWords(k, last.value) : '—'}</Text>
        {last ? <Muted>{at(last.at)} · {sourceWords(store?.origin ?? 'health_connect', last.app)}</Muted> : <Muted>No reading yet.</Muted>}
        {k === 'spo2' ? <Text style={{ color: c.muted, fontSize: 14 }} testID="spo2-note">{SPO2_NOTE}</Text> : null}
      </View>
    );
  };

  const days = trend(readings, kind, range, today);
  const top = Math.max(1, ...days.map((d) => d.value ?? 0));

  return (
    <Screen title="My health">
      <ScrollView style={{ flex: 1 }}>
        <BigButton label="Help" color={c.sos} testID="health-help" hint="Tells your family and carers you need help" onPress={onHelp} />
        {state && state !== 'ready' ? (
          <Card testID="health-no-store"><Body>{STATE_WORDS[state]}</Body></Card>
        ) : state === 'ready' && allowed.length === 0 ? (
          <Card testID="health-ask">
            <Body>IRA can show your steps, heart rate, sleep and blood oxygen from Health Connect, where Samsung Health keeps your watch’s readings.</Body>
            <Muted>IRA only reads. Nothing is shared with your family unless you choose it below. You can change this at any time in Health Connect.</Muted>
            <BigButton label="Let IRA read my health data" testID="health-allow" onPress={() => { void ask(); }} />
          </Card>
        ) : null}
        {allowed.length > 0 ? (
          <>
            <Card testID="health-today">
              <Text style={[styles.h, { color: c.text }]}>Today</Text>
              <View style={styles.wrap}>{HEALTH_KINDS.filter((k) => allowed.includes(k)).map(tile)}</View>
            </Card>
            <Card testID="health-trend">
              <Text style={[styles.h, { color: c.text }]}>Trends</Text>
              <View style={styles.wrap}>
                {allowed.map((k) => (
                  <Pressable key={k} testID={`trend-kind-${k}`} accessibilityRole="button" accessibilityState={{ selected: k === kind }} onPress={() => setKind(k)}
                    style={[styles.chip, { borderColor: c.border, backgroundColor: k === kind ? c.notice : c.card }]}>
                    <Text style={{ color: k === kind ? '#fff' : c.text }}>{KIND_WORDS[k].label}</Text>
                  </Pressable>))}
              </View>
              <View style={styles.wrap}>
                {(['day', 'week', 'month'] as Range[]).map((r) => (
                  <Pressable key={r} testID={`trend-range-${r}`} accessibilityRole="button" accessibilityState={{ selected: r === range }} onPress={() => setRange(r)}
                    style={[styles.chip, { borderColor: c.border, backgroundColor: r === range ? c.notice : c.card }]}>
                    <Text style={{ color: r === range ? '#fff' : c.text }}>{r === 'day' ? 'Today' : r === 'week' ? 'Week' : 'Month'}</Text>
                  </Pressable>))}
              </View>
              {days.every((d) => d.value === null) ? <Muted>No {KIND_WORDS[kind].label.toLowerCase()} readings in this time.</Muted> : days.map((d) => (
                <View key={d.day} style={styles.barRow} testID={`trend-${d.day}`} accessible accessibilityLabel={`${shortDay(d.day)}: ${d.value === null ? 'no reading' : valueWords(kind, d.value)}`}>
                  <Text style={[styles.day, { color: c.muted }]}>{shortDay(d.day)}</Text>
                  <View style={[styles.bar, { width: `${d.value === null ? 0 : Math.max(2, (d.value / top) * 60)}%`, backgroundColor: c.notice }]} />
                  <Text style={{ color: c.text }}>{d.value === null ? '—' : valueWords(kind, d.value)}</Text>
                </View>))}
              {kind === 'spo2' ? <Muted>{SPO2_NOTE}</Muted> : null}
            </Card>
          </>
        ) : null}
        <Card testID="health-sharing">
          <Text style={[styles.h, { color: c.text }]}>What your family can see</Text>
          {shared === null ? <Muted>Your sharing choices could not be loaded. Please try again later.</Muted> : HEALTH_KINDS.map((k) => (
            <View key={k} style={styles.row}>
              <Body style={{ flex: 1 }}>{KIND_WORDS[k].label}</Body>
              <Switch testID={`share-${k}`} accessibilityLabel={`Share ${KIND_WORDS[k].label.toLowerCase()} with my family`}
                value={shared.includes(k)} onValueChange={(v) => { void toggle(k, v); }} />
            </View>))}
          <Muted>Only what you switch on is sent to IRA, marked with where it came from. Blood oxygen is a wellness reading and never raises an alert.</Muted>
          {note ? <Text style={{ color: c.text }} testID="health-note">{note}</Text> : null}
          {store && state === 'ready' ? <BigButton label="Health Connect settings" color={c.muted} testID="health-settings" onPress={() => store.openSettings()} /> : null}
        </Card>
        <BigButton label="Talk to IRA" color={c.notice} testID="health-talk" onPress={onTalk} />
        <BigButton label="Back" color={c.muted} testID="health-back" onPress={onBack} />
      </ScrollView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  h: { fontSize: 20, fontWeight: '600', marginBottom: 8 },
  big: { fontSize: 24, fontWeight: '600' },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 },
  tile: { borderWidth: 1, borderRadius: 12, padding: 10, minWidth: 140, flexGrow: 1 },
  chip: { borderWidth: 1, borderRadius: 16, paddingHorizontal: 12, paddingVertical: 6 },
  row: { flexDirection: 'row', alignItems: 'center', marginVertical: 4 },
  barRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginVertical: 2 },
  day: { width: 64 },
  bar: { height: 14, borderRadius: 4 },
});
