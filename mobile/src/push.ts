import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';
import type { CareClient } from './api/client';
import { clearPendingRevocation, loadPendingRevocation, loadPushToken, savePendingRevocation, savePushToken, type PendingRevocation } from './storage';

/**
 * Register this phone for push. The backend sends through the existing
 * notifier (mobile push is off there until its key is configured), so this is
 * best effort and silent when unavailable.
 *
 * The token this phone registered is kept on the phone (`savePushToken`) so that a sign-out after an app
 * restart still knows which token to revoke.
 */
let registeredToken: string | null = null;

/** Who the registration is for, so a revocation left pending can be matched to a later sign-in. */
export interface PushIdentity { baseUrl: string; username: string }

export async function registerForPush(client: CareClient, who?: PushIdentity): Promise<boolean> {
  return (await registerForPushSaying(client, who)).ok;
}

/** Why a registration did not happen, in words the Settings screen shows (PUSH_WORDS). */
export type PushOutcome = 'registered' | 'not_a_phone' | 'not_allowed' | 'no_server';

/** What the Settings screen says after "Register this phone" is pressed: the result, never silence. */
export const PUSH_WORDS: Record<PushOutcome, string> = {
  registered: 'This phone is registered for alerts.',
  not_a_phone: 'This is not a real phone (an emulator or a test device), so it cannot receive alerts.',
  not_allowed: "Notifications are turned off for IRA CARE in this phone's settings. Turn them on, then try again.",
  no_server: 'The care server could not be reached. Try again when the phone is connected.',
};

/**
 * [registerForPush] with the reason. Pressing "Register this phone" on a phone that cannot register used to
 * change nothing on screen (phone emulator run 148087927597: emulators have no delivery service), so the
 * outcome is now always said.
 */
export async function registerForPushSaying(client: CareClient, who?: PushIdentity): Promise<{ ok: boolean; outcome: PushOutcome; line: string }> {
  const result = (outcome: PushOutcome) => ({ ok: outcome === 'registered', outcome, line: PUSH_WORDS[outcome] });
  try {
    if (!Device.isDevice) return result('not_a_phone');
    if (who) await settlePendingRevocation(client, who);
    const { status } = await Notifications.requestPermissionsAsync();
    if (status !== 'granted') return result('not_allowed');
    const token = (await Notifications.getExpoPushTokenAsync()).data;
    await client.registerPush(token, Platform.OS);
    registeredToken = token;
    await savePushToken(token);
    // The server revokes this token for every other account on this phone when a new account registers it
    // (account switching), so a revocation left pending for the same token is settled by that registration.
    const pending = await loadPendingRevocation();
    if (pending && pending.token === token && pending.baseUrl === client.baseUrl) await clearPendingRevocation();
    return result('registered');
  } catch {
    return result('no_server');
  }
}

/** A revocation that could not be confirmed at sign-out (offline, timed out, or the sign-in had expired) is
 *  kept on the phone and retried the next time the same account signs in on the same server. For another
 *  account, registering the phone's token hands it over on the server; a pending revocation for a different
 *  token stays until its own account signs in again. */
export async function settlePendingRevocation(client: CareClient, who: PushIdentity): Promise<'none' | 'revoked' | 'kept'> {
  const pending = await loadPendingRevocation();
  if (!pending) return 'none';
  if (pending.baseUrl !== who.baseUrl || pending.username !== who.username) return 'kept';
  try {
    await client.unregisterPush(pending.token);
    await clearPendingRevocation();
    return 'revoked';
  } catch {
    return 'kept';
  }
}

export type UnregisterOutcome = 'confirmed' | 'pending' | 'nothing';

/** On sign-out: stop this phone receiving the account's alerts, and take the account's
 *  notifications off the screen. Bounded: signing out never waits on the network for longer than
 *  `timeoutMs`, and an offline phone still signs out. The server's confirmation is awaited before the
 *  token is forgotten; without it, the revocation is kept on the phone and retried at the next
 *  sign-in (`settlePendingRevocation`). Until the server confirms, or the push service reports the device
 *  gone, or another account registers this phone, the server still holds the token as active: that window is
 *  reported, not hidden (`docs/mobile/PUSH_TOKEN_LIFECYCLE.md`). */
export async function unregisterForPush(client: CareClient | null, who?: PushIdentity, timeoutMs = 3000): Promise<UnregisterOutcome> {
  const token = registeredToken ?? (await loadPushToken());
  registeredToken = null;
  try { await Notifications.dismissAllNotificationsAsync(); } catch { /* not fatal */ }
  if (!token) return 'nothing';
  // Written first, so that a crash or a kill during the request still leaves the revocation to be retried.
  const pending: PendingRevocation = { baseUrl: who?.baseUrl ?? client?.baseUrl ?? '', username: who?.username ?? '', token, since: new Date().toISOString() };
  await savePendingRevocation(pending);
  await savePushToken(null);
  if (!client) return 'pending';
  let timer: ReturnType<typeof setTimeout> | undefined;
  const limit = new Promise<'timeout'>((r) => { timer = setTimeout(() => r('timeout'), timeoutMs); });
  try {
    const result = await Promise.race([client.unregisterPush(token).then(() => 'confirmed' as const, () => 'failed' as const), limit]);
    if (result === 'confirmed') {
      await clearPendingRevocation();
      return 'confirmed';
    }
    return 'pending';
  } finally {
    if (timer) clearTimeout(timer);
  }
}
