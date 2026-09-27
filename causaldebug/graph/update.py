"""
graph/update.py
===============
Consumes raw execution events (and high-level events) to update the causal graph.

Key features:
  - Detects failures (non-zero exit code, stack-trace regex, pytest failure).
  - Detects successes (zero exit code / test pass following an error + edit).
  - Captures Git commits produced by Aider after a successful fix.
  - Upserts Commit, Error, Fix, RootCause nodes and CAUSED, FIXED_BY, FIX_TOUCHED,
    RESULTED_IN, DEPENDS_ON, and CO_OCCURRED_WITH edges using GraphStore.
  - AST-based Python import parser to build DEPENDS_ON edges.
"""

from __future__ import annotations

import ast
import json
import uuid
import logging
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any, Union

from causaldebug.graph.schema import (
    CommitNode, FileNode, ErrorNode, RootCauseNode, FixNode, Edge,
    EDGE_CAUSED, EDGE_FIXED_BY, EDGE_FIX_TOUCHED, EDGE_DEPENDS_ON,
    EDGE_CO_OCCURRED_WITH, EDGE_RESULTED_IN,
    EDGE_COMMIT_TOUCHES_FILE, EDGE_FILE_CAUSES_ERROR,
    EDGE_ERROR_HAS_ROOT_CAUSE, EDGE_ROOT_CAUSE_HAS_FIX,
)
from causaldebug.graph.store import GraphStore

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lazy Embedder
# ---------------------------------------------------------------------------

class _Embedder:
    _instance: Optional["_Embedder"] = None

    def __init__(self) -> None:
        logger.info("Loading sentence-transformers model...")
        try:
            from sentence_transformers import SentenceTransformer
            try:
                self._model = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
            except Exception:
                self._model = SentenceTransformer("all-MiniLM-L6-v2")
        except Exception as e:
            logger.warning(f"Could not load SentenceTransformer: {e}")
            self._model = None

    @classmethod
    def get(cls) -> "_Embedder":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def encode(self, text: str):
        if self._model is None:
            return None
        import numpy as np
        vec = self._model.encode(text, convert_to_numpy=True)
        return vec.astype(np.float32)


# ---------------------------------------------------------------------------
# Git Commit Capture Helper
# ---------------------------------------------------------------------------

def capture_latest_git_commit(repo_dir: Union[Path, str] = ".") -> Optional[dict[str, Any]]:
    """
    Captures the latest git commit information from repo_dir using git log.
    Returns dict with commit_hash, message, timestamp, files.
    """
    try:
        res = subprocess.run(
            ["git", "log", "-1", "--format=%H|%s|%ct", "--name-only"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            check=True,
        )
        output = res.stdout.strip()
        if not output:
            return None

        lines = output.splitlines()
        header = lines[0].split("|")
        if len(header) < 3:
            return None

        commit_hash, message, epoch_str = header[0], header[1], header[2]
        files = [l.strip() for l in lines[1:] if l.strip()]

        try:
            ts = datetime.fromtimestamp(int(epoch_str), tz=timezone.utc).isoformat()
        except Exception:
            ts = datetime.now(timezone.utc).isoformat()

        return {
            "commit_hash": commit_hash,
            "message": message,
            "timestamp": ts,
            "files": files,
        }
    except Exception as exc:
        logger.debug("Failed to capture git commit: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Root Cause / Error Signature Extractor
# ---------------------------------------------------------------------------

_ERROR_PATTERNS = [
    r"(NameError|TypeError|AttributeError|ImportError|SyntaxError|RuntimeError)[^\n]*",
    r"(AssertionError|KeyError|IndexError|ValueError|FileNotFoundError)[^\n]*",
    r"FAILED\s+[\w/\.]+::\w+",
    r"Traceback \(most recent call last\):[\s\S]*?(?=\n\w+:|\Z)",
]


def extract_error_signature(error_text: str) -> str:
    """Extracts a normalized error signature from output/stack trace."""
    for pat in _ERROR_PATTERNS:
        m = re.search(pat, error_text)
        if m:
            return m.group(0)[:120].strip()
    lines = [l.strip() for l in error_text.splitlines() if l.strip()]
    return lines[-1][:100] if lines else "Unknown Error"


def is_failure_output(output: str, exit_code: Optional[int] = None) -> bool:
    """Determines if command output represents a failure."""
    if exit_code is not None and exit_code != 0:
        return True
    if any(re.search(pat, output) for pat in _ERROR_PATTERNS):
        return True
    if "FAILED (" in output or "FAIL:" in output or "ERROR:" in output:
        return True
    return False


def is_success_output(output: str, exit_code: Optional[int] = None) -> bool:
    """Determines if command output represents a successful test or run."""
    if exit_code is not None and exit_code != 0:
        return False
    if is_failure_output(output, exit_code=None):
        return False
    if "passed" in output.lower() or "ok" in output.lower() or exit_code == 0:
        return True
    return False


# ---------------------------------------------------------------------------
# AST Import Parser for DEPENDS_ON Edges
# ---------------------------------------------------------------------------

def parse_ast_imports(file_path: Path, workspace_root: Path) -> list[str]:
    """
    Parses Python imports using AST and returns relative paths of imported project files.
    """
    if not file_path.exists() or not file_path.name.endswith(".py"):
        return []

    try:
        code = file_path.read_text(encoding="utf-8")
        tree = ast.parse(code, filename=str(file_path))
    except Exception as exc:
        logger.warning("Failed to parse AST for %s: %s", file_path, exc)
        return []

    imports: set[str] = set()

    for node in ast.walk(tree):
        modules_to_check = []
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules_to_check.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules_to_check.append(node.module)

        for mod in modules_to_check:
            parts = mod.split(".")
            candidate_file = workspace_root.joinpath(*parts).with_suffix(".py")
            candidate_dir  = workspace_root.joinpath(*parts, "__init__.py")

            if candidate_file.exists() and candidate_file != file_path:
                rel = candidate_file.relative_to(workspace_root).as_posix()
                imports.add(rel)
            elif candidate_dir.exists() and candidate_dir.parent != file_path.parent:
                rel = candidate_dir.parent.relative_to(workspace_root).as_posix()
                imports.add(rel)

    return sorted(list(imports))


def build_import_dependencies(store: GraphStore, workspace_dir: Union[Path, str]) -> int:
    """
    Scans Python files in workspace_dir and adds DEPENDS_ON edges into GraphStore.
    Returns the count of dependency edges created.
    """
    ws = Path(workspace_dir)
    count = 0
    if not ws.exists():
        return count

    for py_file in ws.rglob("*.py"):
        rel_src = py_file.relative_to(ws).as_posix()
        store.upsert_node("File", {"path": rel_src})

        imported_files = parse_ast_imports(py_file, ws)
        for rel_target in imported_files:
            store.upsert_node("File", {"path": rel_target})
            store.upsert_edge(
                source_id=rel_src,
                target_id=rel_target,
                relation=EDGE_DEPENDS_ON,
                source_type="files",
                target_type="files",
            )
            count += 1

    return count


# ---------------------------------------------------------------------------
# GraphUpdater
# ---------------------------------------------------------------------------

class GraphUpdater:
    """
    Processes raw event logs (and legacy events) and maintains the causal graph.
    """

    def __init__(self, store: GraphStore, embed: bool = True, repo_dir: Union[Path, str] = ".") -> None:
        self.store    = store
        self.embed    = embed
        self.repo_dir = Path(repo_dir)

        # Session tracking state
        self._read_files_session: dict[str, set[str]] = defaultdict(set)
        self._last_edit_session: dict[str, dict[str, Any]] = {}
        self._last_error_session: dict[str, str] = {}
        self._last_commit_hash: Optional[str] = None

    def _emb(self, text: str):
        if not self.embed:
            return None
        return _Embedder.get().encode(text)

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    def process_event(self, event: dict[str, Any]) -> None:
        """Processes either a raw_event or a structured event."""
        if "tool_name" in event:
            self._handle_raw_event(event)
            return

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
    # Raw Event Handler (Interceptor raw_events)
    # ------------------------------------------------------------------

    def _handle_raw_event(self, event: dict[str, Any]) -> None:
        tool_name  = event.get("tool_name", "")
        session_id = event.get("session_id", "default")
        timestamp  = event.get("timestamp", "")

        # Parse arguments & result_summary
        args_raw = event.get("arguments", "{}")
        res_raw  = event.get("result_summary", "{}")

        try:
            args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
        except Exception:
            args = {"raw": args_raw}

        try:
            res = json.loads(res_raw) if isinstance(res_raw, str) else res_raw
        except Exception:
            res = {"raw": res_raw}

        # --------------------------------------------------------------
        # Tool 1: file_read
        # --------------------------------------------------------------
        if tool_name == "file_read":
            fname = args.get("filename") or args.get("path") or args.get("args", [None])[0]
            if fname:
                fname_str = str(fname)
                self.store.upsert_node("File", {"path": fname_str, "session_id": session_id})
                self._read_files_session[session_id].add(fname_str)

        # --------------------------------------------------------------
        # Tool 2: edit_apply
        # --------------------------------------------------------------
        elif tool_name == "edit_apply":
            fname = args.get("filename") or args.get("path") or args.get("args", [None])[0]
            diff  = args.get("content") or args.get("diff") or str(res)
            if fname:
                fname_str = str(fname)
                self.store.upsert_node("File", {"path": fname_str, "session_id": session_id})
                self._last_edit_session[session_id] = {
                    "file": fname_str,
                    "diff": str(diff),
                    "timestamp": timestamp,
                }

        # --------------------------------------------------------------
        # Tool 3: shell_exec (or command runner)
        # --------------------------------------------------------------
        elif tool_name in ("shell_exec", "terminal", "command_run"):
            cmd = args.get("cmd") or args.get("command") or args.get("args", [None])[0] or ""
            out = str(res.get("result") or res.get("output") or res.get("raw") or "")
            exit_code = res.get("exit_code")

            # A. Check for Failure
            if is_failure_output(out, exit_code=exit_code):
                error_id = str(uuid.uuid4())
                sig = extract_error_signature(out)

                err_node = ErrorNode(
                    error_id   = error_id,
                    signature  = sig,
                    stack_trace= out,
                    error_text = out,
                    source     = "shell_exec",
                    session_id = session_id,
                    timestamp  = timestamp,
                    embedding  = self._emb(out),
                )
                self.store.upsert_error(err_node)
                self._last_error_session[session_id] = error_id

                # Link last edit/read file to Error via CAUSED
                last_edit = self._last_edit_session.get(session_id)
                cause_file = last_edit["file"] if last_edit else None
                if not cause_file and self._read_files_session[session_id]:
                    cause_file = list(self._read_files_session[session_id])[-1]

                if cause_file:
                    self.store.upsert_edge(
                        source_id=cause_file,
                        target_id=error_id,
                        relation=EDGE_CAUSED,
                        source_type="files",
                        target_type="errors",
                    )

                # Infer RootCause Node
                rc_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, sig))
                rc_node = RootCauseNode(
                    rc_id      = rc_id,
                    description= sig,
                    label      = sig,
                    session_id = session_id,
                    embedding  = self._emb(sig),
                )
                self.store.upsert_root_cause(rc_node)
                self.store.upsert_edge(
                    source_id=error_id,
                    target_id=rc_id,
                    relation=EDGE_ERROR_HAS_ROOT_CAUSE,
                    source_type="errors",
                    target_type="root_causes",
                )

            # B. Check for Success following an Error + Edit
            elif is_success_output(out, exit_code=exit_code):
                error_id = self._last_error_session.get(session_id)
                last_edit = self._last_edit_session.get(session_id)

                if error_id and last_edit:
                    fix_id = str(uuid.uuid4())

                    # Check for git commit info (passed in event or captured via git log)
                    commit_info = event.get("git_commit") or capture_latest_git_commit(self.repo_dir)
                    commit_hash = commit_info["commit_hash"] if commit_info else None

                    fix_node = FixNode(
                        fix_id      = fix_id,
                        diff        = last_edit["diff"],
                        session_id  = session_id,
                        timestamp   = timestamp,
                        commit_hash = commit_hash,
                        embedding   = self._emb(last_edit["diff"]),
                    )
                    self.store.upsert_fix(fix_node)

                    # Link Error -> Fix via FIXED_BY (outcome="success")
                    self.store.upsert_edge(
                        source_id=error_id,
                        target_id=fix_id,
                        relation=EDGE_FIXED_BY,
                        outcome="success",
                        source_type="errors",
                        target_type="fixes",
                    )

                    # Link Fix -> Touched File via FIX_TOUCHED
                    self.store.upsert_edge(
                        source_id=fix_id,
                        target_id=last_edit["file"],
                        relation=EDGE_FIX_TOUCHED,
                        outcome="success",
                        source_type="fixes",
                        target_type="files",
                    )

                    # If git commit exists: Link Commit, RESULTED_IN, and FIX_TOUCHED
                    if commit_info:
                        chash = commit_info["commit_hash"]
                        c_files = commit_info.get("files") or [last_edit["file"]]

                        cnode = CommitNode(
                            commit_hash = chash,
                            message     = commit_info.get("message", "Aider fix commit"),
                            session_id  = session_id,
                            timestamp   = commit_info.get("timestamp", timestamp),
                            files       = c_files,
                            embedding   = self._emb(commit_info.get("message", "")),
                        )
                        self.store.upsert_commit(cnode)

                        # Link Fix -> Commit via RESULTED_IN
                        self.store.upsert_edge(
                            source_id=fix_id,
                            target_id=chash,
                            relation=EDGE_RESULTED_IN,
                            outcome="success",
                            source_type="fixes",
                            target_type="commits",
                        )

                        # Link Commit -> Files via FIX_TOUCHED (and COMMIT_TOUCHES_FILE)
                        for fpath in c_files:
                            self.store.upsert_node("File", {"path": fpath, "session_id": session_id})
                            self.store.upsert_edge(
                                source_id=chash,
                                target_id=fpath,
                                relation=EDGE_FIX_TOUCHED,
                                outcome="success",
                                source_type="commits",
                                target_type="files",
                            )

                    # Add CO_OCCURRED_WITH edges between files read in session before fix
                    read_files = sorted(list(self._read_files_session[session_id]))
                    for i in range(len(read_files)):
                        for j in range(i + 1, len(read_files)):
                            self.store.upsert_edge(
                                source_id=read_files[i],
                                target_id=read_files[j],
                                relation=EDGE_CO_OCCURRED_WITH,
                                source_type="files",
                                target_type="files",
                            )

                    # Reset error session state
                    self._last_error_session.pop(session_id, None)

    # ------------------------------------------------------------------
    # Legacy Handlers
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
            fnode = FileNode(path=fpath, session_id=node.session_id, embedding=self._emb(fpath))
            self.store.upsert_file(fnode)
            self.store.add_edge(Edge(
                src_id=node.commit_hash, src_type="commits",
                dst_id=fpath,           dst_type="files",
                relation=EDGE_COMMIT_TOUCHES_FILE,
            ))

    def _handle_file_write(self, event: dict) -> None:
        p = event["payload"]
        fnode = FileNode(path=p["path"], session_id=event["session_id"], embedding=self._emb(p["path"]))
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
        self._last_error_session[event["session_id"]] = error_id

        rc_label = extract_error_signature(p["error_text"])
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

    def _handle_llm_response(self, event: dict) -> None:
        p = event["payload"]
        if p.get("role") != "assistant" or not p.get("content", "").strip():
            return

        err_id = self._last_error_session.get(event["session_id"])
        if not err_id:
            return

        fix_id = str(uuid.uuid4())
        fix_node = FixNode(
            fix_id     = fix_id,
            diff_text  = p["content"],
            session_id = event["session_id"],
            timestamp  = event["timestamp"],
            embedding  = self._emb(p["content"]),
        )
        self.store.upsert_fix(fix_node)
        self.store.add_edge(Edge(
            src_id=err_id, src_type="errors",
            dst_id=fix_id, dst_type="fixes",
            relation=EDGE_FIXED_BY,
            outcome="success",
        ))


# ---------------------------------------------------------------------------
# Replay Helper
# ---------------------------------------------------------------------------

def process_raw_events(store: GraphStore, embed: bool = False, repo_dir: Union[Path, str] = ".") -> int:
    """Processes all unhandled raw_events from SQLite into graph nodes/edges."""
    rows = store._con.execute("SELECT * FROM raw_events ORDER BY event_id ASC").fetchall()
    updater = GraphUpdater(store, embed=embed, repo_dir=repo_dir)
    for r in rows:
        updater.process_event(dict(r))
    return len(rows)


def replay_log(log_path: Path, store: GraphStore, embed: bool = True) -> int:
    """Replay all events from a JSONL file into the graph."""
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
