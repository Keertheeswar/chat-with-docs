"""Ingestion pipeline: extract -> (mask PII, keep the originals in the vault) -> chunk -> contextual header -> embed -> store.

Each stage is a plain function over plain data so it can be tested without a model. The contextual header
(document title and section prepended to the text that is embedded and keyword-indexed) is cheap and lifts
retrieval for short chunks that would otherwise lose their subject ("Item 4: 2,500" means nothing alone).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

from . import pii
from .chunking import Chunk, ChunkingConfig, chunk_blocks
from .db import Database, now_iso
from .embeddings import Embedder
from .extract import Extracted, extract
from .guards import find_injection
from .ids import new_id
from .store import VectorStore

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestOptions:
    chunking: ChunkingConfig = ChunkingConfig()
    mask_pii: bool = True
    ocr: bool = True
    metadata: dict | None = None  # user-supplied: title, category, tags, date, free key/values
    folder_id: str | None = None  # where the document lives in the knowledge garden; None = root of the collection


@dataclass
class IngestResult:
    document_id: str
    chunk_count: int
    pii_counts: dict[str, int]
    flagged_chunks: int
    ocr_pages: list[int]
    warnings: list[str]
    seconds: float


def embed_text_for(title: str, chunk: Chunk) -> str:
    """The text that is embedded and keyword-indexed: title and section give the chunk its context."""
    header = " > ".join(p for p in (title, chunk.section) if p)
    return f"{header}\n{chunk.text}" if header else chunk.text


class Ingestor:
    def __init__(self, db: Database, store: VectorStore, embedder: Embedder) -> None:
        self.db, self.store, self.embedder = db, store, embedder

    def ingest(self, collection_id: str, path: Path, *, filename: str, content_type: str, options: IngestOptions, document_id: str | None = None) -> IngestResult:
        started = time.perf_counter()
        document_id = document_id or new_id("doc")
        metadata = dict(options.metadata or {})
        self.db.insert_document({
            "id": document_id, "collection_id": collection_id, "filename": filename, "title": metadata.get("title") or path.stem,
            "content_type": content_type, "size_bytes": path.stat().st_size, "strategy": options.chunking.strategy,
            "chunk_size": options.chunking.chunk_size, "overlap": options.chunking.overlap, "pii_masked": int(options.mask_pii),
            "metadata": metadata, "status": "processing", "created_at": now_iso(), "folder_id": options.folder_id,
        })
        try:
            result = self._run(collection_id, document_id, path, options, metadata)
        except Exception as exc:
            log.exception("ingest failed document=%s", document_id)
            self.db.update_document(document_id, status="failed", error=str(exc)[:500])
            raise
        result.seconds = round(time.perf_counter() - started, 2)
        return result

    def _run(self, collection_id: str, document_id: str, path: Path, options: IngestOptions, metadata: dict) -> IngestResult:
        extracted: Extracted = extract(path, ocr=options.ocr)
        title = metadata.get("title") or extracted.title or path.stem
        pii_counts: dict[str, int] = {}
        vault: dict[str, str] = {}  # keyed placeholder -> original; the index and the model only ever see the placeholder
        if options.mask_pii:
            for block in extracted.blocks:
                masked = pii.mask(block.text, keyed=True)
                block.text = masked.text
                vault.update(masked.values)
                for k, v in masked.counts.items():
                    pii_counts[k] = pii_counts.get(k, 0) + v
        chunks = chunk_blocks(extracted.blocks, options.chunking)
        if not chunks:
            raise ValueError("no text could be extracted from the file" + (f" ({'; '.join(extracted.warnings)})" if extracted.warnings else ""))

        embed_texts = [embed_text_for(title, c) for c in chunks]
        flagged = [bool(find_injection(c.text)) for c in chunks]
        embeddings = self.embedder.embed(embed_texts)
        ids = [new_id("chk") for _ in chunks]
        self.db.insert_chunks([
            (ids[i], document_id, collection_id, c.ordinal, c.page, c.section, c.kind, int(c.ocr), int(flagged[i]), c.text, embed_texts[i], c.token_estimate)
            for i, c in enumerate(chunks)
        ])
        self.store.add(collection_id, ids, embeddings, [{"document_id": document_id, "ordinal": c.ordinal, "page": c.page if c.page is not None else -1} for c in chunks])
        self.db.insert_pii_vault(document_id, vault)
        self.db.update_document(
            document_id, title=title, pages=extracted.pages, ocr_pages=extracted.ocr_pages, chunk_count=len(chunks), pii_counts=pii_counts,
            flagged_chunks=sum(flagged), warnings=extracted.warnings, status="ready",
        )
        log.info("ingested document=%s chunks=%d strategy=%s pii=%d flagged=%d", document_id, len(chunks), options.chunking.strategy, sum(pii_counts.values()), sum(flagged))
        return IngestResult(document_id, len(chunks), pii_counts, sum(flagged), extracted.ocr_pages, extracted.warnings, 0.0)

    def delete_document(self, document_id: str) -> None:
        doc = self.db.get_document(document_id)
        if doc is None:
            return
        self.store.delete(doc["collection_id"], self.db.chunk_ids_for_document(document_id))
        self.db.delete_document(document_id)
