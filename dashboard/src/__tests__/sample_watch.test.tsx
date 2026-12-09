import { render, screen } from '@testing-library/react';
import { vi } from 'vitest';

vi.mock('next/navigation', () => ({ useParams: () => ({ id: 'p1' }), useSearchParams: () => new URLSearchParams('tab=overview') }));
vi.mock('next/link', () => ({ default: ({ children, href }: { children: unknown; href: string }) => <a href={href}>{children as never}</a> }));

const now = new Date().toISOString();
const person = { id: 'p1', display_name: 'Praveen Kamineti', preferred_name: 'Praveen', timezone: 'UTC', status: 'active', notes: '', home_address: '', home_latitude: null, home_longitude: null, home_radius_m: 150, emergency_summary: '', has_access_notes: false };
// The server lists the real watch first; an older server (or a stale cache) may not, so the sample one comes first here.
const sampleWatch = { id: 'sample', platform: 'wearos', model: 'Sample watch', app_version: 'demo-seed', sample: true, status: 'paired', battery_percent: 82, on_wrist: true, background_sensor_permission: true, last_sync_at: new Date(Date.now() - 3600_000).toISOString() };
const realWatch = { id: 'real', platform: 'wearos', model: 'SM-R870', app_version: '0.9', sample: false, status: 'paired', battery_percent: 61, on_wrist: true, background_sensor_permission: true, last_sync_at: now };
const fakeApi = {
  status: vi.fn(async () => ({ person, latest_readings: [], open_alerts: [], last_checkin: null, devices: [sampleWatch, realWatch] })),
  opsStatus: vi.fn(async () => ({ monitoring_paused: false, delivery: { delivery_problem: false } })),
  alerts: vi.fn(async () => []), checkins: vi.fn(async () => ({ checkins: [], answers_included: false })), vitals: vi.fn(async () => []),
  routines: vi.fn(async () => []), medications: vi.fn(async () => []), medicationEvents: vi.fn(async () => []), circle: vi.fn(async () => []),
  settings: vi.fn(async () => null), consents: vi.fn(async () => ({ consents: [] })), visits: vi.fn(async () => []), memory: vi.fn(async () => ({ memory: [], may_change: true })),
  profile: vi.fn(async () => null), reminders: vi.fn(async () => []), transcripts: vi.fn(async () => []),
  permissions: vi.fn(async () => ({ role: 'viewer', label: 'Viewer', who: '', sees_everyone: false, can_read: true, can_act: false, can_manage: false, actions: {} })),
};
vi.mock('@/components/useApi', () => ({ useApi: () => ({ api: fakeApi, session: { role: 'viewer' }, ready: true }), canManage: () => false }));

import PersonPage from '@/app/people/[id]/page';

/** The owner's list, 8 December 2026: the person page showed the sample watch ("battery 82 %, synced 1 h ago")
 *  as if it were the real one. Each watch is shown on its own, the real one first, the sample one labelled. */
test('the real watch is the headline watch and the sample watch is listed after it, labelled', async () => {
  render(<PersonPage />);
  const card = await screen.findByTestId('watches');
  expect(card).toHaveTextContent('The watches');
  const rows = card.querySelectorAll('[data-testid="real-watch"], [data-testid="sample-watch"]');
  expect(Array.from(rows).map((r) => r.getAttribute('data-testid'))).toEqual(['real-watch', 'sample-watch']);
  expect(screen.getByTestId('sample-watch')).toHaveTextContent('Sample watch');
  expect(screen.getByTestId('sample-watch')).toHaveTextContent('battery 82 %');
  expect(screen.getByTestId('real-watch')).toHaveTextContent('SM-R870');
  // The one-line summary above the tabs is the real watch's, and says there is more than one.
  const summary = screen.getByText(/^Watch:/).parentElement!;
  expect(summary).toHaveTextContent('battery 61 %');
  expect(summary).toHaveTextContent('2 watches paired');
  expect(summary).not.toHaveTextContent('battery 82 %');
});
