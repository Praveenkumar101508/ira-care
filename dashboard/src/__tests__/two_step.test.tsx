/** Two-step sign-in in the dashboard (safety audit R34, D-159): the sign-in page asks for the
 *  code when the server says a second factor is wanted, the top bar names the deadline during
 *  the grace, the refusal after the grace takes the person to the set-up page, and the set-up
 *  page walks password, key, code. No server: fetch is faked. */
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { Api, ApiError, secondFactorWanted, twoStepRequired } from '@/lib/api';
import { TopBar } from '@/components/TopBar';
import LoginPage from '@/app/login/page';
import TwoStepPage from '@/app/two-step/page';
import { saveSession } from '@/lib/session';

const session = { baseUrl: 'http://care.invalid', accessToken: 't', workspaceId: 'w', role: 'workspace_admin', workspaceName: 'Org', username: 'u' };

function fakeFetch(handler: (url: string, init?: RequestInit) => { status: number; body?: unknown }) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const f = (async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const out = handler(url, init);
    return { ok: out.status < 300, status: out.status, json: async () => out.body } as unknown as Response;
  }) as unknown as typeof fetch;
  return { f, calls };
}

test('login sends the code only when the server asked for one, and tells wrong password from code wanted', async () => {
  const { f, calls } = fakeFetch((url, init) => {
    const body = String(init?.body ?? '');
    if (body.includes('totp_code=123456')) return { status: 200, body: { access_token: 'a', refresh_token: 'r' } };
    return { status: 401, body: { detail: 'A valid second-factor code is required.', second_factor: 'totp' } };
  });
  const err = await Api.login('http://care.invalid', 'manager@example.invalid', 'pw', f).catch((e: unknown) => e);
  expect(err).toBeInstanceOf(ApiError);
  expect((err as ApiError).message).toBe('Enter the code from your authenticator app.');
  expect(secondFactorWanted((err as ApiError).body)).toBe(true);
  expect(String(calls[0].init?.body)).not.toContain('totp_code');
  const tokens = await Api.login('http://care.invalid', 'manager@example.invalid', 'pw', f, '123456');
  expect(tokens.access_token).toBe('a');
  expect(String(calls[1].init?.body)).toContain('totp_code=123456');
  const wrong = fakeFetch(() => ({ status: 401, body: { detail: 'Invalid credentials' } }));
  await expect(Api.login('http://care.invalid', 'x', 'y', wrong.f)).rejects.toThrow('Wrong username or password.');
  expect(secondFactorWanted({ detail: 'Invalid credentials' })).toBe(false);
});

test('the sign-in page shows the code field after the server asks, and signs in with it', async () => {
  const { f } = fakeFetch((url, init) => {
    const body = String(init?.body ?? '');
    if (url.endsWith('/auth/cloud/login') && !body.includes('totp_code')) return { status: 401, body: { detail: 'code', second_factor: 'totp' } };
    if (url.endsWith('/auth/cloud/login')) return { status: 200, body: { access_token: 'a', refresh_token: 'r' } };
    if (url.includes('/api/v1/workspaces')) return { status: 200, body: { workspaces: [{ id: 'w', name: 'Org', role: 'workspace_admin' }] } };
    return { status: 404 };
  });
  vi.stubGlobal('fetch', f);
  const assign = vi.fn();
  Object.defineProperty(window, 'location', { value: { href: '', assign, pathname: '/login' }, writable: true });
  render(<LoginPage />);
  expect(screen.queryByTestId('code-wanted')).toBeNull();
  fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'manager@example.invalid' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'pw' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  await waitFor(() => expect(screen.getByTestId('code-wanted')).toBeInTheDocument());
  expect(screen.getByTestId('code-wanted').textContent).toContain('two-step sign-in');
  expect(screen.queryByText('Wrong username or password.')).toBeNull();
  fireEvent.change(screen.getByLabelText('Authenticator code'), { target: { value: '123456' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  await waitFor(() => expect(window.location.href).toBe('/'));
});

test('the top bar names the deadline during the grace and says nothing once the code was shown', async () => {
  saveSession(session);
  const grace = { required: true, satisfied: false, status: 'grace', role: 'workspace_admin', enrol_by: '2026-12-19T09:00:00+00:00', grace_days: 7, how: 'enrol' };
  const ops = { monitoring_paused: false, stale_after_s: 300, checked_at: '', jobs: {} };
  const { f } = fakeFetch((url) => url.includes('/care/two-step') ? { status: 200, body: grace } : { status: 200, body: ops });
  vi.stubGlobal('fetch', f);
  render(<TopBar />);
  await waitFor(() => expect(screen.getByTestId('two-step-grace')).toBeInTheDocument());
  expect(screen.getByTestId('two-step-grace').textContent).toContain('19 December');
  expect(screen.getByText('Set it up now').getAttribute('href')).toBe('/two-step');
});

test('the top bar is quiet for a session that showed its code, and red when the access log chain is broken', async () => {
  saveSession(session);
  const ok = { required: true, satisfied: true, status: 'satisfied', role: 'workspace_admin', enrol_by: null, grace_days: 7, how: null };
  const ops = { monitoring_paused: false, stale_after_s: 300, checked_at: '', jobs: {}, access_log_chain: { ok: false, verified_at: 'x', failed: [{ workspace_id: 'w' }] } };
  const { f } = fakeFetch((url) => url.includes('/care/two-step') ? { status: 200, body: ok } : { status: 200, body: ops });
  vi.stubGlobal('fetch', f);
  render(<TopBar />);
  await waitFor(() => expect(screen.getByTestId('access-log-chain')).toBeInTheDocument());
  expect(screen.queryByTestId('two-step-grace')).toBeNull();
  expect(screen.getByTestId('access-log-chain').textContent).toContain('changed or removed');
});

test('a refusal after the grace is recognised and calls the hook that takes the person to set it up', async () => {
  const refused = { error_code: 'two_step_required', message: 'Two-step sign-in must be set up for this account before it can be used.', request_id: 'r', retryable: false, safe_details: { how: 'enrol' } };
  const { f } = fakeFetch(() => ({ status: 403, body: refused }));
  const api = new Api(session, f);
  const hook = vi.fn();
  api.onTwoStepRequired = hook;
  const err = await api.people().catch((e: unknown) => e);
  expect(err).toBeInstanceOf(ApiError);
  expect((err as ApiError).message).toContain('Two-step sign-in must be set up');
  expect(hook).toHaveBeenCalledTimes(1);
  expect(twoStepRequired(refused)).toBe(true);
  expect(twoStepRequired({ error_code: 'permission_denied' })).toBe(false);
});

test('the set-up page walks password, key, code, and never shows the password or the key again', async () => {
  saveSession(session);
  const { f, calls } = fakeFetch((url, init) => {
    if (url.includes('/care/two-step')) return { status: 200, body: { required: true, satisfied: false, status: 'enrol_required', role: 'workspace_admin', enrol_by: '2026-12-01T00:00:00+00:00', grace_days: 7, how: 'enrol' } };
    if (url.endsWith('/auth/totp/status')) return { status: 200, body: { enrolled: false, enabled: false } };
    if (url.endsWith('/auth/totp/enroll')) return { status: 201, body: { provisioning_uri: 'otpauth://totp/IRA:u?secret=JBSWY3DPEHPK3PXP', secret: 'JBSWY3DPEHPK3PXP', replaces_active_factor: false, enrolment_token: null } };
    if (url.endsWith('/auth/totp/verify')) return String(init?.body).includes('"code":"654321"') ? { status: 200, body: { verified: true, enabled: true } } : { status: 401, body: { detail: 'Invalid or expired TOTP code' } };
    return { status: 404 };
  });
  vi.stubGlobal('fetch', f);
  render(<TwoStepPage />);
  await waitFor(() => expect(screen.getByTestId('two-step-refused')).toBeInTheDocument());
  fireEvent.change(screen.getByLabelText('Your password'), { target: { value: 'pw' } });
  fireEvent.click(screen.getByText('Show me the key'));
  await waitFor(() => expect(screen.getByTestId('two-step-key')).toBeInTheDocument());
  expect(screen.getByTestId('two-step-key').textContent).toBe('JBSWY3DPEHPK3PXP');
  const enrol = calls.find((c) => c.url.endsWith('/auth/totp/enroll'));
  expect(JSON.parse(String(enrol?.init?.body))).toEqual({ password: 'pw' });
  expect((enrol?.init?.headers as Record<string, string>)['X-Workspace-ID']).toBeUndefined();
  fireEvent.change(screen.getByLabelText('Now enter the code the app shows'), { target: { value: '000000' } });
  fireEvent.click(screen.getByText('Turn two-step sign-in on'));
  await waitFor(() => expect(screen.getByText('The code was not accepted. Enter the code the app shows now.')).toBeInTheDocument());
  fireEvent.change(screen.getByLabelText('Now enter the code the app shows'), { target: { value: '654321' } });
  fireEvent.click(screen.getByText('Turn two-step sign-in on'));
  await waitFor(() => expect(screen.getByText('Two-step sign-in is on')).toBeInTheDocument());
  expect(screen.queryByTestId('two-step-key')).toBeNull();
});
