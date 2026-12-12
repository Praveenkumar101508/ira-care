-- =============================================================================
-- 137_care_access_log_refused.sql — IRA CARE: a refused look is written down (safety audit R35; D-166)
--
--   care_access_log.action + 'refused'
--     A request for a person, or for one of a person's things, by an account that may not see
--     that person (not a care manager, not in the person's circle) answers "not found" as before,
--     and since this migration also writes one row: who asked, which person, which kind of thing,
--     the route and the method, under action 'refused'. The person's circle can see who tried.
--     Nothing else changes: the row is written by care/routes.py's guards through
--     care/audit.py::record_refused, on the asking account's own connection, before the refusal
--     is raised, in a transaction of its own.
--
--   The list keeps every value an earlier migration allowed ('revoke' from 131, 'write' from 132)
--   so this migration can follow either.
--
-- Rollback: rollback/137_care_access_log_refused_down.sql
-- =============================================================================
BEGIN;
ALTER TABLE care_access_log DROP CONSTRAINT care_access_log_action_check;
ALTER TABLE care_access_log ADD CONSTRAINT care_access_log_action_check
    CHECK (action IN ('view', 'export', 'search', 'change', 'revoke', 'write', 'refused'));
COMMIT;
