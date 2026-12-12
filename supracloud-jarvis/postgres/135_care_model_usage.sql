-- =============================================================================
-- 135_care_model_usage.sql — IRA CARE: one row per call to the conversation model
-- (safety audit R3, R46; D-162)
--
--   care_model_usage
--     One row for each time the service asked the language model something on a
--     person's behalf: a check-in question composed, an answer read, a talk reply,
--     the emergency judge's second opinion, or the worker's warm-up. The row says
--     WHICH model answered, WHAT KIND of call it was, HOW it ended (ok, failed,
--     timeout, empty), how long it took, how long the first word took, and how many
--     characters went in and came out. It never holds the words: no prompt, no
--     reply, no transcript. `error` is the exception's type name only.
--
--     Why it exists. R3: the watchdog needs to know when the model server is down
--     without anyone speaking to a watch; the process-local tally pages, and these
--     rows are the record anyone can read afterwards. R46: a care organisation's
--     monthly model use (calls, seconds, characters) is what a price has to cover;
--     until these rows existed nobody could say what a person's conversation costs.
--
--     Rows belong to the workspace (the care team) and to a person where there is
--     one; `person_id` is NULL for a warm-up, which is nobody's. Removed with the
--     person, the workspace and the tenant by ON DELETE CASCADE, and by the retention
--     purge by age (care/retention.py). Written and deleted, never updated.
-- =============================================================================
BEGIN;

CREATE TABLE care_model_usage (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID NOT NULL
                        DEFAULT NULLIF(current_setting('app.tenant_id', true), '')::uuid
                        REFERENCES tenants(id) ON DELETE CASCADE,
    workspace_id    UUID NOT NULL
                        DEFAULT NULLIF(current_setting('app.workspace_id', true), '')::uuid,
    person_id       UUID REFERENCES care_people(id) ON DELETE CASCADE,
    at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    model           TEXT NOT NULL CHECK (length(model) BETWEEN 1 AND 120),
    kind            TEXT NOT NULL CHECK (kind IN ('talk', 'question', 'answer', 'judge', 'warm')),
    outcome         TEXT NOT NULL CHECK (outcome IN ('ok', 'failed', 'timeout', 'empty')),
    latency_ms      INTEGER NOT NULL CHECK (latency_ms BETWEEN 0 AND 3600000),
    first_token_ms  INTEGER CHECK (first_token_ms IS NULL OR first_token_ms BETWEEN 0 AND 3600000),
    chars_in        INTEGER NOT NULL DEFAULT 0 CHECK (chars_in BETWEEN 0 AND 10000000),
    chars_out       INTEGER NOT NULL DEFAULT 0 CHECK (chars_out BETWEEN 0 AND 10000000),
    -- The exception's type name, never its message (a message could carry the words).
    error           TEXT NOT NULL DEFAULT '' CHECK (length(error) <= 80),
    CONSTRAINT care_model_usage_workspace_in_tenant_fkey
        FOREIGN KEY (tenant_id, workspace_id) REFERENCES workspaces(tenant_id, id) ON DELETE CASCADE
);
CREATE INDEX idx_care_model_usage_at ON care_model_usage (tenant_id, workspace_id, at DESC);
CREATE INDEX idx_care_model_usage_person ON care_model_usage (tenant_id, workspace_id, person_id, at DESC)
    WHERE person_id IS NOT NULL;

ALTER TABLE care_model_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE care_model_usage FORCE ROW LEVEL SECURITY;
CREATE POLICY care_model_usage_select ON care_model_usage FOR SELECT
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_model_usage_insert ON care_model_usage FOR INSERT
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_model_usage_update ON care_model_usage FOR UPDATE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
CREATE POLICY care_model_usage_delete ON care_model_usage FOR DELETE
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
       AND workspace_id = NULLIF(current_setting('app.workspace_id', true), '')::uuid);
REVOKE ALL ON care_model_usage FROM PUBLIC;
REVOKE ALL ON care_model_usage FROM ira_app, ira_worker;
-- A record of what was asked: written and, for retention and erasure, deleted; never changed.
GRANT SELECT, INSERT, DELETE ON care_model_usage TO ira_app, ira_worker;

COMMIT;
