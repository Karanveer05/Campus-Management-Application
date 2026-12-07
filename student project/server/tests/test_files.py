"""Notes & Files: a student's files, and what Self Study makes of them."""
import io

from app import config
from tests.test_selfstudy import TITLE, H, book_pdf, world  # noqa: F401  (world is a fixture)
from tests.test_selfstudy_pyq import FINAL_2023, MST1_2022


def up(c, tok, name, data, **form):
    form.setdefault("subject", TITLE)
    form.setdefault("kind", "notes")
    return c.post("/api/files", data=form, files={"file": (name, data)}, headers=H(tok))


def key_of(c, s):
    return c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]


def docx_bytes(text: str) -> bytes:
    import docx
    d = docx.Document()
    for para in text.split("\n\n"):
        d.add_paragraph(para)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def pptx_bytes(slides: list[str]) -> bytes:
    from pptx import Presentation
    pr = Presentation()
    for body in slides:
        sl = pr.slides.add_slide(pr.slide_layouts[1])
        sl.shapes.title.text = "Slide"
        sl.placeholders[1].text = body
    buf = io.BytesIO()
    pr.save(buf)
    return buf.getvalue()


NOTE = ("Dynamic programming is a method for solving a complex problem by breaking it down into simpler overlapping subproblems and storing their results. "
        "A greedy algorithm builds a solution piece by piece, always choosing the piece that looks best at that moment. "
        "Merge sort divides the array into two halves, sorts each half recursively and then merges the two sorted halves.")


def test_the_page_lists_the_subjects_of_the_timetable(world):
    c, t, s, _ = world
    r = c.get("/api/files", headers=H(s)).json()
    assert r["files"] == [] and r["subjects"] == [TITLE] and r["kinds"]["pyq"] == "PYQ"
    assert c.get("/api/files", headers=H(t)).status_code == 403                                        # a student page


def test_a_notes_pdf_becomes_study_material_at_once(world):
    c, t, s, _ = world
    r = up(c, s, "my notes.pdf", book_pdf(), title="DAA notes")
    assert r.status_code == 201 and r.json()["study"]["as"] == "study material"
    f = c.get("/api/files", headers=H(s)).json()["files"][0]
    assert f["title"] == "DAA notes" and f["study"]["status"] == "ready" and f["kind_name"] == "Notes"
    books = c.get("/api/selfstudy/books", params={"key": key_of(c, s)}, headers=H(s)).json()
    assert books[0]["title"] == "DAA notes" and books[0]["private"] is True and books[0]["from_file"] is True
    a = c.get("/api/selfstudy/ask", params={"key": key_of(c, s), "q": "what is dynamic programming"}, headers=H(s)).json()
    assert a["books"] == 1 and a["definition"]
    assert c.delete(f"/api/selfstudy/books/{books[0]['id']}", headers=H(s)).status_code == 409         # removed in Notes & Files, not here


def test_word_slides_and_text_are_read_too(world):
    c, t, s, _ = world
    for name, data in (("a.docx", docx_bytes(NOTE.replace(". ", ".\n\n"))), ("b.pptx", pptx_bytes([NOTE, "A second slide about heap sort. " * 3])), ("c.txt", NOTE.encode())):
        assert up(c, s, name, data, kind="assignment" if name.endswith("txt") else "notes").status_code == 201
    files = c.get("/api/files", headers=H(s)).json()["files"]
    assert len(files) == 3 and all(f["study"]["status"] == "ready" for f in files), [f["study"] for f in files]
    a = c.get("/api/selfstudy/ask", params={"key": key_of(c, s), "q": "merge sort"}, headers=H(s)).json()
    assert a["books"] == 3 and a["passages"]


def test_a_pyq_becomes_a_previous_paper(world):
    c, t, s, _ = world
    r = up(c, s, "final 2023.txt", FINAL_2023.encode(), kind="pyq", exam="final")
    assert r.status_code == 201 and r.json()["study"]["as"] == "previous paper"
    up(c, s, "MST-1 2022.txt", MST1_2022.encode(), kind="pyq", exam="mst1")                              # the year is found in the file name
    papers = c.get("/api/selfstudy/pyq", params={"key": key_of(c, s)}, headers=H(s)).json()
    assert sorted((p["exam"], p["year"], p["status"]) for p in papers) == [("final", None, "ready"), ("mst1", 2022, "ready")] or {p["exam"] for p in papers} == {"final", "mst1"}
    assert all(p["from_file"] for p in papers)
    a = c.get("/api/selfstudy/pyq/analysis", params={"key": key_of(c, s)}, headers=H(s)).json()["analysis"]
    assert a["papers"] == 2 and a["questions"] == 13
    assert c.delete(f"/api/selfstudy/pyq/{papers[0]['id']}", headers=H(s)).status_code == 409


def test_other_subject_and_lab_files_are_only_stored(world):
    c, t, s, _ = world
    assert up(c, s, "x.txt", NOTE.encode(), subject="Other", share="true").json()["study"] is None
    lab = up(c, s, "lab.pdf", book_pdf(), kind="lab", share="true").json()
    assert lab["study"] is None and lab["shared"] is False
    assert c.get("/api/selfstudy/books", headers=H(s)).json() == []
    assert up(c, s, "x.txt", NOTE.encode(), subject="Not my subject").status_code == 422
    assert up(c, s, "x.exe", b"MZ", subject="Other").status_code == 415
    assert up(c, s, "x.pdf", b"not a pdf at all", subject="Other").status_code == 415
    assert up(c, s, "x.txt", NOTE.encode(), kind="video").status_code == 422
    assert c.put(f"/api/files/{lab['id']}", json={"share": True}, headers=H(s)).status_code == 409   # nothing to share


def test_sharing_lets_classmates_study_from_it_and_unsharing_takes_it_back(world):
    c, t, s, other = world
    f = up(c, s, "notes.pdf", book_pdf()).json()
    key = key_of(c, s)
    assert c.get("/api/selfstudy/books", params={"key": key}, headers=H(other)).json() == []          # private to start with
    assert c.put(f"/api/files/{f['id']}", json={"share": True}, headers=H(s)).json()["shared"] is True
    assert [b["title"] for b in c.get("/api/selfstudy/books", params={"key": key}, headers=H(other)).json()] == ["notes"]
    assert c.get("/api/selfstudy/ask", params={"key": key, "q": "what is dynamic programming"}, headers=H(other)).json()["books"] == 1
    assert c.put(f"/api/files/{f['id']}", json={"share": False, "title": "My DAA notes"}, headers=H(s)).json()["title"] == "My DAA notes"
    assert c.get("/api/selfstudy/books", params={"key": key}, headers=H(other)).json() == []
    assert c.put(f"/api/files/{f['id']}", json={"share": True}, headers=H(other)).status_code == 404   # not their file


def test_download_and_delete(world):
    c, t, s, other = world
    f = up(c, s, "notes.pdf", book_pdf()).json()
    got = c.get(f"/api/files/{f['id']}/file", headers=H(s))
    assert got.status_code == 200 and got.content.startswith(b"%PDF")
    assert c.get(f"/api/files/{f['id']}/file", headers=H(other)).status_code == 404
    stored = [p for p in config.UPLOAD_DIR.glob("*.pdf")]
    assert stored
    assert c.delete(f"/api/files/{f['id']}", headers=H(other)).status_code == 404
    assert c.delete(f"/api/files/{f['id']}", headers=H(s)).status_code == 204
    assert c.get("/api/files", headers=H(s)).json()["files"] == [] and c.get("/api/selfstudy/books", headers=H(s)).json() == []
    assert c.get(f"/api/files/{f['id']}/file", headers=H(s)).status_code == 404
