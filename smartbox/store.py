from __future__ import annotations
import hashlib
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from .config import DATA_DIR, EMBED_MODEL, TOP_K
from .ingest import Chunk


def _chunk_id(filename: str, page: int | None, section: str, idx: int) -> str:
    raw = f"{filename}|{page}|{section}|{idx}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


class SmartBoxStore:
    def __init__(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(DATA_DIR))
        self._ef = SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL)
        self._col = self._client.get_or_create_collection(
            name="smartbox",
            embedding_function=self._ef,
            metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(self, chunks: list[Chunk]) -> int:
        if not chunks:
            return 0
        ids = [_chunk_id(c.filename, c.page, c.section, c.chunk_index) for c in chunks]
        docs = [c.text for c in chunks]
        metas = [
            {
                "filename": c.filename,
                "page": c.page if c.page is not None else -1,
                "section": c.section,
                "chunk_index": c.chunk_index,
            }
            for c in chunks
        ]
        self._col.upsert(ids=ids, documents=docs, metadatas=metas)
        return len(ids)

    def delete_doc(self, filename: str) -> int:
        results = self._col.get(where={"filename": filename})
        ids = results.get("ids", [])
        if ids:
            self._col.delete(ids=ids)
        return len(ids)

    def list_docs(self) -> list[str]:
        results = self._col.get(include=["metadatas"])
        seen: set[str] = set()
        for meta in results.get("metadatas") or []:
            if meta and "filename" in meta:
                seen.add(meta["filename"])
        return sorted(seen)

    def list_docs_with_counts(self) -> dict[str, int]:
        results = self._col.get(include=["metadatas"])
        counts: dict[str, int] = {}
        for meta in results.get("metadatas") or []:
            if meta and "filename" in meta:
                counts[meta["filename"]] = counts.get(meta["filename"], 0) + 1
        return dict(sorted(counts.items()))

    def query_chunks(self, question: str, top_k: int = TOP_K) -> list[dict]:
        results = self._col.query(
            query_texts=[question],
            n_results=min(top_k, self._col.count()),
            include=["documents", "metadatas", "distances"],
        )
        hits = []
        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]
        for doc, meta, dist in zip(docs, metas, dists):
            hits.append({
                "text": doc,
                "filename": meta.get("filename", ""),
                "page": meta.get("page", -1),
                "section": meta.get("section", ""),
                "distance": dist,
                "score": 1.0 - dist,
            })
        return hits

    def count(self) -> int:
        return self._col.count()
