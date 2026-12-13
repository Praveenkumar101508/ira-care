'use client';

import { NotMeasured } from '@/components/NotMeasured';
import { WatchCodeForm } from '@/components/WatchCodeForm';
import { WhoCanSee } from '@/components/WhoCanSee';
import { ActivityTrend } from '@/components/ActivityTrend';
import { demoPagesEnabled } from '@/lib/demoPages';
import { useParams, useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertCard } from '@/components/AlertCard';
import { Sparkline } from '@/components/Sparkline';
import { useApi } from '@/components/useApi';
import { CarePlanSection } from '@/components/CarePlan';
import { may } from '@/lib/carePlan';
import { ApiError, type Reading } from '@/lib/api';
import type {
  AccessEntry, AccessSummary, Alert, Checkin, CircleMember, ConsentAuthority, ConsentList, Device, HomeUpdate, PauseBody, InvitationOut, Medication, Memory, MedicationEvent, Person, PersonStatus, Reminder, Report, Routine, SafetySettings, SearchResponse, Transcript, Visit, VisitOutcome, CommunicationProfile, Permissions, CarePlan,
} from '@/lib/types';
import { VISIT_OUTCOME_WORDS } from '@/lib/types';
import { VISIT_WORDS, alertWords, byDay, checkinCounts, circleWords, contactWords, freshness, headline, isSampleDevice, isSampleReading, realWatchesFirst, series, sortAlerts, timeAgo, timeline, visitLine, watchNotes, watchWords, wristState, visitWindowProblem } from '@/lib/view';
import { EMPTY, deviceStatusWords, reportWords, alertStatusWords, checkinKindWords, checkinStatusWords, confirmedViaWords, authorityWords, consentWords, doseWords, freshnessWords, personStatusWords, readingWords, roleWords, routineWords, severityWords, sourceWords, timezoneWords, reviewWords } from '@/lib/words';
import { LiveGate, REFRESH_MS, REFUSED_STATUSES, liveWords, settleAll, type LiveStatus } from '@/lib/live';
import { HEART_RATE_LOCKED_WORDS, heartRateRuleLocked } from '@/lib/heartRateRule';

/** What was looked at, in a reader's words; who looked, in their role's words rather than a raw identifier. */
const ACCESS_WORDS: Record<string, string> = { vitals: 'readings', checkins: 'check-ins', medication: 'medication', transcripts: 'transcripts', access_notes: 'entry instructions', reports: 'reports', memory: 'what IRA remembers', alerts: 'alerts' };
function accessWho(label: string): string {
  if (label === 'workspace_admin') return 'care manager';
  if (/^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(label)) return 'a member of the care team';
  return label.replace(/_/g, ' ');
}

const TABS = ['overview', 'profile', 'plan', 'health', 'care', 'timeline', 'alerts', 'ira', 'reports', 'search', 'access'] as const;
const TAB_WORDS: Record<Tab, string> = { overview: 'Overview', profile: 'Profile', plan: 'Care plan', health: 'Health and wellbeing', care: 'Visits and medication', timeline: 'Timeline', alerts: 'Alerts', ira: 'IRA', reports: 'Reports', search: 'Search', access: 'Access' };
type Tab = (typeof TABS)[number];


/** The readings the watch sends (care/capabilities.py); nothing else gets a reading card. */
const MEASURED = ['heart_rate', 'steps', 'movement', 'on_wrist', 'battery'];

export default function PersonPage() {
  const { id } = useParams<{ id: string }>();
  const search = useSearchParams();
  // An unknown or old tab name (a bookmark, an old link) shows the overview, never a blank page.
  const tab: Tab = (TABS as readonly string[]).includes(search.get('tab') ?? '') ? (search.get('tab') as Tab) : 'overview';
  const { api, ready } = useApi();
  // What this account may do, from the server (GET /care/me/permissions). Until it answers, or if
  // it cannot, nothing that changes the record is shown; the server checks every request anyway.
  const [perms, setPerms] = useState<Permissions | null>(null);
  const manage = !!perms?.can_manage;
  const recordVisits = may(perms, 'record_visits');

  const [status, setStatus] = useState<PersonStatus | null>(null);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [checkins, setCheckins] = useState<{ checkins: Checkin[]; answers_included: boolean }>({ checkins: [], answers_included: false });
  const [vitals, setVitals] = useState<Reading[]>([]);
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [meds, setMeds] = useState<Medication[]>([]);
  const [medEvents, setMedEvents] = useState<MedicationEvent[]>([]);
  const [circle, setCircle] = useState<CircleMember[]>([]);
  const [settings, setSettings] = useState<SafetySettings | null>(null);
  const [consents, setConsents] = useState<ConsentList | null>(null);
  const [memory, setMemory] = useState<Memory[]>([]);
  const [mayChangeMemory, setMayChangeMemory] = useState(true);
  const [transcripts, setTranscripts] = useState<Transcript[] | 'refused' | null>(null);
  const [reviewOnly, setReviewOnly] = useState(false);
  const [access, setAccess] = useState<AccessEntry[]>([]);
  const [accessSummary, setAccessSummary] = useState<AccessSummary | null>(null);
  const [reports, setReports] = useState<Report[]>([]);
  const [visits, setVisits] = useState<Visit[]>([]);
  const [carePlan, setCarePlan] = useState<CarePlan | null>(null);
  const [planHistory, setPlanHistory] = useState<CarePlan[]>([]);
  const [profile, setProfile] = useState<CommunicationProfile | null>(null);
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [entry, setEntry] = useState<{ access_notes: string } | 'refused' | null>(null);
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<SearchResponse | null>(null);
  const [pairing, setPairing] = useState<Device | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [asked, setAsked] = useState('');
  const [live, setLive] = useState<LiveStatus>({ lastOk: null, failures: 0 });
  // Set once the server has refused this record outright (403, 404, 410): no further loads until the reader moves on.
  const refusedRef = useRef(false);
  const [ops, setOps] = useState<{ monitoring_paused: boolean; delivery?: { delivery_problem: boolean } } | null>(null);
  const [partial, setPartial] = useState<string[]>([]);
  const [clock, setClock] = useState(() => new Date());
  const gate = useRef(new LiveGate());

  // Another person: nothing of the last one may show here, and nothing still in flight for it may land.
  useEffect(() => {
    gate.current.next();
    setStatus(null); setAlerts([]); setCheckins({ checkins: [], answers_included: false }); setVitals([]); setRoutines([]);
    setMeds([]); setMedEvents([]); setCircle([]); setSettings(null); setConsents(null); setMemory([]); setTranscripts(null);
    setAccess([]); setAccessSummary(null); setReports([]); setVisits([]); setCarePlan(null); setPlanHistory([]); setProfile(null); setReminders([]); setEntry(null); setFound(null);
    setPairing(null); setError(''); setPartial([]); setLive({ lastOk: null, failures: 0 }); refusedRef.current = false;
  }, [id]);

  const load = useCallback(async () => {
    if (!api || refusedRef.current) return;
    const ticket = gate.current.begin();
    if (ticket === null) return; // a load for this person is already running
    try {
      // What matters in an emergency first, on its own: the status and the alerts.
      const [s, a] = await Promise.all([api.status(id), api.alerts(false, id)]);
      if (!gate.current.current(ticket)) return;
      setStatus(s); setAlerts(a); setError('');
      // Whether the system can vouch for "all well" (care jobs alive, messages getting out). Unknown counts as not.
      // Never part of the record's own load: a health check that fails in any way only withholds "All well".
      Promise.resolve().then(() => api.opsStatus()).then((o) => { if (gate.current.current(ticket)) setOps(o); }).catch(() => { if (gate.current.current(ticket)) setOps(null); });
      // The rest side by side: one section failing is named, never blanks the record.
      const { values: v, failed } = await settleAll({
        checkins: () => api.checkins(id), vitals: () => api.vitals(id), routines: () => api.routines(id),
        medications: () => api.medications(id), medicationEvents: () => api.medicationEvents(id), circle: () => api.circle(id),
        settings: () => api.settings(id), consents: () => api.consents(id), visits: () => api.visits(id),
        ...(tab === 'ira' || tab === 'overview' ? { memory: () => api.memory(id), profile: () => api.profile(id), reminders: () => api.reminders(id) } : {}),
        ...(tab === 'access' && manage ? { access: () => api.accessLog(id), accessSummary: () => api.accessSummary(id) } : {}),
        ...(tab === 'reports' ? { reports: () => api.reports(id) } : {}),
        ...(tab === 'plan' ? { plan: () => api.carePlan(id), planHistory: () => api.carePlanHistory(id) } : {}),
      });
      if (!gate.current.current(ticket)) return;
      if (v.checkins) setCheckins(v.checkins); if (v.vitals) setVitals(v.vitals); if (v.routines) setRoutines(v.routines);
      if (v.medications) setMeds(v.medications); if (v.medicationEvents) setMedEvents(v.medicationEvents); if (v.circle) setCircle(v.circle);
      if (v.settings) setSettings(v.settings); if (v.consents) setConsents(v.consents); if (v.visits) setVisits(v.visits);
      if (v.memory) { setMemory(v.memory.memory); setMayChangeMemory(v.memory.may_change); } if (v.profile) setProfile(v.profile); if (v.reminders) setReminders(v.reminders);
      if (v.access) setAccess(v.access); if (v.accessSummary) setAccessSummary(v.accessSummary); if (v.reports) setReports(v.reports);
      if (tab === 'plan' && 'plan' in v) setCarePlan(v.plan ?? null); if (v.planHistory) setPlanHistory(v.planHistory);
      // Transcripts are shown on the IRA tab only, so they are asked for there only: a refused
      // request on every other tab would be noise in the access log and on the screen.
      if (tab === 'ira') {
        try {
          const t = await api.transcripts(id);
          if (gate.current.current(ticket)) setTranscripts(t);
        } catch (e) {
          if (gate.current.current(ticket)) setTranscripts(e instanceof ApiError && e.status === 403 ? 'refused' : null);
        }
      }
      setPartial(failed.map(String));
      setLive({ lastOk: new Date(), failures: 0 });
    } catch (e) {
      if (!gate.current.current(ticket)) return;
      if (e instanceof ApiError && e.status === 401) { window.location.href = '/login'; return; }
      // A refusal (not for this account) is final: said once, in words, and not asked again (D-139).
      // A connection problem is retried, and the record says it is trying.
      const refused = e instanceof ApiError && REFUSED_STATUSES.has(e.status) ? e.status : undefined;
      if (refused !== undefined) refusedRef.current = true;
      setLive((l) => ({ ...l, failures: l.failures + 1, ...(refused !== undefined ? { refused } : {}) }));
      setError(e instanceof ApiError ? e.message : 'Could not load.');
    } finally {
      gate.current.end(ticket);
    }
  }, [api, id, tab, manage]);
  // Permissions belong to the account, not the person: asked once per sign-in.
  useEffect(() => {
    if (!api) return;
    let gone = false;
    (async () => { try { const p = await api.permissions(); if (!gone) setPerms(p); } catch { if (!gone) setPerms(null); } })();
    return () => { gone = true; };
  }, [api]);
  // Live: every REFRESH_MS, and at once when the page comes back into view. Editing a form never
  // pauses it: each form keeps its own draft, so a refresh cannot overwrite what is being typed.
  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    const onVisible = () => { if (document.visibilityState === 'visible') void load(); };
    document.addEventListener('visibilitychange', onVisible);
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', onVisible); };
  }, [load]);
  useEffect(() => { const t = window.setInterval(() => setClock(new Date()), 5_000); return () => window.clearInterval(t); }, []);

  const liveNow = liveWords(live, clock);
  if (!ready || !status) return error ? <p className="error" role="alert">{error} <span className="muted">{liveNow.words}</span></p> : <p className="muted" aria-live="polite">Loading this record…</p>;
  const person = status.person;
  const name = person.preferred_name || person.display_name;
  const act = async (fn: () => Promise<unknown>) => { setBusy(true); try { await fn(); await load(); } catch (e) { setError(e instanceof ApiError ? e.message : 'Failed.'); } finally { setBusy(false); } };
  const counts = checkinCounts(checkins.checkins);
  // Every paired watch, the real one first; the headline watch is the first real one (the seed's
  // sample watch, when still paired, is listed after it and labelled: the owner, 8 December 2026).
  const watches = realWatchesFirst(status.devices);
  const device = watches.find((d) => !isSampleDevice(d)) ?? watches[0];
  const askNow = async () => {
    setAsked('');
    setBusy(true);
    try { await api!.askNow(id); setAsked('IRA is asking now. The answer shows here when it comes.'); await load(); }
    catch (e) { setAsked(e instanceof ApiError ? e.message : 'IRA could not ask now.'); }
    finally { setBusy(false); }
  };

  return (
    <>
      <h2>{name} <span className="muted" style={{ fontSize: 14 }}>{person.display_name} · {timezoneWords(person.timezone)} · {personStatusWords(person.status)}</span></h2>
      <p data-testid="live" role="status" aria-live="polite" className={liveNow.state === 'live' ? 'muted' : 'error'} style={{ margin: '0 0 6px', fontSize: 13 }}>
        {liveNow.words}{partial.length ? ` Some sections could not be loaded (${partial.join(', ')}); what they show may be missing.` : ''}
      </p>
      <p data-testid="headline" style={{ fontSize: 18, margin: '0 0 8px' }}>{headline(status, visits.find((v) => v.status === 'arrived') ?? visits.filter((v) => (v.status === 'planned' || v.status === 'late') && new Date(v.planned_end) > new Date()).sort((x, y) => x.planned_start.localeCompare(y.planned_start))[0] ?? null, clock,
        { dataStale: liveNow.state !== 'live', monitoringPaused: ops ? ops.monitoring_paused : true, deliveryProblem: ops ? !!ops.delivery?.delivery_problem : true })}</p>
      <div className="card row">
        <span><strong>Watch:</strong> {device ? `${watchWords(device)}, synced ${timeAgo(device.last_sync_at)}${device.background_sensor_permission === false ? ', sensor permission OFF' : ''}${watchNotes(device).map((x) => `, ${x}`).join('')}` : 'none paired'}{watches.length > 1 ? <span className="muted"> · {watches.length} watches paired, see below</span> : null}</span>
        <span><strong>Check-ins (last 200):</strong> {counts.answered} answered, {counts.missed} missed, {counts.skippedQuiet} at night</span>
        <span><strong>Open alerts:</strong> {status.open_alerts.length}</span>
      </div>
      <nav className="tabs" aria-label="Sections of this person's record">
        {TABS.filter((t) => t !== 'access' || manage).map((t) => <Link key={t} href={`/people/${id}?tab=${t}`} className={t === tab ? 'on' : ''} aria-current={t === tab ? 'page' : undefined}>{TAB_WORDS[t]}</Link>)}
      </nav>
      {error ? <p className="error">{error}</p> : null}

      {tab === 'overview' && (
        <div className="grid" data-testid="overview-tab">
          <div className="card" data-testid="watches"><strong>{watches.length > 1 ? 'The watches' : 'The watch'}</strong>
            {watches.length === 0 ? <div className="muted">{EMPTY.watches}</div> : watches.map((d) => (
              <div key={d.id} data-testid={isSampleDevice(d) ? 'sample-watch' : 'real-watch'} style={{ marginBottom: 6 }}>
                {isSampleDevice(d) ? <span className="pill grey">Sample watch</span> : <span className="pill ok">{d.model || 'Watch'}</span>}{' '}
                {`${deviceStatusWords(d.status)}, battery ${d.battery_percent ?? '?'} %, ${wristState(d).words}`}
                <div className="muted">Last sync {timeAgo(d.last_sync_at)}{d.background_sensor_permission === false ? ' · sensor permission OFF' : ''}{watchNotes(d).map((x) => ` · ${x}`).join('')}{isSampleDevice(d) ? ' · seeded sample data, not a real watch' : ''}</div>
              </div>))}
          </div>
          <div className="card"><strong>Latest readings</strong>
            {status.latest_readings.length === 0 ? <div className="muted">{EMPTY.readings}</div> : status.latest_readings.map((r) => {
              const f = freshness(r as Reading & { received_at?: string | null }, Math.max(30, (settings?.reading_upload_interval_s ?? 60) / 60 * 3));
              return <div key={r.kind}><span className={`pill ${f.state === 'fresh' ? 'ok' : f.state === 'stale' ? 'urgent' : 'grey'}`}>{freshnessWords(f.state)}</span> {readingWords(r.kind)} {Math.round(r.value)}{r.unit ? ` ${r.unit}` : ''} <span className="muted">· {f.words}</span>{isSampleReading(r) ? <> <span className="pill grey" data-testid="sample-reading">Sample reading</span></> : null}</div>;
            })}
          </div>
          <div className="card"><strong>Last check-in</strong>
            {status.last_checkin ? <div>{checkinKindWords(status.last_checkin.question_kind)} · {checkinStatusWords(status.last_checkin.status)} · {timeAgo(status.last_checkin.scheduled_at)}{status.last_checkin.answer_summary ? <div className="muted">{status.last_checkin.answer_summary}</div> : null}</div> : <div className="muted">{EMPTY.checkins}</div>}
            <div className="muted">Last 200: {counts.answered} answered, {counts.missed} missed, {counts.skippedQuiet} at night</div>
            {perms?.can_act ? <p style={{ margin: '8px 0 0' }}><button className="ok" disabled={busy} onClick={() => void askNow()} data-testid="check-in-now">Check in now</button></p> : null}
            {asked ? <p className="muted" role="status" data-testid="check-in-now-result">{asked}</p> : null}
          </div>
          <div className="card"><strong>Visits</strong>
            {(() => { const v = visits.find((x) => x.status === 'arrived') ?? visits.filter((x) => (x.status === 'planned' || x.status === 'late') && new Date(x.planned_end) > new Date()).sort((x, y) => x.planned_start.localeCompare(y.planned_start))[0]; return v ? <div>{VISIT_WORDS[v.status]}: {visitLine(v)}</div> : <div className="muted">No visit planned.</div>; })()}
            <div className="muted">{visits.filter((v) => v.status === 'departed').length} done, {visits.filter((v) => v.status === 'missed').length} did not happen (loaded)</div>
          </div>
          <div className="card"><strong>Alerts</strong>
            {status.open_alerts.length === 0 ? <div className="muted">{EMPTY.alerts}</div> : status.open_alerts.map((a) => <div key={a.id}><span className={`pill ${a.severity}`}>{severityWords(a.severity)}</span> {alertWords(a as Alert)} · {alertStatusWords(a.status)} · {timeAgo(a.opened_at)}</div>)}
            <Link href={`/people/${id}?tab=alerts`}>All alerts, with delivery and outcomes</Link>
          </div>
          <div className="card"><strong>What IRA remembers today</strong>
            {memory[0] ? <div style={{ whiteSpace: 'pre-line' }}>{memory[0].summary}</div> : <div className="muted">{EMPTY.memory}</div>}
            {visits.filter((v) => v.status === 'departed' && v.handover)[0] ? <div className="muted">Last handover: {visits.filter((v) => v.status === 'departed' && v.handover)[0].handover}</div> : null}
          </div>
        </div>
      )}

      {tab === 'alerts' && (
        <>
          <p className="muted">Every alert for {name}, newest first: who was told and whether the phone received it, the follow-up deadline, and the outcome.</p>
          {sortAlerts(alerts).map((a) => (
            <AlertCard key={a.id} alert={a} personName={name} person={person} busy={busy}
              onAccessNotes={(x) => api!.accessNotes(x.id)}
              onAcknowledge={(x) => { void act(() => api!.acknowledge(x.id, 'from the dashboard')); }}
              onArrived={(x) => { void act(() => api!.acknowledge(x.id, 'from the dashboard', 'arrived')); }}
              onResolve={(x, outcome, resolution) => { void act(() => api!.resolve(x.id, resolution, outcome)); }} />
          ))}
          {alerts.length === 0 ? <p className="muted">No alerts recorded. When IRA raises one it appears here with who was told and what happened.</p> : null}
        </>
      )}

      {tab === 'profile' && (
        <div className="card">
          <strong>Entry instructions (key safe, door, pets)</strong>
          <p className="muted">Shown here to managers only, and every reading is written to the access log. During an alert, the people called see them on the alert itself.</p>
          {manage ? (entry === null ? <button className="grey" disabled={busy} onClick={() => { api!.profileAccessNotes(id).then((n) => setEntry({ access_notes: n.access_notes })).catch(() => setEntry('refused')); }}>Show entry instructions</button>
            : entry === 'refused' ? <p className="muted">Not available to this account.</p>
            : <p data-testid="entry-instructions">{entry.access_notes || 'None recorded.'} <button className="grey" onClick={() => setEntry(null)}>Hide</button></p>) : <p className="muted">Only a manager may read them here.</p>}
        </div>
      )}

      {tab === 'timeline' && (
        <>
          {sortAlerts(alerts).filter((a) => a.status !== 'resolved').map((a) => (
            <AlertCard key={a.id} alert={a} personName={name} person={person} busy={busy}
              onAccessNotes={(x) => api!.accessNotes(x.id)}
              onAcknowledge={(x) => { void act(() => api!.acknowledge(x.id, 'from the dashboard')); }}
              onResolve={(x, outcome, resolution) => { void act(() => api!.resolve(x.id, resolution, outcome)); }} />
          ))}
          {byDay(timeline(checkins.checkins, visits, alerts), 'at').map(({ day, items }) => (
            <div className="card" key={day}>
              <strong>{day}</strong>
              <table><tbody>
                {items.map((e) => (
                  <tr key={e.id}>
                    <td className="muted">{e.at.slice(11, 16)}</td>
                    <td><span className="pill grey" title="Where this line came from">{sourceWords(e.source)}</span></td>
                    <td>{e.title}</td>
                    <td><span className={`pill ${e.tone}`}>{e.detail.split(':')[0]}</span></td>
                    <td>{e.detail.includes(':') ? e.detail.slice(e.detail.indexOf(':') + 1).trim() : ''}
                      {e.kind === 'checkin' && checkins.answers_included ? (() => { const c = checkins.checkins.find((x) => `c-${x.id}` === e.id); return c?.answer_text ? <em className="muted"> “{c.answer_text}”</em> : null; })() : null}
                    </td>
                  </tr>
                ))}
              </tbody></table>
            </div>
          ))}
          {!checkins.answers_included ? <p className="muted">Summaries only: the person&apos;s own words need their recorded consent for your role.</p> : null}
        </>
      )}

      {tab === 'care' && (
        <>
          {visits.filter((v) => v.status !== 'departed' && v.status !== 'cancelled').map((v) => (
            <div className="card" key={v.id}>
              <strong>{VISIT_WORDS[v.status]}</strong> <span className="muted">{v.planned_start.slice(0, 10)}</span>
              <div>{visitLine(v)}</div>
              {v.tasks.length ? <ul>{v.tasks.map((t) => <li key={t.id}>{t.done ? '☑' : '☐'} {t.title}</li>)}</ul> : null}
              {recordVisits ? <div className="row">
                {v.status !== 'arrived' ? <button disabled={busy} onClick={() => act(() => api!.arrive(v.id))}>Carer has arrived</button> : null}
                {v.status === 'arrived' ? <DepartForm busy={busy} tasks={v.tasks.map((t) => t.id)} onDepart={(b) => act(() => api!.depart(v.id, b))} /> : null}
                {v.status !== 'arrived' ? <button disabled={busy} onClick={() => act(() => api!.cancelVisit(v.id, 'Cancelled from the dashboard'))}>Cancel</button> : null}
              </div> : null}
            </div>
          ))}
          {recordVisits ? <PlanVisit circle={circle} onPlan={(b) => act(() => api!.planVisit(id, b))} busy={busy} /> : null}
          <div className="card">
            <strong>Past visits</strong>
            <table><thead><tr><th>When</th><th>Carer</th><th>Outcome</th><th>Tasks</th><th>Handover</th></tr></thead><tbody>
              {visits.filter((v) => v.status === 'departed' || v.status === 'cancelled' || v.status === 'missed').map((v) => (
                <tr key={v.id}><td className="muted">{v.planned_start.slice(0, 16).replace('T', ' ')}</td><td>{v.carer_name || '-'}</td>
                  <td>{v.status === 'departed' ? VISIT_OUTCOME_WORDS[v.outcome as Exclude<VisitOutcome, ''>] ?? v.outcome : VISIT_WORDS[v.status]}</td>
                  <td>{v.tasks.filter((t) => t.done).length}/{v.tasks.length}</td><td>{v.handover}</td></tr>
              ))}
            </tbody></table>
          </div>
        </>
      )}

      {tab === 'plan' && (
        <>
          <p className="muted" data-testid="staff-role">{perms ? `You are signed in as ${perms.label}. ${perms.who}` : 'Checking what this account may do…'}</p>
          <CarePlanSection plan={carePlan} history={planHistory} canEdit={may(perms, 'edit_care_plan')} busy={busy}
            onSave={async (d) => {
              // Unlike act(), a failure is passed back, so the form keeps what was typed (a 409 when
              // someone else saved first: reload, and the draft is still there to re-apply).
              setBusy(true);
              try { await api!.saveCarePlan(id, d); setError(''); await load(); }
              catch (e) { setError(e instanceof ApiError ? e.message : 'Failed.'); throw e; }
              finally { setBusy(false); }
            }} />
        </>
      )}

      {tab === 'health' && (
        <div className="grid">
          {MEASURED.map((k) => {
            const latest = status.latest_readings.find((r) => r.kind === k) as (Reading & { received_at?: string | null }) | undefined;
            const f = freshness(latest, Math.max(30, (settings?.reading_upload_interval_s ?? 60) / 60 * 3));
            return (
              <div className="card" key={k} data-testid={`reading-${k}`}>
                <div className="row"><strong>{readingWords(k)}</strong> <span className={`pill ${f.state === 'fresh' ? 'ok' : f.state === 'stale' ? 'urgent' : 'grey'}`}>{freshnessWords(f.state)}</span></div>
                <div>{latest ? `${Math.round(latest.value)}${latest.unit ? ` ${latest.unit}` : ''}` : 'Unavailable'} <span className="muted">· {f.words}</span>{isSampleReading(latest) ? <> <span className="pill grey" data-testid="sample-reading">Sample reading</span></> : null}</div>
                {series(vitals, k).length > 1 ? <Sparkline points={series(vitals, k)} label={readingWords(k)} /> : null}
              </div>
            );
          })}
          {settings && heartRateRuleLocked(settings) ? <div className="card" data-testid="heart-rate-locked"><strong>Heart-rate range</strong><div className="muted">{HEART_RATE_LOCKED_WORDS}</div></div> : null}
          {settings && !heartRateRuleLocked(settings) ? <div className="card"><strong>Range set for this person</strong><div className="muted">Heart rate {settings.heart_rate_min ?? 'not set'} to {settings.heart_rate_max ?? 'not set'}. Set by a carer for this person; there is no built-in range.</div></div> : null}
          {api ? <ActivityTrend api={api} personId={id} /> : null}
          {api ? <NotMeasured api={api} /> : null}
        </div>
      )}

      {tab === 'care' && (
        <div className="card">
          <strong>Routines</strong>
          {routines.length === 0 ? <p className="muted">{EMPTY.routines}</p> : null}
          <table><thead><tr><th>Routine</th><th>Kind</th><th>Time</th><th>Days</th></tr></thead><tbody>
            {routines.map((r) => <tr key={r.id}><td>{r.name}</td><td>{routineWords(r.kind)}</td><td>{r.time_of_day?.slice(0, 5) ?? '-'}</td><td>{r.days_of_week.join(' ')}</td></tr>)}
          </tbody></table>
          {manage ? <AddRoutine onAdd={(b) => act(() => api!.addRoutine(id, b))} /> : null}
        </div>
      )}

      {tab === 'care' && (
        <>
          <div className="card">
            <strong>Medication</strong>
            {meds.length === 0 ? <p className="muted">{EMPTY.medication}</p> : null}
            <table><thead><tr><th>Medication</th><th>Dose</th><th>Times</th></tr></thead><tbody>
              {meds.map((m) => <tr key={m.id}><td>{m.name}</td><td>{m.dose}</td><td>{m.times.map((t) => t.slice(0, 5)).join(', ')}</td></tr>)}
            </tbody></table>
            {manage ? <AddMedication onAdd={(b) => act(() => api!.addMedication(id, b))} /> : null}
          </div>
          <div className="card">
            <strong>Doses</strong>
            {medEvents.length === 0 ? <p className="muted">{EMPTY.doses}</p> : null}
            <table><tbody>
              {medEvents.map((e) => <tr key={e.id}><td className="muted">{e.due_at.slice(0, 16).replace('T', ' ')}</td><td>{meds.find((m) => m.id === e.medication_id)?.name ?? ''}</td><td><span className={`pill ${e.status === 'taken' ? 'ok' : e.status === 'missed' ? 'urgent' : 'grey'}`}>{doseWords(e.status)}</span></td><td className="muted">{confirmedViaWords(e.confirmed_via)}</td></tr>)}
            </tbody></table>
          </div>
        </>
      )}

      {tab === 'profile' && (
        <div className="card">
          <strong>The circle</strong>
          {circle.length === 0 ? <p className="muted">{EMPTY.circle}</p> : null}
          <table><thead><tr><th>Name</th><th>Role</th><th>Called</th><th>Phone</th><th>Active</th><th>Proved to work</th></tr></thead><tbody>
            {circle.map((m) => { const c = contactWords(m); return <tr key={m.id}><td>{m.display_name}{m.relationship ? ` (${m.relationship})` : ''}</td><td>{roleWords(m.role)}</td><td>{circleWords(m.tier).toLowerCase()}</td><td>{m.phone}</td><td>{m.active ? 'yes' : 'no'}</td><td data-testid={`contact-${m.id}`} className={c.flagged ? undefined : 'muted'} style={c.flagged ? { color: 'var(--urgent)', fontWeight: 600 } : undefined}>{c.words}</td></tr>; })}
          </tbody></table>
          <p className="muted">A contact is proved to work by a code they confirm in the app, or by confirming the test message IRA CARE sends them (every {settings?.test_alert_every_days ?? 90} days by default). Three messages in a row that cannot be delivered flag the contact here.</p>
          {manage ? <AddMember onAdd={(b) => act(() => api!.addMember(id, b))} /> : null}
          {manage ? <InviteForm onInvite={(b) => api!.invite(id, b)} /> : null}
          {manage ? (
            <div style={{ marginTop: 12 }}>
              <button disabled={busy || !!pairing} onClick={() => { void act(async () => setPairing(await api!.newDevice(id))); }}>Pair a new watch</button>
              {pairing?.pairing_code ? <p>Type this on the watch within 15 minutes: <code>{pairing.pairing_code}</code></p> : null}
            </div>
          ) : null}
        </div>
      )}

      {tab === 'health' ? (
        <div className="card">
          <strong>Pair a watch, step by step</strong>
          <ol>
            <li>{device ? `A watch is ${device.status} (battery ${device.battery_percent ?? '?'} %, synced ${timeAgo(device.last_sync_at)}).` : 'No watch is paired yet.'}</li>
            <li>On the watch: install the IRA CARE app and open it. It shows a short code, like <strong>K7P-4QX</strong>.</li>
            {manage ? (
              <li data-testid="watch-code-step">Type that code here. The watch pairs itself; nothing is typed on the watch.
                <WatchCodeForm onClaim={async (code) => { await api!.claimWatch(id, code); await load(); }} />
              </li>
            ) : <li>Someone who manages this person&apos;s watches types the code here.</li>}
            <li>Allow body sensors, physical activity, the microphone, notifications and location when asked, then allow <em>body sensors in the background</em> on the settings page the app opens.</li>
            <li>Keep the app&apos;s ongoing notification: it is what collects readings and asks the questions.</li>
            <li>Within a few minutes the Readings tab shows the first readings and the watch line above says &quot;synced just now&quot;. Then ask IRA to check in now and answer on the watch.</li>
          </ol>
          {manage && device && device.status === 'paired' && !isSampleDevice(device) ? <UnlinkWatch name={name} busy={busy} onUnlink={() => act(() => api!.revokeDevice(device.id))} /> : null}
          {manage ? (
            <div style={{ marginTop: 8 }}>
              <p className="muted">
                Or, to type a long code on the watch instead:{' '}
                <button disabled={busy || !!pairing} onClick={() => { void act(async () => setPairing(await api!.newDevice(id))); }}>Create a pairing code</button>
              </p>
              {pairing?.pairing_code ? <p>Type this code on the watch within 15 minutes: <code style={{ fontSize: 18 }}>{pairing.pairing_code}</code> (it works once).</p> : null}
            </div>
          ) : null}
          {demoPagesEnabled() ? <p className="muted">No watch to hand? The <a href="/watch">browser watch</a> pairs with the same code.</p> : null}
        </div>
      ) : null}

      {tab === 'profile' ? <PauseCard person={person} name={name} manage={manage} busy={busy} onPause={(b) => act(() => api!.pausePerson(id, b))} onResume={() => act(() => api!.resumePerson(id))} /> : null}

      {tab === 'profile' ? <HomeForm person={person} manage={manage} onSave={(b) => act(() => api!.updateHome(id, b))} /> : null}

      {tab === 'care' && settings ? <SettingsForm settings={settings} manage={manage} onSave={(s) => act(() => api!.putSettings(id, s))} /> : null}

      {tab === 'profile' && consents ? (
        <div className="card">
          <p>Family see alerts and summaries. The person&apos;s words are shown to a role only under a recorded consent.</p>
          <ul>
            <li>Transcripts for family: <strong>{consents.effective.transcripts_family ? 'allowed' : 'not allowed'}</strong></li>
            <li>Transcripts for carers: <strong>{consents.effective.transcripts_carer ? 'allowed' : 'not allowed'}</strong></li>
            <li>Transcripts for the care organisation: <strong>{consents.effective.transcripts_organisation ? 'allowed' : 'not allowed'}</strong></li>
            <li>Activity estimate shared by the watch: <strong>{consents.effective.activity_sharing ? 'allowed' : 'not allowed'}</strong></li>
            <li>Kept for <strong>{consents.retention_months} months</strong></li>
          </ul>
          {consents.consents.length === 0 ? <p className="muted">{EMPTY.consents}</p> : null}
          <table><thead><tr><th>What</th><th>Decision</th><th>By</th><th>When</th></tr></thead><tbody>
            {consents.consents.map((c) => <tr key={c.id}><td>{consentWords(c.kind)}</td><td>{c.granted ? 'given' : 'declined'}{c.revoked_at ? ' (withdrawn)' : ''}</td><td>{authorityWords(c)} {c.granted_by_name}</td><td className="muted">{timeAgo(c.recorded_at)}</td></tr>)}
          </tbody></table>
          <p className="muted">Consents are recorded from the family app or by an administrator with the person present.</p>
        </div>
      ) : null}

      {tab === 'ira' && profile ? (
        <ProfileForm profile={profile} circle={circle} onSave={(b) => act(() => api!.putProfile(id, b))} busy={busy} />
      ) : null}
      {tab === 'ira' && (
        <RemindersCard reminders={reminders} busy={busy} onAdd={(t, d) => act(() => api!.addReminder(id, t, d))} onAct={(r, a) => act(() => api!.actOnReminder(r, a))} />
      )}
      {tab === 'ira' && (
        <div className="card">
          <strong>What IRA remembers (summaries, never the person&apos;s words)</strong>
          <p className="muted" data-testid="memory-rights">{mayChangeMemory
            ? 'The person or their representative can change or clear any day. An edited day is marked.'
            : 'Only the person or their representative can change or clear a day; this account reads. An edited day is marked.'}</p>
          {memory.length === 0 ? <p className="muted">{EMPTY.memory}</p> : (
            <table><tbody>{memory.map((m) => (
              <MemoryRow key={m.day} m={m} busy={busy} mayChange={mayChangeMemory} onSave={(summary) => act(() => api!.editMemory(id, m.day, summary))} onForget={() => act(() => api!.forgetMemory(id, m.day))} />
            ))}</tbody></table>
          )}
        </div>
      )}
      {tab === 'ira' && (
        <div className="card">
          {transcripts === 'refused' ? <p>Transcripts are private. They can be read only with the person&apos;s recorded consent for your role in their care circle. This attempt was written to the access log.</p> : null}
          {Array.isArray(transcripts) && transcripts.length > 0 ? (
            <label className="muted" data-testid="review-only">
              <input type="checkbox" checked={reviewOnly} onChange={(e) => setReviewOnly(e.target.checked)} />
              {' '}Only replies to review ({transcripts.filter((t) => t.needs_review).length}): a reply the guard stopped, a promise not spoken, an urgent reading, or unclear speech IRA asked about
            </label>
          ) : null}
          {Array.isArray(transcripts) ? (
            <table><tbody>
              {transcripts.filter((t) => !reviewOnly || t.needs_review).map((t) => (
                <tr key={t.id} data-testid={t.needs_review ? 'transcript-review' : 'transcript'}>
                  <td className="muted">{t.created_at.slice(0, 16).replace('T', ' ')}</td>
                  <td>{t.speaker === 'companion' ? 'IRA' : name}</td>
                  <td>{t.text}{reviewWords(t) ? <div className="muted">{reviewWords(t)}</div> : null}</td>
                </tr>
              ))}
            </tbody></table>
          ) : null}
          {Array.isArray(transcripts) && transcripts.length === 0 ? <p className="muted">{EMPTY.transcripts}</p> : null}
          {Array.isArray(transcripts) && transcripts.length > 0 && reviewOnly && !transcripts.some((t) => t.needs_review) ? <p className="muted">Nothing to review: every reply was spoken as composed.</p> : null}
        </div>
      )}

      {tab === 'reports' && (
        <>
          <div className="card row">
            <button disabled={busy} onClick={() => { void act(() => api!.generateReport(id, 'daily_carer', new Date(Date.now() - 86_400_000).toISOString().slice(0, 10))); }}>Yesterday&apos;s daily report</button>
            <button disabled={busy} className="grey" onClick={() => { void act(() => api!.generateReport(id, 'weekly_family', new Date(Date.now() - 7 * 86_400_000).toISOString().slice(0, 10))); }}>Last week&apos;s family report</button>
            <span className="muted">Reports are generated every morning by the server; these buttons generate one now. Summaries only, never the person&apos;s words.</span>
          </div>
          {reports.map((r) => (
            <div className="card" key={r.id}>
              <strong>{r.title}</strong> <span className="muted">· {reportWords(r.kind)} · sent via {r.delivered_channels.join(', ') || 'not yet'}</span>
              <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', marginTop: 8 }}>{r.body_text}</pre>
            </div>
          ))}
          {reports.length === 0 ? <p className="muted">{EMPTY.reports}</p> : null}
        </>
      )}

      {tab === 'search' && (
        <div className="card">
          <form className="row" onSubmit={(e) => { e.preventDefault(); void act(async () => setFound(await api!.search(id, query))); }}>
            <input placeholder="Search check-ins, alerts and (with consent) conversation" value={query} onChange={(e) => setQuery(e.target.value)} style={{ minWidth: 320 }} />
            <button type="submit" disabled={!query.trim() || busy}>Search</button>
            <span className="muted">Every search is written to the access log.</span>
          </form>
          {found ? (
            <>
              <p className="muted">{found.results.length === 0 ? EMPTY.search : found.results.length === 1 ? '1 result' : `${found.results.length} results`} for &quot;{found.query}&quot;{found.transcripts_included ? '' : ' · conversation not included without consent'}</p>
              <table><tbody>{found.results.map((x) => <tr key={`${x.kind}-${x.id}`}><td className="muted">{x.at.slice(0, 16).replace('T', ' ')}</td><td><span className="pill grey">{sourceWords(x.kind)}</span></td><td>{x.text}</td></tr>)}</tbody></table>
            </>
          ) : null}
        </div>
      )}

      {tab === 'access' && manage && (
        <WhoCanSee summary={accessSummary} manage={manage} busy={busy}
          onRemoveMember={async (memberId) => { await api!.removeMember(memberId); await load(); }}
          onWithdrawConsent={async (consentId) => { await api!.revokeConsent(consentId); await load(); }}
          onRecordConsent={async (b) => { await api!.recordConsent(id, b); await load(); }} />
      )}
      {tab === 'access' && manage && (
        <div className="card">
          <p className="muted">Every view of this person&apos;s health data or transcripts.</p>
          {access.length === 0 ? <p className="muted">{EMPTY.access}</p> : null}
          {access.length > 100 ? <p className="muted">The latest 100 of {access.length} entries.</p> : null}
          <table><thead><tr><th>When</th><th>Who</th><th>What</th><th>Action</th></tr></thead><tbody>
            {access.slice(0, 100).map((e) => <tr key={e.id}><td className="muted">{e.at.slice(0, 16).replace('T', ' ')}</td><td>{accessWho(e.actor_label || e.actor_user_id || 'system')}</td><td>{ACCESS_WORDS[e.resource_kind] ?? e.resource_kind.replace(/_/g, ' ')}</td><td>{e.action === 'view' ? 'viewed' : e.action}</td></tr>)}
          </tbody></table>
        </div>
      )}
    </>
  );
}

function AddRoutine({ onAdd }: { onAdd: (b: { name: string; kind: string; time_of_day: string | null }) => Promise<void> }) {
  const [name, setName] = useState(''); const [kind, setKind] = useState('meal'); const [time, setTime] = useState('12:30');
  return (
    <form className="row" style={{ marginTop: 10 }} onSubmit={(e) => { e.preventDefault(); void onAdd({ name, kind, time_of_day: time || null }); setName(''); }}>
      <input placeholder="Routine name" aria-label="Routine name" value={name} onChange={(e) => setName(e.target.value)} required />
      <select aria-label="Kind of routine" value={kind} onChange={(e) => setKind(e.target.value)}>{['meal', 'medication', 'activity', 'sleep', 'social', 'other'].map((k) => <option key={k}>{k}</option>)}</select>
      <input type="time" aria-label="Time of day" value={time} onChange={(e) => setTime(e.target.value)} />
      <button type="submit">Add routine</button>
    </form>
  );
}

function AddMedication({ onAdd }: { onAdd: (b: { name: string; dose: string; times: string[] }) => Promise<void> }) {
  const [name, setName] = useState(''); const [dose, setDose] = useState(''); const [times, setTimes] = useState('08:00');
  return (
    <form className="row" style={{ marginTop: 10 }} onSubmit={(e) => { e.preventDefault(); void onAdd({ name, dose, times: times.split(',').map((t) => t.trim()).filter(Boolean) }); setName(''); }}>
      <input placeholder="Medication" value={name} onChange={(e) => setName(e.target.value)} required />
      <input placeholder="Dose" value={dose} onChange={(e) => setDose(e.target.value)} />
      <input placeholder="Times, e.g. 08:00, 20:00" value={times} onChange={(e) => setTimes(e.target.value)} />
      <button type="submit">Add medication</button>
    </form>
  );
}

function AddMember({ onAdd }: { onAdd: (b: { display_name: string; role: string; tier: number; phone: string; relationship: string }) => Promise<void> }) {
  const [name, setName] = useState(''); const [role, setRole] = useState('family'); const [phone, setPhone] = useState(''); const [rel, setRel] = useState('');
  const tier = role === 'care_organisation' ? 2 : 1;
  return (
    <form className="row" style={{ marginTop: 10 }} onSubmit={(e) => { e.preventDefault(); void onAdd({ display_name: name, role, tier, phone, relationship: rel }); setName(''); setPhone(''); }}>
      <input placeholder="Name" aria-label="Name" value={name} onChange={(e) => setName(e.target.value)} required />
      <input placeholder="Relationship" aria-label="Relationship" value={rel} onChange={(e) => setRel(e.target.value)} />
      <select aria-label="Role in the circle" value={role} onChange={(e) => setRole(e.target.value)}>{['family', 'carer', 'clinician', 'care_organisation'].map((k) => <option key={k} value={k}>{roleWords(k)}</option>)}</select>
      <input placeholder="+44..." aria-label="Phone number" value={phone} onChange={(e) => setPhone(e.target.value)} />
      <button type="submit">Add to circle ({tier === 1 ? 'called first' : tier === 2 ? 'called second' : 'called last'})</button>
    </form>
  );
}

/** R29 (D-161): pause check-ins with a reason and an end time; the record says who paused them and why. */
function PauseCard({ person, name, manage, busy, onPause, onResume }: { person: Person; name: string; manage: boolean; busy: boolean; onPause: (b: PauseBody) => Promise<void>; onResume: () => Promise<void> }) {
  const [reason, setReason] = useState('');
  const [until, setUntil] = useState('');
  const paused = person.status === 'paused';
  const untilWords = person.paused_until ? `until ${new Date(person.paused_until).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })}` : 'until someone resumes them';
  return (
    <div className="card" data-testid="pause-card">
      <strong>Check-ins</strong>
      {paused ? (
        <p data-testid="pause-state">Check-ins are paused {untilWords}{person.paused_by ? `, by ${person.paused_by}` : ''}{person.paused_at ? ` (${timeAgo(person.paused_at)})` : ''}.{person.paused_reason ? ` Reason: ${person.paused_reason}.` : ''}</p>
      ) : <p className="muted">IRA asks {name} how they are through the day. Pause that for a hospital stay, respite or a holiday: reminders and talk prompts pause too. Help from the watch or the phone and a suspected fall still open an SOS while paused.</p>}
      {manage ? (paused ? (
        <button disabled={busy} onClick={() => { void onResume(); }}>Resume check-ins</button>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); void onPause({ paused_reason: reason.trim(), paused_until: until ? new Date(until).toISOString() : null }).then(() => { setReason(''); setUntil(''); }); }}>
          <label>Reason <input aria-label="Reason for the pause" value={reason} maxLength={200} placeholder="In hospital until Friday" onChange={(e) => setReason(e.target.value)} style={{ width: 260 }} /></label>{' '}
          <label>Resume at <input aria-label="Resume at" type="datetime-local" value={until} onChange={(e) => setUntil(e.target.value)} /></label>{' '}
          <span className="muted">(leave empty to resume by hand) </span>
          <button type="submit" className="grey" disabled={busy}>Pause check-ins</button>
        </form>
      )) : null}
      {paused ? <p className="muted">Help and falls still open an SOS while paused. Resuming needs {name}&apos;s current consent to monitoring.</p> : null}
    </div>
  );
}

/** R38 (D-161): unlink a watch in two steps. Its connection ends at once; it cannot send Help or readings until paired again. */
function UnlinkWatch({ name, busy, onUnlink }: { name: string; busy: boolean; onUnlink: () => Promise<void> }) {
  const [asking, setAsking] = useState(false);
  if (!asking) return <p><button className="grey" disabled={busy} onClick={() => setAsking(true)}>Unlink this watch</button> <span className="muted">if it is lost, stolen or being replaced</span></p>;
  return (
    <div data-testid="unlink-confirm" style={{ marginTop: 8 }}>
      <p>Unlink {name}&apos;s watch? Its connection ends at once: it cannot send Help or readings until a watch is paired again, so do this with {name} or a carer present. Anything already on the watch is small and encrypted to it.</p>
      <button disabled={busy} onClick={() => { void onUnlink().then(() => setAsking(false)); }}>Unlink the watch</button>{' '}
      <button className="grey" disabled={busy} onClick={() => setAsking(false)}>Keep it linked</button>
    </div>
  );
}

function HomeForm({ person, manage, onSave }: { person: Person; manage: boolean; onSave: (b: HomeUpdate) => Promise<void> }) {
  const [b, setB] = useState<HomeUpdate>({
    home_address: person.home_address, home_latitude: person.home_latitude, home_longitude: person.home_longitude,
    home_radius_m: person.home_radius_m, emergency_summary: person.emergency_summary, room: person.room ?? '',
  });
  const [notes, setNotes] = useState('');
  const num = (v: string) => (v.trim() === '' ? null : Number(v));
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); void onSave(notes ? { ...b, access_notes: notes } : b).then(() => setNotes('')); }}>
      <p className="muted">Where responders go, and what they need to know on arrival. Free text you control; IRA CARE records no conditions of its own.</p>
      <table><tbody>
        <tr><td>Home address</td><td><input value={b.home_address ?? ''} disabled={!manage} onChange={(e) => setB({ ...b, home_address: e.target.value })} style={{ width: 360 }} /></td></tr>
        <tr><td>Room (care home, sheltered housing)</td><td>
          <input aria-label="Room" value={b.room ?? ''} disabled={!manage} maxLength={80} placeholder="Room 12, first floor" onChange={(e) => setB({ ...b, room: e.target.value })} style={{ width: 360 }} />
          <div className="muted">Said first in a Help or fall message when the person is at home, before the address.</div>
        </td></tr>
        <tr><td>Home coordinates (latitude, longitude) and radius (m)</td><td>
          <input value={b.home_latitude ?? ''} disabled={!manage} placeholder="51.50000" onChange={(e) => setB({ ...b, home_latitude: num(e.target.value) })} style={{ width: 110 }} />{' '}
          <input value={b.home_longitude ?? ''} disabled={!manage} placeholder="-0.12000" onChange={(e) => setB({ ...b, home_longitude: num(e.target.value) })} style={{ width: 110 }} />{' '}
          <input type="number" value={b.home_radius_m ?? 150} disabled={!manage} min={20} max={5000} onChange={(e) => setB({ ...b, home_radius_m: Number(e.target.value) })} style={{ width: 80 }} />
          <span className="muted"> · used only to say &quot;at home&quot; or &quot;away&quot; on an SOS</span>
        </td></tr>
        <tr><td>Emergency information (shown with every SOS)</td><td><textarea value={b.emergency_summary ?? ''} disabled={!manage} rows={3} onChange={(e) => setB({ ...b, emergency_summary: e.target.value })} style={{ width: 360 }} /></td></tr>
        <tr><td>Access notes (key safe, which door, pets)</td><td>
          <textarea value={notes} disabled={!manage} rows={3} placeholder={person.has_access_notes ? 'Notes are stored (encrypted). Type here to replace them.' : 'None stored yet.'} onChange={(e) => setNotes(e.target.value)} style={{ width: 360 }} />
          <div className="muted">Encrypted at rest. Shown only to the people called first and second while an alert is open; every view is logged.</div>
        </td></tr>
      </tbody></table>
      {manage ? <button type="submit">Save</button> : null}
    </form>
  );
}

const CONSENT_CHOICES: { kind: string; label: string }[] = [
  { kind: 'transcripts_family', label: 'Family may read what the person says to IRA' },
  { kind: 'health_data_family', label: 'Family may see readings' },
  { kind: 'transcripts_carer', label: 'Carers may read what the person says to IRA' },
  { kind: 'transcripts_organisation', label: 'The organisation may read what the person says to IRA' },
  { kind: 'activity_sharing', label: "The watch may share its activity estimate (minutes active or still, from the motion sensor)" },
];

function InviteForm({ onInvite }: { onInvite: (b: { email: string; display_name: string; relationship: string; role: string; tier: number; phone: string; consents: { kind: string; granted: boolean; granted_by: string; granted_by_name: string; authority?: ConsentAuthority; authority_reference?: string }[] }) => Promise<InvitationOut> }) {
  const [email, setEmail] = useState(''); const [name, setName] = useState(''); const [rel, setRel] = useState('');
  const [role, setRole] = useState('family'); const [phone, setPhone] = useState('');
  const [given, setGiven] = useState<Record<string, boolean>>({});
  const [authority, setAuthority] = useState<ConsentAuthority>('person'); const [byName, setByName] = useState(''); const [reference, setReference] = useState('');
  const by = authority === 'person' ? 'person' : 'legal_representative';
  const [out, setOut] = useState<InvitationOut | null>(null); const [err, setErr] = useState('');
  return (
    <form className="card" style={{ marginTop: 10 }} onSubmit={(e) => {
      e.preventDefault(); setErr('');
      const consents = CONSENT_CHOICES.filter((c) => given[c.kind]).map((c) => ({ kind: c.kind, granted: true, granted_by: by, granted_by_name: byName, authority, authority_reference: authority === 'person' ? '' : reference }));
      onInvite({ email, display_name: name, relationship: rel, role, tier: 1, phone, consents }).then((o) => { setOut(o); setEmail(''); }).catch((x) => setErr(x instanceof Error ? x.message : 'Could not invite.'));
    }}>
      <strong>Invite by link</strong>
      <div className="row" style={{ gap: 8, marginTop: 6 }}>
        <input placeholder="email" aria-label="Email" value={email} onChange={(e) => setEmail(e.target.value)} style={{ width: 220 }} data-testid="invite-email" />
        <input placeholder="name" aria-label="Name" value={name} onChange={(e) => setName(e.target.value)} style={{ width: 140 }} />
        <input placeholder="relationship" aria-label="Relationship" value={rel} onChange={(e) => setRel(e.target.value)} style={{ width: 120 }} />
        <select aria-label="Role in the circle" value={role} onChange={(e) => setRole(e.target.value)}><option value="family">family</option><option value="carer">carer</option><option value="clinician">clinician</option><option value="care_organisation">care organisation</option></select>
        <input placeholder="+44…" aria-label="Phone number" value={phone} onChange={(e) => setPhone(e.target.value)} style={{ width: 130 }} />
      </div>
      <div style={{ marginTop: 8 }}>
        <span className="muted">Consent given now, for this person&apos;s role:</span>
        {CONSENT_CHOICES.map((c) => <label key={c.kind} style={{ display: 'block' }}><input type="checkbox" checked={!!given[c.kind]} onChange={(e) => setGiven({ ...given, [c.kind]: e.target.checked })} /> {c.label}</label>)}
        <label>Given by <select aria-label="Who gave the consent" value={authority} onChange={(e) => setAuthority(e.target.value as ConsentAuthority)}>
          <option value="person">the person</option><option value="lasting_power_of_attorney">their attorney under a Lasting Power of Attorney</option>
          <option value="court_deputy">their court-appointed deputy</option><option value="other_legal_representative">another legal representative</option></select></label>{' '}
        <input placeholder="their name" value={byName} onChange={(e) => setByName(e.target.value)} style={{ width: 160 }} />
        {authority !== 'person' ? <input placeholder="document reference" aria-label="Document reference" value={reference} onChange={(e) => setReference(e.target.value)} maxLength={120} style={{ width: 160 }} /> : null}
      </div>
      <button type="submit" disabled={!email} style={{ marginTop: 8 }}>Send the invitation</button>
      {err ? <p className="error">{err}</p> : null}
      {out ? <p className="ok" data-testid="invite-link">Invitation sent to {out.email} ({out.mail.delivered ? `by ${out.mail.transport}` : 'mail not delivered'}). Link to share another way: <code>{out.link}</code></p> : null}
    </form>
  );
}

function SettingsForm({ settings, manage, onSave }: { settings: SafetySettings; manage: boolean; onSave: (s: SafetySettings) => Promise<void> }) {
  const [s, setS] = useState<SafetySettings>(settings);
  const rangeLocked = heartRateRuleLocked(settings);
  const num = (k: keyof SafetySettings, nullable = false) => (
    <input type="number" aria-label={String(k).replace(/_/g, ' ')} value={(s[k] as number | null) ?? ''} disabled={!manage}
      onChange={(e) => setS({ ...s, [k]: e.target.value === '' ? (nullable ? null : 0) : Number(e.target.value) })} style={{ width: 90 }} />
  );
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); const { heart_rate_rule: _locked, ...rest } = s; void onSave(rest as SafetySettings); }}>
      {rangeLocked
        ? <p className="muted" data-testid="settings-range-locked">{HEART_RATE_LOCKED_WORDS}</p>
        : <p className="muted">Set by a carer for this person. An empty heart-rate bound means no heart-rate rule; there is no built-in range.</p>}
      <table><tbody>
        <tr><td>Quiet hours</td><td><input type="time" aria-label="Quiet hours start" value={s.quiet_start.slice(0, 5)} disabled={!manage} onChange={(e) => setS({ ...s, quiet_start: e.target.value })} /> to <input type="time" aria-label="Quiet hours end" value={s.quiet_end.slice(0, 5)} disabled={!manage} onChange={(e) => setS({ ...s, quiet_end: e.target.value })} /></td></tr>
        <tr><td>Check-in every (minutes)</td><td>{num('checkin_min_minutes')} to {num('checkin_max_minutes')}</td></tr>
        <tr><td>Repeat after (s) / check sensors after (s)</td><td>{num('repeat_after_s')} / {num('sensor_check_after_s')}</td></tr>
        {rangeLocked ? null : <tr><td>Heart rate range (bpm)</td><td>{num('heart_rate_min', true)} to {num('heart_rate_max', true)}</td></tr>}
        <tr><td>No movement window (s) / movement floor</td><td>{num('no_movement_window_s')} / {num('movement_floor_steps')}</td></tr>
        <tr><td>Off wrist alert (min) / battery alert (%) / no sync alert (min)</td><td>{num('off_wrist_alert_minutes')} / {num('battery_alert_percent')} / {num('sync_alert_minutes')}</td></tr>
        <tr><td>Missed check-ins before escalation / wait for acknowledgement (min)</td><td>{num('missed_checkins_before_escalation')} / {num('ack_wait_minutes')}</td></tr>
        <tr><td>Wait after the second / third step before moving on (min; blank = the same wait)</td><td>{num('ack_wait_tier2_minutes', true)} / {num('ack_wait_tier3_minutes', true)}<span className="muted"> · a step whose every message fails is moved on at once</span></td></tr>
        <tr><td>Test message to each contact every (days; 0 = off)</td><td>{num('test_alert_every_days')}</td></tr>
        <tr><td>&quot;Are you OK?&quot; waits (s) before an SOS</td><td>{num('ask_first_wait_s')}</td></tr>
        <tr data-testid="help-confirm-row"><td>After the Help button the watch asks &quot;Do you need help?&quot; for (s; 0 = sends at once)</td><td>{num('help_confirm_s')}<span className="muted"> · no answer sends help; only &quot;No, I&apos;m fine&quot; cancels, and that is recorded with who and when</span></td></tr>
        <tr data-testid="sos-test-row"><td>Help-button test every (days; 0 = off)</td><td>{num('sos_test_every_days')}<span className="muted"> · by day, the watch asks the person to press Help; a test that is not passed is a notice to the circle</span></td></tr>
        <tr data-testid="fallback-row"><td>Help or a possible fall not yet delivered: use the fallback after (s; 30 to 900)</td><td>{num('fallback_after_s')}<span className="muted"> · the watch keeps trying the internet either way; the fallback only records it on the watch, nothing is sent by another route yet</span></td></tr>
        {rangeLocked ? null : <tr><td>Heart rate counts as outside the range after (readings in a row) over at least (s)</td><td>{num('heart_rate_confirm_readings')} / {num('heart_rate_confirm_seconds')}</td></tr>}
        <tr><td>Watch off the wrist at night: notice after (min)</td><td>{num('night_off_wrist_minutes')}</td></tr>
        <tr><td>Fall detection (the watch asks first, then an SOS with location)</td><td>
          <label><input type="checkbox" checked={s.fall_detection_enabled} disabled={!manage} onChange={(e) => setS({ ...s, fall_detection_enabled: e.target.checked })} /> on for this person</label>
          {' '}· countdown (s) {num('fall_countdown_s')}
        </td></tr>
        <tr><td>After &quot;I&apos;m OK&quot; to a fall: ask again after (min)</td><td>{num('fall_follow_up_minutes')}<span className="muted"> · the circle is told once; no answer to the follow-up is an SOS</span></td></tr>
        <tr><td>No movement for too long: alert after (min) by day / at night (0 = off)</td><td>{num('inactivity_alert_minutes')} / {num('night_inactivity_alert_minutes')}<span className="muted"> · while the watch is on the wrist and in touch; the count starts when quiet hours end</span></td></tr>
        <tr><td>Fall thresholds: impact (g) / still for (s) / movement above (g)</td><td>{num('fall_impact_g')} / {num('fall_still_seconds')} / {num('fall_still_threshold_g')}<span className="muted"> · settings, not medical claims; accuracy on real devices is unmeasured</span></td></tr>
        <tr><td>A planned visit counts as late with no arrival after (min)</td><td>{num('visit_late_minutes')}<span className="muted"> · a notice to the coordinator and an extra check-in; missed at the window&apos;s end is an alert</span></td></tr>
        <tr><td>Hydration prompt every (min; 0 = off)</td><td>{num('hydration_every_minutes')}<span className="muted"> · in waking hours, as a reminder the watch asks</span></td></tr>
        <tr><td>Usual wake time / morning check after (min)</td><td><input type="time" aria-label="Usual wake time" value={s.usual_wake_time.slice(0, 5)} disabled={!manage} onChange={(e) => setS({ ...s, usual_wake_time: e.target.value })} /> / {num('wake_grace_minutes')}</td></tr>
      </tbody></table>
      {manage ? <button type="submit">Save settings</button> : <p className="muted">Only an administrator may change these.</p>}
    </form>
  );
}


function PlanVisit({ circle, onPlan, busy }: { circle: CircleMember[]; onPlan: (b: { planned_start: string; planned_end: string; carer_member_id: string | null; carer_name: string; purpose: string; tasks: string[] }) => void; busy: boolean }) {
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [member, setMember] = useState('');
  const [purpose, setPurpose] = useState('');
  const [tasks, setTasks] = useState('');
  const [problem, setProblem] = useState('');
  const carers = circle.filter((m) => m.active !== false);
  return (
    <form className="card" onSubmit={(e) => {
      e.preventDefault();
      const why = visitWindowProblem(start, end);
      setProblem(why ?? '');
      if (why) return;
      const chosen = carers.find((m) => m.id === member);
      onPlan({ planned_start: new Date(start).toISOString(), planned_end: new Date(end).toISOString(), carer_member_id: member || null,
        carer_name: chosen?.display_name ?? '', purpose, tasks: tasks.split('\n').map((t) => t.trim()).filter(Boolean) });
      setStart(''); setEnd(''); setPurpose(''); setTasks('');
    }}>
      <strong>Plan a visit</strong>
      <div className="row">
        <label>From <input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} required /></label>
        <label>To <input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} required /></label>
        <label>Carer <select value={member} onChange={(e) => setMember(e.target.value)}><option value="">Not chosen yet</option>{carers.map((m) => <option key={m.id} value={m.id}>{m.display_name}</option>)}</select></label>
      </div>
      <label>Purpose <input value={purpose} onChange={(e) => setPurpose(e.target.value)} maxLength={200} /></label>
      <label>Tasks, one per line <textarea value={tasks} onChange={(e) => setTasks(e.target.value)} rows={3} /></label>
      <button type="submit" disabled={busy}>Plan the visit</button>
      {problem ? <p className="error" role="alert">{problem}</p> : null}
      <p className="muted">With no arrival, the server marks the visit late after the set minutes (a notice) and missed at the window&apos;s end (an alert), and IRA asks the person an extra check-in.</p>
    </form>
  );
}

function DepartForm({ busy, tasks, onDepart }: { busy: boolean; tasks: string[]; onDepart: (b: { outcome: Exclude<VisitOutcome, ''>; notes: string; handover: string; tasks_done: string[] }) => void }) {
  const [outcome, setOutcome] = useState<Exclude<VisitOutcome, ''>>('all_well');
  const [handover, setHandover] = useState('');
  const [notes, setNotes] = useState('');
  return (
    <form className="row" onSubmit={(e) => { e.preventDefault(); onDepart({ outcome, notes, handover, tasks_done: tasks }); }}>
      <label>Outcome <select value={outcome} onChange={(e) => setOutcome(e.target.value as Exclude<VisitOutcome, ''>)}>{(Object.keys(VISIT_OUTCOME_WORDS) as Exclude<VisitOutcome, ''>[]).map((o) => <option key={o} value={o}>{VISIT_OUTCOME_WORDS[o]}</option>)}</select></label>
      <label>Notes <input value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={4000} /></label>
      <label>Handover <input value={handover} onChange={(e) => setHandover(e.target.value)} maxLength={4000} /></label>
      <button type="submit" disabled={busy}>Carer has left: record the visit</button>
    </form>
  );
}


/** R30 (D-161): the choices the server accepts (care/personal.py VOLUME_RANGE 0.5 to 1.0, TEXT_SCALE_RANGE 1.0 to 1.6). */
const VOLUME_CHOICES: [string, string][] = [['0.5', 'Quiet'], ['0.65', 'Quieter than usual'], ['0.8', 'Usual'], ['0.9', 'Louder'], ['1', 'Loudest']];
const TEXT_SIZE_CHOICES: [string, string][] = [['1', 'Usual'], ['1.2', 'Larger'], ['1.4', 'Large'], ['1.6', 'Largest']];

const PROFILE_WORDS = {
  pace: { slow: 'Slow: IRA speaks more slowly and leaves longer pauses', normal: 'Normal' },
  prompting_level: { light: 'Light: one quiet question, no repeat', standard: 'Standard: one repeat after a minute', full: 'Full: repeats sooner, twice' },
} as const;

function ProfileForm({ profile, circle, onSave, busy }: { profile: CommunicationProfile; circle: CircleMember[]; onSave: (b: CommunicationProfile) => void; busy: boolean }) {
  const [p, setP] = useState<CommunicationProfile>(profile);
  const consented = profile.topics_consented === true;
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); onSave(p); }}>
      <strong>How IRA speaks to this person</strong>
      <p className="muted">Set by the person or their representative{profile.updated_by_role ? ` (last changed by the ${profile.updated_by_role})` : ''}. Applied on the watch and the phone.</p>
      <table><tbody>
        <tr><td>Pace</td><td><select aria-label="Pace" value={p.pace} onChange={(e) => setP({ ...p, pace: e.target.value as CommunicationProfile['pace'] })}>{(Object.keys(PROFILE_WORDS.pace) as CommunicationProfile['pace'][]).map((k) => <option key={k} value={k}>{PROFILE_WORDS.pace[k]}</option>)}</select></td></tr>
        <tr><td>Volume on the watch</td><td>
          <select aria-label="Volume on the watch" value={String(p.volume ?? 0.8)} onChange={(e) => setP({ ...p, volume: Number(e.target.value) })}>
            {VOLUME_CHOICES.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
          </select>
          <span className="muted"> · help and fall lines always play at the loudest</span>
        </td></tr>
        <tr><td>Text size on the watch</td><td>
          <select aria-label="Text size on the watch" value={String(p.text_scale ?? 1.0)} onChange={(e) => setP({ ...p, text_scale: Number(e.target.value) })}>
            {TEXT_SIZE_CHOICES.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
          </select>
        </td></tr>
        <tr><td>Prompting</td><td><select aria-label="Prompting" value={p.prompting_level} onChange={(e) => setP({ ...p, prompting_level: e.target.value as CommunicationProfile['prompting_level'] })}>{(Object.keys(PROFILE_WORDS.prompting_level) as CommunicationProfile['prompting_level'][]).map((k) => <option key={k} value={k}>{PROFILE_WORDS.prompting_level[k]}</option>)}</select></td></tr>
        <tr><td>Channels</td><td>
          <label><input type="checkbox" checked={p.voice_on} onChange={(e) => setP({ ...p, voice_on: e.target.checked })} /> voice</label>{' '}
          <label><input type="checkbox" checked={p.touch_on} onChange={(e) => setP({ ...p, touch_on: e.target.checked })} /> touch</label>{' '}
          <label><input type="checkbox" checked={p.vibration_on} onChange={(e) => setP({ ...p, vibration_on: e.target.checked })} /> vibration</label>
          <span className="muted"> · a safety question is always spoken</span>
        </td></tr>
        <tr><td>When a worry repeats, offer</td><td><select aria-label="When a worry repeats, offer" value={p.redirect_member_id ?? ''} onChange={(e) => setP({ ...p, redirect_member_id: e.target.value || null })}><option value="">the carer</option>{circle.map((m) => <option key={m.id} value={m.id}>{m.display_name}</option>)}</select></td></tr>
        <tr><td>Familiar topics</td><td><input value={p.familiar_topics.join(', ')} disabled={!consented} onChange={(e) => setP({ ...p, familiar_topics: e.target.value.split(',').map((t) => t.trim()).filter(Boolean) })} placeholder={consented ? 'the garden, the grandchildren' : 'needs the topics consent'} /></td></tr>
        <tr><td>Topics to avoid</td><td><input value={p.topics_avoid.join(', ')} disabled={!consented} onChange={(e) => setP({ ...p, topics_avoid: e.target.value.split(',').map((t) => t.trim()).filter(Boolean) })} placeholder={consented ? 'the accident' : 'needs the topics consent'} /></td></tr>
      </tbody></table>
      {!consented ? <p className="muted">Topic lists are used only once the person&apos;s &quot;topics&quot; consent is recorded on the Consent tab.</p> : null}
      <button type="submit" disabled={busy}>Save how IRA speaks</button>
    </form>
  );
}

const REMINDER_WORDS: Record<Reminder['status'], string> = {
  pending: 'Waiting', asked: 'Asked on the watch', confirming: 'Checking once more', confirmed: 'Done', snoozed: 'Asked again later',
  skipped: 'Not today', missed: 'No answer', cancelled: 'Cancelled',
};

function RemindersCard({ reminders, busy, onAdd, onAct }: { reminders: Reminder[]; busy: boolean; onAdd: (text: string, dueAt: string) => void; onAct: (id: string, action: 'confirm' | 'snooze' | 'skip' | 'cancel') => void }) {
  const [text, setText] = useState('');
  const [due, setDue] = useState('');
  return (
    <div className="card">
      <strong>Reminders</strong>
      <p className="muted">From conversation (&quot;remind me to ring Sravani at three&quot;), from here, or the hydration setting. The watch asks at the time; a dose is confirmed in two steps.</p>
      <table><thead><tr><th>When</th><th>What</th><th>From</th><th>State</th><th></th></tr></thead><tbody>
        {reminders.map((r) => (
          <tr key={r.id}><td className="muted">{r.due_at.slice(0, 16).replace('T', ' ')}</td><td>{r.kind === 'hydration' ? 'A drink of water' : r.kind === 'medication' ? `Medication: ${r.text}` : r.text}</td><td>{r.source}</td>
            <td><span className={`pill ${r.status === 'confirmed' ? 'ok' : r.status === 'missed' ? 'urgent' : 'grey'}`}>{REMINDER_WORDS[r.status]}</span></td>
            <td className="row">{['pending', 'asked', 'confirming', 'snoozed'].includes(r.status) ? (<>
              <button disabled={busy} onClick={() => onAct(r.id, 'confirm')}>Done</button>
              <button disabled={busy} onClick={() => onAct(r.id, 'snooze')}>Later</button>
              <button disabled={busy} onClick={() => onAct(r.id, 'skip')}>Skip</button>
            </>) : null}</td></tr>
        ))}
      </tbody></table>
      <form className="row" onSubmit={(e) => { e.preventDefault(); if (text && due) { onAdd(text, new Date(due).toISOString()); setText(''); setDue(''); } }}>
        <label>Remind them to <input value={text} onChange={(e) => setText(e.target.value)} maxLength={200} required /></label>
        <label>at <input type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} required /></label>
        <button type="submit" disabled={busy}>Add the reminder</button>
      </form>
    </div>
  );
}

function MemoryRow({ m, busy, mayChange, onSave, onForget }: { m: Memory; busy: boolean; mayChange: boolean; onSave: (summary: string) => void; onForget: () => void }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(m.summary);
  return (
    <tr>
      <td className="muted">{m.day}{m.edited_at ? <div className="pill grey">edited by the {m.edited_by || 'person'}</div> : null}</td>
      <td style={{ whiteSpace: 'pre-line' }}>{editing ? <textarea value={text} onChange={(e) => setText(e.target.value)} rows={4} style={{ width: '100%' }} aria-label={`What IRA remembers for ${m.day}`} /> : m.summary}</td>
      <td className="muted">{m.exchanges} exchanges</td>
      <td className="row">
        {mayChange ? (<>
          {editing ? <button disabled={busy} onClick={() => { onSave(text); setEditing(false); }}>Save</button> : <button disabled={busy} onClick={() => setEditing(true)}>Change</button>}
          <button disabled={busy} onClick={onForget}>Clear this day</button>
        </>) : null}
      </td>
    </tr>
  );
}
