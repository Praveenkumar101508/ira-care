-- Rollback of 134_care_pause_room_and_profile_sizes.sql. A person left 'paused' keeps that status
-- (the column predates 134) but loses the reason, the end time and who paused them, so they would
-- not resume by themselves: the rollback says so and refuses while anyone is paused with an end time.
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM care_people WHERE status = 'paused' AND paused_until IS NOT NULL;
    IF n > 0 THEN RAISE EXCEPTION 'Refusing rollback: % person(s) are paused until a time; resume them first.', n; END IF;
END $$;
ALTER TABLE care_people
    DROP COLUMN IF EXISTS paused_reason,
    DROP COLUMN IF EXISTS paused_until,
    DROP COLUMN IF EXISTS paused_by,
    DROP COLUMN IF EXISTS paused_at,
    DROP COLUMN IF EXISTS room;
ALTER TABLE care_communication_profiles
    DROP COLUMN IF EXISTS volume,
    DROP COLUMN IF EXISTS text_scale;
COMMIT;
