"""
graph/schema.py
===============
Defines the causal graph node and edge types as Python dataclasses.

Nodes:
  Commit     — commit_hash, message, timestamp, session_id, files
  File       — path, session_id
  Error      — error_id / signature, stack_trace, source, timestamp, session_id
  RootCause  — rc_id / description / label, session_id
  Fix        — fix_id / diff, timestamp, session_id, commit_hash
  Session    — session_id, agent_name, timestamp

Edge relations (7 Core Types):
  1. CAUSED               (File → Error)
  2. ERROR_HAS_ROOT_CAUSE (Error → RootCause)
  3. FIXED_BY             (Error / RootCause → Fix)
  4. FIX_TOUCHED          (Fix / Commit → File)
  5. RESULTED_IN          (Fix → Commit)
  6. DEPENDS_ON           (File → File)
  7. CO_OCCURRED_WITH     (File → File or Error → Error)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, Any


# ---------------------------------------------------------------------------
# Node Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class CommitNode:
    commit_hash: str
    message:     str
    timestamp:   str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    session_id:  str = "default"
    files:       list[str] = field(default_factory=list)
    embedding:   Optional[bytes] = None

    @property
    def hash(self) -> str:
        return self.commit_hash


@dataclass
class FileNode:
    path:       str
    session_id: str = "default"
    embedding:  Optional[bytes] = None


@dataclass
class ErrorNode:
    error_id:    str
    signature:   str = ""
    stack_trace: str = ""
    error_text:  str = ""
    source:      str = "unknown"
    session_id:  str = "default"
    timestamp:   str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    embedding:   Optional[bytes] = None

    def __post_init__(self):
        if not self.signature:
            self.signature = self.error_id
        if not self.stack_trace:
            self.stack_trace = self.error_text
        if not self.error_text:
            self.error_text = self.stack_trace


@dataclass
class RootCauseNode:
    rc_id:       str
    description: str = ""
    label:       str = ""
    session_id:  str = "default"
    embedding:   Optional[bytes] = None

    def __post_init__(self):
        if not self.description:
            self.description = self.label
        if not self.label:
            self.label = self.description


@dataclass
class FixNode:
    fix_id:      str
    diff:        str = ""
    diff_text:   str = ""
    session_id:  str = "default"
    timestamp:   str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    commit_hash: Optional[str] = None
    embedding:   Optional[bytes] = None

    def __post_init__(self):
        if not self.diff:
            self.diff = self.diff_text
        if not self.diff_text:
            self.diff_text = self.diff


@dataclass
class SessionNode:
    session_id: str
    agent_name: str = "Aider"
    timestamp:  str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    meta_json:  str = "{}"

    @property
    def id(self) -> str:
        return self.session_id


# Alias classes for clean imports matching prompt naming
Commit = CommitNode
File = FileNode
Error = ErrorNode
RootCause = RootCauseNode
Fix = FixNode
Session = SessionNode


# ---------------------------------------------------------------------------
# Edge Dataclass
# ---------------------------------------------------------------------------

@dataclass
class Edge:
    src_id:    str
    dst_id:    str
    relation:  str
    frequency: int = 1
    last_seen: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    outcome:   Optional[str] = None
    src_type:  str = "unknown"
    dst_type:  str = "unknown"
    weight:    float = 1.0
    meta_json: str = "{}"

    @property
    def source_id(self) -> str:
        return self.src_id

    @property
    def target_id(self) -> str:
        return self.dst_id


# Edge relation constants
EDGE_CAUSED           = "CAUSED"
EDGE_FIXED_BY         = "FIXED_BY"
EDGE_FIX_TOUCHED      = "FIX_TOUCHED"
EDGE_DEPENDS_ON       = "DEPENDS_ON"
EDGE_CO_OCCURRED_WITH = "CO_OCCURRED_WITH"
EDGE_RESULTED_IN      = "RESULTED_IN"

# Legacy edge relation constants
EDGE_COMMIT_TOUCHES_FILE  = "COMMIT_TOUCHES_FILE"
EDGE_FILE_CAUSES_ERROR    = "FILE_CAUSES_ERROR"
EDGE_ERROR_HAS_ROOT_CAUSE = "ERROR_HAS_ROOT_CAUSE"
EDGE_ROOT_CAUSE_HAS_FIX   = "ROOT_CAUSE_HAS_FIX"
EDGE_FIX_MODIFIES_FILE    = "FIX_MODIFIES_FILE"
