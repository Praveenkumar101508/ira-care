import { render, screen } from '@testing-library/react';
import { vi } from 'vitest';

vi.mock('next/link', () => ({ default: ({ children, href }: { children: unknown; href: string }) => <a href={href}>{children as never}</a> }));

const opened = new Date(Date.now() - 600_000).toISOString();
const alert = (id: string, person_id: string, sample: boolean) => ({
  id, person_id, person_name: person_id === 'p1' ? 'Praveen' : 'Uday', kind: 'help_requested', severity: 'sos', status: 'open', opened_at: opened,
  current_tier: 1, acknowledged_at: null, follow_up_due_at: null, follow_up_asked_at: null, re_escalations: 0, responder: null,
  awaiting_response: true, follow_up_overdue: false, arrived: false, sample,
});
const fakeApi = {
  people: vi.fn(async () => []),
  alerts: vi.fn(async () => []),
  overview: vi.fn(async () => ({
    now: new Date().toISOString(), people: 2, attention: [], visits: [], stale_watches: [],
    alerts: [alert('real', 'p1', false), alert('s1', 'p2', true), alert('s2', 'p2', true)],
  })),
};
vi.mock('@/components/useApi', () => ({ useApi: () => ({ api: fakeApi, session: { role: 'workspace_admin' }, ready: true }), canManage: () => true }));

import OverviewPage from '@/app/page';

/** The owner's list, 8 December 2026: the overview showed many sample SOS alerts escalating at once. The seed's
 *  sample watch never answers, so its person's alerts are real rows; the server marks them sample and the
 *  overview keeps them out of the list that says "nobody has responded". */
test('sample alerts are counted in one calm line and kept out of the alerts awaiting a response', async () => {
  render(<OverviewPage />);
  await screen.findByTestId('overview');
  const awaiting = screen.getByText('Alerts awaiting a response').parentElement!;
  expect(awaiting.querySelectorAll('li')).toHaveLength(1);
  expect(awaiting).toHaveTextContent('Praveen');
  expect(awaiting).not.toHaveTextContent('Uday');
  expect(screen.getByTestId('sample-alerts')).toHaveTextContent('2 sample alerts from the seeded sample watch, not shown above: seeded data, nobody is in danger.');
});
