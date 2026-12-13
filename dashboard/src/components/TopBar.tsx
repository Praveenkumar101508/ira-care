'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Api } from '@/lib/api';
import { loadSession, saveSession, type StoredSession } from '@/lib/session';
import { cacheKey, cachedAdmin, rememberAdmin } from '@/lib/deviceAdmin';
import { PILOT_LABEL, pilotBuild } from '@/lib/pilotBuild';
import type { OpsStatus, TwoStep } from '@/lib/types';
import { audienceWords, navFor, pageAllowed } from '@/lib/audience';
import { forgetAudiences, useAudience } from './useAudience';

/** The role in a person's words, not the workspace's. */
export function roleWords(role: string): string {
  return role === 'workspace_admin' ? 'care manager' : role === 'viewer' ? 'viewer' : 'team member';
}

export function TopBar() {
  const pathname = usePathname();
  const [session, setSession] = useState<StoredSession | null>(null);
  const [ops, setOps] = useState<OpsStatus | null>(null);
  const [deploymentAdmin, setDeploymentAdmin] = useState(false);
  const [twoStep, setTwoStep] = useState<TwoStep | null>(null);
  useEffect(() => { setSession(loadSession()); }, []);
  // Two-step sign-in (D-159): a care manager who signed in on a password alone is told, on every
  // page, by when to set it up; after the grace the server refuses and the person is taken to the
  // page that sets it up.
  useEffect(() => {
    if (!session) return;
    let gone = false;
    new Api(session).twoStep()
      .then((t) => { if (!gone) setTwoStep(t); })
      .catch(() => { if (!gone) setTwoStep(null); });
    return () => { gone = true; };
  }, [session]);
  // Which dashboard this account gets (lib/audience.ts): a care organisation, a carer, family or the
  // person themself. The Research link only where research mode exists: care managers on the private
  // edition. The commercial edition's server reports the action as not allowed and answers 404 (D-144).
  const who = useAudience(session);
  const research = session?.role === 'workspace_admin' && who?.permissions?.actions?.run_heart_research === true;
  // Family and the person themself have no use for the care team's pages: they go home instead.
  // The server would show them nothing of anyone else's anyway; this keeps the menu honest.
  useEffect(() => {
    if (who && pathname && !pageAllowed(who.audience, pathname)) window.location.replace('/');
  }, [who, pathname]);
  // Whether this account is a deployment administrator (D-085): asked once per sign-in and
  // kept in memory only, so the link appears for administrators and for nobody else.
  useEffect(() => {
    if (!session) return;
    const key = cacheKey(session.baseUrl, session.accessToken);
    const known = cachedAdmin(key);
    if (known !== undefined) { setDeploymentAdmin(known); return; }
    let gone = false;
    new Api(session).deploymentAdminMe()
      .then((m) => { const yes = m?.deployment_admin === true; rememberAdmin(key, yes); if (!gone) setDeploymentAdmin(yes); })
      .catch(() => { if (!gone) setDeploymentAdmin(false); });
    return () => { gone = true; };
  }, [session]);
  useEffect(() => {
    if (!session) return;
    const api = new Api(session);
    const poll = () => { api.opsStatus().then(setOps).catch(() => setOps(null)); };
    poll();
    const t = setInterval(poll, 60_000);
    return () => clearInterval(t);
  }, [session]);
  // The watch is a watch: no dashboard header around it.
  if (pathname?.startsWith('/watch')) return null;
  return (
    <>
    {ops?.monitoring_paused ? (
      <div role="alert" data-testid="monitoring-paused" style={{ background: 'var(--sos)', color: '#fff', padding: '10px 20px', fontWeight: 700 }}>
        Monitoring paused: the care jobs have not run for over {Math.round(ops.stale_after_s / 60)} minutes. Check-ins and alerts are not being processed. The operations contact has been told.
      </div>
    ) : null}
    {twoStep && twoStep.status === 'grace' && !pathname?.startsWith('/two-step') ? (
      <div role="status" data-testid="two-step-grace" style={{ background: 'var(--notice, #f3e9c6)', color: '#000', padding: '8px 20px', fontWeight: 600 }}>
        Two-step sign-in is required for care managers. Set it up by {twoStep.enrol_by ? new Date(twoStep.enrol_by).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }) : 'the end of the grace period'}; after that you will not be able to sign in without it. <Link href="/two-step">Set it up now</Link>
      </div>
    ) : null}
    {ops?.access_log_chain?.ok === false && session?.role === 'workspace_admin' ? (
      <div role="alert" data-testid="access-log-chain" style={{ background: 'var(--sos)', color: '#fff', padding: '8px 20px', fontWeight: 700 }}>
        The daily check of the access log found a record that was changed or removed after it was written. The operations contact has been told; nothing else should be trusted until this is explained.
      </div>
    ) : null}
    {pilotBuild() ? (
      <div data-testid="pilot-label" style={{ background: 'var(--notice, #f3e9c6)', color: '#000', padding: '4px 20px', fontSize: 14, fontWeight: 600 }}>
        {PILOT_LABEL}
      </div>
    ) : null}
    <header className="top" role="banner">
      <h1 aria-label="IRA CARE"><span className="brand-ira">IRA</span><span className="brand-dot" aria-hidden="true" /><span className="brand-care">CARE</span></h1>
      {session ? (
        <>
          <nav aria-label="Main" data-audience={who?.audience ?? 'loading'}>
            {who ? navFor(who.audience, { plan: session.role === 'workspace_admin', research, operator: deploymentAdmin }).map((l) => (
              <Link key={l.href} href={l.href} data-testid={l.testId} aria-current={pathname === l.href ? 'page' : undefined}>{l.label}</Link>
            )) : null}
          </nav>
          <span className="muted who">{session.workspaceName} · {who && who.audience !== 'organisation' ? audienceWords(who.audience, who.memberships) : roleWords(session.role)}</span>
          <button className="grey" onClick={() => { saveSession(null); forgetAudiences(); window.location.href = '/login'; }}>Sign out</button>
        </>
      ) : null}
    </header>
    </>
  );
}
