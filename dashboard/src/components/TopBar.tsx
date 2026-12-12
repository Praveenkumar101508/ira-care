'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Api } from '@/lib/api';
import { loadSession, saveSession, type StoredSession } from '@/lib/session';
import { cacheKey, cachedAdmin, rememberAdmin } from '@/lib/deviceAdmin';
import { PILOT_LABEL, pilotBuild } from '@/lib/pilotBuild';
import type { OpsStatus, Permissions, TwoStep } from '@/lib/types';

/** The role in a person's words, not the workspace's. */
export function roleWords(role: string): string {
  return role === 'workspace_admin' ? 'care manager' : role === 'viewer' ? 'viewer' : 'team member';
}

export function TopBar() {
  const pathname = usePathname();
  const [session, setSession] = useState<StoredSession | null>(null);
  const [ops, setOps] = useState<OpsStatus | null>(null);
  const [deploymentAdmin, setDeploymentAdmin] = useState(false);
  const [research, setResearch] = useState(false);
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
  // The Research link only where research mode exists: care managers on the private edition. The
  // commercial edition's server reports the action as not allowed and answers 404 for the route (D-144).
  useEffect(() => {
    if (!session || session.role !== 'workspace_admin') { setResearch(false); return; }
    let gone = false;
    new Api(session).permissions()
      .then((p: Permissions) => { if (!gone) setResearch(p?.actions?.run_heart_research === true); })
      .catch(() => { if (!gone) setResearch(false); });
    return () => { gone = true; };
  }, [session]);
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
      <h1>IRA CARE</h1>
      {session ? (
        <>
          <nav aria-label="Main">
            <Link href="/">People</Link>
            <Link href="/alerts">Alerts</Link>
            <Link href="/visits">Visit plan</Link>
            <Link href="/team">Caseload</Link>
            <Link href="/search">Search</Link>
        {session.role === 'workspace_admin' ? <Link href="/billing">Plan</Link> : null}
        {research ? <Link href="/research/heart">Research</Link> : null}
        {deploymentAdmin ? <Link href="/admin" data-testid="nav-operator">Operator</Link> : null}
        {deploymentAdmin ? <Link href="/admin/devices" data-testid="nav-deployment">Deployment</Link> : null}
          </nav>
          <span className="muted who">{session.workspaceName} · {roleWords(session.role)}</span>
          <button className="grey" onClick={() => { saveSession(null); window.location.href = '/login'; }}>Sign out</button>
        </>
      ) : null}
    </header>
    </>
  );
}
