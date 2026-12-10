"""Vector store behind a small protocol: ChromaDB on disk for the app, an in-memory implementation for tests.

Why Chroma: embedded (no server to run), persistent, metadata filters, and the same API if it is later moved to
its client/server mode. Why a protocol: the retriever does not care which store it talks to, and the tests never
start Chroma.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .embeddings import cosine


@dataclass(frozen=True)
class VectorHit:
    chunk_id: str
    similarity: float  # cosine similarity in [-1, 1]; 1 = identical direction


class VectorStore(Protocol):
    def add(self, collection_id: str, ids: list[str], embeddings: list[list[float]], metadatas: list[dict]) -> None: ...

    def query(self, collection_id: str, embedding: list[float], top_k: int, chunk_ids: list[str] | None = None) -> list[VectorHit]: ...

    def delete(self, collection_id: str, ids: list[str]) -> None: ...

    def drop(self, collection_id: str) -> None: ...

    def count(self, collection_id: str) -> int: ...


class InMemoryStore:
    """Exact cosine search over Python lists: fine for tests and for a few thousand chunks."""

    def __init__(self) -> None:
        self._data: dict[str, dict[str, tuple[list[float], dict]]] = {}

    def add(self, collection_id, ids, embeddings, metadatas) -> None:
        bucket = self._data.setdefault(collection_id, {})
        for id, emb, meta in zip(ids, embeddings, metadatas, strict=True):
            bucket[id] = (emb, meta)

    def query(self, collection_id, embedding, top_k, chunk_ids=None) -> list[VectorHit]:
        bucket = self._data.get(collection_id, {})
        allowed = None if chunk_ids is None else set(chunk_ids)
        hits = [VectorHit(id, cosine(embedding, emb)) for id, (emb, _meta) in bucket.items() if allowed is None or id in allowed]
        return sorted(hits, key=lambda h: -h.similarity)[:top_k]

    def delete(self, collection_id, ids) -> None:
        bucket = self._data.get(collection_id, {})
        for id in ids:
            bucket.pop(id, None)

    def drop(self, collection_id) -> None:
        self._data.pop(collection_id, None)

    def count(self, collection_id) -> int:
        return len(self._data.get(collection_id, {}))


class ChromaStore:
    def __init__(self, path: Path) -> None:
        import chromadb

        self._client = chromadb.PersistentClient(path=str(path), settings=chromadb.Settings(anonymized_telemetry=False))

    def _collection(self, collection_id: str):
        # cosine space so distances convert to similarities the retriever can threshold
        return self._client.get_or_create_collection(name=collection_id, metadata={"hnsw:space": "cosine"})

    def add(self, collection_id, ids, embeddings, metadatas) -> None:
        if ids:
            self._collection(collection_id).upsert(ids=ids, embeddings=embeddings, metadatas=metadatas)

    def query(self, collection_id, embedding, top_k, chunk_ids=None) -> list[VectorHit]:
        coll = self._collection(collection_id)
        if coll.count() == 0 or (chunk_ids is not None and not chunk_ids):
            return []
        # scope is a list of chunk ids (resolved from document + chunk metadata upstream); Chroma filters on ids before ranking
        n = min(top_k, len(chunk_ids) if chunk_ids is not None else coll.count())
        result = coll.query(query_embeddings=[embedding], n_results=n, ids=list(chunk_ids) if chunk_ids is not None else None, include=["distances"])
        ids, distances = result["ids"][0], (result.get("distances") or [[]])[0]
        return [VectorHit(id, 1.0 - float(d)) for id, d in zip(ids, distances, strict=True)]

    def delete(self, collection_id, ids) -> None:
        if ids:
            self._collection(collection_id).delete(ids=ids)

    def drop(self, collection_id) -> None:
        try:
            self._client.delete_collection(collection_id)
        except Exception:  # already gone
            pass

    def count(self, collection_id) -> int:
        return self._collection(collection_id).count()
