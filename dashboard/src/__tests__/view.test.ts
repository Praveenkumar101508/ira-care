import type { Alert, Checkin, Reading } from '@/lib/types';
import { contactWords, visitWindowProblem, alertWords, byDay, checkinCounts, isSampleAlert, isSampleDevice, isSampleReading, polyline, realWatchesFirst, series, watchNotes, sortAlerts, timeAgo, watchWords, worstOpenAlert, seenOnWatchWords } from '@/lib/view';

const base: Alert = {
  id: 'a', person_id: 'p1', kind: 'low_battery', severity: 'notice', status: 'open', opened_at: '2026-11-21T10:00:00Z',
  current_tier: 0, acknowledged_at: null, resolved_at: null, details: {},
};

test('alerts sort most serious and unacknowledged first', () => {
  const list = [
    { ...base, id: 'n' },
    { ...base, id: 's', severity: 'sos' as const, opened_at: '2026-11-21T10:05:00Z' },
    { ...base, id: 'u', severity: 'urgent' as const },
    { ...base, id: 'k', severity: 'sos' as const, status: 'acknowledged' as const },
  ];
  expect(sortAlerts(list).map((a) => a.id)).toEqual(['s', 'u', 'n', 'k']);
});

test('the overview shows each person their worst open alert only', () => {
  const list = [
    { ...base, id: 'x', person_id: 'p2', severity: 'sos' as const },
    { ...base, id: 'y', person_id: 'p1', severity: 'urgent' as const, status: 'acknowledged' as const },
    { ...base, id: 'z', person_id: 'p1' },
  ];
  expect(worstOpenAlert(list, 'p1')?.id).toBe('z');
  expect(worstOpenAlert(list, 'p2')?.id).toBe('x');
  expect(worstOpenAlert(list, 'p3')).toBeUndefined();
});

test('alert words describe, never diagnose', () => {
  for (const kind of Object.keys({ help_requested: 1, heart_rate_outside_range: 1, no_answer_no_movement: 1, missed_checkins: 1 })) {
    expect(alertWords({ ...base, kind }).toLowerCase()).not.toMatch(/diagnos|cardiac|stroke|arrhythm/);
  }
  expect(alertWords({ ...base, kind: 'brand_new' })).toBe('brand new');
});

test('time ago in plain words', () => {
  const now = new Date('2026-11-21T12:00:00Z');
  expect(timeAgo('2026-11-21T11:59:50Z', now)).toBe('just now');
  expect(timeAgo('2026-11-21T11:30:00Z', now)).toBe('30 min ago');
  expect(timeAgo('2026-11-20T12:00:00Z', now)).toBe('24 h ago');
  expect(timeAgo('2026-11-10T12:00:00Z', now)).toBe('11 days ago');
  expect(timeAgo(null, now)).toBe('never');
});

test('a reading series is one kind, oldest first, and draws as a polyline', () => {
  const readings: Reading[] = [
    { kind: 'heart_rate', value: 80, unit: 'bpm', recorded_at: '2026-11-21T10:02:00Z' },
    { kind: 'steps', value: 5, unit: '', recorded_at: '2026-11-21T10:01:00Z' },
    { kind: 'heart_rate', value: 70, unit: 'bpm', recorded_at: '2026-11-21T10:00:00Z' },
  ];
  const pts = series(readings, 'heart_rate');
  expect(pts.map((p) => p.v)).toEqual([70, 80]);
  const path = polyline(pts, 100, 50, 0);
  expect(path).toBe('0.0,50.0 100.0,0.0');
  expect(polyline([], 100, 50)).toBe('');
  expect(polyline([pts[0]], 100, 50)).toBe('50.0,25.0');
});

test('check-in counts and day buckets', () => {
  const mk = (status: string, at: string): Checkin => ({
    id: at, scheduled_at: at, asked_at: null, status, question_kind: 'mood', question_text: '', answered_at: null,
    answer_summary: '', answer_text: '', answered_via: 'none',
  });
  const list = [mk('answered', '2026-11-21T10:00:00Z'), mk('missed', '2026-11-21T11:00:00Z'), mk('skipped_quiet', '2026-11-20T23:00:00Z'), mk('scheduled', '2026-11-22T08:00:00Z')];
  expect(checkinCounts(list)).toEqual({ answered: 1, missed: 1, skippedQuiet: 1, other: 1 });
  const days = byDay(list, 'scheduled_at');
  expect(days.map((d) => d.day)).toEqual(['2026-11-22', '2026-11-21', '2026-11-20']);
  expect(days[1].items).toHaveLength(2);
});

import type { Visit } from '@/lib/types';
import { timeline, visitLine } from '@/lib/view';

const visit: Visit = {
  id: 'v1', person_id: 'p1', carer_member_id: null, carer_name: 'Sravani', planned_start: '2026-11-23T10:00:00+00:00',
  planned_end: '2026-11-23T11:00:00+00:00', purpose: 'Morning visit', status: 'planned', arrived_at: null, departed_at: null,
  outcome: '', notes: '', handover: '', created_at: '2026-11-22T09:00:00+00:00', updated_at: '2026-11-22T09:00:00+00:00',
  tasks: [{ id: 't1', visit_id: 'v1', title: 'Breakfast', position: 0, done: true, done_at: null, note: '' },
    { id: 't2', visit_id: 'v1', title: 'Medication', position: 1, done: false, done_at: null, note: '' }],
};
const checkin: Checkin = {
  id: 'c1', scheduled_at: '2026-11-23T09:30:00+00:00', asked_at: '2026-11-23T09:30:00+00:00', status: 'answered', question_kind: 'wellbeing',
  question_text: 'How are you?', answered_at: '2026-11-23T09:31:00+00:00', answer_summary: 'Said they were well.', answer_text: '', answered_via: 'voice',
};

test('the timeline names the source of every line and sorts newest first', () => {
  const missed = { ...visit, id: 'v2', status: 'missed' as const, planned_start: '2026-11-23T14:00:00+00:00', planned_end: '2026-11-23T15:00:00+00:00' };
  const closed = { ...base, id: 'a1', kind: 'help_requested', severity: 'sos' as const, status: 'resolved' as const, resolved_at: '2026-11-23T12:00:00+00:00', outcome: 'all_well' as const };
  const open = { ...base, id: 'a2', status: 'open' as const };
  const rows = timeline([checkin], [visit, missed], [closed, open]);
  expect(rows.map((r) => r.id)).toEqual(['v-v2', 'a-a1', 'v-v1', 'c-c1']);
  expect(rows.map((r) => r.source)).toEqual(['server', 'watch', 'carer', 'watch']);
  expect(rows.find((r) => r.id === 'v-v2')?.tone).toBe('urgent');
  expect(rows.some((r) => r.id === 'a-a2')).toBe(false);
});

test('a visit line says who, when, what and how many tasks were done', () => {
  expect(visitLine(visit)).toBe('Sravani, 10:00 to 11:00: Morning visit; 1 of 2 tasks done.');
  expect(visitLine({ ...visit, status: 'departed', outcome: 'all_well', handover: 'Ate well.' })).toBe('Sravani, 10:00 to 11:00. Outcome: All well; 1 of 2 tasks done. Handover: Ate well.');
  expect(visitLine({ ...visit, carer_name: '', tasks: [], purpose: '' })).toBe('A carer, 10:00 to 11:00.');
});

import { freshness, headline } from '@/lib/view';

test('a reading says when it was recorded and received, and is called stale or unavailable plainly', () => {
  const now = new Date('2026-11-24T10:00:00Z');
  expect(freshness(undefined, 30, now)).toEqual({ state: 'unavailable', words: 'No reading yet' });
  const fresh = freshness({ recorded_at: '2026-11-24T09:58:00Z', received_at: '2026-11-24T09:59:00Z' }, 30, now);
  expect(fresh.state).toBe('fresh'); expect(fresh.words).toContain('Recorded 2 min ago'); expect(fresh.words).toContain('received 1 min ago');
  const late = freshness({ recorded_at: '2026-11-24T09:00:00Z', received_at: '2026-11-24T09:45:00Z' }, 30, now);
  expect(late.state).toBe('stale'); expect(late.words).toContain('45 min after it was recorded');
});

test('the headline reads the alerts first, then the watch, the last check-in and the next visit', () => {
  const now = new Date('2026-11-24T10:00:00Z');
  const base = { open_alerts: [], devices: [{ last_sync_at: '2026-11-24T09:55:00Z', on_wrist: true }], last_checkin: { status: 'answered', scheduled_at: '2026-11-24T09:30:00Z' } };
  expect(headline({ ...base, open_alerts: [{ severity: 'sos', status: 'open' }] }, null, now)).toBe('1 alert waiting for someone');
  expect(headline({ ...base, open_alerts: [{ severity: 'sos', status: 'acknowledged' }] }, null, now)).toBe('Someone is on their way');
  expect(headline(base, { carer_name: 'Sravani', planned_start: '2026-11-24T11:00:00+00:00', status: 'planned' }, now)).toBe('All well: last check-in answered 30 min ago, Sravani due at 11:00');
  expect(headline({ ...base, devices: [{ last_sync_at: '2026-11-24T07:00:00Z', on_wrist: true }] }, null, now)).toContain('watch last synced 3 h ago');
  expect(headline({ ...base, devices: [] }, null, now)).toContain('no watch paired');
});

test('the headline never says All well when the system cannot vouch for it', () => {
  const now = new Date('2026-11-24T10:00:00Z');
  const base = { open_alerts: [], devices: [{ last_sync_at: '2026-11-24T09:55:00Z', on_wrist: true }], last_checkin: { status: 'answered', scheduled_at: '2026-11-24T09:30:00Z' } };
  expect(headline(base, null, now, {})).toMatch(/^All well/);
  for (const [flag, words] of [['dataStale', 'could not be refreshed'], ['monitoringPaused', 'monitoring is paused'], ['deliveryProblem', 'not getting out']] as const) {
    const h = headline(base, null, now, { [flag]: true });
    expect(h).not.toMatch(/^All well/);
    expect(h).toMatch(/^Cannot confirm all is well/);
    expect(h).toContain(words);
  }
  // A problem the person already has is still said first, with the system problem after it.
  const h = headline({ ...base, devices: [] }, null, now, { deliveryProblem: true });
  expect(h).toContain('no watch paired'); expect(h).toContain('not getting out');
});


test('a visit must end after it starts, said in words before anything is sent', () => {
  expect(visitWindowProblem('2026-12-09T10:00', '2026-12-09T10:00')).toBe('The visit must end after it starts.');
  expect(visitWindowProblem('2026-12-09T11:00', '2026-12-09T10:00')).toBe('The visit must end after it starts.');
  expect(visitWindowProblem('', '2026-12-09T10:00')).toBe('Choose when the visit starts and ends.');
  expect(visitWindowProblem('2026-12-09T10:00', '2026-12-09T10:30')).toBeNull();
});

test('seeded sample data is recognised by its source or flag; a real watch reading is not', () => {
  const r: Reading = { kind: 'heart_rate', value: 70, unit: 'bpm', recorded_at: '2026-12-08T10:00:00Z' };
  expect(isSampleReading({ ...r, source: 'simulator' })).toBe(true);
  expect(isSampleReading({ ...r, source: 'watch' })).toBe(false);
  expect(isSampleReading(r)).toBe(false);
  expect(isSampleReading(null)).toBe(false);
  expect(isSampleAlert({ ...base, details: { sample: true } })).toBe(true);
  expect(isSampleAlert({ ...base, details: { demo: true } })).toBe(true);
  expect(isSampleAlert({ ...base, details: { summary: 'real' } })).toBe(false);
  expect(isSampleAlert({ ...base, details: null as unknown as Record<string, unknown> })).toBe(false);
});


test('a sample watch is told from a real one by the seed\'s marks, listed last and said to be a sample', () => {
  const sample = { id: 's', status: 'paired', battery_percent: 82, on_wrist: true, last_sync_at: new Date().toISOString(), sample: true, app_version: 'demo-seed' };
  const real = { id: 'r', status: 'paired', battery_percent: 61, on_wrist: true, last_sync_at: new Date().toISOString(), sample: false, app_version: '0.9' };
  expect(isSampleDevice(sample)).toBe(true);
  expect(isSampleDevice({ app_version: 'demo-seed' })).toBe(true);   // an older server that does not send the flag
  expect(isSampleDevice(real)).toBe(false);
  expect(isSampleDevice(undefined)).toBe(false);
  expect(realWatchesFirst([sample, real]).map((d) => d.id)).toEqual(['r', 's']);
  expect(watchWords(sample)).toMatch(/^Sample watch \(seeded data, not a real watch\): paired, battery 82 %/);
  expect(watchWords(real)).toMatch(/^paired, battery 61 %/);
});

test('an alert the server marks as sample is a sample alert, as is one whose details say so', () => {
  expect(isSampleAlert({ ...base, sample: true })).toBe(true);
  expect(isSampleAlert({ ...base, details: { sample: true } })).toBe(true);
  expect(isSampleAlert({ ...base, sample: false })).toBe(false);
});

test('the watch card says what the wrist knows (G2, G4, G5)', () => {
  expect(watchNotes({}, 'UTC')).toEqual([]);
  expect(watchNotes({ outbox_pending: 1, microphone_permission: false, talk_last_error: 'microphone_permission_off',
    talk_last_error_at: '2026-12-10T16:05:00Z' }, 'UTC')).toEqual([
    '1 urgent event waiting on the watch to be sent',
    'microphone permission OFF (Talk cannot hear)',
    'Talk last failed at 16:05: microphone permission off',
  ]);
  expect(watchNotes({ outbox_pending: 0, microphone_permission: true, talk_last_error: 'something_new' }, 'UTC'))
    .toEqual(['Talk last failed: an unexpected error']);
});

test('the watch card says when IRA last restarted after a crash, and when the battery saver may stop it (R1, D-168)', () => {
  const now = new Date('2026-12-13T12:00:00Z');
  expect(watchNotes({ last_crash_at: '2026-12-13T04:05:00Z', last_crash_kind: 'IllegalStateException' }, 'UTC', now))
    .toEqual(['IRA restarted after an error at 04:05 on 13 Dec (IllegalStateException)']);
  // A crash more than a week old is history, not news: the card no longer carries it.
  expect(watchNotes({ last_crash_at: '2026-12-05T11:00:00Z', last_crash_kind: 'IllegalStateException' }, 'UTC', now)).toEqual([]);
  expect(watchNotes({ last_crash_at: 'not a time', last_crash_kind: 'IllegalStateException' }, 'UTC', now)).toEqual([]);
  expect(watchNotes({ battery_optimisation_ignored: false }, 'UTC', now))
    .toEqual(["the watch's battery saver may stop IRA in the background: allow IRA to run in the background in the watch's battery settings"]);
  expect(watchNotes({ battery_optimisation_ignored: true }, 'UTC', now)).toEqual([]);
  expect(watchNotes({ battery_optimisation_ignored: null }, 'UTC', now)).toEqual([]);
});

test('the watch states it drew are listed in order with their times (G1)', () => {
  const details = { seen_on_watch: { on_the_way: '2026-12-10T16:09:00+00:00', received: '2026-12-10T16:07:30+00:00', asking: 'x' } };
  expect(seenOnWatchWords({ details }, 'UTC')).toBe('Seen on the watch: help request received 16:07 · on the way 16:09');
  expect(seenOnWatchWords({ details: {} }, 'UTC')).toBeNull();
  expect(seenOnWatchWords({ details: { seen_on_watch: { arrived: 'not a time' } } }, 'UTC')).toBeNull();
});

test('a circle contact is shown as flagged, verified with the date, test sent, or not yet verified (R26)', () => {
  expect(contactWords({ flagged_reason: '3 messages in a row could not be delivered to this contact', verified_at: '2026-12-01T10:00:00Z' }))
    .toEqual({ words: '3 messages in a row could not be delivered to this contact', flagged: true });
  const v = contactWords({ verified_at: '2026-12-01T10:00:00Z' });
  expect(v.flagged).toBe(false);
  expect(v.words).toMatch(/^verified /);
  expect(v.words).toContain('2026');
  expect(contactWords({ last_test_alert_at: '2026-12-01T10:00:00Z' })).toEqual({ words: 'test sent, not yet confirmed', flagged: false });
  expect(contactWords({})).toEqual({ words: 'not yet verified', flagged: false });
});
