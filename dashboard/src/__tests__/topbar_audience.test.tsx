import { render, screen, waitFor } from '@testing-library/react';
import { TopBar } from '@/components/TopBar';
import type { ExperienceResponse, Membership } from '@/lib/audience';
import { saveSession } from '@/lib/session';
import type { Permissions } from '@/lib/types';

const mum: Membership = { id: 'm1', person_id: 'p-mum', person_name: 'Margaret', role: 'family', relationship: 'daughter', display_name: 'Asha', tier: 1 };
const perms = (over: Partial<Permissions> = {}): Permissions => ({
  role: 'member', label: 'Carer', who: '', sees_everyone: false, can_read: true, can_act: true, can_manage: false, actions: {}, ...over,
});
const exp = (experience: ExperienceResponse['experience'], memberships: Membership[] = [], can_manage = false): ExperienceResponse => ({ experience, memberships, can_manage });

/** A server that answers by path: the experience, the permissions, and ok for anything else. */
function server(experience: ExperienceResponse, permissions: Permissions) {
  return (async (input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.endsWith('/me/experience') ? experience : url.endsWith('/me/permissions') ? permissions
      : url.includes('deployment-admin') ? { deployment_admin: false } : { monitoring_paused: false, stale_after_s: 300, checked_at: '', jobs: {} };
    return { ok: true, status: 200, json: async () => body };
  }) as unknown as typeof fetch;
}

const base = { baseUrl: 'http://care.invalid', workspaceId: 'w', workspaceName: 'Oak House', username: 'u' };

test('the top bar shows a family member only Home and Alerts, and names whose family they are', async () => {
  saveSession({ ...base, accessToken: 'family-token', role: 'member' });
  vi.stubGlobal('fetch', server(exp('family', [mum]), perms()));
  render(<TopBar />);
  await waitFor(() => expect(screen.getByRole('navigation', { name: 'Main' }).getAttribute('data-audience')).toBe('family'));
  const nav = screen.getByRole('navigation', { name: 'Main' });
  expect([...nav.querySelectorAll('a')].map((a) => a.textContent)).toEqual(['Home', 'Alerts']);
  expect(screen.getByText(/family of Margaret/)).toBeInTheDocument();
});

test('the top bar shows a care manager every team page (positive control)', async () => {
  saveSession({ ...base, accessToken: 'manager-token', role: 'workspace_admin' });
  vi.stubGlobal('fetch', server(exp('carer', [], true), perms({ role: 'workspace_admin', can_manage: true, sees_everyone: true })));
  render(<TopBar />);
  await waitFor(() => expect(screen.getByRole('navigation', { name: 'Main' }).getAttribute('data-audience')).toBe('organisation'));
  const labels = [...screen.getByRole('navigation', { name: 'Main' }).querySelectorAll('a')].map((a) => a.textContent);
  expect(labels).toEqual(expect.arrayContaining(['People', 'Alerts', 'Visit plan', 'Caseload', 'Search', 'Plan']));
  expect(screen.getByText(/care manager/)).toBeInTheDocument();
});
