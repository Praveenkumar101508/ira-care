/**
 * Pressing "Register this phone" must say in words why it could not register (the button sweep of
 * 9 December 2026, run 48212842741: on the emulator the press changed nothing on screen).
 */
const mockDevice = { isDevice: false };
const mockPermission = { status: 'granted' };
const mockToken: { fail: Error | null } = { fail: null };
jest.mock('expo-device', () => ({ get isDevice() { return mockDevice.isDevice; } }));   // read at each call, not copied at import
jest.mock('expo-notifications', () => ({
  requestPermissionsAsync: async () => mockPermission,
  getExpoPushTokenAsync: async () => { if (mockToken.fail) throw mockToken.fail; return { data: 'ExponentPushToken[test-only]' }; },
  dismissAllNotificationsAsync: async () => {},
}));
const store: Record<string, string> = {};
jest.mock('expo-secure-store', () => ({
  getItemAsync: async (k: string) => store[k] ?? null,
  setItemAsync: async (k: string, v: string) => { store[k] = v; },
  deleteItemAsync: async (k: string) => { delete store[k]; },
}));
import { NOTIFICATIONS_OFF, NOT_A_PHONE, registerForPush, unregisterForPush } from '../push';

const client = { baseUrl: 'http://care.invalid', registerPush: async () => {}, unregisterPush: async () => {} } as never;

beforeEach(async () => { await unregisterForPush(null); mockDevice.isDevice = false; mockPermission.status = 'granted'; mockToken.fail = null; });

test('on an emulator the outcome says this is not a phone', async () => {
  expect(await registerForPush(client)).toEqual({ registered: false, reason: NOT_A_PHONE });
  expect(NOT_A_PHONE).toMatch(/not a phone/);
});

test('with notifications refused the outcome says where to allow them', async () => {
  mockDevice.isDevice = true; mockPermission.status = 'denied';
  expect(await registerForPush(client)).toEqual({ registered: false, reason: NOTIFICATIONS_OFF });
  expect(NOTIFICATIONS_OFF).toMatch(/settings/);
});

test('when the token or the server fails the outcome carries the reason and says to try again', async () => {
  mockDevice.isDevice = true; mockToken.fail = new Error('No connection.');
  const out = await registerForPush(client);
  expect(out.registered).toBe(false);
  expect(out.reason).toContain('No connection.');
  expect(out.reason).toMatch(/try again/i);
});

test('on a phone with notifications allowed it registers', async () => {
  mockDevice.isDevice = true;
  expect(await registerForPush(client)).toEqual({ registered: true });
});
