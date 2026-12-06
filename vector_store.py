"""
Persistent vector store for semantic RAG search over compliance regulations.

Uses:
- ChromaDB PersistentClient for durable storage (survives restarts)
- SentenceTransformer embedding model (explicitly declared, reproducible)
- Idempotent indexing — re-runs don't duplicate documents
"""

import logging
from typing import Optional

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from config import CHROMA_PERSIST_DIR, EMBEDDING_MODEL, CHROMA_COLLECTION_NAME, RERANKER_INITIAL_CANDIDATES

logger = logging.getLogger(__name__)


class ComplianceVectorStore:
    """Persistent vector store for compliance regulation search.

    Parameters
    ----------
    persist_dir : str
        Directory for ChromaDB persistent storage.
    model_name : str
        SentenceTransformer model name for embeddings.
    collection_name : str
        Name of the ChromaDB collection.
    """

    def __init__(
        self,
        persist_dir: str = CHROMA_PERSIST_DIR,
        model_name: str = EMBEDDING_MODEL,
        collection_name: str = CHROMA_COLLECTION_NAME,
    ):
        self._persist_dir = persist_dir
        self._model_name = model_name
        self._collection_name = collection_name

        # Explicit embedding function — no silent defaults
        self._embedding_fn = SentenceTransformerEmbeddingFunction(
            model_name=self._model_name
        )

        # Persistent client — data survives process restarts
        self._client = chromadb.PersistentClient(path=self._persist_dir)

        self._collection = self._client.get_or_create_collection(
            name=self._collection_name,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

    @property
    def count(self) -> int:
        """Number of documents currently indexed."""
        return self._collection.count()

    def index_regulations(self, regulations: dict) -> int:
        """Index all regulations into the vector store.

        Uses composite IDs (framework::section) for idempotency —
        calling this multiple times will NOT create duplicate documents.

        Parameters
        ----------
        regulations : dict
            The REGULATIONS dict from regulations.py.
            Structure: {framework: {section: {"title": ..., "summary": ...}}}

        Returns
        -------
        int
            Number of documents added (0 if already indexed).
        """
        documents = []
        metadatas = []
        ids = []

        for framework, sections in regulations.items():
            for section_id, info in sections.items():
                doc_id = f"{framework}::{section_id}"
                # Combine all searchable text into the document
                doc_text = (
                    f"{framework} — {section_id}: {info['title']}\n\n"
                    f"{info['summary']}"
                )
                documents.append(doc_text)
                metadatas.append({
                    "framework": framework,
                    "section": section_id,
                    "title": info["title"],
                })
                ids.append(doc_id)

        if not documents:
            return 0

        # Upsert for idempotency — won't duplicate on re-runs
        self._collection.upsert(
            documents=documents,
            metadatas=metadatas,
            ids=ids,
        )
        logger.info(
            "Indexed %d regulation documents into '%s' (model: %s)",
            len(documents),
            self._collection_name,
            self._model_name,
        )
        return len(documents)

    def semantic_search(
        self, query: str, n_results: int = 5, rerank: bool = True
    ) -> list[dict]:
        """Perform semantic similarity search over indexed regulations.

        Parameters
        ----------
        query : str
            Free-text query (embedded using the same model).
        n_results : int
            Maximum number of results to return.
        rerank : bool
            Whether to use cross-encoder reranking.

        Returns
        -------
        list[dict]
            Matching regulations with framework, section, title, summary,
            and similarity_score.
        """
        if self._collection.count() == 0:
            return []

        # Retrieve more candidates if rerank is requested
        retrieve_count = RERANKER_INITIAL_CANDIDATES if rerank else n_results
        actual_n = min(retrieve_count, self._collection.count())

        results = self._collection.query(
            query_texts=[query],
            n_results=actual_n,
            include=["documents", "metadatas", "distances"],
        )

        matches = []
        if results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                metadata = results["metadatas"][0][i]
                distance = results["distances"][0][i]
                document = results["documents"][0][i]

                # ChromaDB cosine distance: 0 = identical, 2 = opposite
                # Convert to similarity score: 1 - (distance / 2)
                similarity = 1.0 - (distance / 2.0)

                # Extract summary from document text (after the header line)
                parts = document.split("\n\n", 1)
                summary = parts[1] if len(parts) > 1 else document

                matches.append({
                    "framework": metadata.get("framework", ""),
                    "section": metadata.get("section", ""),
                    "title": metadata.get("title", ""),
                    "summary": summary,
                    "provenance": "legacy_explanatory_summary",
                    "similarity_score": round(similarity, 4),
                })

        # Apply Cross-Encoder Reranking
        if rerank and matches:
            try:
                from rag.reranker import get_reranker
                reranker = get_reranker()
                if reranker.is_available:
                    matches = reranker.rerank(query, matches, text_key="summary", top_k=n_results)
                else:
                    logger.debug("Cross-encoder reranker unavailable, returning bi-encoder results.")
            except Exception as exc:
                logger.warning("Reranking failed in vector store search: %s", exc)

        return matches[:n_results]



# ──────────────────────────────────────────────
#  Module-Level Singleton
# ──────────────────────────────────────────────
_vector_store: Optional[ComplianceVectorStore] = None


def get_vector_store() -> ComplianceVectorStore:
    """Get or create the global vector store singleton.

    Lazily initializes and indexes regulations on first access.
    """
    global _vector_store
    if _vector_store is None:
        _vector_store = ComplianceVectorStore()
        # Auto-index if empty (first run)
        if _vector_store.count == 0:
            from regulations import REGULATIONS
            count = _vector_store.index_regulations(REGULATIONS)
            logger.info("First-run indexing complete: %d documents.", count)
    return _vector_store
