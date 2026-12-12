import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import type { Permissions } from '@/lib/types';
import { ApiError } from '@/lib/api';
let quiet = false;

let tab = 'care';
let settingsNow: unknown = null;
vi.mock('next/navigation', () => ({ useParams: () => ({ id: 'p1' }), useSearchParams: () => new URLSearchParams(`tab=${tab}`) }));
vi.mock('next/link', () => ({ default: ({ children, href }: { children: unknown; href: string }) => <a href={href}>{children as never}</a> }));

const level = (role: string): Permissions => {
  const act = role !== 'viewer'; const manage = role === 'workspace_admin';
  return {
    role, label: { workspace_admin: 'Care manager', member: 'Carer', viewer: 'Viewer' }[role] ?? 'No access', who: 'Who text.',
    sees_everyone: manage, can_read: true, can_act: act, can_manage: manage,
    actions: { view_care_plan: true, edit_care_plan: manage, record_visits: act, acknowledge_alerts: act },
  };
};
let perms: Permissions | 'fail' = level('viewer');
let memoryRows: { day: string; summary: string; exchanges: number; updated_at: string }[] = [];
let mayChange = true;
const soon = new Date(Date.now() + 3600_000).toISOString();
const fakeApi = {
  status: vi.fn(async () => ({ person: { id: 'p1', display_name: 'Praveen', preferred_name: 'Praveen', timezone: 'UTC', status: 'active', notes: '', home_address: '', home_latitude: null, home_longitude: null, home_radius_m: 150, emergency_summary: '', has_access_notes: false },
    latest_readings: [], open_alerts: [], last_checkin: null, devices: [] })),
  alerts: vi.fn(async () => []), checkins: vi.fn(async () => ({ checkins: [], answers_included: false })), vitals: vi.fn(async () => []),
  routines: vi.fn(async () => []), medications: vi.fn(async () => []), medicationEvents: vi.fn(async () => []), circle: vi.fn(async () => []),
  settings: vi.fn(async () => settingsNow), consents: vi.fn(async () => ({ consents: [] })), memory: vi.fn(async () => ({ memory: memoryRows, may_change: mayChange })),
  profile: vi.fn(async () => null), reminders: vi.fn(async () => []), transcripts: vi.fn(async () => []),
  visits: vi.fn(async () => [{ id: 'v1', person_id: 'p1', status: 'planned', planned_start: soon, planned_end: soon, carer_name: 'Sravani', purpose: '', outcome: '', handover: '', notes: '', tasks: [] }]),
  permissions: vi.fn(async () => { if (perms === 'fail') throw new Error('503'); return perms; }),
  askNow: vi.fn(async () => { if (quiet) throw new ApiError(409, 'It is quiet hours (22:00 to 07:00); IRA will not ask until they end.'); return { id: 'c1' }; }),
  carePlan: vi.fn(async () => ({ id: 'c', person_id: 'p1', version: 1, goals: 'Stay at home', support: '', routine: [], risks: '', emergency: '', review_on: null, reason: 'First', author_user_id: null, author_name: 'M', created_at: '2026-11-25T10:00:00Z' })),
  carePlanHistory: vi.fn(async () => []),
  activity: vi.fn(async () => ({ shared: false, hours: [] })), capabilities: vi.fn(async () => []),
};
vi.mock('@/components/useApi', () => ({ useApi: () => ({ api: fakeApi, session: { role: 'workspace_admin' }, ready: true }), canManage: () => true }));

import PersonPage from '@/app/people/[id]/page';
import { HEART_RATE_LOCKED_WORDS, heartRateRuleLocked } from '@/lib/heartRateRule';

const base = {
  quiet_start: '22:00:00', quiet_end: '07:00:00', checkin_min_minutes: 15, checkin_max_minutes: 20, repeat_after_s: 60,
  sensor_check_after_s: 120, no_movement_window_s: 1800, movement_floor_steps: 20, off_wrist_alert_minutes: 30,
  battery_alert_percent: 15, sync_alert_minutes: 30, missed_checkins_before_escalation: 2, ack_wait_minutes: 5,
  ask_first_wait_s: 60, heart_rate_confirm_readings: 2, heart_rate_confirm_seconds: 120, night_off_wrist_minutes: 60,
  usual_wake_time: '07:00:00', wake_grace_minutes: 60, fall_detection_enabled: true, fall_countdown_s: 30, fall_impact_g: 2.5,
  fall_still_seconds: 5, fall_still_threshold_g: 0.2,
};

test('the helper reads only the server word "locked"; an older server reads as unlocked', () => {
  expect(heartRateRuleLocked({ heart_rate_rule: 'locked' })).toBe(true);
  expect(heartRateRuleLocked({})).toBe(false);
  expect(heartRateRuleLocked(null)).toBe(false);
});

test('the switched-off words fit every deployment, not only a trial build, and promise no checking (D-163)', () => {
  expect(HEART_RATE_LOCKED_WORDS).toMatch(/switched off until a recorded decision/);
  expect(HEART_RATE_LOCKED_WORDS).not.toMatch(/trial|pilot/i);
  expect(HEART_RATE_LOCKED_WORDS).toMatch(/nothing is checked against one/);
  expect(HEART_RATE_LOCKED_WORDS).not.toMatch(/\d/);
});

test('a locked server: no range fields, no range numbers, and the words say it is switched off (D-149)', async () => {
  perms = level('workspace_admin');
  settingsNow = { ...base, heart_rate_min: null, heart_rate_max: null, heart_rate_rule: 'locked' };
  render(<PersonPage />);
  expect(await screen.findByTestId('settings-range-locked')).toHaveTextContent(HEART_RATE_LOCKED_WORDS);
  expect(screen.queryByLabelText('heart rate min')).toBeNull();
  expect(screen.queryByLabelText('heart rate max')).toBeNull();
  expect(screen.queryByLabelText('heart rate confirm readings')).toBeNull();
  expect(screen.queryByText(/Range set for this person/)).toBeNull();
  expect(screen.queryByText(/not set to not set|Heart rate not set/)).toBeNull();
  // The other safety settings are still there to change.
  expect(screen.getByLabelText('ack wait minutes')).toBeInTheDocument();
});

test('the health tab shows no range card, only the switched-off words, while locked', async () => {
  tab = 'health'; perms = level('workspace_admin');
  settingsNow = { ...base, heart_rate_min: null, heart_rate_max: null, heart_rate_rule: 'locked' };
  render(<PersonPage />);
  expect(await screen.findByTestId('heart-rate-locked')).toHaveTextContent(HEART_RATE_LOCKED_WORDS);
  expect(screen.queryByText(/Range set for this person/)).toBeNull();
  tab = 'care';
});

test('an unlocked server shows the range fields exactly as before', async () => {
  perms = level('workspace_admin');
  settingsNow = { ...base, heart_rate_min: 45, heart_rate_max: 130 };
  render(<PersonPage />);
  expect(await screen.findByLabelText('heart rate min')).toHaveValue(45);
  expect(screen.getByLabelText('heart rate max')).toHaveValue(130);
  expect(screen.queryByTestId('settings-range-locked')).toBeNull();
  expect(screen.queryByTestId('heart-rate-locked')).toBeNull();
});
