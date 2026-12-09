'use client';

import { useCallback } from 'react';
import { OperatorPage } from '@/components/Operator';
import type { Api } from '@/lib/api';
import { when } from '@/lib/deviceAdmin';
import { bytesWords, rolloutWords, type Updates } from '@/lib/operator';

/** App versions in use across the fleet and the watch OS releases (care/ota.py) with their rollout (D-137). */
export default function UpdatesPage() {
  const load = useCallback((api: Api) => api.operatorUpdates(), []);
  return (
    <OperatorPage title="Updates" intro="Which app versions the watches run, and the watch OS releases with their rollout. Releases are changed by the release process, not here." load={load}>
      {(u: Updates) => (
        <div className="grid">
          <section className="card" aria-labelledby="versions-title">
            <h3 id="versions-title">App versions in use</h3>
            {u.versions_in_use.length === 0 ? <p className="muted" data-testid="no-versions">No watch has reported a version yet.</p> : (
              <table data-testid="versions">
                <thead><tr><th>Platform</th><th>Version</th><th>Watches</th></tr></thead>
                <tbody>{u.versions_in_use.map((v) => <tr key={`${v.platform}-${v.app_version}`}><td>{v.platform}</td><td>{v.app_version || <span className="muted">unknown</span>}</td><td>{v.watches}</td></tr>)}</tbody>
              </table>
            )}
          </section>
          <section className="card" aria-labelledby="releases-title">
            <h3 id="releases-title">Watch OS releases</h3>
            {u.os_releases.length === 0 ? <p className="muted" data-testid="no-releases">No release has been published.</p> : (
              <table data-testid="releases">
                <thead><tr><th>Version</th><th>Rollout</th><th>Size</th><th>Published</th><th>Notes</th></tr></thead>
                <tbody>{u.os_releases.map((r) => <tr key={r.id}><td>{r.version}</td><td><span className={`pill ${r.withdrawn ? 'grey' : 'ok'}`}>{rolloutWords(r)}</span></td><td>{bytesWords(r.payload_size)}</td><td>{when(r.published_at)}</td><td className="muted">{r.notes}</td></tr>)}</tbody>
              </table>
            )}
          </section>
        </div>
      )}
    </OperatorPage>
  );
}
