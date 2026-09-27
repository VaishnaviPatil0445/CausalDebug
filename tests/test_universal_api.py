"""
tests/test_universal_api.py
===========================
Tests for the Universal Agent-Agnostic CausalAgent SDK.
Validates that CausalDebug works 100% independently of Aider.
"""

import pytest
from pathlib import Path
from causaldebug.api import CausalAgent
from causaldebug.graph.store import GraphStore


def test_causal_agent_lifecycle(tmp_path: Path):
    db_file = tmp_path / "test_universal.db"

    with CausalAgent(db_path=db_file) as agent:
        # 1. Record a successful bug fix
        rec_res = agent.record_fix(
            error_message="KeyError: 'timeout' in api_service.py",
            fixed_files=["services/api_service.py"],
            diff="+ timeout = int(os.environ.get('TIMEOUT', '300'))",
            root_cause_explanation="Missing fallback value when TIMEOUT environment variable is unset",
            session_id="opencode_session_1"
        )

        assert rec_res["status"] == "success"
        assert rec_res["session_id"] == "opencode_session_1"
        assert rec_res["fix_id"].startswith("fix_")
        assert rec_res["root_cause_id"].startswith("rc_")

        # 2. Retrieve causal context for a matching error
        context = agent.retrieve_context(
            error_message="KeyError: 'timeout' in api_service.py",
            current_file="services/api_service.py",
            top_k=1,
            max_tokens=300
        )

        assert "CAUSALDEBUG RETRIEVED CONTEXT" in context
        assert "Missing fallback value" in context
        assert "TIMEOUT" in context


def test_causal_agent_db_verification(tmp_path: Path):
    db_file = tmp_path / "test_verify.db"

    agent = CausalAgent(db_path=db_file)
    agent.record_fix(
        error_message="ZeroDivisionError: division by zero",
        fixed_files=["math_utils.py"],
        diff="+ if denom == 0: return 0.0",
        root_cause_explanation="Zero denominator passed to ratio calculation",
        session_id="claude_code_session"
    )
    agent.close()

    # Verify directly via standard GraphStore
    store = GraphStore(db_file)
    try:
        nodes = store.get_all_nodes()
        files = [n for n in nodes if n["type"] == "File"]
        errors = [n for n in nodes if n["type"] == "Error"]
        fixes = [n for n in nodes if n["type"] == "Fix"]
        edges = store.get_all_edges()

        assert len(files) == 1
        assert len(errors) == 1
        assert len(fixes) == 1
        assert len(edges) >= 2
    finally:
        store.close()
