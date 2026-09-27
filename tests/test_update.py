"""
tests/test_update.py
====================
Acceptance check AC-0: GraphUpdater processes all event kinds correctly.
Uses embed=False to avoid loading sentence-transformers during CI.
"""

import json
import uuid
import pytest
from pathlib import Path
from causaldebug.graph.store import GraphStore
from causaldebug.graph.update import GraphUpdater


COMMIT_EVENT = {
    "event_id": str(uuid.uuid4()),
    "timestamp": "2025-01-01T00:00:00+00:00",
    "kind": "commit",
    "session_id": "test-session",
    "payload": {
        "commit_hash": "deadbeef",
        "message": "Fix NameError in utils.py",
        "files": ["utils.py", "main.py"],
    },
}

ERROR_EVENT = {
    "event_id": str(uuid.uuid4()),
    "timestamp": "2025-01-01T00:01:00+00:00",
    "kind": "error",
    "session_id": "test-session",
    "payload": {
        "error_text": "NameError: name 'foo' is not defined",
        "source": "pytest",
    },
}

LLM_EVENT = {
    "event_id": str(uuid.uuid4()),
    "timestamp": "2025-01-01T00:02:00+00:00",
    "kind": "llm_response",
    "session_id": "test-session",
    "payload": {
        "role": "assistant",
        "content": "I'll fix the NameError by importing foo at the top.",
    },
}


@pytest.fixture
def store(tmp_path):
    s = GraphStore(tmp_path / "test.db")
    yield s
    s.close()


def test_handle_commit(store):
    u = GraphUpdater(store, embed=False)
    u.process_event(COMMIT_EVENT)
    row = store._con.execute(
        "SELECT * FROM commits WHERE commit_hash='deadbeef'"
    ).fetchone()
    assert row is not None
    files = store._con.execute("SELECT * FROM files").fetchall()
    assert len(files) == 2
    edges = store.get_edges("deadbeef")
    assert len(edges) == 2
    assert all(e["relation"] == "COMMIT_TOUCHES_FILE" for e in edges)


def test_handle_error(store):
    u = GraphUpdater(store, embed=False)
    u.process_event(COMMIT_EVENT)
    u.process_event(ERROR_EVENT)
    errors = store._con.execute("SELECT * FROM errors").fetchall()
    assert len(errors) == 1
    # Root cause inferred
    rcs = store.get_all_root_causes()
    assert len(rcs) == 1
    assert "NameError" in rcs[0]["label"]


def test_handle_llm_response_creates_fix(store):
    u = GraphUpdater(store, embed=False)
    u.process_event(COMMIT_EVENT)
    u.process_event(ERROR_EVENT)
    u.process_event(LLM_EVENT)
    fixes = store.get_all_fixes()
    assert len(fixes) == 1


def test_unknown_event_ignored(store):
    u = GraphUpdater(store, embed=False)
    u.process_event({"kind": "unknown_kind", "session_id": "s1",
                     "timestamp": "2025-01-01T00:00:00Z", "payload": {}})
    # No crash, no data written
    assert store.get_all_root_causes() == []


def test_replay_log(tmp_path):
    from causaldebug.graph.update import replay_log
    log = tmp_path / "events.jsonl"
    log.write_text(
        json.dumps(COMMIT_EVENT) + "\n" +
        json.dumps(ERROR_EVENT)  + "\n" +
        json.dumps(LLM_EVENT)    + "\n"
    )
    store = GraphStore(tmp_path / "replay.db")
    count = replay_log(log, store, embed=False)
    assert count == 3
    assert len(store.get_all_root_causes()) == 1
    store.close()
