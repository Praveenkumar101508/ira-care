-- Rollback of 124_operator_access_log.sql. Refuses while any audit row exists: dropping the
-- table would lose who looked across organisations and why. Run as a role that sees every
-- row (the table is behind forced row-level security) and may delete (the migrator).
BEGIN;
DO $$
DECLARE n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM operator_access_log;
    IF n > 0 THEN
        RAISE EXCEPTION 'Refusing rollback: % operator audit row(s) exist.', n;
    END IF;
END $$;
DROP TRIGGER IF EXISTS operator_access_log_no_update ON operator_access_log;
DROP TRIGGER IF EXISTS operator_access_log_no_delete ON operator_access_log;
DROP FUNCTION IF EXISTS operator_access_log_append_only();
DROP TABLE IF EXISTS operator_access_log;
COMMIT;
