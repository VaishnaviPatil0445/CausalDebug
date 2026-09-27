"""
tests/test_web_dashboard.py
===========================
Automated test suite for the CausalDebug Standalone Web Dashboard API (FastAPI backend).
Tests all REST endpoints, serialization of SQLite GraphStore entities, scoring simulation,
and static HTML serving.
"""

import pytest
from starlette.testclient import TestClient

from dashboard.server import app


@pytest.fixture
def client():
    return TestClient(app)


def test_health_check(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert "database" in data


def test_get_version(client):
    res = client.get("/api/version")
    assert res.status_code == 200
    data = res.json()
    assert "db" in data
    assert "node_count" in data
    assert "edge_count" in data
    assert "session_count" in data


def test_get_graph(client):
    res = client.get("/api/graph")
    assert res.status_code == 200
    data = res.json()
    assert "nodes" in data
    assert "edges" in data
    assert "types" in data
    assert "relations" in data
    assert isinstance(data["nodes"], list)
    assert isinstance(data["edges"], list)

    if len(data["nodes"]) > 0:
        first_node = data["nodes"][0]
        assert "id" in first_node
        assert "type" in first_node
        assert "label" in first_node


def test_get_node_detail(client):
    graph_res = client.get("/api/graph")
    nodes = graph_res.json()["nodes"]
    if not nodes:
        pytest.skip("No nodes in database to test detail endpoint")

    target_id = nodes[0]["id"]
    res = client.get(f"/api/node/{target_id}")
    assert res.status_code == 200
    node_data = res.json()
    assert node_data["id"] == target_id
    assert "data" in node_data
    assert "connected_edges" in node_data


def test_scoring_simulator_rank(client):
    payload = {
        "query": "ValueError: Invalid timeout value in network requests",
        "weights": {"sim": 0.35, "rec": 0.20, "freq": 0.15, "hist": 0.15, "cooc": 0.15, "struct": 0.15},
        "top_k": 3
    }
    res = client.post("/api/rank", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "full_rankings" in data
    assert "structural_rankings" in data
    assert isinstance(data["full_rankings"], list)


def test_get_analytics(client):
    res = client.get("/api/analytics")
    assert res.status_code == 200
    data = res.json()
    assert "kpis" in data
    assert "tasks" in data


def test_get_events(client):
    res = client.get("/api/events?limit=10")
    assert res.status_code == 200
    data = res.json()
    assert "events" in data
    assert isinstance(data["events"], list)


def test_serve_index_html(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "CausalDebug" in res.text
    assert "Knowledge Graph" in res.text
