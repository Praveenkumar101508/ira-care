-- =============================================================================
-- 124_operator_access_log.sql — IRA CARE: the operator console's audit log
-- (docs/design/ADMIN_CONSOLE.md, D-136)
--
-- SupraCloud's operators (accounts with a live deployment-administrator grant, 122) read
-- aggregate numbers across every organisation: how many people, watches and open alerts,
-- which app versions, whether the jobs are alive. Every such read is written here, with the
-- reason when one was typed (a support lookup), so "who looked across organisations, when,
-- and why" has one answer.
--
-- Shape:
--   * no tenant column: one row covers many organisations (tenant_ids says which);
--   * append-only for the runtime roles, like care_access_log (099): the trigger refuses
--     UPDATE and DELETE unless the migrator or the schema owner runs them (retention);
--   * forced row-level security: an insert must name the signed-in account
--     (app.user_id) as the operator; reads are open to the runtime role because the only
--     reader is the console's own Audit page, which is itself behind the grant and audited;
--   * a lookup's text is never stored, only its sha256 and whether it matched; the detail
--     holds counts, never names.
--
-- Rollback: rollback/124_operator_access_log_down.sql
-- =============================================================================
BEGIN;

CREATE TABLE operator_access_log (
    id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    operator_user_id  UUID NOT NULL,
    page              TEXT NOT NULL CHECK (page IN ('organisations', 'fleet', 'health', 'updates', 'support', 'audit')),
    action            TEXT NOT NULL DEFAULT 'view' CHECK (action IN ('view', 'lookup')),
    reason            TEXT NOT NULL DEFAULT '' CHECK (length(reason) <= 300),
    query_hash        TEXT CHECK (query_hash IS NULL OR query_hash ~ '^[0-9a-f]{64}$'),
    tenant_ids        UUID[] NOT NULL DEFAULT '{}',
    detail            JSONB NOT NULL DEFAULT '{}'::jsonb,
    at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- A lookup carries a reason; a page view carries none.
    CONSTRAINT operator_access_log_lookup_has_reason
        CHECK (action <> 'lookup' OR length(reason) >= 10)
);
CREATE INDEX idx_operator_access_log_at ON operator_access_log (at DESC);
CREATE INDEX idx_operator_access_log_operator ON operator_access_log (operator_user_id, at DESC);

CREATE OR REPLACE FUNCTION operator_access_log_append_only() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP = 'DELETE'
       AND current_user IN ('ira_migrator', 'ira_schema_owner', 'postgres') THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'operator_access_log is append-only: % is refused', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END $$;
REVOKE EXECUTE ON FUNCTION operator_access_log_append_only() FROM PUBLIC;

CREATE TRIGGER operator_access_log_no_update
    BEFORE UPDATE ON operator_access_log FOR EACH ROW EXECUTE FUNCTION operator_access_log_append_only();
CREATE TRIGGER operator_access_log_no_delete
    BEFORE DELETE ON operator_access_log FOR EACH ROW EXECUTE FUNCTION operator_access_log_append_only();

ALTER TABLE operator_access_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE operator_access_log FORCE ROW LEVEL SECURITY;
CREATE POLICY operator_access_log_insert ON operator_access_log
    FOR INSERT WITH CHECK (operator_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
CREATE POLICY operator_access_log_select ON operator_access_log
    FOR SELECT USING (TRUE);

REVOKE ALL ON operator_access_log FROM PUBLIC;
REVOKE ALL ON operator_access_log FROM ira_app, ira_worker;
GRANT SELECT, INSERT ON operator_access_log TO ira_app;

COMMIT;
