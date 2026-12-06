"""Read-only compatibility for pre-PolicyGuard uploads, never trusted citations."""
from pathlib import Path
from config import CHROMA_PERSIST_DIR, UPLOADED_DOCS_COLLECTION, EMBEDDING_MODEL


def _collection():
    if not (Path(CHROMA_PERSIST_DIR) / "chroma.sqlite3").exists():
        return None
    import chromadb
    client = chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)
    if UPLOADED_DOCS_COLLECTION not in [c.name for c in client.list_collections()]:
        return None
    return client.get_collection(UPLOADED_DOCS_COLLECTION, embedding_function=None)


def list_legacy_documents():
    collection = _collection()
    if collection is None:
        return []
    stats = {}
    for meta in collection.get(include=["metadatas"])["metadatas"]:
        filename = meta.get("source_file", "unknown")
        stats[filename] = stats.get(filename, 0) + 1
    return [{"source_file": name, "chunk_count": count, "provenance": "legacy_unversioned"}
            for name, count in stats.items()]


def search_legacy_documents(query: str, n_results=5):
    collection = _collection()
    if collection is None or not collection.count():
        return []
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    embed = SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL)
    result = collection.query(query_embeddings=embed([query]), n_results=min(n_results, collection.count()),
                              include=["documents", "metadatas", "distances"])
    return [{"source_file": meta.get("source_file", "unknown"), "page_number": meta.get("page_number"),
             "text": text, "similarity_score": round(1 - dist, 6), "provenance": "legacy_unversioned",
             "notice": "Legacy chunk: original/version/offset unavailable; re-upload the original for citation validation."}
            for meta, text, dist in zip(result["metadatas"][0], result["documents"][0], result["distances"][0])]
