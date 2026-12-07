"""The college assistant in the search bar: admin documents, notices, events and the person's own data."""
from datetime import date, datetime, timedelta

import pymupdf
from sqlalchemy import create_engine, text

from app.database import SessionLocal
from app.models import Announcement, AnnouncementRecipient, AttendanceRecord, Event, EventRecipient, Exam, ExamRecipient, TimetableEntry, User
from app.services import migrate
from tests.test_selfstudy import H, world  # noqa: F401  (world is a fixture)

HANDBOOK = [
    "Hostel Rules and Fees. The hostel fee for the academic year is Rs 60,000 for a double sharing room and Rs 75,000 for a single room. The mess charges are paid every month. "
    "Students must return to the hostel before 9 pm on weekdays. Visitors are not allowed inside the rooms.",
    "Scholarships. The post matric scholarship is given to students whose family income is below Rs 2.5 lakh a year. Applications must be submitted to the accounts branch before 30 September. "
    "The tuition fee can be paid in two instalments with the permission of the principal.",
    "Examination rules. A student needs at least 75 percent attendance to appear in the end semester examination. Mobile phones are not allowed in the examination hall. "
    "Re-evaluation requests must be made within 7 days of the result.",
]


def handbook_pdf() -> bytes:
    doc = pymupdf.open()
    for t in HANDBOOK:
        doc.new_page().insert_textbox(pymupdf.Rect(40, 40, 555, 800), t, fontsize=10)
    return doc.tobytes()


def make_admin(t):
    with SessionLocal() as db:
        db.get(User, t["user"]["id"]).is_admin = True
        db.commit()


def upload(c, tok, **form):
    form.setdefault("title", "Student Handbook")
    form.setdefault("category", "rules")
    return c.post("/api/college-ai/docs", data=form, files={"file": ("handbook.pdf", handbook_pdf())}, headers=H(tok))


def ask(c, tok, q):
    r = c.post("/api/college-ai/ask", json={"q": q}, headers=H(tok))
    assert r.status_code == 200, r.text
    return r.json()


def test_only_an_admin_teacher_can_upload_college_documents(world):
    c, t, s, other = world
    assert upload(c, s).status_code == 403                                                        # students
    assert upload(c, t).status_code == 403                                                        # a teacher who is not an admin
    assert c.get("/api/auth/me", headers=H(t)).json()["is_admin"] is False
    make_admin(t)
    assert c.get("/api/auth/me", headers=H(t)).json()["is_admin"] is True
    assert c.get("/api/auth/me", headers=H(s)).json()["is_admin"] is False
    r = upload(c, t)
    assert r.status_code == 201 and r.json()["category_name"] == "Rules & regulations"
    assert c.get("/api/college-ai/docs", headers=H(t)).json()["docs"][0]["status"] == "ready"
    assert c.get("/api/college-ai/docs", headers=H(s)).status_code == 403
    assert upload(c, t, category="nonsense").status_code == 422 and upload(c, t, dept="XYZ").status_code == 422


def test_the_assistant_quotes_the_admins_documents_with_name_and_page(world):
    c, t, s, other = world
    make_admin(t)
    upload(c, t)
    a = ask(c, s, "what is the hostel fee for a single room?")
    top = a["passages"][0]
    assert top["kind"] == "document" and top["source"] == "Student Handbook" and top["page"] == 1 and "75,000" in " ".join(x["t"] for x in top["sentences"])
    assert any(x["key"] for x in top["sentences"])                                                   # the sentence that answers is marked
    assert ask(c, s, "scholarship income limit")["passages"][0]["page"] == 2                         # plural/singular and word order do not matter
    assert ask(c, s, "mobile phones in exam hall")["passages"][0]["page"] == 3
    assert ask(c, t, "re-evaluation days")["passages"][0]["source"] == "Student Handbook"            # teachers can ask too
    assert c.get(f"/api/college-ai/docs/{top['doc_id']}/file", headers=H(s)).content.startswith(b"%PDF")
    src = c.get("/api/college-ai/sources", headers=H(s)).json()
    assert [d["title"] for d in src["documents"]] == ["Student Handbook"] and src["can_manage"] is False


def test_a_document_for_another_department_is_not_used(world):
    c, t, s, other = world
    make_admin(t)
    upload(c, t, title="ECE lab rules", dept="ECE")
    assert ask(c, s, "hostel fee for single room").get("none") is True                               # the student is CSE
    assert c.get("/api/college-ai/sources", headers=H(s)).json()["documents"] == []
    upload(c, t, title="College rules", dept="")
    assert ask(c, s, "hostel fee for single room")["passages"][0]["source"] == "College rules"


def test_no_answer_is_said_plainly(world):
    c, t, s, other = world
    a = ask(c, s, "who won the cricket world cup")
    assert a["none"] is True and "No college document has been uploaded" in a["intro"] and a["passages"] == [] and a["cards"] == []
    make_admin(t)
    upload(c, t)
    a = ask(c, s, "who won the cricket world cup")
    assert a["none"] is True and "could not find" in a["intro"]
    assert "Hello" in ask(c, s, "hi")["intro"] and "welcome" in ask(c, s, "thanks")["intro"]
    assert c.post("/api/college-ai/ask", json={"q": "x"}, headers=H(s)).status_code == 422


def test_notices_and_events_are_answered_from_what_the_person_can_see(world):
    c, t, s, other = world
    tid, sid = t["user"]["id"], s["user"]["id"]
    start = (date.today() + timedelta(days=9)).isoformat()
    with SessionLocal() as db:
        n = Announcement(teacher_id=tid, title="Fee payment deadline extended", body="The last date to pay the semester fee without fine is now 20 November.", audience_json="{}")
        hidden = Announcement(teacher_id=tid, title="Secret placement drive", body="Only for the second student about the placement drive of Acme.", audience_json="{}")
        e = Event(teacher_id=tid, title="Diwali break", description="The college remains closed for Diwali.", kind="holiday", start_date=start, end_date=start)
        db.add_all([n, hidden, e])
        db.flush()
        db.add_all([AnnouncementRecipient(announcement_id=n.id, student_id=sid), AnnouncementRecipient(announcement_id=hidden.id, student_id=other["user"]["id"]), EventRecipient(event_id=e.id, student_id=sid)])
        db.commit()
    a = ask(c, s, "what is the last date to pay semester fee")
    assert a["passages"][0]["kind"] == "notice" and a["passages"][0]["source"] == "Notice Board" and a["passages"][0]["title"] == "Fee payment deadline extended"
    h = ask(c, s, "when is the diwali holiday")["passages"][0]
    assert h["kind"] == "holiday" and h["source"] == "Holiday" and "Diwali" in h["title"]
    assert not [p for p in ask(c, s, "placement drive Acme")["passages"] if "Secret" in (p["title"] or "")]          # another student's notice stays theirs
    assert ask(c, other, "placement drive Acme")["passages"][0]["title"] == "Secret placement drive"


def test_questions_about_oneself_are_answered_from_ones_own_data(world):
    c, t, s, other = world
    sid, oid, tid = s["user"]["id"], other["user"]["id"], t["user"]["id"]
    tomorrow = date.today() + timedelta(days=1)
    with SessionLocal() as db:
        db.add_all([TimetableEntry(owner_id=sid, day=tomorrow.weekday(), start="11:00", end="12:00", subject="Compiler Design", kind="lecture", room="B-204", teacher_name="Dr Rao"),
                    TimetableEntry(owner_id=oid, day=tomorrow.weekday(), start="14:00", end="15:00", subject="Secret Subject", kind="lecture")])
        ex = Exam(teacher_id=tid, name="MST 1", subject="Design and Analysis of Algorithms", exam_date=(date.today() + timedelta(days=6)).isoformat(), start="10:00", end="11:30", room="Hall 3")
        db.add(ex)
        db.flush()
        db.add(ExamRecipient(exam_id=ex.id, student_id=sid))
        db.add_all([AttendanceRecord(teacher_id=tid, student_id=sid, subject="DAA", attended=18, total=30), AttendanceRecord(teacher_id=tid, student_id=sid, subject="OS", attended=28, total=30),
                    AttendanceRecord(teacher_id=tid, student_id=oid, subject="Secret", attended=1, total=30)])
        db.commit()
    cards = ask(c, s, "what classes do I have tomorrow")["cards"]
    assert cards[0]["title"].startswith("Your classes tomorrow") and "Compiler Design" in cards[0]["lines"][0] and "B-204" in cards[0]["lines"][0] and cards[0]["go"] == "timetable"
    assert "Secret" not in str(ask(c, s, "my timetable tomorrow"))
    nxt = ask(c, s, "when is my next exam")["cards"][0]
    assert nxt["title"] == "Your next exam" and "MST 1" in nxt["lines"][0] and "Hall 3" in nxt["lines"][0] and nxt["go"] == "exams"
    assert "Design and Analysis" in ask(c, s, "exam date of algorithms")["cards"][0]["lines"][0]
    att = ask(c, s, "what is my attendance")["cards"][0]
    assert att["lines"][0].startswith("Overall: 77%") and any("DAA: 60%" in x and "below 75%" in x for x in att["lines"]) and "Secret" not in str(att)
    syl = ask(c, s, "syllabus of design and analysis of algorithms")["cards"][0]
    assert syl["title"].startswith("Syllabus of Design and Analysis") and syl["lines"][0].startswith("Unit 1: Introduction")
    unit = ask(c, s, "topics in unit 2 of design and analysis of algorithms")["cards"][0]
    assert "Merge sort" in unit["lines"] and "Unit 2" in unit["title"]
    assert ask(c, t, "my next exam")["cards"][0]["title"] == "Your next exam"                         # a teacher's own exams
    assert not [x for x in ask(c, t, "attendance")["cards"]]                                          # students only


def test_admins_manage_each_other_and_the_last_admin_stays(world):
    c, t, s, other = world
    make_admin(t)
    lst = c.get("/api/college-ai/admins", headers=H(t)).json()
    assert [(x["name"], x["admin"], x["me"]) for x in lst] == [("Teacher 1", True, True)]
    assert c.put(f"/api/college-ai/admins/{t['user']['id']}", json={"admin": False}, headers=H(t)).status_code == 409           # the last admin
    from tests.conftest import register_teacher
    t2 = register_teacher(c, 2)
    assert c.put(f"/api/college-ai/admins/{t2['user']['id']}", json={"admin": True}, headers=H(t2)).status_code == 403
    assert c.put(f"/api/college-ai/admins/{t2['user']['id']}", json={"admin": True}, headers=H(t)).json()["admin"] is True
    assert upload(c, t2).status_code == 201
    assert c.put(f"/api/college-ai/admins/{t['user']['id']}", json={"admin": False}, headers=H(t2)).json()["admin"] is False
    assert c.put(f"/api/college-ai/admins/{s['user']['id']}", json={"admin": True}, headers=H(t2)).status_code == 404         # students cannot be admins


def test_deleting_a_document_removes_it_from_the_answers(world):
    c, t, s, other = world
    make_admin(t)
    did = upload(c, t).json()["id"]
    assert ask(c, s, "hostel fee single room")["passages"]
    assert c.delete(f"/api/college-ai/docs/{did}", headers=H(s)).status_code == 403
    assert c.delete(f"/api/college-ai/docs/{did}", headers=H(t)).status_code == 204
    assert ask(c, s, "hostel fee single room").get("none") is True
    assert c.get(f"/api/college-ai/docs/{did}/file", headers=H(s)).status_code == 404


def test_admin_emails_in_the_settings_become_admins_at_start(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'a.db'}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, role TEXT, is_admin BOOLEAN DEFAULT 0)"))
        conn.execute(text("INSERT INTO users VALUES (1, 'Boss@College.edu', 'teacher', 0), (2, 'kid@x.com', 'student', 0), (3, 'other@x.edu', 'teacher', 0)"))
    assert migrate.mark_admins(eng, {"boss@college.edu", "kid@x.com"}) == 1                           # a student address is never made admin
    assert migrate.mark_admins(eng, {"boss@college.edu"}) == 0
    with eng.begin() as conn:
        assert [r[0] for r in conn.execute(text("SELECT id FROM users WHERE is_admin = 1"))] == [1]
