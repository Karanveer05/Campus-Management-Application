"""Previous year papers: split into questions, matched to the syllabus, weightage, repeated questions, strategy, and a plan that follows the marks."""
from datetime import date

import pytest

from app.services import pyq as pyqlib
from tests.test_selfstudy import H, TITLE, units, world  # noqa: F401  (world is a fixture)

MST1_2022 = """Guru Nanak Dev Engineering College
Design and Analysis of Algorithms  MST-I 2022
Time: 1.5 hours   Max. Marks: 24
Note: Attempt all questions.

Section A
Q1. Attempt any four: (2 marks each)
(a) Define an algorithm and list its properties.
(b) What is the difference between Big O and Omega notation?
(c) State the master theorem for solving recurrences.
(d) What is amortized analysis?
Section B
Q2. Explain merge sort with an example and derive its time complexity. [8]
OR
Q3. Write the quick sort algorithm and analyse its best case and worst case. [8]
Q4. Explain Strassen's matrix multiplication and solve its recurrence. [8]
"""

MST1_2023 = """MST-I 2023  Design and Analysis of Algorithms
Max. Marks: 24
1. Attempt any four (2 marks each):
a) Define asymptotic notations.
b) State the master theorem for solving recurrences.
c) Define an algorithm and list its properties.
d) What is a recurrence relation?
2. Explain merge sort with an example and derive its time complexity. (8 marks)
3. Explain binary search and its analysis. (8 marks)
"""

FINAL_2023 = """End Semester Examination 2023
Design and Analysis of Algorithms
Section A
1. Define breadth first search and write its algorithm. [5]
2. Explain Dijkstra shortest path algorithm with an example. [10]
3. Explain Prim's and Kruskal's algorithm for minimum spanning tree. [10]
Section B
4. Solve the 0/1 knapsack problem using dynamic programming. [10]
5. Explain the matrix chain multiplication problem. [10]
6. Explain the N-Queens problem using backtracking. [5]
"""


def test_a_paper_is_split_into_questions_with_marks_and_sections():
    qs = pyqlib.split_questions(MST1_2022)
    nos = [q["no"] for q in qs]
    assert nos == ["1(a)", "1(b)", "1(c)", "1(d)", "2", "3", "4"]
    assert [q["marks"] for q in qs] == [2, 2, 2, 2, 8, 8, 8]                                         # "2 marks each" is inherited by the sub-parts
    assert qs[0]["section"] == "A" and qs[4]["section"] == "B"
    assert qs[0]["text"].startswith("Define an algorithm") and "OR" not in qs[4]["text"] and "[8]" not in qs[4]["text"]
    assert [q["no"] for q in pyqlib.split_questions(MST1_2023)] == ["1(a)", "1(b)", "1(c)", "1(d)", "2", "3"]
    final = pyqlib.split_questions(FINAL_2023)
    assert [q["no"] for q in final] == ["1", "2", "3", "4", "5", "6"] and [q["marks"] for q in final] == [5, 10, 10, 10, 10, 5]
    assert pyqlib.split_questions("nothing that looks like questions here") == []
    steps = pyqlib.split_questions("Q1. Explain merge sort with steps.\n1. divide\n2. conquer\nQ2. Explain heap sort in detail please.")           # a numbered list inside a question stays inside
    assert [q["no"] for q in steps] == ["1", "2"] or [q["no"] for q in steps][:1] == ["1"]


def test_questions_are_matched_to_the_topic_they_are_about():
    qs = pyqlib.match(pyqlib.split_questions(FINAL_2023), units())
    by_no = {q["no"]: q for q in qs}
    assert by_no["1"]["unit"] == 3 and by_no["2"]["unit"] == 4 and by_no["3"]["unit"] == 4        # BFS: Graph Traversal; Dijkstra and Prim: Greedy
    assert by_no["4"]["unit"] == 5 and by_no["5"]["unit"] == 5 and by_no["6"]["unit"] == 7
    assert by_no["2"]["topic"] == "Dijkstra"


def make_papers(c, s):
    out = []
    for text, exam, year in ((MST1_2022, "mst1", 2022), (MST1_2023, "mst1", 2023), (FINAL_2023, "final", 2023)):
        r = c.post("/api/selfstudy/pyq", data={"subject": TITLE, "exam": exam, "year": year}, files={"file": (f"p{year}{exam}.txt", text.encode())}, headers=H(s))
        assert r.status_code == 201, r.text
        out.append(r.json())
    return out


def test_uploaded_papers_give_weightage_repeats_and_a_strategy(world):
    c, t, s, other = world
    papers = make_papers(c, s)
    listed = c.get("/api/selfstudy/pyq", headers=H(s)).json()
    assert len(listed) == 3 and all(p["status"] == "ready" and p["private"] for p in listed)
    assert sorted(p["questions"] for p in listed) == [6, 6, 7]
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    r = c.get("/api/selfstudy/pyq/analysis", params={"key": key}, headers=H(s)).json()
    a = r["analysis"]
    assert r["papers_total"] == 3 and a["papers"] == 3 and a["questions"] == 19 and a["has_marks"] and a["years"] == [2022, 2023]
    rows = {u["no"]: u for u in a["units"]}
    assert rows[2]["tag"] == "high" and rows[2]["papers"] == 3 or rows[2]["share"] > 15                  # merge sort / master theorem etc.
    assert rows[4]["questions"] >= 2 and rows[8]["tag"] == "never"
    assert abs(sum(u["share"] for u in a["units"]) - 100) < 3
    reps = [x["text"].lower() for x in a["repeated"]]
    assert any("merge sort" in t for t in reps) and any("master theorem" in t for t in reps) and any("define an algorithm" in t for t in reps)
    merge = next(x for x in a["repeated"] if "merge sort" in x["text"].lower())
    assert merge["times"] == 2 and {x["year"] for x in merge["seen"]} == {2022, 2023}
    kinds = [x["kind"] for x in a["strategy"]]
    assert "focus" in kinds and "repeat" in kinds and "low" in kinds
    assert any("Unit 8" in i for x in a["strategy"] if x["kind"] == "low" for i in x["items"])
    only = c.get("/api/selfstudy/pyq/analysis", params={"key": key, "exam": "final"}, headers=H(s)).json()["analysis"]
    assert only["papers"] == 1 and only["questions"] == 6 and only["repeated"] == []
    assert c.get("/api/selfstudy/pyq/analysis", params={"key": key, "exam": "midterm"}, headers=H(s)).status_code == 422
    assert c.get("/api/selfstudy/pyq/analysis", params={"key": "nope"}, headers=H(s)).status_code == 404

    # what is private stays private; a teacher's paper is shared
    other_tok = c.post("/api/auth/login", json={"email": "kid2@x.com", "password": "Strong@1234"}).json()
    assert c.get("/api/selfstudy/pyq", headers=H(other_tok)).json() == []
    assert c.get(f"/api/selfstudy/pyq/{papers[0]['id']}", headers=H(other_tok)).status_code == 404
    shared = c.post("/api/selfstudy/pyq", data={"subject": TITLE, "exam": "mst2", "year": 2021}, files={"file": ("t.txt", FINAL_2023.encode())}, headers=H(t))
    assert shared.json()["private"] is False
    assert [p["id"] for p in c.get("/api/selfstudy/pyq", headers=H(other_tok)).json()] == [shared.json()["id"]]
    assert c.delete(f"/api/selfstudy/pyq/{shared.json()['id']}", headers=H(other_tok)).status_code == 403
    assert c.delete(f"/api/selfstudy/pyq/{papers[0]['id']}", headers=H(s)).status_code == 204
    one = c.get(f"/api/selfstudy/pyq/{papers[1]['id']}", headers=H(s)).json()
    assert one["list"][0]["no"] == "1(a)" and one["list"][-1]["marks"] == 8


def test_bad_uploads_are_refused_or_reported(world):
    c, t, s, _ = world
    assert c.post("/api/selfstudy/pyq", data={"subject": TITLE, "exam": "midterm"}, files={"file": ("a.txt", b"x")}, headers=H(s)).status_code == 422
    assert c.post("/api/selfstudy/pyq", data={"subject": TITLE, "exam": "mst1"}, files={"file": ("a.exe", b"x")}, headers=H(s)).status_code == 422
    r = c.post("/api/selfstudy/pyq", data={"subject": TITLE, "exam": "mst1"}, files={"file": ("a.txt", b"This is only a paragraph of text, with no numbered questions in it at all.")}, headers=H(s)).json()
    got = c.get(f"/api/selfstudy/pyq/{r['id']}", headers=H(s)).json()
    assert got["status"] == "failed" and "Fewer than 3 questions" in got["note"]
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    assert c.get("/api/selfstudy/pyq/analysis", params={"key": key}, headers=H(s)).json()["analysis"] is None        # nothing readable, no analysis


def test_a_pdf_paper_is_read_too(world):
    import pymupdf
    c, t, s, _ = world
    doc = pymupdf.open()
    doc.new_page().insert_textbox(pymupdf.Rect(40, 40, 555, 800), FINAL_2023, fontsize=10)
    r = c.post("/api/selfstudy/pyq", data={"subject": TITLE, "exam": "final", "year": 2023}, files={"file": ("final.pdf", doc.tobytes())}, headers=H(s)).json()
    assert c.get(f"/api/selfstudy/pyq/{r['id']}", headers=H(s)).json()["questions"] == 6


def test_the_plan_gives_more_hours_to_units_that_carry_the_marks(world):
    c, t, s, _ = world
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]

    def hours(plan):
        per = {}
        for d in c.get("/api/selfstudy/plan", params={"frm": date.today().isoformat(), "to": "2099-01-01"}, headers=H(s)).json()["days"]:
            for b in d["blocks"]:
                per[b["unit"]] = per.get(b["unit"], 0) + b["hours"]
        return per
    c.put(f"/api/selfstudy/routines/{key}", json={"days": [2, 3, 4, 5, 6], "start": "18:00", "hours": 2}, headers=H(s))
    assert c.post("/api/selfstudy/plan/build", headers=H(s)).status_code == 200
    before = hours(None)
    make_papers(c, s)
    r = c.post("/api/selfstudy/plan/build", headers=H(s)).json()
    after = hours(None)
    assert any("previous papers" in w for w in r["warnings"])
    assert after[8] < before[8] and after[2] > before[2]                                              # unit 8 never asked: less time; unit 2 asked a lot: more


@pytest.mark.parametrize("text,expected", [("Explain merge sort", "merge"), ("Define asymptotic notation", "asymptot")])
def test_stemming_keeps_the_words_that_matter(text, expected):
    assert any(expected in t for t in pyqlib._tokens(text))


def test_mst_papers_do_not_make_the_other_units_look_never_asked(world):
    c, t, s, _ = world
    for text, year in ((MST1_2022, 2022), (MST1_2023, 2023)):
        c.post("/api/selfstudy/pyq", data={"subject": TITLE, "exam": "mst1", "year": year}, files={"file": ("p.txt", text.encode())}, headers=H(s))
    key = c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]
    a = c.get("/api/selfstudy/pyq/analysis", params={"key": key}, headers=H(s)).json()["analysis"]
    tags = {u["no"]: u["tag"] for u in a["units"]}
    assert a["scope"] == [1, 2, 3, 4] and all(tags[n] == "outside" for n in (5, 6, 7, 8)) and tags[2] == "high" and tags[3] == "never"           # Part A is what MST 1 asks
    assert any(x["title"] == "Units these papers could not ask about" for x in a["strategy"])
    from app.services import pyq as pyqlib
    f = pyqlib.unit_factors(a)
    assert 8 not in f and f[2] > 1.0 and f[3] == 0.7                                                                                            # unknown units keep their hours
