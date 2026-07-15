"""
RAG (Retrieval-Augmented Generation) modules for the Compliance Audit Agent.

Provides:
- CrossEncoderReranker: Two-stage retrieval reranking with cross-encoder models
- DocumentIngestor: Multi-format document ingestion pipeline (PDF/DOCX/TXT)
- SemanticCache: Semantic similarity-based query caching layer
"""

from rag.reranker import CrossEncoderReranker, get_reranker
from rag.document_ingestor import DocumentIngestor, get_ingestor
from rag.cache import SemanticCache, get_cache

__all__ = [
    "CrossEncoderReranker",
    "get_reranker",
    "DocumentIngestor",
    "get_ingestor",
    "SemanticCache",
    "get_cache",
]
