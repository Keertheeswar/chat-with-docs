from pathlib import Path

import docx
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from docchat.extract import ExtractionError, extract, parse_markdown, table_to_markdown


def test_markdown_headings_paragraphs_and_tables():
    blocks = parse_markdown("# Title\n\nPara one\nstill one.\n\n## Prices\n\n| Item | Price |\n|---|---|\n| A | 1 |\n\nAfter table.")
    kinds = [(b.kind, b.section) for b in blocks]
    assert kinds == [("heading", "Title"), ("paragraph", "Title"), ("heading", "Prices"), ("table", "Prices"), ("paragraph", "Prices")]
    assert blocks[1].text == "Para one still one."
    assert blocks[3].text.splitlines()[1] == "|---|---|"


def test_docx_in_document_order_with_tables(tmp_path: Path):
    d = docx.Document()
    d.add_heading("Travel policy", level=1)
    d.add_paragraph("Flights are economy class.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "City", "Hotel"
    t.cell(1, 0).text, t.cell(1, 1).text = "Metro", "4,000"
    d.add_paragraph("Receipts are mandatory.")
    path = tmp_path / "travel.docx"
    d.save(str(path))
    result = extract(path)
    assert result.title == "Travel policy"
    assert [b.kind for b in result.blocks] == ["heading", "paragraph", "table", "paragraph"]
    assert "| Metro | 4,000 |" in result.blocks[2].text
    assert all(b.section == "Travel policy" for b in result.blocks)


def test_pdf_pages_and_paragraphs(tmp_path: Path):
    path = tmp_path / "doc.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("Security policy")
    c.drawString(72, 820, "1. Passwords")
    c.drawString(72, 800, "Passwords must have at least 12 characters.")
    c.drawString(72, 780, "They rotate every 90 days.")
    c.showPage()
    c.drawString(72, 800, "MFA is mandatory for VPN access.")
    c.save()
    result = extract(path, ocr=False)
    assert result.pages == 2 and result.title == "Security policy"
    assert [(b.page, b.kind, b.section) for b in result.blocks] == [(1, "heading", "1. Passwords"), (1, "paragraph", "1. Passwords"), (2, "paragraph", "1. Passwords")]
    assert "12 characters" in result.blocks[1].text and "90 days" in result.blocks[1].text


def test_image_only_pdf_without_ocr_warns(tmp_path: Path):
    path = tmp_path / "scan.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.rect(100, 100, 200, 200)  # no text layer at all
    c.save()
    result = extract(path, ocr=False)
    assert result.blocks == [] and result.ocr_pages == []


def test_unsupported_and_corrupt_files(tmp_path: Path):
    with pytest.raises(ExtractionError):
        extract(tmp_path / "x.xlsx")
    bad = tmp_path / "bad.docx"
    bad.write_bytes(b"not a zip")
    with pytest.raises(ExtractionError):
        extract(bad)


def test_table_to_markdown_pads_and_escapes():
    md = table_to_markdown([["a", "b|c"], ["1"]])
    assert md == "| a | b/c |\n|---|---|\n| 1 |  |"
    assert table_to_markdown([[None, ""]]) == ""
