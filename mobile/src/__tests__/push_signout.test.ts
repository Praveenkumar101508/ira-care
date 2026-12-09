jest.mock('expo-device', () => ({ isDevice: true }));
const dismissed: number[] = [];
jest.mock('expo-notifications', () => ({
  requestPermissionsAsync: async () => ({ status: 'granted' }),
  getExpoPushTokenAsync: async () => ({ data: 'ExponentPushToken[test-only]' }),
  dismissAllNotificationsAsync: async () => { dismissed.push(1); },
}));
// The phone's secure store, as a map: what the app keeps between launches.
const store: Record<string, string> = {};
jest.mock('expo-secure-store', () => ({
  getItemAsync: async (k: string) => store[k] ?? null,
  setItemAsync: async (k: string, v: string) => { store[k] = v; },
  deleteItemAsync: async (k: string) => { delete store[k]; },
}));
import { registerForPush, settlePendingRevocation, unregisterForPush } from '../push';
import { loadPendingRevocation, loadPushToken } from '../storage';

const TOKEN = 'ExponentPushToken[test-only]';
const ada = { baseUrl: 'http://care.invalid', username: 'ada' };
const ben = { baseUrl: 'http://care.invalid', username: 'ben' };
type Client = { baseUrl: string; registerPush: (t: string) => Promise<void>; unregisterPush: (t: string) => Promise<void> };
const online = (calls: string[]): Client => ({
  baseUrl: ada.baseUrl,
  registerPush: async (t) => { calls.push(`reg ${t}`); },
  unregisterPush: async (t) => { calls.push(`unreg ${t}`); },
});
const offline = (calls: string[]): Client => ({
  baseUrl: ada.baseUrl,
  registerPush: async (t) => { calls.push(`reg ${t}`); },
  unregisterPush: () => new Promise<void>(() => { /* never answers */ }),
});
const expired = (calls: string[]): Client => ({
  baseUrl: ada.baseUrl,
  registerPush: async (t) => { calls.push(`reg ${t}`); },
  unregisterPush: async () => { throw new Error('401 Your sign-in has expired.'); },
});

beforeEach(async () => {
  await unregisterForPush(null);   // the module forgets the previous test's token
  for (const k of Object.keys(store)) delete store[k];
  dismissed.length = 0;
});

test('signing out online unregisters this phone, confirms it, and takes the notifications off the screen', async () => {
  const calls: string[] = [];
  const client = online(calls);
  expect(await registerForPush(client as never, ada)).toEqual({ registered: true });
  expect(await loadPushToken()).toBe(TOKEN);
  expect(await unregisterForPush(client as never, ada)).toBe('confirmed');
  expect(calls).toEqual([`reg ${TOKEN}`, `unreg ${TOKEN}`]);
  expect(dismissed.length).toBe(1);
  expect(await loadPendingRevocation()).toBeNull();
  expect(await loadPushToken()).toBeNull();
});

test('an offline phone still signs out at once, and keeps the revocation to retry', async () => {
  const calls: string[] = [];
  const client = offline(calls);
  await registerForPush(client as never, ada);
  const started = Date.now();
  expect(await unregisterForPush(client as never, ada, 50)).toBe('pending');
  expect(Date.now() - started).toBeLessThan(1000);
  const pending = await loadPendingRevocation();
  expect(pending).toMatchObject({ baseUrl: ada.baseUrl, username: 'ada', token: TOKEN });
  expect(await loadPushToken()).toBeNull();
});

test('a sign-out whose sign-in had already expired keeps the revocation too', async () => {
  const calls: string[] = [];
  await registerForPush(online(calls) as never, ada);
  expect(await unregisterForPush(expired(calls) as never, ada)).toBe('pending');
  expect(await loadPendingRevocation()).toMatchObject({ username: 'ada', token: TOKEN });
});

test('the same account signing in again revokes the pending token before registering', async () => {
  const calls: string[] = [];
  await registerForPush(offline(calls) as never, ada);
  await unregisterForPush(offline(calls) as never, ada, 20);
  calls.length = 0;
  const client = online(calls);
  expect(await registerForPush(client as never, ada)).toEqual({ registered: true });
  expect(calls).toEqual([`unreg ${TOKEN}`, `reg ${TOKEN}`]);
  expect(await loadPendingRevocation()).toBeNull();
});

test('another account on the same phone registers the token, which hands it over on the server', async () => {
  const calls: string[] = [];
  await registerForPush(offline(calls) as never, ada);
  await unregisterForPush(offline(calls) as never, ada, 20);
  calls.length = 0;
  const client = online(calls);
  expect(await settlePendingRevocation(client as never, ben)).toBe('kept');   // not ben's revocation to make
  expect(await registerForPush(client as never, ben)).toEqual({ registered: true });
  expect(calls).toEqual([`reg ${TOKEN}`]);                                     // the server revokes ada's rows for it
  expect(await loadPendingRevocation()).toBeNull();
});

test('a pending revocation for another server is left alone', async () => {
  const calls: string[] = [];
  await registerForPush(offline(calls) as never, ada);
  await unregisterForPush(offline(calls) as never, ada, 20);
  calls.length = 0;
  const elsewhere = { ...online(calls), baseUrl: 'http://other.invalid' };
  await registerForPush(elsewhere as never, { baseUrl: 'http://other.invalid', username: 'ada' });
  expect(calls).toEqual([`reg ${TOKEN}`]);
  expect(await loadPendingRevocation()).toMatchObject({ baseUrl: ada.baseUrl, token: TOKEN });
});

test('after an app restart the token kept on the phone is the one revoked at sign-out', async () => {
  const calls: string[] = [];
  await registerForPush(online(calls) as never, ada);
  // A restart: a fresh copy of the module, with no token in memory; only the phone's store remains.
  let fresh: typeof import('../push') | undefined;
  jest.isolateModules(() => { fresh = require('../push') as typeof import('../push'); });
  expect(await fresh!.unregisterForPush(online(calls) as never, ada)).toBe('confirmed');
  expect(calls).toEqual([`reg ${TOKEN}`, `unreg ${TOKEN}`]);
});

test('signing out with no registration revokes nothing and records nothing', async () => {
  const calls: string[] = [];
  expect(await unregisterForPush(online(calls) as never, ada)).toBe('nothing');
  expect(calls).toEqual([]);
  expect(await loadPendingRevocation()).toBeNull();
});

test('a retry that fails again keeps the revocation', async () => {
  const calls: string[] = [];
  await registerForPush(offline(calls) as never, ada);
  await unregisterForPush(offline(calls) as never, ada, 20);
  expect(await settlePendingRevocation(expired(calls) as never, ada)).toBe('kept');
  expect(await loadPendingRevocation()).not.toBeNull();
});
