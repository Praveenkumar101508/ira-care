'use client';

import { useCallback } from 'react';
import { Count, OperatorPage } from '@/components/Operator';
import type { Api } from '@/lib/api';
import { when } from '@/lib/deviceAdmin';
import { JOB_WORDS, healthLine, healthTone, modelWords, words, type Health } from '@/lib/operator';

/** The service as a whole: database, message store, jobs, help alerts by age, deliveries, providers (D-137). */
export default function HealthPage() {
  const load = useCallback((api: Api) => api.operatorHealth(), []);
  return (
    <OperatorPage title="Service health" intro="Whether the service is up and the care jobs are running, across every organisation." load={load}>
      {(h: Health) => (
        <>
          <p className={`card ${healthTone(h) === 'ok' ? '' : 'error'}`} role="status" data-testid="health-line">{healthLine(h)}</p>
          <div className="row">
            <Count label="Database" value={h.database.ok ? `${h.database.latency_ms} ms` : 'Down'} tone={h.database.ok ? 'ok' : 'sos'} />
            <Count label="Message store" value={h.redis.ok ? `${h.redis.latency_ms} ms` : 'Not answering'} tone={h.redis.ok ? 'ok' : 'urgent'} />
            <Count label="Open alerts" value={h.alerts.open} tone={h.alerts.open ? 'urgent' : 'ok'} />
            <Count label="Messages queued too long" value={h.delivery.queued_overdue} tone={h.delivery.queued_overdue ? 'urgent' : 'ok'} />
            <Count label="Messages failed (last hour)" value={h.delivery.failed_recent} tone={h.delivery.failed_recent ? 'urgent' : 'ok'} />
          </div>
          <div className="grid">
            <section className="card" aria-labelledby="jobs-title">
              <h3 id="jobs-title">The care jobs</h3>
              <table data-testid="jobs">
                <thead><tr><th>Job</th><th>Last run</th><th>State</th></tr></thead>
                <tbody>
                  {Object.entries(h.jobs).map(([job, j]) => (
                    <tr key={job}><td>{words(JOB_WORDS, job)}</td><td>{j.last_run_at ? when(j.last_run_at) : <span className="muted">never</span>}</td>
                      <td><span className={`pill ${j.stale ? 'sos' : 'ok'}`}>{j.stale ? 'Stale' : 'Running'}</span></td></tr>
                  ))}
                </tbody>
              </table>
              <p className="muted">A job is stale after {Math.round(h.stale_after_s / 60)} minutes without a pass.</p>
            </section>
            <section className="card" aria-labelledby="sos-title">
              <h3 id="sos-title">Open help alerts by age</h3>
              <table data-testid="sos-ages">
                <tbody>
                  {Object.entries(h.alerts.open_sos_by_age).map(([age, n]) => (
                    <tr key={age}><td>{age}</td><td><strong style={{ color: n ? 'var(--sos-text)' : undefined }}>{n}</strong></td></tr>
                  ))}
                </tbody>
              </table>
            </section>
            <section className="card" aria-labelledby="providers-title">
              <h3 id="providers-title">Delivery providers</h3>
              <p>Texts and calls: <strong>{h.providers.messages}</strong></p>
              <p>Monitoring centre: <strong>{h.providers.monitoring_centre}</strong></p>
              <p className="muted">Read from {h.care_teams_read} care {h.care_teams_read === 1 ? 'team' : 'teams'} in {h.organisations} {h.organisations === 1 ? 'organisation' : 'organisations'}.</p>
            </section>
            <section className="card" aria-labelledby="errors-title">
              <h3 id="errors-title">Error rates</h3>
              <p className="muted" data-testid="error-rates">{h.error_rates.measured ? "Measured." : `Not measured. ${h.error_rates.why}`}</p>
            </section>
            <section className={`card ${h.model.down ? 'error' : ''}`} aria-labelledby="model-title">
              <h3 id="model-title">The conversation model</h3>
              <p data-testid="model-health"><span className={`pill ${h.model.down ? 'sos' : h.model.state === 'failing' ? 'urgent' : 'ok'}`}>{h.model.down ? 'Down' : h.model.state === 'failing' ? 'Failing' : h.model.state === 'answering' ? 'Answering' : h.model.state === 'off' ? 'Off' : 'Quiet'}</span> {modelWords(h.model)}</p>
              <p className="muted">Down means {h.model.down_after_calls} failed calls in a row over at least {h.model.down_after_minutes} minutes. Every question and reply has set wording to fall back on, so a model outage never stops a check-in or an alert.</p>
              <h4>This month&apos;s calls ({h.model_usage.month})</h4>
              {h.model_usage.by_organisation.length === 0 ? <p className="muted">No organisations.</p> : (
                <table data-testid="model-usage">
                  <thead><tr><th>Organisation</th><th>Calls</th><th>Failed</th><th>Model seconds</th><th>People</th></tr></thead>
                  <tbody>
                    {h.model_usage.by_organisation.map((u) => (
                      <tr key={u.tenant_id}><td>{u.organisation}</td><td>{u.calls}</td><td>{u.failed}</td><td>{u.seconds}</td><td>{u.people}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
              <p className="muted">Counts only; no price is set here. What a month costs to serve is the founders&apos; figure to put against these.</p>
            </section>
          </div>
        </>
      )}
    </OperatorPage>
  );
}
