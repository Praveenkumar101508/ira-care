/**
 * "Trial, not for sale": the label a pilot build carries on every dashboard page (D-144). A pilot
 * can run before the product is sold only if it is plainly marked as a trial, so the label is set
 * at build time (NEXT_PUBLIC_IRA_PILOT_BUILD=1, inlined by Next like the demo-page flag) and no
 * other build shows it. The watch (IRA_PILOT_BUILD=1) and the phone app (expo.extra.pilotBuild)
 * carry the same words.
 */
export const PILOT_LABEL = 'Trial, not for sale';

/** Only the exact value turns it on, as for the demonstration pages. */
export function pilotBuild(value: string | undefined = process.env.NEXT_PUBLIC_IRA_PILOT_BUILD): boolean {
  return value === '1';
}
