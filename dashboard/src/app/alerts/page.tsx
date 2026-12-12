'use client';

import { useCallback, useEffect, useState } from 'react';
import { AlertCard } from '@/components/AlertCard';
import { useApi } from '@/components/useApi';
import { ApiError } from '@/lib/api';
import type { Alert, Person } from '@/lib/types';
import { sortAlerts } from '@/lib/view';

/** Show a page of HTML the signed-in request fetched, in a new tab. */
function openHtml(html: string) {
  const url = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
  const tab = window.open(url, '_blank', 'noopener');
  if (!tab) window.location.assign(url);
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export default function AlertsPage() {
  const { api, ready } = useApi();
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [people, setPeople] = useState<Person[]>([]);
  const [openOnly, setOpenOnly] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (!api) return;
    try { const [a, p] = await Promise.all([api.alerts(openOnly), api.people(true)]); setAlerts(a); setPeople(p); setError(''); }
    catch (e) { setError(e instanceof ApiError ? e.message : 'Could not load.'); }
  }, [api, openOnly]);
  useEffect(() => { void load(); const t = setInterval(() => { void load(); }, 30_000); return () => clearInterval(t); }, [load]);

  if (!ready) return null;
  const nameOf = (id: string) => people.find((p) => p.id === id)?.display_name ?? 'unknown person';
  const act = async (fn: () => Promise<unknown>) => { setBusy(true); try { await fn(); await load(); } catch (e) { setError(e instanceof ApiError ? e.message : 'Failed.'); } finally { setBusy(false); } };
  // The report is the server's own page, fetched with the sign-in and opened in a new tab from a
  // blob: a plain link would carry no token. The tab is the family's to print or save.
  const report = async (a: Alert) => {
    setBusy(true);
    try { const html = await api!.incidentReport(a.id); openHtml(html); }
    catch (e) { setError(e instanceof ApiError ? e.message : 'Could not open the incident report.'); }
    finally { setBusy(false); }
  };
  return (
    <>
      <h2>Alerts</h2>
      <p className="row"><label><input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} /> open and escalating only</label></p>
      {error ? <p className="error">{error}</p> : null}
      {sortAlerts(alerts).map((a) => (
        <AlertCard key={a.id} alert={a} personName={nameOf(a.person_id)} person={people.find((p) => p.id === a.person_id)} busy={busy}
          onAccessNotes={(x) => api!.accessNotes(x.id)}
          onAcknowledge={(x) => { void act(() => api!.acknowledge(x.id, 'from the dashboard')); }}
          onArrived={(x) => { void act(() => api!.acknowledge(x.id, 'from the dashboard', 'arrived')); }}
          onResolve={(x, outcome, resolution) => { void act(() => api!.resolve(x.id, resolution, outcome)); }}
          onIncidentReport={(x) => { void report(x); }} />
      ))}
      {alerts.length === 0 ? <p className="muted">No alerts.</p> : null}
    </>
  );
}
