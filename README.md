# CausalDebug

> **IEEE Research Project** — Automatically constructing a causal knowledge graph from AI coding-agent execution events and using graph-based retrieval to recommend root causes and fixes for new failures.

---

## Architecture

```
Aider (patched) ──emit──► interceptor.py ──JSONL──► graph/update.py ──► SQLite (graph/store.py)
                                                                              │
                                                              scoring/rank.py ◄─────────────────
                                                                              │
                                                              dashboard/app.py  experiments/
```

### Causal Chain

```text
File ──CAUSED──► Error ──ERROR_HAS_ROOT_CAUSE──► RootCause ──FIXED_BY──► Fix ──RESULTED_IN──► Commit ──FIX_TOUCHED──► File
```

### Edge Relations (7 Core Types for IEEE Methodology)

| Relation | Source → Target | Role |
|---|---|---|
| `CAUSED` | File → Error | Maps modified/read File nodes to the resulting Error exception. |
| `ERROR_HAS_ROOT_CAUSE` | Error → RootCause | Decouples raw Error tracebacks from normalized RootCause clusters. |
| `FIXED_BY` | Error / RootCause → Fix | Links an Error or RootCause to the successful Fix diff. |
| `FIX_TOUCHED` | Fix / Commit → File | Connects a Fix diff or Commit node to modified File paths. |
| `RESULTED_IN` | Fix → Commit | Links a successful Fix patch to its persistent Git commit hash. |
| `DEPENDS_ON` | File → File | AST-parsed module import dependencies between File nodes. |
| `CO_OCCURRED_WITH` | File → File / Error → Error | Co-occurrence relationships within session execution windows. |

### Module Boundaries

| Module | Role |
|---|---|
| `interceptor.py` | **Capture only** — emits EventRecords to JSONL |
| `graph/update.py` | **Graph update only** — reads events, writes nodes/edges |
| `graph/store.py` | SQLite persistence (stdlib `sqlite3`) |
| `graph/schema.py` | Node/edge dataclasses |
| `scoring/rank.py` | Weighted aggregation of 5 scorers |
| `injection.py` | Wires everything together for a live Aider session |

---

## Scoring Components

| Scorer | File | Signal |
|---|---|---|
| Structural | `scoring/struct.py` | Node degree centrality |
| Historical | `scoring/hist.py` | Log-normalised occurrence count |
| Recency | `scoring/recency.py` | Exponential decay by age |
| Co-occurrence | `scoring/cooccur.py` | Error–RootCause co-occurrence |
| Semantic | `scoring/sim.py` | Cosine similarity (all-MiniLM-L6-v2) |

---

## Setup

```bash
cd causaldebug
pip install -e ".[dev]"
```

## Run Tests

```bash
pytest
```

## Run Dashboard

```bash
python dashboard/app.py
# → http://localhost:5050
```

## Run Experiments

```bash
python experiments/run_baseline.py
python experiments/run_causaldebug.py
python experiments/run_ablation.py
```

---

## Constraints (Hard)

- **Language**: Python 3.10 / 3.11
- **Agent under test**: Aider (direct patch, no MCP)
- **Graph store**: SQLite only (`sqlite3` stdlib)
- **Embeddings**: `sentence-transformers` / `all-MiniLM-L6-v2` — local, no paid API
- Interceptor and graph-update are **strictly separate modules**

---

## Phase Roadmap

| Phase | Goal |
|---|---|
| 0 (current) | Repo scaffold + AC-0 (schema/store/update/rank unit tests) |
| 1 | Aider interceptor hooks + live event capture AC |
| 2 | Graph population from real Aider run + embedding AC |
| 3 | Dashboard + query endpoint AC |
| 4 | Baseline vs CausalDebug experiment on SWE-bench subsample |
| 5 | Ablation study + paper figures |
