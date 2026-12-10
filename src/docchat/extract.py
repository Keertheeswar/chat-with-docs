"""Document extraction: PDF, DOCX, TXT and Markdown into ordered blocks (paragraphs, headings, tables).

Tables are rendered as Markdown so that a row keeps its column labels inside the chunk the model reads.
PDF pages with no text layer (scans) are OCR'd when the optional ``ocr`` extra is installed; those blocks are
marked ``ocr=True`` so the UI and the evaluation can tell where the text came from.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from .chunking import Block

log = logging.getLogger(__name__)

MIN_TEXT_CHARS_PER_PAGE = 20  # below this a PDF page is treated as an image and sent to OCR
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_MD_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")


@dataclass
class Extracted:
    title: str
    blocks: list[Block]
    pages: int | None = None
    ocr_pages: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(b.text for b in self.blocks)


class ExtractionError(ValueError):
    """The file could not be read as the format its extension claims."""


def extract(path: Path, *, ocr: bool = True) -> Extracted:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(path, ocr=ocr)
    if suffix == ".docx":
        return extract_docx(path)
    if suffix in (".txt", ".md", ".markdown"):
        return extract_text(path)
    raise ExtractionError(f"unsupported file type {suffix!r}")


# ------------------------------------------------------------------------------------------- text / markdown


def extract_text(path: Path) -> Extracted:
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raw = path.read_text(encoding="latin-1")
    return Extracted(title=_title_from(path, raw), blocks=parse_markdown(raw))


def parse_markdown(raw: str) -> list[Block]:
    """Plain text and Markdown share one parser: headings become sections, pipe tables become table blocks."""
    blocks: list[Block] = []
    section = ""
    paragraph: list[str] = []
    table: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append(Block(" ".join(paragraph).strip(), None, section, "paragraph"))
            paragraph.clear()

    def flush_table() -> None:
        if table:
            blocks.append(Block("\n".join(table), None, section, "table"))
            table.clear()

    for line in raw.splitlines():
        heading = _MD_HEADING.match(line)
        if heading:
            flush_paragraph()
            flush_table()
            section = heading.group(2).strip()
            blocks.append(Block(section, None, section, "heading"))
        elif _MD_TABLE_ROW.match(line):
            flush_paragraph()
            if not re.match(r"^\s*\|[\s:|-]+\|\s*$", line):  # skip the |---|---| separator
                table.append(line.strip())
        elif not line.strip():
            flush_paragraph()
            flush_table()
        else:
            flush_table()
            paragraph.append(line.strip())
    flush_paragraph()
    flush_table()
    return _markdownify_tables(blocks)


def _markdownify_tables(blocks: list[Block]) -> list[Block]:
    """Re-insert the header separator so a pipe table is valid Markdown wherever it is displayed."""
    for b in blocks:
        if b.kind == "table":
            rows = b.text.splitlines()
            if len(rows) >= 1:
                cols = rows[0].count("|") - 1
                b.text = "\n".join([rows[0], "|" + "---|" * max(cols, 1)] + rows[1:])
    return blocks


def _title_from(path: Path, raw: str) -> str:
    for line in raw.splitlines():
        m = _MD_HEADING.match(line)
        if m:
            return m.group(2).strip()
        if line.strip():
            return line.strip()[:120]
    return path.stem


# ---------------------------------------------------------------------------------------------------- docx


def extract_docx(path: Path) -> Extracted:
    try:
        import docx  # python-docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:  # pragma: no cover
        raise ExtractionError("python-docx is not installed") from exc
    try:
        document = docx.Document(str(path))
    except Exception as exc:
        raise ExtractionError(f"not a readable .docx file: {exc}") from exc

    blocks: list[Block] = []
    section = ""
    title = ""
    for child in document.element.body.iterchildren():  # paragraphs and tables in document order
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, document)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name if p.style is not None else "") or ""
            if style.startswith("Heading") or style == "Title":
                section = text
                title = title or text
                blocks.append(Block(text, None, section, "heading"))
            else:
                blocks.append(Block(text, None, section, "paragraph"))
        elif tag == "tbl":
            rows = [[c.text.strip().replace("\n", " ") for c in row.cells] for row in Table(child, document).rows]
            md = table_to_markdown(rows)
            if md:
                blocks.append(Block(md, None, section, "table"))
    return Extracted(title=title or path.stem, blocks=blocks)


def table_to_markdown(rows: list[list[str]]) -> str:
    rows = [[(c or "").strip() for c in r] for r in rows if r and any((c or "").strip() for c in r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    cells = lambda r: "| " + " | ".join(c.replace("|", "/") for c in r) + " |"  # noqa: E731
    return "\n".join([cells(rows[0]), "|" + "---|" * width] + [cells(r) for r in rows[1:]])


# ----------------------------------------------------------------------------------------------------- pdf


def extract_pdf(path: Path, *, ocr: bool = True) -> Extracted:
    try:
        import pdfplumber
    except ImportError as exc:  # pragma: no cover
        raise ExtractionError("pdfplumber is not installed") from exc
    blocks: list[Block] = []
    ocr_pages: list[int] = []
    warnings: list[str] = []
    title = ""
    try:
        pdf = pdfplumber.open(str(path))
    except Exception as exc:
        raise ExtractionError(f"not a readable PDF: {exc}") from exc
    with pdf:
        title = (pdf.metadata or {}).get("Title") or ""
        for number, page in enumerate(pdf.pages, start=1):
            tables = [table_to_markdown(t) for t in (page.extract_tables() or [])]
            text = page.extract_text() or ""
            if len(text.strip()) < MIN_TEXT_CHARS_PER_PAGE and not tables:
                ocr_text = _ocr_page(page) if ocr else None
                if ocr_text:
                    ocr_pages.append(number)
                    blocks.extend(_paragraphs(ocr_text, number, ocr=True))
                elif ocr_text is None and ocr:
                    warnings.append(f"page {number} has no text layer and OCR is not installed (pip install 'chat-with-docs[ocr]')")
                continue
            for table in tables:
                if table:
                    blocks.append(Block(table, number, "", "table"))
            text = _strip_table_lines(text, page)
            blocks.extend(_paragraphs(text, number))
    if not title:
        first = next((b.text for b in blocks if b.kind != "table"), "")
        title = first.splitlines()[0][:120] if first else path.stem
    return Extracted(title=title, blocks=blocks, pages=len(pdf.pages) if pdf.pages is not None else None, ocr_pages=ocr_pages, warnings=warnings)


def _paragraphs(text: str, page: int, *, ocr: bool = False) -> list[Block]:
    """Split page text into paragraphs on blank lines; join the hard-wrapped lines inside a paragraph."""
    out = []
    for para in re.split(r"\n\s*\n", text):
        joined = " ".join(line.strip() for line in para.splitlines() if line.strip())
        if joined:
            out.append(Block(joined, page, "", "paragraph", ocr))
    return out


def _strip_table_lines(text: str, page) -> str:
    """Remove the lines that belong to extracted tables so their content is not indexed twice."""
    try:
        table_words = set()
        for t in page.find_tables():
            for row in t.extract() or []:
                for cell in row:
                    if cell and cell.strip():
                        table_words.add(cell.strip())
    except Exception:  # pragma: no cover - pdfplumber internals
        return text
    if not table_words:
        return text
    kept = []
    for line in text.splitlines():
        parts = [p for p in re.split(r"\s{2,}", line.strip()) if p]
        if parts and all(p in table_words for p in parts):
            continue
        kept.append(line)
    return "\n".join(kept)


_ocr_engine = None


def ocr_available() -> bool:
    try:
        import pypdfium2  # noqa: F401
        import rapidocr_onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


def _ocr_page(page) -> str | None:
    """OCR a pdfplumber page; returns None when the optional OCR extra is missing."""
    global _ocr_engine
    if not ocr_available():
        return None
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR

    if _ocr_engine is None:
        _ocr_engine = RapidOCR()
    image = page.to_image(resolution=200).original  # PIL image via pypdfium2
    result, _ = _ocr_engine(np.array(image.convert("RGB")))
    if not result:
        return ""
    # result rows: [box, text, confidence]; sort top-to-bottom, left-to-right, and join into lines
    rows = sorted(result, key=lambda r: (round(r[0][0][1] / 12), r[0][0][0]))
    lines, current_y, line = [], None, []
    for box, text, _conf in rows:
        y = round(box[0][1] / 12)
        if current_y is not None and y != current_y:
            lines.append(" ".join(line))
            line = []
        current_y = y
        line.append(text)
    if line:
        lines.append(" ".join(line))
    return "\n".join(lines)
