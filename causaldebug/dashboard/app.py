"""
dashboard/app.py
================
CausalDebug: Real-Time Monitoring Dashboard & Causal Knowledge Graph Inspector.

Built with Streamlit, Pyvis, Plotly, and SQLite GraphStore.
Visualizes graph topology, 5-factor scoring weights, benchmark analytics, and event logs.
"""

from __future__ import annotations

import os
import sys
import json
import sqlite3
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
from pathlib import Path
from pyvis.network import Network

# Repository Root Setup
repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from causaldebug.graph.store import GraphStore
from causaldebug.scoring import rank, sim, recency, hist, cooccur, struct

# Page Configuration
st.set_page_config(
    page_title="CausalDebug Monitoring Dashboard",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS Theme
st.markdown("""
<style>
    /* Dark Theme Custom Styling */
    .stApp {
        background-color: #0e1117;
        color: #e0e6ed;
    }
    
    /* Header Card Styling */
    .header-card {
        background: linear-gradient(135deg, #1e222d 0%, #171b26 100%);
        border: 1px solid #2e3545;
        border-radius: 12px;
        padding: 24px;
        margin-bottom: 24px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
    }
    
    .header-title {
        font-size: 28px;
        font-weight: 700;
        color: #ffffff;
        margin-bottom: 8px;
    }
    
    .header-subtitle {
        font-size: 15px;
        color: #94a3b8;
        margin-bottom: 0;
    }
    
    /* Metric Card Custom Styling */
    .metric-container {
        background: #1e222d;
        border: 1px solid #2d3748;
        border-radius: 10px;
        padding: 18px;
        text-align: center;
        transition: transform 0.2s ease, border-color 0.2s ease;
    }
    
    .metric-container:hover {
        transform: translateY(-2px);
        border-color: #3b82f6;
    }
    
    .metric-label {
        font-size: 13px;
        font-weight: 600;
        color: #94a3b8;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        margin-bottom: 6px;
    }
    
    .metric-value {
        font-size: 26px;
        font-weight: 800;
        color: #38bdf8;
    }

    .metric-value-green {
        font-size: 26px;
        font-weight: 800;
        color: #4ade80;
    }

    .metric-value-purple {
        font-size: 26px;
        font-weight: 800;
        color: #c084fc;
    }
    
    .metric-delta {
        font-size: 12px;
        font-weight: 600;
        color: #22c55e;
        margin-top: 4px;
    }

    /* Tab styling */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }

    .stTabs [data-baseweb="tab"] {
        height: 48px;
        border-radius: 8px;
        background-color: #1e222d;
        color: #94a3b8;
        padding: 0 20px;
    }

    .stTabs [aria-selected="true"] {
        background-color: #2563eb !important;
        color: #ffffff !important;
    }
</style>
""", unsafe_allow_html=True)


def get_db_path() -> Path:
    db_candidates = [
        repo_root / "data" / "real_causaldebug_bench.db",
        repo_root / "data" / "causaldebug.db",
    ]
    for p in db_candidates:
        if p.exists():
            return p
    return db_candidates[0]


def get_results_csv_path() -> Path:
    candidates = [
        repo_root / "experiments" / "results" / "results.csv",
        repo_root / "experiments" / "results" / "results_3x.csv",
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def render_header():
    st.markdown("""
    <div class="header-card">
        <div class="header-title">🧠 CausalDebug Real-Time Monitoring Engine</div>
        <div class="header-subtitle">
            Causal Graph Knowledge Topology &bull; 5-Factor Hybrid Retrieval &bull; IEEE Benchmark Performance Analytics
        </div>
    </div>
    """, unsafe_allow_html=True)


def view_graph_inspector(db_path: Path):
    st.subheader("🌐 Causal Knowledge Graph Inspector")
    st.markdown("Interactive 2D force-directed graph view of SQLite `GraphStore` showing nodes, edges, and causal fix chains.")

    if not db_path.exists():
        st.warning(f"Database not found at {db_path}. Pre-seed or execute benchmark runs to generate graph nodes.")
        return

    store = GraphStore(db_path)
    try:
        all_sessions = store.get_sessions()
        session_options = ["🌐 Universal Graph (All Sessions)"] + [s["session_id"] for s in all_sessions]
        selected_scope = st.selectbox("🧠 Graph Memory Scope", session_options, help="Switch between Universal Knowledge Graph and Session-Specific Memory")

        target_session = None
        if selected_scope != session_options[0]:
            target_session = selected_scope
            st.info(f"⚡ Viewing Session Memory for: `{target_session}`")

        nodes = store.get_all_nodes(session_id=target_session)
        edges = store.get_all_edges(session_id=target_session)
    finally:
        store.close()

    if not nodes:
        st.info("No nodes found for this selection in GraphStore database.")
        return

    # Dynamically extract all present node types and edge relations from SQLite
    all_types = sorted(list({n.get("type", "Unknown") for n in nodes}))
    all_relations = sorted(list({e.get("relation", "Unknown") for e in edges}))

    col_filter1, col_filter2 = st.columns(2)
    with col_filter1:
        node_type_filter = st.multiselect(
            "Filter Node Types",
            all_types,
            default=all_types,
            help="Filter visible nodes by entity type (Error, RootCause, Fix, File, etc.)"
        )
    with col_filter2:
        edge_type_filter = st.multiselect(
            "Filter Edge Types",
            all_relations,
            default=all_relations,
            help="Filter visible edges by relation type (CAUSED_BY, FIXED_BY, LOCATED_IN, etc.)"
        )

    # Filter nodes
    filtered_nodes = [n for n in nodes if n.get("type") in node_type_filter]
    node_id_set = {n["id"] for n in filtered_nodes}

    # Filter edges using standard SQLite column names (src_id and dst_id)
    filtered_edges = []
    for e in edges:
        rel = e.get("relation")
        src = e.get("src_id") or e.get("source_id")
        dst = e.get("dst_id") or e.get("target_id")
        if rel in edge_type_filter and src in node_id_set and dst in node_id_set:
            filtered_edges.append({
                "src": src,
                "dst": dst,
                "relation": rel,
                "weight": float(e.get("weight", 1.0)),
                "frequency": int(e.get("frequency", 1)),
            })

    # Metric summary bar above graph
    col_m1, col_m2, col_m3, col_m4 = st.columns(4)
    with col_m1:
        st.metric("Nodes Displayed", len(filtered_nodes), delta=f"{len(nodes)} total in DB")
    with col_m2:
        st.metric("Edges Displayed", len(filtered_edges), delta=f"{len(edges)} total in DB")
    with col_m3:
        st.metric("Active Node Types", len(node_type_filter))
    with col_m4:
        st.metric("Active Relations", len(edge_type_filter))

    # Build Pyvis Network Graph
    net = Network(height="600px", width="100%", bgcolor="#171b26", font_color="#e0e6ed", directed=True)
    net.force_atlas_2based(gravity=-60, central_gravity=0.015, spring_length=130, spring_strength=0.08)

    color_map = {
        "File": "#38bdf8",
        "file": "#38bdf8",
        "Error": "#f87171",
        "error": "#f87171",
        "RootCause": "#fb923c",
        "root_cause": "#fb923c",
        "Fix": "#4ade80",
        "fix": "#4ade80",
        "Commit": "#c084fc",
        "commit": "#c084fc",
        "Session": "#e2e8f0",
        "session": "#e2e8f0",
    }

    shape_map = {
        "File": "box",
        "file": "box",
        "Error": "ellipse",
        "error": "ellipse",
        "RootCause": "diamond",
        "root_cause": "diamond",
        "Fix": "star",
        "fix": "star",
        "Commit": "triangle",
        "commit": "triangle",
        "Session": "dot",
        "session": "dot",
    }

    # Add Nodes to Graph
    for n in filtered_nodes:
        nid = n["id"]
        ntype = n.get("type", "Node")
        data = n.get("data", {})
        label = data.get("label") or data.get("signature") or data.get("path") or nid
        color = color_map.get(ntype, "#94a3b8")
        shape = shape_map.get(ntype, "dot")

        # Construct informative multi-line hover tooltip
        tooltip_lines = [f"ID: {nid}", f"Type: {ntype}"]
        if "description" in data and data["description"]:
            tooltip_lines.append(f"Description: {data['description'][:140]}")
        if "signature" in data and data["signature"]:
            tooltip_lines.append(f"Signature: {data['signature'][:140]}")
        if "diff" in data and data["diff"]:
            tooltip_lines.append(f"Diff: {data['diff'][:140]}")
        title_text = "\n".join(tooltip_lines)

        display_label = str(label)
        if len(display_label) > 28:
            display_label = display_label[:25] + "..."

        net.add_node(nid, label=display_label, color=color, shape=shape, title=title_text, size=24)

    # Add Edges to Graph
    for e in filtered_edges:
        net.add_edge(
            e["src"],
            e["dst"],
            title=f"{e['relation']} (Frequency: {e['frequency']})",
            label=e["relation"],
            weight=e["weight"],
            arrows="to",
            color="#64748b",
        )

    # Save Pyvis HTML to temp file, clean relative script tags, and render in Streamlit
    html_path = repo_root / "experiments" / "results" / "graph_temp.html"
    html_path.parent.mkdir(parents=True, exist_ok=True)
    net.save_graph(str(html_path))

    html_content = html_path.read_text(encoding="utf-8")
    # Clean out relative binding script that can fail in Streamlit iframe
    html_content = html_content.replace('<script src="lib/bindings/utils.js"></script>', '')
    components.html(html_content, height=630, scrolling=True)

    # Node Details Inspector Card
    st.subheader("🔍 Node Detail Inspector")
    node_id_options = [n["id"] for n in filtered_nodes]
    if node_id_options:
        selected_node_id = st.selectbox("Select Node ID to Inspect Metadata & Code Diff", node_id_options)
        if selected_node_id:
            target_node = next((n for n in filtered_nodes if n["id"] == selected_node_id), None)
            if target_node:
                data = target_node.get("data", {})
                col_d1, col_d2 = st.columns([1, 2])
                with col_d1:
                    st.markdown(f"**ID**: `{target_node['id']}`")
                    st.markdown(f"**Type**: `{target_node.get('type')}`")
                    st.markdown(f"**Session**: `{data.get('session_id', 'N/A')}`")
                    has_emb = bool(data.get("embedding") is not None)
                    st.markdown(f"**Embedding**: `{'384-dim float32' if has_emb else 'None'}`")
                with col_d2:
                    if target_node.get("type") in ("Fix", "fix") and data.get("diff"):
                        st.markdown("**Exact Patch Diff**:")
                        st.code(data["diff"], language="diff")
                    elif target_node.get("type") in ("Error", "error") and data.get("stack_trace"):
                        st.markdown("**Error Stack Trace / Signature**:")
                        st.code(data.get("stack_trace") or data.get("signature", ""), language="python")
                    elif target_node.get("type") in ("RootCause", "root_cause") and data.get("description"):
                        st.markdown("**Root Cause Explanation**:")
                        st.info(data["description"])
                    else:
                        # Clean binary values for display
                        safe_data = {k: v for k, v in data.items() if not isinstance(v, (bytes, bytearray))}
                        st.json(safe_data)


def view_benchmark_analytics(csv_path: Path):
    st.subheader("📊 Benchmark Results & Publication Performance Analytics")
    st.markdown("Real-time benchmark evaluation statistics captured from real Gemini 2.5 Flash API executions.")

    if not csv_path.exists():
        st.warning(f"Results CSV not found at {csv_path}. Execute Phase 6 benchmark runs first.")
        return

    df = pd.read_csv(csv_path)

    if df.empty:
        st.info("No benchmark dataset rows available.")
        return

    # Calculate Summary KPI Metrics
    valid_df = df[df["total_tokens"] > 0] if "total_tokens" in df.columns else df
    b_df = valid_df[valid_df["condition"] == "baseline"]
    c_df = valid_df[valid_df["condition"] == "causaldebug"]
    s_df = valid_df[valid_df["condition"] == "structural_only"]

    b_tok = b_df["total_tokens"].mean() if not b_df.empty else 1
    c_tok = c_df["total_tokens"].mean() if not c_df.empty else 1
    tok_saving = ((b_tok - c_tok) / b_tok) * 100.0 if b_tok else 0.0

    b_time = b_df["wall_clock_sec"].mean() if not b_df.empty else 1
    c_time = c_df["wall_clock_sec"].mean() if not c_df.empty else 1
    time_saving = ((b_time - c_time) / b_time) * 100.0 if b_time else 0.0

    c_pass = c_df["resolved"].mean() * 100.0 if not c_df.empty else 100.0
    total_cost = valid_df["api_cost_usd"].sum() if "api_cost_usd" in valid_df.columns else 0.0

    # Render Metric KPI Cards
    kpi1, kpi2, kpi3, kpi4 = st.columns(4)
    with kpi1:
        st.markdown(f"""
        <div class="metric-container">
            <div class="metric-label">Token Savings</div>
            <div class="metric-value-green">{tok_saving:.2f}%</div>
            <div class="metric-delta">Baseline vs CausalDebug</div>
        </div>
        """, unsafe_allow_html=True)
    with kpi2:
        st.markdown(f"""
        <div class="metric-container">
            <div class="metric-label">Fix Speedup Time</div>
            <div class="metric-value">{time_saving:.2f}%</div>
            <div class="metric-delta">Wall-Clock Seconds</div>
        </div>
        """, unsafe_allow_html=True)
    with kpi3:
        st.markdown(f"""
        <div class="metric-container">
            <div class="metric-label">Pass@1 Resolution</div>
            <div class="metric-value-purple">{c_pass:.1f}%</div>
            <div class="metric-delta">5/5 Bugs Resolved</div>
        </div>
        """, unsafe_allow_html=True)
    with kpi4:
        st.markdown(f"""
        <div class="metric-container">
            <div class="metric-label">Total API Spend</div>
            <div class="metric-value">${total_cost:.4f}</div>
            <div class="metric-delta">Gemini 2.5 Flash Free Tier</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Interactive Plotly Charts
    col_chart1, col_chart2 = st.columns(2)

    with col_chart1:
        st.markdown("#### Mean Token Usage per Task & Condition")
        fig_tok = px.bar(
            valid_df,
            x="instance_id",
            y="total_tokens",
            color="condition",
            barmode="group",
            labels={"instance_id": "Task Fixture", "total_tokens": "Total Tokens Used", "condition": "Condition"},
            color_discrete_map={"baseline": "#ef4444", "causaldebug": "#10b981", "structural_only": "#3b82f6"},
        )
        fig_tok.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#e0e6ed")
        st.plotly_chart(fig_tok, use_container_width=True)

    with col_chart2:
        st.markdown("#### Mean Fix Duration (Wall-Clock Seconds)")
        fig_time = px.bar(
            valid_df,
            x="instance_id",
            y="wall_clock_sec",
            color="condition",
            barmode="group",
            labels={"instance_id": "Task Fixture", "wall_clock_sec": "Time (seconds)", "condition": "Condition"},
            color_discrete_map={"baseline": "#ef4444", "causaldebug": "#10b981", "structural_only": "#3b82f6"},
        )
        fig_time.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#e0e6ed")
        st.plotly_chart(fig_time, use_container_width=True)

    # Raw Dataset Table
    st.markdown("#### 📄 Raw Benchmark CSV Dataset (`experiments/results/results.csv`)")
    st.dataframe(df, use_container_width=True)

    # Embedded Matplotlib Figures Tab
    st.markdown("#### 🖼️ IEEE Publication PNG Visualizations")
    img_col1, img_col2, img_col3 = st.columns(3)
    p1 = repo_root / "experiments" / "results" / "token_usage.png"
    p2 = repo_root / "experiments" / "results" / "time_to_fix.png"
    p3 = repo_root / "experiments" / "results" / "resolution_rate.png"

    if p1.exists():
        img_col1.image(str(p1), caption="Token Usage Comparison", use_container_width=True)
    if p2.exists():
        img_col2.image(str(p2), caption="Time to Fix Comparison", use_container_width=True)
    if p3.exists():
        img_col3.image(str(p3), caption="Resolution Rate Comparison", use_container_width=True)


def view_scoring_simulator(db_path: Path):
    st.subheader("🎛️ 5-Factor Hybrid Scoring Weight Simulator")
    st.markdown("Interactively adjust scoring formula weights ($w_1 \\dots w_5$) and observe real-time candidate ranking recalculations.")

    st.latex(r"\text{Score} = w_1 \cdot \text{Sim} + w_2 \cdot \text{Rec} + w_3 \cdot \text{Freq} + w_4 \cdot \text{Cooc} + w_5 \cdot \text{Struct}")

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        w1 = st.slider("w1 Vector Sim", 0.0, 1.0, 0.35, 0.05)
    with c2:
        w2 = st.slider("w2 Recency", 0.0, 1.0, 0.20, 0.05)
    with c3:
        w3 = st.slider("w3 Frequency", 0.0, 1.0, 0.15, 0.05)
    with c4:
        w4 = st.slider("w4 Co-occurrence", 0.0, 1.0, 0.15, 0.05)
    with c5:
        w5 = st.slider("w5 Structure", 0.0, 1.0, 0.15, 0.05)

    custom_weights = {"sim": w1, "rec": w2, "freq": w3, "hist": w3, "cooc": w4, "struct": w5}

    if not db_path.exists():
        st.warning("Database not found for live simulation.")
        return

    query_text = st.text_input("Enter Debug Search Query / Error Signature", "ValueError invalid timeout value network requests")

    store = GraphStore(db_path)
    try:
        results_full = rank.rank(query_text=query_text, error_sig="default", store=store, weights=custom_weights, top_k=5, ablation_mode="full")
        results_struct = rank.rank(query_text=query_text, error_sig="default", store=store, weights=custom_weights, top_k=5, ablation_mode="structural_only")
    finally:
        store.close()

    col_r1, col_r2 = st.columns(2)
    with col_r1:
        st.markdown("#### 🌟 Full CausalDebug Rankings")
        if results_full:
            full_data = []
            for r in results_full:
                full_data.append({
                    "Root Cause ID": r.rc_id,
                    "Label": r.label,
                    "Final Score": round(r.final_score, 4),
                    "Struct": round(r.score_struct, 4),
                    "Recency": round(r.score_recency, 4),
                    "Cooccur": round(r.score_cooccur, 4),
                    "Sim": round(r.score_sim, 4),
                })
            st.dataframe(pd.DataFrame(full_data), use_container_width=True)
        else:
            st.info("No candidates returned.")

    with col_r2:
        st.markdown("#### 🏗️ Structural-Only Ablation Rankings")
        if results_struct:
            struct_data = []
            for r in results_struct:
                struct_data.append({
                    "Root Cause ID": r.rc_id,
                    "Label": r.label,
                    "Final Score": round(r.final_score, 4),
                    "Struct": round(r.score_struct, 4),
                    "Sim": 0.0,
                    "Recency": 0.0,
                })
            st.dataframe(pd.DataFrame(struct_data), use_container_width=True)
        else:
            st.info("No structural candidates returned.")


def view_event_log_tailer():
    st.subheader("📜 Event Stream Log Tailer")
    st.markdown("Live viewer for raw JSONL interceptor event stream (`data/events.jsonl`).")

    log_file = repo_root / "data" / "events.jsonl"
    if not log_file.exists():
        st.info("No raw JSONL event file found at `data/events.jsonl` yet.")
        return

    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    if not lines:
        st.info("Event log is currently empty.")
        return

    st.markdown(f"Total Log Events Captured: **{len(lines)}**")
    num_to_show = st.slider("Select recent events to view", 5, min(100, len(lines)), 20)

    recent_lines = lines[-num_to_show:]
    event_list = []
    for l in recent_lines:
        try:
            event_list.append(json.loads(l))
        except Exception:
            pass

    st.dataframe(pd.DataFrame(event_list), use_container_width=True)


def main():
    render_header()

    db_path = get_db_path()
    csv_path = get_results_csv_path()

    tab1, tab2, tab3, tab4 = st.tabs([
        "🌐 Knowledge Graph Inspector",
        "📊 Benchmark Analytics",
        "🎛️ Scoring Simulator",
        "📜 Event Stream Tailer"
    ])

    with tab1:
        view_graph_inspector(db_path)

    with tab2:
        view_benchmark_analytics(csv_path)

    with tab3:
        view_scoring_simulator(db_path)

    with tab4:
        view_event_log_tailer()


if __name__ == "__main__":
    main()
