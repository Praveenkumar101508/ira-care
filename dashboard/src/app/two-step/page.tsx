'use client';

import { useEffect, useState } from 'react';
import { ApiError } from '@/lib/api';
import { useApi } from '@/components/useApi';
import type { TwoStep } from '@/lib/types';

/** Setting up two-step sign-in (D-159): the account's password, then a key for the authenticator
 *  app, then the code it shows. Reachable even after the grace, because the enrolment routes are
 *  not behind the refusal; afterwards the person signs in again with the code. */
export default function TwoStepPage() {
  const { api, session, ready } = useApi();
  const [state, setState] = useState<TwoStep | null>(null);
  const [enrolled, setEnrolled] = useState<boolean | null>(null);
  const [password, setPassword] = useState('');
  const [current, setCurrent] = useState('');
  const [secret, setSecret] = useState<{ secret: string; uri: string; enrolmentToken?: string | null; replaces: boolean } | null>(null);
  const [code, setCode] = useState('');
  const [done, setDone] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!api) return;
    api.twoStep().then(setState).catch(() => setState(null));
    api.totpStatus().then((s) => setEnrolled(s.enabled)).catch(() => setEnrolled(null));
  }, [api]);

  const start = async (e: React.FormEvent) => {
    e.preventDefault(); setError('');
    if (!api) return;
    try {
      const r = await api.totpEnroll(password, enrolled ? current : undefined);
      setSecret({ secret: r.secret, uri: r.provisioning_uri, enrolmentToken: r.enrolment_token, replaces: !!r.replaces_active_factor });
      setPassword(''); setCurrent('');
    } catch (err) {
      setError(err instanceof ApiError ? (err.status === 401 ? 'The password or code was not accepted.' : err.message) : 'Something went wrong.');
    }
  };

  const finish = async (e: React.FormEvent) => {
    e.preventDefault(); setError('');
    if (!api || !secret) return;
    try {
      const r = await api.totpVerify(code, secret.enrolmentToken);
      if (r.enabled) setDone(true); else setError('The code was not accepted. Enter the code the app shows now.');
    } catch (err) {
      setError(err instanceof ApiError ? (err.status === 401 ? 'The code was not accepted. Enter the code the app shows now.' : err.message) : 'Something went wrong.');
    }
  };

  if (!ready || !session) return null;
  const deadline = state?.enrol_by ? new Date(state.enrol_by).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : null;

  if (done) {
    return (
      <div className="card" style={{ maxWidth: 560, margin: '40px auto' }}>
        <h2>Two-step sign-in is on</h2>
        <p>From now on, signing in asks for your password and the code from your authenticator app. Sign out and sign in again now, so this session has used it too.</p>
        <p className="muted">Keep the key you typed in somewhere safe. If you lose the phone with the app, a care manager can help you set it up again.</p>
        <button onClick={() => { window.location.href = '/login'; }}>Sign in again</button>
      </div>
    );
  }

  return (
    <div className="card" style={{ maxWidth: 560, margin: '40px auto' }}>
      <h2>Two-step sign-in</h2>
      {state?.status === 'enrol_required' ? (
        <p className="error" data-testid="two-step-refused">Your account must use two-step sign-in before it can be used again. Set it up here, then sign in again with the code.</p>
      ) : state?.status === 'grace' ? (
        <p className="muted" data-testid="two-step-deadline">Care managers must use two-step sign-in. Set it up by {deadline ?? 'the end of the grace period'}.</p>
      ) : state?.status === 'satisfied' ? (
        <p className="muted">Two-step sign-in is on for this account. You can set up a new authenticator here; the current one stays on until the new one is confirmed.</p>
      ) : null}
      {!secret ? (
        <form onSubmit={start}>
          <p>Install an authenticator app on your phone if you do not have one. Then confirm it is you:</p>
          <label>Your password<br /><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" style={{ width: '100%' }} /></label><br /><br />
          {enrolled ? <><label>Code from your current authenticator<br /><input inputMode="numeric" autoComplete="one-time-code" value={current} onChange={(e) => setCurrent(e.target.value)} style={{ width: '100%' }} /></label><br /><br /></> : null}
          {error ? <p className="error">{error}</p> : null}
          <button type="submit" disabled={!password || (!!enrolled && !current)}>Show me the key</button>
        </form>
      ) : (
        <form onSubmit={finish}>
          <p>In your authenticator app, add an account and type in this key (or scan it if your app offers a link):</p>
          <p data-testid="two-step-key" style={{ fontFamily: 'monospace', fontSize: 20, letterSpacing: 2, wordBreak: 'break-all' }}>{secret.secret}</p>
          <details><summary className="muted">The link for apps that take one</summary><p style={{ wordBreak: 'break-all' }}>{secret.uri}</p></details>
          {secret.replaces ? <p className="muted">Your current authenticator stays on until this new one is confirmed.</p> : null}
          <label>Now enter the code the app shows<br /><input inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} style={{ width: '100%' }} autoFocus /></label><br /><br />
          {error ? <p className="error">{error}</p> : null}
          <button type="submit" disabled={!code}>Turn two-step sign-in on</button>
        </form>
      )}
    </div>
  );
}
