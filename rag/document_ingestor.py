"""
Document ingestion pipeline for the Compliance Audit Agent.

Supports PDF, DOCX, and TXT file ingestion with configurable chunking.
Documents are stored in a *separate* ChromaDB collection (``uploaded_documents``)
so they don't mix with the built-in regulation embeddings.

Chunking uses LangChain's RecursiveCharacterTextSplitter for intelligent
boundary-aware splitting that preserves paragraph and sentence structure.
"""

import io
import logging
import os
import uuid
from typing import Optional

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from config import (
    CHROMA_PERSIST_DIR,
    EMBEDDING_MODEL,
    UPLOADED_DOCS_COLLECTION,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
)

logger = logging.getLogger(__name__)


class DocumentIngestor:
    """Ingests PDF, DOCX, and TXT documents into ChromaDB for RAG retrieval.

    Each document is chunked via ``RecursiveCharacterTextSplitter`` and stored
    in the ``uploaded_documents`` collection with rich metadata (source file,
    page number, chunk index, document type).

    Parameters
    ----------
    chunk_size : int
        Maximum character count per chunk.
    chunk_overlap : int
        Overlap (in characters) between consecutive chunks to preserve context.
    """

    def __init__(
        self,
        chunk_size: int = CHUNK_SIZE,
        chunk_overlap: int = CHUNK_OVERLAP,
        chroma_dir: Optional[str] = None,
    ):
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

        # Embedding function — same model as the regulation store for consistency
        self._embedding_fn = SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL
        )

        # Own PersistentClient pointing to the shared storage directory
        self._client = chromadb.PersistentClient(path=chroma_dir or CHROMA_PERSIST_DIR)

        self._collection = self._client.get_or_create_collection(
            name=UPLOADED_DOCS_COLLECTION,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "DocumentIngestor initialized (collection='%s', chunk_size=%d, overlap=%d).",
            UPLOADED_DOCS_COLLECTION,
            self._chunk_size,
            self._chunk_overlap,
        )

    # ──────────────────────────────────────────
    #  Text Extraction
    # ──────────────────────────────────────────

    def _extract_pdf_text(self, content: bytes) -> list[tuple[int, str]]:
        """Extract text from a PDF, returning a list of (page_number, text) tuples.

        Parameters
        ----------
        content : bytes
            Raw PDF file bytes.

        Returns
        -------
        list[tuple[int, str]]
            Each tuple is ``(1-based page number, page text)``.
        """
        try:
            from PyPDF2 import PdfReader
        except ImportError as exc:
            raise ImportError(
                "PyPDF2 is required for PDF ingestion. "
                "Install it with: pip install PyPDF2"
            ) from exc

        reader = PdfReader(io.BytesIO(content))
        pages: list[tuple[int, str]] = []
        for page_num, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                pages.append((page_num, text))
        logger.debug("Extracted text from %d PDF pages.", len(pages))
        return pages

    def _extract_docx_text(self, content: bytes) -> list[tuple[int, str]]:
        """Extract text from a DOCX file.

        DOCX does not have a native page concept, so text is returned as a
        single block with page_number=1.

        Parameters
        ----------
        content : bytes
            Raw DOCX file bytes.

        Returns
        -------
        list[tuple[int, str]]
            Single-element list: ``[(1, full_text)]``.
        """
        try:
            from docx import Document
        except ImportError as exc:
            raise ImportError(
                "python-docx is required for DOCX ingestion. "
                "Install it with: pip install python-docx"
            ) from exc

        doc = Document(io.BytesIO(content))
        full_text = "\n".join(
            paragraph.text for paragraph in doc.paragraphs if paragraph.text.strip()
        )
        logger.debug("Extracted %d characters from DOCX.", len(full_text))
        return [(1, full_text)] if full_text.strip() else []

    def _extract_txt_text(self, content: bytes) -> list[tuple[int, str]]:
        """Extract text from a plain text file.

        Parameters
        ----------
        content : bytes
            Raw file bytes (decoded as UTF-8 with error replacement).

        Returns
        -------
        list[tuple[int, str]]
            Single-element list: ``[(1, full_text)]``.
        """
        text = content.decode("utf-8", errors="replace")
        logger.debug("Read %d characters from TXT.", len(text))
        return [(1, text)] if text.strip() else []

    # ──────────────────────────────────────────
    #  Chunking
    # ──────────────────────────────────────────

    def _chunk_text(self, text: str) -> list[str]:
        """Split text into overlapping chunks using RecursiveCharacterTextSplitter.

        Parameters
        ----------
        text : str
            The full text to chunk.

        Returns
        -------
        list[str]
            List of text chunks.
        """
        try:
            from langchain_text_splitters import RecursiveCharacterTextSplitter
        except ImportError as exc:
            raise ImportError(
                "langchain-text-splitters is required for document chunking. "
                "Install it with: pip install langchain-text-splitters"
            ) from exc

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self._chunk_size,
            chunk_overlap=self._chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        chunks = splitter.split_text(text)
        return chunks

    # ──────────────────────────────────────────
    #  Ingestion Pipelines
    # ──────────────────────────────────────────

    def _detect_doc_type(self, filename: str) -> str:
        """Detect document type from filename extension.

        Parameters
        ----------
        filename : str
            Original filename with extension.

        Returns
        -------
        str
            One of ``'pdf'``, ``'docx'``, ``'txt'``.

        Raises
        ------
        ValueError
            If the extension is not supported.
        """
        ext = os.path.splitext(filename)[1].lower()
        type_map = {
            ".pdf": "pdf",
            ".docx": "docx",
            ".txt": "txt",
            ".text": "txt",
        }
        if ext not in type_map:
            raise ValueError(
                f"Unsupported file type '{ext}'. Supported: {list(type_map.keys())}"
            )
        return type_map[ext]

    def _extract_text(
        self, content: bytes, doc_type: str
    ) -> list[tuple[int, str]]:
        """Route to the correct text extractor based on document type.

        Parameters
        ----------
        content : bytes
            Raw file content.
        doc_type : str
            One of ``'pdf'``, ``'docx'``, ``'txt'``.

        Returns
        -------
        list[tuple[int, str]]
            List of ``(page_number, text)`` tuples.
        """
        extractors = {
            "pdf": self._extract_pdf_text,
            "docx": self._extract_docx_text,
            "txt": self._extract_txt_text,
        }
        extractor = extractors.get(doc_type)
        if extractor is None:
            raise ValueError(f"No extractor registered for doc_type='{doc_type}'.")
        return extractor(content)

    def _store_chunks(
        self,
        chunks: list[str],
        filename: str,
        doc_type: str,
        page_number: int,
        chunk_offset: int = 0,
    ) -> int:
        """Upsert text chunks into the ChromaDB collection with metadata.

        Parameters
        ----------
        chunks : list[str]
            Text chunks to store.
        filename : str
            Original source filename for metadata.
        doc_type : str
            Document type (``'pdf'``, ``'docx'``, ``'txt'``).
        page_number : int
            Page number the chunks originated from.
        chunk_offset : int
            Starting chunk index (used when accumulating across pages).

        Returns
        -------
        int
            Number of chunks stored.
        """
        if not chunks:
            return 0

        documents: list[str] = []
        metadatas: list[dict] = []
        ids: list[str] = []

        for idx, chunk_text in enumerate(chunks):
            chunk_index = chunk_offset + idx
            doc_id = f"{filename}::p{page_number}::c{chunk_index}::{uuid.uuid4().hex[:8]}"
            documents.append(chunk_text)
            metadatas.append({
                "source_file": filename,
                "page_number": page_number,
                "chunk_index": chunk_index,
                "doc_type": doc_type,
            })
            ids.append(doc_id)

        self._collection.upsert(
            documents=documents,
            metadatas=metadatas,
            ids=ids,
        )
        return len(documents)

    def ingest_file(self, file_path: str) -> int:
        """Ingest a document from the local filesystem.

        Reads the file, detects type from extension, extracts text,
        chunks it, and stores all chunks in ChromaDB.

        Parameters
        ----------
        file_path : str
            Absolute or relative path to the document.

        Returns
        -------
        int
            Total number of chunks indexed.

        Raises
        ------
        FileNotFoundError
            If the file does not exist.
        ValueError
            If the file type is unsupported.
        """
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        filename = os.path.basename(file_path)
        doc_type = self._detect_doc_type(filename)

        logger.info("Ingesting file '%s' (type=%s).", file_path, doc_type)

        with open(file_path, "rb") as fh:
            content = fh.read()

        return self._ingest_content(content, filename, doc_type)

    def ingest_bytes(self, content: bytes, filename: str, doc_type: str) -> int:
        """Ingest a document from raw bytes (e.g. API file upload).

        Parameters
        ----------
        content : bytes
            Raw file content.
        filename : str
            Original filename (used for metadata and type detection fallback).
        doc_type : str
            Document type: ``'pdf'``, ``'docx'``, or ``'txt'``.

        Returns
        -------
        int
            Total number of chunks indexed.

        Raises
        ------
        ValueError
            If ``doc_type`` is not supported.
        """
        if doc_type not in ("pdf", "docx", "txt"):
            raise ValueError(
                f"Unsupported doc_type='{doc_type}'. Must be 'pdf', 'docx', or 'txt'."
            )

        logger.info(
            "Ingesting %d bytes as '%s' (type=%s).",
            len(content),
            filename,
            doc_type,
        )
        return self._ingest_content(content, filename, doc_type)

    def _ingest_content(self, content: bytes, filename: str, doc_type: str) -> int:
        """Core ingestion logic shared by ``ingest_file`` and ``ingest_bytes``.

        Parameters
        ----------
        content : bytes
            Raw document bytes.
        filename : str
            Source filename for metadata.
        doc_type : str
            Document type string.

        Returns
        -------
        int
            Total chunks stored.
        """
        pages = self._extract_text(content, doc_type)
        if not pages:
            logger.warning("No text extracted from '%s'. Nothing to index.", filename)
            return 0

        total_chunks = 0
        chunk_offset = 0

        for page_number, page_text in pages:
            chunks = self._chunk_text(page_text)
            stored = self._store_chunks(
                chunks,
                filename=filename,
                doc_type=doc_type,
                page_number=page_number,
                chunk_offset=chunk_offset,
            )
            chunk_offset += len(chunks)
            total_chunks += stored

        logger.info(
            "Ingestion complete for '%s': %d pages → %d chunks indexed.",
            filename,
            len(pages),
            total_chunks,
        )
        return total_chunks

    def list_ingested_documents(self) -> list[dict]:
        """List all unique source documents with their chunk counts.

        Returns
        -------
        list[dict]
            Each dict has keys: ``source_file``, ``doc_type``, ``chunk_count``.
        """
        total = self._collection.count()
        if total == 0:
            return []

        # Fetch all metadata to aggregate by source_file
        all_data = self._collection.get(include=["metadatas"])
        doc_stats: dict[str, dict] = {}

        for meta in all_data["metadatas"]:
            source = meta.get("source_file", "unknown")
            if source not in doc_stats:
                doc_stats[source] = {
                    "source_file": source,
                    "doc_type": meta.get("doc_type", "unknown"),
                    "chunk_count": 0,
                }
            doc_stats[source]["chunk_count"] += 1

        result = list(doc_stats.values())
        logger.debug("Listed %d ingested documents.", len(result))
        return result

    def search(self, query: str, n_results: int = 5) -> list[dict]:
        """Search user-uploaded documents for semantic matches.

        Parameters
        ----------
        query : str
            Search query.
        n_results : int
            Number of results to retrieve.

        Returns
        -------
        list[dict]
            Matching chunks with source file, page number, text content, and score.
        """
        if self._collection.count() == 0:
            return []

        actual_n = min(n_results, self._collection.count())
        try:
            results = self._collection.query(
                query_texts=[query],
                n_results=actual_n,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            logger.error("Document search query failed: %s", exc)
            return []

        matches = []
        if results["ids"] and results["ids"][0]:
            for i in range(len(results["ids"][0])):
                doc_text = results["documents"][0][i]
                metadata = results["metadatas"][0][i]
                distance = results["distances"][0][i]
                similarity = 1.0 - (distance / 2.0)

                matches.append({
                    "source_file": metadata.get("source_file", "unknown"),
                    "page_number": metadata.get("page_number", 1),
                    "text": doc_text,
                    "similarity_score": round(similarity, 4),
                    "doc_type": metadata.get("doc_type", "txt"),
                })
        return matches



# ──────────────────────────────────────────────
#  Module-Level Singleton
# ──────────────────────────────────────────────
_ingestor: Optional[DocumentIngestor] = None


def get_ingestor() -> DocumentIngestor:
    """Get or create the global document ingestor singleton.

    Returns
    -------
    DocumentIngestor
        Lazily-initialized ingestor instance.
    """
    global _ingestor
    if _ingestor is None:
        logger.info("Initializing document ingestor singleton.")
        _ingestor = DocumentIngestor()
    return _ingestor
