// "Register this phone" always says what happened. On an emulator (no delivery service) the press used to
// change nothing on screen (phone emulator run 148087927597), so the outcome now comes back in words.
const device = { isDevice: true };
jest.mock('expo-device', () => ({ __esModule: true, get isDevice() { return device.isDevice; } }));
const perms = { status: 'granted' };
jest.mock('expo-notifications', () => ({
  requestPermissionsAsync: async () => perms,
  getExpoPushTokenAsync: async () => ({ data: 'ExponentPushToken[test-only]' }),
  dismissAllNotificationsAsync: async () => undefined,
}));
const store: Record<string, string> = {};
jest.mock('expo-secure-store', () => ({
  getItemAsync: async (k: string) => store[k] ?? null,
  setItemAsync: async (k: string, v: string) => { store[k] = v; },
  deleteItemAsync: async (k: string) => { delete store[k]; },
}));
import { PUSH_WORDS, registerForPushSaying } from '../push';

const client = (fails: boolean) => ({
  baseUrl: 'http://care.invalid',
  registerPush: async () => { if (fails) throw new Error('offline'); },
  unregisterPush: async () => undefined,
}) as never;

beforeEach(() => { device.isDevice = true; perms.status = 'granted'; });

test('a registered phone says so', async () => {
  const r = await registerForPushSaying(client(false));
  expect(r).toEqual({ ok: true, outcome: 'registered', line: PUSH_WORDS.registered });
});

test('an emulator is told it is not a real phone', async () => {
  device.isDevice = false;
  const r = await registerForPushSaying(client(false));
  expect(r.ok).toBe(false);
  expect(r.line).toBe(PUSH_WORDS.not_a_phone);
});

test('refused notifications and an unreachable server each have their own words', async () => {
  perms.status = 'denied';
  expect((await registerForPushSaying(client(false))).outcome).toBe('not_allowed');
  perms.status = 'granted';
  expect((await registerForPushSaying(client(true))).outcome).toBe('no_server');
});

test('every outcome is a plain sentence a carer can act on', () => {
  for (const line of Object.values(PUSH_WORDS)) {
    expect(line).toMatch(/^[A-Z].*\.$/);
    expect(line).not.toMatch(/token|FCM|Expo|null|undefined/i);
  }
});
