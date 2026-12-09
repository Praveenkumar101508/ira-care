-- Rollback of 125_care_health_readings.sql. Refuses while any shared reading is stored: dropping
-- the table would silently destroy what the person chose to share.
-- The 'health_share_*' consent records are removed: those kinds no longer exist after rollback.
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM care_health_readings;
    IF n > 0 THEN RAISE EXCEPTION 'Refusing rollback: % health reading row(s) exist.', n; END IF;
END $$;
DROP TABLE IF EXISTS care_health_readings;
DELETE FROM care_consents WHERE kind LIKE 'health\_share\_%';
ALTER TABLE care_consents DROP CONSTRAINT care_consents_kind_check;
ALTER TABLE care_consents ADD CONSTRAINT care_consents_kind_check
    CHECK (kind IN ('transcripts_family', 'transcripts_carer', 'transcripts_organisation',
                    'health_data_family', 'data_retention', 'topics', 'activity_sharing'));
COMMIT;
