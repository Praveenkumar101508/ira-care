import { Api, ApiError } from '@/lib/api';

function fakeFetch(handler: (url: string, init?: RequestInit) => { status: number; body?: unknown }) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const f = (async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const out = handler(url, init);
    return { ok: out.status < 300, status: out.status, json: async () => out.body } as unknown as Response;
  }) as unknown as typeof fetch;
  return { f, calls };
}

const session = { baseUrl: 'http://care.invalid', accessToken: 'tok', workspaceId: 'ws', role: 'workspace_admin' };

test('every care call carries the bearer token and the workspace header', async () => {
  const { f, calls } = fakeFetch(() => ({ status: 200, body: { people: [] } }));
  await new Api(session, f).people();
  const h = calls[0].init?.headers as Record<string, string>;
  expect(h.Authorization).toBe('Bearer tok');
  expect(h['X-Workspace-ID']).toBe('ws');
  expect(calls[0].url).toBe('http://care.invalid/api/v1/care/people?include_archived=false');
});

test('login is a form post by email first, with the owner route only when the cloud route is absent', async () => {
  const { f, calls } = fakeFetch(() => ({ status: 401 }));
  await expect(Api.login('http://care.invalid', 'carer@example.invalid', 'bad', f)).rejects.toThrow('Wrong username or password.');
  expect(calls).toHaveLength(1);
  expect(calls[0].url).toBe('http://care.invalid/auth/cloud/login');
  expect(String(calls[0].init?.body)).toContain('email=carer%40example.invalid');
  const fallback = fakeFetch((url) => url.endsWith('/auth/cloud/login') ? { status: 404 } : { status: 200, body: { access_token: 'a', refresh_token: 'r' } });
  expect((await Api.login('http://care.invalid', 'owner', 'pw', fallback.f)).access_token).toBe('a');
  expect(String(fallback.calls[1].init?.body)).toContain('grant_type=password');
});

test('no workspace means no network call', async () => {
  const { f, calls } = fakeFetch(() => ({ status: 200 }));
  await expect(new Api({ ...session, workspaceId: null }, f).alerts(true)).rejects.toBeInstanceOf(ApiError);
  expect(calls).toHaveLength(0);
});

test('settings are put whole and errors carry the server detail', async () => {
  const { f, calls } = fakeFetch((url) => url.endsWith('/settings') ? { status: 422, body: { detail: 'heart_rate_max must be greater than heart_rate_min' } } : { status: 200 });
  const api = new Api(session, f);
  await expect(api.putSettings('p', { heart_rate_min: 120, heart_rate_max: 40 } as never)).rejects.toThrow('heart_rate_max must be greater');
  expect(calls[0].init?.method).toBe('PUT');
});


test("a refusal in the server's envelope is shown in its words, never as a status number", async () => {
  // care/routes.py raises HTTPException(404, "No watch is showing that code…"); core/runtime/errors.py wraps it as
  // {error_code, message, request_id}. The dashboard showed "The server answered 404." (button sweep, 8 December 2026).
  const { f } = fakeFetch(() => ({ status: 404, body: { error_code: 'not_found', message: 'No watch is showing that code. Check it, or open IRA CARE on the watch for a new one.', request_id: 'r1', retryable: false } }));
  await expect(new Api(session, f).claimWatch('p', 'AAA-AAA')).rejects.toThrow('No watch is showing that code.');
});

test('a validation refusal names the fields in plain words', async () => {
  const { f } = fakeFetch(() => ({ status: 422, body: { error_code: 'validation_error', message: 'The request could not be validated.', request_id: 'r2', retryable: false, safe_details: { fields: ['planned_end', 'heart_rate_max'] } } }));
  const err = await new Api(session, f).planVisit('p', { planned_start: 'x', planned_end: 'x' } as never).catch((e: unknown) => e);
  expect(err).toBeInstanceOf(ApiError);
  expect((err as ApiError).message).toBe('Something in the form was not accepted: planned end, heart rate max. Check those and try again.');
  expect((err as ApiError).message).not.toMatch(/\d{3}|_/);
});

test('a refusal with no words at all is still described in words, with the status only as a detail', async () => {
  const { f } = fakeFetch(() => ({ status: 409, body: undefined }));
  const err = await new Api(session, f).claimWatch('p', 'AAA-AAA').catch((e: unknown) => e);
  expect((err as ApiError).message).toBe('The server could not do that: it answered with status 409. Try again; if it keeps happening, tell the care team.');
});
