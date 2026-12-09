import { describe, expect, test } from 'vitest';
import {
  alertStatusWords, checkinKindWords, checkinStatusWords, confirmedViaWords, consentWords, doseWords, EMPTY, freshnessWords,
  personStatusWords, readingWords, roleWords, routineWords, severityWords, sourceWords, subscriptionWords, timezoneWords,
} from '../lib/words';

describe('every stored code has plain words, and an unknown code still reads', () => {
  test('readings, freshness and check-ins', () => {
    expect(readingWords('heart_rate')).toBe('Heart rate');
    expect(readingWords('on_wrist')).toBe('On the wrist');
    expect(readingWords('skin_temp_new')).toBe('Skin temp new');
    expect(freshnessWords('fresh')).toBe('Current');
    expect(freshnessWords('stale')).toBe('Old');
    expect(freshnessWords('unavailable')).toBe('No reading');
    expect(checkinKindWords('wellbeing')).toBe('How are you');
    expect(checkinKindWords('safety')).toBe('Safety check');
    expect(checkinStatusWords('answered')).toBe('Answered');
    expect(checkinStatusWords('missed')).toBe('No answer');
    expect(checkinStatusWords('skipped_quiet')).toBe('Skipped, quiet hours');
    expect(checkinStatusWords('asked')).toContain('waiting');
  });

  test('alerts, people and time zones', () => {
    expect(severityWords('sos')).toBe('Help');
    expect(severityWords('urgent')).toBe('Urgent');
    expect(alertStatusWords('acknowledged')).toBe('Someone is on the way');
    expect(alertStatusWords('open')).toContain('nobody has responded');
    expect(personStatusWords('active')).toBe('being looked after');
    expect(personStatusWords('paused')).toBe('monitoring paused');
    expect(timezoneWords('Europe/London')).toBe('London time');
    expect(timezoneWords('America/New_York')).toBe('New York time');
    expect(timezoneWords('UTC')).toBe('UTC');
  });

  test('doses, roles, routines, consents, sources and plans', () => {
    expect(doseWords('taken')).toBe('Taken');
    expect(doseWords('skipped')).toBe('Not today');
    expect(confirmedViaWords('checkin')).toBe('said on the watch');
    expect(confirmedViaWords('none')).toBe('');
    expect(roleWords('care_organisation')).toBe('Care organisation');
    expect(roleWords('family')).toBe('Family');
    expect(routineWords('social')).toBe('Company');
    expect(consentWords('transcripts_family')).toBe('Family may read conversations');
    expect(consentWords('activity_sharing')).toContain('activity estimate');
    expect(sourceWords('transcript')).toBe('Conversation');
    expect(sourceWords('server')).toBe('IRA');
    expect(subscriptionWords('past_due')).toBe('payment overdue');
  });

  test('no table word carries an underscore or a developer word, and every empty state is a sentence', () => {
    const all = [readingWords, freshnessWords, checkinKindWords, checkinStatusWords, severityWords, alertStatusWords,
      personStatusWords, doseWords, roleWords, routineWords, consentWords, sourceWords];
    for (const f of all) for (const code of ['heart_rate', 'skipped_quiet', 'care_organisation', 'on_wrist']) {
      expect(f(code)).not.toMatch(/_/);
    }
    for (const line of Object.values(EMPTY)) {
      expect(line).toMatch(/\.$/);
      expect(line).not.toMatch(/^None\.?$/);
    }
  });
});
