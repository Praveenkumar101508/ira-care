'use client';
import { useState } from 'react';

/**
 * Pairs the watch that shows a short code (like K7P-4QX) with this person: the watch asks the
 * server for the code and pairs itself once it has been typed here (server: care/watch_codes.py).
 * Nobody types anything on the watch. `onClaim` rejects with the server's reason, shown as it is.
 */
export function WatchCodeForm({ onClaim }: { onClaim: (code: string) => Promise<unknown> }) {
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState('');
  // Six letters and digits, typed with or without the dash or spaces.
  const ready = code.replace(/[\s-]/g, '').length === 6;

  const submit = async () => {
    setBusy(true); setError(''); setDone(false);
    try {
      await onClaim(code.trim());
      setDone(true); setCode('');
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={(e) => { e.preventDefault(); if (ready && !busy) void submit(); }} style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
      <label htmlFor="watch-code">Code shown on the watch</label>
      <input id="watch-code" value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); setDone(false); }}
        placeholder="K7P-4QX" autoComplete="off" autoCapitalize="characters" spellCheck={false} maxLength={12}
        style={{ fontSize: 18, letterSpacing: 2, width: 140 }} />
      <button type="submit" disabled={!ready || busy}>{busy ? 'Pairing…' : 'Pair this watch'}</button>
      {done ? <span role="status">Done. The watch pairs itself within a few seconds.</span> : null}
      {error ? <span role="alert">{error}</span> : null}
    </form>
  );
}
