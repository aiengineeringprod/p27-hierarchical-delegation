-- Database bootstrap for the Compose stack. The service creates its own tables at startup
-- (backend/app/db.py, idempotent CREATE TABLE IF NOT EXISTS), so this file only ensures the database exists
-- with the expected owner. Nothing here is secret.
SELECT 'p27 schema is created by the API on startup' AS note;
