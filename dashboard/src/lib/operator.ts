import { when } from '@/lib/deviceAdmin';
/** The operator console (docs/design/ADMIN_CONSOLE.md, D-137): the shapes the server answers with
 *  and the words the screens use, with no browser in them so they can be tested on their own.
 *
 *  An operator is an account with the deployment-administrator grant (lib/deviceAdmin.ts). The
 *  pages ask the server once whether the signed-in account holds it and show nothing else when it
 *  does not. Everything here is numbers, states and times: never a person. */

export interface TeamNumbers {
  workspace_id: string; name: string; status: string; error?: string;
  people?: { active: number; total: number };
  watches?: { paired: number; pending: number; revoked: number; not_synced: number; pairing_expired: number };
  staff?: Record<string, number>;
  alerts?: { open: number; open_sos: number };
}
export interface Plan { plan_id: string; name: string; status: string; period_end: string | null }
export interface Organisation {
  tenant_id: string; name: string; slug: string; edition: string; status: string; created_at: string | null;
  plan: Plan | null; workspaces: TeamNumbers[]; error?: string;
}
export interface Organisations { organisations: Organisation[]; totals: { organisations: number; care_teams: number; people_active: number; watches_paired: number; open_alerts: number }; checked_at: string }

export interface FleetWatch {
  device_id: string; organisation: string; care_team: string; platform: string; model: string; status: string; app_version: string;
  paired_at: string | null; last_seen_at: string | null; last_sync_at: string | null; battery_percent: number | null; on_wrist: boolean | null;
  background_sensor_permission: boolean | null; not_synced: boolean; pairing_expired: boolean;
}
/** The release-health view (care/release_health.py, D-165): the paired watches by platform and app
 *  version, when each version was first seen, how many of its watches are silent and how many went
 *  silent soon after first reporting it. `new_version_silent_watches` is the signal to halt a rollout. */
export interface ReleaseVersion { platform: string; app_version: string; watches: number; first_seen: string | null; silent: number; silent_after_update: number }
export interface ReleaseHealth { versions: ReleaseVersion[]; new_version_silent_watches: boolean; silent_threshold?: number; silent_window_s?: number; error?: string; checked_at: string }
export interface Fleet { watches: FleetWatch[]; summary: { watches: number; paired: number; pending: number; revoked: number; not_synced: number; pairing_expired: number; low_battery: number }; release_health?: ReleaseHealth; checked_at: string }

export interface Health {
  checked_at: string;
  database: { ok: boolean; latency_ms: number };
  redis: { ok: boolean; latency_ms?: number; error?: string };
  jobs: Record<string, { last_run_at: string | null; age_s: number | null; stale: boolean }>;
  monitoring_paused: boolean; stale_after_s: number;
  alerts: { open: number; open_sos_by_age: Record<string, number> };
  delivery: { queued_overdue: number; failed_recent: number; delivery_problem: boolean };
  providers: { messages: string; monitoring_centre: string };
  error_rates: { measured: boolean; why: string };
  /** The conversation model as the API process has seen it (D-162): off, no calls yet, answering, failing or down. */
  model: { name: string; state: string; down: boolean; consecutive_failures: number; last_ok_at: string | null; failing_since: string | null; down_after_minutes: number; down_after_calls: number };
  /** Each organisation's month of model calls: what a price has to cover (R46). */
  model_usage: { month: string; by_organisation: ModelUsage[] };
  care_teams_read: number; organisations: number;
}
export interface ModelUsage { organisation: string; tenant_id: string; calls: number; failed: number; seconds: number; chars_in: number; chars_out: number; people: number }
export interface Release { id: string; version: string; rollback_index: number; rollout_percent: number; withdrawn: boolean; notes: string; published_at: string; payload_size: number }
export interface Updates { checked_at: string; versions_in_use: { platform: string; app_version: string; watches: number }[]; release_health?: ReleaseHealth; os_releases: Release[] }
export interface Lookup { matches: Organisation[]; count: number; checked_at: string }
export interface AuditEntry { id: string; operator_user_id: string; operator_email: string; page: string; action: string; reason: string; with_query: boolean; organisations: number; detail: Record<string, unknown>; at: string }

/** The server asks for at least ten characters of reason (care/schemas.py SupportLookup). */
export const MIN_REASON = 10;
export const MIN_QUERY = 2;

export const PAGE_WORDS: Record<string, string> = {
  organisations: 'Organisations', fleet: 'Watch fleet', health: 'Service health', updates: 'Updates', support: 'Support', audit: 'Audit',
};
export const PAGE_PATHS: Record<string, string> = {
  organisations: '/admin/organisations', fleet: '/admin/fleet', health: '/admin/health', updates: '/admin/updates', support: '/admin/support', audit: '/admin/audit',
};
export const PAGE_ORDER = ['organisations', 'fleet', 'health', 'updates', 'support', 'audit'];

export const WATCH_STATUS_WORDS: Record<string, string> = { paired: 'Paired', pending: 'Waiting to pair', revoked: 'Unpaired' };
export const PLAN_STATUS_WORDS: Record<string, string> = { trialing: 'Trial', active: 'Active', past_due: 'Payment overdue', canceled: 'Cancelled' };
export const ORG_STATUS_WORDS: Record<string, string> = { active: 'Active', suspended: 'Suspended', archived: 'Archived', deleted: 'Deleted' };
export const EDITION_WORDS: Record<string, string> = { cloud: 'Cloud', private: 'Private' };
export const ROLE_WORDS: Record<string, string> = { workspace_admin: 'care managers', member: 'carers and family', viewer: 'viewers' };
const ROLE_WORDS_ONE: Record<string, string> = { workspace_admin: 'care manager', member: 'carer or family member', viewer: 'viewer' };
export const JOB_WORDS: Record<string, string> = { care_checkins: 'Check-ins', care_monitoring: 'Monitoring and alerts' };
export const ACTION_WORDS: Record<string, string> = { view: 'looked at', lookup: 'looked up' };

export function words(table: Record<string, string>, key: string | null | undefined): string {
  if (!key) return 'Unknown';
  return table[key] ?? key.replace(/_/g, ' ');
}

/** What a watch row says is wrong, in one phrase, or '' when nothing is. */
export function watchTrouble(w: FleetWatch): string {
  if (w.pairing_expired) return 'Pairing code expired, never paired';
  const out: string[] = [];
  if (w.not_synced) out.push(w.last_sync_at ? 'Not synced for a long time' : 'Never synced');
  if (w.status === 'paired' && w.battery_percent !== null && w.battery_percent <= 20) out.push('battery low');
  if (w.status === 'paired' && w.background_sensor_permission === false) out.push('body sensors not allowed in the background');
  const line = out.join('; ');
  return line.charAt(0).toUpperCase() + line.slice(1);
}

export function watchTone(w: FleetWatch): 'sos' | 'urgent' | 'ok' | 'grey' {
  if (w.status === 'revoked') return 'grey';
  if (w.pairing_expired || w.not_synced) return 'urgent';
  if (w.status === 'pending') return 'grey';
  return 'ok';
}

export function teamLine(t: TeamNumbers): string {
  if (t.error) return t.error;
  const p = t.people?.active ?? 0, w = t.watches?.paired ?? 0, a = t.alerts?.open ?? 0;
  const parts = [`${p} ${p === 1 ? 'person' : 'people'}`, `${w} ${w === 1 ? 'watch' : 'watches'} paired`];
  if (t.watches?.not_synced) parts.push(`${t.watches.not_synced} not synced`);
  parts.push(a === 0 ? 'no open alerts' : `${a} open ${a === 1 ? 'alert' : 'alerts'}`);
  return parts.join(' · ');
}

export function staffLine(staff: Record<string, number> | undefined): string {
  if (!staff || Object.keys(staff).length === 0) return 'No staff yet';
  return Object.entries(staff).map(([role, n]) => `${n} ${n === 1 ? words(ROLE_WORDS_ONE, role) : words(ROLE_WORDS, role)}`).join(', ');
}

export function planLine(plan: Plan | null): string {
  if (!plan) return 'No plan recorded';
  return `${plan.name} · ${words(PLAN_STATUS_WORDS, plan.status)}`;
}

export function healthTone(h: Health): 'ok' | 'urgent' | 'sos' {
  if (!h.database.ok || h.monitoring_paused) return 'sos';
  if (!h.redis.ok || h.delivery.delivery_problem || Object.values(h.alerts.open_sos_by_age).some((n) => n > 0) || h.model?.down) return 'urgent';
  return 'ok';
}

export function healthLine(h: Health): string {
  const t = healthTone(h);
  if (t === 'ok') return 'All well: the service, the jobs and deliveries are running.';
  if (h.monitoring_paused) return 'Monitoring paused: the care jobs have not run recently.';
  if (!h.redis.ok) return 'The message store is not answering.';
  if (h.delivery.delivery_problem) return 'Some alert messages are queued or failed.';
  if (h.model?.down) return 'The conversation model is down: questions and replies are coming from the set wording.';
  return 'Help alerts are open; see the ages below.';
}

/** The model's state in plain words (D-162). Templates are a chosen mode, not a failure. */
export function modelWords(m: Health['model']): string {
  switch (m.state) {
    case 'off': return 'Off by choice: set questions and replies only.';
    case 'no calls yet': return `${m.name}: no calls yet since this process started.`;
    case 'answering': return `${m.name}: answering.`;
    case 'failing': return `${m.name}: the last ${m.consecutive_failures} ${m.consecutive_failures === 1 ? 'call' : 'calls'} failed; set wording is being used meanwhile.`;
    case 'down': return `${m.name}: down. ${m.consecutive_failures} calls in a row have failed since ${m.failing_since ? when(m.failing_since) : 'the first call'}; the on-call contact has been paged. People still get set questions and replies.`;
    default: return `${m.name}: ${m.state}.`;
  }
}

export function rolloutWords(r: Release): string {
  if (r.withdrawn) return 'Withdrawn';
  if (r.rollout_percent === 0) return 'Published to nobody yet';
  if (r.rollout_percent === 100) return 'Offered to every watch';
  return `Offered to ${r.rollout_percent}% of watches`;
}

export function bytesWords(n: number): string {
  if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(1)} GB`;
  if (n >= 1_000_000) return `${Math.round(n / 1_000_000)} MB`;
  return `${Math.round(n / 1000)} kB`;
}

/** What is wrong with a support lookup before it is sent, or [] when it may go. */
export function lookupProblems(query: string, reason: string): string[] {
  const out: string[] = [];
  if (query.trim().length < MIN_QUERY) out.push('Type at least two characters of a name or an e-mail address.');
  if (reason.trim().length < MIN_REASON) out.push(`Say why you are looking, in at least ${MIN_REASON} characters. It is recorded.`);
  return out;
}

export function auditLine(e: AuditEntry): string {
  const what = e.action === 'lookup' ? `looked up ${e.organisations === 1 ? 'one organisation' : `${e.organisations} organisations`}` : `looked at ${words(PAGE_WORDS, e.page)}`;
  return e.reason ? `${what}: ${e.reason}` : what;
}

/** The release-health line: the words the Updates page shows above the table. */
export function releaseHealthWords(r: ReleaseHealth | undefined): { tone: 'ok' | 'urgent' | 'grey'; line: string } {
  if (!r) return { tone: 'grey', line: 'Release health is not available.' };
  if (r.error) return { tone: 'grey', line: 'Release health could not be read this time.' };
  const bad = r.versions.filter((v) => v.silent_after_update > (r.silent_threshold ?? 2));
  if (r.new_version_silent_watches && bad.length) {
    const hours = Math.round((r.silent_window_s ?? 7200) / 360) / 10;
    return { tone: 'urgent', line: `Stop the rollout: ${bad.map((v) => `${v.silent_after_update} ${v.platform} watches went quiet within ${hours} hours of reporting ${v.app_version || 'an unknown version'}`).join('; ')}.` };
  }
  return { tone: 'ok', line: `No new version has gone quiet (more than ${r.silent_threshold ?? 2} watches silent soon after an update would say so).` };
}
