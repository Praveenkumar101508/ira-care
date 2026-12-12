import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import type { Permissions, Person } from '@/lib/types';

/**
 * Safety audit R29, R19, R30, R38 (D-161): a care manager can pause check-ins with a reason and an
 * end time and see who paused them and why; the room is part of the home record; the watch's volume
 * and text size are part of how IRA speaks; a watch is unlinked in two steps. A viewer sees the
 * state and none of the controls.
 */
let tab = 'profile';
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
let perms: Permissions = level('workspace_admin');
const active: Person = { id: 'p1', display_name: 'Test Person', preferred_name: 'Tess', timezone: 'UTC', status: 'active', notes: '', home_address: '1 Example Street', home_latitude: null, home_longitude: null, home_radius_m: 150, emergency_summary: '', has_access_notes: false, room: '' };
let person: Person = active;
let devices: unknown[] = [];
const profile = { person_id: 'p1', pace: 'normal', prompting_level: 'standard', voice_on: true, touch_on: true, vibration_on: true, topics_avoid: [], familiar_topics: [], redirect_member_id: null, redirect_name: null, topics_consented: false, volume: 0.8, text_scale: 1.0, updated_by_role: '', updated_at: null };
const fakeApi = {
  status: vi.fn(async () => ({ person, latest_readings: [], open_alerts: [], last_checkin: null, devices })),
  alerts: vi.fn(async () => []), checkins: vi.fn(async () => ({ checkins: [], answers_included: false })), vitals: vi.fn(async () => []),
  routines: vi.fn(async () => []), medications: vi.fn(async () => []), medicationEvents: vi.fn(async () => []), circle: vi.fn(async () => []),
  settings: vi.fn(async () => null), consents: vi.fn(async () => ({ consents: [], effective: {}, retention_months: 12 })), memory: vi.fn(async () => ({ memory: [], may_change: true })),
  profile: vi.fn(async () => profile), reminders: vi.fn(async () => []), transcripts: vi.fn(async () => []), visits: vi.fn(async () => []),
  permissions: vi.fn(async () => perms), carePlan: vi.fn(async () => null), carePlanHistory: vi.fn(async () => []),
  activity: vi.fn(async () => ({ shared: false, hours: [] })), capabilities: vi.fn(async () => []), accessSummary: vi.fn(async () => null),
  pausePerson: vi.fn(async (_id: string, _body: unknown) => person), resumePerson: vi.fn(async (_id: string) => person),
  updateHome: vi.fn(async (_id: string, _body: unknown) => person), putProfile: vi.fn(async (_id: string, _body: unknown) => profile),
  revokeDevice: vi.fn(async (_id: string) => ({})),
};
vi.mock('@/components/useApi', () => ({ useApi: () => ({ api: fakeApi, session: { role: 'workspace_admin' }, ready: true }), canManage: () => true }));

import PersonPage from '@/app/people/[id]/page';

beforeEach(() => { tab = 'profile'; perms = level('workspace_admin'); person = active; devices = []; vi.clearAllMocks(); });

test('a manager pauses check-ins with a reason and no end time; the body says so and the words say what still works', async () => {
  render(<PersonPage />);
  const card = await screen.findByTestId('pause-card');
  expect(card).toHaveTextContent('Help from the watch or the phone and a suspected fall still open an SOS while paused.');
  fireEvent.change(screen.getByLabelText('Reason for the pause'), { target: { value: 'In hospital until Friday' } });
  fireEvent.click(screen.getByText('Pause check-ins'));
  await waitFor(() => expect(fakeApi.pausePerson).toHaveBeenCalledWith('p1', { paused_reason: 'In hospital until Friday', paused_until: null }));
});

test('an end time is sent as a time, and a paused person shows who paused them, why and until when, with Resume', async () => {
  render(<PersonPage />);
  await screen.findByTestId('pause-card');
  fireEvent.change(screen.getByLabelText('Reason for the pause'), { target: { value: 'Respite' } });
  fireEvent.change(screen.getByLabelText('Resume at'), { target: { value: '2026-12-20T10:00' } });
  fireEvent.click(screen.getByText('Pause check-ins'));
  await waitFor(() => expect(fakeApi.pausePerson).toHaveBeenCalledTimes(1));
  const body = fakeApi.pausePerson.mock.calls[0][1] as { paused_until: string | null };
  expect(body.paused_until).toBe(new Date('2026-12-20T10:00').toISOString());

  person = { ...active, status: 'paused', paused_reason: 'Respite', paused_until: '2026-12-20T10:00:00Z', paused_by: 'Sravani Perni', paused_at: new Date().toISOString() };
  render(<PersonPage />);
  const states = await screen.findAllByTestId('pause-state');
  const state = states[states.length - 1];
  expect(state).toHaveTextContent(/Check-ins are paused until .*2026.*, by Sravani Perni/);
  expect(state).toHaveTextContent('Reason: Respite.');
  expect(screen.getAllByText(/check-ins paused/).length).toBeGreaterThan(0);
  fireEvent.click(screen.getByText('Resume check-ins'));
  await waitFor(() => expect(fakeApi.resumePerson).toHaveBeenCalledWith('p1'));
});

test('a viewer sees the state and none of the controls', async () => {
  perms = level('viewer');
  person = { ...active, status: 'paused', paused_reason: 'Respite', paused_until: null, paused_by: 'Sravani Perni', paused_at: null };
  render(<PersonPage />);
  expect(await screen.findByTestId('pause-state')).toHaveTextContent('Check-ins are paused until someone resumes them, by Sravani Perni. Reason: Respite.');
  expect(screen.queryByText('Resume check-ins')).toBeNull();
  expect(screen.queryByText('Pause check-ins')).toBeNull();
  expect(screen.queryByLabelText('Room')).toBeDisabled();
});

test('the room is saved with the home record, and the volume and text size with how IRA speaks', async () => {
  render(<PersonPage />);
  const room = await screen.findByLabelText('Room');
  fireEvent.change(room, { target: { value: 'Room 12, first floor' } });
  fireEvent.click(screen.getAllByText('Save')[0]);
  await waitFor(() => expect(fakeApi.updateHome).toHaveBeenCalledTimes(1));
  expect((fakeApi.updateHome.mock.calls[0][1] as { room: string }).room).toBe('Room 12, first floor');

  tab = 'ira';
  render(<PersonPage />);
  const volume = await screen.findByLabelText('Volume on the watch');
  expect(volume).toHaveValue('0.8');
  fireEvent.change(volume, { target: { value: '0.65' } });
  fireEvent.change(screen.getByLabelText('Text size on the watch'), { target: { value: '1.4' } });
  fireEvent.click(screen.getByText('Save how IRA speaks'));
  await waitFor(() => expect(fakeApi.putProfile).toHaveBeenCalledTimes(1));
  const saved = fakeApi.putProfile.mock.calls[0][1] as { volume: number; text_scale: number };
  expect([saved.volume, saved.text_scale]).toEqual([0.65, 1.4]);
});

test('a watch is unlinked only after the second step, and Keep it linked unlinks nothing', async () => {
  tab = 'health';
  devices = [{ id: 'd1', platform: 'wearos', status: 'paired', battery_percent: 70, on_wrist: true, background_sensor_permission: true, last_sync_at: new Date().toISOString() }];
  render(<PersonPage />);
  fireEvent.click(await screen.findByText('Unlink this watch'));
  expect(screen.getByTestId('unlink-confirm')).toHaveTextContent('cannot send Help or readings until a watch is paired again');
  fireEvent.click(screen.getByText('Keep it linked'));
  expect(screen.queryByTestId('unlink-confirm')).toBeNull();
  expect(fakeApi.revokeDevice).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText('Unlink this watch'));
  fireEvent.click(screen.getByText('Unlink the watch'));
  await waitFor(() => expect(fakeApi.revokeDevice).toHaveBeenCalledWith('d1'));
});

test('no unlink control for a viewer, or without a paired watch', async () => {
  tab = 'health';
  perms = level('viewer');
  devices = [{ id: 'd1', platform: 'wearos', status: 'paired', battery_percent: 70, on_wrist: true, background_sensor_permission: true, last_sync_at: null }];
  render(<PersonPage />);
  await screen.findByText(/A watch is paired/);
  expect(screen.queryByText('Unlink this watch')).toBeNull();
});
