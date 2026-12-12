-- Rollback of 137_care_access_log_refused.sql.
--
-- The rollback refuses while any access-log row records a refusal: an audit row is never
-- rewritten or destroyed, so the 'refused' action cannot be taken away from under it.
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM care_access_log WHERE action = 'refused';
    IF n > 0 THEN RAISE EXCEPTION 'Refusing rollback: % access-log row(s) record a refused look.', n; END IF;
END $$;
ALTER TABLE care_access_log DROP CONSTRAINT care_access_log_action_check;
ALTER TABLE care_access_log ADD CONSTRAINT care_access_log_action_check
    CHECK (action IN ('view', 'export', 'search', 'change', 'revoke', 'write'));
COMMIT;
