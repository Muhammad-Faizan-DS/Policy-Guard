"""
Cross-encoder reranker for two-stage retrieval.

Stage 1 (bi-encoder): Fast approximate retrieval via ChromaDB semantic search.
Stage 2 (cross-encoder): Precise relevance scoring of top candidates.

The cross-encoder jointly encodes (query, document) pairs, producing far more
accurate relevance scores than cosine similarity alone — at the cost of being
too slow for full-corpus search, hence the two-stage design.
"""

import logging
from typing import Optional

from config import RERANKER_MODEL, RERANKER_TOP_K

logger = logging.getLogger(__name__)


class CrossEncoderReranker:
    """Reranks retrieval candidates using a cross-encoder model.

    The cross-encoder scores each (query, candidate_text) pair jointly,
    producing higher-quality relevance rankings than bi-encoder cosine
    similarity alone.

    Parameters
    ----------
    model_name : str
        HuggingFace model identifier for the cross-encoder.
    top_k : int
        Number of top results to return after reranking.
    """

    def __init__(
        self,
        model_name: str = RERANKER_MODEL,
        top_k: int = RERANKER_TOP_K,
    ):
        self._model_name = model_name
        self._top_k = top_k
        self._model = None
        self._available = False

        self._load_model()

    def _load_model(self) -> None:
        """Attempt to load the cross-encoder model with graceful fallback."""
        try:
            from sentence_transformers import CrossEncoder

            logger.info("Loading cross-encoder model: %s", self._model_name)
            self._model = CrossEncoder(self._model_name)
            self._available = True
            logger.info("Cross-encoder model loaded successfully.")
        except Exception as exc:
            logger.warning(
                "Failed to load cross-encoder model '%s': %s. "
                "Reranking will be bypassed — candidates returned unchanged.",
                self._model_name,
                exc,
            )
            self._available = False

    @property
    def is_available(self) -> bool:
        """Whether the cross-encoder model is loaded and usable."""
        return self._available

    def rerank(
        self,
        query: str,
        candidates: list[dict],
        text_key: str = "summary",
        top_k: int | None = None,
    ) -> list[dict]:
        """Score and rerank candidate documents against a query.

        Parameters
        ----------
        query : str
            The user query to rank candidates against.
        candidates : list[dict]
            ChromaDB result dicts, each containing at least `text_key` and
            typically 'framework', 'section', 'title', 'similarity_score'.
        text_key : str
            Key in each candidate dict whose value is used as the document
            text for cross-encoder scoring. Defaults to ``'summary'``.

        Returns
        -------
        list[dict]
            Top-k candidates sorted by descending ``rerank_score``.
            Each dict is augmented with a ``rerank_score`` float field.
            If the model is unavailable, candidates are returned unchanged
            (capped to ``top_k``).
        """
        limit = top_k if top_k is not None else self._top_k
        if limit < 1:
            raise ValueError("top_k must be positive")
        if not candidates:
            logger.debug("Rerank called with empty candidate list.")
            return []

        # Graceful fallback — return as-is if model didn't load
        if not self._available:
            logger.warning(
                "Cross-encoder unavailable; returning top %d candidates unranked.",
                self._top_k,
            )
            return candidates[:limit]

        # Build (query, document_text) pairs for joint scoring
        pairs: list[list[str]] = []
        for candidate in candidates:
            text = candidate.get(text_key, "")
            if not text:
                logger.debug(
                    "Candidate missing '%s' key — using empty string for scoring.",
                    text_key,
                )
            pairs.append([query, text])

        try:
            scores = self._model.predict(pairs)
        except Exception as exc:
            logger.error(
                "Cross-encoder prediction failed: %s. "
                "Returning candidates unranked.",
                exc,
            )
            return candidates[:limit]

        # Attach scores and sort descending
        scored_candidates = []
        for candidate, score in zip(candidates, scores):
            enriched = dict(candidate)
            enriched["rerank_score"] = float(score)
            scored_candidates.append(enriched)

        scored_candidates.sort(key=lambda c: c["rerank_score"], reverse=True)

        top_results = scored_candidates[:limit]
        logger.info(
            "Reranked %d candidates → top %d (best score: %.4f, worst: %.4f).",
            len(candidates),
            len(top_results),
            top_results[0]["rerank_score"] if top_results else 0.0,
            top_results[-1]["rerank_score"] if top_results else 0.0,
        )
        return top_results


# ──────────────────────────────────────────────
#  Module-Level Singleton
# ──────────────────────────────────────────────
_reranker: Optional[CrossEncoderReranker] = None


def get_reranker() -> CrossEncoderReranker:
    """Get or create the global cross-encoder reranker singleton.

    Returns
    -------
    CrossEncoderReranker
        Lazily-initialized reranker instance.
    """
    global _reranker
    if _reranker is None:
        logger.info("Initializing cross-encoder reranker singleton.")
        _reranker = CrossEncoderReranker()
    return _reranker
