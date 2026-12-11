from pathlib import Path

import openpyxl
import xlrd
from docx import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def _parse_pdf(path: Path) -> str:
    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            pages.append("")
    return "\n\n".join(p for p in pages if p.strip())


def _iter_docx_blocks(parent):
    for child in parent.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, parent)
        elif child.tag == qn("w:tbl"):
            yield Table(child, parent)


def _parse_docx(path: Path) -> str:
    doc = DocxDocument(str(path))
    blocks: list[str] = []
    for block in _iter_docx_blocks(doc):
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if text:
                blocks.append(text)
        else:
            for row in block.rows:
                cells = [cell.text.strip() for cell in row.cells]
                line = " | ".join(c for c in cells if c)
                if line:
                    blocks.append(line)
    return "\n\n".join(blocks)


def _parse_xlsx(path: Path, filename: str) -> str:
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    blocks = [f"# 工作表：{filename}"]
    try:
        for sheet in wb.worksheets:
            blocks.append(f"## {sheet.title}")
            for row in sheet.iter_rows(values_only=True):
                cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
                if cells:
                    blocks.append(" | ".join(cells))
    finally:
        wb.close()
    return "\n".join(blocks)


def _parse_xls(path: Path, filename: str) -> str:
    book = xlrd.open_workbook(str(path))
    blocks = [f"# 工作表：{filename}"]
    for sheet in book.sheets():
        blocks.append(f"## {sheet.name}")
        for row_idx in range(sheet.nrows):
            cells = [str(v).strip() for v in sheet.row_values(row_idx) if str(v).strip()]
            if cells:
                blocks.append(" | ".join(cells))
    return "\n".join(blocks)


def parse_document(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _parse_pdf(path)
    if ext == ".docx":
        return _parse_docx(path)
    if ext == ".xlsx":
        return _parse_xlsx(path, path.name)
    if ext == ".xls":
        return _parse_xls(path, path.name)
    if ext in {".txt", ".md", ".markdown"}:
        return _read_text(path)
    raise ValueError(f"不支持的文档类型：{ext}")
