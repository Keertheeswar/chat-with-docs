"""Chunking strategies. The strategy is chosen once, at upload, because chunks are embedded once.

Input is the list of blocks the extractor produced (paragraphs, headings, tables, each with its page and section).
Every strategy keeps a table as one unit: splitting a table mid-row destroys the row/column meaning the model
needs to answer "what is the price of X".

    fixed      sliding window of ``chunk_size`` characters with ``overlap``; the baseline every other strategy is measured against
    recursive  split on paragraphs, then sentences, then words; small pieces are merged up to ``chunk_size`` with a sentence of overlap
    page       one chunk per page (or per section for files without pages); long pages fall back to ``recursive``
    section    one chunk per heading-delimited section; long sections fall back to ``recursive``
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

STRATEGIES = ("fixed", "recursive", "page", "section")

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
_WS = re.compile(r"\s+")


@dataclass
class Block:
    """A unit of extracted content, in document order."""

    text: str
    page: int | None = None  # 1-based; None for formats without pages
    section: str = ""  # nearest heading above this block
    kind: str = "paragraph"  # paragraph | heading | table
    ocr: bool = False


@dataclass
class Chunk:
    text: str
    ordinal: int
    page: int | None = None
    section: str = ""
    kind: str = "text"  # text | table
    ocr: bool = False
    metadata: dict = field(default_factory=dict)

    @property
    def token_estimate(self) -> int:
        """Roughly four characters per token for English prose: good enough to budget a prompt without a tokenizer."""
        return max(1, len(self.text) // 4)


@dataclass(frozen=True)
class ChunkingConfig:
    strategy: str = "recursive"
    chunk_size: int = 1000  # characters (~250 tokens); 4-5 chunks fit the context budget with room for the question
    overlap: int = 150

    def __post_init__(self) -> None:
        if self.strategy not in STRATEGIES:
            raise ValueError(f"unknown strategy {self.strategy!r}; choose one of {STRATEGIES}")
        if self.chunk_size < 100:
            raise ValueError("chunk_size must be at least 100 characters")
        if not 0 <= self.overlap < self.chunk_size:
            raise ValueError("overlap must be smaller than chunk_size")


def chunk_blocks(blocks: list[Block], config: ChunkingConfig) -> list[Chunk]:
    """Turn extracted blocks into chunks with the chosen strategy."""
    if config.strategy == "fixed":
        groups = [[b for b in blocks]]  # one stream
        pieces = _fixed(_join(groups[0]), config)
        chunks = [_pick_origin(blocks, p, i) for i, p in enumerate(pieces)]
    elif config.strategy == "recursive":
        chunks = _recursive_over(blocks, config)
    elif config.strategy == "page":
        chunks = _grouped(blocks, config, key=lambda b: b.page if b.page is not None else b.section)
    else:  # section
        chunks = _grouped(blocks, config, key=lambda b: b.section)
    return _renumber(chunks)


# ----------------------------------------------------------------------------------------------- helpers


def _join(blocks: list[Block]) -> str:
    return "\n\n".join(b.text.strip() for b in blocks if b.text.strip())


def _renumber(chunks: list[Chunk]) -> list[Chunk]:
    out = [c for c in chunks if c.text.strip()]
    for i, c in enumerate(out):
        c.ordinal = i
    return out


def _window_cut(text: str, size: int) -> int:
    """Index to cut ``text`` so that the first part is at most ``size`` and ends on whitespace where possible."""
    if len(text) <= size:
        return len(text)
    cut = text.rfind(" ", int(size * 0.6), size)
    return cut if cut != -1 else size


def _fixed(text: str, config: ChunkingConfig) -> list[str]:
    text = _WS.sub(" ", text).strip()
    pieces, start = [], 0
    while start < len(text):
        end = start + _window_cut(text[start:], config.chunk_size)
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - config.overlap, start + 1)
    return pieces


def _pick_origin(blocks: list[Block], piece: str, i: int) -> Chunk:
    """Fixed windows cross block boundaries; attribute each to the first block whose text it contains."""
    head = piece[:40]
    for b in blocks:
        if head and head in _WS.sub(" ", b.text):
            return Chunk(piece, i, page=b.page, section=b.section)
    return Chunk(piece, i, page=blocks[0].page if blocks else None, section=blocks[0].section if blocks else "")


def _sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_END.split(text.strip()) if s]


def _split_long(text: str, config: ChunkingConfig) -> list[str]:
    """Paragraph too long for one chunk: pack sentences; a sentence longer than the chunk is cut by words."""
    out: list[str] = []
    current = ""
    for sentence in _sentences(text):
        if len(sentence) > config.chunk_size:
            if current:
                out.append(current)
                current = ""
            out.extend(_fixed(sentence, config))
            continue
        if len(current) + len(sentence) + 1 > config.chunk_size and current:
            out.append(current)
            current = _tail(current, config.overlap)
        current = f"{current} {sentence}".strip()
    if current:
        out.append(current)
    return out


def _tail(text: str, overlap: int) -> str:
    """The last whole sentence(s) of ``text`` within ``overlap`` characters, used as context carry-over."""
    if overlap == 0:
        return ""
    keep = ""
    for sentence in reversed(_sentences(text)):
        if len(keep) + len(sentence) > overlap:
            break
        keep = f"{sentence} {keep}".strip()
    return keep


def _table_chunks(block: Block, config: ChunkingConfig) -> list[Chunk]:
    """A table stays whole; if it is longer than the chunk, split by rows and repeat the header row."""
    lines = block.text.strip().splitlines()
    if len(block.text) <= config.chunk_size or len(lines) < 4:
        return [Chunk(block.text.strip(), 0, block.page, block.section, "table", block.ocr)]
    header, rows = lines[:2], lines[2:]
    chunks, batch = [], []
    for row in rows:
        if sum(len(x) + 1 for x in header + batch + [row]) > config.chunk_size and batch:
            chunks.append(Chunk("\n".join(header + batch), 0, block.page, block.section, "table", block.ocr))
            batch = []
        batch.append(row)
    if batch:
        chunks.append(Chunk("\n".join(header + batch), 0, block.page, block.section, "table", block.ocr))
    return chunks


def _recursive_over(blocks: list[Block], config: ChunkingConfig) -> list[Chunk]:
    chunks: list[Chunk] = []
    current: Chunk | None = None
    heading = ""  # a heading waiting for its body: it prefixes the next chunk and is never a chunk of its own

    def flush() -> None:
        nonlocal current
        if current is not None and current.text.strip():
            chunks.append(current)
        current = None

    def take_heading(text: str) -> str:
        nonlocal heading
        out = f"{heading}\n\n{text}" if heading else text
        heading = ""
        return out

    for block in blocks:
        text = block.text.strip()
        if not text:
            continue
        if block.kind == "table":
            flush()
            table_chunks = _table_chunks(block, config)
            table_chunks[0].text = take_heading(table_chunks[0].text)  # "## Products" + its table, one chunk, not two
            chunks.extend(table_chunks)
            continue
        if block.kind == "heading":
            flush()  # a heading starts a new chunk so the section label is accurate
            heading = take_heading(text)  # two headings in a row stay together
            continue
        pieces = _split_long(text, config) if len(text) > config.chunk_size else [text]
        for piece in pieces:
            if current is not None and len(current.text) + len(piece) + 2 <= config.chunk_size and current.section == block.section:
                current.text = f"{current.text}\n\n{piece}"
                current.ocr = current.ocr or block.ocr
            else:
                carry = _tail(current.text, config.overlap) if current is not None and current.section == block.section else ""
                flush()
                current = Chunk(take_heading(f"{carry}\n\n{piece}".strip() if carry else piece), 0, block.page, block.section, "text", block.ocr)
    flush()
    if heading and chunks:  # a document that ends on a heading: keep the words, attached to the last chunk
        chunks[-1].text = f"{chunks[-1].text}\n\n{heading}"
    elif heading:
        chunks.append(Chunk(heading, 0, blocks[-1].page, blocks[-1].section, "text", blocks[-1].ocr))
    return chunks


def _grouped(blocks: list[Block], config: ChunkingConfig, key) -> list[Chunk]:
    """One chunk per group key (page or section); groups longer than the chunk size fall back to recursive."""
    chunks: list[Chunk] = []
    group: list[Block] = []
    current_key = object()
    for block in blocks + [None]:  # type: ignore[list-item]
        k = key(block) if block is not None else object()
        if block is None or (k != current_key and group):
            text = _join([b for b in group if b.kind != "table"])
            tables = [b for b in group if b.kind == "table"]
            if group:
                first = group[0]
                if len(text) <= config.chunk_size:
                    if text:
                        chunks.append(Chunk(text, 0, first.page, first.section, "text", any(b.ocr for b in group)))
                else:
                    chunks.extend(_recursive_over([b for b in group if b.kind != "table"], config))
                for t in tables:
                    chunks.extend(_table_chunks(t, config))
            group = []
        if block is not None:
            group.append(block)
            current_key = k
    return chunks
