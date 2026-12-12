'use client';
import { useState } from 'react';
import type { AccessSummary, ConsentAuthority, ConsentRecordBody } from '@/lib/types';
import { timeAgo } from '@/lib/view';
import { authorityWords, roleWords } from '@/lib/words';

/**
 * Who can see a person, in plain words, and the way to take access away (R33, R42, D-157). Everything
 * here comes from `GET /people/{id}/access-summary`; the server writes the access-log row. Taking
 * access away is two steps: the button, then a confirmation that names the person, so a slip of the
 * hand removes nobody. Consent to monitoring is recorded and withdrawn here too: without a current
 * record the server refuses to pair a watch, and withdrawing it pauses the person's monitoring.
 */
type Pending =
  | { kind: 'remove'; id: string; name: string }
  | { kind: 'withdraw'; id: string; name: string };

const AUTHORITY_CHOICES: { value: ConsentAuthority; label: string }[] = [
  { value: 'person', label: 'the person themself' },
  { value: 'lasting_power_of_attorney', label: 'their attorney under a Lasting Power of Attorney (health and welfare)' },
  { value: 'court_deputy', label: 'their court-appointed deputy' },
  { value: 'other_legal_representative', label: 'another legal representative' },
];

export function WhoCanSee({ summary, manage, busy, onRemoveMember, onWithdrawConsent, onRecordConsent }: {
  summary: AccessSummary | null;
  manage: boolean;
  busy: boolean;
  onRemoveMember: (memberId: string) => Promise<unknown>;
  onWithdrawConsent: (consentId: string) => Promise<unknown>;
  onRecordConsent: (body: ConsentRecordBody) => Promise<unknown>;
}) {
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState('');
  if (!summary) return <div className="card"><p className="muted">Working out who can see this person…</p></div>;
  const name = summary.person.preferred_name || summary.person.display_name;
  const consent = summary.monitoring_consent;
  const go = async (fn: () => Promise<unknown>) => {
    setError('');
    try { await fn(); setPending(null); } catch (e) { setError(e instanceof Error ? e.message : 'That did not work.'); }
  };
  return (
    <div className="card" data-testid="who-can-see">
      <strong>Who can see {name}</strong>
      <p data-testid="access-summary-line">{summary.summary}</p>
      <ul>
        {summary.circle.map((m) => (
          <li key={m.member_id} data-testid={`sees-${m.member_id}`}>
            {m.words} <span className="muted">({roleWords(m.role)}; {m.account})</span>
            {manage && m.active && pending === null ? (
              <> <button type="button" disabled={busy} onClick={() => setPending({ kind: 'remove', id: m.member_id, name: m.display_name })}>Remove access</button></>
            ) : null}
          </li>
        ))}
        {summary.staff.map((s) => <li key={s.user_id}>{s.words}</li>)}
      </ul>
      {summary.circle.length === 0 ? <p className="muted">Nobody is in {name}&apos;s care circle yet.</p> : null}
      <p className="muted">{summary.staff_roles_words.join(' ')}</p>

      <p data-testid="monitoring-consent">
        {consent?.current
          ? <>Consent to monitoring given by {authorityWords(consent)}{consent.granted_by_name ? `, ${consent.granted_by_name}` : ''}, {timeAgo(consent.recorded_at)}.
            {manage && pending === null ? <> <button type="button" disabled={busy} onClick={() => setPending({ kind: 'withdraw', id: consent.consent_id, name })}>Withdraw consent to monitoring</button></> : null}</>
          : <>{consent ? `Consent to monitoring was withdrawn ${timeAgo(consent.revoked_at)}.` : 'No consent to monitoring is recorded.'} A watch cannot be paired until the person, or whoever may decide for them, agrees and it is recorded here.</>}
      </p>

      {pending ? (
        <div role="alertdialog" aria-labelledby="confirm-words" className="card" data-testid="confirm" style={{ borderColor: 'var(--urgent)' }}>
          <p id="confirm-words">
            {pending.kind === 'remove'
              ? <>Remove {pending.name}&apos;s access to {name}? They will no longer see alerts or summaries and will not be called. This is written in the access log.</>
              : <>Withdraw {name}&apos;s consent to monitoring? Monitoring is paused at once, the circle is told, and no watch can be paired until consent is recorded again.</>}
          </p>
          <div className="row">
            <button type="button" disabled={busy} data-testid="confirm-yes" onClick={() => { void go(() => (pending.kind === 'remove' ? onRemoveMember(pending.id) : onWithdrawConsent(pending.id))); }}>
              {pending.kind === 'remove' ? 'Yes, remove access' : 'Yes, withdraw consent'}
            </button>
            <button type="button" onClick={() => { setPending(null); setError(''); }}>Keep things as they are</button>
          </div>
        </div>
      ) : null}
      {error ? <p className="error" role="alert">{error}</p> : null}

      {manage && !consent?.current ? <RecordMonitoringConsent name={name} busy={busy} onRecord={(b) => go(() => onRecordConsent(b))} /> : null}
    </div>
  );
}

function RecordMonitoringConsent({ name, busy, onRecord }: { name: string; busy: boolean; onRecord: (body: ConsentRecordBody) => Promise<unknown> }) {
  const [authority, setAuthority] = useState<ConsentAuthority>('person');
  const [who, setWho] = useState('');
  const [reference, setReference] = useState('');
  const [agreed, setAgreed] = useState(false);
  return (
    <form data-testid="record-monitoring" style={{ marginTop: 10 }} onSubmit={(e) => {
      e.preventDefault();
      void onRecord({ kind: 'monitoring', granted: true, granted_by: authority === 'person' ? 'person' : 'legal_representative', granted_by_name: who, authority, authority_reference: reference });
    }}>
      <strong>Record consent to monitoring</strong>
      <p className="muted">The watch collects readings, asks questions and raises alerts. Record who agreed to that, with them present.</p>
      <label style={{ display: 'block' }}>Who agreed{' '}
        <select aria-label="Who agreed" value={authority} onChange={(e) => setAuthority(e.target.value as ConsentAuthority)}>
          {AUTHORITY_CHOICES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
      </label>
      <label style={{ display: 'block' }}>Their name{' '}
        <input aria-label="Name of who agreed" value={who} onChange={(e) => setWho(e.target.value)} maxLength={80} placeholder={authority === 'person' ? name : 'their name'} />
      </label>
      {authority !== 'person' ? (
        <label style={{ display: 'block' }}>Document reference (a registration or order number only){' '}
          <input aria-label="Document reference" value={reference} onChange={(e) => setReference(e.target.value)} maxLength={120} />
        </label>
      ) : null}
      <label style={{ display: 'block' }}><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} /> They agreed, with me, today.</label>
      <button type="submit" disabled={busy || !agreed}>Record consent to monitoring</button>
    </form>
  );
}
