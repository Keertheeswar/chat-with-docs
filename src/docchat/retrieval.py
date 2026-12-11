"""Hybrid retrieval: BM25 keyword search plus vector similarity, fused with reciprocal rank fusion (RRF).

Why both: embeddings find paraphrases ("time off" ~ "leave") but blur exact tokens such as product codes, amounts
and names; BM25 is the opposite. RRF merges the two ranked lists without having to calibrate their scores against
each other, which is why it is the default in most production RAG stacks. The mode switch (vector / keyword /
hybrid) exists so the evaluation can show the difference on the same golden set.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path

from rank_bm25 import BM25Plus

from .db import Database
from .embeddings import Embedder
from .store import VectorStore

MODES = ("hybrid", "vector", "keyword")
_TOKEN = re.compile(r"[a-z0-9]+(?:[.\-'][a-z0-9]+)*")
_STOPWORDS = frozenset("a an and are as at be by for from has have if in is it its of on or that the this to was were will with".split())


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens, a few stopwords removed; dotted and hyphenated codes (v2.1, AB-123) stay whole."""
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOPWORDS]


_TITLE_NOISE = frozenset("file document notes note memo copy final draft new old version".split())


def distinctive_title_words(titles: dict[str, str]) -> dict[str, frozenset[str]]:
    """Per document, the title words that identify it: four letters or more, not filler, and in no other title.

    A word shared by several titles ("policy" in "Travel policy" and "IT security policy") says nothing about which
    document a question means, so it is dropped; what remains ("travel", "security", "resume") is what a person would
    say to name the document.
    """
    words = {doc_id: {t for t in tokenize(title) if len(t) >= 4 and t not in _TITLE_NOISE} for doc_id, title in titles.items()}
    seen_in = Counter(t for ws in words.values() for t in ws)
    return {doc_id: frozenset(t for t in ws if seen_in[t] == 1) for doc_id, ws in words.items()}


@dataclass(frozen=True)
class RetrievalSettings:
    mode: str = "hybrid"
    top_k: int = 5  # chunks handed to the model; more = more recall, more latency, more noise
    candidates: int = 20  # depth of each ranked list before fusion
    rrf_k: int = 60  # standard RRF constant; higher flattens the difference between rank 1 and rank 10
    chunk_ids: tuple[str, ...] | None = None  # scope: only these chunks (document + chunk metadata filters resolved upstream)
    follow_up: bool = True  # resolve a thing named by description with one model call, then search again (answer.py)

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if not 1 <= self.top_k <= 20:
            raise ValueError("top_k must be between 1 and 20")

    def public(self) -> dict:
        return {"mode": self.mode, "top_k": self.top_k, "candidates": self.candidates, "rrf_k": self.rrf_k, "scope_chunks": None if self.chunk_ids is None else len(self.chunk_ids), "follow_up": self.follow_up}


@dataclass(frozen=True)
class Step:
    """One finished retrieval stage: its name, how long it took and a one-line summary for the UI."""

    name: str
    ms: int
    detail: str


def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


@dataclass
class Retrieved:
    chunk: dict  # the chunk row from the database
    score: float  # fused score (RRF) or the single-list score
    vector_rank: int | None = None
    keyword_rank: int | None = None
    similarity: float | None = None  # cosine similarity when the vector list saw it
    bm25: float | None = None
    title_match: bool = False  # the question names this chunk's document
    follow_up: str | None = None  # found by the second search, for this resolved name (answer.py)

    @property
    def why(self) -> str:
        parts = []
        if self.vector_rank is not None:
            parts.append(f"vector #{self.vector_rank} (cos {self.similarity:.2f})")
        if self.keyword_rank is not None:
            parts.append(f"keyword #{self.keyword_rank} (bm25 {self.bm25:.1f})")
        if self.title_match:
            parts.append("document named in the question")
        if self.follow_up:
            parts.append(f"follow-up search for '{self.follow_up}'")
        return ", ".join(parts)


@dataclass
class KeywordIndex:
    """BM25 over one collection's chunks, rebuilt from SQLite whenever the collection changes.

    BM25+ rather than classic Okapi: Okapi's IDF is log((N - n + 0.5) / (n + 0.5)), which is zero or negative for a
    term that appears in half the chunks, so a two-chunk document would return nothing for its own words. BM25+ uses
    log((N + 1) / n), always positive, and adds a small constant so long chunks are not over-penalised.
    """

    ids: list[str] = field(default_factory=list)
    vocab: list[frozenset[str]] = field(default_factory=list)  # tokens per chunk: BM25+ scores every chunk, we keep only real matches
    titles: list[frozenset[str]] = field(default_factory=list)  # distinctive title words per chunk, see build()
    docs: list[str] = field(default_factory=list)  # document id per chunk
    _bm25: BM25Plus | None = None

    @classmethod
    def build(cls, chunks: list[dict], titles: dict[str, str] | None = None) -> KeywordIndex:
        corpus = [tokenize(c["embed_text"]) for c in chunks]
        index = cls(ids=[c["id"] for c in chunks], vocab=[frozenset(t) for t in corpus], docs=[c.get("document_id", "") for c in chunks])
        index.titles = [distinctive_title_words(titles or {}).get(c.get("document_id", ""), frozenset()) for c in chunks]
        index._bm25 = BM25Plus(corpus) if corpus else None
        return index

    def document_of(self, chunk_id: str) -> str:
        return self.docs[self.ids.index(chunk_id)] if chunk_id in self.ids else ""

    def title_matches(self, query: str, allowed: set[str] | None = None) -> list[str]:
        """Chunks of documents the question names, best BM25 match to the question first.

        "Names" means the question contains a distinctive word of the document's title (see distinctive_title_words),
        so "the resume" or "the travel policy" reaches that document, while "policy" alone, shared by three titles,
        matches nothing. Within the named document, chunks that also share words with the question come first, so a
        long document contributes its relevant pages rather than its first pages. The retriever uses this list as a
        guarantee of one passage per named document, not as a boost: see Retriever.search_steps.
        """
        terms = tokenize(query)
        matched = [i for i, title in enumerate(self.titles) if title & set(terms) and (allowed is None or self.ids[i] in allowed)]
        if not matched:
            return []
        scores = self._bm25.get_scores(terms) if self._bm25 is not None else [0.0] * len(self.ids)
        return [self.ids[i] for i in sorted(matched, key=lambda i: (-float(scores[i]), i))]

    def search(self, query: str, top_k: int, allowed: set[str] | None = None) -> list[tuple[str, float]]:
        if self._bm25 is None:
            return []
        terms = tokenize(query)
        scores = self._bm25.get_scores(terms)
        ranked = sorted(((self.ids[i], float(s)) for i, s in enumerate(scores) if any(t in self.vocab[i] for t in terms)), key=lambda x: -x[1])
        if allowed is not None:
            ranked = [r for r in ranked if r[0] in allowed]
        return ranked[:top_k]


class Retriever:
    def __init__(self, db: Database, store: VectorStore, embedder: Embedder) -> None:
        self.db, self.store, self.embedder = db, store, embedder
        self._keyword: dict[str, KeywordIndex] = {}

    def invalidate(self, collection_id: str) -> None:
        self._keyword.pop(collection_id, None)

    def keyword_index(self, collection_id: str) -> KeywordIndex:
        if collection_id not in self._keyword:
            titles = {d["id"]: f"{d.get('title', '')} {Path(d.get('filename', '')).stem}" for d in self.db.list_documents(collection_id)}
            self._keyword[collection_id] = KeywordIndex.build(self.db.chunks_for_collection(collection_id), titles)
        return self._keyword[collection_id]

    def search(self, collection_id: str, query: str, settings: RetrievalSettings) -> list[Retrieved]:
        """Run the whole pipeline; see ``search_steps`` for the version that reports progress."""
        steps = self.search_steps(collection_id, query, settings)
        try:
            while True:
                next(steps)
        except StopIteration as done:
            return done.value

    def search_steps(self, collection_id: str, query: str, settings: RetrievalSettings) -> Generator[Step, None, list[Retrieved]]:
        """Generator form of ``search``: yields a Step as each stage finishes, so the UI can show live progress.

        Stages, in order: embed the question (vector/hybrid), vector search, keyword search (keyword/hybrid), then
        fuse the ranked lists with RRF. The final hits are the generator's return value.
        """
        scope = list(settings.chunk_ids) if settings.chunk_ids is not None else None
        allowed = set(scope) if scope is not None else None

        vector_hits = []
        if settings.mode in ("hybrid", "vector"):
            t = time.perf_counter()
            [embedding] = self.embedder.embed([query])
            yield Step("embedding", _ms(t), f"question embedded with {getattr(self.embedder, 'model', 'embedder')}")
            t = time.perf_counter()
            vector_hits = self.store.query(collection_id, embedding, settings.candidates, scope)
            yield Step("vector_search", _ms(t), f"{len(vector_hits)} nearest chunks by cosine similarity")
        keyword_hits = []
        if settings.mode in ("hybrid", "keyword"):
            t = time.perf_counter()
            keyword_hits = self.keyword_index(collection_id).search(query, settings.candidates, allowed)
            yield Step("keyword_search", _ms(t), f"{len(keyword_hits)} chunks share a query term (BM25)")
        title_hits: list[str] = []
        if settings.mode == "hybrid":
            # A question that names a document ("the resume", "the travel policy") should reach that document even
            # when its wording matches no passage. The named documents' chunks, best match first, are used below.
            title_hits = self.keyword_index(collection_id).title_matches(query, allowed)[: settings.candidates]

        t = time.perf_counter()
        fused: dict[str, Retrieved] = {}

        def touch(chunk_id: str) -> Retrieved:
            if chunk_id not in fused:
                fused[chunk_id] = Retrieved(chunk={"id": chunk_id}, score=0.0)
            return fused[chunk_id]

        for rank, hit in enumerate(vector_hits, start=1):
            r = touch(hit.chunk_id)
            r.vector_rank, r.similarity = rank, hit.similarity
            r.score += 1.0 / (settings.rrf_k + rank) if settings.mode == "hybrid" else hit.similarity
        for rank, (chunk_id, score) in enumerate(keyword_hits, start=1):
            r = touch(chunk_id)
            r.keyword_rank, r.bm25 = rank, score
            r.score += 1.0 / (settings.rrf_k + rank) if settings.mode == "hybrid" else score

        ranked = sorted(fused.values(), key=lambda r: -r.score)[: settings.top_k]
        if title_hits:
            # A named document is guaranteed one passage in the top-k, no more. When its own content already put a
            # chunk there, nothing changes: the title is not a boost, so a question that merely uses a title word
            # ("hardware tokens" against "Meridian Hardware Product Catalogue") is not flooded with that document.
            # When it is absent, its best-matching chunk takes the last slot, marked so the trace says why.
            index = self.keyword_index(collection_id)
            present = {index.document_of(r.chunk["id"]) for r in ranked}
            named: list[Retrieved] = []
            for chunk_id in title_hits:  # best chunk of each named document comes first in this list
                doc_id = index.document_of(chunk_id)
                if doc_id in present:
                    continue
                r = touch(chunk_id)
                r.title_match = True
                r.score += 1.0 / (settings.rrf_k + 1)
                named.append(r)
                present.add(doc_id)
            if named:
                ranked = sorted(ranked[: max(settings.top_k - len(named), 0)] + named, key=lambda r: -r.score)
        rows = self.db.chunks_by_ids([r.chunk["id"] for r in ranked])
        out = []
        for r in ranked:
            if r.chunk["id"] in rows:  # a vector hit whose row was deleted is simply skipped
                r.chunk = rows[r.chunk["id"]]
                out.append(r)
        how = "reciprocal rank fusion" if settings.mode == "hybrid" else "single ranked list"
        yield Step("fusing", _ms(t), f"{len(fused)} candidates → top {len(out)} by {how}")
        return out
