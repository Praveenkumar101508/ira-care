/**
 * Safety audit R27 (D-156): the phone says whether an alert reached it, and a phone that blocks
 * notifications is told on the home screen, not only in Settings.
 */
import React from 'react';
import renderer from 'react-test-renderer';
import type { Alert } from '../api/types';
import { ThemeProvider } from '../appearance/ThemeContext';
import { DEFAULT_APPEARANCE } from '../appearance/theme';
import { deliveryLine } from '../model/alerts';
import { NOTIFICATIONS_OFF, NOT_A_PHONE, registerOutcome } from '../pushWords';
import { AlertsScreen } from '../screens/AlertsScreen';
import { HomeTab, PUSH_OFF_WORDS, type HomeActions, type HomeData } from '../shell/HomeTab';

type Node = { props: Record<string, unknown>; children?: (Node | string)[] | null; type?: string };
const all = (n: Node | string | null | (Node | string)[], out: Node[] = []): Node[] => {
  if (Array.isArray(n)) { n.forEach((x) => all(x, out)); return out; }
  if (n && typeof n !== 'string') { out.push(n); (n.children ?? []).forEach((c) => all(c, out)); }
  return out;
};
const byId = (tree: Node | Node[], id: string) => all(tree).find((n) => n.props.testID === id);
const text = (n: Node | undefined): string => (n ? all(n).flatMap((x) => (x.children ?? []).filter((c) => typeof c === 'string') as string[]).join(' ') : '');
const render = (el: React.ReactElement) => renderer.create(<ThemeProvider appearance={DEFAULT_APPEARANCE}>{el}</ThemeProvider>).toJSON() as Node | Node[];

const person = { id: 'p1', display_name: 'Test Person', preferred_name: 'Tess', timezone: 'UTC', status: 'active' as const };
const alert = (over: Partial<Alert>): Alert => ({ id: 'a1', person_id: 'p1', kind: 'help_requested', severity: 'sos', status: 'escalating', opened_at: new Date().toISOString(), current_tier: 1, acknowledged_at: null, resolved_at: null, details: {}, ...over });
const actions: HomeActions = { onHelp: () => {}, onTalk: () => {}, onAlerts: () => {}, onCare: () => {}, onSettings: () => {}, onSwitchPerson: () => {}, onOnMyWay: () => {}, onArrive: () => {}, onDepart: () => {}, onReminder: () => {} };
const home = (over: Partial<HomeData>): HomeData => ({ experience: 'family', memberships: [], people: [person], person, alerts: [], visits: [], reminders: [], cardOrder: [], error: '', ...over });

test('the words say delivered and when, sent but not confirmed, or not delivered and why', () => {
  const at = new Date(2026, 11, 11, 10, 7).toISOString();
  const when = new Date(at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  expect(deliveryLine(alert({ my_delivery: { state: 'delivered', at, detail: 'delivered to your phone' } }))).toBe(`Delivered to your phone at ${when}.`);
  expect(deliveryLine(alert({ my_delivery: { state: 'pending', at: null, detail: 'sent to your phone, delivery not yet confirmed' } }))).toMatch(/^Sent to your phone, delivery not yet confirmed/);
  const no = deliveryLine(alert({ my_delivery: { state: 'not_delivered', at: null, detail: 'failed: DeviceNotRegistered' } }));
  expect(no).toMatch(/^Not delivered to your phone/);
  expect(no).toContain('DeviceNotRegistered');
  expect(no).toMatch(/notifications/);
  // Not in the circle, or a server that did not say: no line, never a guess.
  expect(deliveryLine(alert({ my_delivery: { state: 'none', at: null, detail: '' } }))).toBeNull();
  expect(deliveryLine(alert({}))).toBeNull();
});

test('an open alert on the Alerts screen carries its delivery line; a resolved one does not', () => {
  const open = alert({ my_delivery: { state: 'not_delivered', at: null, detail: 'no phone registered for push by this member' } });
  const done = alert({ id: 'a2', status: 'resolved', resolved_at: new Date().toISOString(), my_delivery: { state: 'delivered', at: new Date().toISOString(), detail: '' } });
  const tree = render(<AlertsScreen alerts={[open, done]} people={[person]} onAcknowledge={async () => {}} onResolve={async () => {}} onBack={() => {}} onCall999={() => {}} />);
  expect(text(byId(tree, 'delivery-a1'))).toContain('Not delivered to your phone');
  expect(text(byId(tree, 'delivery-a1'))).toContain('no phone registered');
  expect(byId(tree, 'delivery-a2')).toBeUndefined();
});

test('a family phone that blocks notifications is told on the home screen, with the way to Settings', () => {
  const tree = render(<HomeTab d={home({ pushRegistered: false, pushReason: NOTIFICATIONS_OFF })} a={actions} />);
  const card = byId(tree, 'card-push-off');
  expect(card).toBeTruthy();
  expect(text(card)).toContain('Alerts cannot reach this phone');
  expect(text(card)).toContain(NOTIFICATIONS_OFF);
  expect(byId(tree, 'home-push-settings')).toBeTruthy();
  // With no reason given the card still says what to do.
  expect(text(byId(render(<HomeTab d={home({ pushRegistered: false, pushReason: null })} a={actions} />), 'card-push-off'))).toContain(PUSH_OFF_WORDS);
});

test('the card is not shown when the phone is registered, while checking, to the wearer, or on an emulator', () => {
  expect(byId(render(<HomeTab d={home({ pushRegistered: true })} a={actions} />), 'card-push-off')).toBeUndefined();
  expect(byId(render(<HomeTab d={home({ pushRegistered: null })} a={actions} />), 'card-push-off')).toBeUndefined();
  expect(byId(render(<HomeTab d={home({ experience: 'wearer', pushRegistered: false, pushReason: NOTIFICATIONS_OFF })} a={actions} />), 'card-push-off')).toBeUndefined();
  expect(byId(render(<HomeTab d={home({ pushRegistered: false, pushReason: NOT_A_PHONE })} a={actions} />), 'card-push-off')).toBeUndefined();
  // A carer's phone is a phone that alerts must reach too.
  expect(byId(render(<HomeTab d={home({ experience: 'carer', pushRegistered: false, pushReason: NOTIFICATIONS_OFF })} a={actions} />), 'card-push-off')).toBeTruthy();
});

test('a Register press that ends the same way says it was tried just now, so the screen visibly answers the press', () => {
  expect(registerOutcome({ registered: true })).toBe('Registered just now.');
  expect(registerOutcome({ registered: false, reason: NOT_A_PHONE })).toBe(`Tried just now. ${NOT_A_PHONE}`);
  expect(registerOutcome({ registered: false })).toBe('Tried just now. This phone could not be registered. Try again.');
  expect(registerOutcome({ registered: false, reason: NOT_A_PHONE })).not.toBe(NOT_A_PHONE);
});
