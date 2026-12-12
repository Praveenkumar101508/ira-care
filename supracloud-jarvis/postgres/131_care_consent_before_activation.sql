-- =============================================================================
-- 131_care_consent_before_activation.sql — IRA CARE: consent before a watch is
-- activated, and who gave it (safety audit R42 and R33, D-157)
--
--   care_consents.kind  + 'monitoring'
--     The person (or their representative) agrees to be looked after by the
--     watch. Without a current record of this kind the repository refuses to
--     register, claim or pair a watch, and to set a paused or archived person
--     back to active (care/repository.py). The monitoring pass pauses a person
--     whose watch is paired when the record is withdrawn, and opens a notice.
--
--   care_consents.authority           who, in law, gave this consent:
--       'person'                        the person themself
--       'lasting_power_of_attorney'     their attorney under a registered LPA
--       'court_deputy'                  a deputy appointed by the Court of Protection
--       'other_legal_representative'    any other representative
--     Filled in for existing rows from granted_by (person -> person,
--     legal_representative -> other_legal_representative). Nullable: an older
--     client that does not send it gets the same default from the repository.
--   care_consents.authority_reference   the document's reference (an LPA's
--     registration number, a court order number). A reference only: no name,
--     address or date of birth belongs here.
--
--   care_access_log.action + 'revoke'
--     A circle member removed or deactivated, or a consent withdrawn, is written
--     to the access log so that every change of who may see the person can be
--     reviewed, like every read.
--
--   care_alerts.kind + 'consent_withdrawn' (and the kinds reserved below)
--
-- Additive: two columns, three constraints widened. No new table, so no new RLS.
-- Rollback: rollback/131_care_consent_before_activation_down.sql
-- =============================================================================
BEGIN;

ALTER TABLE care_consents
    ADD COLUMN IF NOT EXISTS authority TEXT
        CHECK (authority IS NULL OR authority IN ('person', 'lasting_power_of_attorney',
                                                  'court_deputy', 'other_legal_representative')),
    ADD COLUMN IF NOT EXISTS authority_reference TEXT NOT NULL DEFAULT ''
        CHECK (length(authority_reference) <= 120);

UPDATE care_consents
   SET authority = CASE granted_by WHEN 'person' THEN 'person' ELSE 'other_legal_representative' END
 WHERE authority IS NULL;

ALTER TABLE care_consents DROP CONSTRAINT care_consents_kind_check;
ALTER TABLE care_consents ADD CONSTRAINT care_consents_kind_check
    CHECK (kind IN ('transcripts_family', 'transcripts_carer', 'transcripts_organisation',
                    'health_data_family', 'data_retention', 'topics', 'activity_sharing',
                    'health_share_steps', 'health_share_heart_rate', 'health_share_resting_heart_rate',
                    'health_share_sleep_minutes', 'health_share_spo2', 'health_share_active_minutes',
                    'monitoring'));

ALTER TABLE care_access_log DROP CONSTRAINT care_access_log_action_check;
ALTER TABLE care_access_log ADD CONSTRAINT care_access_log_action_check
    CHECK (action IN ('view', 'export', 'search', 'change', 'revoke'));

-- The reserved kinds are shared with the other safety-audit migrations (127 to 136) so their order of application does not matter.
ALTER TABLE care_alerts DROP CONSTRAINT care_alerts_kind_check;
ALTER TABLE care_alerts ADD CONSTRAINT care_alerts_kind_check
    CHECK (kind IN ('help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired',
        'watch_offline', 'low_battery_warning', 'connectivity_failure', 'fleet_offline',
        'fall_answered_ok', 'inactivity', 'watch_knock', 'sos_test_failed', 'consent_withdrawn',
        'contact_test', 'model_unreachable', 'help_cancelled'));

COMMIT;
