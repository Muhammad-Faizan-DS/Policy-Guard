"""
Semantic caching layer for the Compliance Audit Agent.

Uses ChromaDB as a vector-similarity cache: incoming queries are compared
against previously cached queries via cosine similarity. If a sufficiently
similar query is found (above the configurable threshold), the cached response
is returned — avoiding redundant LLM calls and regulation lookups.

Cache entries are time-limited (TTL) and can be bulk-invalidated.
"""

import json
import logging
import time
import uuid
from typing import Optional

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from config import (
    CHROMA_PERSIST_DIR,
    EMBEDDING_MODEL,
    CACHE_COLLECTION_NAME,
    CACHE_SIMILARITY_THRESHOLD,
    CACHE_TTL_SECONDS,
)

logger = logging.getLogger(__name__)


class SemanticCache:
    """Semantic similarity-based query cache backed by ChromaDB.

    Queries are embedded and compared against cached entries. If a match
    exceeds the similarity threshold, the cached response is returned
    directly — dramatically reducing latency for repeated or paraphrased
    questions.

    Parameters
    ----------
    similarity_threshold : float
        Minimum cosine similarity (0–1) for a cache hit. Higher values
        require near-exact matches; lower values are more permissive.
    ttl_seconds : int
        Time-to-live for cache entries in seconds. Entries older than this
        are eligible for removal via ``invalidate()``.
    """

    def __init__(
        self,
        similarity_threshold: float = CACHE_SIMILARITY_THRESHOLD,
        ttl_seconds: int = CACHE_TTL_SECONDS,
        chroma_dir: Optional[str] = None,
    ):
        self._similarity_threshold = similarity_threshold
        self._ttl_seconds = ttl_seconds

        # Hit/miss counters for observability
        self._hit_count: int = 0
        self._miss_count: int = 0

        # Embedding function — same model as regulation and document stores
        self._embedding_fn = SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL
        )

        # Own PersistentClient pointing to the shared storage directory
        self._client = chromadb.PersistentClient(path=chroma_dir or CHROMA_PERSIST_DIR)

        self._collection = self._client.get_or_create_collection(
            name=CACHE_COLLECTION_NAME,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "SemanticCache initialized (collection='%s', threshold=%.2f, ttl=%ds).",
            CACHE_COLLECTION_NAME,
            self._similarity_threshold,
            self._ttl_seconds,
        )

    def get(self, query: str) -> Optional[dict]:
        """Look up a semantically similar cached response.

        Parameters
        ----------
        query : str
            The user query to look up.

        Returns
        -------
        Optional[dict]
            A dict with keys ``query`` (original cached query), ``response``,
            ``metadata``, and ``similarity_score`` on hit; ``None`` on miss.
        """
        if self._collection.count() == 0:
            logger.debug("Cache is empty — miss.")
            self._miss_count += 1
            return None

        try:
            results = self._collection.query(
                query_texts=[query],
                n_results=1,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            logger.error("Cache lookup failed: %s", exc)
            self._miss_count += 1
            return None

        # No results at all
        if not results["ids"] or not results["ids"][0]:
            self._miss_count += 1
            return None

        distance = results["distances"][0][0]
        # ChromaDB cosine distance: 0 = identical, 2 = opposite
        similarity = 1.0 - (distance / 2.0)

        if similarity < self._similarity_threshold:
            logger.debug(
                "Cache miss (similarity=%.4f < threshold=%.4f).",
                similarity,
                self._similarity_threshold,
            )
            self._miss_count += 1
            return None

        metadata = results["metadatas"][0][0]

        # Check TTL — treat expired entries as misses
        cached_at = metadata.get("cached_at", 0)
        age_seconds = time.time() - cached_at
        if age_seconds > self._ttl_seconds:
            logger.debug(
                "Cache entry expired (age=%.0fs > ttl=%ds). Treating as miss.",
                age_seconds,
                self._ttl_seconds,
            )
            self._miss_count += 1
            return None

        self._hit_count += 1

        # Deserialize user metadata if present
        extra_metadata = {}
        raw_meta = metadata.get("user_metadata")
        if raw_meta:
            try:
                extra_metadata = json.loads(raw_meta)
            except (json.JSONDecodeError, TypeError):
                logger.debug("Could not deserialize user_metadata; using empty dict.")

        cached_response = {
            "query": metadata.get("original_query", ""),
            "response": metadata.get("response", ""),
            "metadata": extra_metadata,
            "similarity_score": round(similarity, 4),
        }

        logger.info(
            "Cache HIT (similarity=%.4f, age=%.0fs).",
            similarity,
            age_seconds,
        )
        return cached_response

    def put(
        self,
        query: str,
        response: str,
        metadata: Optional[dict] = None,
    ) -> None:
        """Store a query–response pair in the cache.

        Parameters
        ----------
        query : str
            The original user query (used as the embedding document).
        response : str
            The generated response to cache.
        metadata : dict, optional
            Arbitrary metadata to attach (serialized as JSON string in
            ChromaDB metadata).
        """
        doc_id = f"cache::{uuid.uuid4().hex}"

        cache_metadata: dict = {
            "original_query": query,
            "response": response,
            "cached_at": time.time(),
        }

        if metadata:
            cache_metadata["user_metadata"] = json.dumps(metadata)

        try:
            self._collection.upsert(
                documents=[query],
                metadatas=[cache_metadata],
                ids=[doc_id],
            )
            logger.info("Cached response for query (id=%s).", doc_id)
        except Exception as exc:
            logger.error("Failed to store cache entry: %s", exc)

    def invalidate(self) -> int:
        """Remove all cache entries that have exceeded the TTL.

        Returns
        -------
        int
            Number of entries removed.
        """
        total = self._collection.count()
        if total == 0:
            logger.debug("Cache is empty — nothing to invalidate.")
            return 0

        try:
            all_data = self._collection.get(include=["metadatas"])
        except Exception as exc:
            logger.error("Failed to read cache for invalidation: %s", exc)
            return 0

        cutoff = time.time() - self._ttl_seconds
        expired_ids: list[str] = []

        for doc_id, meta in zip(all_data["ids"], all_data["metadatas"]):
            cached_at = meta.get("cached_at", 0)
            if cached_at < cutoff:
                expired_ids.append(doc_id)

        if expired_ids:
            self._collection.delete(ids=expired_ids)
            logger.info(
                "Invalidated %d expired cache entries (of %d total).",
                len(expired_ids),
                total,
            )
        else:
            logger.debug("No expired cache entries found.")

        return len(expired_ids)

    def stats(self) -> dict:
        """Return cache performance statistics.

        Returns
        -------
        dict
            Keys: ``hit_count``, ``miss_count``, ``hit_rate``, ``total_entries``.
        """
        total_requests = self._hit_count + self._miss_count
        hit_rate = (
            round(self._hit_count / total_requests, 4) if total_requests > 0 else 0.0
        )

        stats_dict = {
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
            "hit_rate": hit_rate,
            "total_entries": self._collection.count(),
        }
        logger.debug("Cache stats: %s", stats_dict)
        return stats_dict


# ──────────────────────────────────────────────
#  Module-Level Singleton
# ──────────────────────────────────────────────
_cache: Optional[SemanticCache] = None


def get_cache() -> SemanticCache:
    """Get or create the global semantic cache singleton.

    Returns
    -------
    SemanticCache
        Lazily-initialized cache instance.
    """
    global _cache
    if _cache is None:
        logger.info("Initializing semantic cache singleton.")
        _cache = SemanticCache()
    return _cache
