"""
causaldebug/mcp_server.py
=========================
Model Context Protocol (MCP) Server for CausalDebug.

Allows live interactive manual testing and demonstration of CausalDebug capabilities
via the MCP Inspector (npx @modelcontextprotocol/inspector).

Usage:
    npx @modelcontextprotocol/inspector .venv/Scripts/python.exe causaldebug/mcp_server.py
"""

from __future__ import annotations

import json
import os
import sys
import subprocess
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP

from causaldebug import config
from causaldebug.graph.store import GraphStore
from causaldebug.scoring import rank as rank_module
from causaldebug.graph.update import GraphUpdater

# Initialize FastMCP Server
mcp = FastMCP("CausalDebug Inspector Server")


@mcp.resource("causaldebug://config")
def get_config_resource() -> str:
    """Resource returning system configuration settings."""
    cfg = {
        "DB_PATH": str(config.DB_PATH),
        "EVENT_LOG": str(config.EVENT_LOG),
        "WEIGHTS": {
            "W_STRUCT": getattr(config, "W_STRUCT", 0.2),
            "W_HIST": getattr(config, "W_HIST", 0.2),
            "W_REC": getattr(config, "W_REC", 0.2),
            "W_COOC": getattr(config, "W_COOC", 0.2),
            "W_SIM": getattr(config, "W_SIM", 0.2),
        }
    }
    return json.dumps(cfg, indent=2)


@mcp.resource("causaldebug://graph/stats")
def get_stats_resource() -> str:
    """Resource returning live database graph statistics."""
    store = GraphStore()
    try:
        nodes = store.get_all_nodes()
        edges = store.get_all_edges()
        stats = {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "node_types": {},
            "edge_relations": {}
        }
        for n in nodes:
            t = n.get("type", "Unknown")
            stats["node_types"][t] = stats["node_types"].get(t, 0) + 1
        for e in edges:
            r = e.get("relation", "Unknown")
            stats["edge_relations"][r] = stats["edge_relations"].get(r, 0) + 1
        return json.dumps(stats, indent=2)
    finally:
        store.close()


@mcp.tool()
def get_graph_summary() -> str:
    """
    Get summary metrics and count breakdowns of nodes and edges in the Causal Graph SQLite database.
    """
    store = GraphStore()
    try:
        nodes = store.get_all_nodes()
        edges = store.get_all_edges()
        
        type_counts = {}
        for n in nodes:
            t = n.get("type", "Unknown")
            type_counts[t] = type_counts.get(t, 0) + 1

        rel_counts = {}
        for e in edges:
            r = e.get("relation", "Unknown")
            rel_counts[r] = rel_counts.get(r, 0) + 1

        output = [
            "### 📊 Causal Graph Summary",
            f"- **Database Location**: `{config.DB_PATH}`",
            f"- **Total Nodes**: {len(nodes)}",
            f"- **Total Edges**: {len(edges)}",
            "",
            "#### Node Breakdown by Type:",
        ]
        if type_counts:
            for k, v in type_counts.items():
                output.append(f"  - **{k}**: {v}")
        else:
            output.append("  - *(No nodes found. Run seed_demo_data tool to populate sample data)*")

        output.append("")
        output.append("#### Edge Breakdown by Relation:")
        if rel_counts:
            for k, v in rel_counts.items():
                output.append(f"  - `{k}`: {v}")
        else:
            output.append("  - *(No edges found)*")

        return "\n".join(output)
    finally:
        store.close()


@mcp.tool()
def rank_root_causes(query_text: str, error_signature: str = "", top_k: int = 5) -> str:
    """
    Rank root cause candidates for a target error query using the 5-factor scoring engine:
    (Structural Centrality, Log Frequency, Temporal Recency, Co-occurrence, and Cosine Similarity).

    Args:
        query_text: The user failure description or exception message.
        error_signature: (Optional) Normalized error signature string (e.g. 'ValueError: invalid literal').
        top_k: Number of ranked results to return (default 5).
    """
    store = GraphStore()
    try:
        results = rank_module.rank(
            query_text=query_text,
            error_sig=error_signature,
            store=store,
            top_k=top_k
        )
        if not results:
            return f"❌ No root cause nodes found in database for query: '{query_text}'. Try seeding demo data first using the seed_demo_data tool."

        output = [
            f"### 🎯 Root Cause Ranking Results for Query: '{query_text}'",
            f"*(Showing top {len(results)} matches)*\n"
        ]
        for idx, res in enumerate(results, 1):
            output.append(f"#### #{idx}: {res.label} (`ID: {res.rc_id}`)")
            output.append(f"- **Final Multi-Factor Score**: `{res.final_score:.4f}`")
            output.append("  - **Score Breakdown**:")
            output.append(f"    - Cosine Similarity: `{res.score_sim:.4f}`")
            output.append(f"    - Co-occurrence Score: `{res.score_cooccur:.4f}`")
            output.append(f"    - Recency Decay Score: `{res.score_recency:.4f}`")
            output.append(f"    - Historical Frequency: `{res.score_hist:.4f}`")
            output.append(f"    - Structural Centrality: `{res.score_struct:.4f}`")
            
            if res.fixes:
                output.append("  - **Linked Historical Fixes**:")
                for f in res.fixes:
                    fix_id = f.get("fix_id", "N/A")
                    fix_desc = f.get("diff_text") or f.get("diff") or f.get("description", "No description")
                    output.append(f"    - Fix `{fix_id}`: {fix_desc}")
            else:
                output.append("  - **Linked Historical Fixes**: None recorded")
            output.append("")

        return "\n".join(output)
    finally:
        store.close()


@mcp.tool()
def seed_demo_data() -> str:
    """
    Populate the SQLite Causal Graph database with rich synthetic demo nodes, edges, errors, and historical fixes.
    Useful for demonstration and manual testing with MCP Inspector.
    """
    store = GraphStore()
    try:
        # Load embedding model to generate embeddings for demo root causes
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

        rc1_desc = "Unchecked Null Pointer / None dereference in event pipeline processing"
        rc2_desc = "Database lock contention due to unclosed SQLite transaction connections"
        rc3_desc = "Type error when casting raw string response to integer count"

        rc1_emb = model.encode(rc1_desc)
        rc2_emb = model.encode(rc2_desc)
        rc3_emb = model.encode(rc3_desc)

        # 1. Upsert Root Cause Nodes
        store.upsert_node("RootCause", {
            "rc_id": "rc_null_pointer",
            "description": rc1_desc,
            "label": rc1_desc,
            "embedding": rc1_emb,
            "category": "LogicError"
        })
        store.upsert_node("RootCause", {
            "rc_id": "rc_db_lock_timeout",
            "description": rc2_desc,
            "label": rc2_desc,
            "embedding": rc2_emb,
            "category": "Concurrency"
        })
        store.upsert_node("RootCause", {
            "rc_id": "rc_type_coercion",
            "description": rc3_desc,
            "label": rc3_desc,
            "embedding": rc3_emb,
            "category": "TypeError"
        })

        # 2. Upsert Error Nodes
        store.upsert_node("Error", {
            "error_id": "err_null_attr",
            "signature": "AttributeError: 'NoneType' object has no attribute 'get'",
            "stack_trace": "AttributeError: 'NoneType' object has no attribute 'get' at parser.py:42"
        })
        store.upsert_node("Error", {
            "error_id": "err_db_locked",
            "signature": "sqlite3.OperationalError: database is locked",
            "stack_trace": "sqlite3.OperationalError: database is locked at store.py:115"
        })

        # 3. Upsert File Nodes
        store.upsert_node("File", {"path": "causaldebug/parser.py"})
        store.upsert_node("File", {"path": "causaldebug/graph/store.py"})

        # 4. Upsert Fix Nodes
        store.upsert_node("Fix", {
            "fix_id": "fix_null_check",
            "diff": "Add explicit `if obj is not None:` guard before calling `.get()`",
            "diff_text": "Add explicit `if obj is not None:` guard before calling `.get()`",
            "commit_hash": "a1b2c3d4"
        })
        store.upsert_node("Fix", {
            "fix_id": "fix_store_close",
            "diff": "Ensure SQLite database connection is closed inside `try...finally` block",
            "diff_text": "Ensure SQLite database connection is closed inside `try...finally` block",
            "commit_hash": "e5f6g7h8"
        })

        # 5. Connect Edges
        store.upsert_edge("err_null_attr", "rc_null_pointer", "ERROR_HAS_ROOT_CAUSE")
        store.upsert_edge("err_db_locked", "rc_db_lock_timeout", "ERROR_HAS_ROOT_CAUSE")
        store.upsert_edge("rc_null_pointer", "causaldebug/parser.py", "ROOT_CAUSE_LOCATED_IN")
        store.upsert_edge("rc_db_lock_timeout", "causaldebug/graph/store.py", "ROOT_CAUSE_LOCATED_IN")
        store.upsert_edge("fix_null_check", "rc_null_pointer", "FIX_RESOLVES")
        store.upsert_edge("rc_null_pointer", "fix_null_check", "ROOT_CAUSE_HAS_FIX")
        store.upsert_edge("fix_store_close", "rc_db_lock_timeout", "FIX_RESOLVES")
        store.upsert_edge("rc_db_lock_timeout", "fix_store_close", "ROOT_CAUSE_HAS_FIX")

        # 6. Increment co-occurrences
        store.increment_cooccurrence("rc_null_pointer", "AttributeError: 'NoneType' object has no attribute 'get'")
        store.increment_cooccurrence("rc_db_lock_timeout", "sqlite3.OperationalError: database is locked")

        return "✅ Successfully seeded demo database with sample RootCauses, Errors, Files, Fixes, Edges, and Embeddings."
    finally:
        store.close()


@mcp.tool()
def reset_demo_data() -> str:
    """
    Wipe and re-seed the SQLite Causal Graph database with fresh demo data.
    Use this to get a clean, reproducible state before a live demonstration or panel presentation.
    """
    import os
    db_path = config.DB_PATH
    # Delete existing database file
    if os.path.exists(db_path):
        os.remove(db_path)
    # Re-seed with fresh demo data
    return seed_demo_data()


@mcp.tool()
def search_graph_nodes(node_type: str = "All") -> str:
    """
    Search and list nodes stored in the SQLite Causal Graph database.

    Args:
        node_type: Filter by node type ('All', 'RootCause', 'Error', 'File', 'Fix', 'Commit', 'Session').
    """
    store = GraphStore()
    try:
        nodes = store.get_all_nodes()
        if node_type.lower() != "all":
            nodes = [n for n in nodes if n.get("type", "").lower() == node_type.lower()]

        if not nodes:
            return f"No nodes found for type '{node_type}'."

        def _safe_data(d: dict) -> dict:
            """Strip binary fields (e.g. embeddings) so data is JSON-serializable."""
            return {k: v for k, v in d.items() if not isinstance(v, (bytes, bytearray))}

        output = [f"### 🔍 Found {len(nodes)} Node(s) (Filter: {node_type})\n"]
        for n in nodes:
            nid = n.get("id", "N/A")
            ntype = n.get("type", "Unknown")
            ndata = _safe_data(n.get("data", {}))
            output.append(f"- **[{ntype}]** `ID: {nid}`")
            output.append(f"  - Data: `{json.dumps(ndata)}`")

        return "\n".join(output)
    finally:
        store.close()


@mcp.tool()
def record_simulated_error(session_id: str, error_signature: str, stack_trace: str) -> str:
    """
    Simulate an incoming error event log entry and update the graph store.

    Args:
        session_id: Aider session identifier (e.g. 'sess_demo_1').
        error_signature: Exception signature (e.g. 'ZeroDivisionError: division by zero').
        stack_trace: Traceback details string.
    """
    store = GraphStore()
    updater = GraphUpdater(store, embed=False)
    try:
        event = {
            "type": "error",
            "session_id": session_id,
            "timestamp": "2026-08-06T12:00:00Z",
            "payload": {
                "error_id": f"err_sim_{os.urandom(4).hex()}",
                "signature": error_signature,
                "stack_trace": stack_trace,
                "source": "mcp_inspector"
            }
        }
        updater.process_event(event)
        return f"✅ Error event recorded for session '{session_id}'. Graph updated."
    finally:
        store.close()


@mcp.tool()
def run_edge_case_tests(suite: str = "edge_cases") -> str:
    """
    Execute Pytest unit tests and return live terminal output formatted with test descriptions.

    Args:
        suite: 'edge_cases' (fast 1.5s run covering scoring & store edge cases) or 'all' (full suite).
    """
    python_exe = sys.executable
    if suite.lower() == "all":
        cmd = [python_exe, "-m", "pytest", "-v", "-s", "tests/test_edge_cases.py", "tests/test_injection.py"]
    else:
        cmd = [python_exe, "-m", "pytest", "-v", "-s", "tests/test_edge_cases.py"]

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        output = res.stdout if res.stdout else res.stderr
        return f"### 🧪 Pytest Execution Results (Suite: {suite})\n\n```text\n{output}\n```"
    except subprocess.TimeoutExpired:
        return "⚠️ Pytest execution timed out. Try running with `suite='edge_cases'` for lightning-fast results."
    except Exception as exc:
        return f"❌ Failed to run pytest execution: {exc}"


if __name__ == "__main__":
    # Run stdin/stdout MCP server for inspector or client integration
    mcp.run(transport="stdio")
