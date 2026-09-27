-- migrations.sql
-- SQLite schema for the CausalDebug causal knowledge graph.
-- Applied once at DB initialisation by graph/store.py.
-- All migrations are additive / idempotent (IF NOT EXISTS).

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- -----------------------------------------------------------------------
-- Node tables
-- -----------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS commits (
    commit_hash TEXT    PRIMARY KEY,
    message     TEXT    NOT NULL,
    session_id  TEXT    NOT NULL DEFAULT 'default',
    timestamp   TEXT    NOT NULL,
    files_json  TEXT    NOT NULL DEFAULT '[]',   -- JSON array of file paths
    embedding   BLOB                             -- serialised float32 numpy array
);

CREATE TABLE IF NOT EXISTS files (
    path        TEXT    PRIMARY KEY,
    session_id  TEXT    NOT NULL DEFAULT 'default',
    embedding   BLOB
);

CREATE TABLE IF NOT EXISTS errors (
    error_id    TEXT    PRIMARY KEY,
    signature   TEXT    NOT NULL,
    stack_trace TEXT    NOT NULL,
    error_text  TEXT    NOT NULL DEFAULT '',
    source      TEXT    NOT NULL DEFAULT 'unknown',
    session_id  TEXT    NOT NULL DEFAULT 'default',
    timestamp   TEXT    NOT NULL,
    embedding   BLOB
);

CREATE TABLE IF NOT EXISTS root_causes (
    rc_id       TEXT    PRIMARY KEY,
    description TEXT    NOT NULL,
    label       TEXT    NOT NULL DEFAULT '',
    session_id  TEXT    NOT NULL DEFAULT 'default',
    embedding   BLOB
);

CREATE TABLE IF NOT EXISTS fixes (
    fix_id      TEXT    PRIMARY KEY,
    diff        TEXT    NOT NULL,
    diff_text   TEXT    NOT NULL DEFAULT '',
    session_id  TEXT    NOT NULL DEFAULT 'default',
    timestamp   TEXT    NOT NULL,
    embedding   BLOB
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id  TEXT    PRIMARY KEY,
    agent_name  TEXT    NOT NULL DEFAULT 'Aider',
    started_at  TEXT    NOT NULL,
    meta_json   TEXT    NOT NULL DEFAULT '{}'
);

-- -----------------------------------------------------------------------
-- Edge table
-- -----------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS edges (
    edge_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    src_id    TEXT    NOT NULL,
    src_type  TEXT    NOT NULL DEFAULT 'unknown',
    dst_id    TEXT    NOT NULL,
    dst_type  TEXT    NOT NULL DEFAULT 'unknown',
    relation  TEXT    NOT NULL,
    frequency INTEGER NOT NULL DEFAULT 1,
    last_seen TEXT    NOT NULL,
    outcome   TEXT,
    weight    REAL    NOT NULL DEFAULT 1.0,
    meta_json TEXT    NOT NULL DEFAULT '{}',
    UNIQUE(src_id, dst_id, relation)
);

CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(src_id, src_type);
CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst_id, dst_type);
CREATE INDEX IF NOT EXISTS idx_edges_rel ON edges(relation);

-- -----------------------------------------------------------------------
-- Co-occurrence counters
-- -----------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS cooccurrence (
    rc_id       TEXT    NOT NULL,
    error_sig   TEXT    NOT NULL,
    count       INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (rc_id, error_sig)
);
