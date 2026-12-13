# PolicyGuard AI — At-Risk Student Agent & Compliance Workspace

> **New here? Start with [QUICKSTART.md](QUICKSTART.md)** — a 1-page plain-English guide to running the app in 3 commands and finding the files that matter.

PolicyGuard compares a contract with the policies of the organizations signing it. A reviewer can open the source passage behind a finding, inspect a revised clause, and export the version both parties approved.

For a course demonstration, follow the [local setup](docs/SETUP_AND_TROUBLESHOOTING.md) and [five-minute walkthrough](docs/FIVE_MINUTE_DEMO.md). In an agreement, **Sources → Analyze policy change** compares policy versions against earlier approvals. **Review → What-if scenario** lets the reviewer enter a hypothetical breakdown and arrival time and see whether a cited deadline would be met.

> **Release status on 24 November 2026 — NOT READY.** Cited answers exceeded the laptop latency target and a whole-host network-disconnect test remains open. The evaluation report gives per-variant scores on fictional contracts, validation failures, sample sizes and label limitations. [Evaluation report](docs/EVALUATION_REPORT.md) · [Release gates](docs/RELEASE_STATUS.md)

> **Active specification:** Development follows the supplied [PolicyGuard v3 B2B architecture](docs/ARCHITECTURE.md), Phase 00–08 sequence. Use the [foundation setup](docs/PHASE_01_FOUNDATION.md), [account guide](docs/PHASE_02_ACCOUNTS.md), [source guide](docs/PHASE_03_SOURCES.md), [audit setup](docs/PHASE_04_AUDITS.md) and [review guide](docs/PHASE_05_REVIEWS.md). Cloud stays disabled until explicitly configured and permitted. See [project state](docs/PROJECT_STATE.md) and [acceptance ledger](docs/ACCEPTANCE.md). The older notes below describe preserved legacy work.

> **Preserved legacy development note (superseded numbering):** Old Phase 1 adds preserved originals, document versions and exact evidence retrieval in the **Document RAG Ingestion** tab. See [legacy setup, API examples and verification](docs/PHASE_1_FOUNDATION.md). Its framework is a 12-clause historical GDPR Article 13 subset; independent human/legal review is pending. The inherited audit workflow still has the critic/review limitations documented in [old Phase 0](docs/PHASE_0_BASELINE.md); it must not be treated as verified compliance certification.

## Active v3 application

The supported academic prototype is the local React + FastAPI + SQLite application under `frontend/` and `backend/app/`. It handles fictional B2B policy/contract evidence, citations, human review, versioned revisions, two-party approvals, scoped chat and exports. It is not legal advice, compliance certification, an electronic signature or a production deployment. Current release decision and measured limits are in [release status](docs/RELEASE_STATUS.md); work-to-evidence mapping is in [the requirement matrix](docs/REQUIREMENT_MATRIX.md).

For setup, follow [setup and troubleshooting](docs/SETUP_AND_TROUBLESHOOTING.md). From PowerShell, start the local development services with:

```powershell
.\scripts\dev_v3.ps1 -Development
```

The five-minute presentation flow is [the demo script](docs/FIVE_MINUTE_DEMO.md). Local endpoints and session/CSRF requirements are in [the API guide](docs/API_GUIDE.md). Model mappings and license boundaries are in [the model inventory](docs/MODEL_INVENTORY.md). Actual sample counts and scoring rules are in [the evaluation report](docs/EVALUATION_REPORT.md).

## Historical legacy prototype description

The details below are archived for the original Streamlit prototype. They do **not** describe the active v3 runtime, its model providers, verified features or accepted compliance capabilities. Do not use the legacy claims as the current project description.

<details>
<summary>Archived Streamlit prototype notes (not the supported v3 application)</summary>

Multi-agent GDPR/SOC 2/HIPAA/PCI-DSS/ISO 27001 compliance auditor with human-in-the-loop review, built on LangGraph.

Compliance review is slow, manual, and error-prone: someone has to read a policy, find the relevant regulation clauses, judge the gaps, and write it all up — and a single missed clause can be expensive. This project automates that first-pass audit. An auditor agent retrieves the relevant regulation text, checks the policy against it, and drafts a structured report; an independent critic agent reviews the draft and forces rewrites; and anything the system is not confident about is **escalated to a human reviewer instead of being shipped as fact**. It is built for engineers who want a working reference for real multi-agent patterns — self-correction loops, graph interrupts, staged retrieval — rather than a thin wrapper around one prompt.

## Key Features

- **Real LangGraph `StateGraph`** — four nodes (`agent` auditor, `tools`, `critic`, `human_gatekeeper`) with conditional edges and a SQLite checkpointer, not a single chained prompt.
- **Genuine tool-calling** — the auditor decides when to call 8 tools, including `search_regulations` (live DuckDuckGo), `lookup_regulation`, `check_compliance`, and `generate_audit_report`.
- **Two-stage RAG** — dense retrieval over ChromaDB (`all-MiniLM-L6-v2`) pulls 20 candidates, then a cross-encoder (`ms-marco-MiniLM-L-6-v2`) reranks them to the top 5.
- **Version-aware evidence caching** — Phase 1 caches embeddings and exact-query retrieval with document/framework versions. The inherited semantic answer-cache module remains available for compatibility, but API audit-answer caching is disabled until verification states can be handled safely.
- **Knowledge graph with violation detection** — policies are parsed into a NetworkX triplet graph (`REQUIRES`, `PROHIBITS`, …) that detects direct and indirect rule conflicts.
- **Human-in-the-loop via graph interrupts** — LangGraph `interrupt_before=["human_gatekeeper"]` pauses execution so a reviewer can approve or edit the draft; escalation is driven by observable signals, not a self-graded confidence number.
- **Fail-loud honesty** — if no LLM is reachable, the system raises `LLMUnavailableError` and every entry point surfaces it (CLI exits non-zero, API returns 503, UI shows an error). It never fabricates an audit.
- **Pluggable LLM backend** — one env var (`LLM_PROVIDER`) switches between fully local Ollama and hosted Google Gemini; the graph, tools, RAG, and critic are identical either way.

## Architecture

A user query enters the graph at the **auditor node** (`agent`). While the model keeps requesting tools, the graph loops `agent → tools → agent`; the tools consult the two-stage RAG index, the knowledge graph, or live web search. When the auditor produces a draft with no pending tool calls, it is routed to the **critic node**, which returns a structured PASSED/FAILED verdict. On FAILED with self-correction budget remaining (max 3 iterations), the draft goes back to the auditor with the critic's feedback. The run ends at the **human gatekeeper** — where LangGraph interrupts and waits for a person — whenever the critic still fails on the final iteration, the model flags uncertainty (`[HITL_FLAG]`), or retrieval was too weak to trust; otherwise the validated report is returned directly.

```mermaid
graph TD
    U([User query]) --> A["agent<br/>(auditor node)"]
    A -- "tool calls" --> T["tools<br/>(ToolNode)"]
    T --> A
    T -.-> RAG[("Two-stage RAG<br/>ChromaDB dense retrieval<br/>→ cross-encoder rerank")]
    T -.-> KG[("NetworkX<br/>knowledge graph")]
    T -.-> WEB[("DuckDuckGo<br/>search_regulations")]
    A -- "draft report" --> C["critic<br/>(structured PASSED/FAILED)"]
    C -- "FAILED, retries left<br/>(max 3 iterations)" --> A
    C -- "FAILED on final iteration,<br/>[HITL_FLAG], or weak retrieval" --> H["human_gatekeeper<br/>(interrupt_before — graph pauses)"]
    C -- "PASSED, no review flags" --> F([Final report])
    H -- "human approves / edits" --> F
```

Node names and edges above match the graph built in `agent.py` (`create_compliance_agent`).

## Tech Stack

| Layer | Technology |
|---|---|
| **Orchestration** | LangGraph (StateGraph, ToolNode, SqliteSaver checkpointer, interrupts), LangChain |
| **LLM** | Ollama (`llama3.2:3b`, local) **or** Google Gemini — swappable via `LLM_PROVIDER` |
| **Retrieval** | ChromaDB (persistent), sentence-transformers (`all-MiniLM-L6-v2`), cross-encoder reranker (`ms-marco-MiniLM-L-6-v2`) |
| **Knowledge Graph** | NetworkX (triplet store with conflict detection) |
| **API** | FastAPI (audit, search, documents, KG, health routes) |
| **UI** | Streamlit dashboard (audit pipeline, KG explorer, document ingestion, metrics) |
| **Testing** | pytest — 107 tests |
| **Observability** | Trace-ID propagation, JSONL audit trail, latency/cache metrics |

## Getting Started

**Prerequisites:** Python 3.11+, and **either** [Ollama](https://ollama.com) installed **or** a Google Gemini API key.

```bash
git clone <repo-url>
cd compliance-audit-agent
python -m venv venv
# Windows: venv\Scripts\activate   |   macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Option A — fully local & offline (Ollama)

```bash
ollama pull llama3.2:3b
ollama serve
```

In `.env`:

```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=llama3.2:3b
```

```bash
streamlit run app.py
```

### Option B — hosted (Google Gemini)

In `.env` (never commit this file — it is gitignored):

```env
LLM_PROVIDER=gemini
GOOGLE_API_KEY=your_key_here
GEMINI_MODEL=gemini-3.1-flash-lite
```

```bash
streamlit run app.py
```

> Note: the Gemini free tier is rate-limited per day, per project, **per model** — if you hit `429 RESOURCE_EXHAUSTED`, switch `GEMINI_MODEL` or enable billing.

### REST API

```bash
uvicorn api.server:app --host 0.0.0.0 --port 8000
# interactive docs:  http://localhost:8000/docs
# health (reports active provider + model):
curl http://localhost:8000/api/v1/health
```

### Tests

```bash
pytest
```

### Docker

```bash
docker build -t compliance-agent .
docker run -p 8501:8501 -e LLM_PROVIDER=gemini -e GOOGLE_API_KEY=your_key compliance-agent
```

## How It Works

**The auditor–critic self-correction loop.** The auditor drafts a report; a separate critic call (temperature 0, structured output constrained to a Pydantic `CriticVerdict`) judges it for hallucinated claims, missing clauses, and broken structure. A FAILED verdict sends the draft back to the auditor together with the critic's feedback, up to 3 iterations. Crucially, the loop is honest about its limits: if the critic *still* fails the report on the final iteration, the system does not ship the rejected draft — the graph routes to the human gatekeeper and pauses.

**When a human gets pulled in.** Escalation is never based on the model's self-reported confidence score (which is uncalibrated and shown for display only). Instead, three observable signals trigger the interrupt: the model explicitly emitted the `[HITL_FLAG]` uncertainty marker, the critic failed the report after exhausting its retries, or retrieval was weak — no regulation chunk cleared the reranker score threshold, meaning the report rests on thin evidence. The reviewer sees the draft in an editable box and can approve or override it; LangGraph's checkpointer makes the paused state durable.

**Two-stage retrieval.** A bi-encoder (`all-MiniLM-L6-v2`) embeds the query and pulls the 20 nearest regulation chunks from ChromaDB — fast, but similarity search alone ranks loosely related text too highly. A cross-encoder (`ms-marco-MiniLM-L-6-v2`) then reads each query–chunk *pair* jointly and rescores them, and only the top 5 survive. The reranker's scores do double duty: they order the context **and** feed the weak-retrieval HITL signal above.

**Failure honesty.** If Ollama is down or the Gemini key/quota is unusable, every path raises `LLMUnavailableError` rather than degrading silently: the CLI exits non-zero with an actionable message, `POST /api/v1/audit` returns HTTP 503, and the Streamlit UI shows an error instead of a report. A compliance tool that quietly invents findings is worse than one that stops

## Project Structure

```
├── agent.py            # LangGraph graph: auditor/critic/gatekeeper nodes, HITL signals, checkpointer
├── tools.py            # The 8 agent tools (search, lookup, compliance check, report, KG ops)
├── llm_factory.py      # Pluggable LLM backend — Ollama or Gemini from LLM_PROVIDER
├── config.py           # All settings; env-configurable paths and prompts
├── regulations.py      # Built-in regulation corpus (GDPR/SOC 2/HIPAA/PCI-DSS/ISO 27001) + keyword fallback
├── vector_store.py     # ChromaDB store; auto-indexes the corpus on first run (cold-start safe)
├── kg_store.py         # NetworkX triplet store with direct/indirect violation detection
├── rag/
│   ├── reranker.py     # Cross-encoder reranking (stage 2 of retrieval)
│   ├── cache.py        # Semantic query cache (cosine threshold + TTL)
│   └── document_ingestor.py  # PDF/DOCX/TXT upload → chunk → embed
├── api/
│   ├── server.py       # FastAPI app factory, exception handlers
│   └── routes/         # audit, search, documents, knowledge_graph, health
├── observability/      # Trace-ID propagation, JSONL audit trail, metrics
├── app.py              # Streamlit dashboard (pipeline, HITL review, KG explorer, metrics)
├── main.py             # Interactive CLI
└── tests/              # 107 pytest tests (critic, HITL, RAG, KG, API, factory)
```

## License

MIT

</details>
