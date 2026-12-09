'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState, type ReactNode } from 'react';
import { NotDeploymentAdmin } from '@/components/DeviceAdmin';
import { useApi } from '@/components/useApi';
import { Api, ApiError } from '@/lib/api';
import { cacheKey, rememberAdmin, type AdminMe } from '@/lib/deviceAdmin';
import { EDITION_WORDS, ORG_STATUS_WORDS, PAGE_ORDER, PAGE_PATHS, PAGE_WORDS, planLine, staffLine, teamLine, words, type Organisation } from '@/lib/operator';
import type { StoredSession } from '@/lib/session';

/**
 * The operator console's gate (docs/design/ADMIN_CONSOLE.md). The server is asked first whether this
 * account holds the deployment-administrator grant; without it the page refuses and shows nothing about
 * organisations, watches or the service. `children` gets the signed-in client once the answer is yes.
 */
export function OperatorGate({ children }: { children: (api: Api, session: StoredSession) => ReactNode }) {
  const { api, session, ready } = useApi();
  const [me, setMe] = useState<AdminMe | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!api || !session) return;
    let gone = false;
    api.deploymentAdminMe()
      .then((m) => { if (gone) return; rememberAdmin(cacheKey(session.baseUrl, session.accessToken), !!m.deployment_admin); setMe(m); setError(''); })
      .catch((e) => {
        if (gone) return;
        if (e instanceof ApiError && e.status === 401) { window.location.href = '/login'; return; }
        // Not knowing is treated as not an operator: nothing is shown.
        if (e instanceof ApiError && (e.status === 403 || e.status === 404)) { setMe({ deployment_admin: false, auth_age_seconds: null, step_up_required: false, max_age_seconds: 0, mfa_enrolled: false }); return; }
        setError(e instanceof ApiError ? `Could not check whether you are an operator: ${e.message}` : 'Could not check whether you are an operator.');
      });
    return () => { gone = true; };
  }, [api, session]);
  if (!ready || !api || !session) return null;
  if (error) return <p className="error" role="alert" data-testid="me-error">{error}</p>;
  if (!me) return <p className="muted" aria-live="polite">Checking who you are…</p>;
  if (!me.deployment_admin) return <NotDeploymentAdmin />;
  return <>{children(api, session)}</>;
}

/** The console's own tabs, one per page, with the Deployment page (watch instructions) alongside. */
export function OperatorNav() {
  const pathname = usePathname();
  return (
    <nav className="tabs" aria-label="Operator console" data-testid="operator-nav">
      <Link href="/admin" className={pathname === '/admin' ? 'on' : ''}>Overview</Link>
      {PAGE_ORDER.map((p) => <Link key={p} href={PAGE_PATHS[p]} className={pathname === PAGE_PATHS[p] ? 'on' : ''} data-testid={`tab-${p}`}>{PAGE_WORDS[p]}</Link>)}
      <Link href="/admin/devices" className={pathname === '/admin/devices' ? 'on' : ''}>Deployment</Link>
    </nav>
  );
}

/** One console page: heading, tabs, the loaded content or the reason it could not load. */
export function OperatorPage<T>({ title, intro, load, children }: { title: string; intro: string; load: (api: Api) => Promise<T>; children: (data: T) => ReactNode }) {
  return (
    <OperatorGate>
      {(api) => <Loaded<T> title={title} intro={intro} api={api} load={load}>{children}</Loaded>}
    </OperatorGate>
  );
}

function Loaded<T>({ title, intro, api, load, children }: { title: string; intro: string; api: Api; load: (api: Api) => Promise<T>; children: (data: T) => ReactNode }) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const [at, setAt] = useState<Date | null>(null);
  useEffect(() => {
    let gone = false;
    const go = () => load(api).then((d) => { if (!gone) { setData(d); setAt(new Date()); setError(''); } })
      .catch((e) => { if (!gone) setError(e instanceof ApiError ? e.message : 'Could not load.'); });
    void go();
    const t = setInterval(go, 60_000);
    return () => { gone = true; clearInterval(t); };
  }, [api, load]);
  return (
    <section aria-labelledby="operator-title">
      <h2 id="operator-title">{title}</h2>
      <OperatorNav />
      <p className="muted">{intro}{at ? ` Last read ${at.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}; refreshes every minute.` : ''}</p>
      {error ? <p className="error" role="alert" data-testid="load-error">{error}</p> : null}
      {data === null && !error ? <p className="muted" aria-live="polite">Reading across every organisation…</p> : null}
      {data !== null ? children(data) : null}
    </section>
  );
}

export function Count({ label, value, tone }: { label: string; value: number | string; tone?: 'sos' | 'urgent' | 'ok' | 'grey' }) {
  return (
    <div className="card" style={{ minWidth: 150 }}>
      <div className="muted" style={{ fontSize: 13 }}>{label}</div>
      <div style={{ fontSize: 28, fontWeight: 700, color: tone === 'sos' ? 'var(--sos-text)' : tone === 'urgent' ? 'var(--urgent)' : tone === 'ok' ? 'var(--ok)' : undefined }}>{value}</div>
    </div>
  );
}

/** One organisation as numbers: plan, care teams, people, watches, staff, alerts. Never a person. */
export function OrganisationCard({ o }: { o: Organisation }) {
  return (
    <article className="card" data-testid="organisation" aria-label={o.name}>
      <h3 style={{ margin: '0 0 4px' }}>{o.name} <span className={`pill ${o.status === 'active' ? 'ok' : 'grey'}`}>{words(ORG_STATUS_WORDS, o.status)}</span></h3>
      <p className="muted" style={{ margin: '0 0 8px' }}>{words(EDITION_WORDS, o.edition)} edition · {planLine(o.plan)}{o.plan?.period_end ? ` · period ends ${new Date(o.plan.period_end).toLocaleDateString('en-GB')}` : ''}</p>
      {o.error ? <p className="error">{o.error}</p> : null}
      {o.workspaces.length === 0 ? <p className="muted">No care team yet.</p> : (
        <table>
          <thead><tr><th>Care team</th><th>People, watches, alerts</th><th>Staff</th></tr></thead>
          <tbody>
            {o.workspaces.map((t) => (
              <tr key={t.workspace_id}>
                <td>{t.name}{t.status !== 'active' ? <span className="muted"> · {words(ORG_STATUS_WORDS, t.status)}</span> : null}</td>
                <td>{teamLine(t)}</td>
                <td>{staffLine(t.staff)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </article>
  );
}
