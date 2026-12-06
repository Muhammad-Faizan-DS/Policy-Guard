"""Local MiniLM/Chroma primitives. Callers must resolve scopes from authorized SQL."""
from dataclasses import dataclass
from functools import cached_property, lru_cache
import hashlib
import os
from pathlib import Path
from uuid import UUID, uuid5

from .parsing import Section
from .settings import ROOT

MODEL_DIRECTORY = ROOT / ".runtime-v3/models/all-MiniLM-L6-v2/onnx"
EMBEDDING_VERSION = "all-MiniLM-L6-v2-onnx:mean-normalized:256"


class RetrievalFailure(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def worker_encoder():
    """Reuse model weights in this worker while the installed files match."""
    try:
        files = [(MODEL_DIRECTORY / name).stat() for name in ("model.onnx", "tokenizer.json")]
    except FileNotFoundError:
        raise RetrievalFailure("embedding_model_not_installed") from None
    return _installed_encoder(MODEL_DIRECTORY, tuple((f.st_ino, f.st_size, f.st_mtime_ns) for f in files))


@lru_cache(maxsize=1)
def _installed_encoder(directory, file_versions):
    return LocalMiniLM(directory)


def file_hash(path):
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024*1024), b""):
            result.update(block)
    return result.hexdigest()


class LocalMiniLM:
    """No network or implicit downloads. Cached weights are a setup prerequisite."""
    def __init__(self, directory=MODEL_DIRECTORY):
        self.directory = Path(directory)
        if not all((self.directory/name).is_file() for name in ("model.onnx", "tokenizer.json")):
            raise RetrievalFailure("embedding_model_not_installed")

    @cached_property
    def fingerprint(self):
        return hashlib.sha256((EMBEDDING_VERSION + file_hash(self.directory/"model.onnx") +
            file_hash(self.directory/"tokenizer.json")).encode()).hexdigest()

    @cached_property
    def tokenizer(self):
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file(str(self.directory/"tokenizer.json"))
        tokenizer.no_truncation()
        tokenizer.no_padding()
        return tokenizer

    @cached_property
    def model(self):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        return ort.InferenceSession(str(self.directory/"model.onnx"), sess_options=options,
            providers=["CPUExecutionProvider"])

    def embed(self, texts):
        import numpy as np
        if not texts:
            return []
        results=[]
        for start in range(0,len(texts),16):
            encodings = [self.tokenizer.encode(t) for t in texts[start:start+16]]
            if any(len(e.ids)>256 for e in encodings):
                raise RetrievalFailure("embedding_input_too_long")
            ids=np.array([e.ids+[0]*(256-len(e.ids)) for e in encodings],dtype=np.int64)
            mask=np.array([[1]*len(e.ids)+[0]*(256-len(e.ids)) for e in encodings],dtype=np.int64)
            hidden=self.model.run(None,{"input_ids":ids,"attention_mask":mask,"token_type_ids":np.zeros_like(ids)})[0]
            weights=mask[:,:,None]
            pooled=(hidden*weights).sum(axis=1)/np.maximum(weights.sum(axis=1),1)
            normalized=pooled/np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-12)
            results.extend(normalized.astype(np.float32).tolist())
        return results


@dataclass(frozen=True)
class Chunk:
    id: str
    document_version_id: str
    ordinal: int
    location: dict
    text: str
    text_hash: str


def chunks(document_version_id: str, sections: list[Section], encoder: LocalMiniLM):
    """220 content tokens with 30 overlap; all original sections remain separate."""
    namespace=UUID(document_version_id)
    result=[]
    for section_index,section in enumerate(sections):
        encoded=encoder.tokenizer.encode(section.text,add_special_tokens=False)
        offsets=encoded.offsets
        start=0
        while start<len(offsets):
            end=min(start+220,len(offsets))
            # Prefer a clause ending in the latter half of the target window.
            if end<len(offsets):
                for candidate in range(end,start+110,-1):
                    if section.text[offsets[candidate-1][0]:offsets[candidate-1][1]] in {'.',';','!','?'}:
                        end=candidate
                        break
            begin_char,end_char=offsets[start][0],offsets[end-1][1]
            text=section.text[begin_char:end_char]
            if text.strip():
                identifier=str(uuid5(namespace,f"{section_index}:{begin_char}:{end_char}:220:30"))
                result.append(Chunk(identifier,document_version_id,len(result),
                    {**section.location,"section_ordinal":section_index,"char_start":begin_char,"char_end":end_char},
                    text,hashlib.sha256(text.encode()).hexdigest()))
            if end==len(offsets):
                break
            start=max(start+1,end-30)
    return result


@dataclass(frozen=True)
class SourceScope:
    """Internal capability data. Never populate directly from client-supplied IDs."""
    contract_id: str
    document_version_ids: frozenset[str]
    chunk_ids: frozenset[str]


class LocalIndex:
    def __init__(self, path, encoder):
        # Explicitly disabled before Chroma creates telemetry components.
        os.environ["ANONYMIZED_TELEMETRY"]="False"
        import chromadb
        from chromadb.config import Settings
        self.client=chromadb.PersistentClient(path=str(path),settings=Settings(anonymized_telemetry=False))
        self.encoder=encoder

    def collection(self,contract_id):
        UUID(contract_id)
        return self.client.get_or_create_collection("contract-"+contract_id,embedding_function=None,
            configuration={"hnsw":{"space":"cosine"}})

    def upsert(self,contract_id,items):
        collection=self.collection(contract_id)
        for start in range(0,len(items),64):
            batch=items[start:start+64]
            existing=collection.get(ids=[c.id for c in batch],include=["metadatas"])
            fingerprints={identifier:metadata for identifier,metadata in zip(existing['ids'],existing['metadatas'])}
            pending=[c for c in batch if fingerprints.get(c.id,{}).get('embedding_fingerprint')!=self.encoder.fingerprint
                or fingerprints.get(c.id,{}).get('text_hash')!=c.text_hash]
            if not pending:
                continue
            collection.upsert(ids=[c.id for c in pending], embeddings=self.encoder.embed([c.text for c in pending]),
                metadatas=[{"contract_id":contract_id,"document_version_id":c.document_version_id,
                    "embedding_fingerprint":self.encoder.fingerprint,"text_hash":c.text_hash} for c in pending])

    def search(self,query,scope:SourceScope,limit=4):
        if not 1<=limit<=10:
            raise RetrievalFailure("invalid_result_limit")
        if not scope.chunk_ids or not scope.document_version_ids:
            return []
        collection=self.collection(scope.contract_id)
        existing=collection.get(ids=sorted(scope.chunk_ids),include=["metadatas"])
        if set(existing['ids'])!=scope.chunk_ids or any(m.get('embedding_fingerprint')!=self.encoder.fingerprint for m in existing['metadatas']):
            raise RetrievalFailure("source_index_incomplete")
        # Filter before similarity search AND intersect IDs afterwards. Return
        # IDs only: authorized SQLite rows supply source text/location to callers.
        result=collection.query(query_embeddings=self.encoder.embed([query]),ids=sorted(scope.chunk_ids),
            where={"$and":[{"contract_id":scope.contract_id},{"document_version_id":{"$in":sorted(scope.document_version_ids)}}]},
            n_results=min(limit,len(scope.chunk_ids)),include=["distances","metadatas"])
        return [identifier for identifier,metadata in zip(result['ids'][0],result['metadatas'][0])
            if identifier in scope.chunk_ids and metadata['document_version_id'] in scope.document_version_ids
            and metadata['contract_id']==scope.contract_id]
