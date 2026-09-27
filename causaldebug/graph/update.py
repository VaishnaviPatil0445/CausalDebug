"""
graph/update.py
===============
Consumes EventRecords from the JSONL event log and updates the causal graph.

Responsibility (phase boundary):
  - READ events written by interceptor.py.
  - DECIDE which graph nodes/edges to create or update.
  - Does NOT emit events — that is interceptor.py's job.

Pipeline per event kind:
  "commit"       → upsert CommitNode + FileNodes + COMMIT_TOUCHES_FILE edges
  "error"        → upsert ErrorNode  + FILE_CAUSES_ERROR edge (if file known)
  "llm_response" → detect root-cause label + FixNode from assistant content
  "file_write"   → (supplementary, updates FileNode path set)

Embedding:
  Every node text is embedded with sentence-transformers/all-MiniLM-L6-v2
  via the Embedder singleton (lazy-loaded to avoid startup cost).
"""

from __future__ import annotations

import json
import uuid
import logging
import re
from pathlib import Path
from typing import Optional, Any

from causaldebug.graph.schema import (
    CommitNode, FileNode, ErrorNode, RootCauseNode, FixNode, Edge,
    EDGE_COMMIT_TOUCHES_FILE, EDGE_FILE_CAUSES_ERROR,
    EDGE_ERROR_HAS_ROOT_CAUSE, EDGE_ROOT_CAUSE_HAS_FIX, EDGE_FIX_MODIFIES_FILE,
)
from causaldebug.graph.store import GraphStore

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lazy embedder (avoids loading model until first use)
# ---------------------------------------------------------------------------

class _Embedder:
    _instance: Optional["_Embedder"] = None

    def __init__(self) -> None:
        logger.info("Loading sentence-transformers model (first use)…")
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer("all-MiniLM-L6-v2")

    @classmethod
    def get(cls) -> "_Embedder":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def encode(self, text: str):
        import numpy as np
        vec = self._model.encode(text, convert_to_numpy=True)
        return vec.astype(np.float32)


# ---------------------------------------------------------------------------
# Root-cause extraction heuristic (Phase 1 stub — Phase 2 will use LLM)
# ---------------------------------------------------------------------------

_RC_PATTERNS = [
    r"(NameError|TypeError|AttributeError|ImportError|SyntaxError|RuntimeError)[^\n]*",
    r"(AssertionError|KeyError|IndexError|ValueError)[^\n]*",
    r"FAILED\s+[\w/\.]+::\w+",
]

def _extract_root_cause_label(error_text: str) -> str:
    for pat in _RC_PATTERNS:
        m = re.search(pat, error_text)
        if m:
            return m.group(0)[:120]
    return error_text[:80]


# ---------------------------------------------------------------------------
# GraphUpdater
# ---------------------------------------------------------------------------

class GraphUpdater:
    """
    Processes a stream of EventRecords and keeps the causal graph consistent.

    Usage::
        store   = GraphStore(Path("causaldebug.db"))
        updater = GraphUpdater(store, embed=True)
        updater.process_event(event_dict)
        store.close()
    """

    def __init__(self, store: GraphStore, embed: bool = True) -> None:
        self.store = store
        self.embed = embed
        self._last_error_id: Optional[str]  = None
        self._last_commit_hash: Optional[str] = None

    def _emb(self, text: str):
        if not self.embed:
            return None
        return _Embedder.get().encode(text)

    # ------------------------------------------------------------------
    # Event dispatch
    # ------------------------------------------------------------------

    def process_event(self, event: dict[str, Any]) -> None:
        kind = event.get("kind")
        handlers = {
            "commit":       self._handle_commit,
            "file_write":   self._handle_file_write,
            "error":        self._handle_error,
            "llm_response": self._handle_llm_response,
        }
        h = handlers.get(kind)
        if h:
            h(event)
        else:
            logger.debug("Unknown event kind '%s' — skipping.", kind)

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    def _handle_commit(self, event: dict) -> None:
        p = event["payload"]
        node = CommitNode(
            commit_hash = p["commit_hash"],
            message     = p["message"],
            session_id  = event["session_id"],
            timestamp   = event["timestamp"],
            files       = p.get("files", []),
            embedding   = self._emb(p["message"]),
        )
        self.store.upsert_commit(node)
        self._last_commit_hash = node.commit_hash

        for fpath in node.files:
            fnode = FileNode(path=fpath, session_id=node.session_id,
                             embedding=self._emb(fpath))
            self.store.upsert_file(fnode)
            self.store.add_edge(Edge(
                src_id=node.commit_hash, src_type="commits",
                dst_id=fpath,           dst_type="files",
                relation=EDGE_COMMIT_TOUCHES_FILE,
            ))

    def _handle_file_write(self, event: dict) -> None:
        p = event["payload"]
        fnode = FileNode(path=p["path"], session_id=event["session_id"],
                         embedding=self._emb(p["path"]))
        self.store.upsert_file(fnode)

    def _handle_error(self, event: dict) -> None:
        p = event["payload"]
        error_id = str(uuid.uuid4())
        node = ErrorNode(
            error_id   = error_id,
            error_text = p["error_text"],
            source     = p.get("source", "unknown"),
            session_id = event["session_id"],
            timestamp  = event["timestamp"],
            embedding  = self._emb(p["error_text"]),
        )
        self.store.upsert_error(node)
        self._last_error_id = error_id

        # Link to last-seen commit's files via FILE_CAUSES_ERROR
        if self._last_commit_hash:
            edges = self.store.get_edges(self._last_commit_hash)
            for e in edges:
                if e["relation"] == EDGE_COMMIT_TOUCHES_FILE:
                    self.store.add_edge(Edge(
                        src_id=e["dst_id"], src_type="files",
                        dst_id=error_id,    dst_type="errors",
                        relation=EDGE_FILE_CAUSES_ERROR,
                    ))

        # Infer and store root cause
        rc_label = _extract_root_cause_label(p["error_text"])
        rc_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, rc_label))
        rc_node = RootCauseNode(
            rc_id      = rc_id,
            label      = rc_label,
            session_id = event["session_id"],
            embedding  = self._emb(rc_label),
        )
        self.store.upsert_root_cause(rc_node)
        self.store.add_edge(Edge(
            src_id=error_id, src_type="errors",
            dst_id=rc_id,    dst_type="root_causes",
            relation=EDGE_ERROR_HAS_ROOT_CAUSE,
        ))
        # Update co-occurrence index
        self.store.increment_cooccurrence(rc_id, rc_label[:60])

    def _handle_llm_response(self, event: dict) -> None:
        p = event["payload"]
        if p.get("role") != "assistant":
            return
        content = p.get("content", "")
        if not content.strip():
            return

        # Heuristic: assistant response after an error = fix candidate
        if self._last_error_id is None:
            return

        fix_id = str(uuid.uuid4())
        fix_node = FixNode(
            fix_id     = fix_id,
            diff_text  = content,
            session_id = event["session_id"],
            timestamp  = event["timestamp"],
            embedding  = self._emb(content),
        )
        self.store.upsert_fix(fix_node)

        # Link: error → root_cause → fix
        rc_edges = [e for e in self.store.get_edges(self._last_error_id)
                    if e["relation"] == EDGE_ERROR_HAS_ROOT_CAUSE]
        for rc_edge in rc_edges:
            rc_id = rc_edge["dst_id"]
            self.store.add_edge(Edge(
                src_id=rc_id,   src_type="root_causes",
                dst_id=fix_id,  dst_type="fixes",
                relation=EDGE_ROOT_CAUSE_HAS_FIX,
            ))


# ---------------------------------------------------------------------------
# Replay helper — process an entire JSONL event log
# ---------------------------------------------------------------------------

def replay_log(log_path: Path, store: GraphStore, embed: bool = True) -> int:
    """
    Replay all events from a JSONL file into the graph.
    Returns the number of events processed.
    """
    updater = GraphUpdater(store, embed=embed)
    count = 0
    with open(log_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                updater.process_event(event)
                count += 1
            except json.JSONDecodeError as exc:
                logger.warning("Malformed event line: %s", exc)
    return count
