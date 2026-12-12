-- Rollback of 132_care_two_step_and_access_log_chain.sql.
--
-- The two-step state table is dropped: the software then no longer requires a second factor
-- of any role (the enrolled factors themselves live in totp_secrets and are untouched). The
-- hash chain columns, trigger and functions are removed. The rollback refuses while any
-- access-log row carries one of the kinds or the action this migration added: an audit row is
-- never rewritten or destroyed, so a constraint cannot be narrowed from under it.
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM care_access_log
     WHERE resource_kind IN ('settings', 'circle', 'device', 'routine', 'staff') OR action = 'write';
    IF n > 0 THEN RAISE EXCEPTION 'Refusing rollback: % access-log row(s) use a kind or action from 132.', n; END IF;
END $$;

DROP TRIGGER IF EXISTS care_access_log_chain_link ON care_access_log;
DROP FUNCTION IF EXISTS care_access_log_chain();
DROP FUNCTION IF EXISTS care_access_log_hash_input(TEXT, care_access_log);
DROP INDEX IF EXISTS idx_care_access_log_chain;
ALTER TABLE care_access_log
    DROP CONSTRAINT IF EXISTS care_access_log_hash_shape,
    DROP CONSTRAINT IF EXISTS care_access_log_prev_hash_shape,
    DROP CONSTRAINT IF EXISTS care_access_log_chain_complete,
    DROP CONSTRAINT IF EXISTS care_access_log_chain_seq_positive,
    DROP COLUMN IF EXISTS chain_seq,
    DROP COLUMN IF EXISTS prev_hash,
    DROP COLUMN IF EXISTS row_hash;

ALTER TABLE care_access_log DROP CONSTRAINT care_access_log_resource_kind_check;
ALTER TABLE care_access_log ADD CONSTRAINT care_access_log_resource_kind_check
    CHECK (resource_kind IN ('vitals', 'transcript', 'checkins', 'alerts', 'medication', 'report',
                             'person', 'consent', 'access_notes', 'care_plan'));
ALTER TABLE care_access_log DROP CONSTRAINT care_access_log_action_check;
ALTER TABLE care_access_log ADD CONSTRAINT care_access_log_action_check
    CHECK (action IN ('view', 'export', 'search', 'change', 'revoke'));

DROP TABLE IF EXISTS care_two_step_state;
COMMIT;
