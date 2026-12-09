import type { Alert } from '../api/types';

/** What the home screen knows about the last check-in (GET /people/{id}/status). */
export interface LastCheckin { question_kind: string; status: string; scheduled_at: string; answer_summary: string }

/** "4:05 pm" in the person's own time zone; falls back to the phone's zone when the zone is unknown to the device. */
export function clockWords(iso: string, timezone?: string, locale = 'en-GB'): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const opts: Intl.DateTimeFormatOptions = { hour: 'numeric', minute: '2-digit', hour12: true };
  try { return new Intl.DateTimeFormat(locale, { ...opts, timeZone: timezone }).format(d).toLowerCase(); }
  catch { return new Intl.DateTimeFormat(locale, opts).format(d).toLowerCase(); }
}

/**
 * The one calm line a family member reads first (docs/design/UI.md): true, short, and never "all is
 * well" when it is not. An open alert is named (the banner above says whether it needs someone); a
 * check-in with no answer is said; otherwise all is well, with the time of the last check-in.
 */
export function calmLine(alerts: Alert[], last: LastCheckin | null | undefined, timezone?: string): string {
  const open = alerts.filter((a) => a.status !== 'resolved' && a.status !== 'cancelled');
  if (open.length > 0) return open.length === 1 ? 'One alert is open' : `${open.length} alerts are open`;
  if (!last) return 'All is well · no check-in yet';
  const at = clockWords(last.scheduled_at, timezone);
  if (last.status === 'missed' || last.status === 'escalated') return `No answer to the ${at} check-in`;
  if (last.status === 'asked' || last.status === 'repeated') return `IRA is asking now · ${at} check-in`;
  if (last.status === 'answered') return `All is well · last check-in ${at}`;
  return `All is well · next check-in ${at}`;
}
