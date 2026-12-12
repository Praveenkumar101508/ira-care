import React from 'react';
import renderer, { act } from 'react-test-renderer';
import type { CareClient } from '../api/client';
import type { Consent, Person } from '../api/types';
import { ThemeProvider } from '../appearance/ThemeContext';
import { DEFAULT_APPEARANCE } from '../appearance/theme';
import { PersonScreen, consentLine, withdrawWords } from '../screens/PersonScreen';

/**
 * The consent tab says who in law gave each consent, and a manager withdraws one only after a
 * confirmation that says what stops (D-157). A family member who cannot manage sees no button.
 */
type Node = { props: Record<string, unknown>; children?: (Node | string)[] | null };
const all = (n: unknown, out: Node[] = []): Node[] => {
  if (Array.isArray(n)) { n.forEach((x) => all(x, out)); return out; }
  if (n && typeof n === 'object') { out.push(n as Node); ((n as Node).children ?? []).forEach((c) => all(c, out)); }
  return out;
};
const text = (tree: unknown) => all(tree).flatMap((x) => (x.children ?? []).filter((c) => typeof c === 'string') as string[]).join(' ');
const tick = () => act(async () => { await new Promise((res) => setTimeout(res, 20)); });
const find = (r: renderer.ReactTestRenderer, id: string) => r.root.findAll((x) => x.props.testID === id && typeof x.props.onPress === 'function')[0];
const press = async (r: renderer.ReactTestRenderer, id: string) => {
  const n = find(r, id);
  if (!n) throw new Error(`nothing to press: ${id}`);
  await act(async () => { await (n.props.onPress as () => Promise<void> | void)(); });
};

const person: Person = { id: 'p1', display_name: 'Praveen Kamineti', preferred_name: 'Praveen', timezone: 'Europe/London', status: 'active' };
const monitoring: Consent = { id: 'c1', kind: 'monitoring', granted: true, granted_by: 'legal_representative', granted_by_name: 'Sravani', recorded_at: new Date(Date.now() - 3600_000).toISOString(), revoked_at: null, authority: 'lasting_power_of_attorney', authority_reference: 'LPA-123' };
const old: Consent = { id: 'c2', kind: 'transcripts_family', granted: true, granted_by: 'person', granted_by_name: 'Praveen', recorded_at: new Date(Date.now() - 86400_000).toISOString(), revoked_at: new Date().toISOString() };

let revoked: string[] = [];
beforeEach(() => { revoked = []; });
const fakeClient = () => ({
  status: async () => ({ person, devices: [], latest_readings: [], open_alerts: [], last_checkin: null }),
  checkins: async () => ({ checkins: [], answers_included: false }),
  circle: async () => [], reports: async () => [], visits: async () => [], profile: async () => null, reminders: async () => [], memory: async () => [],
  medications: async () => [], plan: async () => null,
  consents: async () => ({ consents: [monitoring, old].filter((c) => !revoked.includes(c.id)), effective: { transcripts_family: false, transcripts_carer: false }, retention_months: 12 }),
  revokeConsent: async (id: string) => { revoked.push(id); },
}) as unknown as CareClient;

const mount = async (canManage: boolean) => {
  let r!: renderer.ReactTestRenderer;
  await act(async () => {
    r = renderer.create(<ThemeProvider appearance={DEFAULT_APPEARANCE}><PersonScreen client={fakeClient()} person={person} canManage={canManage} onBack={() => {}} /></ThemeProvider>);
  });
  await tick();
  await press(r, 'tab-consent');
  await tick();
  return r;
};

test('each consent says who in law gave it; a withdrawn one says so and offers no button', async () => {
  const r = await mount(true);
  const shown = text(r.toJSON());
  expect(shown).toContain('Monitoring by the watch: given by their attorney under a Lasting Power of Attorney (reference LPA-123), Sravani');
  expect(shown).toContain('Family may read conversations: given by the person, Praveen');
  expect(shown).toContain('withdrawn');
  expect(find(r, 'withdraw-c1')).toBeTruthy();
  expect(find(r, 'withdraw-c2')).toBeUndefined();
  await act(async () => { r.unmount(); });
});

test('withdrawing asks first, can be called off, and then calls the server once', async () => {
  const r = await mount(true);
  await press(r, 'withdraw-c1');
  expect(text(r.toJSON())).toContain('Withdraw consent to monitoring? Monitoring pauses at once');
  await press(r, 'withdraw-no-c1');
  expect(revoked).toEqual([]);
  expect(find(r, 'withdraw-yes-c1')).toBeUndefined();
  await press(r, 'withdraw-c1');
  await press(r, 'withdraw-yes-c1');
  await tick();
  expect(revoked).toEqual(['c1']);
  expect(find(r, 'withdraw-c1')).toBeUndefined();
  await act(async () => { r.unmount(); });
});

test('a family member who cannot manage sees the consents but no withdraw button', async () => {
  const r = await mount(false);
  expect(text(r.toJSON())).toContain('Monitoring by the watch: given by');
  expect(find(r, 'withdraw-c1')).toBeUndefined();
  await act(async () => { r.unmount(); });
});

test('the words for a consent and for withdrawing it', () => {
  expect(consentLine({ ...old, revoked_at: null })).toMatch(/^Family may read conversations: given by the person, Praveen · /);
  expect(consentLine({ ...monitoring, authority: null, authority_reference: '', granted_by_name: '' })).toMatch(/^Monitoring by the watch: given by their legal representative · /);
  expect(withdrawWords(monitoring)).toContain('Monitoring pauses at once');
  expect(withdrawWords(old)).toBe('Withdraw this consent? Family may read conversations stops at once.');
});
