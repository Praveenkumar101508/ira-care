/**
 * The words that say why alerts cannot reach this phone (`push.ts` uses them; the home screen shows
 * them, safety audit R27). Kept apart from push.ts, which imports the device and notification modules,
 * so a screen can show the words without them.
 */
export const NOT_A_PHONE = 'This is not a phone (an emulator or a simulator), so alerts cannot reach it. On a real phone, press Register this phone.';
export const NOTIFICATIONS_OFF = "Notifications are turned off for IRA CARE on this phone. Allow them in the phone's settings, then press Register this phone again.";
export function couldNotRegister(e: unknown): string {
  const why = e instanceof Error && e.message ? e.message : String(e || 'no answer');
  return `This phone could not be registered: ${why.endsWith('.') ? why : `${why}.`} Check the connection and try again.`;
}

/**
 * What the last Register press came to, for the Settings line and the home screen. The reason alone
 * is what the app already shows after its own attempt at sign-in, so a press that ends the same way
 * says it was tried just now: the person sees that the button did something, and the words stay honest.
 */
export function registerOutcome(r: { registered: boolean; reason?: string }): string {
  if (r.registered) return 'Registered just now.';
  return `Tried just now. ${r.reason ?? 'This phone could not be registered. Try again.'}`;
}
