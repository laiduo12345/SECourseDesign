-- I1-13 · Existing publications start at version 1, independently of draft saves.
BEGIN;
SET LOCAL search_path = public;
ALTER TABLE posts ADD COLUMN IF NOT EXISTS post_version integer NOT NULL DEFAULT 1 CHECK (post_version > 0);
COMMIT;
