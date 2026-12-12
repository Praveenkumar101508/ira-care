-- Rollback of 135_care_model_usage.sql.
--
-- The usage rows hold no words and nothing that cannot be gathered again: the table goes,
-- with its policies and indexes. The watchdog's model-health rule then has no record to
-- write and reports from process memory alone (care/model_usage.py).
BEGIN;
DROP TABLE IF EXISTS care_model_usage;
COMMIT;
