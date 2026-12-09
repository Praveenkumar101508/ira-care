/**
 * Whether the appearance stored on the server may replace the one on this phone.
 *
 * A change is applied at once, kept on the phone, and sent to the server 600 ms later. A refresh that was
 * already on its way, or that reaches the server before the change is stored, brings back the old choice;
 * applied, it undid the change (the button sweep of 9 December 2026: Light pressed, Follow the phone still
 * chosen). The server's copy is therefore only taken when the refresh began after the last change here had
 * time to be stored.
 */
export const APPEARANCE_SETTLE_MS = 5_000;

export function serverAppearanceApplies(refreshStartedAt: number, lastLocalChangeAt: number | null): boolean {
  if (lastLocalChangeAt === null) return true;
  return refreshStartedAt >= lastLocalChangeAt + APPEARANCE_SETTLE_MS;
}
