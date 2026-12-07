"""More than one department: each student gets the timetable of their own department's file, in that file's own layout,
and the nightly run only visits departments somebody here belongs to."""
from pathlib import Path

import pytest

from app.database import SessionLocal
from app.models import TimetableEntry
from app.services import college_sync, gndec, syllabus_sync
from tests.conftest import register_student, register_teacher

FIX = Path(__file__).parent / "fixtures"
CSE_FILE = (FIX / "gndec_groups_sample.html").read_text(encoding="utf-8")
IT_FILE = (FIX / "gndec_groups_fet7_sample.html").read_text(encoding="utf-8")                     # a different FET version and group-name style


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


@pytest.fixture()
def colleges(client, monkeypatch):
    asked = []

    def fetch(dept, client=None):
        asked.append(dept)
        html = {"CSE": CSE_FILE, "IT": IT_FILE}.get(dept)
        if html is None:
            raise gndec.FetchError(f"The department website for {dept} is not reachable in this test.")
        return {"dept": dept, "session": "July-Dec 2026", "wef": "2026-08-19", "url": f"https://{dept.lower()}.example.ac.in/tt.html", "html": html, "parsed": gndec.parse_groups_file(html)}

    monkeypatch.setattr(gndec, "fetch_latest", fetch)
    return client, asked


def test_each_student_gets_their_own_departments_timetable(colleges):
    c, asked = colleges
    it = register_student(c, 1, year=2, branch="it", section="a", subsection="a2")
    cse = register_student(c, 2, year=3, branch="cse", section="a", subsection="a1")
    r = c.post("/api/college/me/sync", headers=H(it)).json()
    assert r["state"] == "ok" and r["entries"] > 10 and asked == ["IT"]                              # the IT student's department, not CSE
    mine = c.get("/api/timetable", headers=H(it)).json()
    assert {x["subject"] for x in mine} >= {"DL", "DS", "DCCN"} and all(x["source"] == "college" for x in mine)
    assert all(x["start"] < x["end"] for x in mine) and any(x["start"] == "13:30" for x in mine)      # afternoon slots read as 13:30, not 01:30
    r2 = c.post("/api/college/me/sync", headers=H(cse)).json()
    assert r2["state"] == "ok" and asked == ["IT", "CSE"]
    assert not {x["subject"] for x in c.get("/api/timetable", headers=H(cse)).json()} & {"DL", "DCCN"}   # nothing of the other department's file


def test_a_department_nobody_has_set_up_says_so_plainly_and_a_branch_we_do_not_know_is_not_guessed(colleges):
    c, asked = colleges
    ece = register_student(c, 3, year=3, branch="ece", section="a")
    r = c.post("/api/college/me/sync", headers=H(ece))
    assert r.status_code == 502 and "ECE" in r.json()["detail"]                                      # the finder could not reach it: plain error, account still works
    mining = register_student(c, 4, year=3, branch="mining", section="a")
    r = c.post("/api/college/me/sync", headers=H(mining)).json()
    assert r["state"] == "no_class" and "mining" in r["message"].lower() and "upload" in r["message"].lower() and asked == ["ECE"]


def test_the_sign_up_lists_every_department_with_what_is_known_about_it(colleges):
    c, _ = colleges
    c.post("/api/college/me/sync", headers=H(register_student(c, 5, year=2, branch="it", section="a")))
    deps = c.get("/api/college/classes/all").json()["departments"]
    assert set(deps) == {"CSE", "IT", "ECE", "EE", "ME", "CE"} and deps["IT"]["name"] == "Information Technology"
    assert deps["IT"]["years"]["2"] == {"A": ["A1", "A2", "A3"]}
    assert deps["IT"]["years"]["3"]["B"][:4] == ["B1", "B2", "B3", "B4"] and {"B1_1", "B1_2"} <= set(deps["IT"]["years"]["3"]["B"])      # half batches are listed too
    assert deps["ECE"]["years"] == {}                                                                  # nothing saved for ECE yet: the form falls back to typing


def test_a_teacher_works_on_their_own_department_and_cannot_touch_others_students(colleges):
    c, asked = colleges
    cse_teacher = register_teacher(c, 1)                                                              # department "CSE"
    it = register_student(c, 6, year=2, branch="it", section="a", subsection="a2")
    c.post("/api/college/me/sync", headers=H(it))
    before = c.get("/api/timetable", headers=H(it)).json()
    r = c.post("/api/college/timetable/check", json={}, headers=H(cse_teacher)).json()                # their own department is CSE
    assert r["import"]["dept"] == "CSE" and asked[-1] == "CSE"
    c.post(f"/api/college/timetable/imports/{r['import']['id']}/apply", headers=H(cse_teacher))
    assert c.get("/api/timetable", headers=H(it)).json() == before                                    # the IT student's timetable did not change
    assert c.get("/api/college/timetable", headers=H(cse_teacher)).json()["dept"] == "CSE"
    assert c.get("/api/college/timetable", headers=H(it)).json()["dept"] == "IT"                      # a student's default is their own department


def test_the_nightly_run_visits_only_departments_somebody_belongs_to(colleges):
    c, asked = colleges
    register_student(c, 7, year=2, branch="it", section="a")
    register_student(c, 8, year=3, branch="ece", section="a")
    with SessionLocal() as db:
        assert college_sync.active_departments(db) == ["CSE", "IT", "ECE"]                           # CSE always; IT and ECE because a student is there; EE, ME, CE are not
    out = college_sync.nightly(SessionLocal)
    assert [o["dept"] for o in out if "what" not in o] == ["CSE", "IT", "ECE"]
    assert next(o for o in out if o["dept"] == "ECE" and "what" not in o)["state"] == "error"          # a failing department does not stop the others
    assert next(o for o in out if o["dept"] == "IT" and "what" not in o)["state"] in ("applied", "current", "pending")


def test_the_first_read_saves_a_copy_for_every_department_and_applies_nothing(colleges):
    c, asked = colleges
    it = register_student(c, 9, year=2, branch="it", section="a", subsection="a1")
    out = {o["dept"]: o["state"] for o in college_sync.prime(SessionLocal)}
    assert out["CSE"] == "pending" and out["IT"] == "pending" and out["ECE"] == "error" and asked == ["CSE", "IT", "ECE", "EE", "ME", "CE"]
    assert c.get("/api/timetable", headers=H(it)).json() == []                                       # saved for the sign-up form, applied to nobody
    deps = c.get("/api/college/classes/all").json()["departments"]
    assert deps["IT"]["years"] and deps["CSE"]["years"] and deps["ECE"]["years"] == {}
    asked.clear()
    assert [o["dept"] for o in college_sync.prime(SessionLocal)] == ["ECE", "EE", "ME", "CE"]         # only the ones that still have no copy are tried again
    assert asked == ["ECE", "EE", "ME", "CE"]


def test_a_department_read_a_moment_ago_is_not_read_again_at_sign_up_but_the_update_button_always_reads_it(colleges):
    c, asked = colleges
    first = register_student(c, 10, year=2, branch="it", section="a", subsection="a1")
    second = register_student(c, 11, year=2, branch="it", section="a", subsection="a2")
    refresher = register_student(c, 12, year=2, branch="it", section="a", subsection="a3")
    assert c.post("/api/college/me/sync", headers=H(first)).json()["state"] == "ok" and asked == ["IT"]
    r = c.post("/api/college/me/sync", headers=H(second)).json()
    assert r["state"] == "ok" and r["entries"] > 10 and asked == ["IT"]                              # the copy from a moment ago was used: no second visit to the website
    assert c.post("/api/college/me/sync?refresh=true", headers=H(refresher)).json()["state"] == "ok" and asked == ["IT", "IT"]


def test_a_sign_up_waits_for_a_check_in_progress_instead_of_failing(colleges, monkeypatch):
    import threading
    c, asked = colleges
    monkeypatch.setattr(college_sync, "SIGN_UP_WAIT", 10)
    stu = register_student(c, 20, year=2, branch="it", section="a", subsection="a1")
    assert college_sync._LOCK.acquire(blocking=False)                                              # another department's check is running right now
    threading.Timer(0.5, college_sync._LOCK.release).start()                                         # ...and finishes half a second later
    r = c.post("/api/college/me/sync", headers=H(stu))
    assert r.status_code == 200 and r.json()["state"] == "ok" and r.json()["entries"] > 10


@pytest.mark.parametrize("session,wef,semester,warned", [("July-December 2026", "2026-08-17", 5, False), ("July-December 2026", "2026-08-17", 6, True), ("", "2026-09-08", 5, False),
                                                         ("Current", "2026-09-08", 6, True), ("Jan-June 2026", "2026-01-12", 6, False), ("Jan-June 2026", "2026-01-12", 5, True), ("Current", "", 5, False)])
def test_the_odd_even_warning_reads_the_session_or_else_the_start_date_and_stays_quiet_when_unknown(colleges, monkeypatch, session, wef, semester, warned):
    c, asked = colleges
    real = gndec.fetch_latest

    def fetch(dept, client=None):
        r = real(dept)
        return {**r, "session": session, "wef": wef}
    monkeypatch.setattr(gndec, "fetch_latest", fetch)
    me = c.post("/api/auth/register/student", json={"name": "Odd Even", "email": f"oe{semester}{abs(hash(session + wef))}@x.com", "password": "Strong@1234", "crn": f"8{semester}{abs(hash(wef)) % 999}",
                                                      "urn": f"9{semester}{abs(hash(session)) % 999}", "year": 3, "branch": "cse", "section": "a", "subsection": "a1", "semester": semester}).json()
    r = c.post("/api/college/me/sync", headers=H(me)).json()
    assert r["state"] == "ok" and any("semesters" in n for n in r["notes"]) is warned
