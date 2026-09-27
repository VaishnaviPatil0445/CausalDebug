"""
tests/test_session_memory.py
============================
End-to-End Verification of Session Memory vs Universal Memory in CausalDebug.
Validates:
1. Multi-session graph insertion & isolation.
2. Universal Knowledge Graph vs Session-specific Knowledge Graph separation.
3. MCP Server session tools (record_successful_fix, get_session_memory, list_sessions, get_graph_summary).
4. FastAPI Dashboard session endpoints (/api/sessions, /api/graph?session_id=..., /api/events?session_id=...).
"""

import json
import pytest
from pathlib import Path
from starlette.testclient import TestClient

from causaldebug.api import CausalAgent
from causaldebug.graph.store import GraphStore
from causaldebug import config
from causaldebug.mcp_server import (
    get_graph_summary,
    get_causal_context,
    record_successful_fix,
    get_session_memory,
    list_sessions,
    search_graph_nodes,
)
from dashboard.server import app


def test_session_registration_and_isolation(tmp_path: Path):
    """
    Verify that nodes, edges, and causal chains created in different agent sessions
    remain properly tagged and isolated per session, while co-existing in the Universal Graph.
    """
    db_file = tmp_path / "test_sessions.db"

    # --- Session 1: OpenCode Alpha fixing Auth NullPointer ---
    with CausalAgent(db_path=db_file) as agent_alpha:
        res_alpha = agent_alpha.record_fix(
            error_message="TypeError: 'NoneType' object is not subscriptable in auth.py",
            fixed_files=["services/auth.py"],
            diff="+ if user is None: return None",
            root_cause_explanation="Unauthenticated user token resulting in NoneType session object",
            session_id="opencode_session_alpha",
            agent_name="OpenCode",
        )
        assert res_alpha["status"] == "success"
        assert res_alpha["session_id"] == "opencode_session_alpha"

    # --- Session 2: OpenCode Beta fixing Network Timeout ---
    with CausalAgent(db_path=db_file) as agent_beta:
        res_beta = agent_beta.record_fix(
            error_message="TimeoutError: Request timed out after 30s in client.py",
            fixed_files=["network/client.py"],
            diff="+ timeout = settings.get('TIMEOUT', 60)",
            root_cause_explanation="Hardcoded network socket timeout too low for slow endpoints",
            session_id="opencode_session_beta",
            agent_name="OpenCode",
        )
        assert res_beta["status"] == "success"
        assert res_beta["session_id"] == "opencode_session_beta"

    # --- GraphStore Audit ---
    store = GraphStore(db_file)
    try:
        # 1. Verify Sessions Registry
        sessions = store.get_sessions()
        session_ids = [s["session_id"] for s in sessions]
        assert "opencode_session_alpha" in session_ids
        assert "opencode_session_beta" in session_ids

        # 2. Session Alpha Memory Check
        alpha_nodes = store.get_all_nodes(session_id="opencode_session_alpha")
        alpha_node_ids = [n["id"] for n in alpha_nodes]
        assert "services/auth.py" in alpha_node_ids
        assert res_alpha["error_id"] in alpha_node_ids
        assert res_alpha["root_cause_id"] in alpha_node_ids
        assert res_alpha["fix_id"] in alpha_node_ids
        # Ensure beta entities are NOT in alpha session memory
        assert "network/client.py" not in alpha_node_ids
        assert res_beta["fix_id"] not in alpha_node_ids

        # 3. Session Beta Memory Check
        beta_nodes = store.get_all_nodes(session_id="opencode_session_beta")
        beta_node_ids = [n["id"] for n in beta_nodes]
        assert "network/client.py" in beta_node_ids
        assert res_beta["fix_id"] in beta_node_ids
        # Ensure alpha entities are NOT in beta session memory
        assert "services/auth.py" not in beta_node_ids
        assert res_alpha["fix_id"] not in beta_node_ids

        # 4. Universal Graph Check (Combines all sessions)
        universal_nodes = store.get_all_nodes(session_id=None)
        universal_node_ids = [n["id"] for n in universal_nodes]
        assert len(universal_nodes) >= len(alpha_nodes) + len(beta_nodes)
        assert "services/auth.py" in universal_node_ids
        assert "network/client.py" in universal_node_ids
        assert res_alpha["fix_id"] in universal_node_ids
        assert res_beta["fix_id"] in universal_node_ids

        # 5. Session Memory Structure Check
        mem_alpha = store.get_session_memory("opencode_session_alpha")
        assert mem_alpha["session_id"] == "opencode_session_alpha"
        assert len(mem_alpha["nodes"]) == len(alpha_nodes)
        assert len(mem_alpha["edges"]) >= 2
    finally:
        store.close()


def test_mcp_tools_session_awareness(tmp_path: Path, monkeypatch):
    """
    Verify all MCP Server tools operate correctly with session awareness.
    """
    test_db = tmp_path / "test_mcp_sessions.db"
    monkeypatch.setattr(config, "DB_PATH", test_db)

    # 1. Universal summary on empty DB
    summary_empty = get_graph_summary()
    assert "Universal Causal Graph Summary" in summary_empty

    # 2. Record fix via MCP tool with explicit session_id
    fix_out = record_successful_fix(
        error_message="ZeroDivisionError: integer division or modulo by zero",
        fixed_files=["math_utils.py"],
        diff="+ if b == 0: raise ValueError('Cannot divide by zero')",
        root_cause_explanation="Unvalidated denominator parameter in division utility",
        session_id="opencode_session_math"
    )
    assert "✅ Successfully recorded fix" in fix_out
    assert "opencode_session_math" in fix_out

    # 3. Retrieve causal context for the recorded error with session_id
    ctx = get_causal_context(
        error_message="ZeroDivisionError: integer division or modulo by zero",
        current_file="math_utils.py",
        session_id="opencode_session_math"
    )
    assert "CAUSALDEBUG RETRIEVED CONTEXT" in ctx
    assert "Unvalidated denominator" in ctx

    # 4. Inspect session memory via MCP tool
    mem_out = get_session_memory("opencode_session_math")
    assert "Session Memory Audit: `opencode_session_math`" in mem_out
    assert "math_utils.py" in mem_out
    assert "CAUSED_BY" in mem_out or "FIXED_BY" in mem_out

    # 5. List sessions via MCP tool
    sess_list_out = list_sessions()
    assert "opencode_session_math" in sess_list_out
    assert "CausalDebug Debugging Sessions" in sess_list_out

    # 6. Session-specific summary vs Universal summary via MCP tool
    sess_summary = get_graph_summary(session_id="opencode_session_math")
    assert "Session Memory Summary (`opencode_session_math`)" in sess_summary
    assert "**Total Nodes**: 5" in sess_summary  # File, Error, RootCause, Fix, Session

    univ_summary = get_graph_summary()
    assert "Universal Causal Graph Summary" in univ_summary

    # 7. Search nodes with session filter
    nodes_filtered = search_graph_nodes(node_type="All", session_id="opencode_session_math")
    assert "math_utils.py" in nodes_filtered
    assert "Session: `opencode_session_math`" in nodes_filtered


def test_dashboard_api_session_endpoints(tmp_path: Path, monkeypatch):
    """
    Verify FastAPI backend endpoints support session filtering & memory inspection.
    """
    test_db = tmp_path / "test_api_dashboard.db"
    monkeypatch.setattr(config, "DB_PATH", test_db)

    # Populate a session
    with CausalAgent(db_path=test_db) as agent:
        agent.record_fix(
            error_message="IndexError: list index out of range in list_service.py",
            fixed_files=["services/list_service.py"],
            diff="+ if not items: return []",
            root_cause_explanation="Empty list accessed with index 0",
            session_id="opencode_sess_api_test",
        )

    # Monkeypatch get_db_path in dashboard.server
    from dashboard import server
    monkeypatch.setattr(server, "get_db_path", lambda: test_db)

    client = TestClient(app)

    # 1. Test /api/sessions endpoint
    res_sess = client.get("/api/sessions")
    assert res_sess.status_code == 200
    sess_data = res_sess.json()
    assert "sessions" in sess_data
    assert len(sess_data["sessions"]) >= 1
    found = any(s["session_id"] == "opencode_sess_api_test" for s in sess_data["sessions"])
    assert found

    # 2. Test /api/sessions/{session_id} memory endpoint
    res_mem = client.get("/api/sessions/opencode_sess_api_test")
    assert res_mem.status_code == 200
    mem_data = res_mem.json()
    assert mem_data["session_id"] == "opencode_sess_api_test"
    assert len(mem_data["nodes"]) >= 4

    # 3. Test /api/graph with session_id (Session Memory)
    res_graph_sess = client.get("/api/graph?session_id=opencode_sess_api_test")
    assert res_graph_sess.status_code == 200
    graph_sess_data = res_graph_sess.json()
    assert graph_sess_data["scope"] == "session"
    assert graph_sess_data["active_session"] == "opencode_sess_api_test"
    assert graph_sess_data["total_nodes"] >= 4

    # 4. Test /api/graph without session_id (Universal Graph)
    res_graph_univ = client.get("/api/graph")
    assert res_graph_univ.status_code == 200
    graph_univ_data = res_graph_univ.json()
    assert graph_univ_data["scope"] == "universal"
    assert graph_univ_data["active_session"] == "universal"

    # 5. Test /api/events with session_id filter
    res_events = client.get("/api/events?session_id=opencode_sess_api_test")
    assert res_events.status_code == 200
    events_data = res_events.json()
    assert "events" in events_data
