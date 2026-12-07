"""In-app file viewer: Word, Excel and PowerPoint files shown as readable text, tables and slides.

The browser sends the file it has already been allowed to download (so every file keeps its own permission rules); nothing is stored here.
PDFs, pictures, video, sound and text are shown by the browser itself and never come here."""
import io
import zipfile

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from ..deps import current_user
from ..models import User

router = APIRouter(prefix="/api/preview", tags=["preview"])
MAX_BYTES = 15 * 1024 * 1024
MAX_UNZIPPED = 200 * 1024 * 1024            # a booby-trapped file that unpacks to gigabytes is refused before anything reads it
ROWS, COLS, SHEETS, BLOCKS, SLIDES = 300, 40, 10, 3000, 200


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)[:500]


def _word(data: bytes) -> dict:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(io.BytesIO(data))
    blocks = []
    for child in doc.element.body.iterchildren():
        if len(blocks) >= BLOCKS:
            break
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, doc)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name if p.style is not None else "") or ""
            if style.lower().startswith(("heading", "title")):
                level = int(style.split()[-1]) if style.split()[-1].isdigit() else 1
                blocks.append({"t": "h", "level": level, "text": text})
            elif "list" in style.lower() or child.find(".//{*}numPr") is not None:
                blocks.append({"t": "li", "text": text})
            else:
                blocks.append({"t": "p", "text": text})
        elif tag == "tbl":
            rows = [[c.text.strip()[:500] for c in r.cells][:COLS] for r in Table(child, doc).rows[:ROWS]]
            blocks.append({"t": "table", "rows": rows})
    return {"kind": "doc", "blocks": blocks, "note": "" if blocks else "This document has no text to show (it may be only pictures). Download it to see it."}


def _excel(data: bytes) -> dict:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sheets = []
    for ws in wb.worksheets[:SHEETS]:
        rows, more = [], False
        for r in ws.iter_rows(values_only=True):
            if len(rows) >= ROWS:
                more = True
                break
            cells = [_cell(v) for v in r[:COLS]]
            if any(cells):
                rows.append(cells)
        width = max((max((i + 1 for i, c in enumerate(r) if c), default=0) for r in rows), default=0)   # drop empty columns on the right
        sheets.append({"name": ws.title, "rows": [r[:width] for r in rows], "more": more})
    wb.close()
    return {"kind": "sheet", "sheets": sheets, "note": "" if len(wb.sheetnames) <= SHEETS else f"Showing the first {SHEETS} sheets."}


def _slides(data: bytes) -> dict:
    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    slides = []
    for slide in list(prs.slides)[:SLIDES]:
        title, lines, tables = "", [], []
        if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
            title = slide.shapes.title.text_frame.text.strip()
        for sh in slide.shapes:
            if sh == slide.shapes.title:
                continue
            if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                lines += [p.strip() for p in sh.text_frame.text.split("\n") if p.strip()]
            if getattr(sh, "has_table", False) and sh.has_table:
                tables.append([[c.text.strip()[:300] for c in r.cells][:COLS] for r in list(sh.table.rows)[:ROWS]])
        slides.append({"title": title, "lines": lines[:200], "tables": tables})
    return {"kind": "slides", "slides": slides, "note": "Text of each slide (pictures and layout are not shown). Download to see the slides as designed."}


@router.post("")
async def preview(file: UploadFile = File(...), user: User = Depends(current_user)):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "This file is too big to show here (15 MB is the most). Download it instead.")
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    readers = {"docx": _word, "xlsx": _excel, "pptx": _slides}
    if ext not in readers:
        raise HTTPException(415, "Only Word (.docx), Excel (.xlsx) and PowerPoint (.pptx) files are turned into a preview here.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise HTTPException(413, "This file is too big to show here. Download it instead.")
        return readers[ext](data)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "This file could not be read for a preview (it may be damaged or an older format). Download it to open it.")
