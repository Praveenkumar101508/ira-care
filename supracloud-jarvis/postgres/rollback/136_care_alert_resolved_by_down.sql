-- Rollback of 136_care_alert_resolved_by.sql.
--
-- The two columns go; the alert rows and everything else the incident report reads stay. A
-- report produced after rollback says the alert was closed by IRA CARE, which is the honest
-- reading of a record that no longer says who.
BEGIN;
ALTER TABLE care_alerts DROP COLUMN IF EXISTS resolved_by;
ALTER TABLE care_alerts DROP COLUMN IF EXISTS resolved_by_user_id;
COMMIT;
