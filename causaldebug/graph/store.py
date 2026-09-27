"""
graph/store.py
==============
SQLite persistence layer for the causal knowledge graph.

Responsibilities:
  - Open / initialise SQLite database (applies migrations.sql).
  - Generic upsert_node() and upsert_edge() with conflict handling
    (frequency increment and last_seen update).
  - Graph queries: get_edges_for_file(), get_fixes_for_error_signature(),
    get_dependency_neighbors(), walk_causal_chain().
"""

from __future__ import annotations

import json
import sqlite3
import logging
from dataclasses import is_dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any, Union

import numpy as np

from causaldebug.graph.schema import (
    CommitNode, FileNode, ErrorNode, RootCauseNode, FixNode, SessionNode, Edge,
    Commit, File, Error, RootCause, Fix, Session,
    EDGE_CAUSED, EDGE_FIXED_BY, EDGE_FIX_TOUCHED, EDGE_DEPENDS_ON, EDGE_CO_OCCURRED_WITH, EDGE_RESULTED_IN,
)

logger = logging.getLogger(__name__)

_MIGRATIONS_SQL = Path(__file__).parent / "migrations.sql"


# ---------------------------------------------------------------------------
# Embedding helpers
# ---------------------------------------------------------------------------

def _emb_to_blob(arr: Optional[Union[np.ndarray, bytes, bytearray]]) -> Optional[bytes]:
    if arr is None:
        return None
    if isinstance(arr, (bytes, bytearray)):
        return bytes(arr)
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
    SQLite causal graph persistence.

    Usage::
        store = GraphStore(Path("causaldebug.db"))
        store.upsert_node("File", {"path": "main.py"})
        store.upsert_edge("main.py", "utils.py", "DEPENDS_ON")
        neighbors = store.get_dependency_neighbors("main.py")
        store.close()
    """

    def __init__(self, db_path: Optional[Union[str, Path]] = None) -> None:
        if db_path is None:
            from causaldebug import config
            db_path = config.DB_PATH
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
        # Ensure session_id column in edges table for existing DBs
        try:
            cols = [r[1] for r in self._con.execute("PRAGMA table_info(edges)").fetchall()]
            if "session_id" not in cols:
                self._con.execute("ALTER TABLE edges ADD COLUMN session_id TEXT NOT NULL DEFAULT 'default'")
                self._con.execute("CREATE INDEX IF NOT EXISTS idx_edges_session ON edges(session_id)")
                self._con.commit()
        except Exception as e:
            logger.debug("Edge session_id migration check: %s", e)

    # ------------------------------------------------------------------
    # Generic Node Upsert
    # ------------------------------------------------------------------

    def upsert_node(self, node_type: str, node_data: Union[dict, Any]) -> str:
        """
        Upsert any node type. node_type can be:
        'Commit', 'File', 'Error', 'RootCause', 'Fix', 'Session'
        """
        data = asdict(node_data) if is_dataclass(node_data) else dict(node_data)
        ntype = node_type.lower()
        now = datetime.now(timezone.utc).isoformat()

        if ntype in ("commit", "commits"):
            chash = data.get("commit_hash") or data.get("hash") or "unknown"
            msg   = data.get("message", "")
            sid   = data.get("session_id", "default")
            ts    = data.get("timestamp", now)
            files = data.get("files", [])
            emb   = data.get("embedding")
            self._con.execute(
                """INSERT INTO commits(commit_hash, message, session_id, timestamp, files_json, embedding)
                   VALUES(?,?,?,?,?,?)
                   ON CONFLICT(commit_hash) DO UPDATE SET
                     message=excluded.message,
                     session_id=excluded.session_id,
                     timestamp=excluded.timestamp,
                     embedding=COALESCE(excluded.embedding, commits.embedding)""",
                (chash, msg, sid, ts, json.dumps(files), _emb_to_blob(emb))
            )
            self._con.commit()
            return chash

        elif ntype in ("file", "files"):
            path = data.get("path") or "unknown"
            sid  = data.get("session_id", "default")
            emb  = data.get("embedding")
            self._con.execute(
                """INSERT INTO files(path, session_id, embedding)
                   VALUES(?,?,?)
                   ON CONFLICT(path) DO UPDATE SET
                     session_id=excluded.session_id,
                     embedding=COALESCE(excluded.embedding, files.embedding)""",
                (path, sid, _emb_to_blob(emb))
            )
            self._con.commit()
            return path

        elif ntype in ("error", "errors"):
            eid   = data.get("error_id") or data.get("id") or data.get("signature") or "unknown"
            sig   = data.get("signature") or eid
            stack = data.get("stack_trace") or data.get("error_text") or ""
            text  = data.get("error_text") or stack
            src   = data.get("source", "unknown")
            sid   = data.get("session_id", "default")
            ts    = data.get("timestamp", now)
            emb   = data.get("embedding")
            self._con.execute(
                """INSERT INTO errors(error_id, signature, stack_trace, error_text, source, session_id, timestamp, embedding)
                   VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(error_id) DO UPDATE SET
                     signature=excluded.signature,
                     stack_trace=excluded.stack_trace,
                     error_text=excluded.error_text,
                     source=excluded.source,
                     session_id=excluded.session_id,
                     timestamp=excluded.timestamp,
                     embedding=COALESCE(excluded.embedding, errors.embedding)""",
                (eid, sig, stack, text, src, sid, ts, _emb_to_blob(emb))
            )
            self._con.commit()
            return eid

        elif ntype in ("rootcause", "root_cause", "root_causes"):
            rcid = data.get("rc_id") or data.get("id") or data.get("description") or "unknown"
            desc = data.get("description") or data.get("label") or rcid
            lbl  = data.get("label") or desc
            sid  = data.get("session_id", "default")
            emb  = data.get("embedding")
            self._con.execute(
                """INSERT INTO root_causes(rc_id, description, label, session_id, embedding)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(rc_id) DO UPDATE SET
                     description=excluded.description,
                     label=excluded.label,
                     session_id=excluded.session_id,
                     embedding=COALESCE(excluded.embedding, root_causes.embedding)""",
                (rcid, desc, lbl, sid, _emb_to_blob(emb))
            )
            self._con.commit()
            return rcid

        elif ntype in ("fix", "fixes"):
            fid   = data.get("fix_id") or data.get("id") or "unknown"
            diff  = data.get("diff") or data.get("diff_text") or ""
            sid   = data.get("session_id", "default")
            ts    = data.get("timestamp", now)
            chash = data.get("commit_hash")
            emb   = data.get("embedding")
            self._con.execute(
                """INSERT INTO fixes(fix_id, diff, diff_text, session_id, timestamp, commit_hash, embedding)
                   VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(fix_id) DO UPDATE SET
                     diff=excluded.diff,
                     diff_text=excluded.diff_text,
                     session_id=excluded.session_id,
                     timestamp=excluded.timestamp,
                     commit_hash=COALESCE(excluded.commit_hash, fixes.commit_hash),
                     embedding=COALESCE(excluded.embedding, fixes.embedding)""",
                (fid, diff, diff, sid, ts, chash, _emb_to_blob(emb))
            )
            self._con.commit()
            return fid

        elif ntype in ("session", "sessions"):
            sid   = data.get("session_id") or data.get("id") or "default"
            aname = data.get("agent_name", "Aider")
            ts    = data.get("timestamp") or data.get("started_at", now)
            meta  = data.get("meta_json", "{}")
            self._con.execute(
                """INSERT INTO sessions(session_id, agent_name, started_at, meta_json)
                   VALUES(?,?,?,?)
                   ON CONFLICT(session_id) DO UPDATE SET
                     agent_name=excluded.agent_name,
                     started_at=excluded.started_at,
                     meta_json=excluded.meta_json""",
                (sid, aname, ts, meta)
            )
            self._con.commit()
            return sid

        else:
            raise ValueError(f"Unknown node type: {node_type}")

    # ------------------------------------------------------------------
    # Generic Edge Upsert (with frequency & last_seen conflict handling)
    # ------------------------------------------------------------------

    def upsert_edge(
        self,
        source_id: str,
        target_id: str,
        relation: str,
        outcome: Optional[str] = None,
        source_type: str = "unknown",
        target_type: str = "unknown",
        weight: float = 1.0,
        meta_json: str = "{}",
        session_id: str = "default",
    ) -> int:
        """
        Upserts an edge between source_id and target_id with relation.
        On conflict (source_id, target_id, relation), increments frequency
        and updates last_seen timestamp instead of creating duplicate rows.
        """
        now = datetime.now(timezone.utc).isoformat()
        cur = self._con.execute(
            """INSERT INTO edges(src_id, src_type, dst_id, dst_type, relation, frequency, last_seen, outcome, weight, meta_json, session_id)
               VALUES(?,?,?,?,?,1,?,?,?,?,?)
               ON CONFLICT(src_id, dst_id, relation) DO UPDATE SET
                 frequency = edges.frequency + 1,
                 last_seen = excluded.last_seen,
                 outcome   = COALESCE(excluded.outcome, edges.outcome),
                 weight    = excluded.weight,
                 session_id = CASE WHEN excluded.session_id != 'default' THEN excluded.session_id ELSE edges.session_id END""",
            (source_id, source_type, target_id, target_type, relation, now, outcome, weight, meta_json, session_id)
        )
        self._con.commit()
        return cur.lastrowid  # type: ignore[return-value]

    def add_edge(self, edge: Edge) -> int:
        """Helper for dataclass Edge insertion/upsert."""
        sid = getattr(edge, "session_id", "default")
        return self.upsert_edge(
            source_id=edge.src_id,
            target_id=edge.dst_id,
            relation=edge.relation,
            outcome=edge.outcome,
            source_type=edge.src_type,
            target_type=edge.dst_type,
            weight=edge.weight,
            meta_json=edge.meta_json,
            session_id=sid,
        )

    # ------------------------------------------------------------------
    # Query Functions Required by Prompts
    # ------------------------------------------------------------------

    def get_edges_for_file(self, file_path: str) -> list[sqlite3.Row]:
        """Returns all edges connected to file_path (as source or target)."""
        return self._con.execute(
            "SELECT * FROM edges WHERE src_id=? OR dst_id=? ORDER BY last_seen DESC",
            (file_path, file_path)
        ).fetchall()

    def get_fixes_for_error_signature(self, error_signature: str) -> list[sqlite3.Row]:
        """Returns Fix records associated with an error_signature."""
        return self._con.execute(
            """SELECT DISTINCT f.* FROM fixes f
               JOIN edges e_fix ON e_fix.dst_id = f.fix_id
               LEFT JOIN errors err ON (err.error_id = e_fix.src_id OR err.signature = ? OR err.error_id = ?)
               LEFT JOIN edges e_err ON (e_err.src_id = err.error_id AND e_err.dst_id = e_fix.src_id)
               WHERE (
                 (e_fix.relation IN ('FIXED_BY', 'ROOT_CAUSE_HAS_FIX') AND e_fix.src_id IN (
                    SELECT error_id FROM errors WHERE signature=? OR error_id=?
                    UNION
                    SELECT rc_id FROM root_causes WHERE label LIKE '%' || ? || '%' OR description LIKE '%' || ? || '%'
                 ))
                 OR
                 (e_fix.relation IN ('FIXED_BY', 'ROOT_CAUSE_HAS_FIX') AND e_fix.src_id = ?)
               )""",
            (error_signature, error_signature, error_signature, error_signature, error_signature, error_signature, error_signature)
        ).fetchall()

    def get_dependency_neighbors(self, node_id: str) -> list[str]:
        """Returns list of neighbor node IDs connected via DEPENDS_ON edges."""
        rows = self._con.execute(
            """SELECT dst_id FROM edges WHERE src_id=? AND relation='DEPENDS_ON'
               UNION
               SELECT src_id FROM edges WHERE dst_id=? AND relation='DEPENDS_ON'""",
            (node_id, node_id)
        ).fetchall()
        return [r[0] for r in rows]

    def walk_causal_chain(self, commit_hash: str) -> dict[str, Any]:
        """
        Walks the full causal chain connected to a Commit:
        Commit -> File -> Error -> RootCause -> Fix -> RESULTED_IN -> Commit
        """
        commit = self._con.execute(
            "SELECT * FROM commits WHERE commit_hash=?", (commit_hash,)
        ).fetchone()

        fix = self._con.execute(
            """SELECT f.* FROM fixes f
               LEFT JOIN edges e ON (e.src_id = f.fix_id AND e.relation = 'RESULTED_IN' AND e.dst_id = ?)
               WHERE f.commit_hash = ? OR e.dst_id = ?""",
            (commit_hash, commit_hash, commit_hash)
        ).fetchone()

        error = None
        root_cause = None
        if fix:
            fix_id = fix["fix_id"]
            err_row = self._con.execute(
                """SELECT err.* FROM errors err
                   JOIN edges e ON (e.src_id = err.error_id AND e.dst_id = ? AND e.relation = 'FIXED_BY')""",
                (fix_id,)
            ).fetchone()
            if err_row:
                error = err_row

            rc_row = self._con.execute(
                """SELECT rc.* FROM root_causes rc
                   JOIN edges e ON (e.src_id = rc.rc_id AND e.dst_id = ?)""",
                (fix_id,)
            ).fetchone()
            if not rc_row and error:
                rc_row = self._con.execute(
                    """SELECT rc.* FROM root_causes rc
                       JOIN edges e ON (e.src_id = ? AND e.dst_id = rc.rc_id AND e.relation = 'ERROR_HAS_ROOT_CAUSE')""",
                    (error["error_id"],)
                ).fetchone()
            if rc_row:
                root_cause = rc_row

        fix_id_val = fix["fix_id"] if fix else ""
        files = self._con.execute(
            """SELECT DISTINCT f.* FROM files f
               JOIN edges e ON (
                   (e.src_id = ? AND e.dst_id = f.path) OR
                   (e.src_id = ? AND e.dst_id = f.path) OR
                   (e.dst_id = ? AND e.src_id = f.path)
               )""",
            (commit_hash, fix_id_val, fix_id_val)
        ).fetchall()

        return {
            "commit": dict(commit) if commit else None,
            "fix": dict(fix) if fix else None,
            "error": dict(error) if error else None,
            "root_cause": dict(root_cause) if root_cause else None,
            "files": [dict(f) for f in files],
        }

    # ------------------------------------------------------------------
    # Legacy / Backwards Compatibility Dataclass Upserts
    # ------------------------------------------------------------------

    def upsert_commit(self, node: CommitNode) -> None:
        self.upsert_node("Commit", node)

    def upsert_file(self, node: FileNode) -> None:
        self.upsert_node("File", node)

    def upsert_error(self, node: ErrorNode) -> None:
        self.upsert_node("Error", node)

    def upsert_root_cause(self, node: RootCauseNode) -> None:
        self.upsert_node("RootCause", node)

    def upsert_fix(self, node: FixNode) -> None:
        self.upsert_node("Fix", node)

    def register_session(self, session_id: str, started_at: str, meta: dict = {}) -> None:
        self.upsert_node("Session", {
            "session_id": session_id,
            "agent_name": meta.get("agent_name", "Aider"),
            "started_at": started_at,
            "meta_json": json.dumps(meta),
        })

    def get_edges(self, src_id: str) -> list[sqlite3.Row]:
        return self._con.execute(
            "SELECT * FROM edges WHERE src_id=?", (src_id,)
        ).fetchall()

    def get_all_root_causes(self) -> list[sqlite3.Row]:
        return self._con.execute("SELECT * FROM root_causes").fetchall()

    def get_all_fixes(self) -> list[sqlite3.Row]:
        return self._con.execute("SELECT * FROM fixes").fetchall()

    def get_all_edges(self, session_id: Optional[str] = None) -> list[dict]:
        """
        Returns all edges, or edges filtered to a specific session_id.
        Matches edges tagged with session_id or connecting nodes belonging to that session.
        """
        if session_id and session_id.lower() not in ("all", "universal"):
            rows = self._con.execute(
                """SELECT * FROM edges 
                   WHERE session_id = ? 
                      OR src_id IN (
                          SELECT rc_id FROM root_causes WHERE session_id = ?
                          UNION SELECT error_id FROM errors WHERE session_id = ?
                          UNION SELECT fix_id FROM fixes WHERE session_id = ?
                          UNION SELECT path FROM files WHERE session_id = ?
                      )
                      OR dst_id IN (
                          SELECT rc_id FROM root_causes WHERE session_id = ?
                          UNION SELECT error_id FROM errors WHERE session_id = ?
                          UNION SELECT fix_id FROM fixes WHERE session_id = ?
                          UNION SELECT path FROM files WHERE session_id = ?
                      )""",
                (session_id, session_id, session_id, session_id, session_id, session_id, session_id, session_id, session_id)
            ).fetchall()
        else:
            rows = self._con.execute("SELECT * FROM edges").fetchall()
        return [dict(r) for r in rows]

    def get_all_nodes(self, session_id: Optional[str] = None) -> list[dict]:
        """
        Returns all nodes, or nodes filtered to a specific session_id.
        """
        nodes = []
        is_filtered = bool(session_id and session_id.lower() not in ("all", "universal"))

        for table, ntype, id_col in [
            ("root_causes", "RootCause", "rc_id"),
            ("errors", "Error", "error_id"),
            ("files", "File", "path"),
            ("fixes", "Fix", "fix_id"),
            ("commits", "Commit", "commit_hash"),
            ("sessions", "Session", "session_id"),
        ]:
            try:
                if is_filtered:
                    if table == "sessions":
                        query = f"SELECT * FROM {table} WHERE session_id = ?"
                    else:
                        query = f"SELECT * FROM {table} WHERE session_id = ?"
                    rows = self._con.execute(query, (session_id,)).fetchall()
                else:
                    rows = self._con.execute(f"SELECT * FROM {table}").fetchall()

                for r in rows:
                    d = dict(r)
                    nid = d.get(id_col) or d.get("id") or d.get("path", "unknown")
                    # Clean binary bytes so data is always JSON-serializable
                    safe_data = {
                        k: (v if not isinstance(v, (bytes, bytearray)) else None)
                        for k, v in d.items()
                    }
                    nodes.append({
                        "id": nid,
                        "type": ntype,
                        "session_id": d.get("session_id", "default"),
                        "data": safe_data,
                    })
            except sqlite3.OperationalError:
                pass
        return nodes

    def get_sessions(self) -> list[dict]:
        """
        Returns all debugging sessions stored in CausalDebug with metrics.
        """
        try:
            sessions_query = """
                SELECT s.session_id, s.agent_name, s.started_at, s.meta_json
                FROM sessions s
                UNION
                SELECT DISTINCT session_id, 'OpenCode' as agent_name, timestamp as started_at, '{}' as meta_json
                FROM fixes WHERE session_id != 'default' AND session_id NOT IN (SELECT session_id FROM sessions)
                UNION
                SELECT DISTINCT session_id, 'Agent' as agent_name, timestamp as started_at, '{}' as meta_json
                FROM errors WHERE session_id != 'default' AND session_id NOT IN (SELECT session_id FROM sessions)
                ORDER BY started_at DESC
            """
            rows = self._con.execute(sessions_query).fetchall()
            result = []
            for r in rows:
                sid = r["session_id"]
                err_cnt = self._con.execute("SELECT COUNT(*) FROM errors WHERE session_id=?", (sid,)).fetchone()[0]
                rc_cnt = self._con.execute("SELECT COUNT(*) FROM root_causes WHERE session_id=?", (sid,)).fetchone()[0]
                fix_cnt = self._con.execute("SELECT COUNT(*) FROM fixes WHERE session_id=?", (sid,)).fetchone()[0]
                file_cnt = self._con.execute("SELECT COUNT(*) FROM files WHERE session_id=?", (sid,)).fetchone()[0]
                edge_cnt = len(self.get_all_edges(session_id=sid))

                meta = {}
                if r["meta_json"]:
                    try:
                        meta = json.loads(r["meta_json"])
                    except Exception:
                        pass

                result.append({
                    "session_id": sid,
                    "agent_name": r["agent_name"],
                    "started_at": r["started_at"],
                    "meta": meta,
                    "stats": {
                        "errors": err_cnt,
                        "root_causes": rc_cnt,
                        "fixes": fix_cnt,
                        "files": file_cnt,
                        "total_nodes": err_cnt + rc_cnt + fix_cnt + file_cnt,
                        "edges": edge_cnt,
                    }
                })
            return result
        except Exception as e:
            logger.error("Failed to query sessions: %s", e)
            return []

    def get_session_memory(self, session_id: str) -> dict[str, Any]:
        """
        Returns full graph memory structure created specifically in a given session.
        """
        nodes = self.get_all_nodes(session_id=session_id)
        edges = self.get_all_edges(session_id=session_id)

        session_row = self._con.execute(
            "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
        ).fetchone()

        raw_info = dict(session_row) if session_row else {"session_id": session_id, "agent_name": "OpenCode"}
        safe_session_info = {
            k: (v if not isinstance(v, (bytes, bytearray)) else None)
            for k, v in raw_info.items()
        }

        return {
            "session_id": session_id,
            "session_info": safe_session_info,
            "nodes": nodes,
            "edges": edges,
            "summary": {
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "node_types": {t: sum(1 for n in nodes if n["type"] == t) for t in set(n["type"] for n in nodes)},
            }
        }

    def get_root_cause_by_id(self, rc_id: str) -> Optional[sqlite3.Row]:
        return self._con.execute(
            "SELECT * FROM root_causes WHERE rc_id=?", (rc_id,)
        ).fetchone()

    def get_fixes_for_root_cause(self, rc_id: str) -> list[sqlite3.Row]:
        return self._con.execute(
            """SELECT f.* FROM fixes f
               JOIN edges e ON e.dst_id=f.fix_id
               WHERE e.src_id=? AND e.relation IN ('ROOT_CAUSE_HAS_FIX', 'FIXED_BY')""",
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

    def close(self) -> None:
        self._con.close()
        logger.info("GraphStore closed: %s", self.db_path)
