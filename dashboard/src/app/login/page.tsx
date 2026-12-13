'use client';

import { useState } from 'react';
import { roleWords } from '@/lib/words';
import { Api, ApiError, secondFactorWanted } from '@/lib/api';
import type { Workspace } from '@/lib/types';
import { DEFAULT_BASE_URL, saveSession } from '@/lib/session';

export default function LoginPage() {
  const [baseUrl, setBaseUrl] = useState(DEFAULT_BASE_URL);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [codeWanted, setCodeWanted] = useState(false);
  const [error, setError] = useState('');
  const [choices, setChoices] = useState<{ token: string; refresh: string; workspaces: Workspace[] } | null>(null);

  const pick = (token: string, refresh: string, w: Workspace) => {
    saveSession({ baseUrl: baseUrl.replace(/\/$/, ''), accessToken: token, refreshToken: refresh, workspaceId: w.id, role: w.role, workspaceName: w.name, username });
    window.location.href = '/';
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError('');
    try {
      const url = baseUrl.replace(/\/$/, '');
      const tokens = await Api.login(url, username, password, undefined, codeWanted ? code : undefined);
      const list = await new Api({ baseUrl: url, accessToken: tokens.access_token, workspaceId: null, role: '' }).workspaces();
      if (list.workspaces.length === 1) pick(tokens.access_token, tokens.refresh_token, list.workspaces[0]);
      else setChoices({ token: tokens.access_token, refresh: tokens.refresh_token, workspaces: list.workspaces });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && secondFactorWanted(err.body)) {
        // The password was right and the account has a second factor: ask for the code (D-159).
        setCodeWanted(true);
        setError(code ? err.message : '');
        return;
      }
      setError(err instanceof ApiError ? err.message : 'Something went wrong.');
    }
  };

  if (choices) {
    return (
      <div className="card" style={{ maxWidth: 480, margin: '40px auto' }}>
        <h2>Choose a care organisation</h2>
        {choices.workspaces.map((w) => (
          <div key={w.id} className="card">
            <strong>{w.name}</strong> <span className="muted">{roleWords(w.role)}</span>
            <div><button onClick={() => pick(choices.token, choices.refresh, w)}>Open</button></div>
          </div>
        ))}
      </div>
    );
  }

  return (
    <form className="card" style={{ maxWidth: 480, margin: '40px auto' }} onSubmit={submit}>
      <h2>Sign in</h2>
      <p className="muted"><a href="/signup">New care organisation? Start here.</a></p>
      <p className="muted">For care organisations, carers and family. Each account sees only the people it looks after.</p>
      <details className="advanced"><summary className="muted">Advanced</summary><label>Care server<br /><input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} style={{ width: '100%' }} aria-label="Care server" /></label></details>
      <label>Username<br /><input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" style={{ width: '100%' }} /></label><br /><br />
      <label>Password<br /><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" style={{ width: '100%' }} /></label><br /><br />
      {codeWanted ? (
        <>
          <p className="muted" data-testid="code-wanted">This account uses two-step sign-in. Enter the code your authenticator app shows now.</p>
          <label>Authenticator code<br /><input inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} style={{ width: '100%' }} autoFocus /></label><br /><br />
        </>
      ) : null}
      {error ? <p className="error">{error}</p> : null}
      <button type="submit" disabled={!username || !password || (codeWanted && !code)}>Sign in</button>
    </form>
  );
}
