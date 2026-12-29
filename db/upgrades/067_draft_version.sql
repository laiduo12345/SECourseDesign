-- I1-06 · Apply to an existing database. Fresh installs already include both objects.
BEGIN;
SET LOCAL search_path = public;
ALTER TABLE posts ADD COLUMN IF NOT EXISTS draft_version integer NOT NULL DEFAULT 1 CHECK (draft_version > 0);
CREATE INDEX IF NOT EXISTS ix_author_drafts ON posts (author_id, updated_at DESC, id DESC) WHERE publication_state IN ('draft','pending');
COMMIT;
