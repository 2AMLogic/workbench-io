CREATE TABLE launch_signups (
  email TEXT PRIMARY KEY NOT NULL COLLATE NOCASE,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  notice_version INTEGER NOT NULL CHECK (notice_version >= 1)
);
