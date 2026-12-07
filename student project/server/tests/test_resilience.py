"""The live-simulation and edge-case round: faster notification checks, and what happens on double clicks, bad numbers and two people acting at once."""
import threading
import time

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.database import SessionLocal
from app.main import app
from app.models import DeptChangeRequest, LeaveRequest, Notification, StaffNotice
from app.routers import deptchange, leaves
from tests.test_deptchange import two  # noqa: F401  (a fixture)
from tests.test_hod import D, dept  # noqa: F401  (dept is a fixture)
from tests.test_owner import H


def at_once(n, call):
    """call(client, i) from n threads released together, each with its own client (as n browsers would); returns the status codes."""
    gate, out = threading.Barrier(n), [None] * n

    def run(i):
        c = TestClient(app)
        gate.wait()
        out[i] = call(c, i).status_code
    ts = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return sorted(out)


def slow(monkeypatch, module, name, seconds=0.3):
    """Make the gap between "check" and "save" wide, so two requests that are not kept apart would surely both get through it."""
    real = getattr(module, name)

    def wrapper(*a, **k):
        time.sleep(seconds)
        return real(*a, **k)
    monkeypatch.setattr(module, name, wrapper)


def count(model, *where):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def test_the_cheap_notification_check_changes_only_when_something_arrives_or_is_read(dept):  # noqa: F811
    c, s = dept["c"], dept["studs"][0]
    c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": [s["user"]["id"]]}, headers=H(dept["hod"]))
    first = c.get("/api/notifications/latest", headers=H(s)).json()
    assert set(first) == {"latest", "unread"}
    assert c.get("/api/notifications/latest", headers=H(s)).json() == first                         # nothing new: the screen does not fetch the list
    r = c.post("/api/leaves", json={"kind": "Casual", "from_date": D(30), "to_date": D(30), "reason": "Family function"}, headers=H(s))
    assert r.status_code == 201, r.text
    c.post(f"/api/leaves/{r.json()['id']}/decide", json={"approve": True}, headers=H(dept["mentor"]))
    now = c.get("/api/notifications/latest", headers=H(s)).json()
    assert now["latest"] > first["latest"] and now["unread"] == first["unread"] + 1
    full = c.get("/api/notifications", headers=H(s)).json()
    assert full["items"][0]["id"] == now["latest"] and full["unread"] == now["unread"]                # the check agrees with the list
    c.post("/api/notifications/read-all", headers=H(s))
    assert c.get("/api/notifications/latest", headers=H(s)).json() == {"latest": now["latest"], "unread": 0}
    assert c.get("/api/notifications/latest").status_code == 401


def _mentee(c, dept, s):
    assert c.post("/api/hod/mentees", json={"mentor_id": dept["mentor"]["user"]["id"], "student_ids": [s["user"]["id"]]}, headers=H(dept["hod"])).status_code == 200


# ---------------------------------------------------------------------------------- bad numbers and blank text
def test_nan_and_infinity_in_marks_are_refused_cleanly_not_a_server_error(dept):  # noqa: F811
    c, t, s = dept["c"], dept["mentor"], dept["studs"][0]
    e = c.post("/api/exams", json={"name": "MST 1", "subject": "DBMS", "exam_date": D(10), "start": "10:00", "end": "11:00", "audience": {"branch": "CSE", "year": 3}}, headers=H(t))
    assert e.status_code == 201, e.text
    put = lambda raw: c.put(f"/api/exams/{e.json()['id']}/results", content='{"rows": [{"student_id": %d, "marks": %s}]}' % (s["user"]["id"], raw),
                            headers={**H(t), "Content-Type": "application/json"})
    for raw in ("NaN", "-NaN", "Infinity", "-Infinity", "-15", "150"):
        r = put(raw)
        assert r.status_code == 422 and r.json()["detail"], (raw, r.status_code, r.text[:200])            # a 422 with a readable reason, never a 500
    assert put("72.5").status_code == 200
    a = c.post("/api/assignments", data={"title": "Normal forms", "subject": "DBMS", "description": "x", "due_at": "2099-01-01T10:00:00Z", "max_marks": "20",
                                         "audience": '{"branch": "CSE", "year": 3}'}, headers=H(t)).json()
    c.post(f"/api/assignments/{a['id']}/submit", data={"text": "answer"}, headers=H(s))
    sub = next(x for x in c.get(f"/api/assignments/{a['id']}/submissions", headers=H(t)).json()["items"] if x["submission"])["submission"]["id"]
    grade = lambda raw: c.put(f"/api/assignments/submissions/{sub}/grade", content='{"marks": %s}' % raw, headers={**H(t), "Content-Type": "application/json"})
    assert grade("NaN").status_code == 422 and grade("17.5").json()["detail"][0]["type"] == "int_from_float" and grade("17").status_code == 200


def test_a_validation_error_does_not_echo_a_huge_input_back(dept):  # noqa: F811
    c, s = dept["c"], dept["studs"][0]
    r = c.post("/api/announcements", json={"title": "Hello", "body": "C" * 50000, "audience": {"branch": "CSE"}}, headers=H(dept["mentor"]))
    assert r.status_code == 422 and len(r.content) < 2000 and r.json()["detail"][0]["type"] == "string_too_long"


def test_a_title_of_only_spaces_is_refused_on_the_upload_forms_too(dept):  # noqa: F811
    c, hod, t = dept["c"], dept["hod"], dept["mentor"]
    for title in ("   ", "\t \n"):
        r = c.post("/api/hod/notices", data={"title": title, "body": "x", "to": "both"}, headers=H(hod))
        assert r.status_code == 422 and r.json()["detail"][0]["type"] == "string_pattern_mismatch", r.text
        r = c.post("/api/assignments", data={"title": title, "subject": "DBMS", "due_at": "2099-01-01T10:00:00Z", "audience": '{"branch": "CSE"}'}, headers=H(t))
        assert r.status_code == 422, r.text
    assert c.post("/api/assignments", data={"title": "Lab 1", "subject": "  ", "due_at": "2099-01-01T10:00:00Z", "audience": '{"branch": "CSE"}'}, headers=H(t)).status_code == 422
    assert count(StaffNotice) == 0
    assert c.post("/api/hod/notices", data={"title": "  Lab moved  ", "body": "x", "to": "teachers"}, headers=H(hod)).status_code == 201     # spaces around real words are fine


# ---------------------------------------------------------------------------------- double clicks and two people at once
def test_send_leave_clicked_five_times_at_once_makes_one_request(dept, monkeypatch):  # noqa: F811
    c, s = dept["c"], dept["studs"][0]
    _mentee(c, dept, s)
    slow(monkeypatch, leaves, "notify")
    codes = at_once(5, lambda cl, i: cl.post("/api/leaves", json={"kind": "Casual", "from_date": D(40), "to_date": D(40), "reason": "Wedding"}, headers=H(s)))
    assert codes == [201, 409, 409, 409, 409] and count(LeaveRequest, LeaveRequest.student_id == s["user"]["id"]) == 1


def test_approve_clicked_five_times_at_once_decides_once(dept, monkeypatch):  # noqa: F811
    c, s = dept["c"], dept["studs"][0]
    _mentee(c, dept, s)
    lid = c.post("/api/leaves", json={"kind": "Casual", "from_date": D(41), "to_date": D(41), "reason": "Wedding"}, headers=H(s)).json()["id"]
    slow(monkeypatch, leaves, "notify")
    codes = at_once(5, lambda cl, i: cl.post(f"/api/leaves/{lid}/decide", json={"approve": True}, headers=H(dept["mentor"])))
    assert codes == [200, 409, 409, 409, 409]
    assert count(Notification, Notification.user_id == s["user"]["id"], Notification.title.like("Your leave was approved%")) == 1


def test_nobody_can_make_their_own_account_unless_sign_up_is_switched_on(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "SELF_SIGNUP", False)
    s = client.post("/api/auth/register/student", json={"name": "New Student", "email": "new@x.edu", "password": "password123", "roll_number": "1", "crn": "C1", "urn": "U1",
                                                           "year": 1, "branch": "cse", "section": "a"})
    t = client.post("/api/auth/register/teacher", json={"name": "New Teacher", "email": "nt@x.edu", "password": "password123", "teacher_id": "T9", "department": "CSE",
                                                           "subjects": [], "invite_code": "invite-123"})
    assert s.status_code == 403 and t.status_code == 403 and "college office" in s.json()["detail"]


def _old_student_request(student, to="ECE"):
    """A request a student made before students stopped starting them: neither HOD has answered yet."""
    from app.services.common import now_utc
    with SessionLocal() as db:
        r = DeptChangeRequest(student_id=student["user"]["id"], from_dept="CSE", to_dept=to, reason="Asked before the HOD-only rule", started_by=student["user"]["id"],
                              started_as="student", created_at=now_utc())
        db.add(r)
        db.commit()
        return r.id


def test_both_hods_saying_yes_at_the_same_moment_moves_the_student(two, monkeypatch):  # noqa: F811
    c, s = two["c"], two["studs"][0]
    rid = _old_student_request(s)
    slow(monkeypatch, deptchange, "_advance")
    answers = [({"yes": True, "note": "ok"}, two["hod"]), ({"yes": True, "placement": {"year": 2, "section": "C", "roll_number": "77"}}, two["ece_hod"])]
    codes = at_once(2, lambda cl, i: cl.post(f"/api/dept-change/{rid}/answer", json=answers[i][0], headers=H(answers[i][1])))
    assert codes == [200, 200]
    with SessionLocal() as db:
        r = db.get(DeptChangeRequest, rid)
        assert (r.status, r.from_answer, r.to_answer) == ("approved", "release", "accept")             # before: both yeses saved, status still "open", nobody could act
    assert c.get("/api/auth/me", headers=H(s)).json()["student"]["branch"] == "ECE"


def test_both_hods_starting_a_move_for_one_student_together_make_one(two, monkeypatch):  # noqa: F811
    s = two["studs"][1]
    slow(monkeypatch, deptchange, "_advance")
    calls = [lambda cl: cl.post("/api/dept-change/hod", json={"student_id": s["user"]["id"], "to_dept": "ECE", "reason": "Moving to ECE as agreed"}, headers=H(two["hod"])),
             lambda cl: cl.post("/api/dept-change/hod", json={"student_id": s["user"]["id"], "reason": "Admitted to ECE by the board", "placement": {"year": 2, "section": "C", "roll_number": "78"}}, headers=H(two["ece_hod"]))]
    assert at_once(2, lambda cl, i: calls[i](cl)) == [201, 409]
    assert count(DeptChangeRequest, DeptChangeRequest.student_id == s["user"]["id"]) == 1


def test_a_student_who_asked_before_the_change_can_still_withdraw_it(two):  # noqa: F811
    c, s = two["c"], two["studs"][2]
    rid = _old_student_request(s)
    assert c.post(f"/api/dept-change/{rid}/cancel", headers=H(s)).json()["status"] == "cancelled"
