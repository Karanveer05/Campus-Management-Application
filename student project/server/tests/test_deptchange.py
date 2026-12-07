"""Department change: the HOD a student leaves releases them, the HOD they join accepts them with their new class; a no, or a department without a HOD,
sends it to the owner, whose answer is final."""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import AuditLog, Department, LeaveRequest, MentorStudent, User
from app.routers.owner import set_hod
from tests.test_hod import dept  # noqa: F401  (the fixture)
from tests.test_owner import H, login

D = lambda n: (date.today() + timedelta(days=n)).isoformat()
PLACE = {"year": 2, "section": "C", "roll_number": "77"}


@pytest.fixture()
def two(dept):  # noqa: F811
    """The CSE setup from test_hod, plus the ECE teacher as HOD of ECE, and the owner signed in."""
    c = dept["c"]
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == "owner"))
        set_hod(db, db.scalar(select(Department).where(Department.code == "ECE")), db.get(User, dept["ece"]["user"]["id"]), owner)
        db.commit()
    return {**dept, "ece_hod": login(c, "ece@x.edu", "password123"), "owner": login(c, "owner@gndec.ac.in", "OwnerPass123")}


def _branch(uid):
    with SessionLocal() as db:
        return db.get(User, uid).student


def out_of_cse(c, two, student, to="ECE", reason="University approved the branch change"):
    """The CSE HOD starts moving one of their students out (which also counts as CSE releasing them)."""
    return c.post("/api/dept-change/hod", json={"student_id": student["user"]["id"], "to_dept": to, "reason": reason}, headers=H(two["hod"]))


def test_a_student_cannot_ask_to_move_and_cannot_withdraw_a_hods_move(two):
    c, s = two["c"], two["studs"][0]
    r = c.post("/api/dept-change", json={"to_dept": "ECE", "reason": "I got a branch change after first year"}, headers=H(s))
    assert r.status_code == 403 and "HOD" in r.json()["detail"]
    rid = out_of_cse(c, two, s).json()["id"]
    assert c.post(f"/api/dept-change/{rid}/cancel", headers=H(s)).status_code == 404                     # the move is the HOD's, not the student's
    mine = c.get("/api/dept-change/mine", headers=H(s)).json()["requests"]
    assert mine[0]["id"] == rid and mine[0]["started_as"] == "from_hod"                                  # the student still sees it (read only)


def test_hod_moves_a_student_and_the_other_hod_accepts(two):
    c, s = two["c"], two["studs"][0]
    sid, mentor = s["user"]["id"], two["mentor"]["user"]["id"]
    assert c.post("/api/hod/mentees", json={"mentor_id": mentor, "student_ids": [sid]}, headers=H(two["hod"])).status_code == 200
    assert c.post("/api/leaves", json={"kind": "Casual", "from_date": D(1), "to_date": D(1)}, headers=H(s)).status_code == 201

    r = out_of_cse(c, two, s)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert r.json()["status"] == "open" and r.json()["from"]["answer"] == "release" and r.json()["waiting_on"] == ["to_hod"]
    assert out_of_cse(c, two, s, to="IT").status_code == 409                                             # one move at a time
    assert c.get("/api/dashboard/badges", headers=H(two["ece_hod"])).json()["hoddeptchange"] == 1

    # the mentor is not the HOD; CSE has already said yes; accepting needs the new class
    assert c.post(f"/api/dept-change/{rid}/answer", json={"yes": True}, headers=H(two["mentor"])).status_code == 403
    assert c.post(f"/api/dept-change/{rid}/answer", json={"yes": True}, headers=H(two["hod"])).status_code == 409
    assert c.post(f"/api/dept-change/{rid}/answer", json={"yes": True}, headers=H(two["ece_hod"])).status_code == 422
    assert _branch(sid).branch == "CSE"

    r = c.post(f"/api/dept-change/{rid}/answer", json={"yes": True, "placement": {**PLACE, "mentor_id": two["ece"]["user"]["id"]}}, headers=H(two["ece_hod"]))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    p = _branch(sid)
    assert (p.branch, p.year, p.section, p.roll_number) == ("ECE", 2, "C", "77")
    with SessionLocal() as db:
        assert db.get(MentorStudent, sid).mentor_id == two["ece"]["user"]["id"]                    # the new mentor, not the CSE one
        l = db.scalar(select(LeaveRequest).where(LeaveRequest.student_id == sid))
        assert l.status == "pending" and l.mentor_id == two["ece"]["user"]["id"]                     # the unanswered leave followed
        assert {a.department for a in db.scalars(select(AuditLog).where(AuditLog.action == "student.dept_change"))} == {"CSE", "ECE"}
    assert sid not in {x["id"] for x in c.get("/api/hod/students", headers=H(two["hod"])).json()["students"]}
    assert sid in {x["id"] for x in c.get("/api/hod/students", headers=H(two["ece_hod"])).json()["students"]}
    assert c.get("/api/dept-change/mine", headers=H(s)).json()["requests"][0]["status"] == "approved"


def test_a_no_goes_to_the_owner(two):
    c, s = two["c"], two["studs"][1]
    rid = out_of_cse(c, two, s, reason="Wants to study electronics").json()["id"]
    assert c.post(f"/api/dept-change/{rid}/answer", json={"yes": False}, headers=H(two["ece_hod"])).status_code == 422      # a no needs a reason
    r = c.post(f"/api/dept-change/{rid}/answer", json={"yes": False, "note": "No seats this year"}, headers=H(two["ece_hod"]))
    assert r.json()["status"] == "owner" and r.json()["waiting_on"] == ["owner"]
    assert any(a["kind"] == "dept_change" for a in c.get("/api/owner/overview", headers=H(two["owner"])).json()["alerts"])
    assert [x["id"] for x in c.get("/api/dept-change/owner", headers=H(two["owner"])).json()["items"]] == [rid]
    assert c.post(f"/api/dept-change/{rid}/decide", json={"approve": False}, headers=H(two["owner"])).status_code == 422
    assert c.post(f"/api/dept-change/{rid}/decide", json={"approve": True}, headers=H(two["owner"])).status_code == 422      # nobody gave the new class yet
    r = c.post(f"/api/dept-change/{rid}/decide", json={"approve": False, "note": "Stay in CSE"}, headers=H(two["owner"]))
    assert r.json()["status"] == "rejected" and _branch(s["user"]["id"]).branch == "CSE"
    assert out_of_cse(c, two, s, reason="Trying again next term").status_code == 201                    # closed, so a new one is allowed


def test_no_hod_means_the_owner_decides(two):
    c, s = two["c"], two["studs"][2]
    sid = s["user"]["id"]
    assert c.post("/api/hod/mentees", json={"mentor_id": two["mentor"]["user"]["id"], "student_ids": [sid]}, headers=H(two["hod"])).status_code == 200
    assert c.post("/api/leaves", json={"kind": "Casual", "from_date": D(2), "to_date": D(2)}, headers=H(s)).status_code == 201
    r = out_of_cse(c, two, s, to="IT", reason="Moving to information technology").json()                # IT has no HOD
    assert r["status"] == "owner" and r["waiting_on"] == ["owner"]                                      # CSE released at once; nobody in IT can accept
    rid = r["id"]
    assert c.get(f"/api/dept-change/owner/{rid}/mentors", headers=H(two["owner"])).json() == []
    sem = _branch(sid).semester
    r = c.post(f"/api/dept-change/{rid}/decide", json={"approve": True, "placement": {"year": 2, "section": "a"}}, headers=H(two["owner"]))
    assert r.status_code == 200, r.text
    p = _branch(sid)
    assert (p.branch, p.section) == ("IT", "A") and p.semester == (sem if sem in (3, 4) else None)     # no semester given: the old one stays if it fits year 2
    with SessionLocal() as db:
        assert db.get(MentorStudent, sid) is None                                                        # no mentor in IT yet
        assert db.scalar(select(LeaveRequest).where(LeaveRequest.student_id == sid)).status == "declined"   # closed, with a note


def test_hod_brings_a_student_in_and_the_roll_number_must_be_free(two):
    c = two["c"]
    s, other = two["studs"][3], two["other"]                                                          # CSE student, and the ECE student already in ECE
    found = c.get("/api/dept-change/hod/find?q=Student 4", headers=H(two["ece_hod"])).json()
    assert [f["id"] for f in found] == [s["user"]["id"]]                                              # ECE's own student is not offered
    taken = _branch(other["user"]["id"])
    bad = {"student_id": s["user"]["id"], "reason": "Admitted to ECE by the board", "placement": {"year": taken.year, "section": taken.section, "roll_number": taken.roll_number}}
    assert c.post("/api/dept-change/hod", json={**bad, "placement": None}, headers=H(two["ece_hod"])).status_code == 422
    assert c.post("/api/dept-change/hod", json={**bad, "placement": {**bad["placement"], "mentor_id": two["mentor"]["user"]["id"]}}, headers=H(two["ece_hod"])).status_code == 422  # a CSE mentor
    r = c.post("/api/dept-change/hod", json=bad, headers=H(two["ece_hod"]))
    assert r.status_code == 201 and r.json()["to"]["answer"] == "accept" and r.json()["waiting_on"] == ["from_hod"]
    rid = r.json()["id"]
    assert [x["id"] for x in c.get("/api/dept-change/hod", headers=H(two["hod"])).json()["items"]] == [rid]
    assert c.post(f"/api/dept-change/{rid}/answer", json={"yes": True}, headers=H(two["hod"])).status_code == 409                        # that roll number is taken
    assert c.post(f"/api/dept-change/{rid}/cancel", headers=H(two["hod"])).status_code == 404                                          # only its starter
    assert c.post(f"/api/dept-change/{rid}/cancel", headers=H(two["ece_hod"])).json()["status"] == "cancelled"
    assert _branch(s["user"]["id"]).branch == "CSE"


def test_hod_sends_a_student_out(two):
    c, s = two["c"], two["studs"][0]
    assert c.post("/api/dept-change/hod", json={"student_id": s["user"]["id"], "to_dept": "CSE", "reason": "same department again"}, headers=H(two["hod"])).status_code == 422
    r = c.post("/api/dept-change/hod", json={"student_id": s["user"]["id"], "to_dept": "ECE", "reason": "University approved the transfer"}, headers=H(two["hod"]))
    assert r.status_code == 201 and r.json()["from"]["answer"] == "release"
    assert c.post(f"/api/dept-change/{r.json()['id']}/cancel", headers=H(two["studs"][1])).status_code == 404
    r = c.post(f"/api/dept-change/{r.json()['id']}/answer", json={"yes": True, "placement": {"year": 1, "section": "b", "semester": 3}}, headers=H(two["ece_hod"]))
    assert r.status_code == 422                                                                       # semester 3 is not in year 1
