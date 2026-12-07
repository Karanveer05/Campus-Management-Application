"""Read a timetable out of a file the person uploads: PDF, Word, Excel or a photo/screenshot (text recognition).

Everything is turned into text boxes with positions, then one routine finds the day headers and time labels and puts each box in its cell.
It returns a DRAFT; the person always checks and edits it before anything is saved.
"""
import io
import re
from dataclasses import dataclass

DAYS = {"mon": 0, "tue": 1, "tues": 1, "wed": 2, "thu": 3, "thur": 3, "thurs": 3, "fri": 4, "sat": 5, "sun": 6}
_TIME = re.compile(r"(\d{1,2})\s*[:.]\s*(\d{2})\s*(am|pm|a\.m\.|p\.m\.)?\s*(?:-|–|—|to|~)\s*(\d{1,2})\s*[:.]\s*(\d{2})\s*(am|pm|a\.m\.|p\.m\.)?", re.I)
_ONE = re.compile(r"^\s*(\d{1,2})\s*[:.]\s*(\d{2})\s*(am|pm)?\s*$", re.I)
_ROOM = re.compile(r"\b(?:room|rm)[\s.:-]*([A-Za-z]{0,3}\s?-?\d{1,4}[A-Za-z]?)\b|\b([A-Z]{1,2}-?\d{2,3})\b")
MAX_BYTES = 8 * 1024 * 1024


class ReadError(Exception):
    pass


@dataclass
class Box:
    x: float
    y: float
    text: str
    w: float = 0.0


def _day(text: str):
    t = re.sub(r"[^a-z]", "", text.lower())
    if len(t) < 3:
        return None
    for key, val in sorted(DAYS.items(), key=lambda kv: -len(kv[0])):
        if t.startswith(key) and (len(t) == len(key) or t in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")):
            return val
    return None


def _hhmm(h: str, m: str, ap: str | None, hint_pm: bool = False) -> str | None:
    h, m = int(h), int(m)
    if ap:
        pm = ap.lower().startswith("p")
        h = h % 12 + (12 if pm else 0)
    elif hint_pm and h < 8:
        h += 12                                                     # "1:30" in a college timetable is the afternoon
    return f"{h:02d}:{m:02d}" if h < 24 and m < 60 else None


def parse_range(text: str):
    m = _TIME.search(text.replace("\n", " "))
    if not m:
        return None
    a = _hhmm(m.group(1), m.group(2), m.group(3) or m.group(6), True)
    b = _hhmm(m.group(4), m.group(5), m.group(6) or m.group(3), True)
    return (a, b) if a and b and a < b else None


def kind_of(subject: str) -> str:
    return "lab" if re.search(r"\b(lab|practical)\b", subject, re.I) else "lecture"


def from_boxes(boxes: list[Box]) -> tuple[list[dict], list[str]]:
    """Find the days and the time slots among the boxes and fill the cells. Handles days across the top or down the side."""
    notes: list[str] = []
    days = [(b, _day(b.text)) for b in boxes if _day(b.text) is not None and len(b.text.strip()) <= 12]
    times = [(b, parse_range(b.text)) for b in boxes if parse_range(b.text) and len(b.text.strip()) <= 24]
    if len(days) < 2 or len(times) < 2:
        raise ReadError("I could not find days and times in this file. Make sure the picture shows the whole timetable with the day names and time slots.")
    spread_x = max(b.x for b, _ in days) - min(b.x for b, _ in days)
    spread_y = max(b.y for b, _ in days) - min(b.y for b, _ in days)
    across = spread_x >= spread_y                                       # days along the top row (else down the left side)
    day_axis = (lambda b: b.x) if across else (lambda b: b.y)
    time_axis = (lambda b: b.y) if across else (lambda b: b.x)
    heads = {id(b) for b, _ in days} | {id(b) for b, _ in times}
    cells: dict[tuple[int, tuple], list[Box]] = {}
    for b in boxes:
        if id(b) in heads or not b.text.strip():
            continue
        d = min(days, key=lambda dv: abs(day_axis(dv[0]) - day_axis(b)))
        t = min(times, key=lambda tv: abs(time_axis(tv[0]) - time_axis(b)))
        # a box that is not between the headers' extent is a title or a footnote, not a class
        if abs(day_axis(d[0]) - day_axis(b)) > _gap(days, day_axis) * 0.75 or abs(time_axis(t[0]) - time_axis(b)) > _gap(times, time_axis) * 0.75:
            continue
        cells.setdefault((d[1], t[1]), []).append(b)
    out = []
    for (day, (start, end)), bs in sorted(cells.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        bs.sort(key=lambda b: (b.y, b.x))
        lines = [re.sub(r"\s+", " ", ln).strip() for b in bs for ln in b.text.splitlines() if ln.strip()]
        text = " ".join(lines)
        if re.fullmatch(r"[-–—x\s.]*", text, re.I) or re.search(r"\b(break|lunch|recess)\b", text, re.I) and len(text) < 14:
            continue
        room = next((m.group(1) or m.group(2) for m in _ROOM.finditer(text) if (m.group(1) or m.group(2))), None)
        out.append({"day": day, "start": start, "end": end, "subject": lines[0][:120], "kind": kind_of(text), "room": room,
                    "teacher_name": next((ln for ln in lines[1:] if re.match(r"^(dr|pf|prof|mr|mrs|ms|er)\b", ln, re.I)), None), "class_label": None})
    if not out:
        raise ReadError("I found the days and times but no classes in the cells.")
    if len(out) < 5:
        notes.append("Only a few classes were read. Please check the list carefully and add anything missing.")
    return out, notes


def _gap(items, axis) -> float:
    xs = sorted({round(axis(b), 1) for b, _ in items})
    gaps = [b - a for a, b in zip(xs, xs[1:]) if b - a > 0.0]
    return (sorted(gaps)[len(gaps) // 2] if gaps else 1.0) or 1.0


# ---------------------------------------------------------------------------------- file types
def _grid_boxes(rows: list[list[str]]) -> list[Box]:
    return [Box(float(c), float(r), str(cell)) for r, row in enumerate(rows) for c, cell in enumerate(row) if cell is not None and str(cell).strip()]


def _from_docx(data: bytes) -> list[Box]:
    import docx
    d = docx.Document(io.BytesIO(data))
    boxes = []
    for t in d.tables:
        rows = []
        for tr in t.rows:
            seen, row = set(), []
            for cell in tr.cells:
                row.append("" if id(cell._tc) in seen else cell.text)
                seen.add(id(cell._tc))
            rows.append(row)
        boxes += _grid_boxes(rows)
        break
    return boxes


def _from_xlsx(data: bytes) -> list[Box]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    ws = wb.active
    rows = [["" if c is None else (c.strftime("%H:%M") if hasattr(c, "strftime") else str(c)) for c in row] for row in ws.iter_rows(values_only=True)]
    return _grid_boxes(rows)


def _ocr(image_bytes: bytes) -> list[Box]:
    import numpy as np
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    if max(img.size) > 3000:
        img.thumbnail((3000, 3000))
    result, _ = RapidOCR()(np.array(img))
    boxes = []
    for pts, text, _score in result or []:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        boxes.append(Box(sum(xs) / 4, sum(ys) / 4, text, max(xs) - min(xs)))
    return boxes


def _from_pdf(data: bytes) -> list[Box]:
    import pymupdf
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        page = doc[0]
        words = [Box((w[0] + w[2]) / 2, (w[1] + w[3]) / 2, w[4], w[2] - w[0]) for w in page.get_text("words")]
        if len(words) >= 20:
            return _merge_words(words)
        return _ocr(page.get_pixmap(dpi=200).tobytes("png"))             # a scanned PDF: read it like a photo


def _merge_words(words: list[Box]) -> list[Box]:
    """Words on one line that sit close together become one box ('9:30 - 10:30', 'Data Structures')."""
    words = sorted(words, key=lambda b: (round(b.y / 6), b.x))
    out: list[Box] = []
    for w in words:
        last = out[-1] if out else None
        if last and abs(last.y - w.y) < 5 and 0 <= (w.x - w.w / 2) - (last.x + last.w / 2) < 9:
            left = last.x - last.w / 2
            last.text += " " + w.text
            last.w = (w.x + w.w / 2) - left
            last.x = left + last.w / 2
        else:
            out.append(Box(w.x, w.y, w.text, w.w))
    return out


def read_timetable(filename: str, data: bytes) -> tuple[list[dict], list[str]]:
    if len(data) > MAX_BYTES:
        raise ReadError("That file is too large (8 MB is the most).")
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    try:
        if ext == "pdf":
            boxes = _from_pdf(data)
        elif ext == "docx":
            boxes = _from_docx(data)
        elif ext in ("xlsx", "xlsm"):
            boxes = _from_xlsx(data)
        elif ext in ("png", "jpg", "jpeg", "bmp", "webp"):
            boxes = _ocr(data)
        else:
            raise ReadError("Upload a PDF, Word (.docx), Excel (.xlsx) file or a picture (PNG or JPG).")
    except ReadError:
        raise
    except Exception as e:                                               # a damaged or unusual file must not crash the page
        raise ReadError(f"That file could not be opened ({e.__class__.__name__}).")
    return from_boxes(boxes)
