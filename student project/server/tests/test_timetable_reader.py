"""Reading a timetable from an uploaded file: Word, Excel, PDF and a photo (text recognition). The result is a draft the person checks."""
import io

import pytest

from app.services import timetable_reader as tr

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
SLOTS = ["9:30-10:30", "10:30-11:30", "1:30-2:30"]
GRID = [["Time"] + DAYS,
        [SLOTS[0], "DAA\nDr. Singh\nG15", "TOC\nG15", "CS Lab\nSL-II", "DAA", "SE"],
        [SLOTS[1], "TOC", "---", "SE\nG14", "CS", "GAI Lab"],
        [SLOTS[2], "SE", "DAA", "TOC", "---", "CS"]]


def _expect(draft):
    got = {(e["day"], e["start"]): e["subject"] for e in draft}
    assert got[(0, "09:30")] == "DAA" and got[(1, "09:30")] == "TOC" and got[(2, "09:30")] == "CS Lab" and got[(4, "13:30")] == "CS"
    assert (1, "10:30") not in got and (3, "13:30") not in got                # "---" cells are empty periods
    assert next(e for e in draft if (e["day"], e["start"]) == (2, "09:30"))["kind"] == "lab"
    assert next(e for e in draft if (e["day"], e["start"]) == (0, "09:30"))["room"] == "G15"
    assert next(e for e in draft if (e["day"], e["start"]) == (0, "09:30"))["teacher_name"] == "Dr. Singh"


def test_docx():
    import docx
    d = docx.Document(); t = d.add_table(rows=len(GRID), cols=6)
    for r, row in enumerate(GRID):
        for c, v in enumerate(row):
            t.cell(r, c).text = v
    buf = io.BytesIO(); d.save(buf)
    _expect(tr.read_timetable("tt.docx", buf.getvalue())[0])


def test_xlsx_with_days_down_the_side():
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Day"] + SLOTS)
    for d in range(5):
        ws.append([DAYS[d]] + [GRID[s + 1][d + 1] for s in range(3)])
    buf = io.BytesIO(); wb.save(buf)
    out, _ = tr.read_timetable("tt.xlsx", buf.getvalue())
    assert {(e["day"], e["start"]): e["subject"] for e in out}[(0, "09:30")] == "DAA" and len(out) == 13


def test_pdf_text():
    import pymupdf
    doc = pymupdf.open(); page = doc.new_page(width=842, height=595)
    for r, row in enumerate(GRID):
        for c, v in enumerate(row):
            for k, line in enumerate(v.split("\n")):
                page.insert_text((40 + c * 125, 60 + r * 70 + k * 13), line, fontsize=10)
    _expect(tr.read_timetable("tt.pdf", doc.tobytes())[0])


def _picture():
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1500, 520), "white"); dr = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("arial.ttf", 26)
    except OSError:
        f = ImageFont.load_default()
    for r, row in enumerate(GRID):
        for c, v in enumerate(row):
            for k, line in enumerate(v.split("\n")):
                dr.text((20 + c * 240, 30 + r * 120 + k * 32), line, fill="black", font=f)
    buf = io.BytesIO(); img.save(buf, "PNG")
    return buf.getvalue()


def test_photo_is_read_with_text_recognition():
    out, _ = tr.read_timetable("photo.png", _picture())
    got = {(e["day"], e["start"]): e["subject"] for e in out}
    assert got.get((0, "09:30")) == "DAA" and got.get((1, "09:30")) == "TOC" and len(out) >= 10, got


def test_unreadable_and_wrong_files_give_plain_messages():
    with pytest.raises(tr.ReadError, match="Upload a PDF"):
        tr.read_timetable("x.txt", b"hello")
    with pytest.raises(tr.ReadError, match="could not be opened"):
        tr.read_timetable("x.docx", b"not a docx")
    with pytest.raises(tr.ReadError, match="days and times"):
        tr.from_boxes([tr.Box(0, 0, "hello")])
