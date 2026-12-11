import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import { TopBar } from '@/components/TopBar';
import { PILOT_LABEL, pilotBuild } from '@/lib/pilotBuild';
import { saveSession } from '@/lib/session';

const ROOT = join(__dirname, '..', '..', '..');
const manager = { baseUrl: 'http://care.invalid', accessToken: 't', workspaceId: 'w', role: 'workspace_admin', workspaceName: 'Org', username: 'u' };

/** Every API answer the top bar asks for: operations status, deployment admin, permissions. */
function fakeFetch(research: boolean) {
  return (async (input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.includes('/me/permissions')
      ? { role: 'workspace_admin', label: 'Care manager', who: '', sees_everyone: true, can_read: true, can_act: true, can_manage: true, actions: { run_heart_research: research, manage_people: true } }
      : url.includes('deployment-admin') ? { deployment_admin: false }
      : { monitoring_paused: false, stale_after_s: 300, checked_at: '', jobs: {} };
    return { ok: true, status: 200, json: async () => body };
  }) as unknown as typeof fetch;
}

afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); });

test('a pilot build shows "Trial, not for sale" on every page, and no other build does (D-144)', async () => {
  saveSession(manager);
  vi.stubGlobal('fetch', fakeFetch(true));
  vi.stubEnv('NEXT_PUBLIC_IRA_PILOT_BUILD', '1');
  render(<TopBar />);
  expect(screen.getByTestId('pilot-label').textContent).toBe(PILOT_LABEL);
  vi.stubEnv('NEXT_PUBLIC_IRA_PILOT_BUILD', '');
  const { unmount } = render(<TopBar />);
  expect(screen.getAllByTestId('pilot-label').length).toBe(1);   // only the first render's
  unmount();
  expect(pilotBuild('1')).toBe(true);
  expect(pilotBuild('true')).toBe(false);
  expect(pilotBuild(undefined)).toBe(false);
  expect(pilotBuild('0')).toBe(false);
});

test('the production image never turns the pilot label on', () => {
  expect(readFileSync(join(ROOT, 'deploy', 'Dockerfile.dashboard'), 'utf8')).not.toMatch(/IRA_PILOT_BUILD/);
});

test('the Research link appears only when the server says research mode is allowed', async () => {
  saveSession(manager);
  vi.stubGlobal('fetch', fakeFetch(true));
  render(<TopBar />);
  await waitFor(() => expect(screen.getByText('Research')).toBeInTheDocument());
});

test('a care manager on the edition that is sold sees no Research link (negative control)', async () => {
  saveSession(manager);
  vi.stubGlobal('fetch', fakeFetch(false));
  render(<TopBar />);
  await waitFor(() => expect(screen.getByText('Plan')).toBeInTheDocument());
  await new Promise((r) => setTimeout(r, 20));
  expect(screen.queryByText('Research')).toBeNull();
});
