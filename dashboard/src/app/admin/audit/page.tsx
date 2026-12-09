'use client';

import { useCallback } from 'react';
import { OperatorPage } from '@/components/Operator';
import type { Api } from '@/lib/api';
import { when } from '@/lib/deviceAdmin';
import { auditLine, type AuditEntry } from '@/lib/operator';

/** What every operator looked at, newest first (D-137). */
export default function AuditPage() {
  const load = useCallback((api: Api) => api.operatorAudit(), []);
  return (
    <OperatorPage title="Operator audit" intro="Every page an operator opened and every lookup made, newest first. Rows cannot be changed or removed." load={load}>
      {(entries: AuditEntry[]) => entries.length === 0 ? <p className="muted" data-testid="no-audit">Nothing has been recorded yet.</p> : (
        <table data-testid="audit">
          <thead><tr><th>When</th><th>Who</th><th>What</th><th>Reason</th><th>Organisations touched</th></tr></thead>
          <tbody>{entries.map((e) => <tr key={e.id}><td>{when(e.at)}</td><td>{e.operator_email || <span className="muted">account removed</span>}</td><td>{auditLine(e)}</td><td>{e.reason || <span className="muted">page view</span>}</td><td>{e.organisations}</td></tr>)}</tbody>
        </table>
      )}
    </OperatorPage>
  );
}
