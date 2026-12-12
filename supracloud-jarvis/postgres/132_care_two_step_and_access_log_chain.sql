-- =============================================================================
-- 132_care_two_step_and_access_log_chain.sql — IRA CARE: two-step sign-in is required of
-- care managers, and the access log is tamper-evident (safety audit R34, R39 and R35; D-159)
--
--   care_two_step_state
--     When an account in a role that must use two-step sign-in (the server setting
--     IRA_CARE_TWO_STEP_ROLES; care managers and deployment administrators by default) first
--     used the care routes of this tenant without a second factor. The grace period
--     (IRA_CARE_TWO_STEP_GRACE_DAYS, 7 by default, 0 to 90) is counted from this moment:
--     inside it the account works and is told the date; after it every care route refuses
--     (403 two_step_required) until the account has enrolled and signed in again with a code.
--     The enrolment routes (/auth/totp/*) are outside the care routes, so an account can
--     always enrol. One row per (tenant, user): a second factor belongs to a membership, so
--     does the moment it became required. Written once by the care routes and read by them;
--     never updated. Goes with the account (ON DELETE CASCADE from users, and the account
--     step of erasure) and with the tenant.
--     USER_PRIVATE and TENANT_SCOPED like totp_secrets: every policy ANDs app.tenant_id and
--     app.user_id, so a tenant administrator cannot read when a colleague's grace started,
--     and a connection bound to no user sees nothing.
--
--   care_access_log
--     resource_kind + 'settings', 'circle', 'device', 'routine', 'staff'
--     action        + 'write'   (a manager's write is logged like a read; 'revoke' came in 131)
--     chain_seq, prev_hash, row_hash: a hash chain per tenant and workspace (the scope a
--     row is written in under row-level security). A BEFORE INSERT trigger takes the
--     chain's head, serialised by an advisory lock, and writes
--         row_hash = sha256(prev_hash | id | tenant | workspace | actor | label | person |
--                           kind | resource | action | detail | at)
--     so a row changed, removed or inserted out of order by anyone — the runtime roles,
--     the migrator, the superuser, a restored backup — no longer matches the row after
--     it. `care/audit.py::verify_chain` recomputes the chain; the daily job records the
--     answer in job_runs and the operations status shows it (`access_log_chain`). Rows
--     written before this migration carry NULL in all three columns and are reported as
--     "before the chain".
--
-- Rollback: rollback/132_care_two_step_and_access_log_chain_down.sql
-- =============================================================================

BEGIN;

-- ── 1. care_two_step_state ────────────────────────────────────────────────────────
CREATE TABLE care_two_step_state (
    tenant_id           UUID NOT NULL
                            DEFAULT NULLIF(current_setting('app.tenant_id', true), '')::uuid
                            REFERENCES tenants(id) ON DELETE CASCADE,
    user_id             UUID NOT NULL
                            DEFAULT NULLIF(current_setting('app.user_id', true), '')::uuid
                            REFERENCES users(id) ON DELETE CASCADE,
    -- The first sign-in in a required role without a second factor: the grace runs from here.
    first_required_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, user_id)
);

ALTER TABLE care_two_step_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE care_two_step_state FORCE ROW LEVEL SECURITY;
-- The two predicates are ANDed inside ONE policy per command, never two permissive
-- policies (PostgreSQL ORs those, which would hand the tenant-wide read back).
CREATE POLICY care_two_step_state_select ON care_two_step_state FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND user_id   = NULLIF(current_setting('app.user_id',   true), '')::uuid);
CREATE POLICY care_two_step_state_insert ON care_two_step_state FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND user_id   = NULLIF(current_setting('app.user_id',   true), '')::uuid);
CREATE POLICY care_two_step_state_delete ON care_two_step_state FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND user_id   = NULLIF(current_setting('app.user_id',   true), '')::uuid);
REVOKE ALL ON care_two_step_state FROM PUBLIC;
REVOKE ALL ON care_two_step_state FROM ira_app, ira_worker;
-- No UPDATE: the moment the factor became required is written once. DELETE for erasure.
GRANT SELECT, INSERT, DELETE ON care_two_step_state TO ira_app;

-- ── 2. The access log: more kinds and actions ────────────────────────────────
ALTER TABLE care_access_log DROP CONSTRAINT care_access_log_resource_kind_check;
ALTER TABLE care_access_log ADD CONSTRAINT care_access_log_resource_kind_check
    CHECK (resource_kind IN ('vitals', 'transcript', 'checkins', 'alerts', 'medication', 'report',
                             'person', 'consent', 'access_notes', 'care_plan',
                             'settings', 'circle', 'device', 'routine', 'staff'));
ALTER TABLE care_access_log DROP CONSTRAINT care_access_log_action_check;
ALTER TABLE care_access_log ADD CONSTRAINT care_access_log_action_check
    CHECK (action IN ('view', 'export', 'search', 'change', 'revoke', 'write'));

-- ── 3. The access log: the hash chain ────────────────────────────────────────
ALTER TABLE care_access_log
    ADD COLUMN chain_seq BIGINT,
    ADD COLUMN prev_hash TEXT,
    ADD COLUMN row_hash  TEXT,
    ADD CONSTRAINT care_access_log_hash_shape
        CHECK (row_hash IS NULL OR row_hash ~ '^[0-9a-f]{64}$'),
    ADD CONSTRAINT care_access_log_prev_hash_shape
        CHECK (prev_hash IS NULL OR prev_hash = '' OR prev_hash ~ '^[0-9a-f]{64}$'),
    -- A row is either wholly in the chain or wholly before it.
    ADD CONSTRAINT care_access_log_chain_complete
        CHECK ((chain_seq IS NULL) = (row_hash IS NULL) AND (chain_seq IS NULL) = (prev_hash IS NULL)),
    ADD CONSTRAINT care_access_log_chain_seq_positive
        CHECK (chain_seq IS NULL OR chain_seq >= 1);

-- One head per chain: even if two inserts raced past the lock, the second could not take
-- the same position, so the chain cannot fork silently.
CREATE UNIQUE INDEX idx_care_access_log_chain
    ON care_access_log (tenant_id, workspace_id, chain_seq)
    WHERE chain_seq IS NOT NULL;

-- The text every hash is computed over. One definition, used by the trigger; the Python
-- verifier (care/audit.py) recomputes it field by field and must agree byte for byte.
CREATE OR REPLACE FUNCTION care_access_log_hash_input(
    prev TEXT, r care_access_log
) RETURNS TEXT
LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, public AS $$
    SELECT coalesce(prev, '')
        || '|' || r.id::text
        || '|' || r.tenant_id::text
        || '|' || r.workspace_id::text
        || '|' || coalesce(r.actor_user_id::text, '')
        || '|' || r.actor_label
        || '|' || coalesce(r.person_id::text, '')
        || '|' || r.resource_kind
        || '|' || coalesce(r.resource_id::text, '')
        || '|' || r.action
        || '|' || r.detail::text
        || '|' || to_char(r.at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US')
$$;
REVOKE EXECUTE ON FUNCTION care_access_log_hash_input(TEXT, care_access_log) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION care_access_log_hash_input(TEXT, care_access_log) TO ira_app, ira_worker;

CREATE OR REPLACE FUNCTION care_access_log_chain() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
DECLARE
    head_seq  BIGINT;
    head_hash TEXT;
BEGIN
    -- Serialise the inserts of one chain for the rest of this transaction, so two rows
    -- written at the same moment cannot both read the same head.
    PERFORM pg_advisory_xact_lock(
        hashtext('care_access_log:' || NEW.tenant_id::text || ':' || NEW.workspace_id::text));
    SELECT chain_seq, row_hash INTO head_seq, head_hash
      FROM care_access_log
     WHERE tenant_id = NEW.tenant_id AND workspace_id = NEW.workspace_id AND chain_seq IS NOT NULL
     ORDER BY chain_seq DESC LIMIT 1;
    NEW.chain_seq := coalesce(head_seq, 0) + 1;
    NEW.prev_hash := coalesce(head_hash, '');
    NEW.row_hash  := encode(sha256(convert_to(care_access_log_hash_input(NEW.prev_hash, NEW), 'UTF8')), 'hex');
    RETURN NEW;
END $$;
REVOKE EXECUTE ON FUNCTION care_access_log_chain() FROM PUBLIC;

-- BEFORE the append-only triggers by name order is irrelevant here: they fire on UPDATE and
-- DELETE, this one on INSERT only.
CREATE TRIGGER care_access_log_chain_link
    BEFORE INSERT ON care_access_log FOR EACH ROW EXECUTE FUNCTION care_access_log_chain();

COMMIT;
