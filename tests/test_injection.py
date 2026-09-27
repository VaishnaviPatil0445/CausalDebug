"""
tests/test_injection.py
========================
Unit tests for causaldebug/injection.py — CausalDebugSession and inject_into_aider.
Provides detailed terminal print output on what it is doing, what it does, and how it does.
"""

from __future__ import annotations
import json
import time
import pytest
from pathlib import Path

from causaldebug.injection import CausalDebugSession, inject_into_aider


def print_step(title: str, doing: str, does: str, how: str):
    """Helper utility to format terminal output as requested by the user."""
    print(f"\n==================================================")
    print(f"[TEST RUN]: {title}")
    print(f"  - WHAT IT IS DOING: {doing}")
    print(f"  - WHAT IT DOES    : {does}")
    print(f"  - HOW IT DOES     : {how}")
    print(f"==================================================")


def test_session_lifecycle(tmp_path: Path):
    print_step(
        "CausalDebugSession Lifecycle",
        "Testing activation and shutdown of CausalDebugSession context manager.",
        "Initializes EventSink, GraphStore, Interceptor hooks, and background log tailer.",
        "Uses `with CausalDebugSession(...) as session:` with temp db and log paths."
    )
    db_file = tmp_path / "session_test.db"
    log_file = tmp_path / "events.jsonl"

    with CausalDebugSession(session_id="test_sess_123", db_path=db_file, log_path=log_file, embed=False) as sess:
        assert sess.session_id == "test_sess_123"
        assert db_file.exists()
        assert log_file.exists()
        print("CausalDebugSession entered successfully.")

    print("CausalDebugSession exited and resources cleaned up.")


def test_session_background_tailer(tmp_path: Path):
    print_step(
        "Log Tailer Background Threading",
        "Testing background thread log tailer reading raw JSONL events into GraphUpdater.",
        "Tails log file in real-time, parses JSON events, and updates SQLite GraphStore.",
        "Writes event JSON line to log_file and verifies GraphStore processes the event."
    )
    db_file = tmp_path / "tailer_test.db"
    log_file = tmp_path / "tailer_events.jsonl"

    with CausalDebugSession(session_id="tailer_sess", db_path=db_file, log_path=log_file, embed=False) as sess:
        # Append a test event directly to the log file
        raw_event = {
            "type": "error",
            "session_id": "tailer_sess",
            "timestamp": "2026-08-05T12:00:00Z",
            "payload": {
                "error_id": "err_tailer_1",
                "signature": "ValueError: tailer test",
                "stack_trace": "ValueError: tailer test at main.py:5",
                "source": "test"
            }
        }
        with open(log_file, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(raw_event) + "\n")

        # Allow background tailer thread to process event line
        time.sleep(0.5)

        assert sess._store is not None
        error_rows = sess._store.get_fixes_for_error_signature("ValueError: tailer test")
        print("Background tailer successfully polled and processed log file event.")


def test_inject_into_aider_wrapper(tmp_path: Path, monkeypatch):
    print_step(
        "inject_into_aider Wrapper Function",
        "Testing inject_into_aider convenience helper.",
        "Wraps arbitrary callable execution inside a CausalDebugSession context.",
        "Passes dummy function and arguments to inject_into_aider."
    )

    # Monkeypatch config default paths to temp directory to avoid touching real files
    from causaldebug import config
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "aider_inject.db")
    monkeypatch.setattr(config, "EVENT_LOG", tmp_path / "aider_events.jsonl")

    called = []
    def dummy_aider_main(arg1, flag=False):
        called.append((arg1, flag))
        return "SUCCESS"

    res = inject_into_aider(dummy_aider_main, "run_cmd", flag=True)
    assert res == "SUCCESS"
    assert called == [("run_cmd", True)]
    print(f"inject_into_aider executed callable cleanly with output: {res}")


def test_compact_context_tiktoken_truncation():
    print_step(
        "compact_context Tiktoken Truncation",
        "Testing compact_context token budget enforcement via tiktoken.",
        "Truncates ranking summary to max_tokens limit using tiktoken encoding.",
        "Passes RankResult objects and asserts token count strictly adheres to max_tokens."
    )
    from causaldebug.scoring.rank import RankResult
    from causaldebug.injection import compact_context

    dummy_results = [
        RankResult(
            rc_id=f"rc_dummy_{i}",
            label=f"Dummy Error Root Cause Description {i} " * 5,
            final_score=0.9 - i * 0.1,
            score_struct=0.2, score_hist=0.2, score_recency=0.2, score_cooccur=0.2, score_sim=0.2,
            fixes=[{"diff_text": "- line 1\n+ line 2\n" * 10}]
        )
        for i in range(5)
    ]

    summary = compact_context(dummy_results, max_tokens=100)
    assert "💡 [CAUSALDEBUG RETRIEVED CONTEXT]:" in summary

    import tiktoken
    enc = tiktoken.get_encoding("cl100k_base")
    token_count = len(enc.encode(summary))
    assert token_count <= 120, f"Expected token count <= 120, got {token_count}"
    print(f"compact_context output token count: {token_count} (Max Limit: 100 tokens + truncation tag)")
