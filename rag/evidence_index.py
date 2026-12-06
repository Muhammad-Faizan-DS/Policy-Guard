"""Explicit embeddings and immutable-scope retrieval. No answer caching."""
import json
import threading
from importlib.metadata import version
import chromadb
from config import EVIDENCE_EMBEDDING_MODEL, EVIDENCE_EMBEDDING_REVISION
from storage.evidence import digest, EvidenceRepository

_models = {}
_model_lock = threading.Lock()


class CachedEmbedder:
    def __init__(self, repository: EvidenceRepository):
        self.repository = repository
        self.identity = f"{EVIDENCE_EMBEDDING_MODEL}@{EVIDENCE_EMBEDDING_REVISION}:st-{version('sentence-transformers')}:normalized-cpu-v1"
        self.hits = self.misses = 0

    def encode(self, texts: list[str], profile: str) -> list[list[float]]:
        keys = [digest(self.identity + profile + text) for text in texts]
        values = [self.repository.cache_get("embeddings", key) for key in keys]
        self.hits += sum(v is not None for v in values)
        missing = {key: text for key, text, value in zip(keys, texts, values) if value is None}
        if missing:
            with _model_lock:
                if self.identity not in _models:
                    from sentence_transformers import SentenceTransformer
                    _models[self.identity] = SentenceTransformer(EVIDENCE_EMBEDDING_MODEL,
                        revision=EVIDENCE_EMBEDDING_REVISION, device="cpu")
                encoded = _models[self.identity].encode(list(missing.values()), normalize_embeddings=True,
                                                        show_progress_bar=False).tolist()
            for key, value in zip(missing, encoded):
                self.repository.cache_put("embeddings", key, value)
            self.misses += len(missing)
        return [value if value is not None else self.repository.cache_get("embeddings", key)
                for key, value in zip(keys, values)]


class EvidenceIndex:
    def __init__(self, repository: EvidenceRepository, kind: str, profile: str, embedder=None):
        self.repository = repository
        self.embedder = embedder or CachedEmbedder(repository)
        self.profile = profile
        self.identity = digest(self.embedder.identity + profile + kind)
        self.client = chromadb.PersistentClient(path=str(repository.root / "vectors"))
        self.collection = self.client.get_or_create_collection(
            f"pg_{kind}_{self.identity[:16]}", embedding_function=None, metadata={"hnsw:space": "cosine"})
        self.cache_hits = self.cache_misses = 0

    def ensure(self, spans: list[dict]):
        ids = [s["chunk_id"] for s in spans]
        if not ids:
            return
        present = set(self.collection.get(ids=ids, include=[])["ids"])
        missing = [s for s in spans if s["chunk_id"] not in present]
        if not missing:
            return
        for start in range(0, len(missing), 64):
            batch = missing[start:start+64]
            vectors = self.embedder.encode([s["text"] for s in batch], self.profile)
            self.collection.upsert(ids=[s["chunk_id"] for s in batch],
                embeddings=vectors, documents=[s["text"] for s in batch],
                metadatas=[{"version_id": s["version_id"], "source_id": s["source_id"]} for s in batch])

    def search(self, query: str, spans: list[dict], scope: dict, n_results: int):
        self.ensure(spans)
        if not spans:
            return []
        revision = digest(json.dumps([(s["chunk_id"], digest(s["text"])) for s in spans]))
        key = digest(json.dumps({"query": query, "scope": scope, "n": n_results,
                                "index": self.identity, "revision": revision}, sort_keys=True))
        cached = self.repository.cache_get("retrieval", key)
        by_id = {s["chunk_id"]: s for s in spans}
        if cached is not None and all(row["chunk_id"] in by_id for row in cached):
            self.cache_hits += 1
            return [{**by_id[row["chunk_id"]], "similarity_score": row["similarity_score"]} for row in cached]
        self.cache_misses += 1
        version_ids = sorted({s["version_id"] for s in spans})
        where = {"version_id": version_ids[0]} if len(version_ids) == 1 else {"version_id": {"$in": version_ids}}
        result = self.collection.query(query_embeddings=self.embedder.encode([query], "query-v1"),
            where=where, n_results=min(n_results, len(spans)), include=["distances"])
        rows = [{"chunk_id": id_, "similarity_score": round(1.0-distance, 6)}
                for id_, distance in zip(result["ids"][0], result["distances"][0]) if id_ in by_id]
        self.repository.cache_put("retrieval", key, rows)
        return [{**by_id[row["chunk_id"]], "similarity_score": row["similarity_score"]} for row in rows]

    def metrics(self):
        return {"retrieval_cache_hits": self.cache_hits, "retrieval_cache_misses": self.cache_misses,
                "embedding_cache_hits": self.embedder.hits, "embedding_cache_misses": self.embedder.misses}

    def status(self, spans):
        ids = [s.chunk_id for s in spans]
        present = self.collection.get(ids=ids, include=[])["ids"] if ids else []
        return "INDEXED" if ids and len(present) == len(ids) else "PRESERVED_NOT_INDEXED"
