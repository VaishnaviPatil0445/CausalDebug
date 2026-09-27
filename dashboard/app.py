"""
dashboard/app.py
================
Minimal Flask dashboard for exploring the CausalDebug causal graph.

Features (Phase 3+):
  - /             — session list
  - /graph        — interactive node/edge visualisation (D3.js)
  - /query        — submit an error text, get ranked root causes + fixes
  - /sessions/<id>— per-session event timeline

Run:
    python dashboard/app.py
"""

from __future__ import annotations
import json
import logging
from pathlib import Path

from flask import Flask, jsonify, request, render_template_string

from causaldebug import config
from causaldebug.graph.store import GraphStore
from causaldebug.scoring.rank import rank

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

app = Flask(__name__)


def _store() -> GraphStore:
    return GraphStore(config.DB_PATH)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

_INDEX_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>CausalDebug Dashboard</title>
  <style>
    body { font-family: monospace; background: #0d1117; color: #c9d1d9; padding: 2rem; }
    h1   { color: #58a6ff; }
    a    { color: #79c0ff; }
    pre  { background: #161b22; padding: 1rem; border-radius: 6px; }
  </style>
</head>
<body>
  <h1>🔬 CausalDebug</h1>
  <p>Causal knowledge graph for AI coding-agent failures.</p>
  <ul>
    <li><a href="/sessions">Sessions</a></li>
    <li><a href="/root_causes">Root Causes</a></li>
    <li><a href="/query_ui">Query Interface</a></li>
  </ul>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(_INDEX_HTML)


@app.route("/sessions")
def sessions():
    store = _store()
    rows = store._con.execute("SELECT * FROM sessions ORDER BY started_at DESC").fetchall()
    result = [dict(r) for r in rows]
    store.close()
    return jsonify(result)


@app.route("/root_causes")
def root_causes():
    store = _store()
    rows = store.get_all_root_causes()
    result = [{"rc_id": r["rc_id"], "label": r["label"],
               "session_id": r["session_id"]} for r in rows]
    store.close()
    return jsonify(result)


@app.route("/query", methods=["POST"])
def query():
    """POST {"error_text": "..."} → ranked root causes JSON"""
    data = request.get_json(force=True)
    error_text = data.get("error_text", "")
    error_sig  = error_text[:60]
    store = _store()
    results = rank(error_text, error_sig, store, top_k=config.TOP_K)
    store.close()
    return jsonify([
        {"rc_id": r.rc_id, "label": r.label, "score": r.final_score,
         "fixes": r.fixes}
        for r in results
    ])


@app.route("/query_ui")
def query_ui():
    return render_template_string("""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>CausalDebug — Query</title>
  <style>
    body { font-family: monospace; background: #0d1117; color: #c9d1d9; padding: 2rem; }
    textarea { width: 100%; height: 8rem; background: #161b22; color: #c9d1d9; border: 1px solid #30363d; }
    button { background: #238636; color: white; border: none; padding: .5rem 1.5rem; cursor: pointer; }
    pre { background: #161b22; padding: 1rem; border-radius: 6px; overflow-x: auto; }
  </style>
</head>
<body>
  <h1>🔍 Query Root Causes</h1>
  <textarea id="q" placeholder="Paste error text here…"></textarea><br><br>
  <button onclick="query()">Rank</button>
  <pre id="out"></pre>
  <script>
    async function query() {
      const r = await fetch('/query', {
        method: 'POST',
        body: JSON.stringify({error_text: document.getElementById('q').value})
      });
      document.getElementById('out').textContent = JSON.stringify(await r.json(), null, 2);
    }
  </script>
</body>
</html>
""")


if __name__ == "__main__":
    app.run(debug=True, port=5050)
