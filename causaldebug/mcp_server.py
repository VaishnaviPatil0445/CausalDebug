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

# Force UTF-8 encoding across Windows stdout/stderr streams
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"
for _stream in (sys.stdout, sys.stderr):
    _reconfig = getattr(_stream, "reconfigure", None)
    if callable(_reconfig):
        try:
            _reconfig(encoding="utf-8")
        except Exception:
            pass

import importlib
import subprocess
from pathlib import Path
from typing import Any

FastMCP: Any = None
for _mod, _cls in [("mcp.server.mcpserver", "MCPServer"), ("mcp.server.fastmcp", "FastMCP")]:
    try:
        _m = importlib.import_module(_mod)
        if hasattr(_m, _cls):
            FastMCP = getattr(_m, _cls)
            break
    except (ImportError, ModuleNotFoundError):
        continue

if FastMCP is None:
    raise ImportError("Could not load FastMCP from mcp.server.fastmcp or MCPServer from mcp.server.mcpserver")

from causaldebug import config
from causaldebug.graph.store import GraphStore
from causaldebug.scoring import rank as rank_module
from causaldebug.graph.update import GraphUpdater
from causaldebug.api import _log_event

# Autonomous Agent System Prompt & Guidance for CausalDebug MCP Server
SERVER_INSTRUCTIONS = """
You are an intelligent AI Coding Agent equipped with CausalDebug — a persistent Causal Knowledge Graph for autonomous software debugging.

YOUR MANDATORY CAUSAL DEBUGGING RULES:
1. BEFORE ATTEMPTING A FIX (RETRIEVAL PHASE & CONTEXT REDUCTION):
   Whenever the user reports an error, stack trace, bug report, or when a test fails in your environment:
   - You MUST call the `get_causal_context` tool BEFORE proposing edits, guessing root causes, or rewriting code.
   - Pass the error trace, relevant file path, and your current session_id.
   - This returns a token-bounded, high-density causal summary that significantly reduces your LLM context window while providing exact past fixes.
   - Use the returned historical fix diffs and root cause explanations to formulate an exact, minimal, high-confidence patch.

2. AFTER VERIFYING A FIX (RECORDING & LEARNING PHASE):
   Once your code changes have been applied and verified (e.g. tests pass or terminal execution succeeds):
   - You MUST call the `record_successful_fix` tool immediately.
   - Provide the error message, list of modified files, code diff, a concise explanation of the root cause, and your session_id.
   - This records the causal chain (Error -> Root Cause -> Fix -> Files) into the persistent SQLite Knowledge Graph tagged with your session, so all future agent sessions can learn and reuse this fix.

3. SESSION MEMORY & CAUSAL GRAPH AUDITING:
   - Call `get_session_memory` with your session_id to inspect the exact memory created during your current session.
   - Call `list_sessions` to see all historical debugging sessions.
   - You can call `get_graph_summary` or `search_graph_nodes` at any point to inspect stored knowledge or check historical debugging patterns.
"""

# Initialize FastMCP Server with embedded agent instructions
mcp = FastMCP("CausalDebug", instructions=SERVER_INSTRUCTIONS)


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
def get_graph_summary(session_id: str = "") -> str:
    """
    Get summary metrics and count breakdowns of nodes and edges in the Causal Graph SQLite database.
    If session_id is provided, returns statistics for that specific session's memory.
    If omitted or empty, returns Universal graph summary across all sessions.

    Args:
        session_id: (Optional) Agent session identifier to inspect specific session memory.
    """
    _log_event(
        event_type="tool_call",
        session_id=session_id or "universal",
        payload={"tool": "get_graph_summary", "action": "inspected_graph_metrics"}
    )
    store = GraphStore()
    try:
        is_sess = bool(session_id and session_id.lower() not in ("all", "universal"))
        nodes = store.get_all_nodes(session_id=session_id if is_sess else None)
        edges = store.get_all_edges(session_id=session_id if is_sess else None)

        type_counts = {}
        for n in nodes:
            t = n.get("type", "Unknown")
            type_counts[t] = type_counts.get(t, 0) + 1

        rel_counts = {}
        for e in edges:
            r = e.get("relation", "Unknown")
            rel_counts[r] = rel_counts.get(r, 0) + 1

        title = f"### 📊 Session Memory Summary (`{session_id}`)" if is_sess else "### 🌐 Universal Causal Graph Summary (All Sessions)"
        output = [
            title,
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
            output.append("  - *(No nodes found for this selection)*")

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
def get_causal_context(error_message: str, current_file: str = "", top_k: int = 3, session_id: str = "") -> str:
    """
    Universal retrieval & context-reduction tool for OpenCode and ANY AI coding agent.
    Queries the Causal Knowledge Graph for past fixes matching an error and returns
    a compact, high-density prompt text block ready to inject into the LLM prompt.
    Significantly reduces context length and directs the agent toward the verified fix.

    Args:
        error_message: The exception traceback or error string.
        current_file: (Optional) The file currently being debugged.
        top_k: Number of historical fix recommendations to return (default: 3).
        session_id: (Optional) Current agent session ID to log retrieval in the event stream.
    """
    from causaldebug.api import CausalAgent
    agent = CausalAgent()
    try:
        context = agent.retrieve_context(
            error_message=error_message,
            current_file=current_file,
            top_k=top_k,
            max_tokens=450,
            session_id=session_id if session_id else None,
        )
        if not context:
            return "No matching historical root causes or fixes found in Causal Knowledge Graph."
        return context
    finally:
        agent.close()


@mcp.tool()
def record_successful_fix(
    error_message: str,
    fixed_files: list[str],
    diff: str,
    root_cause_explanation: str = "",
    session_id: str = "opencode_session"
) -> str:
    """
    Universal fix recorder tool for OpenCode and any coding agent.
    When an agent successfully fixes a bug (e.g. tests pass), call this tool to store
    the causal chain (Error -> Root Cause -> Fix -> File) into the Knowledge Graph
    tagged with session_id, so that both the Universal Graph and the Session Memory are updated.

    Args:
        error_message: The original error that was solved.
        fixed_files: List of file paths modified to resolve the bug.
        diff: The git patch or code change snippet applied.
        root_cause_explanation: Brief natural-language explanation of the root cause.
        session_id: Agent session identifier (default: 'opencode_session').
    """
    from causaldebug.api import CausalAgent
    agent = CausalAgent()
    try:
        res = agent.record_fix(
            error_message=error_message,
            fixed_files=fixed_files,
            diff=diff,
            root_cause_explanation=root_cause_explanation,
            session_id=session_id,
            agent_name="OpenCode",
        )
        return (
            f"✅ Successfully recorded fix in Causal Knowledge Graph!\n"
            f"- **Session ID**: `{res['session_id']}`\n"
            f"- **Fix ID**: `{res['fix_id']}`\n"
            f"- **Root Cause ID**: `{res['root_cause_id']}`\n"
            f"- **Error ID**: `{res['error_id']}`\n"
            f"- **Files Linked**: {', '.join(f'`{f}`' for f in fixed_files)}\n"
            f"Memory has been committed to both the Universal Graph and Session Memory `{session_id}`."
        )
    finally:
        agent.close()


@mcp.tool()
def get_session_memory(session_id: str) -> str:
    """
    Retrieve the specific memory (nodes, fixes, errors, root causes, causal edges)
    created during a specific agent session in CausalDebug.

    Args:
        session_id: The session identifier (e.g. 'opencode_session_1').
    """
    from causaldebug.api import CausalAgent
    agent = CausalAgent()
    try:
        mem = agent.get_session_memory(session_id)
        nodes = mem.get("nodes", [])
        edges = mem.get("edges", [])
        summary = mem.get("summary", {})

        output = [
            f"### 🧠 Session Memory Audit: `{session_id}`",
            f"- **Agent**: `{mem.get('session_info', {}).get('agent_name', 'OpenCode')}`",
            f"- **Total Session Entities Created**: {summary.get('total_nodes', len(nodes))}",
            f"- **Total Causal Edges Formed**: {summary.get('total_edges', len(edges))}",
            "",
            "#### Created Nodes in this Session:",
        ]
        if nodes:
            for n in nodes:
                nid = n.get("id", "N/A")
                ntype = n.get("type", "Unknown")
                data = n.get("data", {})
                lbl = data.get("label") or data.get("signature") or data.get("path") or nid
                output.append(f"  - **[{ntype}]** `{nid}`: {str(lbl)[:70]}")
        else:
            output.append("  - *(No memory nodes recorded for this session yet)*")

        output.append("")
        output.append("#### Causal Edges Formed in this Session:")
        if edges:
            for e in edges:
                src = e.get("src_id", "?")
                rel = e.get("relation", "LINKED")
                dst = e.get("dst_id", "?")
                output.append(f"  - `{src}` ──[{rel}]──> `{dst}`")
        else:
            output.append("  - *(No edges recorded for this session)*")

        return "\n".join(output)
    finally:
        agent.close()


@mcp.tool()
def list_sessions() -> str:
    """
    List all historical and active debugging sessions stored in CausalDebug,
    along with counts of nodes, fixes, and errors created in each session.
    """
    _log_event(
        event_type="tool_call",
        session_id="universal",
        payload={"tool": "list_sessions", "action": "queried_active_sessions"}
    )
    from causaldebug.api import CausalAgent
    agent = CausalAgent()
    try:
        sessions = agent.list_sessions()
        if not sessions:
            return "No debugging sessions found in Causal Knowledge Graph database."

        output = [
            f"### 📋 CausalDebug Debugging Sessions ({len(sessions)} total)\n",
            "| Session ID | Agent | Started At | Total Nodes | Fixes | Errors | Files | Edges |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for s in sessions:
            sid = s["session_id"]
            agent_name = s.get("agent_name", "OpenCode")
            started = s.get("started_at", "N/A")[:19]
            stats = s.get("stats", {})
            output.append(
                f"| `{sid}` | {agent_name} | {started} | "
                f"**{stats.get('total_nodes', 0)}** | {stats.get('fixes', 0)} | "
                f"{stats.get('errors', 0)} | {stats.get('files', 0)} | {stats.get('edges', 0)} |"
            )
        return "\n".join(output)
    finally:
        agent.close()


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
def search_graph_nodes(node_type: str = "All", session_id: str = "") -> str:
    """
    Search and list nodes stored in the SQLite Causal Graph database.

    Args:
        node_type: Filter by node type ('All', 'RootCause', 'Error', 'File', 'Fix', 'Commit', 'Session').
        session_id: (Optional) Filter nodes created within a specific session.
    """
    _log_event(
        event_type="tool_call",
        session_id=session_id or "universal",
        payload={"tool": "search_graph_nodes", "node_type": node_type}
    )
    store = GraphStore()
    try:
        is_sess = bool(session_id and session_id.lower() not in ("all", "universal"))
        nodes = store.get_all_nodes(session_id=session_id if is_sess else None)
        if node_type.lower() != "all":
            nodes = [n for n in nodes if n.get("type", "").lower() == node_type.lower()]

        if not nodes:
            sess_str = f" in session '{session_id}'" if is_sess else ""
            return f"No nodes found for type '{node_type}'{sess_str}."

        def _safe_data(d: dict) -> dict:
            """Strip binary fields (e.g. embeddings) so data is JSON-serializable."""
            return {k: v for k, v in d.items() if not isinstance(v, (bytes, bytearray))}

        sess_label = f" | Session: {session_id}" if is_sess else " | Scope: Universal"
        output = [f"### 🔍 Found {len(nodes)} Node(s) (Filter: {node_type}{sess_label})\n"]
        for n in nodes:
            nid = n.get("id", "N/A")
            ntype = n.get("type", "Unknown")
            nsess = n.get("session_id", "default")
            ndata = _safe_data(n.get("data", {}))
            output.append(f"- **[{ntype}]** `ID: {nid}` (Session: `{nsess}`)")
            output.append(f"  - Data: `{json.dumps(ndata)}`")

        return "\n".join(output)
    finally:
        store.close()


@mcp.tool()
def record_error_event(session_id: str, error_signature: str, stack_trace: str = "", file_path: str = "") -> str:
    """
    Record an error event as it occurs during an agent session into the causal knowledge graph.

    Args:
        session_id: Agent session identifier (e.g. 'opencode_session_1').
        error_signature: Exception signature (e.g. 'ZeroDivisionError: division by zero').
        stack_trace: Traceback details string.
        file_path: (Optional) Target file path where error occurred.
    """
    store = GraphStore()
    try:
        from causaldebug.graph.schema import ErrorNode, FileNode
        from causaldebug.api import _log_event
        err_id = f"err_{os.urandom(4).hex()}"
        store.upsert_error(ErrorNode(
            error_id=err_id,
            signature=error_signature,
            error_text=stack_trace or error_signature,
            stack_trace=stack_trace or error_signature,
            session_id=session_id,
        ))
        if file_path:
            store.upsert_file(FileNode(path=file_path, session_id=session_id))
            store.upsert_edge(err_id, file_path, "OCCURRED_IN", session_id=session_id)

        _log_event(
            event_type="error_detected",
            session_id=session_id,
            payload={
                "error_id": err_id,
                "signature": error_signature,
                "file_path": file_path,
            }
        )
        return f"✅ Error event recorded for session '{session_id}' (Error ID: `{err_id}`). Graph updated."
    finally:
        store.close()


@mcp.tool()
def record_simulated_error(session_id: str, error_signature: str, stack_trace: str) -> str:
    """
    Backwards-compatible simulator for incoming error event log entry.
    """
    return record_error_event(session_id=session_id, error_signature=error_signature, stack_trace=stack_trace)


@mcp.tool()
def run_edge_case_tests(suite: str = "edge_cases") -> str:
    """
    Execute Pytest unit tests and return live terminal output formatted with test descriptions.

    Args:
        suite: 'edge_cases' (fast 1.5s run covering scoring & store edge cases) or 'all' (full suite).
    """
    _log_event(
        event_type="tool_call",
        session_id="universal",
        payload={"tool": "run_edge_case_tests", "suite": suite}
    )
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


@mcp.prompt("causal_debugging_workflow")
def causal_debugging_workflow_prompt(error_message: str, current_file: str = "") -> str:
    """
    Standard prompt template for coding agents guiding the complete causal debugging cycle.
    """
    return (
        f"You are investigating the following failure:\n"
        f"Error: {error_message}\n"
        f"File: {current_file or 'Unknown'}\n\n"
        f"Instructions:\n"
        f"1. Call `get_causal_context(error_message='{error_message}', current_file='{current_file}')`.\n"
        f"2. Analyze historical fixes and apply minimal verified changes.\n"
        f"3. Run tests to confirm the fix.\n"
        f"4. Call `record_successful_fix` with the error, modified files, diff, and root cause summary.\n"
    )


def main():
    """CLI entrypoint for running the CausalDebug FastMCP Server."""
    import argparse
    parser = argparse.ArgumentParser(description="CausalDebug FastMCP Server for AI Coding Agents")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse"],
        default="stdio",
        help="MCP transport protocol (default: stdio for Claude Code, Cursor, OpenCode)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for SSE transport (default: 8000)"
    )
    parser.add_argument(
        "--info",
        action="store_true",
        help="Print database location and graph statistics, then exit"
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Initialize or verify the ~/.causaldebug root directory"
    )
    parser.add_argument(
        "--inspector",
        action="store_true",
        help="Launch interactive web browser MCP Inspector"
    )
    args = parser.parse_args()

    # Ensure stdout is unbuffered and UTF-8 encoded
    os.environ["PYTHONUNBUFFERED"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"

    if args.init:
        if config.USER_DIR.exists() and config.DB_PATH.exists():
            print(f"\n[CausalDebug] Root environment already exists at: {config.USER_DIR}")
            print(f"  • Database:    {config.DB_PATH} (Preserved, no changes made)")
            print(f"  • Credentials: {config.CONFIG_FILE} (Preserved, no changes made)")
            print(f"  • Event Log:   {config.EVENT_LOG} (Active)\n")
        else:
            config._bootstrap_root_storage()
            print(f"\n[CausalDebug] ✨ Initialized root environment at {config.USER_DIR}\n")
        return

    if args.info:
        store = GraphStore()
        try:
            nodes = store.get_all_nodes()
            edges = store.get_all_edges()
            sessions = store.get_sessions()
            print("\n======================================================================")
            print("[INFO] CausalDebug Knowledge Graph Status")
            print("======================================================================")
            print(f"Database Location: {config.DB_PATH}")
            print(f"Total Nodes:       {len(nodes)}")
            print(f"Total Edges:       {len(edges)}")
            print(f"Total Sessions:    {len(sessions)}")
            print("Available Tools:   get_causal_context, record_successful_fix,")
            print("                   get_session_memory, list_sessions, get_graph_summary,")
            print("                   record_error_event, rank_root_causes, search_graph_nodes")
            print("======================================================================\n")
        finally:
            store.close()
        return

    if args.inspector:
        print("Starting MCP Inspector in browser...")
        subprocess.run(["npx", "-y", "@modelcontextprotocol/inspector", sys.executable, str(Path(__file__).resolve())], shell=True)
        return

    # Print startup banner to stderr (stdout remains 100% clean for JSON-RPC per MCP protocol specification)
    sys.stderr.write(
        "\n"
        "======================================================================\n"
        "=== CausalDebug FastMCP Server is ONLINE ===\n"
        "======================================================================\n"
        f"Transport:   {args.transport.upper()}\n"
        f"Database:    {config.DB_PATH}\n"
        "Status:      Waiting for coding agent connection (Claude Code, Cursor, OpenCode)...\n"
        "Info:        Run 'causal-debug --info' to view graph statistics.\n"
        "Inspector:   Run 'causal-debug --inspector' to test in web browser.\n"
        "Press Ctrl+C to stop.\n"
        "======================================================================\n\n"
    )
    sys.stderr.flush()

    try:
        if args.transport == "sse":
            sys.stderr.write(f"Listening on SSE port {args.port}...\n")
            sys.stderr.flush()
            mcp.run(transport="sse", port=args.port)
        else:
            mcp.run(transport="stdio")
    except KeyboardInterrupt:
        sys.stderr.write("\nCausalDebug MCP Server stopped by user.\n")
        sys.stderr.flush()


if __name__ == "__main__":
    main()


