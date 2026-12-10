/**
 * "Trial, not for sale": the label a pilot build of the app carries in Settings (D-144). Set at build
 * time in app.json (expo.extra.pilotBuild, written by `scripts/release/version.py --pilot`); no other
 * build shows it. The watch and the dashboard carry the same words.
 */
export const PILOT_LABEL = 'Trial, not for sale';

/** Only the boolean true turns it on; a string, a number or nothing does not. */
export function pilotBuild(extra: unknown): boolean {
  return typeof extra === 'object' && extra !== null && (extra as { pilotBuild?: unknown }).pilotBuild === true;
}
