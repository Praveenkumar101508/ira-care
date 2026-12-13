import React, { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, TextInput } from 'react-native';
import { Text } from '../appearance/Text';
import type { CareClient } from '../api/client';
import type { Device, Person } from '../api/types';
import { timeAgo } from '../model/format';
import { BigButton, Card, Muted, Screen , useColors, type Palette } from '../ui';

/** Six letters and digits, typed with or without the dash or spaces: the shape of the code a watch shows. */
export function watchCodeReady(typed: string): boolean {
  return typed.replace(/[\s-]/g, '').length === 6;
}

/**
 * Pairing a watch, one step at a time, with the code and the first sync shown as they happen.
 * Two ways in, as on the dashboard (WatchCodeForm): type the short code the watch shows (nobody types
 * anything on the watch), or create a pairing code here and type it on the watch.
 */
export function PairWatchScreen({ client, person, onBack }: { client: CareClient; person: Person; onBack: () => void }) {
  const colors = useColors();
  const styles = makeStyles(colors);
  const [pairing, setPairing] = useState<Device | null>(null);
  const [device, setDevice] = useState<Device | undefined>(undefined);
  const [error, setError] = useState('');
  const [watchCode, setWatchCode] = useState('');
  const [claimed, setClaimed] = useState('');
  const [busy, setBusy] = useState(false);
  const claim = async () => {
    setBusy(true); setError(''); setClaimed('');
    try {
      await client.claimWatch(person.id, watchCode);
      setClaimed('Done. The watch pairs itself within a few seconds.'); setWatchCode('');
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not pair that watch.'); } finally { setBusy(false); }
  };
  const name = person.preferred_name || person.display_name;
  useEffect(() => {
    let stop = false;
    const poll = async () => { try { const s = await client.status(person.id); if (!stop) setDevice(s.devices[0]); } catch { /* keep the last state */ } };
    void poll();
    const t = setInterval(() => { void poll(); }, 10_000);
    return () => { stop = true; clearInterval(t); };
  }, [client, person.id]);
  const steps = [
    { title: '1. Install the IRA CARE watch app', body: 'On the watch, install IRA CARE and open it. It shows a short code, like K7P-4QX.' },
    { title: '2. Type the watch\'s code here', body: `Type the code the watch shows in the box below and tap Pair. The watch is then paired to ${name}; nothing needs typing on the watch.` },
    { title: '3. Or the other way round', body: pairing ? `Code: ${pairing.pairing_code}. It works once and expires in 15 minutes. Type it on the watch.` : 'Create a pairing code with the button below and type it on the watch (for a watch that shows no code).' },
    { title: '4. Allow the permissions', body: 'Body sensors, physical activity, microphone, notifications and location when asked; then "body sensors in the background" on the settings page the app opens.' },
    { title: '5. Wait for the first sync', body: device ? `Watch ${device.status}, battery ${device.battery_percent ?? '?'} %, synced ${timeAgo(device.last_sync_at)}.` : 'This line changes as soon as the watch has synced once.' },
  ];
  const done = !!device && device.status === 'paired' && !!device.last_sync_at;
  return (
    <Screen title={`Pair a watch for ${name}`}>
      <ScrollView style={{ flex: 1 }}>
        {steps.map((s, i) => (
          <Card key={s.title}><Text style={[styles.h, i === 4 && done && { color: colors.ok }]}>{s.title}</Text><Muted>{s.body}</Muted></Card>
        ))}
        {done ? <Card><Text style={{ color: colors.ok, fontSize: 18 }}>Paired and syncing. Ask IRA to check in now from the person&apos;s page and answer on the watch.</Text></Card> : null}
        <Card>
          <Text style={styles.h}>Code shown on the watch</Text>
          <TextInput style={styles.input} value={watchCode} onChangeText={(t) => { setWatchCode(t.toUpperCase()); setClaimed(''); }}
            placeholder="K7P-4QX" accessibilityLabel="Code shown on the watch" autoCapitalize="characters" autoCorrect={false} spellCheck={false}
            maxLength={12} testID="pair-watch-code" />
          <BigButton label={busy ? 'Pairing…' : 'Pair the watch that shows this code'} color={colors.ok} disabled={busy || !watchCodeReady(watchCode)} testID="pair-claim"
            onPress={() => { void claim(); }} />
          {claimed ? <Text style={{ color: colors.ok, marginTop: 8 }} testID="pair-claimed">{claimed}</Text> : null}
        </Card>
        {error ? <Text style={{ color: colors.sos, marginTop: 8 }} testID="pair-error">{error}</Text> : null}
      </ScrollView>
      <BigButton label={pairing ? 'Code shown above' : 'Create a pairing code'} disabled={!!pairing} testID="pair-create"
        onPress={async () => { try { setPairing(await client.newDevice(person.id)); } catch { setError('Could not create a code. Are you a manager of this care team?'); } }} />
      <BigButton label="Back" color={colors.muted} onPress={onBack} />
    </Screen>
  );
}

const makeStyles = (colors: Palette) => StyleSheet.create({
  h: { fontSize: 18, fontWeight: '700', marginBottom: 4 },
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: 10, padding: 12, fontSize: 22, letterSpacing: 3, marginTop: 8, marginBottom: 8, color: colors.text },
});
