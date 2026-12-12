/**
 * Plain words for every value the server stores as a code (docs/design/UI.md, "Words"). A screen
 * never shows a code: not "wellbeing · answered", not "fresh", not "tier 1", not "care_organisation".
 * Each table has a fallback that spells the code out with spaces, so an unknown value still reads,
 * and no_developer_words.test.ts keeps the raw codes off the screens.
 */

const spell = (code: string | null | undefined): string => (code ?? '').replace(/_/g, ' ').trim();
const cap = (s: string): string => (s ? s[0].toUpperCase() + s.slice(1) : s);

/** What a reading measures: care_vitals.kind. */
export const READING_WORDS: Record<string, string> = {
  heart_rate: 'Heart rate', steps: 'Steps', movement: 'Movement', on_wrist: 'On the wrist', battery: 'Watch battery',
  spo2: 'Blood oxygen', skin_temperature: 'Skin temperature', sleep: 'Sleep',
};
export const readingWords = (kind: string): string => READING_WORDS[kind] ?? cap(spell(kind));

/** How old a reading is (view.ts freshness): the pill's word. */
export const FRESHNESS_WORDS: Record<string, string> = { fresh: 'Current', stale: 'Old', unavailable: 'No reading' };
export const freshnessWords = (state: string): string => FRESHNESS_WORDS[state] ?? cap(spell(state));

/** What a check-in asked: care_checkins.question_kind. */
export const CHECKIN_KIND_WORDS: Record<string, string> = {
  wellbeing: 'How are you', safety: 'Safety check', medication: 'Medication', hydration: 'Drinking enough',
  meal: 'Meals', mood: 'Mood', pain: 'Pain', plans: 'Plans for the day', reminder: 'Reminder',
};
export const checkinKindWords = (kind: string): string => CHECKIN_KIND_WORDS[kind] ?? cap(spell(kind));

/** How a check-in ended: care_checkins.status. */
export const CHECKIN_STATUS_WORDS: Record<string, string> = {
  scheduled: 'Not asked yet', asked: 'Asked, waiting for an answer', repeated: 'Asked again, waiting for an answer',
  answered: 'Answered', missed: 'No answer', skipped_quiet: 'Skipped, quiet hours', cancelled: 'Cancelled', escalated: 'No answer, people were called',
};
export const checkinStatusWords = (status: string): string => CHECKIN_STATUS_WORDS[status] ?? cap(spell(status));

/** How serious an alert is: care_alerts.severity, as the pill's word. */
export const SEVERITY_WORDS: Record<string, string> = { sos: 'Help', urgent: 'Urgent', notice: 'Notice' };
export const severityWords = (severity: string): string => SEVERITY_WORDS[severity] ?? cap(spell(severity));

/** Where an alert stands: care_alerts.status. */
export const ALERT_STATUS_WORDS: Record<string, string> = {
  asking: 'Asking the person first', open: 'Open, nobody has responded yet', escalating: 'Calling the circle',
  acknowledged: 'Someone is on the way', resolved: 'Resolved', cancelled: 'Cancelled',
};
export const alertStatusWords = (status: string): string => ALERT_STATUS_WORDS[status] ?? cap(spell(status));

/** Whether a person is being looked after: care_people.status. */
export const PERSON_STATUS_WORDS: Record<string, string> = { active: 'being looked after', paused: 'monitoring paused', archived: 'no longer looked after' };
export const personStatusWords = (status: string): string => PERSON_STATUS_WORDS[status] ?? spell(status);

/** A time zone as a place: "Europe/London" reads "London time". */
export const timezoneWords = (tz: string): string => {
  const city = tz.split('/').pop()?.replace(/_/g, ' ') ?? tz;
  return tz === 'UTC' ? 'UTC' : `${city} time`;
};

/** A watch's pairing state: care_devices.status. */
export const DEVICE_STATUS_WORDS: Record<string, string> = { paired: 'paired', pending: 'waiting to be paired', revoked: 'unpaired' };
export const deviceStatusWords = (status: string): string => DEVICE_STATUS_WORDS[status] ?? spell(status);

/** A dose's state: care_medication_events.status, and how it was confirmed. */
export const DOSE_WORDS: Record<string, string> = { due: 'Due', taken: 'Taken', missed: 'Missed', skipped: 'Not today', unknown: 'Not known' };
export const doseWords = (status: string): string => DOSE_WORDS[status] ?? cap(spell(status));
export const CONFIRMED_VIA_WORDS: Record<string, string> = {
  checkin: 'said on the watch', family: 'family confirmed', carer: 'carer confirmed', device: 'the watch saw it', none: '',
};
export const confirmedViaWords = (via: string): string => CONFIRMED_VIA_WORDS[via] ?? spell(via);

/** A circle member's role: care_circle.role. */
export const ROLE_WORDS: Record<string, string> = {
  family: 'Family', carer: 'Carer', clinician: 'Clinician', care_organisation: 'Care organisation', self: 'The person',
  workspace_admin: 'Manager', member: 'Staff', viewer: 'Viewer',
};
export const roleWords = (role: string): string => ROLE_WORDS[role] ?? cap(spell(role));

/** A routine's kind. */
export const ROUTINE_WORDS: Record<string, string> = { meal: 'Meal', medication: 'Medication', activity: 'Activity', sleep: 'Sleep', social: 'Company', other: 'Other' };
export const routineWords = (kind: string): string => ROUTINE_WORDS[kind] ?? cap(spell(kind));

/** A consent's kind and who gave it. */
export const CONSENT_WORDS: Record<string, string> = {
  transcripts_family: 'Family may read conversations', transcripts_carer: 'Carers may read conversations',
  transcripts_organisation: 'The care organisation may read conversations', health_data_family: 'Family may see health readings',
  data_retention: 'How long records are kept', topics: 'IRA may use familiar topics', activity_sharing: 'The watch may share an activity estimate',
};
export const consentWords = (kind: string): string => CONSENT_WORDS[kind] ?? cap(spell(kind));
export const GRANTED_BY_WORDS: Record<string, string> = { person: 'the person', legal_representative: 'their legal representative' };
export const grantedByWords = (by: string): string => GRANTED_BY_WORDS[by] ?? spell(by);
/** Who, in law, gave a consent (D-157): the person, an attorney under a Lasting Power of Attorney, a court deputy or another representative. */
export const AUTHORITY_WORDS: Record<string, string> = {
  person: 'the person', lasting_power_of_attorney: 'their attorney under a Lasting Power of Attorney',
  court_deputy: 'their court-appointed deputy', other_legal_representative: 'their legal representative',
};
export const authorityWords = (c: { granted_by: string; authority?: string | null; authority_reference?: string }): string => {
  const who = c.authority ? AUTHORITY_WORDS[c.authority] ?? spell(c.authority) : grantedByWords(c.granted_by);
  return c.authority_reference ? `${who} (reference ${c.authority_reference})` : who;
};

/** Where a search result or timeline line came from. */
export const SOURCE_WORDS: Record<string, string> = {
  checkin: 'Check-in', alert: 'Alert', transcript: 'Conversation', watch: 'Watch', IRA: 'IRA', server: 'IRA', carer: 'Carer', dashboard: 'Dashboard',
};
export const sourceWords = (kind: string): string => SOURCE_WORDS[kind] ?? cap(spell(kind));

/** A report's kind. */
export const REPORT_WORDS: Record<string, string> = { daily_carer: 'Daily report for carers', weekly_family: 'Weekly report for the family' };
export const reportWords = (kind: string): string => REPORT_WORDS[kind] ?? cap(spell(kind));

/** A subscription's state. */
export const SUBSCRIPTION_WORDS: Record<string, string> = { active: 'active', trialing: 'on trial', past_due: 'payment overdue', cancelled: 'cancelled', canceled: 'cancelled' };
export const subscriptionWords = (status: string): string => SUBSCRIPTION_WORDS[status] ?? spell(status);

/** An empty state says what is true and, where it helps, what comes next. Never a bare "None". */
export const EMPTY = {
  readings: 'No readings yet. They arrive once a watch is paired and worn.',
  checkins: 'No check-in yet. IRA asks at the times in the care plan.',
  alerts: 'No alerts open.',
  visits: 'No visit planned.',
  watches: 'No watch paired yet. Pair one from the Health and wellbeing tab.',
  memory: 'Nothing yet. Summaries by IRA, never the person’s words.',
  routines: 'No routines yet. Add the meals, medication and sleep times IRA should know.',
  medication: 'No medication recorded.',
  doses: 'No doses recorded yet.',
  circle: 'Nobody in the circle yet. Add family and carers so IRA knows who to call.',
  consents: 'No consent recorded yet. Consents are given in the family app or by an administrator with the person present.',
  timeline: 'Nothing recorded yet.',
  reports: 'No reports yet. The first daily report is written tomorrow morning.',
  transcripts: 'No conversation recorded, or none may be shown here.',
  search: 'Nothing found.',
  access: 'Nobody has viewed this record yet.',
} as const;

/**
 * Why one of IRA's replies is worth a second look (care_transcripts review fields, 133, D-160). Empty when there is
 * nothing to say; the guard's reasons are already plain words ("gives advice", "claims to be a person").
 */
export const reviewWords = (t: { speaker: string; guard_reason?: string | null; refused_promise?: string | null; judge?: string | null; unclear?: string | null }): string => {
  if (t.speaker !== 'companion') return '';
  const parts: string[] = [];
  if (t.guard_reason) parts.push(`A reply was stopped: ${t.guard_reason}`);
  if (t.refused_promise === 'help') parts.push('A promise of help was not spoken');
  if (t.refused_promise === 'secrecy') parts.push('A promise of secrecy was not spoken');
  if ((t.judge ?? '').startsWith('answered:urgent')) parts.push('The emergency reading was urgent');
  if (t.unclear === 'nothing heard') parts.push('Nothing was heard: IRA asked again');
  else if (t.unclear) parts.push(`Unclear speech (${t.unclear}): IRA asked the safety question`);
  return parts.join('. ');
};
