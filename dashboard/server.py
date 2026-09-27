"""
dashboard/server.py
===================
Standalone FastAPI Server for CausalDebug Web Dashboard.
Provides REST APIs for Knowledge Graph inspection, 5-factor scoring simulation,
benchmark analytics, and serves the custom HTML5/CSS/JavaScript frontend.
"""

from __future__ import annotations

import os
import sys
import json
import asyncio
import sqlite3
import pandas as pd
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any, List

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Repository Root Setup
repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from causaldebug.graph.store import GraphStore
from causaldebug.scoring import rank as rank_module
from causaldebug import config

app = FastAPI(
    title="CausalDebug Web Dashboard",
    description="Interactive Web Dashboard for Causal Knowledge Graph & Multi-Factor Debugging Engine",
    version="1.0.0",
)

# Enable CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"


def get_db_path() -> Path:
    if config.DB_PATH.exists():
        return config.DB_PATH
    candidates = [
        repo_root / "data" / "causaldebug.db",
        repo_root / "data" / "real_causaldebug_bench.db",
    ]
    for p in candidates:
        if p.exists():
            return p
    return config.DB_PATH


def get_results_csv_path() -> Path:
    candidates = [
        repo_root / "experiments" / "results" / "results.csv",
        repo_root / "experiments" / "results" / "results_3x.csv",
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health_check():
    db_path = get_db_path()
    return {
        "status": "healthy",
        "database": str(db_path.name),
        "db_exists": db_path.exists(),
    }


@app.get("/api/version")
def get_graph_version():
    """Returns lightweight version and count metrics for client polling and cache invalidation."""
    db_path = get_db_path()
    if not db_path.exists():
        return {
            "db": "none",
            "db_mtime": 0,
            "node_count": 0,
            "edge_count": 0,
            "session_count": 0,
        }

    mtime = db_path.stat().st_mtime
    store = GraphStore(db_path)
    try:
        nodes = store.get_all_nodes()
        edges = store.get_all_edges()
        sessions = store.get_sessions()
        return {
            "db": str(db_path.name),
            "db_mtime": mtime,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "session_count": len(sessions),
        }
    finally:
        store.close()


@app.get("/api/stream")
async def live_graph_stream():
    """Server-Sent Events (SSE) stream for real-time live graph auto-refresh."""
    async def event_generator():
        db_path = get_db_path()
        event_file = repo_root / "data" / "events.jsonl"
        last_db_mtime = db_path.stat().st_mtime if db_path.exists() else 0
        last_event_size = event_file.stat().st_size if event_file.exists() else 0

        yield f"data: {json.dumps({'type': 'connected', 'db': str(db_path.name)})}\n\n"

        while True:
            try:
                await asyncio.sleep(1.0)
            except asyncio.CancelledError:
                break

            db_changed = False
            events_changed = False

            if db_path.exists():
                curr_mtime = db_path.stat().st_mtime
                if curr_mtime > last_db_mtime:
                    last_db_mtime = curr_mtime
                    db_changed = True

            if event_file.exists():
                curr_size = event_file.stat().st_size
                if curr_size != last_event_size:
                    last_event_size = curr_size
                    events_changed = True

            if db_changed or events_changed:
                payload = {
                    "type": "graph_update",
                    "db_changed": db_changed,
                    "events_changed": events_changed,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
                yield f"data: {json.dumps(payload)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@app.get("/api/sessions")
def get_sessions():
    """Returns all recorded sessions with aggregate metrics."""
    db_path = get_db_path()
    if not db_path.exists():
        return {"sessions": []}

    store = GraphStore(db_path)
    try:
        sessions = store.get_sessions()
        return {"sessions": sessions, "total_sessions": len(sessions)}
    finally:
        store.close()


@app.get("/api/sessions/{session_id}")
def get_session_memory_endpoint(session_id: str):
    """Returns the full memory graph created specifically in this session."""
    db_path = get_db_path()
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Database not found")

    store = GraphStore(db_path)
    try:
        return store.get_session_memory(session_id)
    finally:
        store.close()


@app.get("/api/graph")
def get_graph(session_id: Optional[str] = Query(None)):
    """
    Returns nodes and edges directly from SQLite database.
    If session_id is provided, returns ONLY the memory created in that session.
    If omitted or 'all'/'universal', returns the complete Universal Knowledge Graph.
    """
    db_path = get_db_path()
    if not db_path.exists():
        return {"nodes": [], "edges": [], "types": [], "relations": [], "scope": "universal"}

    is_session = bool(session_id and session_id.lower() not in ("all", "universal"))
    target_session = session_id if is_session else None

    store = GraphStore(db_path)
    try:
        raw_nodes = store.get_all_nodes(session_id=target_session)
        raw_edges = store.get_all_edges(session_id=target_session)
    finally:
        store.close()

    formatted_nodes = []
    types_set = set()
    node_id_set = set()

    for n in raw_nodes:
        nid = n.get("id")
        if not nid:
            continue
        node_id_set.add(nid)
        ntype = n.get("type", "Unknown")
        types_set.add(ntype)
        data = n.get("data", {})

        # Clean binary fields
        safe_data = {
            k: v for k, v in data.items()
            if not isinstance(v, (bytes, bytearray))
        }

        label = safe_data.get("label") or safe_data.get("signature") or safe_data.get("path") or nid
        formatted_nodes.append({
            "id": nid,
            "type": ntype,
            "session_id": n.get("session_id") or safe_data.get("session_id", "default"),
            "label": str(label)[:40],
            "full_label": str(label),
            "data": safe_data,
        })

    formatted_edges = []
    relations_set = set()

    for idx, e in enumerate(raw_edges):
        src = e.get("src_id") or e.get("source_id")
        dst = e.get("dst_id") or e.get("target_id")
        rel = e.get("relation", "LINKED")
        if not src or not dst:
            continue
        if src in node_id_set and dst in node_id_set:
            relations_set.add(rel)
            formatted_edges.append({
                "id": f"e_{idx}_{src}_{dst}",
                "source": src,
                "target": dst,
                "relation": rel,
                "session_id": e.get("session_id", "default"),
                "frequency": int(e.get("frequency", 1)),
                "weight": float(e.get("weight", 1.0)),
            })

    return {
        "nodes": formatted_nodes,
        "edges": formatted_edges,
        "types": sorted(list(types_set)),
        "relations": sorted(list(relations_set)),
        "total_nodes": len(formatted_nodes),
        "total_edges": len(formatted_edges),
        "database": db_path.name,
        "scope": "session" if is_session else "universal",
        "active_session": session_id if is_session else "universal",
    }


@app.get("/api/node/{node_id}")
def get_node_detail(node_id: str):
    """Returns detailed information for a single node including its connected edges."""
    db_path = get_db_path()
    store = GraphStore(db_path)
    try:
        nodes = store.get_all_nodes()
        edges = store.get_all_edges()
    finally:
        store.close()

    target = next((n for n in nodes if n.get("id") == node_id), None)
    if not target:
        raise HTTPException(status_code=404, detail=f"Node {node_id} not found")

    data = target.get("data", {})
    safe_data = {
        k: v for k, v in data.items()
        if not isinstance(v, (bytes, bytearray))
    }

    connected_edges = []
    for e in edges:
        src = e.get("src_id") or e.get("source_id")
        dst = e.get("dst_id") or e.get("target_id")
        if src == node_id or dst == node_id:
            connected_edges.append({
                "source": src,
                "target": dst,
                "relation": e.get("relation", "LINKED"),
                "direction": "outgoing" if src == node_id else "incoming",
            })

    return {
        "id": node_id,
        "type": target.get("type"),
        "data": safe_data,
        "connected_edges": connected_edges,
        "has_embedding": bool(data.get("embedding") is not None),
    }


class RankRequest(BaseModel):
    query: str
    weights: Optional[Dict[str, float]] = None
    top_k: int = 5


@app.post("/api/rank")
def run_scoring_simulator(req: RankRequest):
    """Runs 5-factor hybrid ranking with custom weights and returns candidates."""
    db_path = get_db_path()
    if not db_path.exists():
        return {"full_rankings": [], "structural_rankings": []}

    weights = req.weights or {"sim": 0.35, "rec": 0.20, "freq": 0.15, "hist": 0.15, "cooc": 0.15, "struct": 0.15}

    store = GraphStore(db_path)
    try:
        res_full = rank_module.rank(
            query_text=req.query,
            error_sig="default",
            store=store,
            weights=weights,
            top_k=req.top_k,
            ablation_mode="full",
        )
        res_struct = rank_module.rank(
            query_text=req.query,
            error_sig="default",
            store=store,
            weights=weights,
            top_k=req.top_k,
            ablation_mode="structural_only",
        )
    finally:
        store.close()

    def format_rankings(results):
        out = []
        for r in results:
            out.append({
                "rc_id": r.rc_id,
                "label": r.label,
                "final_score": round(r.final_score, 4),
                "struct": round(r.score_struct, 4),
                "recency": round(r.score_recency, 4),
                "cooccur": round(r.score_cooccur, 4),
                "sim": round(r.score_sim, 4),
                "hist": round(r.score_hist, 4),
            })
        return out

    return {
        "full_rankings": format_rankings(res_full),
        "structural_rankings": format_rankings(res_struct),
        "weights": weights,
    }


@app.get("/api/analytics")
def get_analytics():
    """Computes real-time benchmark evaluation KPI statistics from results.csv."""
    csv_path = get_results_csv_path()
    if not csv_path.exists():
        return {"kpis": {}, "tasks": [], "raw_data": []}

    try:
        df = pd.read_csv(csv_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read CSV: {e}")

    if df.empty:
        return {"kpis": {}, "tasks": [], "raw_data": []}

    valid_df = df[df["total_tokens"] > 0] if "total_tokens" in df.columns else df
    b_df = valid_df[valid_df["condition"] == "baseline"]
    c_df = valid_df[valid_df["condition"] == "causaldebug"]

    b_tok = float(b_df["total_tokens"].mean()) if not b_df.empty else 1.0
    c_tok = float(c_df["total_tokens"].mean()) if not c_df.empty else 1.0
    tok_saving = ((b_tok - c_tok) / b_tok) * 100.0 if b_tok else 0.0

    b_time = float(b_df["wall_clock_sec"].mean()) if not b_df.empty else 1.0
    c_time = float(c_df["wall_clock_sec"].mean()) if not c_df.empty else 1.0
    time_saving = ((b_time - c_time) / b_time) * 100.0 if b_time else 0.0

    c_pass = float(c_df["resolved"].mean() * 100.0) if not c_df.empty else 100.0
    total_cost = float(valid_df["api_cost_usd"].sum()) if "api_cost_usd" in valid_df.columns else 0.0

    # Grouped token and time comparison by instance_id
    grouped_tasks = []
    if "instance_id" in valid_df.columns and "condition" in valid_df.columns:
        piv_tok = valid_df.pivot_table(index="instance_id", columns="condition", values="total_tokens", aggfunc="mean").reset_index()
        piv_time = valid_df.pivot_table(index="instance_id", columns="condition", values="wall_clock_sec", aggfunc="mean").reset_index()

        for idx, row in piv_tok.iterrows():
            inst = row["instance_id"]
            b_val = row.get("baseline", 0)
            c_val = row.get("causaldebug", 0)
            t_row = piv_time[piv_time["instance_id"] == inst]
            b_t = float(t_row.get("baseline", 0).values[0]) if not t_row.empty and "baseline" in t_row else 0.0
            c_t = float(t_row.get("causaldebug", 0).values[0]) if not t_row.empty and "causaldebug" in t_row else 0.0

            grouped_tasks.append({
                "instance_id": inst,
                "baseline_tokens": int(b_val) if pd.notnull(b_val) else 0,
                "causal_tokens": int(c_val) if pd.notnull(c_val) else 0,
                "baseline_time": round(b_t, 2) if pd.notnull(b_t) else 0.0,
                "causal_time": round(c_t, 2) if pd.notnull(c_t) else 0.0,
            })

    return {
        "kpis": {
            "token_saving_pct": round(tok_saving, 2),
            "time_saving_pct": round(time_saving, 2),
            "pass_rate_pct": round(c_pass, 1),
            "total_cost_usd": round(total_cost, 4),
        },
        "tasks": grouped_tasks,
        "raw_data": df.head(100).fillna("").to_dict(orient="records"),
    }


@app.get("/api/events")
def get_events(limit: int = 100, session_id: Optional[str] = Query(None)):
    """Returns the latest events from events.jsonl, optionally filtered by session_id."""
    event_file = repo_root / "data" / "events.jsonl"
    if not event_file.exists():
        return {"events": []}

    events = []
    try:
        lines = event_file.read_text(encoding="utf-8").splitlines()
        for line in reversed(lines):
            if line.strip():
                try:
                    ev = json.loads(line)
                    if session_id and session_id.lower() not in ("all", "universal"):
                        if ev.get("session_id") != session_id:
                            continue
                    events.append(ev)
                    if len(events) >= limit:
                        break
                except Exception:
                    pass
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read events: {e}")

    return {"events": events, "filter_session": session_id}


# ---------------------------------------------------------------------------
# Serve Static Frontend Files
# ---------------------------------------------------------------------------

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse(
            status_code=404,
            content={"error": "Frontend index.html not found. Please ensure dashboard/static/ is built."}
        )
    return FileResponse(str(index_file))


def main():
    import uvicorn
    import argparse

    for _stream in (sys.stdout, sys.stderr):
        _reconfig = getattr(_stream, "reconfigure", None)
        if callable(_reconfig):
            try:
                _reconfig(encoding="utf-8", errors="replace")
            except Exception:
                pass

    parser = argparse.ArgumentParser(description="Run CausalDebug Standalone Web Dashboard")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Server host IP")
    parser.add_argument("--port", type=int, default=8080, help="Server port (default: 8080)")
    parser.add_argument("--reload", action="store_true", help="Enable hot reload")
    args = parser.parse_args()

    print("=" * 70)
    print(f"[SERVER] CausalDebug Standalone Web Dashboard Server")
    print(f"   URL: http://{args.host}:{args.port}")
    print("=" * 70)
    uvicorn.run("dashboard.server:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
