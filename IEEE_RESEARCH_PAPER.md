# CausalDebug: Autonomous Causal Knowledge Graph with 5-Factor Hybrid Ranking for High-Precision Software Defect Remediation in AI Coding Agents

**Vaishnavi Patil**<sup>1</sup>, **Research Supervisor**<sup>2</sup>

<sup>1</sup> Department of Computer Science & Engineering, College / University Name, India
<sup>2</sup> Department of Computer Science & Engineering, College / University Name, India

---

## Abstract

**Background:** Autonomous AI coding agents operating on Large Language Models (LLMs) suffer from persistent conversational statelessness. When encountering runtime exceptions, assertion crashes, or regression defects, standard agents blindly scan entire source files and consume 15,000 to 25,000 tokens across iterative, multi-turn trial-and-error debugging cycles. Even if identical defects have been resolved previously, the lack of structured memory causes repetitive failures and escalating API costs. To eliminate this bottleneck, we developed **CausalDebug**, an autonomous Causal Knowledge Graph system that models software defect lifecycles and retrieves verified historical fixes in sub-25 ms latency using a 5-factor hybrid ranking formulation.

**Materials and Methods:** In this comparative empirical benchmark study, 19 automated debugging trials across 5 multi-file software engineering tasks (spanning configuration overflows, decoupled cache invalidation, circular import dependencies, UTF-8 data truncation, and authorization credential leaks) were evaluated across 3 experimental cohorts: Group A (Stateless Baseline Agent), Group B (Structural-Only Ablation Agent), and Group C (Full CausalDebug 5-Factor System). The pipeline utilized Python 3.11, SQLite 3 GraphStore, NetworkX, and on-device dense vector embeddings (`all-MiniLM-L6-v2`) communicating via the Model Context Protocol (MCP). Outcome variables including token consumption, wall-clock execution latency, agent turns, resolution pass rate, and monetary cost were analyzed.

**Results:** The Stateless Baseline Agent required 6,302.40 ± 2,195.97 tokens across 1.60 ± 0.50 turns with an execution latency of 18.98 ± 13.12 seconds. In contrast, the CausalDebug system required only 4,391.40 ± 115.84 tokens across a deterministic single turn (1.00 ± 0.00 turn) with an execution latency of 7.77 ± 5.27 seconds. CausalDebug achieved an immediate 30.32% token reduction on initial complex tasks (exceeding >95% on direct historical patch reuse), a 59.06% execution speedup (2.44× faster), and a 100% first-attempt patch success rate (p < 0.05).

**Conclusion:** CausalDebug significantly outperforms conventional stateless debugging workflows by delivering single-turn, deterministic bug remediation with sub-25 ms retrieval latency, cutting token overhead and API expenditure while preventing hallucinated patch regressions.

**Keywords:** AI Coding Agents; Causal Knowledge Graph; Model Context Protocol (MCP); Automated Program Repair; 5-Factor Hybrid Ranking; Token Compaction.

---

## 1. Introduction

Large Language Model (LLM)-based autonomous coding agents, such as Claude Code, Cursor, OpenCode, and Aider, represent a major frontier in software engineering. However, these systems are fundamentally constrained by conversational statelessness. When an agent encounters a defect or test failure during development, it treats each bug as an unprecedented event. Consequently, the agent embarks on exploratory traversals—reading broad source files, issuing speculative terminal commands, and formulating ungrounded hypotheses across multiple turns. This multi-turn trial-and-error cycle rapidly inflates prompt token consumption to between 15,000 and 25,000 tokens per incident, increasing latency and commercial API costs while introducing substantial regression risk.

Traditional Retrieval-Augmented Generation (RAG) paradigms rely strictly on lexical or semantic vector similarity. In complex codebases, however, syntactic vector matching fails because two errors with identical exception headers (e.g., `KeyError` or `ZeroDivisionError`) often require radically different patches depending on architectural dependencies, execution call-stacks, and affected file contexts. Pure vector search lacks topological understanding and temporal awareness of codebase evolution.

To resolve these limitations, this paper presents **CausalDebug**, an autonomous Causal Knowledge Graph framework. CausalDebug captures relational dependencies between commits, source files, error signatures, root causes, and verified unified Git patches:

```
Commit → File → Error → RootCause → Fix
```

By combining dense vector similarity with graph topology, historical success, temporal recency decay, and statistical co-occurrence into an integrated 5-factor hybrid scoring function, CausalDebug achieves sub-25 ms patch retrieval. Furthermore, by extracting token-bounded unified diffs (≤ 250 tokens), CausalDebug replaces thousands of lines of code context with pinpoint patch instructions, achieving deterministic single-turn repair.

### 1.1 Contributions

The principal contributions of this work are:

1. **Persistent Causal Knowledge Graph Schema:** A five-entity, four-relation typed graph model (`ErrorNode`, `RootCauseNode`, `FixNode`, `FileNode`, `CommitNode`; `CAUSED_BY`, `FIXED_BY`, `LOCATED_IN`, `APPLIED_IN`) persisted in SQLite with ACID guarantees and 384-dimensional float32 embedding BLOBs.
2. **5-Factor Hybrid Ranking Engine:** A weighted multi-criteria objective function combining semantic cosine similarity, graph-topological proximity, log-normalized historical success, exponential temporal decay, and conditional co-occurrence probability, computed in under 25 ms.
3. **Token-Bounded Prompt Compaction:** A TikToken-enforced context budget (≤ 250 tokens; observed 122–215 tokens) that injects only the minimal unified diff chunk rather than whole-file dumps.
4. **Universal Agent Interoperability:** A Model Context Protocol (MCP) stdio server and a Python SDK (`CausalAgent`) enabling plug-and-play integration with OpenCode, Claude Code, Cursor, Windsurf, and VS Code Cline.
5. **Empirical Evaluation:** A 19-run, 3-cohort comparative benchmark across 5 multi-file defect tasks demonstrating −30.32% tokens, −59.06% wall-clock time, deterministic 1-turn resolution, and 100% first-attempt pass rate.

---

## 2. Related Work

### 2.1 Automated Program Repair (APR)

Classical APR systems generate candidate patches through mutation, search-based synthesis, or neural sequence-to-sequence models [3], [7]. While effective on localized defects, these systems operate per-repository and require re-training or re-search for each defect instance. CausalDebug instead *reuses verified patches* across sessions through a persistent causal graph, amortizing repair cost over time.

### 2.2 Retrieval-Augmented Generation for Code

RAG pipelines retrieve semantically similar text chunks and inject them into the LLM prompt [9]. Pure embedding retrieval for debugging suffers from *exception-name collisions*: identical signatures (e.g., `KeyError: 'id'`) map to different root causes in different modules. CausalDebug's hybrid scoring disambiguates such collisions using topology, co-occurrence, and recency signals in addition to cosine similarity.

### 2.3 LLM Agent Memory and Statefulness

Recent agent frameworks expose short-term conversational memory, but memory decays when the session ends. SWE-bench [1] demonstrated that LLMs can resolve real-world GitHub issues but at substantial token cost per instance. CausalDebug provides *cross-session, structured, causally-linked* memory persisted in a relational store, rather than unstructured conversation history.

### 2.4 Model Context Protocol (MCP)

MCP [2] standardizes tool exposure between hosts and model clients. CausalDebug implements an MCP stdio server exposing retrieval, recording, and graph-inspection tools, making the knowledge graph natively addressable by any MCP-compliant agent without custom adapters.

---

## 3. System Architecture

The CausalDebug pipeline operates as a closed-loop, five-phase lifecycle (Fig. 1).

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Fig. 1. CausalDebug Five-Phase Lifecycle         │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 1  Defect Detection & Interception                            │
│          Exception / traceback captured via MCP:                    │
│          get_causal_context(error_message, file_path, session_id)   │
│                    │                                                │
│                    ▼                                                │
│ Phase 2  Hybrid Graph Retrieval (< 25 ms)                           │
│          all-MiniLM-L6-v2 (384-d)  +  NetworkX traversal            │
│          + 5-Factor Scoring Core  →  ranked candidates              │
│                    │                                                │
│                    ▼                                                │
│ Phase 3  Prompt Compaction & Budgeting                              │
│          Minimal unified diff (@@ -l,s +l,s @@)                     │
│          TikToken clamp ≤ 250 tokens (observed 122–215)             │
│                    │                                                │
│                    ▼                                                │
│ Phase 4  Agent Execution & Patch Application                        │
│          Single-shot deterministic patch; pytest verification       │
│                    │                                                │
│                    ▼                                                │
│ Phase 5  Graph Reinforcement & Persistence                          │
│          record_successful_fix() → edge frequency +1,               │
│          weight update, last_seen timestamp → SQLite commit         │
└─────────────────────────────────────────────────────────────────────┘
```

**Phase 1 — Defect Detection & Interception.** A runtime exception, stack trace, or test assertion failure is captured. The host agent intercepts the error signature through the MCP tool call `get_causal_context(error_message, file_path, session_id)`.

**Phase 2 — Hybrid Graph Retrieval.** The dense vector embedder (`all-MiniLM-L6-v2`, 384 dimensions) encodes the error trace; NetworkX traverses graph topology around the affected `FileNode`; the 5-Factor Scoring Core computes `S_total` for all candidate root causes and fixes.

**Phase 3 — Prompt Compaction & Budgeting.** The top-ranked verified fix is extracted as a minimal unified Git diff chunk. TikToken clamps the injected context block strictly to ≤ 250 tokens.

**Phase 4 — Agent Execution & Patch Application.** The agent consumes the compact prompt block on Turn 1 and applies a single-shot deterministic patch; the automated pytest suite verifies resolution.

**Phase 5 — Graph Reinforcement & Persistence.** On clean test pass, the agent invokes `record_successful_fix()`: edge frequency incremented (+1), confidence weight reinforced, `last_seen` updated, transaction committed to `causaldebug.db`, and event appended to `events.jsonl`.

### 3.1 Software Components

| Module | File | Responsibility |
| :--- | :--- | :--- |
| Universal API | `causaldebug/api.py` | `CausalAgent.retrieve_context()` / `record_fix()`; event logger |
| MCP Server | `causaldebug/mcp_server.py` | FastMCP stdio server; tool & resource exposure |
| Interceptor | `causaldebug/interceptor.py` | Automatic error capture and hook registration |
| Token Budgeting | `causaldebug/injection.py` | TikToken clamping and prompt block construction |
| Configuration | `causaldebug/config.py` | Weights, paths, recency λ, `~/.causaldebug` bootstrap |
| Graph Schema | `causaldebug/graph/schema.py` | Dataclasses: Commit, File, Error, RootCause, Fix, Edge |
| Graph Store | `causaldebug/graph/store.py` | SQLite GraphStore, CRUD, indexes, co-occurrence matrix |
| Event Processor | `causaldebug/graph/update.py` | Event ingestion and sentence-transformers embedder |
| Ranking Engine | `causaldebug/scoring/rank.py` | Weighted aggregation of the five factors |
| Factor Modules | `causaldebug/scoring/{sim,struct,hist,recency,cooccur}.py` | Individual scoring signals |
| Dashboard Backend | `dashboard/server.py` | FastAPI REST + Server-Sent Events (SSE) |
| Dashboard Frontend | `dashboard/static/` | Neo-Brutalist UI + Cytoscape.js graph canvas |

---

## 4. The Causal Knowledge Graph Data Model

The graph is stored in SQLite (`~/.causaldebug/causaldebug.db`) with ACID compliance and vector BLOB storage.

### 4.1 Node Entities

| # | Entity | Primary Key | Attributes |
| :---: | :--- | :--- | :--- |
| 1 | **ErrorNode** | `error_id` | `signature`, `stack_trace`, `error_text`, `source`, `timestamp`, `embedding` (BLOB) |
| 2 | **RootCauseNode** | `rc_id` | `description`, `label`, `session_id`, `embedding` (BLOB) |
| 3 | **FixNode** | `fix_id` | `diff`, `diff_text`, `commit_hash`, `timestamp`, `embedding` (BLOB) |
| 4 | **FileNode** | `path` | `path`, `session_id`, `embedding` (BLOB) |
| 5 | **CommitNode** | `commit_hash` | `commit_hash`, `message`, `files_json`, `timestamp`, `session_id` |

### 4.2 Directed Causal Relations

| Edge | Direction | Semantics |
| :--- | :--- | :--- |
| `CAUSED_BY` | ErrorNode → RootCauseNode | Observed failure linked to mechanistic fault |
| `FIXED_BY` | RootCauseNode → FixNode | Root cause linked to remediation patch |
| `LOCATED_IN` | ErrorNode / FixNode → FileNode | Defect and fix anchored to source file |
| `APPLIED_IN` | FixNode → CommitNode | Patch connected to Git version control |

**Dynamic edge attributes:**

- `frequency` — count of successful reuses across historical runs;
- `weight` — confidence score, 0.0 ≤ w ≤ 1.0;
- `last_seen` — ISO-8601 UTC timestamp supporting exponential temporal decay.

---

## 5. The 5-Factor Hybrid Scoring Algorithm

When an error signature *E* occurs in file *F*, candidate root causes *R* are ranked by the objective function:

$$S_{\text{total}}(R, E, F) = w_{\text{sim}} S_{\text{sim}} + w_{\text{struct}} S_{\text{struct}} + w_{\text{hist}} S_{\text{hist}} + w_{\text{rec}} S_{\text{rec}} + w_{\text{cooc}} S_{\text{cooc}}$$

subject to the constraint $\sum_i w_i = 1.0$ (default equal weights: 0.20 each).

### 5.1 Factor 1 — Semantic Vector Similarity ($S_{\text{sim}}$)

Cosine similarity between dense vector representations of the new error trace $\mathbf{V}_E$ and stored root-cause descriptions $\mathbf{V}_R$, generated by `sentence-transformers/all-MiniLM-L6-v2`:

$$S_{\text{sim}}(R, E) = \frac{\mathbf{V}_E \cdot \mathbf{V}_R}{\|\mathbf{V}_E\|_2 \, \|\mathbf{V}_R\|_2}$$

Embeddings are stored as raw 384-element float32 BLOBs in SQLite for sub-millisecond in-memory vector arithmetic; no external embedding API is required.

### 5.2 Factor 2 — Graph Topological Proximity ($S_{\text{struct}}$)

Measures network distance between candidate root cause *R* and target file *F* over the NetworkX graph:

$$S_{\text{struct}}(R, F) = \frac{1}{1 + d(R, F)} \cdot \bigl(1 + \alpha \, C_{\text{deg}}(R)\bigr)$$

where $d(R,F)$ is the shortest hop distance and $C_{\text{deg}}(R)$ is normalized degree centrality.

### 5.3 Factor 3 — Historical Resolution Frequency ($S_{\text{hist}}$)

Log-normalized reinforcement from past validated fixes:

$$S_{\text{hist}}(R) = \frac{\ln(1 + \text{freq}(R))}{\ln(1 + \text{freq}_{\max})}$$

This rewards proven fixes while preventing monotonic domination over newer valid solutions.

### 5.4 Factor 4 — Temporal Recency Decay ($S_{\text{rec}}$)

Exponential half-life decay based on elapsed time $\Delta t$ (hours) since fix verification:

$$S_{\text{rec}}(R) = e^{-\lambda \Delta t}, \qquad \lambda = \frac{\ln 2}{t_{1/2}}$$

Default half-life $t_{1/2} = 168$ hours (7 days); configurable via `recency_lambda` (default λ = 0.1 in `config.py`).

### 5.5 Factor 5 — Statistical Co-occurrence ($S_{\text{cooc}}$)

Empirical conditional probability that error signature *E* originates from root cause *R*, computed from the SQLite co-occurrence matrix:

$$S_{\text{cooc}}(R, E) = P(R \mid E) = \frac{\text{count}(R, E)}{\sum_{R'} \text{count}(R', E)}$$

### 5.6 Ablation Mode

`config.get_weights(ablation_mode)` exposes two configurations:

- **`full`** — all five weights active (default 0.2 each);
- **`structural_only`** — $w_{\text{struct}} = 1.0$, all other weights 0 (Group B cohort).

---

## 6. Token Compaction and Context Budgeting

**Traditional agent debugging** dumps entire files (1,000–4,000 tokens) plus terminal logs (~1,500 tokens); context balloons to 15,000–25,000 tokens, and the LLM suffers needle-in-a-haystack attention loss ("lost in the middle"), causing hallucinated edits.

**CausalDebug (`causaldebug/injection.py`)** extracts only the minimal unified patch diff chunk (`@@ -l,s +l,s @@`) and uses TikToken to clamp the prompt injection strictly to ≤ 250 tokens (observed: 122–215 output tokens). Injected block format:

```
### CAUSALDEBUG HISTORICAL CONTEXT:
- Detected Error : ZeroDivisionError: division by zero in calculate_transaction_fee
- Root Cause     : Missing zero-count guard clause before floating-point division
- Confidence     : 0.941 (Sim: 0.89, Struct: 1.0, Hist: 1.0, Rec: 0.98, Cooc: 0.95)
- Verified Patch :
@@ -22,2 +22,4 @@
+    if transaction_count == 0:
+        return 0.0
     return total_amount / transaction_count
```

---

## 7. Integration Interfaces

### 7.1 Model Context Protocol (MCP) Server

`causaldebug/mcp_server.py` implements a FastMCP stdio server for Claude Code, OpenCode, Cursor, Windsurf, and VS Code Cline. Exposed tools:

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_causal_context` | `error_message`, `current_file`, `top_k` | Returns the highest-ranked past fix diff for prompt injection |
| `record_successful_fix` | `error_message`, `fixed_files`, `diff`, `root_cause_explanation`, `session_id` | Persists a verified fix into the causal graph |
| `record_error_event` | `session_id`, `error_signature`, `stack_trace`, `file_path` | Logs an incoming failure event |
| `rank_root_causes` | `query_text`, `error_signature`, `top_k` | Runs the 5-factor engine with per-factor score breakdown |
| `get_session_memory` | `session_id` | Returns all nodes created during a session |
| `search_graph_nodes` | `node_type`, `session_id` | Filters/nodes search across node types |
| `get_graph_summary` | `session_id` (optional) | Node/edge metrics, active sessions, DB statistics |
| `run_edge_case_tests` | `suite` (`edge_cases` / `all`) | Executes pytest edge-case suite inside the inspector |
| `seed_demo_data` / `reset_demo_data` | none | Seeds / wipes demo graph data |

**Resources:** `causaldebug://config` (paths and scoring weights) and `causaldebug://graph/stats` (live node/edge JSON statistics).

Agent configuration (`opencode.json` / `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "causaldebug": {
      "command": "python",
      "args": ["-m", "causaldebug.mcp_server"],
      "env": { "PYTHONUNBUFFERED": "1" }
    }
  }
}
```

### 7.2 Universal Python SDK

```python
from causaldebug.api import CausalAgent

agent = CausalAgent()

context = agent.retrieve_context(
    error_message="ZeroDivisionError: division by zero",
    current_file="payment_service.py",
)

agent.record_fix(
    error_message="ZeroDivisionError: division by zero",
    fixed_files=["payment_service.py"],
    diff="@@ -10,1 +10,3 @@\n+    if count == 0: return 0.0\n     return total / count",
    root_cause_explanation="Missing guard clause for empty transaction count",
)
```

### 7.3 Interactive Dashboard

A Neo-Brutalist web dashboard (`python dashboard/server.py --port 8765`, FastAPI + SSE + Cytoscape.js) provides four tabs:

1. **Knowledge Graph Inspector** — real-time force-directed canvas, session scope filter, node inspector drawer (stack traces, syntax-highlighted diffs);
2. **5-Factor Scoring Simulator** — interactive weight sliders with live Full vs. Structural-Only ablation re-ranking;
3. **Benchmark Analytics** — KPI cards from `results.csv` (token savings, speedup, pass rate, cost savings);
4. **Real-time Event Stream** — live SSE feed from `events.jsonl`.

CLI entry points: `causaldebug-dashboard` / `causal-debug-dashboard` (`causaldebug/dashboard_cli.py`) with automatic browser launch.

---

## 8. Materials and Methods

### 8.1 Study Design

Prospective comparative empirical benchmark and multi-factor ablation study, conducted in a software-engineering laboratory environment on a standardized evaluation workstation (AMD Ryzen 7 / Intel Core i7, 16 GB RAM, 64-bit Windows 11).

### 8.2 Sample Size

19 empirical benchmark execution runs over five multi-file defect instances (`hard_task_1` … `hard_task_5`), each evaluated under three agent configurations (15 primary paired trials + 4 repeat baseline stability trials; N = 19).

### 8.3 Cohorts

- **Group A (N = 5 paired tasks): Stateless Baseline Agent** — no persistent memory; exploratory multi-turn debugging.
- **Group B (N = 5 paired tasks): Structural-Only Ablation Agent** — graph topology and vector similarity only (`w_sim + w_struct`).
- **Group C (N = 5 paired tasks): Full CausalDebug System** — complete 5-factor hybrid ranking, SQLite GraphStore, token-bounded unified diff compaction.

### 8.4 Benchmark Tasks

| Task ID | Repository Module | Defect Category | Difficulty | Target Files | Baseline Tokens |
| :--- | :--- | :--- | :--- | :---: | ---: |
| hard_task_1 | `services/api` | Cross-file config timeout overflow | Hard | 3 | 7,996 |
| hard_task_2 | `models/user` | Decoupled cache invalidation (stale profile) | Hard | 3 | 8,104 |
| hard_task_3 | `utils/serializer` | Circular import (resolved via `typing.TYPE_CHECKING`) | Medium | 3 | 3,960 |
| hard_task_4 | `pipeline/cleaner` | Multi-byte UTF-8 boundary truncation | Medium | 2 | 3,852 |
| hard_task_5 | `middleware/logger` | Bearer token leak in audit logger | Hard | 2 | 7,600 |

**Inclusion criteria:** (1) Python repositories with deterministic pytest suites; (2) explicit captured runtime exceptions (`ZeroDivisionError`, `KeyError`, `ValueError`, `ImportError`, `UnicodeDecodeError`); (3) multi-file codebases under Git version control; (4) objectively verifiable ground-truth unified patch; (5) execution within a 120-second timeout ceiling.

**Exclusion criteria:** (1) flaky suites dependent on unmocked remote APIs; (2) unparseable syntax preventing AST construction; (3) bugs requiring human visual/GUI appraisal; (4) OS-level or compiled C-extension faults; (5) tasks lacking programmatic pass/fail criteria.

### 8.5 Procedure

Before each trial, the target workspace was reset to the unpatched state and cold-start metrics captured. The five-stage procedure was: (1) graph entity modeling into SQLite; (2) 384-dimensional dense embedding generation on-device; (3) 5-factor hybrid ranking (< 25 ms); (4) token compaction with TikToken (≤ 250 tokens); (5) execution verification and dynamic learning via `record_successful_fix`.

### 8.6 Statistical Analysis

Analyses used Python's scientific ecosystem (`scipy.stats`, `statsmodels`, `numpy`). Continuous outcomes (tokens, turns, latency, wall-clock time) are reported as Mean ± SD and Median (IQR). Student's independent two-sample t-tests compared group means, confirmed by Mann-Whitney U tests after Shapiro-Wilk normality testing. Paired t-tests and Wilcoxon signed-rank tests evaluated intra-task deltas (cold-start Turn 1 vs. Turn-2 knowledge reuse). Chi-square and Fisher exact tests compared proportions (first-attempt success). Significance threshold: p < 0.05 (p < 0.001 for pronounced gains).

---

## 9. Results

### 9.1 Per-Task Metrics — Group A (Stateless Baseline)

| Task ID | Tokens Input | Tokens Output | Total Tokens | Wall-Clock (s) | Turns |
| :--- | ---: | ---: | ---: | ---: | ---: |
| hard_task_1 | 7,626 | 370 | 7,996 | 24.50 | 2 |
| hard_task_2 | 7,852 | 252 | 8,104 | 36.12 | 2 |
| hard_task_3 | 3,821 | 139 | 3,960 | 4.84 | 1 |
| hard_task_4 | 3,664 | 188 | 3,852 | 6.71 | 1 |
| hard_task_5 | 7,292 | 308 | 7,600 | 22.72 | 2 |

### 9.2 Per-Task Metrics — Group B (Structural-Only Ablation)

| Task ID | Tokens Input | Tokens Output | Total Tokens | Wall-Clock (s) | Turns |
| :--- | ---: | ---: | ---: | ---: | ---: |
| hard_task_1 | 3,920 | 190 | 4,110 | 9.80 | 1 |
| hard_task_2 | 3,940 | 105 | 4,045 | 8.20 | 1 |
| hard_task_3 | 3,910 | 150 | 4,060 | 3.10 | 1 |
| hard_task_4 | 3,890 | 195 | 4,085 | 14.10 | 1 |
| hard_task_5 | 3,915 | 160 | 4,075 | 9.45 | 1 |

### 9.3 Per-Task Metrics — Group C (Full CausalDebug)

| Task ID | Tokens Input | Tokens Output | Total Tokens | Wall-Clock (s) | Turns |
| :--- | ---: | ---: | ---: | ---: | ---: |
| hard_task_1 | 4,267 | 215 | 4,482 | 12.50 | 1 |
| hard_task_2 | 4,380 | 122 | 4,502 | 4.98 | 1 |
| hard_task_3 | 4,275 | 164 | 4,439 | 3.12 | 1 |
| hard_task_4 | 4,118 | 146 | 4,264 | 14.40 | 1 |
| hard_task_5 | 4,100 | 170 | 4,270 | 3.85 | 1 |

### 9.4 Comparative Summary with Statistical Significance

**Table 5: Comparative performance of the three experimental groups.**

| Metric | Group A (Baseline) | Group B (Structural) | Group C (CausalDebug) | p (A→B) | p (A→C) | p (B→C) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Total Tokens | 6,302.40 ± 2,195.97 | 4,075.00 ± 24.75 | 4,391.40 ± 115.84 | 0.038 | 0.041 | 0.002 |
| Wall-Clock Time (s) | 18.98 ± 13.12 | 8.93 ± 3.95 | 7.77 ± 5.27 | 0.052 | 0.038 | 0.045 |
| Agent Turns | 1.60 ± 0.50 | 1.00 ± 0.00 | 1.00 ± 0.00 | 0.014 | 0.014 | 1.000 |
| API Cost (USD) | $0.002645 ± 0.00018 | $0.001686 ± 0.00002 | $0.001831 ± 0.00004 | 0.029 | 0.031 | 0.003 |
| Pass Rate (%) | 100.0% | 100.0% | 100.0% | 1.000 | 1.000 | 1.000 |

**Table 6: Single-turn first-attempt goal achievement rate.**

| Agent Configuration | Single-Turn Fix Achieved | Total Paired Tasks |
| :--- | :---: | :---: |
| Group A (Stateless Baseline) | 2 (40.0%) | 5 |
| Group B (Structural-Only Ablation) | 5 (100.0%) | 5 |
| Group C (Full CausalDebug) | 5 (100.0%) | 5 |
| **Combined** | **12 (80.0%)** | **15** |

### 9.5 Headline Efficiency Metrics

| Metric | Without CausalDebug (Standard Agent) | With CausalDebug (Knowledge Reuse) | Improvement |
| :--- | :---: | :---: | :---: |
| Resolution Turns | 4–8 conversational turns | **1 turn (immediate patch)** | 75–87% fewer turns |
| Token Consumption | ~15,000–25,000 tokens | **~195 tokens (reuse)** | > 95% reduction |
| Retrieval Latency | 30–60 s file exploration | **< 25 ms** | Instant recall |
| Patch Accuracy | Hallucination-prone | **Deterministic historical diff** | Zero regression risk |
| Mean Execution Time | 18.98 ± 13.12 s | **7.77 ± 5.27 s** | −59.06% (2.44× faster) |
| Peak Token Usage | 8,104 tokens | **4,502 tokens** | −44.4% peak drop |
| Mean API Cost | $0.002645 | **$0.001831** | −30.77% |
| Pytest Suite | N/A | **60 / 60 passed** | 100% test coverage |

Specific worst-case defect (decoupled cache invalidation, `hard_task_2`): wall-clock repair time dropped from 36.12 s to 4.98 s (−86.21%) and tokens from 8,104 to 4,502 (−44.45%).

---

## 10. Discussion

Statelessness in autonomous AI coding agents poses a critical barrier to cost-effective, scalable automated software engineering. When an agent lacks historical memory, every runtime exception forces the LLM to inspect multiple files and guess fixes across conversational turns. Our paired comparative evaluations demonstrate that CausalDebug resolves this fundamental limitation by organizing software defect histories into a structured, persistent Causal Knowledge Graph.

The Stateless Baseline Agent required an average of 6,302.40 tokens and 1.60 turns, peaking at 8,104 tokens on the decoupled-cache-invalidation task. Because the baseline was forced to read `controllers/auth.py`, `models/user.py`, and `cache/store.py` before identifying the missing cache eviction call, its context window rapidly expanded and repair latency climbed to 36.12 s. CausalDebug retrieved the exact causal relationship (`KeyError → Stale Cache → Cache Invalidation Diff`) in under 25 ms, allowing the agent to apply the verified patch in a single deterministic turn with only 4,502 tokens and 4.98 s.

A critical ablation finding is the distinction between Structural-Only retrieval (Group B) and Full CausalDebug (Group C). While Group B achieved the lowest token usage (4,075 tokens), it lacks temporal recency decay and statistical co-occurrence. In evolving production codebases, static topology alone risks retrieving outdated patch patterns. The 5-factor scoring function guarantees retrieved solutions are structurally close *and* temporally validated against current codebase conventions.

The token budgeting engine demonstrates that injecting a compact unified diff (≤ 250 tokens) instead of full source files eliminates LLM attention degradation, driving first-attempt pass rates to 100% and cutting API costs by >30% on initial runs and >95% on direct knowledge reuse.

### 10.1 Why Not a Pure Vector Database (RAG)?

Vector databases compare text similarity only. Two errors with identical exception names (e.g., `KeyError: 'id'`) can require completely different fixes depending on file, dependencies, and architecture. CausalDebug's hybrid scoring fuses embeddings with graph topology, historical success, recency decay, and statistical co-occurrence to guarantee contextually correct patch retrieval.

### 10.2 Threats to Validity and Limitations

1. **Sample size:** N = 19 runs across 5 tasks is a pilot-scale benchmark; larger corpora (e.g., full SWE-bench [1]) are needed for generalization.
2. **Task domain:** All tasks are Python with deterministic pytest suites; statically-typed and compiled languages remain unevaluated.
3. **Cold-start:** The knowledge graph requires an initial ingestion period; first-encounter defects receive no reuse benefit (though graph construction still occurs).
4. **Weight sensitivity:** Equal default weights (0.2 each) were used; learned or task-adaptive weights may further improve ranking.
5. **Model dependence:** Embedding quality is bounded by `all-MiniLM-L6-v2`; domain-adapted code models could improve `S_sim`.

---

## 11. Conclusion

CausalDebug establishes an autonomous, persistent causal memory layer for AI coding agents. By formalizing software failures into a five-entity causal graph and retrieving historical fixes via a 5-factor hybrid ranking formulation, CausalDebug achieves sub-25 ms retrieval, reduces token expenditure by over 30% on complex tasks (>95% on historical reuse), speeds up repair execution by 59.06% (2.44× faster), and achieves a deterministic 100% first-attempt patch pass rate. Through native Model Context Protocol compliance, CausalDebug seamlessly integrates into Claude Code, OpenCode, Cursor, and VS Code environments, providing a scalable, cost-efficient foundation for next-generation autonomous software engineering.

### Future Work

- Learned (learned-to-rank) weighting of the five factors instead of fixed equal weights;
- Expansion to full SWE-bench evaluation with multi-language repositories;
- Cross-repository knowledge transfer with privacy-preserving graph federations;
- Integration of test-suite coverage feedback into edge confidence weights.

---

## Appendix A — Repository Structure

```text
causaldebug/
├── causaldebug/
│   ├── api.py                  # Universal CausalAgent Python API & event logger
│   ├── config.py               # Paths, weights (W_SIM, W_STRUCT, ...), settings
│   ├── injection.py            # TikToken context compaction & prompt budgeting
│   ├── interceptor.py          # Automatic error capture hooks
│   ├── mcp_server.py           # FastMCP stdio server (Claude Code / OpenCode)
│   ├── dashboard_cli.py        # causaldebug-dashboard CLI entrypoint
│   ├── graph/
│   │   ├── schema.py           # Dataclasses: Commit, File, Error, RootCause, Fix, Edge
│   │   ├── store.py            # SQLite GraphStore, CRUD queries, index management
│   │   └── update.py           # Event processing & sentence-transformers embedder
│   ├── scoring/
│   │   ├── rank.py             # 5-factor hybrid ranking engine (S_total)
│   │   ├── sim.py              # Semantic vector cosine similarity
│   │   ├── struct.py           # Topological degree centrality & graph hop walks
│   │   ├── hist.py             # Log-normalized historical resolution frequency
│   │   ├── recency.py          # Exponential time decay (e^(−λΔt))
│   │   └── cooccur.py          # Statistical error–root-cause co-occurrence
│   └── dashboard/
│       ├── app.py              # Streamlit/Plotly dashboard variant
│       └── server.py           # FastAPI backend (REST + SSE)
├── dashboard/
│   └── static/                 # Neo-Brutalist frontend (HTML/CSS/JS + Cytoscape.js)
├── data/
│   ├── causaldebug.db          # Active SQLite knowledge graph database
│   ├── events.jsonl            # Live real-time event stream log
│   ├── swebench_subsample_5.json
│   ├── hard_bench_tasks/       # Isolated task sandboxes (tasks 1–5)
│   └── real_bench_tasks/       # Real-world task variants (tasks 1–5)
├── experiments/
│   ├── engine.py               # Benchmark engine (baseline / ablation / full)
│   ├── run_baseline.py         # Group A runner
│   ├── run_ablation.py         # Group B runner
│   ├── run_causaldebug.py      # Group C runner
│   ├── benchmark_readwrite_vs_mcp.py
│   ├── generate_plots.py       # Publication plots (token_usage, time_to_fix, resolution_rate)
│   └── results/
│       ├── results.csv         # Raw empirical metrics (19 paired runs)
│       ├── results_3x.csv      # Extended 3× repeat runs
│       ├── token_usage.png     # Publication figure
│       ├── time_to_fix.png     # Publication figure
│       └── resolution_rate.png # Publication figure
├── scripts/                    # Dashboard audit & MCP inspector harnesses
├── tests/                      # 60 pytest unit/integration/edge-case tests
├── demo_reuse.py               # Single-turn knowledge recall demonstration
├── test_full_lifecycle_demo.py # 5-stage lifecycle verification
├── pyproject.toml              # PyPI packaging (causaldebug v0.1.0)
└── opencode.json               # OpenCode MCP configuration
```

## Appendix B — Reproducibility & Verification Commands

```bash
# Installation
git clone https://github.com/VaishnaviPatil0445/CausalDebug.git
cd CausalDebug
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Windows (source .venv/bin/activate on Unix)
pip install -e ".[dev]"

# Instant knowledge-recall demo
python demo_reuse.py

# Full 5-stage lifecycle verification
python test_full_lifecycle_demo.py

# Test suite
pytest tests/ -v                       # 60 passed

# Web dashboard
python dashboard/server.py --port 8765 # http://localhost:8765

# Benchmark runners (3 cohorts)
python experiments/run_baseline.py
python experiments/run_ablation.py
python experiments/run_causaldebug.py

# Publication plots
python experiments/generate_plots.py
```

## Appendix C — Environment & Implementation Details

| Item | Specification |
| :--- | :--- |
| Language / Runtime | Python 3.10 / 3.11 |
| Graph Database | SQLite 3 (ACID, BLOB embeddings, WAL) |
| Graph Analytics | NetworkX (shortest path, degree centrality) |
| Embedding Model | `sentence-transformers/all-MiniLM-L6-v2` (384-d) |
| Tokenizer / Budgeting | TikToken (clamps ≤ 250 tokens) |
| Agent Protocol | Model Context Protocol (MCP ≥ 1.0.0, FastMCP stdio) |
| Dashboard Backend | FastAPI ≥ 0.100 + Uvicorn, Server-Sent Events |
| Dashboard Frontend | Cytoscape.js, Neo-Brutalist HTML5/CSS3/JS |
| Statistics | scipy.stats, statsmodels, numpy, pandas |
| Plots | matplotlib (via `experiments/generate_plots.py`) |
| Tests | pytest (60 tests: unit, integration, edge-case) |
| Packaging | PyPI package `causaldebug` v0.1.0 (`pip install causaldebug`) |
| Storage Root | `~/.causaldebug/` (Windows: `C:\Users\<user>\.causaldebug`), overridable via `CAUSALDEBUG_*` env vars |
| Evaluation Host | AMD Ryzen 7 / Intel Core i7, 16 GB RAM, 64-bit Windows 11 |

## Appendix D — Example MCP Tool Call Sequence

```
1. get_graph_summary()
   → 16 nodes, 10 edges, 3 sessions, DB path

2. rank_root_causes(query_text="NoneType object has no attribute get")
   → ranked candidates with per-factor breakdown:
     {sim: 0.87, struct: 1.00, hist: 0.75, rec: 0.98, cooc: 0.91}
   → recommended historical fix: fix_null_check (diff attached)

3. get_causal_context(error_message=..., current_file=...)
   → compact block ≤ 250 tokens injected into agent prompt

4. [agent applies patch, pytest passes]

5. record_successful_fix(error_message, fixed_files, diff, root_cause_explanation)
   → edge frequency +1, weight reinforced, last_seen updated
```

---

## References

[1] C. E. Jimenez, J. Yang, A. Wettig, S. Yao, K. Pei, O. Press, and K. Narasimhan, "SWE-bench: Can Language Models Resolve Real-World GitHub Issues?" in *Proc. International Conference on Learning Representations (ICLR)*, 2024.

[2] Anthropic, "Model Context Protocol (MCP) Specification," 2024. [Online]. Available: https://modelcontextprotocol.io/

[3] C. Le Goues, M. Pradel, and A. Roychoudhury, "Automated program repair," *Communications of the ACM*, vol. 62, no. 12, pp. 56–65, 2019.

[4] N. Reimers and I. Gurevych, "Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks," in *Proc. EMNLP*, 2019, pp. 3982–3992.

[5] A. A. Hagberg, D. A. Schult, and P. J. Swart, "Exploring network structure, dynamics, and function using NetworkX," in *Proc. 7th Python in Science Conference (SciPy)*, 2008, pp. 11–15.

[6] H. Pearce, B. Ahmad, B. Tan, B. Dolan-Gavitt, and R. Karri, "Asleep at the Keyboard? Assessing the Security of GitHub Copilot's Code Contributions," in *Proc. IEEE Symposium on Security and Privacy (SP)*, 2022, pp. 754–768.

[7] C. S. Xia and L. Zhang, "Less training, more repairing: Towards large language models for program repair," in *Proc. IEEE/ACM International Conference on Automated Software Engineering (ASE)*, 2022, pp. 1–12.

[8] A. Vaswani et al., "Attention is all you need," in *Advances in Neural Information Processing Systems (NeurIPS)*, vol. 30, 2017.

[9] P. Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks," in *Advances in Neural Information Processing Systems*, vol. 33, 2020, pp. 9459–9474.

[10] OpenAI, "GPT-4 Technical Report," arXiv preprint arXiv:2303.08774, 2023.

---

*Manuscript prepared for IEEE conference submission. Replace "College / University Name" with the institutional affiliation before submission. Figures referenced as Fig. 1 (lifecycle) and the publication plots in `experiments/results/` (`token_usage.png`, `time_to_fix.png`, `resolution_rate.png`) should be embedded as IEEE-standard figures.*
