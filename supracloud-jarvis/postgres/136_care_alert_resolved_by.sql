-- =============================================================================
-- 136_care_alert_resolved_by.sql — IRA CARE: who closed an alert, for the incident report
-- (safety audit R47, R41; D-164)
--
--   care_alerts
--     resolved_by_user_id   the account that recorded the outcome; NULL when the system closed
--                           the alert (a cancelled fall check, a notice that cleared) or the
--                           account has since been deleted (ON DELETE SET NULL keeps the row)
--     resolved_by           the name shown on the incident report at the time of closing: the
--                           circle member this account is for the person, else the account's
--                           display name, else its role in words. Kept as written, so a later
--                           rename does not rewrite the record.
--
-- The incident report (care/incident.py) is built from the tables an alert already leaves
-- behind; these two columns are the one fact it could not find: who closed it.
-- =============================================================================
BEGIN;

ALTER TABLE care_alerts
    ADD COLUMN IF NOT EXISTS resolved_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS resolved_by TEXT NOT NULL DEFAULT '' CHECK (length(resolved_by) <= 120);

COMMIT;
