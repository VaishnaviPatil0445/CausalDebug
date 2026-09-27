"""
graph/schema.py
===============
Defines the causal graph node and edge types as Python dataclasses.

Node types:
  Commit     — a git commit made by Aider
  File       — a source file touched in a commit
  Error      — a runtime / test / lint error observed after a commit
  RootCause  — an inferred root-cause label (error class + location)
  Fix        — a diff / edit that resolved an Error

Edge types:
  COMMIT_TOUCHES_FILE  (Commit  → File)
  FILE_CAUSES_ERROR    (File    → Error)
  ERROR_HAS_ROOT_CAUSE (Error   → RootCause)
  ROOT_CAUSE_HAS_FIX   (RootCause → Fix)
  FIX_MODIFIES_FILE    (Fix    → File)

All nodes carry an `embedding` BLOB (numpy float32 array, serialised).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Node dataclasses
# ---------------------------------------------------------------------------

@dataclass
class CommitNode:
    commit_hash: str
    message:     str
    session_id:  str
    timestamp:   str
    files:       list[str] = field(default_factory=list)
    embedding:   Optional[bytes] = None   # serialised float32


@dataclass
class FileNode:
    path:       str
    session_id: str
    embedding:  Optional[bytes] = None


@dataclass
class ErrorNode:
    error_id:   str
    error_text: str
    source:     str
    session_id: str
    timestamp:  str
    embedding:  Optional[bytes] = None


@dataclass
class RootCauseNode:
    rc_id:      str
    label:      str            # e.g. "NameError in utils.py:42"
    session_id: str
    embedding:  Optional[bytes] = None


@dataclass
class FixNode:
    fix_id:     str
    diff_text:  str
    session_id: str
    timestamp:  str
    embedding:  Optional[bytes] = None


# ---------------------------------------------------------------------------
# Edge dataclasses
# ---------------------------------------------------------------------------

@dataclass
class Edge:
    src_id:    str
    src_type:  str    # node table name
    dst_id:    str
    dst_type:  str
    relation:  str    # one of the EDGE_* constants
    weight:    float  = 1.0
    meta_json: str    = "{}"   # arbitrary JSON payload


# Edge relation constants
EDGE_COMMIT_TOUCHES_FILE   = "COMMIT_TOUCHES_FILE"
EDGE_FILE_CAUSES_ERROR     = "FILE_CAUSES_ERROR"
EDGE_ERROR_HAS_ROOT_CAUSE  = "ERROR_HAS_ROOT_CAUSE"
EDGE_ROOT_CAUSE_HAS_FIX    = "ROOT_CAUSE_HAS_FIX"
EDGE_FIX_MODIFIES_FILE     = "FIX_MODIFIES_FILE"
