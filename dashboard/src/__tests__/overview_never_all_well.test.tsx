import { render, screen } from '@testing-library/react';
import { vi } from 'vitest';
import { cardStatus } from '@/lib/view';

vi.mock('next/link', () => ({ default: ({ children, href }: { children: unknown; href: string }) => <a href={href}>{children as never}</a> }));

const person = (id: string, name: string) => ({ id, display_name: name, preferred_name: name, timezone: 'Europe/London' });
const ov = (attention: unknown[] = [], stale: unknown[] = []) => ({ now: new Date().toISOString(), people: 2, attention, visits: [], alerts: [], stale_watches: stale });
const healthy = { monitoring_paused: false, stale_after_s: 300, checked_at: '', jobs: {}, delivery: { queued_overdue: 0, failed_recent: 0, delivery_problem: false } };

let fakeApi: Record<string, unknown>;
vi.mock('@/components/useApi', () => ({ useApi: () => ({ api: fakeApi, session: { role: 'workspace_admin' }, ready: true }), canManage: () => false }));
import OverviewPage from '@/app/page';

function api(over: Record<string, unknown>) {
  fakeApi = { people: async () => [person('p1', 'Ann'), person('p2', 'Bob')], alerts: async () => [], overview: async () => ov(), opsStatus: async () => healthy, ...over };
}

/** Found in the usability audit, 11 December 2026: a card said "All well" whenever no alert was open, even when the
 *  watch had not synced for hours, the monitor was paused, or alert messages were not getting out. */
test('with nothing wrong and the system healthy, a card says All well', async () => {
  api({});
  render(<OverviewPage />);
  expect(await screen.findByTestId('card-status-p1')).toHaveTextContent('All well');
});

test('a person with a stale watch is never All well', async () => {
  api({ overview: async () => ov([], [{ device_id: 'd', person_id: 'p1', person_name: 'Ann', reasons: ['last synced 3 hours ago'], last_sync_at: null, battery_percent: 40 }]) });
  render(<OverviewPage />);
  const a = await screen.findByTestId('card-status-p1');
  expect(a).toHaveTextContent('Needs a look');
  expect(a.parentElement).toHaveTextContent('last synced 3 hours ago');
  expect(screen.getByTestId('card-status-p2')).toHaveTextContent('All well');
});

test('a person the overview says needs attention is never All well', async () => {
  api({ overview: async () => ov([{ person_id: 'p2', person_name: 'Bob', reasons: ['no check-in answered since the usual wake time'] }]) });
  render(<OverviewPage />);
  expect(await screen.findByTestId('card-status-p2')).toHaveTextContent('Needs a look');
});

test.each([
  ['monitoring is paused', { ...healthy, monitoring_paused: true }],
  ['alert messages are not getting out', { ...healthy, delivery: { queued_overdue: 2, failed_recent: 0, delivery_problem: true } }],
])('when %s, no card says All well', async (words, status) => {
  api({ opsStatus: async () => status });
  render(<OverviewPage />);
  const a = await screen.findByTestId('card-status-p1');
  expect(a).toHaveTextContent('Cannot confirm');
  expect(a.parentElement).toHaveTextContent(words);
  expect(screen.getByTestId('card-status-p2')).not.toHaveTextContent('All well');
});

test('a health check that fails withholds All well instead of assuming it', async () => {
  api({ opsStatus: async () => { throw new Error('down'); } });
  render(<OverviewPage />);
  const a = await screen.findByTestId('card-status-p1');
  expect(a).toHaveTextContent('Cannot confirm');
  expect(a.parentElement).toHaveTextContent('could not be checked');
});

test('cardStatus: an overview that never loaded, or a page that could not refresh, cannot confirm', () => {
  expect(cardStatus('p', null, {}).pill).toBe('grey');
  expect(cardStatus('p', ov() as never, { dataStale: true }).pill).toBe('grey');
  expect(cardStatus('p', ov() as never, {}).pill).toBe('ok');
});
