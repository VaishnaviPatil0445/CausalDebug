# 🚀 CausalDebug - MCP Inspector Setup & Demonstration Guide

This guide explains how to launch and manually test **CausalDebug** using the **Model Context Protocol (MCP) Inspector** (`npx @modelcontextprotocol/inspector`). 

---

## 🛠️ Quick Start: How to Launch MCP Inspector

### Option 1: One-Click Batch File (Recommended for Windows)
Double-click `launch_mcp_inspector.bat` in the project root directory, or run in PowerShell / CMD:
```powershell
.\launch_mcp_inspector.bat
```

### Option 2: Direct Command Line
Run the following command from PowerShell / CMD:
```powershell
npx -y @modelcontextprotocol/inspector "C:\Users\HP\Desktop\Mega Project\causaldebug\.venv\Scripts\python.exe" "C:\Users\HP\Desktop\Mega Project\causaldebug\causaldebug\mcp_server.py"
```

Once launched, open your browser at the local URL printed in the terminal (typically `http://localhost:5173`).

---

## 🛠️ Available MCP Tools for Live Demonstration

When connected in the MCP Inspector UI, you can invoke any of the following tools interactively:

| Tool Name | Parameters | Description |
| :--- | :--- | :--- |
| **`seed_demo_data`** | *None* | Seeds sample Root Causes, Errors, Files, Fixes, and Edges into SQLite DB for immediate live testing. |
| **`get_graph_summary`** | *None* | Displays live database location, total node count by type, and edge count by relation. |
| **`rank_root_causes`** | `query_text` (str)<br>`error_signature` (str, optional)<br>`top_k` (int, default=5) | Runs the 5-factor scoring engine (Cosine Similarity, Co-occurrence, Recency, Frequency, Centrality) and returns ranked candidates with score breakdowns & fixes. |
| **`search_graph_nodes`** | `node_type` ('All', 'RootCause', 'Error', 'File', 'Fix', 'Commit', 'Session') | Filters and searches stored graph nodes. |
| **`record_simulated_error`**| `session_id` (str)<br>`error_signature` (str)<br>`stack_trace` (str) | Simulates an incoming raw error event log entry and updates the causal graph store in real-time. |
| **`run_edge_case_tests`** | *None* | Executes Pytest edge case tests inside the MCP Inspector and displays formatted `WHAT IT IS DOING`, `WHAT IT DOES`, `HOW IT DOES` terminal logs. |

---

## 📡 Exposed Resources

You can also read system state resources directly in MCP Inspector:
- `causaldebug://config`: System configuration paths and scoring weight coefficients ($W_{struct}, W_{hist}, W_{rec}, W_{cooc}, W_{sim}$).
- `causaldebug://graph/stats`: Real-time JSON stats of node/edge breakdown.

---

## 📋 Suggested Step-by-Step Presentation Workflow for Panels

1. **Step 1: Inspect Graph State**
   - Execute `get_graph_summary`.
   - If empty, execute `seed_demo_data` to populate sample root causes and fixes.

2. **Step 2: Demonstrate Root Cause Ranking**
   - Execute `rank_root_causes` with query text: `"NoneType object has no attribute get"`.
   - Show the panel the detailed multi-factor breakdown scores ($S_{sim}$, $S_{cooc}$, $S_{rec}$, etc.) and the recommended historical fix (`fix_null_check`).

3. **Step 3: Simulate Real-Time Error Logging**
   - Execute `record_simulated_error` with `session_id="panel_demo"`, `error_signature="ZeroDivisionError: float division by zero"`.
   - Show how the system dynamically records error logs into the SQLite graph.

4. **Step 4: Run Automated Edge-Case Verification**
   - Execute `run_edge_case_tests`.
   - Show the panel the step-by-step terminal execution verifying vector boundary conditions, null inputs, and store safety.
