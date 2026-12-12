import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { axe } from 'jest-axe';
import { vi } from 'vitest';
import { forgetAdmins, type AdminMe } from '@/lib/deviceAdmin';
import {
  auditLine, bytesWords, healthLine, healthTone, lookupProblems, planLine, rolloutWords, staffLine, teamLine, watchTone, watchTrouble,
  type AuditEntry, type Fleet, type FleetWatch, type Health, type Organisations, type Updates, releaseHealthWords } from '@/lib/operator';
import { saveSession } from '@/lib/session';

vi.mock('next/link', () => ({ default: ({ children, href, ...rest }: { children: unknown; href: string }) => <a href={href} {...rest}>{children as never}</a> }));
vi.mock('next/navigation', () => ({ usePathname: () => '/admin' }));

import OperatorOverviewPage from '@/app/admin/page';
import OrganisationsPage from '@/app/admin/organisations/page';
import FleetPage from '@/app/admin/fleet/page';
import HealthPage from '@/app/admin/health/page';
import UpdatesPage from '@/app/admin/updates/page';
import SupportPage from '@/app/admin/support/page';
import AuditPage from '@/app/admin/audit/page';
import { TopBar } from '@/components/TopBar';

/**
 * The operator console (docs/design/ADMIN_CONSOLE.md, D-137) against a stand-in server: the real pages,
 * the real signed-in client and the real stored session; only `fetch` is replaced. The server's answers
 * carry numbers and organisation names only, as the real one does.
 */
const BASE = 'http://care.invalid';
const WS = '22222222-2222-4222-8222-222222222222';
const ME_OPERATOR: AdminMe = { deployment_admin: true, auth_age_seconds: 20, step_up_required: false, max_age_seconds: 300, mfa_enrolled: false };
const ME_NOT: AdminMe = { deployment_admin: false, auth_age_seconds: null, step_up_required: false, max_age_seconds: 300, mfa_enrolled: false };

type Answer = { status: number; body?: unknown };
type Call = { method: string; path: string; auth: string; body: unknown; workspace: string };

function server(route: (method: string, path: string, body: unknown) => Answer | undefined) {
  const calls: Call[] = [];
  const f = (async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET';
    const path = url.replace(BASE, '');
    const headers = (init?.headers as Record<string, string>) ?? {};
    const body = init?.body ? JSON.parse(init.body as string) : undefined;
    calls.push({ method, path, auth: headers.Authorization ?? '', body, workspace: headers['X-Workspace-Id'] ?? '' });
    const out = route(method, path, body) ?? { status: 404, body: { detail: 'Not found.' } };
    return { ok: out.status < 300, status: out.status, json: async () => out.body } as unknown as Response;
  }) as unknown as typeof fetch;
  vi.stubGlobal('fetch', f);
  return calls;
}

const team = (name: string, over: Partial<Organisations['organisations'][0]['workspaces'][0]> = {}) => ({
  workspace_id: `ws-${name}`, name, status: 'active', people: { active: 3, total: 4 },
  watches: { paired: 2, pending: 1, revoked: 0, not_synced: 1, pairing_expired: 0 }, staff: { workspace_admin: 1, member: 2 }, alerts: { open: 1, open_sos: 0 }, ...over,
});
const ORGS: Organisations = {
  organisations: [
    { tenant_id: 't1', name: 'Lowbridge Care', slug: 'lowbridge', edition: 'cloud', status: 'active', created_at: '2026-11-01T00:00:00Z',
      plan: { plan_id: 'pl1', name: 'Care home', status: 'active', period_end: '2027-01-01T00:00:00Z' }, workspaces: [team('Ground floor'), team('First floor', { alerts: { open: 0, open_sos: 0 } })] },
    { tenant_id: 't2', name: 'The Kamineti family', slug: 'kamineti', edition: 'cloud', status: 'active', created_at: '2026-11-20T00:00:00Z', plan: null, workspaces: [team('Home', { staff: { member: 2 } })] },
  ],
  totals: { organisations: 2, care_teams: 3, people_active: 9, watches_paired: 6, open_alerts: 2 }, checked_at: '2026-12-09T10:00:00Z',
};
const watch = (over: Partial<FleetWatch> = {}): FleetWatch => ({
  device_id: 'd1', organisation: 'Lowbridge Care', care_team: 'Ground floor', platform: 'wearos', model: 'Galaxy Watch4', status: 'paired', app_version: '1.4.0',
  paired_at: '2026-11-02T00:00:00Z', last_seen_at: '2026-12-09T09:59:00Z', last_sync_at: '2026-12-09T09:59:00Z', battery_percent: 64, on_wrist: true,
  background_sensor_permission: true, not_synced: false, pairing_expired: false, ...over,
});
const FLEET: Fleet = {
  watches: [watch({ device_id: 'd2', status: 'paired', not_synced: true, last_sync_at: '2026-12-08T09:00:00Z', battery_percent: 9 }), watch(), watch({ device_id: 'd3', status: 'pending', pairing_expired: true, app_version: '', model: '', battery_percent: null, last_sync_at: null, organisation: 'The Kamineti family', care_team: 'Home' })],
  summary: { watches: 3, paired: 2, pending: 1, revoked: 0, not_synced: 1, pairing_expired: 1, low_battery: 1 }, checked_at: '2026-12-09T10:00:00Z',
};
const HEALTH: Health = {
  checked_at: '2026-12-09T10:00:00Z', database: { ok: true, latency_ms: 3 }, redis: { ok: false, error: 'refused' },
  jobs: { care_checkins: { last_run_at: '2026-12-09T09:58:00Z', age_s: 120, stale: false }, care_monitoring: { last_run_at: null, age_s: null, stale: true } },
  monitoring_paused: false, stale_after_s: 300, alerts: { open: 2, open_sos_by_age: { 'under 5 minutes': 0, '5 to 30 minutes': 1, 'over 30 minutes': 0 } },
  delivery: { queued_overdue: 0, failed_recent: 0, delivery_problem: false }, providers: { messages: 'Log only (no texts or calls are sent)', monitoring_centre: 'Not connected' },
  error_rates: { measured: false, why: 'No request counter is kept yet.' },
  model: { name: 'gemma4:e4b', state: 'answering', down: false, consecutive_failures: 0, last_ok_at: '2026-12-09T09:59:30Z', failing_since: null, down_after_minutes: 15, down_after_calls: 3 },
  model_usage: { month: '2026-12', by_organisation: [{ organisation: 'Lowbridge Care', tenant_id: 't1', calls: 412, failed: 3, seconds: 905.2, chars_in: 300000, chars_out: 42000, people: 7 }] },
  care_teams_read: 3, organisations: 2,
};
const UPDATES: Updates = {
  checked_at: '2026-12-09T10:00:00Z', versions_in_use: [{ platform: 'wearos', app_version: '1.4.0', watches: 2 }, { platform: 'wearos', app_version: '', watches: 1 }],
  os_releases: [{ id: 'r1', version: '2.1.0', rollback_index: 3, rollout_percent: 25, withdrawn: false, notes: 'Battery fix', published_at: '2026-12-01T00:00:00Z', payload_size: 52_000_000 }],
  release_health: {
    versions: [{ platform: 'wearos', app_version: '1.5.0', watches: 4, first_seen: '2026-12-09T08:00:00Z', silent: 3, silent_after_update: 3 },
      { platform: 'wearos', app_version: '1.4.0', watches: 2, first_seen: '2026-11-20T08:00:00Z', silent: 0, silent_after_update: 0 }],
    new_version_silent_watches: true, silent_threshold: 2, silent_window_s: 7200, checked_at: '2026-12-09T10:00:00Z',
  },
};
const AUDIT: AuditEntry[] = [
  { id: 'a2', operator_user_id: 'u1', operator_email: 'praveen@example.com', page: 'support', action: 'lookup', reason: 'Family asked why alerts stopped', with_query: true, organisations: 1, detail: {}, at: '2026-12-09T09:59:00Z' },
  { id: 'a1', operator_user_id: 'u1', operator_email: 'praveen@example.com', page: 'fleet', action: 'view', reason: '', with_query: false, organisations: 2, detail: {}, at: '2026-12-09T09:58:00Z' },
];

function consoleServer(me: AdminMe, extra?: (method: string, path: string, body: unknown) => Answer | undefined) {
  return server((method, path, body) => {
    const e = extra?.(method, path, body);
    if (e) return e;
    if (path === '/api/v1/care/deployment-admin/me') return { status: 200, body: me };
    if (!me.deployment_admin && path.startsWith('/api/v1/care/operator/')) return { status: 403, body: { detail: 'This needs a deployment administrator.' } };
    if (path === '/api/v1/care/operator/organisations') return { status: 200, body: ORGS };
    if (path === '/api/v1/care/operator/fleet') return { status: 200, body: FLEET };
    if (path === '/api/v1/care/operator/health') return { status: 200, body: HEALTH };
    if (path === '/api/v1/care/operator/updates') return { status: 200, body: UPDATES };
    if (path === '/api/v1/care/operator/audit') return { status: 200, body: { entries: AUDIT, count: AUDIT.length } };
    if (method === 'POST' && path === '/api/v1/care/operator/support/lookups') {
      const b = body as { query: string; reason: string };
      if (b.reason.length < 10) return { status: 422, body: { detail: 'reason too short' } };
      return { status: 201, body: { matches: ORGS.organisations.filter((o) => o.name.toLowerCase().includes(b.query.toLowerCase())), count: 1, checked_at: '' } };
    }
    return undefined;
  });
}

const signedIn = () => saveSession({ baseUrl: BASE, accessToken: 'tok-1', refreshToken: 'refresh-1', workspaceId: WS, role: 'member', workspaceName: 'Lowbridge Care', username: 'praveen@example.com' });

beforeEach(() => { forgetAdmins(); window.sessionStorage.clear(); });
afterEach(() => { vi.unstubAllGlobals(); });

// ── Pure helpers ────────────────────────────────────────────────────────────────

test('words for a watch, a team, a plan and a release come from the numbers alone', () => {
  expect(watchTrouble(watch())).toBe('');
  expect(watchTrouble(watch({ not_synced: true, battery_percent: 9 }))).toBe('Not synced for a long time; battery low');
  expect(watchTrouble(watch({ battery_percent: 9 }))).toBe('Battery low');
  expect(watchTrouble(watch({ status: 'pending', pairing_expired: true }))).toBe('Pairing code expired, never paired');
  expect(watchTone(watch({ not_synced: true }))).toBe('urgent');
  expect(watchTone(watch({ status: 'revoked' }))).toBe('grey');
  expect(teamLine(team('x'))).toBe('3 people · 2 watches paired · 1 not synced · 1 open alert');
  expect(teamLine({ workspace_id: 'w', name: 'x', status: 'active', error: 'Could not be read.' })).toBe('Could not be read.');
  expect(staffLine({ workspace_admin: 1, member: 2 })).toBe('1 care manager, 2 carers and family');
  expect(staffLine(undefined)).toBe('No staff yet');
  expect(planLine(null)).toBe('No plan recorded');
  expect(planLine({ plan_id: 'p', name: 'Care home', status: 'past_due', period_end: null })).toBe('Care home · Payment overdue');
  expect(rolloutWords(UPDATES.os_releases[0])).toBe('Offered to 25% of watches');
  expect(bytesWords(52_000_000)).toBe('52 MB');
  expect(healthTone(HEALTH)).toBe('urgent');
  expect(healthLine({ ...HEALTH, redis: { ok: true, latency_ms: 1 }, jobs: {}, alerts: { open: 0, open_sos_by_age: {} } })).toBe('All well: the service, the jobs and deliveries are running.');
  expect(auditLine(AUDIT[0])).toBe('looked up one organisation: Family asked why alerts stopped');
  expect(auditLine(AUDIT[1])).toBe('looked at Watch fleet');
  expect(lookupProblems('', '')).toHaveLength(2);
  expect(lookupProblems('Low', 'Family asked why alerts stopped')).toEqual([]);
});

// ── Access ──────────────────────────────────────────────────────────────────────

test('without the operator grant every console page refuses and asks the server for nothing else', async () => {
  signedIn();
  for (const Page of [OperatorOverviewPage, OrganisationsPage, FleetPage, HealthPage, UpdatesPage, SupportPage, AuditPage]) {
    const calls = consoleServer(ME_NOT);
    const { unmount } = render(<Page />);
    await screen.findByTestId('not-admin');
    expect(screen.queryByText(/Lowbridge/)).toBeNull();
    expect(calls.filter((c) => c.path.startsWith('/api/v1/care/operator/'))).toEqual([]);
    unmount();
    vi.unstubAllGlobals();
  }
});

test('the top bar offers Operator only to an administrator, next to Deployment', async () => {
  signedIn();
  consoleServer(ME_OPERATOR);
  render(<TopBar />);
  expect(await screen.findByTestId('nav-operator')).toHaveAttribute('href', '/admin');
  expect(screen.getByTestId('nav-deployment')).toHaveAttribute('href', '/admin/devices');
});

// ── Pages ───────────────────────────────────────────────────────────────────────

test('the overview shows the health line, the totals and a way to every page; operator calls carry no workspace', async () => {
  signedIn();
  const calls = consoleServer(ME_OPERATOR);
  const { container } = render(<OperatorOverviewPage />);
  expect(await screen.findByTestId('health-line')).toHaveTextContent('The message store is not answering.');
  expect(within(screen.getByTestId('totals')).getByText('Organisations').nextSibling).toHaveTextContent('2');
  for (const p of ['organisations', 'fleet', 'health', 'updates', 'support', 'audit']) expect(screen.getByTestId(`go-${p}`)).toHaveAttribute('href', `/admin/${p}`);
  for (const c of calls.filter((c) => c.path.startsWith('/api/v1/care/operator/'))) expect(c.workspace).toBe('');
  expect(await axe(container)).toHaveNoViolations();
});

test('organisations are listed as numbers with their plan and care teams, and never a person', async () => {
  signedIn();
  consoleServer(ME_OPERATOR);
  const { container } = render(<OrganisationsPage />);
  const cards = await screen.findAllByTestId('organisation');
  expect(cards).toHaveLength(2);
  expect(cards[0]).toHaveTextContent('Lowbridge Care');
  expect(cards[0]).toHaveTextContent('Care home · Active');
  expect(cards[0]).toHaveTextContent('3 people · 2 watches paired · 1 not synced · 1 open alert');
  expect(cards[1]).toHaveTextContent('No plan recorded');
  expect(screen.getByTestId('org-count')).toHaveTextContent('2 organisations, 3 care teams.');
  expect(container.textContent).not.toMatch(/Ada|Hartley/);
  expect(await axe(container)).toHaveNoViolations();
});

test('the fleet puts watches in trouble first and names the care team, never the wearer', async () => {
  signedIn();
  consoleServer(ME_OPERATOR);
  const { container } = render(<FleetPage />);
  const rows = within(await screen.findByTestId('fleet')).getAllByRole('row').slice(1);
  expect(rows).toHaveLength(3);
  expect(rows[0]).toHaveTextContent('Not synced for a long time; battery low');
  expect(rows[2]).toHaveTextContent('Pairing code expired, never paired');
  expect(rows[2]).toHaveTextContent('Unknown model');
  expect(screen.getByTestId('fleet-summary')).toHaveTextContent('Battery low');
  expect(await axe(container)).toHaveNoViolations();
});

test('health shows each job, the open help alerts by age, the providers and that error rates are not measured', async () => {
  signedIn();
  consoleServer(ME_OPERATOR);
  const { container } = render(<HealthPage />);
  const jobs = within(await screen.findByTestId('jobs')).getAllByRole('row').slice(1);
  expect(jobs[0]).toHaveTextContent('Check-ins');
  expect(jobs[0]).toHaveTextContent('Running');
  expect(jobs[1]).toHaveTextContent('Monitoring and alerts');
  expect(jobs[1]).toHaveTextContent('Stale');
  expect(screen.getByTestId('sos-ages')).toHaveTextContent('5 to 30 minutes');
  expect(screen.getByTestId('error-rates')).toHaveTextContent('Not measured. No request counter is kept yet.');
  expect(container.textContent).toContain('Log only (no texts or calls are sent)');
  expect(await axe(container)).toHaveNoViolations();
});

test('updates list the versions in use and the releases with their rollout', async () => {
  signedIn();
  consoleServer(ME_OPERATOR);
  const { container } = render(<UpdatesPage />);
  expect(await screen.findByTestId('versions')).toHaveTextContent('1.4.0');
  expect(screen.getByTestId('versions')).toHaveTextContent('unknown');
  expect(screen.getByTestId('releases')).toHaveTextContent('Offered to 25% of watches');
  expect(screen.getByTestId('releases')).toHaveTextContent('52 MB');
  // Release health (D-165): three watches went quiet within two hours of reporting 1.5.0, over the threshold of two.
  expect(screen.getByTestId('release-health-line')).toHaveTextContent('Stop the rollout: 3 wearos watches went quiet within 2 hours of reporting 1.5.0');
  expect(screen.getByTestId('release-versions')).toHaveTextContent('1.4.0');
  expect(await axe(container)).toHaveNoViolations();
});

test('release health reads clear when no version has gone quiet, and unknown when it could not be read', () => {
  expect(releaseHealthWords({ versions: [], new_version_silent_watches: false, silent_threshold: 2, checked_at: '' }).tone).toBe('ok');
  expect(releaseHealthWords({ versions: [], new_version_silent_watches: false, error: 'TimeoutError', checked_at: '' }).line).toContain('could not be read');
  expect(releaseHealthWords(undefined).tone).toBe('grey');
});

test('a support lookup needs a reason of ten characters, is sent once, and shows the matching organisation as numbers', async () => {
  signedIn();
  const calls = consoleServer(ME_OPERATOR);
  const { container } = render(<SupportPage />);
  const go = await screen.findByTestId('lookup-go');
  expect(go).toBeDisabled();
  fireEvent.change(screen.getByTestId('lookup-query'), { target: { value: 'Lowbridge' } });
  fireEvent.change(screen.getByTestId('lookup-reason'), { target: { value: 'short' } });
  expect(go).toBeDisabled();
  expect(screen.getByTestId('lookup-problems')).toHaveTextContent('at least 10 characters');
  fireEvent.change(screen.getByTestId('lookup-reason'), { target: { value: 'Family asked why alerts stopped' } });
  expect(go).toBeEnabled();
  fireEvent.click(go);
  expect(await screen.findByTestId('lookup-result')).toHaveTextContent('1 organisation matches. This lookup has been recorded.');
  expect(screen.getByTestId('organisation')).toHaveTextContent('Lowbridge Care');
  const sent = calls.filter((c) => c.method === 'POST');
  expect(sent).toHaveLength(1);
  expect(sent[0].body).toEqual({ query: 'Lowbridge', reason: 'Family asked why alerts stopped' });
  expect(sent[0].workspace).toBe('');
  expect(await axe(container)).toHaveNoViolations();
});

test('the audit page shows who looked at what and why, newest first', async () => {
  signedIn();
  consoleServer(ME_OPERATOR);
  const { container } = render(<AuditPage />);
  const rows = within(await screen.findByTestId('audit')).getAllByRole('row').slice(1);
  expect(rows[0]).toHaveTextContent('praveen@example.com');
  expect(rows[0]).toHaveTextContent('looked up one organisation: Family asked why alerts stopped');
  expect(rows[1]).toHaveTextContent('looked at Watch fleet');
  expect(rows[1]).toHaveTextContent('page view');
  expect(await axe(container)).toHaveNoViolations();
});

test('when the server cannot be read the page says so instead of showing stale numbers', async () => {
  signedIn();
  consoleServer(ME_OPERATOR, (_m, path) => (path === '/api/v1/care/operator/fleet' ? { status: 503, body: { detail: 'The database is not answering.' } } : undefined));
  render(<FleetPage />);
  expect(await screen.findByTestId('load-error')).toHaveTextContent('The database is not answering.');
  await waitFor(() => expect(screen.queryByTestId('fleet')).toBeNull());
});
