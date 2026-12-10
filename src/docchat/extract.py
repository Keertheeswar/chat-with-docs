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

_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
# PDF text has no structure; a short line such as "2. Leave" or "ANNEX A" above a paragraph is treated as a heading
_PDF_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+[A-Z][^.]{1,70}|[A-Z][A-Z0-9 \-()]{3,70})$")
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
        title = "" if title.strip().lower() in ("untitled", "") else title
        section = ""
        for number, page in enumerate(pdf.pages, start=1):
            items = _page_items(page)
            if not any(kind == "line" for _, kind, _ in items) and not any(kind == "table" for _, kind, _ in items):
                ocr_text = _ocr_page(page) if ocr else None
                if ocr_text:
                    ocr_pages.append(number)
                    new_blocks, section = _paragraphs(ocr_text, number, section, ocr=True)
                    blocks.extend(new_blocks)
                elif ocr_text is None and ocr:
                    warnings.append(f"page {number} has no text layer and OCR is not installed (pip install 'chat-with-docs[ocr]')")
                continue
            text_lines: list[str] = []
            for _top, kind, payload in items:
                if kind == "table":
                    new_blocks, section = _paragraphs("\n".join(text_lines), number, section)
                    blocks.extend(new_blocks)
                    text_lines = []
                    blocks.append(Block(payload, number, section, "table"))
                else:
                    text_lines.append(payload)
            new_blocks, section = _paragraphs("\n".join(text_lines), number, section)
            blocks.extend(new_blocks)
    if not title:
        first = next((b.text for b in blocks if b.kind != "table"), "")
        title = first.splitlines()[0][:120] if first else path.stem
    return Extracted(title=title, blocks=blocks, pages=len(pdf.pages) if pdf.pages is not None else None, ocr_pages=ocr_pages, warnings=warnings)


def _paragraphs(text: str, page: int, section: str = "", *, ocr: bool = False) -> tuple[list[Block], str]:
    """Split page text into paragraphs on blank lines and heading-looking lines; returns the blocks and the last section."""
    out: list[Block] = []
    lines: list[str] = []

    def flush() -> None:
        joined = " ".join(lines)
        if joined:
            out.append(Block(joined, page, section, "paragraph", ocr))
        lines.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush()
        elif _PDF_HEADING.match(line) and len(line) < 80:
            flush()
            section = line
            out.append(Block(line, page, section, "heading", ocr))
        else:
            lines.append(line)
    flush()
    return out, section


def _page_items(page) -> list[tuple[float, str, str]]:
    """Text lines and tables of a page in reading order: (top, "line"|"table", text).

    Lines that fall inside a table's box are dropped so table content is indexed once, as Markdown. A vertical gap
    larger than 1.5 line heights becomes an empty line, which ``_paragraphs`` treats as a paragraph break.
    """
    items: list[tuple[float, str, str]] = []
    boxes = []
    for table in page.find_tables():
        md = table_to_markdown(table.extract() or [])
        if md:
            items.append((table.bbox[1], "table", md))
            boxes.append(table.bbox)
    # x_tolerance decides when two characters belong to the same word. pdfplumber's default of 3 points glues words
    # in 10-point text whose word gaps are ~2.8 points (common in tightly set resumes and reports); a fifth of the
    # font size keeps kerned letters together and still splits words.
    lines = page.extract_text_lines(return_chars=False, x_tolerance_ratio=0.2) if hasattr(page, "extract_text_lines") else []
    if not lines and (page.extract_text() or "").strip():  # very old pdfplumber: no positions, keep the plain text
        return items + [(0.0, "line", line) for line in (page.extract_text() or "").splitlines()]
    previous_bottom: float | None = None
    for line in lines:
        x0, top, x1, bottom = line["x0"], line["top"], line["x1"], line["bottom"]
        if any(bx0 <= (x0 + x1) / 2 <= bx1 and btop <= (top + bottom) / 2 <= bbottom for bx0, btop, bx1, bbottom in boxes):
            continue
        if previous_bottom is not None and top - previous_bottom > 1.5 * (bottom - top):
            items.append((top - 0.01, "line", ""))
        items.append((top, "line", line["text"]))
        previous_bottom = bottom
    return sorted(items, key=lambda i: i[0])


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
