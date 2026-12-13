import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import type { Alert, Permissions, Person, SafetySettings } from '@/lib/types';

/**
 * Safety audit R10 and R9 (D-169): a care manager sets how long the watch asks "Do you need help?" after
 * the Help button (no answer sends) and how often it asks the person to press Help as a test. A failed
 * test and a cancelled press are named in words, not as codes.
 */
vi.mock('next/navigation', () => ({ useParams: () => ({ id: 'p1' }), useSearchParams: () => new URLSearchParams('tab=care') }));
vi.mock('next/link', () => ({ default: ({ children, href }: { children: unknown; href: string }) => <a href={href}>{children as never}</a> }));

const perms: Permissions = {
  role: 'workspace_admin', label: 'Care manager', who: 'Who text.', sees_everyone: true, can_read: true, can_act: true, can_manage: true,
  actions: { view_care_plan: true, edit_care_plan: true, record_visits: true, acknowledge_alerts: true },
};
const person: Person = { id: 'p1', display_name: 'Test Person', preferred_name: 'Tess', timezone: 'UTC', status: 'active', notes: '', home_address: '', home_latitude: null, home_longitude: null, home_radius_m: 150, emergency_summary: '', has_access_notes: false, room: '' };
const settings = {
  quiet_start: '22:00:00', quiet_end: '07:00:00', checkin_min_minutes: 15, checkin_max_minutes: 20, repeat_after_s: 60, sensor_check_after_s: 120,
  heart_rate_min: null, heart_rate_max: null, no_movement_window_s: 180, movement_floor_steps: 1, off_wrist_alert_minutes: 30,
  battery_alert_percent: 15, sync_alert_minutes: 30, missed_checkins_before_escalation: 3, ack_wait_minutes: 5, ask_first_wait_s: 60,
  heart_rate_confirm_readings: 2, heart_rate_confirm_seconds: 120, night_off_wrist_minutes: 60, usual_wake_time: '07:30:00', wake_grace_minutes: 60,
  fall_detection_enabled: true, fall_countdown_s: 30, fall_impact_g: 2.5, fall_still_seconds: 20, fall_still_threshold_g: 0.3,
  help_confirm_s: 10, sos_test_every_days: 30,
} as SafetySettings;
const fakeApi = {
  status: vi.fn(async () => ({ person, latest_readings: [], open_alerts: [], last_checkin: null, devices: [] })),
  alerts: vi.fn(async () => []), checkins: vi.fn(async () => ({ checkins: [], answers_included: false })), vitals: vi.fn(async () => []),
  routines: vi.fn(async () => []), medications: vi.fn(async () => []), medicationEvents: vi.fn(async () => []), circle: vi.fn(async () => []),
  settings: vi.fn(async () => settings), consents: vi.fn(async () => ({ consents: [], effective: {}, retention_months: 12 })), memory: vi.fn(async () => ({ memory: [], may_change: true })),
  profile: vi.fn(async () => null), reminders: vi.fn(async () => []), transcripts: vi.fn(async () => []), visits: vi.fn(async () => []),
  permissions: vi.fn(async () => perms), carePlan: vi.fn(async () => null), carePlanHistory: vi.fn(async () => []),
  activity: vi.fn(async () => ({ shared: false, hours: [] })), capabilities: vi.fn(async () => []), accessSummary: vi.fn(async () => null),
  putSettings: vi.fn(async (_id: string, body: SafetySettings) => body),
};
vi.mock('@/components/useApi', () => ({ useApi: () => ({ api: fakeApi, session: { role: 'workspace_admin' }, ready: true }), canManage: () => true }));

import PersonPage from '@/app/people/[id]/page';
import { alertWords } from '@/lib/view';

test('a manager sets the "Do you need help?" window and the Help-button test, and the words say what they do', async () => {
  render(<PersonPage />);
  const confirm = await screen.findByLabelText('help confirm s');
  const tests = screen.getByLabelText('sos test every days');
  expect([(confirm as HTMLInputElement).value, (tests as HTMLInputElement).value]).toEqual(['10', '30']);
  expect(screen.getByTestId('help-confirm-row')).toHaveTextContent('no answer sends help');
  expect(screen.getByTestId('sos-test-row')).toHaveTextContent('a test that is not passed is a notice to the circle');
  fireEvent.change(confirm, { target: { value: '0' } });
  fireEvent.change(tests, { target: { value: '14' } });
  fireEvent.click(screen.getByText('Save settings'));
  await waitFor(() => expect(fakeApi.putSettings).toHaveBeenCalled());
  const saved = fakeApi.putSettings.mock.calls[0][1] as SafetySettings;
  expect([saved.help_confirm_s, saved.sos_test_every_days]).toEqual([0, 14]);
});

test('a failed Help-button test and a cancelled press are named in words', () => {
  const a = (kind: string) => ({ kind } as Alert);
  expect(alertWords(a('sos_test_failed'))).toBe('Help-button test not passed: check the watch and its Help button');
  expect(alertWords(a('help_cancelled'))).toBe("Help pressed, then cancelled on the watch (\"No, I'm fine\")");
});
