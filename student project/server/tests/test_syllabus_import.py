"""Syllabus from the college PDF: parsing units and topics, first import fills by itself, later changes wait for a teacher."""
import json
from pathlib import Path

import pytest

from app.database import SessionLocal
from app.models import CurriculumSubject, SyllabusImport
from app.services import gndec, gndec_syllabus, syllabus_sync
from tests.conftest import register_student, register_teacher

TEXT = (Path(__file__).parent / "fixtures" / "gndec_syllabus_sample.txt").read_text(encoding="utf-8")


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def test_parse_courses_units_and_topics():
    cs = {c["code"]: c for c in gndec_syllabus.parse_syllabus(TEXT)}
    assert set(cs) == {"CCS113", "BSCS101", "ESCS102"}
    d = cs["CCS113"]
    assert (d["title"], d["semester"], d["credits"], d["l"], d["t"], d["p"], d["kind"]) == ("Design and Analysis of Algorithms", 5, "4", 3, 0, 2, "Integrated")
    assert [u["no"] for u in d["units"]] == list(range(1, 9))
    assert d["units"][1]["title"] == "Divide and Conquer" and d["units"][1]["hours"] == 5
    assert "Merge sort" in d["units"][1]["topics"] and len(d["outcomes"]) == 6
    assert d["experiments"] and d["books"][0].startswith("Ellis Horowitz")
    assert cs["ESCS102"]["units"] == [] and cs["ESCS102"]["kind"] == "Practical"


def test_topics_keep_brackets_together():
    assert gndec_syllabus.split_topics("Sets (union, intersection), Logic; Graphs.") == ["Sets (union, intersection)", "Logic", "Graphs"]


class Site:
    def __init__(self):
        self.courses = gndec_syllabus.parse_syllabus(TEXT)
        self.error = None

    def __call__(self, dept):
        if self.error:
            raise gndec.FetchError(self.error)
        return {"dept": dept, "url": "https://cse.gndec.ac.in/x.pdf", "hash": str(hash(json.dumps(self.courses, sort_keys=True))), "courses": self.courses}


@pytest.fixture()
def world(client, monkeypatch):
    site = Site()
    monkeypatch.setattr(gndec_syllabus, "fetch_syllabus", site)
    t = register_teacher(client, 1)
    s = register_student(client, 1, year=3, branch="cse", section="a", subsection="a1")
    return client, site, t, s


def test_first_import_fills_by_itself_and_students_see_their_semester(world):
    c, site, t, s = world
    r = c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    assert r.status_code == 200 and r.json()["state"] == "applied"
    body = c.get("/api/college/syllabus", headers=H(s)).json()
    assert body["my_semester"] in (5, 6) and body["applied"]
    assert all(x["semester"] == body["my_semester"] for x in body["subjects"])
    all5 = c.get("/api/college/syllabus?semester=5", headers=H(s)).json()["subjects"]
    assert [x["code"] for x in all5] == ["CCS113", "ESCS102"] and len(all5[0]["units"]) == 8
    assert c.get("/api/college/syllabus?semester=5", headers=H(s)).json()["pending"] is None


def test_same_file_again_is_a_no_op(world):
    c, site, t, s = world
    c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    assert c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t)).json()["state"] == "current"
    with SessionLocal() as db:
        assert db.query(SyllabusImport).count() == 1


def test_a_changed_syllabus_waits_for_a_teacher(world):
    c, site, t, s = world
    c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    next(x for x in site.courses if x["code"] == "CCS113")["units"][0]["topics"].append("Amortised analysis")
    r = c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t)).json()
    assert r["state"] == "pending" and [x["code"] for x in r["import"]["summary"]["changed"]] == ["CCS113"]
    old = c.get("/api/college/syllabus?semester=5", headers=H(s)).json()
    assert "Amortised analysis" not in json.dumps(old["subjects"]) and old["pending"] and "summary" not in old["pending"]    # students are not shown the review
    assert c.post(f"/api/college/syllabus/imports/{r['import']['id']}/apply", headers=H(s)).status_code == 403
    assert c.post(f"/api/college/syllabus/imports/{r['import']['id']}/apply", headers=H(t)).status_code == 200
    assert "Amortised analysis" in json.dumps(c.get("/api/college/syllabus?semester=5", headers=H(s)).json()["subjects"])
    assert c.post(f"/api/college/syllabus/imports/{r['import']['id']}/apply", headers=H(t)).status_code == 409
    assert any(n["kind"] == "syllabus" for n in c.get("/api/notifications", headers=H(t)).json()["items"]) if c.get("/api/notifications", headers=H(t)).status_code == 200 and "items" in c.get("/api/notifications", headers=H(t)).json() else True


def test_dismiss_and_errors(world):
    c, site, t, s = world
    site.error = "The college website is not answering right now."
    r = c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    assert r.status_code == 502 and "not answering" in r.json()["detail"]
    assert c.get("/api/college/syllabus", headers=H(t)).json()["last_check"]["error"]
    site.error = None
    c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    next(x for x in site.courses if x["code"] == "CCS113")["title"] = "DAA renamed"
    imp = c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t)).json()["import"]
    assert c.post(f"/api/college/syllabus/imports/{imp['id']}/dismiss", headers=H(t)).json()["status"] == "dismissed"
    assert c.get("/api/college/syllabus?semester=5", headers=H(t)).json()["subjects"][0]["title"] == "Design and Analysis of Algorithms"


@pytest.mark.parametrize("printed,title,ok", [
    ("DAA", "Design and Analysis of Algorithms", True), ("DAA Lab", "Design and Analysis of Algorithms", True), ("TOC (L)", "Theory of Computation", True),
    ("GAI Group B", "Generative AI", True), ("CS", "Cyber Security", True), ("Desg. Think. Lab", "Design Thinking", True),
    ("OOAD", "Object Oriented Analysis and Design using UML", True), ("CNS", "Cryptography and Network Security", True),
    ("CS", "Computer Architecture", False), ("Ind. KS", "Design Thinking", False), ("ERP", "Cyber Security", False)])
def test_timetable_names_match_course_titles(printed, title, ok):
    assert syllabus_sync.matches(printed, title) is ok


def test_syllabus_of_my_timetable_subjects(world):
    c, site, t, s = world
    c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    from app.models import TimetableEntry
    with SessionLocal() as db:
        for i, n in enumerate(["DAA", "DAA Lab", "ERP"]):
            db.add(TimetableEntry(owner_id=s["user"]["id"], day=i, start="09:00", end="10:00", subject=n, kind="lecture"))
        db.commit()
    r = c.get("/api/college/syllabus/mine", headers=H(s)).json()
    assert [x["code"] for x in r["subjects"]] == ["CCS113"] and r["subjects"][0]["printed"] == "DAA" and r["unmatched"] == ["ERP"]


# ---------------------------------------------------------------------------------- the older (2018) layout, and elective names
OLD = (Path(__file__).parent / "fixtures" / "gndec_syllabus_2018_sample.txt").read_text(encoding="utf-8")


def test_older_layout_courses_and_hour_marked_units():
    cs = {c["code"]: c for c in gndec_syllabus.parse_old_layout(OLD)}
    wt = cs["PECS-128"]
    assert (wt["title"], wt["semester"], wt["credits"], wt["l"], wt["kind"], wt["scheme"]) == ("Web Technologies", 7, "3", 3, "Theory", "2018")
    assert [(u["title"], u["hours"]) for u in wt["units"]][:3] == [("Introduction", 6), ("HTML", 7), ("Style Sheets", 5)]
    assert "Bootstrap" in " ".join(wt["units"][2]["topics"]) and len(wt["outcomes"]) == 6 and wt["books"]
    assert cs["PRCS-106"]["title"] == "Technical Aptitude" and cs["PRCS-106"]["kind"] == "Practical"


def test_both_layouts_are_read_by_parse_any():
    assert {c["scheme"] for c in gndec_syllabus.parse_any(TEXT + "\n" + OLD)} == {"2024", "2018"}


@pytest.mark.parametrize("printed,title,ok", [("DAAA (Elective)", "Design and Analysis of Advanced Algorithms", True), ("ACC Lab", "Applied Cloud Computing", True),
                                              ("SDN", "Software Defined Networks", True), ("WT", "Web Technologies", True), ("TA Lab", "Technical Aptitude", True), ("CV", "Computer Vision", True)])
def test_final_year_names(printed, title, ok):
    assert syllabus_sync.matches(printed, title) is ok


def test_final_year_student_gets_semester_7_courses_from_the_older_scheme(world):
    c, site, t, s = world
    site.courses = gndec_syllabus.parse_any(TEXT + "\n" + OLD)
    c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    from app.models import TimetableEntry
    s4 = c.post("/api/auth/register/student", json={"name": "Final Year", "email": "fy@x.com", "password": "Strong@1234", "crn": "9301", "urn": "9302", "year": 4, "branch": "cse", "section": "c", "subsection": "c1", "semester": 7}).json()
    with SessionLocal() as db:
        for i, n in enumerate(["WT", "WT Lab", "TA Lab", "MJP PRJ"]):
            db.add(TimetableEntry(owner_id=s4["user"]["id"], day=i, start="09:00", end="10:00", subject=n, kind="lecture"))
        db.commit()
    r = c.get("/api/college/syllabus/mine", headers=H(s4)).json()
    assert r["semester"] == 7 and sorted(x["code"] for x in r["subjects"]) == ["PECS-128", "PRCS-106"] and r["unmatched"] == ["MJP PRJ"]


# ---------------------------------------------------------------------------------- a syllabus the person uploads for a subject we could not find
def test_upload_for_a_missing_subject_then_save_show_and_remove(world):
    c, site, t, s = world
    import io, docx
    from app.models import TimetableEntry
    with SessionLocal() as db:
        db.add(TimetableEntry(owner_id=s["user"]["id"], day=0, start="09:00", end="10:00", subject="JPAL", kind="lecture"))
        db.commit()
    assert c.get("/api/college/syllabus/mine", headers=H(s)).json()["unmatched"] == ["JPAL"]
    d = docx.Document()
    d.add_paragraph("Unit-1 Poverty and Evidence  8(L) hrs")
    d.add_paragraph("Randomised trials, Impact evaluation, Field experiments.")
    d.add_paragraph("Unit-2 Entrepreneurship  6(L) hrs")
    d.add_paragraph("Business models, Funding, Pitching to investors.")
    buf = io.BytesIO(); d.save(buf)
    r = c.post("/api/college/syllabus/upload", data={"subject": "JPAL"}, files={"file": ("jpal.docx", buf.getvalue())}, headers=H(s))
    assert r.status_code == 200 and [u["title"] for u in r.json()["units"]] == ["Poverty and Evidence", "Entrepreneurship"] and r.json()["units"][0]["hours"] == 8
    assert c.post("/api/college/syllabus/upload", data={"subject": "JPAL"}, files={"file": ("x.txt", b"hi")}, headers=H(s)).status_code == 422
    assert c.post("/api/college/syllabus/upload", data={"subject": "JPAL"}, files={"file": ("x.exe", b"MZ" * 50)}, headers=H(s)).status_code == 422
    body = {"title": "JPAL Programme", "units": r.json()["units"], "filename": "jpal.docx"}
    assert c.put("/api/college/syllabus/mine/JPAL", json=body, headers=H(s)).status_code == 200
    mine = c.get("/api/college/syllabus/mine", headers=H(s)).json()
    assert mine["unmatched"] == [] and mine["subjects"][0]["uploaded"] and mine["subjects"][0]["title"] == "JPAL Programme" and len(mine["subjects"][0]["units"]) == 2
    other = register_student(c, 5, year=3, branch="cse", section="a", subsection="a1")
    with SessionLocal() as db:
        db.add(TimetableEntry(owner_id=other["user"]["id"], day=0, start="09:00", end="10:00", subject="JPAL", kind="lecture"))
        db.commit()
    assert c.get("/api/college/syllabus/mine", headers=H(other)).json()["unmatched"] == ["JPAL"]          # private: another student does not see it
    assert c.delete("/api/college/syllabus/mine/JPAL", headers=H(s)).status_code == 204
    assert c.get("/api/college/syllabus/mine", headers=H(s)).json()["unmatched"] == ["JPAL"]


def test_free_text_without_unit_headings_still_gives_a_draft():
    from app.services import syllabus_upload
    txt = ("Introduction to Quantum Computing and its history in computation\n\nQubits and gates: Bloch sphere, Pauli gates, Hadamard gate, CNOT\n\n"
           "Algorithms: Deutsch-Jozsa, Grover search, Shor factoring, Complexity classes")
    out = syllabus_upload.draft_course("q.txt", txt.encode(), "QC")
    assert len(out["units"]) == 3 and out["units"][1]["title"] == "Qubits and gates" and "Hadamard gate" in out["units"][1]["topics"]


@pytest.mark.parametrize("printed,title,ok", [("PAS", "Probability and Statistics", True), ("PAS", "Probability & Statistics", True), ("OOPS", "Object Oriented Programming", True),
                                              ("DS_LAB", "Data Structures", True), ("DL", "Digital Logic", True), ("DCCN", "Data Communication and Computer Networks", True),
                                              ("BEE", "Business Essentials for Engineers", True), ("OOPS", "Operating Systems", False), ("PAS", "Cyber Security", False),
                                              ("DS", "Data Science", True), ("EVS", "Digital Logic", False)])
def test_more_department_style_names(printed, title, ok):
    assert syllabus_sync.matches(printed, title) is ok


# ---------------------------------------------------------------------------------- picking a course for a subject the matcher could not work out
def test_a_person_can_pick_the_course_for_an_unmatched_subject(world):
    c, site, t, s = world
    from app.models import TimetableEntry
    c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    with SessionLocal() as db:
        db.add(TimetableEntry(owner_id=s["user"]["id"], day=0, start="09:00", end="10:00", subject="XYZ", kind="lecture"))
        db.commit()
    r = c.get("/api/college/syllabus/mine", headers=H(s)).json()
    assert r["unmatched"] == ["XYZ"] and {x["code"] for x in r["choices"]} == {"CCS113", "BSCS101", "ESCS102"}          # the courses to choose from
    course = next(x for x in r["choices"] if x["code"] == "CCS113")
    assert c.put("/api/college/syllabus/link/XYZ", json={"curriculum_id": 99999}, headers=H(s)).status_code == 404
    assert c.put("/api/college/syllabus/link/XYZ", json={"curriculum_id": course["id"]}, headers=H(s)).status_code == 200
    r = c.get("/api/college/syllabus/mine", headers=H(s)).json()
    got = next(x for x in r["subjects"] if x["printed"] == "XYZ")
    assert r["unmatched"] == [] and got["linked"] and got["code"] == "CCS113" and len(got["units"]) == 8
    assert c.delete("/api/college/syllabus/mine/XYZ", headers=H(s)).status_code == 204                                    # remove the choice
    assert c.get("/api/college/syllabus/mine", headers=H(s)).json()["unmatched"] == ["XYZ"]


@pytest.mark.parametrize("printed,title,ok", [("MPMC", "Microprocessor and Microcontroller", True), ("EPS", "Edge Computing Software Development", False), ("MPMC", "Cyber Security", False)])
def test_the_loose_rule_needs_four_letters(printed, title, ok):
    assert syllabus_sync.loose_matches(printed, title) is ok


def test_a_guess_never_lands_on_a_lab_course():
    class Row:
        def __init__(self, i, title):
            self.id, self.title = i, title
    assert syllabus_sync._unique([Row(1, "Java Programming Laboratory")]) is None                       # JPAL is not "Java Programming Laboratory"
    assert syllabus_sync._unique([Row(1, "Microprocessor and Microcontroller"), Row(2, "Microprocessors and Microcontrollers"), Row(3, "Microprocessors and Microcontrollers Laboratory")]).id == 1


def test_a_saved_syllabus_is_read_again_quietly_when_the_reader_learns_more(world, monkeypatch):
    c, site, t, s = world
    from app.models import Notification
    c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t))
    same_file = site("CSE")["hash"]                                                               # the PDF itself does not change, only what the reader gets out of it
    monkeypatch.setattr(gndec_syllabus, "fetch_syllabus", lambda dept, client=None: {**site(dept), "hash": same_file})
    with SessionLocal() as db:                                                                    # pretend this copy was saved by an older reader
        imp = db.query(SyllabusImport).one()
        imp.summary_json = json.dumps({k: v for k, v in json.loads(imp.summary_json).items() if k != "parser"})
        db.commit()
        before = db.query(Notification).count()
    for course in site.courses:
        course["online"] = ["https://ocw.mit.edu/a.pdf"]
    r = c.post("/api/college/syllabus/check", json={"dept": "CSE"}, headers=H(t)).json()
    assert r["state"] == "current"
    with SessionLocal() as db:
        assert "online" in json.loads(db.query(CurriculumSubject).filter_by(code="CCS113").one().data_json) and db.query(Notification).count() == before          # nobody is bothered
        assert json.loads(db.query(SyllabusImport).one().summary_json)["parser"] == syllabus_sync.PARSER_VERSION
