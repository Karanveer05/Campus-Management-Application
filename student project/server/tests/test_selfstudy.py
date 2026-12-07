"""Self study: books, ask, plan with exam dates, free slots without clashes, the daily quiz."""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.database import SessionLocal
from app.models import CurriculumSubject, Todo, TimetableEntry
from tests.conftest import register_student, register_teacher

TEXT = Path(__file__).parent / "fixtures" / "study_book_text.txt"
TITLE = "Design and Analysis of Algorithms"


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def book_pdf() -> bytes:
    import pymupdf
    doc = pymupdf.open()
    for text in TEXT.read_text(encoding="utf-8").split("=====\n"):
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(40, 40, 555, 800), text, fontsize=9)
    return doc.tobytes()


def units():
    spec = [(1, "Introduction", 4, ["Algorithm design", "Performance analysis", "Asymptotic notations", "Recurrences"]), (2, "Divide and Conquer", 5, ["General method", "Merge sort", "Quick sort", "Strassen"]),
            (3, "Graph Traversal", 6, ["Representation of graphs", "Breadth first search", "Depth first search", "Topological sorting"]), (4, "Greedy Algorithms", 7, ["Prim", "Kruskal", "Dijkstra", "Huffman coding"]),
            (5, "Dynamic Programming", 7, ["Multistage graphs", "Matrix chain multiplication", "Floyd Warshall", "0/1 Knapsack"]), (6, "String Matching", 5, ["Brute force", "Rabin Karp", "KMP"]),
            (7, "Backtracking", 5, ["N-Queens", "Sum of subsets", "Graph coloring"]), (8, "NP Completeness", 6, ["Classes P and NP", "Reductions", "Approximation algorithms"])]
    return [{"no": n, "title": t, "hours": h, "topics": tp, "text": ", ".join(tp)} for n, t, h, tp in spec]


@pytest.fixture()
def world(client):
    t = register_teacher(client, 1)
    s = client.post("/api/auth/register/student", json={"name": "Study Kid", "email": "kid@x.com", "password": "Strong@1234", "crn": "5001", "urn": "5002", "year": 3, "branch": "cse", "section": "a",
                                                          "subsection": "a1", "semester": 5}).json()
    other = client.post("/api/auth/register/student", json={"name": "Other Kid", "email": "kid2@x.com", "password": "Strong@1234", "crn": "5003", "urn": "5004", "year": 3, "branch": "cse", "section": "a",
                                                              "subsection": "a2", "semester": 5}).json()
    with SessionLocal() as db:
        db.add(CurriculumSubject(dept="CSE", code="CCS113", title=TITLE, semester=5, scheme="2024", credits="4", ltp="3-0-2", kind="Integrated",
                                 data_json=json.dumps({"units": units(), "outcomes": [], "experiments": [], "books": []}), content_hash="x", source_url="x"))
        for uid in (s["user"]["id"], other["user"]["id"]):
            db.add(TimetableEntry(owner_id=uid, day=0, start="09:30", end="10:30", subject="DAA", kind="lecture"))
            db.add(TimetableEntry(owner_id=uid, day=1, start="17:00", end="18:00", subject="DAA", kind="lecture"))
        db.commit()
    return client, t, s, other


def next_weekday(wd: int, after: int = 3) -> date:
    d = date.today() + timedelta(days=after)
    while d.weekday() != wd:
        d += timedelta(days=1)
    return d


def exam_dates():
    t = date.today()
    return {"mst1": (t + timedelta(days=12)).isoformat(), "mst2": (t + timedelta(days=30)).isoformat(), "final": (t + timedelta(days=50)).isoformat()}


# ---------------------------------------------------------------------------------- books and asking
def test_a_teacher_adds_a_shared_book_a_student_adds_a_private_one_and_ask_quotes_the_book(world):
    c, t, s, other = world
    r = c.post("/api/selfstudy/books", data={"subject": TITLE, "title": "Algorithms Basics"}, files={"file": ("algo.pdf", book_pdf())}, headers=H(t))
    assert r.status_code == 201 and r.json()["private"] is False
    shared = c.get(f"/api/selfstudy/books/{r.json()['id']}", headers=H(t)).json()
    assert shared["status"] == "ready" and shared["passages"] >= 3 and shared["pages"] == 3
    mine = c.post("/api/selfstudy/books", data={"subject": TITLE, "title": "My notes"}, files={"file": ("n.pdf", book_pdf())}, headers=H(s))
    assert mine.json()["private"] is True
    seen = {b["title"] for b in c.get("/api/selfstudy/books", headers=H(s)).json()}
    assert seen == {"Algorithms Basics", "My notes"}
    assert {b["title"] for b in c.get("/api/selfstudy/books", headers=H(other)).json()} == {"Algorithms Basics"}               # another student does not see my private book
    assert c.post("/api/selfstudy/books", data={"subject": TITLE}, files={"file": ("x.txt", b"hello")}, headers=H(s)).status_code == 422
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    a = c.get("/api/selfstudy/ask", params={"key": key, "q": "what is dynamic programming"}, headers=H(s)).json()
    assert a["definition"] and "overlapping subproblems" in a["definition"]["sentence"] and a["definition"]["page"] == 3 and a["definition"]["book"] in ("Algorithms Basics", "My notes")
    assert a["passages"] and any(x["key"] for p in a["passages"] for x in p["sentences"]) and a["books"] == 2
    b = c.get("/api/selfstudy/ask", params={"key": key, "q": "quick sort pivot"}, headers=H(s)).json()
    assert "pivot" in " ".join(x["t"] for x in b["passages"][0]["sentences"]).lower() and b["passages"][0]["page"] == 2
    assert c.delete(f"/api/selfstudy/books/{mine.json()['id']}", headers=H(other)).status_code == 404                                # not even visible to someone else
    assert c.delete(f"/api/selfstudy/books/{mine.json()['id']}", headers=H(s)).status_code == 204


def test_an_unreadable_file_is_reported_not_crashed(world):
    c, t, s, _ = world
    import pymupdf
    doc = pymupdf.open(); doc.new_page()
    r = c.post("/api/selfstudy/books", data={"subject": TITLE}, files={"file": ("blank.pdf", doc.tobytes())}, headers=H(t))
    st = c.get(f"/api/selfstudy/books/{r.json()['id']}", headers=H(t)).json()
    assert st["status"] == "failed" and st["note"]


# ---------------------------------------------------------------------------------- exams and the plan
def test_exam_scope_defaults_to_part_a_part_b_and_everything_and_the_student_can_edit_it(world):
    c, t, s, _ = world
    sub = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]
    assert sub["title"] == TITLE and [u["part"] for u in sub["units"]] == list("AAAABBBB")
    assert sub["exams"]["mst1"]["units"] == [1, 2, 3, 4] and sub["exams"]["mst2"]["units"] == [5, 6, 7, 8] and sub["exams"]["final"]["units"] == list(range(1, 9))
    d = exam_dates()
    assert c.put(f"/api/selfstudy/exams/{sub['key']}", json={"kind": "mst1", "date": d["mst1"], "units": [1, 2, 3]}, headers=H(s)).json()["units"] == [1, 2, 3]
    assert c.put(f"/api/selfstudy/exams/{sub['key']}", json={"kind": "mst1", "date": "2026-02-31"}, headers=H(s)).status_code == 422
    assert c.put(f"/api/selfstudy/exams/{sub['key']}", json={"kind": "midterm", "date": d["mst1"]}, headers=H(s)).status_code == 422
    assert c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["exams"]["mst1"]["units"] == [1, 2, 3]
    assert c.put(f"/api/selfstudy/exams/{sub['key']}", json={"kind": "mst1", "date": None}, headers=H(s)).status_code == 200            # clearing a date
    assert c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["exams"]["mst1"]["date"] is None


def set_exams(c, s):
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    d = exam_dates()
    for kind in ("mst1", "mst2", "final"):
        assert c.put(f"/api/selfstudy/exams/{key}", json={"kind": kind, "date": d[kind]}, headers=H(s)).status_code == 200
    return key, d


def test_the_plan_covers_every_unit_before_each_exam_within_the_daily_hours(world):
    c, t, s, _ = world
    assert c.post("/api/selfstudy/plan/build", headers=H(s)).status_code == 409                                                       # no exam dates yet
    key, d = set_exams(c, s)
    assert c.put("/api/selfstudy/settings", json={"hours_per_day": 2.5, "window_start": "17:00", "window_end": "22:00", "weekend_start": "09:00", "weekend_end": "21:00"}, headers=H(s)).status_code == 200
    r = c.post("/api/selfstudy/plan/build", headers=H(s)).json()
    assert r["blocks"] > 20 and r["info"]["unscheduled"] == 0
    plan = c.get("/api/selfstudy/plan", params={"frm": date.today().isoformat(), "to": d["final"]}, headers=H(s)).json()
    blocks = [b for day in plan["days"] for b in day["blocks"]]
    assert all(b["day"] < b["exam_date"] for b in blocks) and all(0.5 <= b["hours"] <= 2.0 for b in blocks)
    assert all(day["hours"] <= 2.5 + 1e-9 for day in plan["days"])
    studied = {(b["exam"], b["unit"]) for b in blocks if not b["revision"]}
    assert {("MST 1", n) for n in (1, 2, 3, 4)} <= studied and {("MST 2", n) for n in (5, 6, 7, 8)} <= studied                       # Part A for MST 1, Part B for MST 2
    assert not any(b["exam"] == "MST 1" and b["unit"] > 4 for b in blocks)
    assert any(b["revision"] and b["exam"] == "Final exam" for b in blocks) and all(b["start"] is None for b in blocks)
    assert max(b["day"] for b in blocks if b["exam"] == "MST 1") < d["mst1"]


def test_not_enough_time_is_said_plainly(world):
    c, t, s, _ = world
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    c.put(f"/api/selfstudy/exams/{key}", json={"kind": "final", "date": (date.today() + timedelta(days=3)).isoformat()}, headers=H(s))
    c.put("/api/selfstudy/settings", json={"hours_per_day": 1, "window_start": "17:00", "window_end": "22:00", "weekend_start": "09:00", "weekend_end": "21:00"}, headers=H(s))
    r = c.post("/api/selfstudy/plan/build", headers=H(s)).json()
    assert r["info"]["unscheduled"] > 0 and any("not enough time" in w.lower() for w in r["warnings"])


# ---------------------------------------------------------------------------------- free slots: no clash with classes and other things
def test_chosen_times_never_clash_with_classes_todos_or_other_study(world):
    c, t, s, _ = world
    key, d = set_exams(c, s)
    c.put("/api/selfstudy/settings", json={"hours_per_day": 3, "window_start": "09:00", "window_end": "22:00", "weekend_start": "09:00", "weekend_end": "21:00"}, headers=H(s))
    mon = next_weekday(0, after=1)
    with SessionLocal() as db:
        db.add(Todo(user_id=s["user"]["id"], title="Submit lab file", due_date=mon.isoformat(), due_time="15:00", status="todo"))
        db.commit()
    c.post("/api/selfstudy/plan/build", headers=H(s))
    day = c.get(f"/api/selfstudy/day/{mon.isoformat()}", headers=H(s)).json()
    assert any(b["why"] == "Class: DAA" and (b["start"], b["end"]) == ("09:30", "10:30") for b in day["busy"]) and any(b["why"].startswith("To-do") for b in day["busy"])
    assert all(not (f["start"] < "10:30" and f["end"] > "09:30") for f in day["free"])                                                  # the class hour is not offered
    block = next(b for b in day["blocks"] if b["status"] == "planned")
    assert block["options"] and all(not (o["start"] < "10:30" and o["end"] > "09:30") for o in block["options"])
    clash = c.put(f"/api/selfstudy/blocks/{block['id']}", json={"start": "09:45"}, headers=H(s))
    assert clash.status_code == 409 and "Class: DAA" in clash.json()["detail"]
    todo_clash = c.put(f"/api/selfstudy/blocks/{block['id']}", json={"start": "14:30"}, headers=H(s))
    assert todo_clash.status_code == 409 and "To-do" in todo_clash.json()["detail"]
    pick = block["options"][0]
    ok = c.put(f"/api/selfstudy/blocks/{block['id']}", json={"start": pick["start"]}, headers=H(s))
    assert ok.status_code == 200 and (ok.json()["start"], ok.json()["end"]) == (pick["start"], pick["end"])
    other = [b for b in day["blocks"] if b["id"] != block["id"]]
    if other:
        again = c.put(f"/api/selfstudy/blocks/{other[0]['id']}", json={"start": pick["start"]}, headers=H(s))
        assert again.status_code == 409 and "Self study" in again.json()["detail"]                                                     # two sessions cannot share a time
    assert c.put(f"/api/selfstudy/blocks/{block['id']}", json={"status": "done"}, headers=H(s)).json()["status"] == "done"
    assert c.put(f"/api/selfstudy/blocks/{block['id']}", json={"clear": True}, headers=H(s)).json()["start"] is None
    late = c.put(f"/api/selfstudy/blocks/{block['id']}", json={"day": d["mst1"]}, headers=H(s))
    assert late.status_code == 409 or block["exam_date"] > d["mst1"]


def test_nobody_else_can_touch_my_sessions(world):
    c, t, s, other = world
    set_exams(c, s)
    c.post("/api/selfstudy/plan/build", headers=H(s))
    bid = c.get("/api/selfstudy/plan", headers=H(s)).json()["days"][0]["blocks"][0]["id"]
    assert c.put(f"/api/selfstudy/blocks/{bid}", json={"status": "done"}, headers=H(other)).status_code == 404
    assert c.get("/api/selfstudy/plan", headers=H(other)).json()["days"] == []


# ---------------------------------------------------------------------------------- the daily quiz
def test_the_daily_quiz_is_ten_to_twenty_questions_with_answers_only_after_submitting(world):
    c, t, s, _ = world
    c.post("/api/selfstudy/books", data={"subject": TITLE, "title": "Algorithms Basics"}, files={"file": ("algo.pdf", book_pdf())}, headers=H(t))
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    q = c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()
    assert 10 <= len(q["questions"]) <= 20 and q["finished"] is False
    assert all("answer" not in x and "explain" not in x for x in q["questions"])
    assert {x["type"] for x in q["questions"]} <= {"mcq", "tf", "fill"} and all(len(x["options"]) == 4 for x in q["questions"] if x["type"] == "mcq")
    again = c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()
    assert again["id"] == q["id"] and [x["q"] for x in again["questions"]] == [x["q"] for x in q["questions"]]                        # the same quiz all day
    res = c.post(f"/api/selfstudy/quiz/{q['id']}/submit", json={"answers": [0] * len(q["questions"])}, headers=H(s)).json()
    assert res["finished"] and res["total"] == len(q["questions"]) and 0 <= res["score"] <= res["total"]
    r = res["result"]["results"]
    assert len(r) == res["total"] and all(x["explain"] and "correct" in x for x in r) and any("page" in x["explain"] for x in r)         # the book's own sentence, with its page
    assert sum(x["ok"] for x in r) == res["score"]
    done = c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()
    assert done["finished"] and done["result"]["score"] == res["score"]
    hist = c.get("/api/selfstudy/quiz/history", headers=H(s)).json()
    assert hist["attempts"][0]["score"] == res["score"] and hist["average"] is not None
    assert c.post(f"/api/selfstudy/quiz/{q['id']}/submit", json={"answers": []}, headers=H(c.post('/api/auth/login', json={'email': 'kid2@x.com', 'password': 'Strong@1234'}).json())).status_code == 404


def test_without_a_book_the_quiz_comes_from_the_syllabus(world):
    c, t, s, _ = world
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    q = c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()
    assert 10 <= len(q["questions"]) <= 20
    res = c.post(f"/api/selfstudy/quiz/{q['id']}/submit", json={"answers": [1] * len(q["questions"])}, headers=H(s)).json()
    assert all(x["explain"].startswith(("Unit", "True", "False", "The syllabus")) or "Unit" in x["explain"] for x in res["result"]["results"])
    assert c.get("/api/selfstudy/quiz/today", params={"key": "nosuchsubject"}, headers=H(s)).status_code == 404


def test_answers_are_marked_fairly():
    from app.services import quizgen
    qs = [{"id": 0, "type": "mcq", "q": "q", "options": ["a", "b", "c", "d"], "answer": 2, "explain": "e"}, {"id": 1, "type": "tf", "q": "q", "answer": False, "explain": "e"},
          {"id": 2, "type": "fill", "q": "q", "answer": "Master Theorem", "accept": ["master theorem"], "explain": "e"}]
    g = quizgen.grade(qs, [2, False, " master  theorem. "])
    assert g["score"] == 3 and [r["ok"] for r in g["results"]] == [True, True, True]
    g = quizgen.grade(qs, [1, True, "heap"])
    assert g["score"] == 0 and g["results"][0]["correct"] == "c" and g["results"][1]["correct"] == "False" and g["results"][2]["correct"] == "Master Theorem"
    assert quizgen.grade(qs, [])["score"] == 0


# ---------------------------------------------------------------------------------- the books the syllabus names
def test_the_syllabus_reader_keeps_reference_books_and_online_links_with_wrapped_addresses():
    from app.services import gndec_syllabus
    text = (Path(__file__).parent / "fixtures" / "gndec_syllabus_sample.txt").read_text(encoding="utf-8")
    c = {x["code"]: x for x in gndec_syllabus.parse_syllabus(text)}["CCS113"]
    assert len(c["books"]) == 3 and len(c["reference"]) == 4 and c["reference"][0].startswith("M. T. Goodrich")
    assert c["online"] == ["https://www.coursera.org/learn/cpsc-8400-design-and-analysis-of-algorithms", "https://www.classcentral.com/course/youtube-computer-sc-design-analysis-of-algorithms-47664"]


def test_only_open_pdfs_count_as_free_books():
    from app.services import bookfetch
    assert bookfetch.is_open("https://discrete.openmathbooks.org/pdfs/dmoi-tablet.pdf") and bookfetch.is_open("https://ocw.mit.edu/courses/x/notes.pdf")
    assert not bookfetch.is_open("http://index-of.es/Varios-2/Compilers.pdf") and not bookfetch.is_open("https://www.coursera.org/learn/x") and not bookfetch.is_open("https://ocw.mit.edu/courses/6-006/")
    assert [bookfetch.kind_of(u) for u in ("https://youtu.be/abc", "https://www.youtube.com/watch?v=1", "https://nptel.ac.in/courses/106", "https://x.edu/a.pdf", "https://x.edu/a")] == ["video", "video", "course", "pdf", "page"]
    entry = 'T. H. Cormen, C. E. Leiserson, “Introduction to Algorithms”, PHI, 3rd Edition, 2009.'
    assert bookfetch.listed_title(entry) == "Introduction to Algorithms" and bookfetch.in_library(entry, ["Introduction to Algorithms (3rd edition)"]) and not bookfetch.in_library(entry, ["Operating Systems"])


class FakeClient:
    def __init__(self, files):
        self.files, self.asked = files, []

    def get_bytes(self, url):
        from app.services import gndec
        self.asked.append(url)
        if url not in self.files:
            raise gndec.FetchError("The college website answered 404")
        return self.files[url]


def test_the_free_pdfs_a_syllabus_links_to_are_added_and_nothing_else_is_downloaded(world):
    c, t, s, _ = world
    from app.models import Book
    from app.services import bookfetch
    good, other, dead = "https://ocw.mit.edu/courses/algo/notes.pdf", "http://index-of.es/Varios-2/Compilers.pdf", "https://nptel.ac.in/content/missing.pdf"
    with SessionLocal() as db:
        row = db.query(CurriculumSubject).filter_by(code="CCS113").one()
        data = json.loads(row.data_json)
        data["online"] = [good, other, dead, "https://youtu.be/abc", "https://www.coursera.org/learn/x"]
        row.data_json = json.dumps(data)
        db.commit()
    fake = FakeClient({good: book_pdf(), other: book_pdf()})
    out = bookfetch.fetch_open_books("CSE", client=fake)
    assert out["links"] == 5 and out["open_pdfs"] == 2 and out["added"] == 1 and out["links_only"] == 3 and len(out["failed"]) == 1                       # only open sources were tried
    assert fake.asked == [good, dead]                                                                                                              # the pirate-looking host, video and course were never requested
    with SessionLocal() as db:
        b = db.query(Book).filter_by(source_url=good).one()
        assert b.status == "ready" and b.passages >= 3 and b.uploaded_by is None and not b.private and b.subject == TITLE
    assert bookfetch.fetch_open_books("CSE", client=FakeClient({good: book_pdf()}))["already"] == 1                                                 # a second look adds nothing twice
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    a = c.get("/api/selfstudy/ask", params={"key": key, "q": "what is dynamic programming"}, headers=H(s)).json()
    assert a["definition"] and a["books"] == 1                                                                                                     # students study from the fetched book at once
    assert c.delete(f"/api/selfstudy/books/{b.id}", headers=H(t)).status_code == 204                                                               # a teacher can remove it


def test_a_student_sees_what_the_syllabus_names_and_what_is_in_the_library(world):
    c, t, s, _ = world
    with SessionLocal() as db:
        row = db.query(CurriculumSubject).filter_by(code="CCS113").one()
        data = json.loads(row.data_json)
        data.update(books=["T. H. Cormen, “Introduction to Algorithms”, PHI, 3rd Edition, 2009.", "P. H. Dave, “Design and Analysis of Algorithms”, Pearson, 2007."], reference=["S. Sridhar, “Design and Analysis of Algorithms”, Oxford, 2014."],
                    online=["https://ocw.mit.edu/a.pdf", "https://youtu.be/abc"])
        row.data_json = json.dumps(data)
        db.commit()
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    c.post("/api/selfstudy/books", data={"subject": TITLE, "title": "Introduction to Algorithms"}, files={"file": ("a.pdf", book_pdf())}, headers=H(t))
    r = c.get("/api/selfstudy/syllabus-books", params={"key": key}, headers=H(s)).json()
    assert [(b["title"], b["in_library"]) for b in r["textbooks"]] == [("Introduction to Algorithms", True), ("Design and Analysis of Algorithms", False)]
    assert [(o["kind"], o["open"]) for o in r["online"]] == [("pdf", True), ("video", False)] and r["reference"][0]["in_library"] is False
    allv = c.get("/api/selfstudy/syllabus-books/all", headers=H(t)).json()
    assert allv[0]["title"] == TITLE and allv[0]["books_in_library"] == 1
    assert c.get("/api/selfstudy/syllabus-books/all", headers=H(s)).status_code == 403                                                              # students use their own list
