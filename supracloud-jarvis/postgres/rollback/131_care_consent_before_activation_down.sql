-- Rollback of 131_care_consent_before_activation.sql.
--
-- The 'monitoring' consent records are removed: that kind no longer exists after rollback
-- (the software then no longer asks for it before pairing). The two authority columns are
-- dropped. The rollback refuses while any access-log row records a revocation: an audit row is
-- never rewritten or destroyed, so the 'revoke' action cannot be taken away from under it.
-- An alert of the new kind is kept as 'manual', its details unchanged.
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM care_access_log WHERE action = 'revoke';
    IF n > 0 THEN RAISE EXCEPTION 'Refusing rollback: % access-log row(s) record a revocation.', n; END IF;
END $$;
DELETE FROM care_consents WHERE kind = 'monitoring';
ALTER TABLE care_consents DROP CONSTRAINT care_consents_kind_check;
ALTER TABLE care_consents ADD CONSTRAINT care_consents_kind_check
    CHECK (kind IN ('transcripts_family', 'transcripts_carer', 'transcripts_organisation',
                    'health_data_family', 'data_retention', 'topics', 'activity_sharing',
                    'health_share_steps', 'health_share_heart_rate', 'health_share_resting_heart_rate',
                    'health_share_sleep_minutes', 'health_share_spo2', 'health_share_active_minutes'));
ALTER TABLE care_consents DROP COLUMN IF EXISTS authority;
ALTER TABLE care_consents DROP COLUMN IF EXISTS authority_reference;

ALTER TABLE care_access_log DROP CONSTRAINT care_access_log_action_check;
ALTER TABLE care_access_log ADD CONSTRAINT care_access_log_action_check
    CHECK (action IN ('view', 'export', 'search', 'change'));

UPDATE care_alerts SET kind = 'manual' WHERE kind = 'consent_withdrawn';
ALTER TABLE care_alerts DROP CONSTRAINT care_alerts_kind_check;
ALTER TABLE care_alerts ADD CONSTRAINT care_alerts_kind_check
    CHECK (kind IN ('help_requested', 'no_answer_no_movement', 'heart_rate_outside_range',
        'off_wrist_during_check', 'missed_checkins', 'off_wrist', 'low_battery',
        'sensor_permission_off', 'no_sync', 'manual', 'off_wrist_night', 'suspected_fall',
        'concerning_phrase', 'visit_late', 'visit_missed', 'watch_unpaired'));
COMMIT;
