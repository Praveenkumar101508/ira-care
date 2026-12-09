import React from 'react';
import renderer, { act } from 'react-test-renderer';
import type { CareClient } from '../api/client';
import type { Person } from '../api/types';
import { ThemeProvider } from '../appearance/ThemeContext';
import { DEFAULT_APPEARANCE } from '../appearance/theme';
import { PairWatchScreen, watchCodeReady } from '../screens/PairWatchScreen';

// The phone offers both ways to pair a watch, as the dashboard does (WatchCodeForm): the short code the
// watch shows is typed here, or a pairing code is made here and typed on the watch.

const tick = () => act(async () => { await new Promise((res) => setTimeout(res, 20)); });
const person: Person = { id: 'p1', display_name: 'Praveen Kamineti', preferred_name: 'Praveen', timezone: 'Europe/London', status: 'active' };

const mount = async (claim: (id: string, code: string) => Promise<unknown>) => {
  const client = { status: async () => ({ person, devices: [], latest_readings: [], open_alerts: [], last_checkin: null }), claimWatch: claim,
    newDevice: async () => ({ id: 'd1', status: 'pairing', pairing_code: 'cp1.ABCDEF' }) } as unknown as CareClient;
  let r!: renderer.ReactTestRenderer;
  await act(async () => { r = renderer.create(<ThemeProvider appearance={DEFAULT_APPEARANCE}><PairWatchScreen client={client} person={person} onBack={() => undefined} /></ThemeProvider>); });
  await tick();
  return r;
};
const byId = (r: renderer.ReactTestRenderer, id: string) => r.root.findAll((x) => x.props.testID === id)[0];
const strings = (r: renderer.ReactTestRenderer) => JSON.stringify(r.toJSON());

test('the code a watch shows is six letters and digits, dash or spaces allowed', () => {
  expect(watchCodeReady('K7P-4QX')).toBe(true);
  expect(watchCodeReady('k7p 4qx')).toBe(true);
  expect(watchCodeReady('K7P4Q')).toBe(false);
  expect(watchCodeReady('')).toBe(false);
});

test('typing the watch code and tapping Pair claims it for the person, and says so', async () => {
  const calls: string[] = [];
  const r = await mount(async (id, code) => { calls.push(`${id}:${code}`); return {}; });
  expect(strings(r)).toContain('It shows a short code, like K7P-4QX.');
  expect(byId(r, 'pair-claim').props.disabled).toBe(true);
  act(() => { byId(r, 'pair-watch-code').props.onChangeText('k7p-4qx'); });
  expect(byId(r, 'pair-claim').props.disabled).toBe(false);
  await act(async () => { byId(r, 'pair-claim').props.onPress(); });
  await tick();
  expect(calls).toEqual(['p1:K7P-4QX']);
  expect(strings(r)).toContain('Done. The watch pairs itself within a few seconds.');
});

test('a refused code shows the server\'s reason, and the other way round is still offered', async () => {
  const r = await mount(async () => { throw new Error('No watch is showing that code. Check it, or open IRA CARE on the watch for a new one.'); });
  act(() => { byId(r, 'pair-watch-code').props.onChangeText('AAAAAA'); });
  await act(async () => { byId(r, 'pair-claim').props.onPress(); });
  await tick();
  expect(strings(r)).toContain('No watch is showing that code.');
  expect(byId(r, 'pair-create')).toBeTruthy();
});
