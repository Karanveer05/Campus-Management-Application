"""Leave documents, HOD notices to teachers / students / both with who-has-seen-it, staff IDs that follow a department move, the profile's department lock,
and the form types (anonymous feedback, survey results for students)."""
import io
from datetime import date, timedelta

from openpyxl import load_workbook
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Department, User
from tests.test_forms import Q, answer, make, qids, world, zulu  # noqa: F401  (world is a fixture)
from tests.test_hod import PNG, dept  # noqa: F401  (dept is a fixture)
from tests.test_owner import H, login

D = lambda n: (date.today() + timedelta(days=n)).isoformat()
PDF = b"%PDF-1.4\n%demo\n"


def test_leave_documents_from_student_mentor_and_hod(dept):  # noqa: F811
    c, hod, mentor = dept["c"], dept["hod"], dept["mentor"]
    s, other = dept["studs"][0], dept["studs"][1]
    assert c.post("/api/hod/mentees", json={"mentor_id": mentor["user"]["id"], "student_ids": [s["user"]["id"]]}, headers=H(hod)).status_code == 200
    lid = c.post("/api/leaves", json={"kind": "Medical", "from_date": D(1), "to_date": D(6)}, headers=H(s)).json()["id"]
    r = c.post(f"/api/leaves/{lid}/files", files=[("files", ("certificate.pdf", PDF, "application/pdf")), ("files", ("photo.png", PNG, "image/png"))], headers=H(s))
    assert r.status_code == 201 and [f["name"] for f in r.json()["files"]] == ["certificate.pdf", "photo.png"]
    assert c.post(f"/api/leaves/{lid}/files", files=[("files", ("x.exe", b"MZ", "application/octet-stream"))], headers=H(s)).status_code == 415
    assert c.post(f"/api/leaves/{lid}/files", files=[("files", ("x.pdf", PDF, "application/pdf"))], headers=H(other)).status_code == 404        # not their leave
    fid = r.json()["files"][0]["id"]
    for who, ok in ((s, 200), (mentor, 200), (hod, 200), (other, 404), (dept["ece"], 404)):
        assert c.get(f"/api/leaves/files/{fid}", headers=H(who)).status_code == ok
    inbox = c.get("/api/leaves/inbox", headers=H(mentor)).json()
    assert inbox[0]["files"][0]["name"] == "certificate.pdf"
    assert c.post(f"/api/leaves/{lid}/decide", json={"approve": True}, headers=H(mentor)).json()["status"] == "verified"
    assert len(c.get("/api/hod/leaves", headers=H(hod)).json()["items"][0]["files"]) == 2
    assert c.post(f"/api/hod/leaves/{lid}/decide", json={"approve": True}, headers=H(hod)).status_code == 200
    r = c.post(f"/api/leaves/{lid}/files", files=[("files", ("approval.pdf", PDF, "application/pdf"))], headers=H(hod))                        # the HOD's signed approval
    assert r.status_code == 201 and r.json()["files"][-1]["by"] == "hod"
    assert c.get(f"/api/leaves/files/{r.json()['files'][-1]['id']}", headers=H(s)).status_code == 200
    assert c.post(f"/api/leaves/{lid}/files", files=[("files", ("late.pdf", PDF, "application/pdf"))], headers=H(s)).status_code == 409         # answered: the student cannot add now


def test_hod_notice_to_both_and_who_has_seen_it(dept):  # noqa: F811
    c, hod, mentor = dept["c"], dept["hod"], dept["mentor"]
    s1, s3 = dept["studs"][0], dept["studs"][2]
    r = c.post("/api/hod/notices", data={"title": "Exam week", "body": "Bring your ID card.", "to": "both"}, files=[("files", ("datesheet.pdf", PDF, "application/pdf"))], headers=H(hod))
    assert r.status_code == 201 and r.json()["teachers"] == 1 and r.json()["students"] == 4
    sent = c.get("/api/hod/notices", headers=H(hod)).json()
    t, st = next(n for n in sent if n["kind"] == "teachers"), next(n for n in sent if n["kind"] == "students")
    assert t["read"] == 0 and st["read"] == 0 and st["files"][0]["name"] == "datesheet.pdf"
    board = c.get("/api/announcements/mine", headers=H(s1)).json()                                        # opening the Notice Board counts as seeing it
    assert board[0]["new"] is True and board[0]["files"][0]["name"] == "datesheet.pdf"
    assert c.get(f"/api/announcements/files/{board[0]['files'][0]['id']}", headers=H(s1)).status_code == 200
    assert c.get(f"/api/announcements/files/{board[0]['files'][0]['id']}", headers=H(dept["other"])).status_code == 404   # the ECE student did not get it
    assert c.get("/api/announcements/mine", headers=H(s1)).json()[0]["new"] is False
    who = c.get(f"/api/announcements/{st['id']}/recipients", headers=H(hod)).json()["recipients"]
    assert sum(1 for p in who if p["read_at"]) == 1 and len(who) == 4
    c.post(f"/api/staff-notices/{t['id']}/read", headers=H(mentor))
    staff = c.get(f"/api/hod/notices/{t['id']}/recipients", headers=H(hod)).json()["recipients"]
    assert staff[0]["read_at"] and staff[0]["id_text"]
    assert c.get(f"/api/hod/notices/{t['id']}/recipients", headers=H(mentor)).status_code == 403
    r = c.post("/api/hod/notices", data={"title": "Year 3 B only", "body": "Lab moved.", "to": "students", "year": "3", "section": "b"}, headers=H(hod))
    assert r.json()["students"] == 2 and r.json()["teachers"] == 0
    assert c.get("/api/announcements/mine", headers=H(s3)).json()[0]["title"] == "Year 3 B only"
    assert c.delete(f"/api/hod/notices/{st['id']}?kind=students", headers=H(hod)).status_code == 204
    assert all(a["title"] != "Exam week" for a in c.get("/api/announcements/mine", headers=H(s1)).json())


def test_staff_id_follows_a_move_and_the_old_one_still_signs_in(dept):  # noqa: F811
    c, mentor = dept["c"], dept["mentor"]
    owner = login(c, "owner@gndec.ac.in", "OwnerPass123")
    with SessionLocal() as db:
        u = db.get(User, mentor["user"]["id"])
        u.teacher.teacher_id = "CSE-002"
        db.commit()
        ece = db.scalar(select(Department.id).where(Department.code == "ECE"))
    r = c.post(f"/api/owner/departments/{ece}/hod", json={"user_id": mentor["user"]["id"], "move": True}, headers=H(owner))
    assert r.status_code == 200, r.text
    me = c.get("/api/auth/me", headers=H(mentor)).json()["teacher"]
    assert me["department"] == "ECE" and me["teacher_id"].startswith("ECE-")
    assert c.post("/api/auth/login", json={"email": "CSE-002", "password": "password123"}).status_code == 200                # the old ID still works
    assert c.post("/api/auth/login", json={"email": me["teacher_id"], "password": "password123"}).status_code == 200


def test_a_teacher_cannot_change_their_own_department_once_there_is_an_owner(dept):  # noqa: F811
    c, t = dept["c"], dept["mentor"]
    c.put("/api/profile/me", json={"department": "ECE"}, headers=H(t))
    assert c.get("/api/auth/me", headers=H(t)).json()["teacher"]["department"] == "CSE"


def test_anonymous_feedback_and_survey_results(world):  # noqa: F811
    c, t, s1, s2, _ = world
    fb = make(c, t, {"title": "Course feedback", "kind": "feedback", "anonymous": True, "closes_at": zulu(days=2),
                     "questions": [Q("scale", "Overall", min=1, max=5, required=True), Q("paragraph", "Comments")]}, {"branch": "cse", "year": 3})
    q = qids(c, t, fb)
    answer(c, s1, fb, {q["Overall"]: 5, q["Comments"]: "Loved it"})
    rows = c.get(f"/api/forms/{fb}/responses", headers=H(t)).json()
    assert rows["form"]["anonymous"] is True and rows["form"]["kind"] == "feedback"
    done = [r for r in rows["rows"] if r["status"] == "submitted"]
    assert done and done[0]["answers"] == {} and done[0]["response_id"] is None                       # who submitted is shown, what they wrote is not
    assert rows["question_stats"][0]["counts"]["5"] == 1
    ws = load_workbook(io.BytesIO(c.get(f"/api/forms/{fb}/export.xlsx", headers=H(t)).content))["Responses"]
    assert ws.cell(row=2, column=2).value == "Anonymous" and "Loved it" in [c_.value for c_ in ws[2]]
    body = {"title": "Course feedback", "kind": "feedback", "anonymous": False, "closes_at": zulu(days=2), "questions": [Q("scale", "Overall", min=1, max=5, required=True), Q("paragraph", "Comments")]}
    assert c.put(f"/api/forms/{fb}", json=body, headers=H(t)).status_code == 409                       # it cannot be made named afterwards

    sv = make(c, t, {"title": "Trip poll", "kind": "survey", "show_results": "after_submit", "closes_at": zulu(days=2),
                     "questions": [Q("single", "Where?", options=["Manali", "Goa"], required=True)]}, {"branch": "cse", "year": 3})
    q = qids(c, t, sv)
    assert c.get(f"/api/myforms/{sv}/result", headers=H(s1)).status_code == 403                       # not before submitting
    answer(c, s1, sv, {q["Where?"]: "Goa"})
    answer(c, s2, sv, {q["Where?"]: "Goa"})
    res = c.get(f"/api/myforms/{sv}/result", headers=H(s1)).json()
    assert res["survey"] is True and res["submitted"] == 2 and res["questions"][0]["counts"]["Goa"] == 2
    assert "student" not in str(res)
    items = c.get("/api/forms?kind=survey", headers=H(t)).json()["items"]
    assert [i["title"] for i in items] == ["Trip poll"]
