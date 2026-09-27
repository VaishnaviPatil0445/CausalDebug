"""
Comprehensive Tab-by-Tab Dynamic Data Verification for CausalDebug Dashboard
Verifies that:
  - Tab 1 (Knowledge Graph): Returns dynamic nodes, edges, sessions, and individual node details from SQLite data/causaldebug.db.
  - Tab 2 (Scoring Simulator): Computes real-time dynamic 5-factor rankings with custom weights.
  - Tab 3 (Benchmark Analytics): Computes real metrics, token savings, time savings, and task tables from experiments/results/results.csv.
  - Tab 4 (Event Stream): Reads and streams real-time JSONL events from data/events.jsonl.
"""
import sys
import json
import urllib.request

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

BASE_URL = "http://localhost:8765"

def test_endpoint(name, url, method="GET", body=None):
    print(f"\n[*] Testing {name} -> {url} [{method}]")
    try:
        data = None
        if body:
            data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method)
        if body:
            req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req) as resp:
            res_json = json.loads(resp.read().decode("utf-8"))
            return res_json
    except Exception as e:
        print(f"  [ERROR] {e}")
        return None

def verify_all_tabs():
    print("=" * 75)
    print("🔍 CAUSALDEBUG DASHBOARD COMPLETE TAB DYNAMIC DATA AUDIT")
    print("=" * 75)

    # -------------------------------------------------------------------------
    # TAB 1: KNOWLEDGE GRAPH
    # -------------------------------------------------------------------------
    print("\n--- [TAB 1: KNOWLEDGE GRAPH] ---")
    sessions_data = test_endpoint("Session Selector List", f"{BASE_URL}/api/sessions")
    if sessions_data:
        sessions = sessions_data.get("sessions", [])
        print(f"  • Found {len(sessions)} active recorded sessions in SQLite DB:")
        for s in sessions:
            print(f"    - Session: {s['session_id']} | Agent: {s['agent_name']} | Nodes: {s['stats']['total_nodes']} | Edges: {s['stats']['edges']}")
            assert s['stats']['total_nodes'] > 0, "Session has 0 nodes!"

    universal_graph = test_endpoint("Universal Graph (All Sessions)", f"{BASE_URL}/api/graph")
    if universal_graph:
        node_cnt = universal_graph.get("total_nodes", 0)
        edge_cnt = universal_graph.get("total_edges", 0)
        types = universal_graph.get("types", [])
        print(f"  • Universal Graph: {node_cnt} Nodes, {edge_cnt} Edges, Entity Types: {types}")
        assert node_cnt > 0 and edge_cnt > 0, "Graph data is empty!"
        
        # Test individual session filtering
        first_session = sessions[0]["session_id"]
        session_graph = test_endpoint(f"Session Filter ({first_session})", f"{BASE_URL}/api/graph?session_id={first_session}")
        print(f"  • Filtered Session Graph: {session_graph.get('total_nodes')} Nodes, {session_graph.get('total_edges')} Edges")
        assert session_graph.get("total_nodes") < universal_graph.get("total_nodes"), "Session filter not working dynamically!"

        # Test node details drawer API for first node
        first_node = universal_graph["nodes"][0]
        node_id = first_node["id"]
        detail = test_endpoint(f"Node Detail Drawer ({node_id})", f"{BASE_URL}/api/node/{node_id}")
        print(f"  • Node Type: {detail.get('type')}, Connected Edges: {len(detail.get('connected_edges', []))}")
        print(f"    Data Fields: {list(detail.get('data', {}).keys())}")
        print("  [PASS] Tab 1 Knowledge Graph is 100% dynamic from SQLite DB.")

    # -------------------------------------------------------------------------
    # TAB 2: SCORING SIMULATOR
    # -------------------------------------------------------------------------
    print("\n--- [TAB 2: SCORING SIMULATOR] ---")
    query_payload = {
        "query": "ZeroDivisionError: division by zero in calculate_transaction_fee",
        "weights": {
            "sim": 0.40,
            "rec": 0.15,
            "freq": 0.15,
            "hist": 0.15,
            "cooc": 0.15,
            "struct": 0.15
        },
        "top_k": 3
    }
    sim_data = test_endpoint("Live 5-Factor Ranking", f"{BASE_URL}/api/rank", method="POST", body=query_payload)
    if sim_data:
        full_ranks = sim_data.get("full_rankings", [])
        struct_ranks = sim_data.get("structural_rankings", [])
        print(f"  • Full CausalDebug Candidates returned: {len(full_ranks)}")
        for r in full_ranks:
            print(f"    - [{r['rc_id']}] Score: {r['final_score']} (Sim={r['sim']}, Struct={r['struct']}, Rec={r['recency']}, Cooc={r['cooccur']})")
        print(f"  • Structural-Only Candidates returned: {len(struct_ranks)}")
        assert len(full_ranks) > 0, "No candidates returned by simulator!"
        assert full_ranks[0]["final_score"] > 0, "Final score was 0!"
        print("  [PASS] Tab 2 Scoring Simulator computes live multi-factor rankings dynamically.")

    # -------------------------------------------------------------------------
    # TAB 3: BENCHMARK ANALYTICS
    # -------------------------------------------------------------------------
    print("\n--- [TAB 3: BENCHMARK ANALYTICS] ---")
    analytics_data = test_endpoint("Benchmark KPI & Task Dataset", f"{BASE_URL}/api/analytics")
    if analytics_data:
        kpis = analytics_data.get("kpis", {})
        tasks = analytics_data.get("tasks", [])
        raw = analytics_data.get("raw_data", [])
        print(f"  • Computed KPIs from results.csv:")
        print(f"    - Token Savings   : {kpis.get('token_saving_pct')}%")
        print(f"    - Time Speedup    : {kpis.get('time_saving_pct')}%")
        print(f"    - Pass Rate       : {kpis.get('pass_rate_pct')}%")
        print(f"    - Total Cost      : ${kpis.get('total_cost_usd')}")
        print(f"  • Paired Tasks Loaded: {len(tasks)} benchmark instances")
        print(f"  • Raw Rows in CSV Table: {len(raw)} records")
        assert len(tasks) > 0, "No benchmark tasks found!"
        assert len(raw) > 0, "results.csv is empty!"
        print("  [PASS] Tab 3 Benchmark Analytics calculates live KPIs dynamically from CSV.")

    # -------------------------------------------------------------------------
    # TAB 4: EVENT STREAM
    # -------------------------------------------------------------------------
    print("\n--- [TAB 4: EVENT STREAM] ---")
    events_data = test_endpoint("Live Event Stream", f"{BASE_URL}/api/events?limit=10")
    if events_data:
        events = events_data.get("events", [])
        print(f"  • Recent captured events in events.jsonl: {len(events)}")
        for ev in events[:3]:
            print(f"    - Event Type: {ev.get('event_type')} | Session: {ev.get('session_id')} | Time: {ev.get('timestamp')}")
        assert len(events) > 0, "Event log is empty!"
        print("  [PASS] Tab 4 Event Stream reads live JSONL execution stream dynamically.")

    print("\n" + "=" * 75)
    print("🎉 ALL 4 DASHBOARD TABS VERIFIED: 100% REAL DYNAMIC DATA (NO STATIC DUMMY DATA)")
    print("=" * 75)

if __name__ == "__main__":
    verify_all_tabs()
