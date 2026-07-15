# 🛡️ Autonomous Compliance & Audit Agent

A **production-grade**, **fully local**, and **private** AI-powered compliance audit system built with cutting-edge MLOps patterns.

[![Python 3.13+](https://img.shields.io/badge/python-3.13+-blue.svg)](https://www.python.org/downloads/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-green.svg)](https://github.com/langchain-ai/langgraph)
[![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688.svg)](https://fastapi.tiangolo.com/)
[![Docker](https://img.shields.io/badge/Docker-Containerized-2496ED.svg)](https://www.docker.com/)

---

## 🏗️ Architecture

```
                    ┌─────────────────────────────────────────┐
                    │           Client Layer                   │
                    │   Streamlit UI  │  FastAPI REST API      │
                    │                 │  (OpenAPI @ /docs)      │
                    └────────┬────────┴───────┬───────────────┘
                             │                │
                    ┌────────▼────────────────▼───────────────┐
                    │         Semantic Cache Layer             │
                    │    (ChromaDB query_cache + TTL)          │
                    └────────────────┬────────────────────────┘
                                     │ cache miss
                    ┌────────────────▼────────────────────────┐
                    │      LangGraph Multi-Agent Pipeline      │
                    │                                          │
                    │  ┌──────────┐    ┌─────────────┐        │
                    │  │ Auditor  │◄──►│   Critic    │        │
                    │  │  Agent   │    │   Agent     │        │
                    │  └────┬─────┘    └─────────────┘        │
                    │       │ tools                             │
                    │  ┌────▼──────────────────────────────┐  │
                    │  │  search_regulations (+ tenacity)   │  │
                    │  │  lookup_regulation                 │  │
                    │  │  check_compliance                  │  │
                    │  │  generate_audit_report (+ PDF)     │  │
                    │  │  add_to_knowledge_graph            │  │
                    │  │  query_knowledge_graph             │  │
                    │  │  detect_kg_violations              │  │
                    │  └───────────────────────────────────┘  │
                    │       │                                   │
                    │  ┌────▼─────────┐  ┌──────────────────┐ │
                    │  │ HITL Gate-   │  │ SqliteSaver      │ │
                    │  │ keeper Node  │  │ (persistent)     │ │
                    │  └──────────────┘  └──────────────────┘ │
                    └────────────────┬────────────────────────┘
                                     │
                    ┌────────────────▼────────────────────────┐
                    │          Data & Storage Layer            │
                    │                                          │
                    │  ChromaDB        NetworkX    SQLite      │
                    │  (vector RAG)    (KG store)  (checkpts)  │
                    │  + Reranker      + Violations + Traces   │
                    └─────────────────────────────────────────┘
```

---

## ✨ Key Features

### 🤖 Multi-Agent System (LangGraph)
- **Auditor Agent** — Primary compliance analysis with tool-calling
- **Critic Agent** — Independent review for hallucination detection
- **HITL Gatekeeper** — Human-in-the-loop interrupt for ambiguous clauses
- **SqliteSaver** — Persistent conversation state across restarts

### 📚 Advanced RAG Pipeline
- **ChromaDB PersistentClient** — Vector store that survives restarts
- **SentenceTransformer (`all-MiniLM-L6-v2`)** — Explicit, reproducible embeddings
- **Cross-Encoder Reranking** — Two-stage retrieval (bi-encoder recall → cross-encoder precision)
- **Multi-Document RAG** — Upload PDF/DOCX/TXT → chunk → embed → search with source citations
- **Semantic Caching** — Deduplicate similar queries with cosine similarity > 0.92

### 🔍 Knowledge Graph (NetworkX)
- **Entity-Relationship Extraction** — LLM-powered triplet extraction from policies
- **Graph-RAG** — Combine vector search with graph traversal for enriched context
- **Violation Detection** — Automated conflict detection (REQUIRES vs PROHIBITS paths)

### 🌐 REST API (FastAPI)
- `POST /api/v1/audit` — Run compliance audits with trace IDs
- `POST /api/v1/search` — Semantic search with optional reranking
- `POST /api/v1/documents` — Upload documents for RAG ingestion
- `GET /api/v1/knowledge-graph/stats` — Knowledge graph analytics
- `GET /api/v1/health` — Health check with dependency status
- Auto-generated **OpenAPI/Swagger** docs at `/docs`

### 📊 Observability & Tracing
- **Distributed Trace IDs** (`trc_*`) propagated through entire request lifecycle
- **Structured JSON Logging** to `./logs/audit_trail.jsonl`
- **Performance Metrics** — Latency per component, tool call counts, cache hit rate
- **`@trace` Decorator** — One-line instrumentation for any function

### 📄 PDF Report Generation
- Professional **downloadable PDF audit reports**
- Color-coded risk matrix (🔴 Critical → 🟢 Low)
- Executive Summary, Findings Table, Recommendations

### 🔧 Production Patterns
- **Tenacity** retry with exponential backoff + jitter
- **Pydantic** request/response validation
- **CORS** middleware for cross-origin requests
- **Docker Compose** with Ollama + FastAPI + Streamlit

---

## 📋 Supported Compliance Frameworks

| Framework      | Coverage |
|---------------|----------|
| **GDPR**       | 10 key articles (consent, breach notification, DPIA, erasure…) |
| **SOC 2**      | 10 Trust Service Criteria (CC1–CC9, availability…) |
| **HIPAA**      | 5 major rules (Privacy, Security, Breach…) |
| **PCI-DSS**    | 7 core requirements (encryption, access, logging…) |
| **ISO 27001**  | 7 Annex A controls (policies, access, incidents…) |

---

## 🚀 Quick Start

### Prerequisites
- **Python ≥ 3.13**
- **Ollama** — [Download & install](https://ollama.com/download)

### Setup

```bash
# 1. Start Ollama
ollama serve

# 2. Pull a tool-calling model
ollama pull llama3.1:8b

# 3. Create & activate virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS/Linux

# 4. Install dependencies
pip install -r requirements.txt

# 5a. Run the REST API
python -m uvicorn api.server:app --reload

# 5b. Run the Streamlit UI
streamlit run app.py

# 5c. Run the CLI
python main.py
```

### Docker (Alternative)

```bash
docker-compose up --build
# API:       http://localhost:8000/docs
# Streamlit: http://localhost:8501
```

---

## 🔗 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/api/v1/health` | Health check with dependency status |
| `POST` | `/api/v1/audit` | Run a compliance audit |
| `POST` | `/api/v1/search` | Semantic search + reranking |
| `POST` | `/api/v1/documents` | Upload documents for RAG |
| `GET`  | `/api/v1/documents` | List ingested documents |
| `POST` | `/api/v1/knowledge-graph/query` | Query KG neighborhood |
| `GET`  | `/api/v1/knowledge-graph/stats` | KG statistics |
| `GET`  | `/api/v1/knowledge-graph/violations` | Detect compliance violations |

---

## 📁 Project Structure

```
compliance-audit-agent/
├── agent.py                    # LangGraph multi-agent graph
├── tools.py                    # LangChain tool definitions
├── config.py                   # Centralized configuration
├── regulations.py              # Built-in regulatory knowledge base
├── vector_store.py             # ChromaDB persistent vector store
├── kg_store.py                 # NetworkX knowledge graph
├── app.py                      # Streamlit Web UI
├── main.py                     # CLI entry point
├── api/
│   ├── server.py               # FastAPI app + middleware
│   ├── schemas.py              # Pydantic request/response models
│   └── routes/
│       ├── audit.py            # POST /api/v1/audit
│       ├── search.py           # POST /api/v1/search
│       ├── documents.py        # Document upload/list
│       ├── knowledge_graph.py  # KG query/stats/violations
│       └── health.py           # Health check
├── rag/
│   ├── reranker.py             # Cross-encoder reranking
│   ├── document_ingestor.py    # PDF/DOCX/TXT ingestion pipeline
│   └── cache.py                # Semantic caching layer
├── observability/
│   ├── tracing.py              # @trace decorator + structured logging
│   └── metrics.py              # Performance metrics collector
├── reports/
│   └── pdf_generator.py        # Professional PDF report generator
├── tests/
│   ├── conftest.py             # Shared fixtures
│   ├── test_rag_pipeline.py    # Vector store, reranker, cache tests
│   └── test_api_and_features.py# API endpoint + feature tests
├── Dockerfile                  # Multi-stage container build
├── docker-compose.yml          # App + Ollama orchestration
├── requirements.txt            # Python dependencies
├── pytest.ini                  # Test configuration
├── .env.example                # Environment template
└── README.md
```

---

## 🧪 Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=. --cov-report=term-missing

# Run only fast unit tests
pytest tests/ -v -m "not slow and not integration"
```

---

## ⚙️ Configuration

All settings are centralized in `config.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `OLLAMA_MODEL` | `qwen2.5:0.5b` | LLM model for inference |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | SentenceTransformer for embeddings |
| `RERANKER_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Cross-encoder for reranking |
| `CACHE_SIMILARITY_THRESHOLD` | `0.92` | Semantic cache hit threshold |
| `CACHE_TTL_SECONDS` | `3600` | Cache entry TTL (1 hour) |
| `CHUNK_SIZE` | `512` | Document chunking size |
| `SEARCH_RETRY_ATTEMPTS` | `3` | Tenacity max retries |

---

## 📄 License

This project is for educational and portfolio use. Consult qualified legal and compliance professionals for actual regulatory compliance decisions.
