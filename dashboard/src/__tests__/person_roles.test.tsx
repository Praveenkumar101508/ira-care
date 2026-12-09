import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import type { Permissions } from '@/lib/types';
import { ApiError } from '@/lib/api';
let quiet = false;

let tab = 'plan';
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
  settings: vi.fn(async () => null), consents: vi.fn(async () => ({ consents: [] })), memory: vi.fn(async () => ({ memory: memoryRows, may_change: mayChange })),
  profile: vi.fn(async () => null), reminders: vi.fn(async () => []), transcripts: vi.fn(async () => []),
  visits: vi.fn(async () => [{ id: 'v1', person_id: 'p1', status: 'planned', planned_start: soon, planned_end: soon, carer_name: 'Sravani', purpose: '', outcome: '', handover: '', notes: '', tasks: [] }]),
  permissions: vi.fn(async () => { if (perms === 'fail') throw new Error('503'); return perms; }),
  askNow: vi.fn(async () => { if (quiet) throw new ApiError(409, 'It is quiet hours (22:00 to 07:00); IRA will not ask until they end.'); return { id: 'c1' }; }),
  carePlan: vi.fn(async () => ({ id: 'c', person_id: 'p1', version: 1, goals: 'Stay at home', support: '', routine: [], risks: '', emergency: '', review_on: null, reason: 'First', author_user_id: null, author_name: 'M', created_at: '2026-11-25T10:00:00Z' })),
  carePlanHistory: vi.fn(async () => []),
};
vi.mock('@/components/useApi', () => ({ useApi: () => ({ api: fakeApi, session: { role: 'workspace_admin' }, ready: true }), canManage: () => true }));

import PersonPage from '@/app/people/[id]/page';

test.each([
  ['viewer', false], ['member', false], ['workspace_admin', true],
])('the care plan tab: a %s may change the plan: %s', async (role, edits) => {
  tab = 'plan'; perms = level(role);
  render(<PersonPage />);
  expect(await screen.findByTestId('plan-v1')).toHaveTextContent('Stay at home');
  expect(await screen.findByTestId('staff-role')).toHaveTextContent(`You are signed in as ${level(role).label}.`);
  expect(!!screen.queryByText('Change the plan')).toBe(edits);
});

test('a viewer is not offered visit actions; a carer is', async () => {
  tab = 'care'; perms = level('viewer');
  const { unmount } = render(<PersonPage />);
  await screen.findAllByText(/Sravani/);
  expect(screen.queryByText('Carer has arrived')).toBeNull();
  unmount();
  perms = level('member');
  render(<PersonPage />);
  expect(await screen.findByText('Carer has arrived')).toBeInTheDocument();
});

test('without an answer about permissions nothing that changes the record is offered, whatever the stored session says', async () => {
  tab = 'plan'; perms = 'fail';
  render(<PersonPage />);
  await screen.findByTestId('plan-v1');
  expect(screen.queryByText('Change the plan')).toBeNull();
  expect(screen.queryByRole('link', { name: 'Access' })).toBeNull();
});

test.each([
  ['may', true], ['may not', false],
])('the IRA tab offers Change and Clear this day only to an account the server says %s change what IRA remembers', async (_words, allowed) => {
  tab = 'ira'; perms = level('member'); mayChange = allowed;
  memoryRows = [{ day: '2026-12-08', summary: 'A quiet morning in the garden.', exchanges: 2, updated_at: '2026-12-08T10:00:00Z' }];
  const { unmount } = render(<PersonPage />);
  await screen.findByText('A quiet morning in the garden.');
  expect(!!screen.queryByText('Clear this day')).toBe(allowed);
  expect(!!screen.queryByText('Change')).toBe(allowed);
  expect(screen.getByTestId('memory-rights')).toHaveTextContent(allowed ? 'The person or their representative can change or clear any day.' : 'Only the person or their representative can change or clear a day; this account reads.');
  unmount(); memoryRows = []; mayChange = true;
});

test('transcripts are asked for on the IRA tab only, where they are shown', async () => {
  fakeApi.transcripts.mockClear();
  tab = 'overview'; perms = level('member');
  fakeApi.memory.mockClear();
  const { unmount } = render(<PersonPage />);
  await screen.findAllByText(/Praveen/);
  await waitFor(() => expect(fakeApi.memory).toHaveBeenCalled());   // the overview has loaded its sections
  expect(fakeApi.transcripts).not.toHaveBeenCalled();
  unmount();
  tab = 'ira';
  render(<PersonPage />);
  await screen.findByTestId('memory-rights');
  await waitFor(() => expect(fakeApi.transcripts).toHaveBeenCalled());
});

/** The owner's list, 8 December 2026: "no Check in now button for carers". The server has always had the
 *  route (POST /people/{id}/checkins/ask-now, for anyone who may act); the dashboard never offered it. */
test('a carer and a manager can ask IRA to check in now; a viewer is not offered it', async () => {
  tab = 'overview'; perms = level('viewer'); quiet = false;
  const { unmount } = render(<PersonPage />);
  await screen.findByTestId('overview-tab');
  expect(screen.queryByTestId('check-in-now')).toBeNull();
  unmount();
  perms = level('member');
  render(<PersonPage />);
  const button = await screen.findByTestId('check-in-now');
  expect(button).toHaveTextContent('Check in now');
  fireEvent.click(button);
  expect(await screen.findByTestId('check-in-now-result')).toHaveTextContent('IRA is asking now.');
  expect(fakeApi.askNow).toHaveBeenCalledWith('p1');
});

test('inside quiet hours the refusal is shown in the server\'s words, not as a status number', async () => {
  tab = 'overview'; perms = level('workspace_admin'); quiet = true;
  render(<PersonPage />);
  fireEvent.click(await screen.findByTestId('check-in-now'));
  expect(await screen.findByTestId('check-in-now-result')).toHaveTextContent('It is quiet hours (22:00 to 07:00); IRA will not ask until they end.');
});
