'use client';

import { useState } from 'react';
import { OperatorGate, OperatorNav, OrganisationCard } from '@/components/Operator';
import { ApiError, type Api } from '@/lib/api';
import { MIN_REASON, lookupProblems, type Lookup } from '@/lib/operator';

function SupportForm({ api }: { api: Api }) {
  const [query, setQuery] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<Lookup | null>(null);
  const problems = lookupProblems(query, reason);
  const go = async () => {
    setBusy(true); setError('');
    try { setResult(await api.operatorLookup(query.trim(), reason.trim())); }
    catch (e) { setError(e instanceof ApiError ? e.message : 'The lookup could not be made.'); }
    finally { setBusy(false); }
  };
  return (
    <>
      <form className="card" onSubmit={(e) => { e.preventDefault(); if (!problems.length && !busy) void go(); }} aria-labelledby="lookup-title">
        <h3 id="lookup-title">Find an organisation</h3>
        <div style={{ display: 'grid', gap: 12, maxWidth: 560 }}>
          <label htmlFor="lookup-query" style={{ display: 'grid', gap: 4 }}>Organisation name, or a member&rsquo;s e-mail address
            <input id="lookup-query" data-testid="lookup-query" value={query} onChange={(e) => setQuery(e.target.value)} autoComplete="off" /></label>
          <label htmlFor="lookup-reason" style={{ display: 'grid', gap: 4 }}>Why you are looking (recorded with your name; at least {MIN_REASON} characters)
            <input id="lookup-reason" data-testid="lookup-reason" value={reason} onChange={(e) => setReason(e.target.value)} autoComplete="off" /></label>
        </div>
        {problems.length && (query || reason) ? <ul className="muted" data-testid="lookup-problems">{problems.map((p) => <li key={p}>{p}</li>)}</ul> : null}
        <button type="submit" className="ok" data-testid="lookup-go" disabled={busy || problems.length > 0}>{busy ? 'Looking…' : 'Look up'}</button>
      </form>
      {error ? <p className="error" role="alert" data-testid="lookup-error">{error}</p> : null}
      {result ? (
        <section aria-live="polite" data-testid="lookup-result">
          <p className="muted">{result.matches.length === 0 ? 'No organisation matches.' : `${result.matches.length} ${result.matches.length === 1 ? 'organisation matches' : 'organisations match'}. This lookup has been recorded.`}</p>
          {result.matches.map((o) => <OrganisationCard key={o.tenant_id} o={o} />)}
        </section>
      ) : null}
    </>
  );
}

/** Support: find an organisation with a recorded reason; view only, numbers only (D-137). */
export default function SupportPage() {
  return (
    <OperatorGate>
      {(api) => (
        <section aria-labelledby="operator-title">
          <h2 id="operator-title">Support</h2>
          <OperatorNav />
          <p className="muted">Find a care home or family by its name or by a member&rsquo;s e-mail address. Every lookup is recorded with your name and your reason. Nothing can be changed from here, and no person&rsquo;s record is shown.</p>
          <SupportForm api={api} />
        </section>
      )}
    </OperatorGate>
  );
}
