/** Shapes the backend returns. Fields the app does not use are left out. */

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface Workspace {
  id: string;
  name: string;
  slug: string;
  role: string;
  is_default: boolean;
  status: string;
}

export interface WorkspaceList {
  workspaces: Workspace[];
  count: number;
  tenant_id: string;
  single: boolean;
  edition: string;
}

export interface Person {
  id: string;
  display_name: string;
  preferred_name: string;
  timezone: string;
  status: 'active' | 'paused' | 'archived';
  home_address?: string;
  home_latitude?: number | null;
  home_longitude?: number | null;
  emergency_summary?: string;
  has_access_notes?: boolean;
}

export interface Reading {
  kind: string;
  value: number;
  unit: string;
  /** 'watch' for what a device sent; 'simulator' marks sample data (the demo seed). */
  source?: string;
  recorded_at: string;
}

export interface Device {
  id: string;
  platform: string;
  status: string;
  battery_percent: number | null;
  on_wrist: boolean | null;
  background_sensor_permission: boolean | null;
  last_sync_at: string | null;
  last_seen_at: string | null;
  pairing_code?: string;
}

export interface Attempt { id: string; tier: number; channel: string; outcome: string; detail: string; attempted_at: string; delivery?: string; delivered_at?: string | null; member_id?: string | null }

/** Whether an alert reached one of this account's own phones, in the push service's words (safety audit R27). */
export interface MyDelivery { state: 'delivered' | 'pending' | 'not_delivered' | 'none'; at: string | null; detail: string }

export type AlertOutcome = 'all_well' | 'needed_help' | 'taken_to_hospital' | 'false_alarm' | 'other';

export interface Alert {
  id: string;
  person_id: string;
  kind: string;
  severity: 'notice' | 'urgent' | 'sos';
  status: 'open' | 'escalating' | 'acknowledged' | 'resolved' | 'cancelled';
  opened_at: string;
  current_tier: number;
  acknowledged_at: string | null;
  acknowledgements?: { id: string; kind: string; note: string; acknowledged_at: string }[];
  attempts?: Attempt[];
  my_delivery?: MyDelivery;
  follow_up_due_at?: string | null; follow_up_asked_at?: string | null; re_escalations?: number; outcome?: AlertOutcome | '';
  resolved_at: string | null;
  details: Record<string, unknown>;
  location_latitude?: number | null;
  location_longitude?: number | null;
  location_accuracy_m?: number | null;
  location_at?: string | null;
  at_home?: boolean | null;
}

/** What tier 1 and 2 recipients may open while an alert is open. */
export interface AccessNotes { allowed: boolean; access_notes: string; emergency_summary: string; home_address: string }

export interface Checkin {
  id: string;
  scheduled_at: string;
  status: string;
  question_kind: string;
  answered_at: string | null;
  answer_summary: string;
  answer_text: string;
}

export type VisitStatus = 'planned' | 'late' | 'arrived' | 'departed' | 'missed' | 'cancelled';
export type VisitOutcome = 'all_well' | 'concern_noted' | 'needed_help' | 'not_at_home' | 'declined' | 'other';
export interface VisitTask { id: string; title: string; done: boolean; done_at: string | null; note: string }
export interface Visit {
  id: string; person_id: string; carer_name: string; planned_start: string; planned_end: string; purpose: string;
  status: VisitStatus; arrived_at: string | null; departed_at: string | null; outcome: VisitOutcome | '';
  notes: string; handover: string; tasks: VisitTask[];
}

export interface CommunicationProfile {
  person_id?: string; pace: 'slow' | 'normal'; prompting_level: 'light' | 'standard' | 'full';
  voice_on: boolean; touch_on: boolean; vibration_on: boolean; topics_avoid: string[]; familiar_topics: string[];
  redirect_member_id: string | null; redirect_name?: string | null; topics_consented?: boolean; updated_by_role?: string; updated_at?: string | null;
}
export type ReminderStatus = 'pending' | 'asked' | 'confirming' | 'confirmed' | 'snoozed' | 'skipped' | 'missed' | 'cancelled';
export interface Reminder {
  id: string; person_id: string; kind: 'reminder' | 'medication' | 'hydration'; text: string; medication_id: string | null;
  due_at: string; status: ReminderStatus; snoozed_until: string | null; source: string; asked_count: number; done_at: string | null;
}
export interface Medication { id: string; person_id: string; name: string; dose: string; times: string[]; notes: string; active: boolean }
export interface PlanRoutineItem { what: string; when: string; who: string }
export interface CarePlan {
  id: string; person_id: string; version: number; goals: string; support: string; routine: PlanRoutineItem[];
  risks: string; emergency: string; review_on: string | null; reason: string; author_name?: string; created_at?: string;
}
export interface Memory { day: string; summary: string; exchanges: number; updated_at: string; edited_at?: string | null; edited_by?: string }

export interface PersonStatus {
  person: Person;
  devices: Device[];
  latest_readings: Reading[];
  open_alerts: Alert[];
  last_checkin: Checkin | null;
}

export interface CircleMember {
  id: string;
  display_name: string;
  relationship: string;
  role: 'family' | 'carer' | 'clinician' | 'care_organisation';
  tier: number;
  priority: number;
  phone: string;
  email: string;
  active: boolean;
}

export interface Consent {
  id: string;
  kind: string;
  granted: boolean;
  granted_by: string;
  granted_by_name: string;
  recorded_at: string;
  revoked_at: string | null;
  /** Who, in law, gave it (D-157): person, lasting_power_of_attorney, court_deputy or other_legal_representative. */
  authority?: string | null;
  authority_reference?: string;
}

export interface ConsentList {
  consents: Consent[];
  effective: Record<string, boolean>;
  retention_months: number;
}

export interface Report {
  id: string;
  kind: 'daily_carer' | 'weekly_family';
  period_start: string;
  period_end: string;
  generated_at: string;
  title: string;
  body_text: string;
}

/** One streamed line from "Talk to IRA". */
export interface TalkLine { sentence?: string; done?: boolean; action?: { kind: string; name?: string; phone?: string; text?: string } | null; source?: string; needs_help?: boolean }
export interface TalkReply { sentences: string[]; action: TalkLine['action']; needsHelp: boolean }
