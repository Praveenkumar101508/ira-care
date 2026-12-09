import { calmLine, clockWords } from '../model/calm';
import type { Alert } from '../api/types';

const open: Alert = { id: 'a1', person_id: 'p1', kind: 'help_requested', severity: 'sos', status: 'open', opened_at: new Date().toISOString(), current_tier: 1, acknowledged_at: null, resolved_at: null, details: {} };
const last = (status: string) => ({ question_kind: 'wellbeing', status, scheduled_at: '2026-12-09T16:05:00+00:00', answer_summary: '' });

test('the clock reads in the person\'s zone, lower case, without seconds', () => {
  expect(clockWords('2026-12-09T16:05:00+00:00', 'Europe/London')).toBe('4:05 pm');
  expect(clockWords('2026-12-09T16:05:00+00:00', 'Asia/Kolkata')).toBe('9:35 pm');
  expect(clockWords('2026-12-09T16:05:00+00:00', 'Not/AZone')).toMatch(/\d{1,2}:\d{2} [ap]m/);
  expect(clockWords('nonsense')).toBe('');
});

test('the calm line is true: all is well only when nothing is open and the last check-in was answered', () => {
  expect(calmLine([], last('answered'), 'Europe/London')).toBe('All is well · last check-in 4:05 pm');
  expect(calmLine([], last('missed'), 'Europe/London')).toBe('No answer to the 4:05 pm check-in');
  expect(calmLine([], last('asked'), 'Europe/London')).toBe('IRA is asking now · 4:05 pm check-in');
  expect(calmLine([], last('scheduled'), 'Europe/London')).toBe('All is well · next check-in 4:05 pm');
  expect(calmLine([], null)).toBe('All is well · no check-in yet');
  expect(calmLine([open], last('answered'))).toBe('One alert is open');
  expect(calmLine([open, { ...open, id: 'a2', status: 'acknowledged' }], last('answered'))).toBe('2 alerts are open');
  expect(calmLine([{ ...open, status: 'resolved' }], last('answered'), 'Europe/London')).toContain('All is well');
});
