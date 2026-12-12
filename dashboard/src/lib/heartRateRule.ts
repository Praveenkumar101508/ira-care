import type { SafetySettings } from './types';

/** True when the server says the heart-rate rule is locked for this deployment (D-148, D-149; the default in every
 *  deployment since D-163). Only a locked server sends `heart_rate_rule`; its absence means a recorded decision has
 *  unlocked the rule there (or the server is older than the lock), so the range fields are shown. */
export function heartRateRuleLocked(settings: Pick<SafetySettings, 'heart_rate_rule'> | null | undefined): boolean {
  return settings?.heart_rate_rule === 'locked';
}

/** What a screen says in place of a range while the rule is locked. It never shows a number or a field, so
 *  nothing suggests a range is being checked. */
export const HEART_RATE_LOCKED_WORDS =
  'The heart-rate range is switched off until a recorded decision turns it on, so no heart-rate range can be set and nothing is checked against one. ' +
  'Help, falls, missed check-ins and the other checks work as before.';
