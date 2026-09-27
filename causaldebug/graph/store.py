"""
graph/store.py
==============
SQLite persistence layer for the causal knowledge graph.

Responsibilities:
  - Open / initialise the SQLite database (run migrations.sql on first use).
  - CRUD operations for all node and edge types.
  - Embedding serialisation / deserialisation (numpy float32 ↔ BLOB).
  - Fetch helpers used by scoring/*.py modules.

This module is intentionally NOT responsible for deciding what to insert —
that logic lives in graph/update.py.
"""

from __future__ import annotations

import sqlite3
import struct
import logging
from pathlib import Path
from typing import Optional, Any

import numpy as np

from causaldebug.graph.schema import (
    CommitNode, FileNode, ErrorNode, RootCauseNode, FixNode, Edge,
)

logger = logging.getLogger(__name__)

_MIGRATIONS_SQL = Path(__file__).parent / "migrations.sql"


# ---------------------------------------------------------------------------
# Embedding helpers
# ---------------------------------------------------------------------------

def _emb_to_blob(arr: Optional[np.ndarray]) -> Optional[bytes]:
    if arr is None:
        return None
    return arr.astype(np.float32).tobytes()


def _blob_to_emb(blob: Optional[bytes]) -> Optional[np.ndarray]:
    if blob is None:
        return None
    return np.frombuffer(blob, dtype=np.float32)


# ---------------------------------------------------------------------------
# GraphStore
# ---------------------------------------------------------------------------

class GraphStore:
    """
    Single connection to the SQLite causal graph DB.

    Usage::
        store = GraphStore(Path("causaldebug.db"))
        store.upsert_commit(CommitNode(...))
        store.add_edge(Edge(...))
        store.close()
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._apply_migrations()
        logger.info("GraphStore opened: %s", self.db_path)

    # ------------------------------------------------------------------
    # Migrations
    # ------------------------------------------------------------------

    def _apply_migrations(self) -> None:
        sql = _MIGRATIONS_SQL.read_text(encoding="utf-8")
        self._con.executescript(sql)
        self._con.commit()

    # ------------------------------------------------------------------
    # Upsert nodes
    # ------------------------------------------------------------------

    def upsert_commit(self, node: CommitNode) -> None:
        import json
        self._con.execute(
            """INSERT INTO commits(commit_hash, message, session_id, timestamp, files_json, embedding)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(commit_hash) DO UPDATE SET
                 message=excluded.message,
                 embedding=excluded.embedding""",
            (node.commit_hash, node.message, node.session_id, node.timestamp,
             json.dumps(node.files), _emb_to_blob(node.embedding))
        )
        self._con.commit()

    def upsert_file(self, node: FileNode) -> None:
        self._con.execute(
            """INSERT INTO files(path, session_id, embedding)
               VALUES(?,?,?)
               ON CONFLICT(path) DO UPDATE SET
                 embedding=excluded.embedding""",
            (node.path, node.session_id, _emb_to_blob(node.embedding))
        )
        self._con.commit()

    def upsert_error(self, node: ErrorNode) -> None:
        self._con.execute(
            """INSERT INTO errors(error_id, error_text, source, session_id, timestamp, embedding)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(error_id) DO UPDATE SET
                 error_text=excluded.error_text,
                 embedding=excluded.embedding""",
            (node.error_id, node.error_text, node.source, node.session_id,
             node.timestamp, _emb_to_blob(node.embedding))
        )
        self._con.commit()

    def upsert_root_cause(self, node: RootCauseNode) -> None:
        self._con.execute(
            """INSERT INTO root_causes(rc_id, label, session_id, embedding)
               VALUES(?,?,?,?)
               ON CONFLICT(rc_id) DO UPDATE SET
                 label=excluded.label,
                 embedding=excluded.embedding""",
            (node.rc_id, node.label, node.session_id, _emb_to_blob(node.embedding))
        )
        self._con.commit()

    def upsert_fix(self, node: FixNode) -> None:
        self._con.execute(
            """INSERT INTO fixes(fix_id, diff_text, session_id, timestamp, embedding)
               VALUES(?,?,?,?,?)
               ON CONFLICT(fix_id) DO UPDATE SET
                 diff_text=excluded.diff_text,
                 embedding=excluded.embedding""",
            (node.fix_id, node.diff_text, node.session_id, node.timestamp,
             _emb_to_blob(node.embedding))
        )
        self._con.commit()

    # ------------------------------------------------------------------
    # Edges
    # ------------------------------------------------------------------

    def add_edge(self, edge: Edge) -> int:
        cur = self._con.execute(
            """INSERT INTO edges(src_id, src_type, dst_id, dst_type, relation, weight, meta_json)
               VALUES(?,?,?,?,?,?,?)""",
            (edge.src_id, edge.src_type, edge.dst_id, edge.dst_type,
             edge.relation, edge.weight, edge.meta_json)
        )
        self._con.commit()
        return cur.lastrowid  # type: ignore[return-value]

    def get_edges(self, src_id: str) -> list[sqlite3.Row]:
        return self._con.execute(
            "SELECT * FROM edges WHERE src_id=?", (src_id,)
        ).fetchall()

    # ------------------------------------------------------------------
    # Fetch helpers for scoring
    # ------------------------------------------------------------------

    def get_all_root_causes(self) -> list[sqlite3.Row]:
        return self._con.execute("SELECT * FROM root_causes").fetchall()

    def get_all_fixes(self) -> list[sqlite3.Row]:
        return self._con.execute("SELECT * FROM fixes").fetchall()

    def get_root_cause_by_id(self, rc_id: str) -> Optional[sqlite3.Row]:
        return self._con.execute(
            "SELECT * FROM root_causes WHERE rc_id=?", (rc_id,)
        ).fetchone()

    def get_fixes_for_root_cause(self, rc_id: str) -> list[sqlite3.Row]:
        return self._con.execute(
            """SELECT f.* FROM fixes f
               JOIN edges e ON e.dst_id=f.fix_id
               WHERE e.src_id=? AND e.relation='ROOT_CAUSE_HAS_FIX'""",
            (rc_id,)
        ).fetchall()

    def increment_cooccurrence(self, rc_id: str, error_sig: str) -> None:
        self._con.execute(
            """INSERT INTO cooccurrence(rc_id, error_sig, count)
               VALUES(?,?,1)
               ON CONFLICT(rc_id, error_sig) DO UPDATE SET count=count+1""",
            (rc_id, error_sig)
        )
        self._con.commit()

    def get_cooccurrence(self, rc_id: str, error_sig: str) -> int:
        row = self._con.execute(
            "SELECT count FROM cooccurrence WHERE rc_id=? AND error_sig=?",
            (rc_id, error_sig)
        ).fetchone()
        return row["count"] if row else 0

    # ------------------------------------------------------------------
    # Misc
    # ------------------------------------------------------------------

    def register_session(self, session_id: str, started_at: str, meta: dict = {}) -> None:
        import json
        self._con.execute(
            """INSERT OR IGNORE INTO sessions(session_id, started_at, meta_json)
               VALUES(?,?,?)""",
            (session_id, started_at, json.dumps(meta))
        )
        self._con.commit()

    def close(self) -> None:
        self._con.close()
        logger.info("GraphStore closed: %s", self.db_path)
