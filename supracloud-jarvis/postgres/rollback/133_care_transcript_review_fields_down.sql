-- Rollback of 133_care_transcript_review_fields.sql. The five review columns and their index are
-- dropped; the words of both sides of every exchange stay exactly as they were. What is lost is
-- only the record of why IRA answered as it did, which is what this migration added.
BEGIN;
DROP INDEX IF EXISTS idx_care_transcripts_review;
ALTER TABLE care_transcripts DROP CONSTRAINT IF EXISTS care_transcripts_review_fields_on_companion;
ALTER TABLE care_transcripts
    DROP COLUMN IF EXISTS source,
    DROP COLUMN IF EXISTS guard_reason,
    DROP COLUMN IF EXISTS judge,
    DROP COLUMN IF EXISTS refused_promise,
    DROP COLUMN IF EXISTS unclear;
COMMIT;
