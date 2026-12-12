import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import type { Permissions, Transcript } from '@/lib/types';
import { reviewWords } from '@/lib/words';

/** Why IRA said what it said, on the IRA tab (care_transcripts review fields, 133, D-160; safety audit R4). */

vi.mock('next/navigation', () => ({ useParams: () => ({ id: 'p1' }), useSearchParams: () => new URLSearchParams('tab=ira') }));
vi.mock('next/link', () => ({ default: ({ children, href }: { children: unknown; href: string }) => <a href={href}>{children as never}</a> }));

const perms: Permissions = {
  role: 'workspace_admin', label: 'Care manager', who: 'Who text.', sees_everyone: true, can_read: true, can_act: true, can_manage: true,
  actions: { view_care_plan: true, edit_care_plan: true, record_visits: true, acknowledge_alerts: true },
};
const at = '2026-12-12T10:00:00Z';
let rows: Transcript[] = [];
const fakeApi = {
  status: vi.fn(async () => ({ person: { id: 'p1', display_name: 'Praveen', preferred_name: 'Praveen', timezone: 'UTC', status: 'active', notes: '', home_address: '', home_latitude: null, home_longitude: null, home_radius_m: 150, emergency_summary: '', has_access_notes: false },
    latest_readings: [], open_alerts: [], last_checkin: null, devices: [] })),
  opsStatus: vi.fn(async () => ({ monitoring_paused: false, delivery: { delivery_problem: false } })),
  alerts: vi.fn(async () => []), checkins: vi.fn(async () => ({ checkins: [], answers_included: false })), vitals: vi.fn(async () => []),
  routines: vi.fn(async () => []), medications: vi.fn(async () => []), medicationEvents: vi.fn(async () => []), circle: vi.fn(async () => []),
  settings: vi.fn(async () => null), consents: vi.fn(async () => ({ consents: [] })), memory: vi.fn(async () => ({ memory: [], may_change: true })),
  profile: vi.fn(async () => null), reminders: vi.fn(async () => []), transcripts: vi.fn(async () => rows), visits: vi.fn(async () => []),
  permissions: vi.fn(async () => perms), carePlan: vi.fn(async () => null), carePlanHistory: vi.fn(async () => []),
};
vi.mock('@/components/useApi', () => ({ useApi: () => ({ api: fakeApi, session: { role: 'workspace_admin' }, ready: true }), canManage: () => true }));

import PersonPage from '@/app/people/[id]/page';

const row = (id: string, speaker: 'person' | 'companion', text: string, extra: Partial<Transcript> = {}): Transcript =>
  ({ id, checkin_id: null, speaker, text, created_at: at, source: speaker === 'companion' ? 'fake' : null, guard_reason: null, judge: null, refused_promise: null, unclear: null, needs_review: false, ...extra });

test('the review words say plainly why a reply is worth a second look, and nothing for an ordinary one', () => {
  expect(reviewWords(row('a', 'companion', 'x'))).toBe('');
  expect(reviewWords(row('a', 'person', 'x', { guard_reason: 'gives advice' }))).toBe('');
  expect(reviewWords(row('a', 'companion', 'x', { guard_reason: 'claims to be a person' }))).toBe('A reply was stopped: claims to be a person');
  expect(reviewWords(row('a', 'companion', 'x', { refused_promise: 'help' }))).toBe('A promise of help was not spoken');
  expect(reviewWords(row('a', 'companion', 'x', { judge: 'answered:urgent' }))).toBe('The emergency reading was urgent');
  expect(reviewWords(row('a', 'companion', 'x', { unclear: 'distress fragment' }))).toBe('Unclear speech (distress fragment): IRA asked the safety question');
  expect(reviewWords(row('a', 'companion', 'x', { unclear: 'nothing heard' }))).toBe('Nothing was heard: IRA asked again');
  expect(reviewWords(row('a', 'companion', 'x', { guard_reason: 'gives advice', refused_promise: 'secrecy' })))
    .toBe('A reply was stopped: gives advice. A promise of secrecy was not spoken');
});

test('the IRA tab shows every row, says why a reply needs a look, and can show the replies to review alone', async () => {
  rows = [
    row('1', 'person', 'I had a lovely walk'),
    row('2', 'companion', 'That sounds lovely, Praveen.'),
    row('3', 'person', 'tell me about the garden'),
    row('4', 'companion', "I'm here with you, Praveen. Shall I let Sravani know you'd like a word?", { source: 'template', guard_reason: 'claims to be a person', needs_review: true }),
    row('5', 'person', "I've fal"),
    row('6', 'companion', "I didn't quite catch that, Praveen. Are you all right? Tap I'm OK, or Help.", { source: 'rules', unclear: 'distress fragment', needs_review: true }),
  ];
  render(<PersonPage />);
  await waitFor(() => expect(fakeApi.transcripts).toHaveBeenCalled());
  await screen.findByText('A reply was stopped: claims to be a person');
  expect(screen.getAllByTestId('transcript')).toHaveLength(4);
  expect(screen.getAllByTestId('transcript-review')).toHaveLength(2);
  expect(screen.getByText('Unclear speech (distress fragment): IRA asked the safety question')).toBeTruthy();
  const box = screen.getByTestId('review-only').querySelector('input') as HTMLInputElement;
  expect(screen.getByTestId('review-only').textContent).toContain('Only replies to review (2)');
  fireEvent.click(box);
  await waitFor(() => expect(screen.queryAllByTestId('transcript')).toHaveLength(0));
  expect(screen.getAllByTestId('transcript-review')).toHaveLength(2);
  expect(screen.queryByText('I had a lovely walk')).toBeNull();
});

test('with nothing to review the filter says so instead of showing an empty table', async () => {
  rows = [row('1', 'person', 'hello'), row('2', 'companion', 'Hello, Praveen.')];
  render(<PersonPage />);
  await waitFor(() => expect(fakeApi.transcripts).toHaveBeenCalled());
  await screen.findByText('Hello, Praveen.');
  fireEvent.click(screen.getByTestId('review-only').querySelector('input') as HTMLInputElement);
  await screen.findByText('Nothing to review: every reply was spoken as composed.');
});
