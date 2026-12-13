-- Rollback for 140_care_watch_fallback.sql: the watch then keeps its built-in 120 s.
BEGIN;
ALTER TABLE care_safety_settings DROP COLUMN IF EXISTS fallback_after_s;
COMMIT;
