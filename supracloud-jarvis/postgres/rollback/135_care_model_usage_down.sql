-- Rollback of 135_care_model_usage.sql. Refuses while any usage row is stored: the table is the
-- only record of what the model calls cost a care team, and dropping it would destroy that record.
-- The two care_alerts columns hold who closed an alert; after rollback the incident report says
-- "IRA CARE" for every closure, which is what it said before the migration.
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM care_model_usage;
    IF n > 0 THEN RAISE EXCEPTION 'Refusing rollback: % model usage row(s) exist.', n; END IF;
END $$;
DROP TABLE IF EXISTS care_model_usage;
ALTER TABLE care_alerts
    DROP COLUMN IF EXISTS resolved_by_user_id,
    DROP COLUMN IF EXISTS resolved_by;
COMMIT;
