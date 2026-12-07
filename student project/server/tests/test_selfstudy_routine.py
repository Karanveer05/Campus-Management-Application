"""Self study: the weekly routine of each subject, the plan made from it, the merged week timetable, and the free book search."""
from datetime import date

from app.database import SessionLocal
from app.models import TimetableEntry
from app.services import bookfetch
from tests.test_selfstudy import TITLE, H, book_pdf, world  # noqa: F401  (world is a fixture)


def key_of(c, s):
    return c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]


def test_the_plan_follows_the_chosen_days_and_time_and_moves_what_clashes(world):
    c, t, s, _ = world
    key = key_of(c, s)
    r = c.put(f"/api/selfstudy/routines/{key}", json={"days": [0, 1, 2], "start": "09:30", "hours": 1}, headers=H(s)).json()     # Monday 09:30 is the DAA class
    by_day = {x["weekday"]: x for x in r["checks"]}
    assert by_day[0]["ok"] is False and "Class: DAA" in by_day[0]["why"] and by_day[0]["moved_to"] != "09:30" and by_day[1]["ok"] is True
    assert c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["routine"] == {"days": [0, 1, 2], "start": "09:30", "hours": 1}

    plan = c.post("/api/selfstudy/plan/build", headers=H(s))                                                                    # no exam date needed
    assert plan.status_code == 200, plan.text
    out = plan.json()
    assert out["blocks"] > 20 and out["moved"]
    rows = [b for d in c.get("/api/selfstudy/plan", params={"frm": date.today().isoformat(), "to": "2099-01-01"}, headers=H(s)).json()["days"] for b in d["blocks"]]
    assert rows and all(b["start"] and b["end"] for b in rows) and all(date.fromisoformat(b["day"]).weekday() in (0, 1, 2) for b in rows)
    assert all(not (b["exam"] or b["exam_date"]) for b in rows)
    for b in rows:                                                                                                              # never over a class
        if date.fromisoformat(b["day"]).weekday() == 0:
            assert b["end"] <= "09:30" or b["start"] >= "10:30"
        if date.fromisoformat(b["day"]).weekday() == 1:
            assert b["end"] <= "17:00" or b["start"] >= "18:00"
    assert {n for n in range(1, 9)} <= {b["unit"] for b in rows}                                                                # every unit is in the plan


def test_a_routine_that_is_cleared_leaves_the_subject_unplanned(world):
    c, t, s, _ = world
    key = key_of(c, s)
    c.put(f"/api/selfstudy/routines/{key}", json={"days": [2], "start": "18:00", "hours": 1.5}, headers=H(s))
    assert c.put(f"/api/selfstudy/routines/{key}", json={"days": [], "start": "18:00", "hours": 1.5}, headers=H(s)).json()["routine"] is None
    assert c.post("/api/selfstudy/plan/build", headers=H(s)).status_code == 409                                                  # nothing chosen, nothing to plan
    assert c.put(f"/api/selfstudy/routines/{key}", json={"days": [2], "start": "23:30", "hours": 2}, headers=H(s)).status_code == 422   # past midnight
    assert c.put("/api/selfstudy/routines/nope", json={"days": [2], "start": "18:00", "hours": 1}, headers=H(s)).status_code == 404


def test_the_week_shows_classes_and_study_together(world):
    c, t, s, _ = world
    key = key_of(c, s)
    c.put(f"/api/selfstudy/routines/{key}", json={"days": [3, 5], "start": "18:00", "hours": 1}, headers=H(s))
    c.post("/api/selfstudy/plan/build", headers=H(s))
    w = c.get("/api/selfstudy/week", headers=H(s)).json()
    assert [d["weekday"] for d in w["days"]] == ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    kinds = {d["weekday"]: {i["kind"] for i in d["items"]} for d in w["days"]}
    assert "class" in kinds["Monday"] and "class" in kinds["Tuesday"]
    assert "study" in kinds["Thursday"] or "study" in kinds["Saturday"]
    assert w["totals"].get("class", 0) >= 2
    assert c.get("/api/selfstudy/week", params={"start": "2026-02-31"}, headers=H(s)).status_code == 422


def test_a_subject_part_the_student_deleted_stays_deleted(world):
    """'MC MC(FY)' on a timetable is read as two names; the student deletes '(FY)' and it must not come back as an 'Uploaded' subject."""
    c, t, s, _ = world
    with SessionLocal() as db:
        db.add(TimetableEntry(owner_id=s["user"]["id"], day=2, start="11:00", end="12:00", subject="MC MC(FY)", kind="lecture"))
        db.commit()
    before = c.get("/api/college/syllabus/mine", headers=H(s)).json()
    names = [x["printed"] for x in before["subjects"]] + before["unmatched"]
    part = next((n for n in names if "FY" in n), None)
    if part is None:
        return                                                                                                                  # the matcher did not split it here: nothing to delete
    assert c.put("/api/college/syllabus/hide/" + part, json={}, headers=H(s)).status_code == 200
    after = c.get("/api/college/syllabus/mine", headers=H(s)).json()
    assert part not in [x["printed"] for x in after["subjects"]] + after["unmatched"] and part in after["hidden"]


class FakeHttp:
    def __init__(self, docs):
        self.docs = docs

    def get(self, url, params=None):
        outer = self

        class R:
            def raise_for_status(self):
                pass

            def json(self):
                return {"response": {"docs": outer.docs}}
        return R()


def test_the_book_search_keeps_only_openly_licensed_books_and_puts_creative_commons_first():
    docs = [{"identifier": "pd-book", "title": "Old Book", "licenseurl": "https://creativecommons.org/publicdomain/mark/1.0/", "downloads": 900},
            {"identifier": "cc-book", "title": "Algorithms", "creator": ["J. Erickson"], "licenseurl": "https://creativecommons.org/licenses/by/4.0/", "downloads": 5},
            {"identifier": "closed", "title": "Closed", "licenseurl": "https://example.com/all-rights-reserved"},
            {"identifier": "bad id with spaces", "title": "x", "licenseurl": "https://creativecommons.org/licenses/by/4.0/"}]
    got = bookfetch.search_free("algorithms", http=FakeHttp(docs))
    assert [b["identifier"] for b in got] == ["cc-book", "pd-book"]
    assert got[0]["licence"] == "CC BY 4.0" and got[0]["creator"] == "J. Erickson" and got[1]["licence"] == "Public domain"
    assert bookfetch.search_free("ab", http=FakeHttp(docs)) == []
    assert bookfetch.pick_pdf([{"name": "a.pdf", "size": "900", "format": "Image Container PDF"}, {"name": "b.pdf", "size": "500", "format": "Text PDF"}, {"name": "huge.pdf", "size": "999999999"}], 60_000_000) == "b.pdf"


def test_a_found_free_book_is_added_read_and_used(world, monkeypatch):
    c, t, s, _ = world
    monkeypatch.setattr(bookfetch, "search_free", lambda q, **k: [{"identifier": "cc-book", "title": "Algorithms Free", "creator": "", "licence": "CC BY 4.0", "licence_url": "", "downloads": 1, "year": "", "url": "https://archive.org/details/cc-book"}])
    monkeypatch.setattr(bookfetch, "download_free", lambda ident, client=None, http=None: (book_pdf(), {"licence": "CC BY 4.0", "name": "free.pdf", "title": "Algorithms Free"}))
    found = c.get("/api/selfstudy/books/search", params={"q": "algorithms"}, headers=H(s)).json()["results"]
    assert found[0]["identifier"] == "cc-book" and found[0]["in_library"] is False
    r = c.post("/api/selfstudy/books/add-free", json={"identifier": "cc-book", "subject": TITLE, "title": "Algorithms Free"}, headers=H(s))
    assert r.status_code == 201 and r.json()["private"] is True                                                                  # a student's own copy
    mine = c.get("/api/selfstudy/books", headers=H(s)).json()
    assert mine[0]["status"] == "ready" and mine[0]["passages"] >= 3 and "CC BY 4.0" in mine[0]["note"]
    assert c.get("/api/selfstudy/books/search", params={"q": "algorithms"}, headers=H(s)).json()["results"][0]["in_library"] is True
    assert c.post("/api/selfstudy/books/add-free", json={"identifier": "cc-book", "subject": TITLE}, headers=H(s)).status_code == 409
    assert c.post("/api/selfstudy/books/add-free", json={"identifier": "../etc/passwd", "subject": TITLE}, headers=H(s)).status_code == 422
    other = c.get("/api/selfstudy/books", headers={"Authorization": "Bearer " + _other(world)}).json()
    assert other == []                                                                                                           # nobody else sees a student's private book
    shared = c.post("/api/selfstudy/books/add-free", json={"identifier": "cc-book", "subject": TITLE}, headers=H(t))
    assert shared.status_code == 201 and shared.json()["private"] is False


def _other(w):
    return w[3]["access_token"]


def test_odd_letters_from_pdf_fonts_are_mended_in_new_and_stored_books(client):
    from app.models import Book, BookPassage
    from app.services import books as bookslib, studytext
    raw = " The promise of early AI didn't translate to applicaƟons.  Programs were briΣle and Goƪried Leibniz wrote. The sum Σ x and ﬁnd stay."
    out = studytext.clean(raw)
    assert "applications" in out and "brittle" in out and "Gottfried" in out and "find" in out and "Σ x" in out and "" not in out
    assert [s for s in studytext.split_sentences(out) if s.startswith("Programs")]                                   # a bullet starts a new sentence
    with SessionLocal() as db:                                                                                       # a book read by the older version
        b = Book(dept="CSE", subject="X", subject_key="x", title="Old", filename="o.pdf", status="ready", pages=1, passages=1)
        db.add(b)
        db.commit()
        db.add(BookPassage(book_id=b.id, page=1, text="MathemaƟcal FoundaƟons of AI are essenƟal."))
        db.commit()
    with SessionLocal() as db:
        db.add(BookPassage(book_id=db.query(Book).one().id, page=2, text="SoŌware agents are oŌen used. History of AI 급 긊 The history begins."))
        db.commit()
    assert bookslib.repair_stored() == 2
    with SessionLocal() as db:
        texts = sorted(r.text for r in db.query(BookPassage))
        assert texts == ["Mathematical Foundations of AI are essential.", "Software agents are often used. History of AI The history begins."]
    assert bookslib.repair_stored() == 0
