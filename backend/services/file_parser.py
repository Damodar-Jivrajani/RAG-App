"""
File parser — extracts plain text from any supported document format.
Supported: PDF, DOCX, DOC, XLSX, XLS, PPTX, PPT, TXT, CSV
"""
import io
import os
from pathlib import Path
from typing import Any


# ── PDF ────────────────────────────────────────────────────────────────────────

def _parse_pdf(path: str) -> tuple[str, dict]:
    from pypdf import PdfReader
    reader = PdfReader(path)
    pages = []
    for i, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append(f"--- Page {i} ---\n{text}")
    return "\n\n".join(pages), {"page_count": len(reader.pages)}


# ── DOCX / DOC ─────────────────────────────────────────────────────────────────

def _parse_docx(path: str) -> tuple[str, dict]:
    from docx import Document
    doc = Document(path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    # Also extract text from tables
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                paragraphs.append(row_text)
    return "\n\n".join(paragraphs), {}


def _parse_doc(path: str) -> tuple[str, dict]:
    """Best-effort .doc parsing via python-docx (works for many .doc files)."""
    try:
        return _parse_docx(path)
    except Exception:
        return "", {"warning": "Legacy .doc could not be parsed. Convert to .docx for best results."}


# ── XLSX / XLS ─────────────────────────────────────────────────────────────────

def _parse_excel(path: str) -> tuple[str, dict]:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheets: list[str] = []
    for name in wb.sheetnames:
        ws = wb[name]
        rows: list[str] = []
        for row in ws.iter_rows(values_only=True):
            cells = [str(c) if c is not None else "" for c in row]
            line = ", ".join(cells).strip(", ")
            if line:
                rows.append(line)
        if rows:
            sheets.append(f"=== Sheet: {name} ===\n" + "\n".join(rows))
    wb.close()
    return "\n\n".join(sheets), {"sheet_count": len(wb.sheetnames)}


# ── PPTX / PPT ─────────────────────────────────────────────────────────────────

def _parse_pptx(path: str) -> tuple[str, dict]:
    from pptx import Presentation
    prs = Presentation(path)
    slides: list[str] = []
    for i, slide in enumerate(prs.slides, 1):
        parts: list[str] = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                parts.append(shape.text.strip())
        if parts:
            slides.append(f"--- Slide {i} ---\n" + "\n".join(parts))
    return "\n\n".join(slides), {"slide_count": len(prs.slides)}


# ── TXT ────────────────────────────────────────────────────────────────────────

def _parse_txt(path: str) -> tuple[str, dict]:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(), {}


# ── CSV ────────────────────────────────────────────────────────────────────────

def _parse_csv(path: str) -> tuple[str, dict]:
    import csv
    rows: list[str] = []
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f)
        for row in reader:
            line = ", ".join(row).strip(", ")
            if line:
                rows.append(line)
    return "\n".join(rows), {"row_count": len(rows)}


# ── Dispatcher ─────────────────────────────────────────────────────────────────

_PARSERS = {
    ".pdf":  _parse_pdf,
    ".docx": _parse_docx,
    ".doc":  _parse_doc,
    ".xlsx": _parse_excel,
    ".xls":  _parse_excel,
    ".pptx": _parse_pptx,
    ".ppt":  _parse_pptx,
    ".txt":  _parse_txt,
    ".csv":  _parse_csv,
}


def parse_file(file_path: str) -> tuple[str, dict]:
    """
    Parse any supported file into (text, metadata).
    Raises ValueError for unsupported extensions.
    """
    ext = Path(file_path).suffix.lower()
    parser = _PARSERS.get(ext)
    if parser is None:
        raise ValueError(f"Unsupported file type: '{ext}'")
    text, metadata = parser(file_path)
    return text, metadata
