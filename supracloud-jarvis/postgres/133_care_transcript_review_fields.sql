-- =============================================================================
-- 133_care_transcript_review_fields.sql — IRA CARE: why IRA said what it said, on the
-- transcript row, so the replies can be reviewed (safety audit R4, R5; D-160)
--
--   care_transcripts (companion rows only; the person's rows carry none of these)
--     source           where the spoken words came from: "rules", "template" (the safe
--                      fallback line), "classifier", or the model's name
--     guard_reason     the guard's reason for refusing a model sentence, when one was
--                      refused and the reply fell back or was cut short ("gives advice",
--                      "claims to be a person", "speaks as a machine", ...)
--     judge            the emergency judge's outcome for the turn ("answered:urgent",
--                      "answered:not_urgent", "timeout", ...); NULL when the judge is off
--     refused_promise  "help" or "secrecy": a model sentence promised what IRA cannot keep
--                      and was not spoken
--     unclear          why the recogniser text was not treated as ordinary chat and the
--                      safety question was asked instead ("distress fragment", "garbled",
--                      "short with a distress word", "repeated", "nothing heard")
--
-- Until now these were logged and lost (care/talk.py), so nobody could review the replies
-- the guard stopped, the promises it refused, or the turns the judge read differently from
-- the rules. GET /people/{id}/transcripts?review=true lists the companion rows that carry
-- any of them, under the same consent rules as the transcript itself.
--
-- Nothing here holds the person's words: the columns describe IRA's side of the exchange.
-- Rollback: rollback/133_care_transcript_review_fields_down.sql.
-- =============================================================================
BEGIN;

ALTER TABLE care_transcripts
    ADD COLUMN source          TEXT CHECK (source IS NULL OR length(source) BETWEEN 1 AND 40),
    ADD COLUMN guard_reason    TEXT CHECK (guard_reason IS NULL OR length(guard_reason) BETWEEN 1 AND 80),
    ADD COLUMN judge           TEXT CHECK (judge IS NULL OR length(judge) BETWEEN 1 AND 40),
    ADD COLUMN refused_promise TEXT CHECK (refused_promise IS NULL OR refused_promise IN ('help', 'secrecy')),
    ADD COLUMN unclear         TEXT CHECK (unclear IS NULL OR length(unclear) BETWEEN 1 AND 40);

-- Only IRA's rows describe a reply.
ALTER TABLE care_transcripts
    ADD CONSTRAINT care_transcripts_review_fields_on_companion CHECK (
        speaker = 'companion'
        OR (source IS NULL AND guard_reason IS NULL AND judge IS NULL AND refused_promise IS NULL AND unclear IS NULL));

-- The review list: small, so it is indexed on its own.
CREATE INDEX idx_care_transcripts_review
    ON care_transcripts (tenant_id, workspace_id, person_id, created_at DESC)
    WHERE speaker = 'companion'
      AND (guard_reason IS NOT NULL OR refused_promise IS NOT NULL OR judge LIKE 'answered:urgent%' OR unclear IS NOT NULL);

COMMENT ON COLUMN care_transcripts.source IS 'Where IRA''s words came from: rules, template, classifier, or the model''s name (133, D-160).';
COMMENT ON COLUMN care_transcripts.guard_reason IS 'Why the guard refused a model sentence, when the reply fell back or was cut short (133, D-160).';
COMMENT ON COLUMN care_transcripts.judge IS 'The emergency judge''s outcome for this turn; NULL when the judge is off (133, D-160).';
COMMENT ON COLUMN care_transcripts.refused_promise IS 'help or secrecy: a promise IRA cannot keep, refused before it was spoken (133, D-160).';
COMMENT ON COLUMN care_transcripts.unclear IS 'Why the recogniser text was read as unclear and the safety question asked instead (133, D-160).';

COMMIT;
