'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { canManage, useApi } from '@/components/useApi';
import { useAudience } from '@/components/useAudience';
import { singlePerson } from '@/lib/audience';
import { ApiError } from '@/lib/api';
import type { Alert, Overview, Person } from '@/lib/types';
import type { OpsStatus } from '@/lib/types';
import { alertWords, cardStatus, isSampleAlert, timeAgo, worstOpenAlert, reachWords } from '@/lib/view';
import { severityWords, timezoneWords } from '@/lib/words';

/** The live overview: who needs attention now, visits due or overdue, alerts awaiting a response, stale watches. Refreshes every 30 seconds. */
export default function OverviewPage() {
  const { api, session, ready } = useApi();
  const who = useAudience(session);
  // Family and the person themself: the home page is the one record they may see, not a list of one.
  const only = who ? singlePerson(who.audience, who.memberships) : undefined;
  useEffect(() => { if (only) window.location.replace(`/people/${only}`); }, [only]);
  const [people, setPeople] = useState<Person[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [ov, setOv] = useState<Overview | null>(null);
  const [error, setError] = useState('');
  const [ops, setOps] = useState<OpsStatus | null>(null);
  const [name, setName] = useState('');
  const [preferred, setPreferred] = useState('');
  const [at, setAt] = useState<Date | null>(null);

  const load = useCallback(async () => {
    if (!api) return;
    try { const [p, a, o] = await Promise.all([api.people(), api.alerts(true), api.overview()]); setPeople(p); setAlerts(a); setOv(o); setAt(new Date()); setError(''); }
    catch (e) { if (e instanceof ApiError && e.status === 401) window.location.href = '/login'; else setError(e instanceof ApiError ? e.message : 'Could not load.'); return; }
    // Whether the system can vouch for "All well". A check that fails in any way only withholds it.
    try { setOps(await api.opsStatus()); } catch { setOps(null); }
  }, [api]);

  useEffect(() => { void load(); const t = setInterval(() => { void load(); }, 30_000); return () => clearInterval(t); }, [load]);

  if (!ready || only) return null;
  const heading = who?.audience === 'family' ? 'Your family' : who?.audience === 'carer' ? 'Your people' : 'Overview';
  const open = alerts.filter((a) => a.status === 'open' || a.status === 'escalating');
  return (
    <>
      <h2>{heading}</h2>
      <p className="muted">{people.length} people · {open.length} alerts waiting for someone · {alerts.length - open.length} acknowledged{at ? ` · live, updated ${timeAgo(at.toISOString())}` : ''}</p>
      {error ? <p className="error">{error}</p> : null}
      {ov ? (
        <div className="grid" data-testid="overview">
          <section className={`card${ov.attention.length > 0 ? ' card-attention' : ''}`} aria-labelledby="attention" data-testid="attention-card">
            <strong id="attention">Needs attention now</strong>
            {ov.attention.length === 0 ? <p className="muted">Nobody, right now.</p> : (
              <ul>{ov.attention.map((x) => <li key={x.person_id}><Link href={`/people/${x.person_id}`}>{x.person_name}</Link>: {x.reasons.join('; ')}</li>)}</ul>
            )}
          </section>
          <section className="card" aria-labelledby="visits">
            <strong id="visits">Visits due or overdue</strong>
            {ov.visits.length === 0 ? <p className="muted">None in the next two hours.</p> : (
              <ul>{ov.visits.map((v) => (
                <li key={v.id}><span className={`pill ${v.state === 'overdue' ? 'urgent' : v.state === 'in_progress' ? 'ok' : 'grey'}`}>{v.state === 'overdue' ? (v.status === 'missed' ? 'did not happen' : 'late') : v.state === 'in_progress' ? 'in progress' : 'due'}</span>{' '}
                  <Link href={`/people/${v.person_id}?tab=visits`}>{v.person_name}</Link> · {v.carer_name || 'carer not chosen'} · {v.planned_start.slice(11, 16)} to {v.planned_end.slice(11, 16)}</li>
              ))}</ul>
            )}
          </section>
          <section className="card" aria-labelledby="awaiting">
            <strong id="awaiting">Alerts awaiting a response</strong>
            {ov.alerts.filter((a) => !isSampleAlert(a)).length === 0 ? <p className="muted">None.</p> : (
              <ul>{ov.alerts.filter((a) => !isSampleAlert(a)).map((a) => (
                <li key={a.id}><span className={`pill ${a.severity}`}>{severityWords(a.severity)}</span>{' '}
                  <Link href={`/people/${a.person_id}?tab=alerts`}>{a.person_name}</Link> · {alertWords({ kind: a.kind } as Alert)} · {timeAgo(a.opened_at)} · {reachWords(a.current_tier)}
                  {a.awaiting_response ? <span className="error"> · nobody has responded</span> : a.arrived ? <span className="muted"> · {a.responder || 'someone'} has arrived</span> : a.follow_up_overdue ? <span className="error"> · {a.responder || 'the responder'} said they were coming and has not arrived</span> : <span className="muted"> · {a.responder || 'someone'} is on the way</span>}
                </li>
              ))}</ul>
            )}
            {ov.alerts.some(isSampleAlert) ? (
              // The seed's sample watch never answers, so its person's alerts pile up; they are seeded data,
              // nobody is in danger, and they are kept out of the list above (the owner, 8 December 2026).
              <p className="muted" data-testid="sample-alerts">{ov.alerts.filter(isSampleAlert).length === 1 ? '1 sample alert' : `${ov.alerts.filter(isSampleAlert).length} sample alerts`} from the seeded sample watch, not shown above: seeded data, nobody is in danger.</p>
            ) : null}
          </section>
          <section className="card" aria-labelledby="stale">
            <strong id="stale">Watches to check</strong>
            {ov.stale_watches.length === 0 ? <p className="muted">Every watch has synced recently.</p> : (
              <ul>{ov.stale_watches.map((w) => <li key={w.device_id}><Link href={`/people/${w.person_id}?tab=health`}>{w.person_name}</Link>: {w.reasons.join(', ')}</li>)}</ul>
            )}
          </section>
        </div>
      ) : null}
      <h3>People being looked after</h3>
      <div className="grid">
        {people.map((p) => {
          const worst = worstOpenAlert(alerts, p.id);
          return (
            <Link key={p.id} href={`/people/${p.id}`} className="card" data-testid={`person-${p.id}`}>
              <strong style={{ fontSize: 17 }}>{p.preferred_name || p.display_name}</strong>
              <div className="muted">{p.display_name} · {timezoneWords(p.timezone)}</div>
              <div style={{ marginTop: 8 }}>
                {worst ? <><span className={`pill ${worst.severity}`}>{severityWords(worst.severity)}</span> {alertWords(worst)} · {timeAgo(worst.opened_at)}</>
                  : (() => {
                    // Never "All well" unless the system can vouch for it: stale watches, reasons to look, a paused
                    // monitor, undelivered messages, or a health check that failed all withhold it.
                    const c = cardStatus(p.id, ov, { dataStale: Boolean(error), monitoringPaused: ops?.monitoring_paused, deliveryProblem: ops?.delivery?.delivery_problem, healthUnknown: ops === null });
                    return <><span className={`pill ${c.pill}`} data-testid={`card-status-${p.id}`}>{c.pill === 'ok' ? 'All well' : c.pill === 'urgent' ? 'Needs a look' : 'Cannot confirm'}</span>{c.pill === 'ok' ? null : <> {c.words.replace(/^[^:]*: /, '')}</>}</>;
                  })()}
              </div>
            </Link>
          );
        })}
      </div>
      {canManage(session) ? (
        <form className="card" onSubmit={async (e) => { e.preventDefault(); if (!api) return; await api.createPerson({ display_name: name, preferred_name: preferred, timezone: 'Europe/London' }); setName(''); setPreferred(''); await load(); }}>
          <strong>Add a person</strong>
          <div className="row" style={{ marginTop: 8 }}>
            <input placeholder="Full name" value={name} onChange={(e) => setName(e.target.value)} required aria-label="Full name" />
            <input placeholder="Preferred name" value={preferred} onChange={(e) => setPreferred(e.target.value)} aria-label="Preferred name" />
            <button type="submit" disabled={!name}>Add</button>
          </div>
        </form>
      ) : null}
    </>
  );
}
