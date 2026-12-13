import type { AlertOutcome,
  AccessEntry, AccessSummary, Alert, Checkin, CircleMember, Consent, ConsentList, ConsentAuthority, ConsentRecordBody, Device, Medication, MedicationEvent, Person,
  AccessNotes, HomeUpdate, PauseBody, InvitationOut, InvitationRow, Memory, PlanSummary, OpsStatus, PersonStatus, Reading, Reminder, Report, Routine, SafetySettings, SearchResponse, Transcript, Visit, VisitCreate, VisitDepart, WorkspaceList, CommunicationProfile, Overview, Capability, ActivitySummary, Permissions, CarePlan, CarePlanDraft, SearchHit, Caseload, PlannedVisit, StaffMember,
  TwoStep,
} from './types';
import type { ResearchResult, ResearchSample } from './research';
import type { ExperienceResponse } from './audience';
import type { AdminMe, Instruction, StepUpResult } from './deviceAdmin';
import type { AuditEntry, Fleet, Health, Lookup, Organisations, Updates } from './operator';

/** `body` is the server's answer as sent, when it was readable, so a screen can read a code
 *  the message alone does not carry (a refusal that asks the person to confirm who they are). */
export class ApiError extends Error {
  constructor(public readonly status: number, message: string, public readonly body?: unknown) { super(message); }
}

/** `refreshToken`, when present, lets an expired access token be renewed (POST /auth/refresh)
 *  without sending the carer back to the sign-in page in the middle of a shift. */
export interface Session { baseUrl: string; accessToken: string; refreshToken?: string; workspaceId: string | null; role: string }

/** What renewing the sign-in came to. 'offline': the server could not be reached or could not
 *  answer, so nothing is signed out for that. 'expired': the server refused the refresh token. */
export type RenewOutcome = 'renewed' | 'expired' | 'offline';

type Fetch = typeof fetch;

/** One renewal per refresh token at a time, shared by every Api object on the page: the people
 *  list, the alerts and the live view all meeting an expired token at once renew it once. */
const renewals = new Map<string, Promise<{ outcome: RenewOutcome; accessToken?: string }>>();

/** The dashboard's view of the backend. Browser-side; the token stays in session storage. */
export class Api {
  private readonly s: Session;
  /** Told the new access token after a renewal, so the stored session can keep it. */
  onRenewed?: (accessToken: string) => void;
  /** Called when the server refuses because two-step sign-in must be set up first (D-159). */
  onTwoStepRequired?: () => void;

  // `fetch` is wrapped rather than passed bare: calling the browser's fetch with another `this` throws.
  constructor(session: Session, private readonly f: Fetch = (input, init) => fetch(input, init)) {
    this.s = { ...session };
  }

  /** Renew the access token with the refresh token. Never loops; shared by concurrent callers. */
  async renew(): Promise<RenewOutcome> {
    const refresh = this.s.refreshToken;
    if (!refresh) return 'expired';
    let pending = renewals.get(refresh);
    if (!pending) {
      pending = (async () => {
        let r: Response;
        try {
          r = await this.f(`${this.s.baseUrl}/auth/refresh`, { method: 'POST', headers: { Authorization: `Bearer ${refresh}`, Accept: 'application/json' } });
        } catch {
          return { outcome: 'offline' as const };
        }
        if (!r.ok) return { outcome: r.status >= 500 || r.status === 429 ? 'offline' as const : 'expired' as const };
        try {
          const data = (await r.json()) as { access_token?: string };
          return data.access_token ? { outcome: 'renewed' as const, accessToken: data.access_token } : { outcome: 'expired' as const };
        } catch {
          return { outcome: 'offline' as const };
        }
      })().finally(() => { renewals.delete(refresh); });
      renewals.set(refresh, pending);
    }
    const out = await pending;
    if (out.outcome === 'renewed' && out.accessToken) {
      this.s.accessToken = out.accessToken;
      this.onRenewed?.(out.accessToken);
    }
    return out.outcome;
  }

  /** Sign in. A cloud deployment signs in by email (/auth/cloud/login); a private
   *  one has no such route (404) and uses the owner account at /auth/token. */
  /** Sign in. `code` is the one-time code from the person's authenticator app; the server asks for
   *  it (401 with `second_factor`) once the password was right and the account has a second factor,
   *  and `secondFactorWanted` tells the sign-in page to show the code field instead of "wrong
   *  password" (D-159). */
  static async login(baseUrl: string, username: string, password: string, f: Fetch = (input, init) => fetch(input, init), code?: string) {
    const form = { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' } };
    const extra: Record<string, string> = code ? { totp_code: code } : {};
    let r = await f(`${baseUrl}/auth/cloud/login`, { ...form, body: new URLSearchParams({ email: username, password, ...extra }).toString() });
    if (r.status === 404) {
      r = await f(`${baseUrl}/auth/token`, { ...form, body: new URLSearchParams({ username, password, grant_type: 'password', ...extra }).toString() });
    }
    if (r.status === 401) {
      const b = await bodyOf(r);
      if (secondFactorWanted(b)) throw new ApiError(401, code ? 'That code was not accepted. Enter the current code from your authenticator app.' : 'Enter the code from your authenticator app.', b);
      throw new ApiError(401, 'Wrong username or password.', b);
    }
    if (!r.ok) throw new ApiError(r.status, await detail(r));
    return (await r.json()) as { access_token: string; refresh_token: string };
  }

  /** Whether this account must use two-step sign-in, and by when (GET /care/two-step, D-159). */
  twoStep() { return this.req<TwoStep>('GET', '/api/v1/care/two-step'); }
  /** Start enrolling an authenticator: the key to type in, shown once. The password proves it is the account holder. */
  totpEnroll(password: string, code?: string) {
    return this.req<{ provisioning_uri: string; secret: string; replaces_active_factor?: boolean; enrolment_token?: string | null }>(
      'POST', '/auth/totp/enroll', code ? { password, code } : { password }, false);
  }
  /** Finish enrolling: a current code from the new authenticator switches the factor on. */
  totpVerify(code: string, enrolmentToken?: string | null) {
    return this.req<{ verified: boolean; enabled: boolean }>('POST', '/auth/totp/verify', enrolmentToken ? { code, enrolment_token: enrolmentToken } : { code }, false);
  }
  totpStatus() { return this.req<{ enrolled: boolean; enabled: boolean }>('GET', '/auth/totp/status', undefined, false); }

  workspaces() { return this.req<WorkspaceList>('GET', '/api/v1/workspaces', undefined, false); }
  people(includeArchived = false) { return this.req<{ people: Person[] }>('GET', `/api/v1/care/people?include_archived=${includeArchived}`).then((o) => o.people); }
  createPerson(body: { display_name: string; preferred_name: string; timezone: string }) { return this.req<Person>('POST', '/api/v1/care/people', body); }
  status(id: string) { return this.req<PersonStatus>('GET', `/api/v1/care/people/${id}/status`); }
  alerts(openOnly: boolean, personId?: string) {
    const q = `open_only=${openOnly}&limit=500${personId ? `&person_id=${personId}` : ''}`;
    return this.req<{ alerts: Alert[] }>('GET', `/api/v1/care/alerts?${q}`).then((o) => o.alerts);
  }
  alert(id: string) { return this.req<Alert>('GET', `/api/v1/care/alerts/${id}`); }
  /** Ask IRA to check in on this person now (POST /people/{id}/checkins/ask-now). Inside the person's
   *  quiet hours the server refuses in words (quiet_hours), which the caller shows. */
  askNow(personId: string, kind = 'wellbeing') { return this.req<Checkin>('POST', `/api/v1/care/people/${personId}/checkins/ask-now`, { kind }); }
  acknowledge(id: string, note: string, kind: 'on_my_way' | 'arrived' = 'on_my_way') { return this.req<Alert>('POST', `/api/v1/care/alerts/${id}/acknowledge`, { kind, note }); }
  updateHome(personId: string, body: HomeUpdate) { return this.req<Person>('PATCH', `/api/v1/care/people/${personId}`, body); }
  /** Pause check-ins, reminders and talk prompts (R29). Help and falls still open an SOS while paused. */
  pausePerson(personId: string, body: PauseBody) { return this.req<Person>('PATCH', `/api/v1/care/people/${personId}`, { status: 'paused', ...body }); }
  /** Resume by hand. 409 without the person's current monitoring consent (D-157). */
  resumePerson(personId: string) { return this.req<Person>('PATCH', `/api/v1/care/people/${personId}`, { status: 'active' }); }
  /** Unlink a watch (R38): its token stops working at once; it cannot send Help or readings until paired again. */
  revokeDevice(deviceId: string) { return this.req<Device>('POST', `/api/v1/care/devices/${deviceId}/revoke`, {}); }
  accessNotes(alertId: string) { return this.req<AccessNotes>('GET', `/api/v1/care/alerts/${alertId}/access-notes`); }
  resolve(id: string, resolution: string, outcome: AlertOutcome = 'other') { return this.req<Alert>('POST', `/api/v1/care/alerts/${id}/resolve`, { resolution, outcome }); }
  /** The printable incident report of one alert (D-164): the server's own HTML page, carrying the
   *  bearer token the browser would not send on a plain link. Each export is on the access log. */
  incidentReport(id: string) { return this.req<string>('GET', `/api/v1/care/alerts/${id}/incident-report?format=html`, undefined, true, 'text/html'); }
  vitals(id: string, kind?: string, limit = 500) { return this.req<{ vitals: Reading[] }>('GET', `/api/v1/care/people/${id}/vitals?limit=${limit}${kind ? `&kind=${kind}` : ''}`).then((o) => o.vitals); }
  checkins(id: string) { return this.req<{ checkins: Checkin[]; answers_included: boolean }>('GET', `/api/v1/care/people/${id}/checkins?limit=200`); }
  transcripts(id: string, review = false) { return this.req<{ transcripts: Transcript[] }>('GET', `/api/v1/care/people/${id}/transcripts?limit=500${review ? '&review=true' : ''}`).then((o) => o.transcripts); }
  visits(id: string) { return this.req<{ visits: Visit[] }>('GET', `/api/v1/care/people/${id}/visits?limit=200`).then((o) => o.visits); }
  planVisit(id: string, body: VisitCreate) { return this.req<Visit>('POST', `/api/v1/care/people/${id}/visits`, body); }
  arrive(visitId: string) { return this.req<Visit>('POST', `/api/v1/care/visits/${visitId}/arrive`, {}); }
  depart(visitId: string, body: VisitDepart) { return this.req<Visit>('POST', `/api/v1/care/visits/${visitId}/depart`, body); }
  cancelVisit(visitId: string, note = '') { return this.req<Visit>('POST', `/api/v1/care/visits/${visitId}/cancel`, { note }); }
  routines(id: string) { return this.req<{ routines: Routine[] }>('GET', `/api/v1/care/people/${id}/routines`).then((o) => o.routines); }
  addRoutine(id: string, body: { name: string; kind: string; time_of_day: string | null }) { return this.req<Routine>('POST', `/api/v1/care/people/${id}/routines`, body); }
  medications(id: string) { return this.req<{ medications: Medication[] }>('GET', `/api/v1/care/people/${id}/medications`).then((o) => o.medications); }
  addMedication(id: string, body: { name: string; dose: string; times: string[] }) { return this.req<Medication>('POST', `/api/v1/care/people/${id}/medications`, body); }
  medicationEvents(id: string) { return this.req<{ events: MedicationEvent[] }>('GET', `/api/v1/care/people/${id}/medication-events?limit=200`).then((o) => o.events); }
  circle(id: string) { return this.req<{ members: CircleMember[] }>('GET', `/api/v1/care/people/${id}/circle`).then((o) => o.members); }
  addMember(id: string, body: Partial<CircleMember> & { display_name: string; role: string }) { return this.req<CircleMember>('POST', `/api/v1/care/people/${id}/circle`, body); }
  consents(id: string) { return this.req<ConsentList>('GET', `/api/v1/care/people/${id}/consents`); }
  recordConsent(id: string, body: ConsentRecordBody) { return this.req<Consent>('POST', `/api/v1/care/people/${id}/consents`, body); }
  revokeConsent(consentId: string) { return this.req<Consent>('POST', `/api/v1/care/consents/${consentId}/revoke`, {}); }
  /** Who can see this person, in plain words; the server logs the view (D-157). */
  accessSummary(id: string) { return this.req<AccessSummary>('GET', `/api/v1/care/people/${id}/access-summary`); }
  updateMember(memberId: string, body: Partial<Pick<CircleMember, 'active' | 'tier' | 'priority' | 'phone' | 'email' | 'relationship'>>) { return this.req<CircleMember>('PATCH', `/api/v1/care/circle/${memberId}`, body); }
  removeMember(memberId: string) { return this.req<void>('DELETE', `/api/v1/care/circle/${memberId}`); }
  settings(id: string) { return this.req<SafetySettings>('GET', `/api/v1/care/people/${id}/settings`); }
  putSettings(id: string, body: SafetySettings) { return this.req<SafetySettings>('PUT', `/api/v1/care/people/${id}/settings`, body); }
  newDevice(id: string) { return this.req<Device>('POST', `/api/v1/care/people/${id}/devices`, { platform: 'wearos' }); }
  /** Pairs the watch that shows this short code (K7P-4QX) with the person; the watch collects its own pairing. */
  claimWatch(id: string, code: string) { return this.req<Device>('POST', `/api/v1/care/people/${id}/devices/claim`, { code }); }
  reports(id: string, kind?: string) { return this.req<{ reports: Report[] }>('GET', `/api/v1/care/people/${id}/reports?limit=60${kind ? `&kind=${kind}` : ''}`).then((o) => o.reports); }
  generateReport(id: string, kind: string, date: string) { return this.req<Report>('POST', `/api/v1/care/people/${id}/reports/generate`, { kind, date }); }
  search(id: string, q: string) { return this.req<SearchResponse>('GET', `/api/v1/care/people/${id}/history/search?q=${encodeURIComponent(q)}&limit=100`); }
  activity(id: string, days = 7, weeks = 4) { return this.req<ActivitySummary>('GET', `/api/v1/care/people/${id}/activity?days=${days}&weeks=${weeks}`); }
  capabilities() { return this.req<{ capabilities: Capability[] }>('GET', '/api/v1/care/capabilities').then((o) => o.capabilities); }
  overview() { return this.req<Overview>('GET', '/api/v1/care/overview'); }
  profileAccessNotes(id: string) { return this.req<{ allowed: boolean; access_notes: string; home_address: string; emergency_summary: string }>('GET', `/api/v1/care/people/${id}/access-notes`); }
  opsStatus() { return this.req<OpsStatus>('GET', '/api/v1/care/ops/status'); }
  permissions() { return this.req<Permissions>('GET', '/api/v1/care/me/permissions'); }
  /** Which dashboard this account gets (lib/audience.ts): its care circles and whether it manages. */
  experience() { return this.req<ExperienceResponse>('GET', '/api/v1/care/me/experience'); }
  /** Research mode (D-086): recorded or simulated signals only; nothing is stored. */
  researchSamples() { return this.req<{ notice: string; samples: ResearchSample[] }>('GET', '/api/v1/care/research/heart/samples'); }
  runResearch(body: { sample: string } | { recording: unknown }) { return this.req<ResearchResult>('POST', '/api/v1/care/research/heart/run', body); }
  searchAll(q: string) { return this.req<{ query: string; results: SearchHit[] }>('GET', `/api/v1/care/search?q=${encodeURIComponent(q)}`).then((o) => o.results); }
  caseload() { return this.req<Caseload>('GET', '/api/v1/care/caseload'); }
  visitPlan() { return this.req<{ visits: PlannedVisit[] }>('GET', '/api/v1/care/visits').then((o) => o.visits); }
  staff() { return this.req<{ staff: StaffMember[] }>('GET', '/api/v1/care/staff').then((o) => o.staff); }
  setCoordinator(userId: string, coordinator: boolean) { return this.req<{ user_id: string; coordinator: boolean }>('PUT', `/api/v1/care/staff/${userId}/coordinator`, { coordinator }); }
  carePlan(id: string) { return this.req<{ plan: CarePlan | null }>('GET', `/api/v1/care/people/${id}/plan`).then((o) => o.plan); }
  carePlanHistory(id: string) { return this.req<{ versions: CarePlan[] }>('GET', `/api/v1/care/people/${id}/plan/history`).then((o) => o.versions); }
  saveCarePlan(id: string, body: CarePlanDraft) { return this.req<CarePlan>('POST', `/api/v1/care/people/${id}/plan`, body); }
  plan() { return this.req<PlanSummary>('GET', '/api/v1/care/plan'); }
  invite(personId: string, body: { email: string; display_name: string; relationship: string; role: string; tier: number; phone: string; consents: { kind: string; granted: boolean; granted_by: string; granted_by_name: string; authority?: ConsentAuthority; authority_reference?: string }[] }) {
    return this.req<InvitationOut>('POST', `/api/v1/care/people/${personId}/invitations`, body);
  }
  invitations(personId: string) { return this.req<{ invitations: InvitationRow[] }>('GET', `/api/v1/care/people/${personId}/invitations`).then((o) => o.invitations); }
  profile(id: string) { return this.req<CommunicationProfile>('GET', `/api/v1/care/people/${id}/profile`); }
  putProfile(id: string, body: CommunicationProfile) {
    const { person_id: _p, redirect_name: _n, topics_consented: _c, updated_by_role: _r, updated_at: _u, ...rest } = body;
    return this.req<CommunicationProfile>('PUT', `/api/v1/care/people/${id}/profile`, rest);
  }
  reminders(id: string) { return this.req<{ reminders: Reminder[] }>('GET', `/api/v1/care/people/${id}/reminders?limit=100`).then((o) => o.reminders); }
  addReminder(id: string, text: string, dueAt: string) { return this.req<Reminder>('POST', `/api/v1/care/people/${id}/reminders`, { text, due_at: dueAt, kind: 'reminder' }); }
  actOnReminder(reminderId: string, action: 'confirm' | 'snooze' | 'skip' | 'cancel') { return this.req<Reminder>('POST', `/api/v1/care/reminders/${reminderId}/act`, { action, minutes: 10 }); }
  editMemory(id: string, day: string, summary: string) { return this.req<Memory>('PUT', `/api/v1/care/people/${id}/memory/${day}`, { summary }); }
  forgetMemory(id: string, day: string) { return this.req<void>('DELETE', `/api/v1/care/people/${id}/memory/${day}`); }
  /** What IRA remembers, and whether this account may change or clear a day (an older server
   *  does not say; then the buttons are offered and the server still decides). */
  memory(id: string) { return this.req<{ memory: Memory[]; may_change?: boolean }>('GET', `/api/v1/care/people/${id}/memory`).then((o) => ({ memory: o.memory, may_change: o.may_change ?? true })); }
  accessLog(id: string) { return this.req<{ entries: AccessEntry[] }>('GET', `/api/v1/care/people/${id}/access-log?limit=200`).then((o) => o.entries); }
  personDevices(id: string) { return this.req<{ devices: Device[]; count: number }>('GET', `/api/v1/care/people/${id}/devices`).then((o) => o.devices); }

  /** The operator console (D-137): aggregates across every organisation, behind the same grant. */
  operatorOrganisations() { return this.req<Organisations>('GET', '/api/v1/care/operator/organisations', undefined, false); }
  operatorFleet() { return this.req<Fleet>('GET', '/api/v1/care/operator/fleet', undefined, false); }
  operatorHealth() { return this.req<Health>('GET', '/api/v1/care/operator/health', undefined, false); }
  operatorUpdates() { return this.req<Updates>('GET', '/api/v1/care/operator/updates', undefined, false); }
  operatorAudit() { return this.req<{ entries: AuditEntry[]; count: number }>('GET', '/api/v1/care/operator/audit', undefined, false).then((o) => o.entries); }
  operatorLookup(query: string, reason: string) { return this.req<Lookup>('POST', '/api/v1/care/operator/support/lookups', { query, reason }, false); }

  /** Deployment administration (D-085, D-089): a grant the operator writes, never a care role. */
  deploymentAdminMe() { return this.req<AdminMe>('GET', '/api/v1/care/deployment-admin/me'); }
  deviceInstructions(tenantId: string, workspaceId: string, deviceId: string) {
    const q = `tenant_id=${encodeURIComponent(tenantId)}&workspace_id=${encodeURIComponent(workspaceId)}&device_id=${encodeURIComponent(deviceId)}`;
    return this.req<{ instructions: Instruction[] }>('GET', `/api/v1/care/deployment-admin/device-instructions?${q}`).then((o) => o.instructions);
  }
  issueDeviceInstruction(body: { tenant_id: string; workspace_id: string; device_id: string; action: string; minutes: number; reason: string }) {
    return this.req<Instruction>('POST', '/api/v1/care/deployment-admin/device-instructions', body);
  }
  approveDeviceInstruction(id: string, target: { tenant_id: string; workspace_id: string }) {
    return this.req<Instruction>('POST', `/api/v1/care/deployment-admin/device-instructions/${encodeURIComponent(id)}/approve`, target);
  }
  revokeDeviceInstruction(id: string, target: { tenant_id: string; workspace_id: string }, reason: string) {
    return this.req<Instruction>('POST', `/api/v1/care/deployment-admin/device-instructions/${encodeURIComponent(id)}/revoke`, { ...target, reason });
  }

  /** Confirm who you are again (step-up). The access token the server answers with replaces
   *  the stored one through the same path a renewal takes, so the next page keeps it. The
   *  password is sent once and kept nowhere. */
  async stepUp(password: string, totpCode?: string): Promise<StepUpResult> {
    const body: { password: string; totp_code?: string } = { password };
    if (totpCode) body.totp_code = totpCode;
    let r: Response;
    try {
      r = await this.f(`${this.s.baseUrl}/auth/step-up`, { method: 'POST', headers: { Authorization: `Bearer ${this.s.accessToken}`, Accept: 'application/json', 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    } catch {
      throw new ApiError(0, 'No connection to the server.');
    }
    if (r.status === 401) throw new ApiError(401, 'Wrong password or code.', await bodyOf(r));
    if (r.status === 503) throw new ApiError(503, 'Confirming who you are is not possible right now: the sign-in service is unavailable. Try again shortly.', await bodyOf(r));
    if (!r.ok) { const b = await bodyOf(r); throw new ApiError(r.status, detailOf(b, r.status), b); }
    const out = (await r.json()) as StepUpResult;
    if (!out.access_token) throw new ApiError(0, 'The server did not answer with a new sign-in.');
    this.s.accessToken = out.access_token;
    this.onRenewed?.(out.access_token);
    return out;
  }

  private async req<T>(method: string, path: string, body?: unknown, workspace = true, accept = 'application/json'): Promise<T> {
    const headers: Record<string, string> = { Authorization: `Bearer ${this.s.accessToken}`, Accept: accept };
    if (workspace) {
      if (!this.s.workspaceId) throw new ApiError(0, 'No care organisation selected.');
      headers['X-Workspace-ID'] = this.s.workspaceId;
    }
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    const once = async () => {
      headers.Authorization = `Bearer ${this.s.accessToken}`;
      try {
        return await this.f(this.s.baseUrl + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
      } catch {
        throw new ApiError(0, 'No connection to the server.');
      }
    };
    let r = await once();
    // A request refused with 401 was refused before anything happened, so sending it again
    // after renewing cannot do anything twice. A second 401 is final.
    if (r.status === 401 && this.s.refreshToken) {
      const renewed = await this.renew();
      if (renewed === 'offline') throw new ApiError(0, 'No connection to the server. Your sign-in will be renewed when it is back.');
      if (renewed === 'renewed') r = await once();
    }
    if (r.status === 401) throw new ApiError(401, 'Please sign in again.');
    if (!r.ok) {
      const b = await bodyOf(r);
      // D-159: after the grace, every care route refuses until two-step sign-in is set up. The
      // account is taken to the page that sets it up; the refusal is still thrown for the caller.
      if (r.status === 403 && twoStepRequired(b)) this.onTwoStepRequired?.();
      throw new ApiError(r.status, detailOf(b, r.status), b);
    }
    if (r.status === 204) return undefined as T;
    if (accept === 'text/html') return (await r.text()) as T;
    return (await r.json()) as T;
  }
}

/** A 401 that asks for a second factor rather than saying the password was wrong. */
export function secondFactorWanted(body: unknown): boolean {
  return !!body && typeof body === 'object' && typeof (body as { second_factor?: unknown }).second_factor === 'string';
}

/** A 403 saying two-step sign-in must be set up before the care routes can be used (D-159). */
export function twoStepRequired(body: unknown): boolean {
  return !!body && typeof body === 'object' && (body as { error_code?: unknown }).error_code === 'two_step_required';
}

async function detail(r: Response): Promise<string> {
  return detailOf(await bodyOf(r), r.status);
}

async function bodyOf(r: Response): Promise<unknown> {
  try { return await r.json(); } catch { return undefined; }
}

/** A field name from the server, as words: "planned_end" reads "planned end". */
function fieldWords(field: unknown): string {
  return String(field).replace(/[_.]/g, ' ').trim();
}

/** The server's reason, in words (D-139: a refusal is explained, never shown as a bare status number).
 *  The care API wraps every error as {error_code, message, safe_details?} (core/runtime/errors.py); a
 *  validation refusal names the fields it could not accept in safe_details.fields. Older shapes carry
 *  `detail` as a string or as {message}. With no words at all, the status is a detail after the words. */
export function detailOf(body: unknown, status: number): string {
  const b = body && typeof body === 'object' ? (body as Record<string, unknown>) : {};
  const details = b.safe_details && typeof b.safe_details === 'object' ? (b.safe_details as Record<string, unknown>) : {};
  if (b.error_code === 'validation_error' && Array.isArray(details.fields) && details.fields.length) {
    return `Something in the form was not accepted: ${details.fields.map(fieldWords).join(', ')}. Check those and try again.`;
  }
  if (typeof b.message === 'string' && b.message) return b.message;
  const d = b.detail;
  if (typeof d === 'string') return d;
  if (d && typeof d === 'object' && typeof (d as { message?: unknown }).message === 'string') return (d as { message: string }).message;
  if (Array.isArray(d) && d.length && typeof d[0] === 'object') {
    // FastAPI's own validation shape, when the envelope is not installed: [{loc, msg}].
    const fields = d.map((x) => fieldWords(((x as { loc?: unknown[] }).loc ?? []).slice(-1)[0] ?? 'a field'));
    return `Something in the form was not accepted: ${fields.join(', ')}. Check those and try again.`;
  }
  return `The server could not do that: it answered with status ${status}. Try again; if it keeps happening, tell the care team.`;
}

export type { Reading } from './types';
