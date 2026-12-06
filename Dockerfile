# ──────────────────────────────────────────────
#  Dockerfile — Compliance Audit Agent (Streamlit UI)
#
#  Design notes:
#  - Runs as a non-root user (UID 1000) — good practice on any host.
#  - All runtime writes (ChromaDB, LangGraph checkpoints, logs, KG file,
#    uploads, generated PDFs, model caches) go to /tmp via the env vars read
#    in config.py, so the image also works on hosts where the app directory
#    is mounted read-only.
#  - /tmp starts empty in a fresh container. The vector store self-heals:
#    app.py's startup warm-up calls get_vector_store(), which sees an empty
#    collection and indexes the built-in REGULATIONS corpus from
#    regulations.py (shipped inside the image). No external data needed.
#
#  Build & run:
#    docker build -t compliance-agent .
#    docker run -p 8501:8501 -e LLM_PROVIDER=gemini -e GOOGLE_API_KEY=... compliance-agent
# ──────────────────────────────────────────────
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# System dependencies (gcc for any wheel that must compile)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Non-root runtime user
RUN useradd -m -u 1000 user

WORKDIR /app

# Dependencies first, so source edits don't invalidate the pip layer
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application source
COPY --chown=user . .

# ── Runtime-writable locations ──
# Model caches: HF hub (embedding + reranker downloads) and anything that
# defaults to ~/.cache (torch, sentence-transformers).
ENV HF_HOME=/tmp/hf_cache \
    XDG_CACHE_HOME=/tmp/hf_cache
# App data paths, read by config.py (each falls back to the local path when
# the env var is unset, so non-Docker runs are unaffected).
ENV CHROMA_DIR=/tmp/chroma_db \
    POLICYGUARD_DATA_DIR=/tmp/policyguard_data \
    CHECKPOINT_DB=/tmp/checkpoints.db \
    LOG_DIR=/tmp/logs \
    KG_FILE=/tmp/knowledge_graph.json \
    UPLOAD_DIR=/tmp/uploads \
    REPORTS_DIR=/tmp/reports_output

RUN mkdir -p /tmp/hf_cache /tmp/chroma_db /tmp/logs /tmp/uploads /tmp/reports_output \
    && chmod 777 /tmp/hf_cache /tmp/chroma_db /tmp/logs /tmp/uploads /tmp/reports_output

USER user

EXPOSE 8501

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
