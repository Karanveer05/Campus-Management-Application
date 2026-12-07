"""The HOD's dashboard: only their own department, mentors assigned by the HOD, corrected student details with a reason, the two-step leave
(mentor verifies, HOD approves), notices to the department's teachers and the department's documents."""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import AuditLog, Department, LeaveRequest, User
from app.routers.owner import set_hod
from app.services import org
from tests.conftest import register_student, register_teacher
from tests.test_owner import COLLEGE, H, PNG, login

D = lambda n: (date.today() + timedelta(days=n)).isoformat()


def proof(c, student, lid):
    """A medical or long leave needs the student's document before it can be approved."""
    r = c.post(f"/api/leaves/{lid}/files", files=[("files", ("certificate.pdf", b"%PDF-1.4\n%x", "application/pdf"))], headers=H(student))
    assert r.status_code == 201, r.text


@pytest.fixture()
def dept(client):
    """CSE with a HOD (teacher 1), a mentor (teacher 2), four CSE students, plus an ECE teacher and an ECE student who must stay out of reach."""
    with SessionLocal() as db:
        org.create_owner(db, COLLEGE, "Owner Singh", "owner@gndec.ac.in", "OwnerPass123")
    hod, mentor = register_teacher(client, 1), register_teacher(client, 2)
    r = client.post("/api/auth/register/teacher", json={"name": "Ece Teacher", "email": "ece@x.edu", "password": "password123", "teacher_id": "E1", "department": "ECE",
                                                        "subjects": [], "invite_code": "invite-123"})
    assert r.status_code == 201, r.text
    studs = [register_student(client, n, section="a" if n < 3 else "b") for n in range(1, 5)]
    other = register_student(client, 9, branch="ece")
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == "owner"))
        set_hod(db, db.scalar(select(Department).where(Department.code == "CSE")), db.get(User, hod["user"]["id"]), owner)
        db.commit()
    return {"c": client, "hod": login(client, "t1@x.edu", "password123"), "mentor": mentor, "ece": r.json(), "studs": studs, "other": other}


def test_only_a_hod_sees_their_own_department(dept):
    c = dept["c"]
    assert c.get("/api/hod/overview", headers=H(dept["mentor"])).status_code == 403
    assert c.get("/api/hod/overview", headers=H(dept["studs"][0])).status_code == 403
    me = c.get("/api/auth/me", headers=H(dept["hod"])).json()
    assert me["is_hod"] and me["hod_of"] == "CSE"
    o = c.get("/api/hod/overview", headers=H(dept["hod"])).json()
    assert o["department"]["code"] == "CSE" and o["totals"]["students"] == 4 and o["totals"]["teachers"] == 2 and o["totals"]["without_mentor"] == 4
    assert {r["section"] for r in o["classes"]} == {"A", "B"} and len(o["leave_months"]) == 6
    assert any(a["kind"] == "no_mentor" for a in o["actions"])
    names = {s["name"] for s in c.get("/api/hod/students", headers=H(dept["hod"])).json()["students"]}
    assert names == {"Student 1", "Student 2", "Student 3", "Student 4"}                     # the ECE student is not listed
    assert {t["name"] for t in c.get("/api/hod/teachers", headers=H(dept["hod"])).json()} == {"Teacher 1", "Teacher 2"}


def test_hod_assigns_and_moves_mentees(dept):
    c, h = dept["c"], H(dept["hod"])
    ids = [s["user"]["id"] for s in dept["studs"]]
    r = c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": ids[:3]}, headers=h)
    assert r.status_code == 200 and r.json() == {"added": 3, "moved": 0, "unchanged": 0}
    assert len(c.get("/api/mentor/students", headers=H(dept["mentor"])).json()) == 3
    # a student asks for leave, then moves to the HOD as mentor: the unanswered request follows
    assert c.post("/api/leaves", json={"kind": "Casual", "from_date": D(1), "to_date": D(1)}, headers=H(dept["studs"][0])).status_code == 201
    r = c.post("/api/hod/mentees", json={"mentor_id": dept["hod"]["user"]["id"], "student_ids": ids[:1]}, headers=h)
    assert r.json()["moved"] == 1
    assert len(c.get("/api/leaves/inbox", headers=h).json()) == 1 and c.get("/api/leaves/inbox", headers=H(dept["mentor"])).json() == []
    # the mentor's sync of the HOD's group keeps working
    gid = c.get("/api/mentor/groups", headers=H(dept["mentor"])).json()[0]["id"]
    assert c.post(f"/api/mentor/groups/{gid}/sync", headers=H(dept["mentor"])).status_code == 200
    # outside the department: neither the teacher nor the student can be used
    assert c.post("/api/hod/mentees", json={"mentor_id": dept["ece"]["user"]["id"], "student_ids": ids[:1]}, headers=h).status_code == 404
    assert c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": [dept["other"]["user"]["id"]]}, headers=h).status_code == 404
    assert c.delete(f"/api/hod/mentees/{ids[1]}", headers=h).status_code == 204
    assert len(c.get("/api/mentor/students", headers=H(dept["mentor"])).json()) == 1
    with SessionLocal() as db:
        assert db.query(AuditLog).filter_by(action="mentor.assign", department="CSE").count() == 2


def test_long_leave_is_verified_by_the_mentor_and_approved_by_the_hod(dept):
    c, h, m = dept["c"], H(dept["hod"]), H(dept["mentor"])
    s1, s2 = dept["studs"][0], dept["studs"][1]
    c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": [s1["user"]["id"], s2["user"]["id"]]}, headers=h)
    short = c.post("/api/leaves", json={"kind": "Casual", "from_date": D(1), "to_date": D(2)}, headers=H(s1)).json()       # 2 days: the mentor decides alone
    long = c.post("/api/leaves", json={"kind": "Medical", "from_date": D(5), "to_date": D(9)}, headers=H(s1)).json()       # 5 days: the HOD decides
    assert c.post(f"/api/leaves/{short['id']}/decide", json={"approve": True}, headers=m).json()["status"] == "approved"
    assert c.post(f"/api/leaves/{long['id']}/decide", json={"approve": True}, headers=m).status_code == 409          # no document yet
    assert long["needs_proof"] is True and short["needs_proof"] is False
    proof(c, s1, long["id"])
    v = c.post(f"/api/leaves/{long['id']}/decide", json={"approve": True, "note": "Doctor's note seen"}, headers=m).json()
    assert v["status"] == "verified" and v["mentor_note"] == "Doctor's note seen"
    assert c.post(f"/api/leaves/{long['id']}/decide", json={"approve": True}, headers=m).status_code == 409
    waiting = c.get("/api/hod/leaves", headers=h).json()["items"]
    assert [w["id"] for w in waiting] == [long["id"]] and waiting[0]["can_decide"] and waiting[0]["mentor"] == "Teacher 2"
    assert c.get("/api/hod/overview", headers=h).json()["totals"]["to_approve"] == 1
    r = c.post(f"/api/hod/leaves/{long['id']}/decide", json={"approve": True, "note": "Get well soon"}, headers=h)
    assert r.json()["status"] == "approved" and r.json()["decision_note"] == "Get well soon"
    # a fresh pending leave is the mentor's; once it has waited too long the HOD may answer it
    p = c.post("/api/leaves", json={"kind": "Other", "from_date": D(20), "to_date": D(20)}, headers=H(s2)).json()
    assert c.post(f"/api/hod/leaves/{p['id']}/decide", json={"approve": False}, headers=h).status_code == 409
    with SessionLocal() as db:
        db.get(LeaveRequest, p["id"]).created_at -= timedelta(days=10)
        db.commit()
    assert c.get("/api/hod/leaves", headers=h).json()["items"][0]["escalated"]
    assert c.post(f"/api/hod/leaves/{p['id']}/decide", json={"approve": False}, headers=h).json()["status"] == "declined"
    # the student of another department is out of reach
    o = c.post("/api/leaves", json={"kind": "Casual", "from_date": D(1), "to_date": D(1)}, headers=H(dept["other"]))
    assert o.status_code == 409                                                                     # no mentor: nobody to ask
    assert [l["status"] for l in c.get("/api/leaves/mine", headers=H(s1)).json()] == ["approved", "approved"]


def test_a_department_without_a_hod_keeps_the_mentor_answer_final(dept):
    c, m = dept["c"], H(dept["mentor"])
    c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": [dept["studs"][0]["user"]["id"]]}, headers=H(dept["hod"]))
    with SessionLocal() as db:
        db.scalar(select(Department).where(Department.code == "CSE")).hod_user_id = None
        db.commit()
    l = c.post("/api/leaves", json={"kind": "Medical", "from_date": D(1), "to_date": D(10)}, headers=H(dept["studs"][0])).json()
    proof(c, dept["studs"][0], l["id"])
    assert c.post(f"/api/leaves/{l['id']}/decide", json={"approve": True}, headers=m).json()["status"] == "approved"


def test_hod_corrects_student_details_with_a_reason(dept):
    c, h = dept["c"], H(dept["hod"])
    sid = dept["studs"][0]["user"]["id"]
    body = {"year": 3, "section": "b", "subsection": None, "semester": 5, "crn": "C1", "urn": "U1", "roll_number": "1"}
    assert c.put(f"/api/hod/students/{sid}", json=body, headers=h).status_code == 422                 # no reason
    assert c.put(f"/api/hod/students/{sid}", json={**body, "branch": "ECE", "reason": "move"}, headers=h).status_code == 422   # the department cannot change here
    r = c.put(f"/api/hod/students/{sid}", json={**body, "reason": "Section list from the office"}, headers=h)
    assert r.status_code == 200 and r.json()["changed"] >= 2
    me = c.get("/api/auth/me", headers=H(dept["studs"][0])).json()
    assert me["student"]["section"] == "B" and me["student"]["branch"] == "CSE"
    assert c.put(f"/api/hod/students/{dept['other']['user']['id']}", json={**body, "reason": "x y z"}, headers=h).status_code == 404
    assert c.put(f"/api/hod/students/{dept['studs'][1]['user']['id']}", json={**body, "reason": "dup crn"}, headers=h).status_code == 409
    with SessionLocal() as db:
        a = db.query(AuditLog).filter_by(action="student.correct").one()
        assert "Section list from the office" in a.detail and a.department == "CSE"
    acts = [a["action"] for a in c.get("/api/hod/overview", headers=h).json()["recent"]]
    assert "student.correct" in acts


def test_notices_and_documents_for_the_department(dept):
    c, h = dept["c"], H(dept["hod"])
    r = c.post("/api/hod/notices", data={"title": "Staff meeting", "body": "Friday 3 pm", "requires_ack": "true"}, files=[("files", ("agenda.png", PNG, "image/png"))], headers=h)
    assert r.status_code == 201 and r.json()["sent"] == 1                                                    # only the mentor: not the HOD, not ECE
    mine = c.get("/api/staff-notices", headers=H(dept["mentor"])).json()["items"]
    assert mine[0]["title"] == "Staff meeting" and mine[0]["from"] == "Teacher 1"
    assert c.get("/api/staff-notices", headers=H(dept["ece"])).json()["items"] == []
    owner = login(c, "owner@gndec.ac.in", "OwnerPass123")
    assert c.get("/api/owner/notices", headers=H(owner)).json()["total"] == 0                               # the owner's list is the owner's own notices
    c.post(f"/api/staff-notices/{mine[0]['id']}/ack", headers=H(dept["mentor"]))
    sent = c.get("/api/hod/notices", headers=h).json()
    assert sent[0]["acked"] == 1 and sent[0]["not_read"] == []
    assert c.post("/api/hod/notices", data={"title": "x"}, headers=H(dept["mentor"])).status_code == 403

    d = c.post("/api/hod/documents", data={"title": "Lab rules", "category": "Circular"}, files={"file": ("rules.png", PNG, "image/png")}, headers=h)
    assert d.status_code == 201
    assert c.post("/api/hod/documents", data={"title": "x", "category": "Nope"}, files={"file": ("r.png", PNG, "image/png")}, headers=h).status_code == 422
    lst = c.get("/api/dept-docs", headers=H(dept["mentor"])).json()
    assert lst["department"] == "CSE" and not lst["can_manage"] and lst["items"][0]["title"] == "Lab rules"
    assert c.get("/api/dept-docs", headers=h).json()["can_manage"]
    did = d.json()["id"]
    assert c.get(f"/api/dept-docs/{did}/file", headers=H(dept["mentor"])).content == PNG
    assert c.get(f"/api/dept-docs/{did}/file", headers=H(dept["ece"])).status_code == 404
    assert c.get("/api/dept-docs", headers=H(dept["studs"][0])).status_code == 403
    assert c.delete(f"/api/hod/documents/{did}", headers=H(dept["mentor"])).status_code == 403
    assert c.delete(f"/api/hod/documents/{did}", headers=h).status_code == 204


def test_dashboards_follow_the_roles_and_the_mentor_sees_their_mentees(dept):
    """A plain teacher is neither mentor nor HOD; mentees make a mentor; the mentor overview covers only their own mentees."""
    c, h, m = dept["c"], H(dept["hod"]), H(dept["mentor"])
    me = c.get("/api/auth/me", headers=m).json()
    assert not me["is_mentor"] and not me["is_hod"]
    assert c.get("/api/mentor/overview", headers=m).json()["totals"]["mentees"] == 0
    s1, s2, s3 = dept["studs"][:3]
    c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": [s1["user"]["id"], s2["user"]["id"]]}, headers=h)
    c.post("/api/hod/mentees", json={"mentor_id": dept["hod"]["user"]["id"], "student_ids": [s3["user"]["id"]]}, headers=h)
    assert c.get("/api/auth/me", headers=m).json()["is_mentor"]
    hod_me = c.get("/api/auth/me", headers=h).json()
    assert hod_me["is_mentor"] and hod_me["is_hod"]                                             # all three dashboards
    short = c.post("/api/leaves", json={"kind": "Casual", "from_date": D(0), "to_date": D(0)}, headers=H(s1)).json()
    c.post(f"/api/leaves/{short['id']}/decide", json={"approve": True}, headers=m)
    c.post("/api/leaves", json={"kind": "Medical", "from_date": D(3), "to_date": D(8)}, headers=H(s2))
    o = c.get("/api/mentor/overview", headers=m).json()
    t = o["totals"]
    assert t["mentees"] == 2 and t["pending"] == 1 and t["away"] == 1 and t["with_hod"] == 0
    assert o["pending"][0]["name"] == "Student 2" and o["pending"][0]["days"] == 6
    assert [a["name"] for a in o["away"]] == ["Student 1"] and o["groups"][0]["label"] == "Assigned by HOD"
    assert c.get("/api/mentor/overview", headers=h).json()["totals"]["mentees"] == 1                 # the HOD's own mentee only


def test_menu_badges_and_dashboard_attendance_match_the_rest_of_the_app(dept):
    c, h, m = dept["c"], H(dept["hod"]), H(dept["mentor"])
    s1 = dept["studs"][0]
    c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": [s1["user"]["id"]]}, headers=h)
    assert c.get("/api/dashboard/badges", headers=m).json() == {"leaves": 0, "notices": 0}
    l = c.post("/api/leaves", json={"kind": "Medical", "from_date": D(2), "to_date": D(7)}, headers=H(s1)).json()
    c.post("/api/hod/notices", data={"title": "Hello"}, headers=h)
    assert c.get("/api/dashboard/badges", headers=m).json() == {"leaves": 1, "notices": 1}
    proof(c, s1, l["id"])
    c.post(f"/api/leaves/{l['id']}/decide", json={"approve": True}, headers=m)
    assert c.get("/api/dashboard/badges", headers=m).json()["leaves"] == 0
    assert c.get("/api/dashboard/badges", headers=h).json()["hodleaves"] == 1
    assert c.get("/api/dashboard/badges", headers=H(s1)).status_code == 403
    # attendance totals from an import show on the student dashboard, the same number as the Attendance page
    from app.models import AttendanceRecord
    with SessionLocal() as db:
        db.add(AttendanceRecord(teacher_id=dept["mentor"]["user"]["id"], student_id=s1["user"]["id"], subject="ML", attended=30, total=40))
        db.commit()
    dash = c.get("/api/dashboard/student", headers=H(s1)).json()["attendance"]["overall"]
    page = c.get("/api/attendance/me", headers=H(s1)).json()["overall"]
    assert dash["percent"] == 75.0 and page["attended"] == 30 and page["total"] == 40
