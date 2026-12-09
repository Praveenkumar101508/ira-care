'use client';

import { useCallback } from 'react';
import { Count, OperatorPage } from '@/components/Operator';
import type { Api } from '@/lib/api';
import { when } from '@/lib/deviceAdmin';
import { WATCH_STATUS_WORDS, watchTone, watchTrouble, words, type Fleet } from '@/lib/operator';

/** Every watch across every organisation, trouble first; no person (D-137). */
export default function FleetPage() {
  const load = useCallback((api: Api) => api.operatorFleet(), []);
  return (
    <OperatorPage title="Watch fleet" intro="Every watch with its care team, model, app version, last sync and battery. Watches in trouble come first." load={load}>
      {(f: Fleet) => (
        <>
          <div className="row" data-testid="fleet-summary">
            <Count label="Watches" value={f.summary.watches} />
            <Count label="Paired" value={f.summary.paired} tone="ok" />
            <Count label="Waiting to pair" value={f.summary.pending} tone="grey" />
            <Count label="Not synced" value={f.summary.not_synced} tone={f.summary.not_synced ? 'urgent' : 'ok'} />
            <Count label="Pairing code expired" value={f.summary.pairing_expired} tone={f.summary.pairing_expired ? 'urgent' : 'ok'} />
            <Count label="Battery low" value={f.summary.low_battery} tone={f.summary.low_battery ? 'urgent' : 'ok'} />
          </div>
          {f.watches.length === 0 ? <p className="muted" data-testid="no-watches">No watch has been set up in any organisation yet.</p> : (
            <table data-testid="fleet">
              <thead><tr><th>Organisation</th><th>Care team</th><th>Watch</th><th>App version</th><th>State</th><th>Last sync</th><th>Battery</th><th>Trouble</th></tr></thead>
              <tbody>
                {f.watches.map((w) => (
                  <tr key={w.device_id}>
                    <td>{w.organisation}</td>
                    <td>{w.care_team}</td>
                    <td>{w.model || 'Unknown model'}<span className="muted"> · {w.platform}</span></td>
                    <td>{w.app_version || <span className="muted">unknown</span>}</td>
                    <td><span className={`pill ${watchTone(w)}`}>{words(WATCH_STATUS_WORDS, w.status)}</span></td>
                    <td>{w.last_sync_at ? when(w.last_sync_at) : <span className="muted">never</span>}</td>
                    <td>{w.battery_percent === null ? <span className="muted">unknown</span> : `${w.battery_percent} %`}{w.on_wrist === false ? <span className="muted"> · off the wrist</span> : null}</td>
                    <td>{watchTrouble(w) || <span className="muted">none</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </OperatorPage>
  );
}
