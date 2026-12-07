"""The in-app file viewer's preview of Word / Excel / PowerPoint files, and clearing notifications."""
import io
import zipfile

from docx import Document
from openpyxl import Workbook
from pptx import Presentation

from tests.test_hod import D, dept  # noqa: F401  (dept is a fixture)
from tests.test_owner import H


def _docx():
    d = Document()
    d.add_heading("Unit 2: Normalisation", level=1)
    d.add_paragraph("First normal form removes repeating groups.")
    d.add_paragraph("Atomic values", style="List Bullet")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text, t.cell(1, 0).text, t.cell(1, 1).text = "Form", "Rule", "2NF", "No partial dependency"
    b = io.BytesIO(); d.save(b); return b.getvalue()


def _xlsx():
    wb = Workbook(); ws = wb.active; ws.title = "Marks"
    ws.append(["Roll", "Name", "Marks"]); ws.append([1, "Asha", 17.0]); ws.append([2, "Ravi", 12.5])
    wb.create_sheet("Empty")
    b = io.BytesIO(); wb.save(b); return b.getvalue()


def _pptx():
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = "Joins"
    s.placeholders[1].text = "Inner join\nLeft join"
    b = io.BytesIO(); prs.save(b); return b.getvalue()


def _send(c, who, name, data):
    return c.post("/api/preview", files={"file": (name, data, "application/octet-stream")}, headers=H(who))


def test_word_excel_and_powerpoint_files_are_shown_as_text_tables_and_slides(dept):  # noqa: F811
    c, s = dept["c"], dept["studs"][0]
    r = _send(c, s, "notes.docx", _docx())
    assert r.status_code == 200, r.text
    blocks = r.json()["blocks"]
    assert r.json()["kind"] == "doc" and blocks[0] == {"t": "h", "level": 1, "text": "Unit 2: Normalisation"}
    assert {"t": "li", "text": "Atomic values"} in blocks and any(b["t"] == "table" and b["rows"][1] == ["2NF", "No partial dependency"] for b in blocks)
    r = _send(c, s, "marks.xlsx", _xlsx()).json()
    assert r["kind"] == "sheet" and r["sheets"][0] == {"name": "Marks", "rows": [["Roll", "Name", "Marks"], ["1", "Asha", "17"], ["2", "Ravi", "12.5"]], "more": False}
    assert r["sheets"][1]["rows"] == []
    r = _send(c, s, "talk.pptx", _pptx()).json()
    assert r["kind"] == "slides" and r["slides"][0]["title"] == "Joins" and r["slides"][0]["lines"] == ["Inner join", "Left join"]


def test_the_preview_refuses_what_it_cannot_or_should_not_read(dept):  # noqa: F811
    c, s = dept["c"], dept["studs"][0]
    assert _send(c, s, "photo.jpg", b"\xff\xd8\xff").status_code == 415                                 # the browser shows pictures itself
    assert _send(c, s, "broken.docx", b"not a word file").status_code == 422
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * (210 * 1024 * 1024))                                  # tiny file, 210 MB unpacked
    assert _send(c, s, "bomb.docx", bomb.getvalue()).status_code == 413
    assert c.post("/api/preview", files={"file": ("notes.docx", _docx(), "application/octet-stream")}).status_code == 401


def test_clear_all_deletes_only_my_own_notifications(dept):  # noqa: F811
    c, s, other = dept["c"], dept["studs"][0], dept["studs"][1]
    c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": [s["user"]["id"], other["user"]["id"]]}, headers=H(dept["hod"]))
    for who, day in ((s, 30), (other, 31)):
        lid = c.post("/api/leaves", json={"kind": "Casual", "from_date": D(day), "to_date": D(day), "reason": "Family function"}, headers=H(who)).json()["id"]
        c.post(f"/api/leaves/{lid}/decide", json={"approve": True}, headers=H(dept["mentor"]))
    assert c.get("/api/notifications", headers=H(s)).json()["items"] and c.get("/api/notifications", headers=H(other)).json()["items"]
    assert c.delete("/api/notifications", headers=H(s)).status_code == 204
    assert c.get("/api/notifications", headers=H(s)).json() == {"unread": 0, "items": []}
    assert c.get("/api/notifications", headers=H(other)).json()["items"]                                  # someone else's stay
    assert c.delete("/api/notifications").status_code == 401
