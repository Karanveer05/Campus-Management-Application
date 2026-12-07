from datetime import date, timedelta

import pytest

from .conftest import auth, register_student, register_teacher

TODAY = date.today()


def d(n):  # ISO date n days from today
    return (TODAY + timedelta(days=n)).isoformat()


@pytest.fixture()
def world(client):
    t1, t2 = register_teacher(client, 1), register_teacher(client, 2)
    s = {n: register_student(client, n, section="A" if n < 3 else "B", subsection=f"A{n}") for n in (1, 2, 3)}
    return client, t1, t2, s


def exam_body(**over):
    b = {"name": "Unit Test 1", "subject": "ML", "exam_date": d(5), "start": "10:00", "end": "11:00", "room": "B-204",
         "max_marks": 50, "min_marks": 20, "audience": {"section": "A"}}
    b.update(over)
    return b


# ------------------------------------------------------------------- exams
def test_exam_visibility_and_results_privacy(world):
    c, t1, t2, s = world
    r = c.post("/api/exams", json=exam_body(), headers=auth(t1))
    assert r.status_code == 201 and r.json()["recipients"] == 2
    eid = r.json()["id"]
    assert len(c.get("/api/exams/mine", headers=auth(s[1])).json()) == 1
    assert c.get("/api/exams/mine", headers=auth(s[3])).json() == []                      # other section: nothing
    sheet = c.get(f"/api/exams/{eid}/sheet", headers=auth(t1)).json()
    assert len(sheet["rows"]) == 2
    assert c.get(f"/api/exams/{eid}/sheet", headers=auth(t2)).status_code == 404         # another teacher
    ids = {n: s[n]["user"]["id"] for n in s}
    rows = [{"student_id": ids[1], "marks": 45}, {"student_id": ids[2], "marks": 12}]
    assert c.put(f"/api/exams/{eid}/results", json={"rows": rows}, headers=auth(t2)).status_code == 404
    assert c.put(f"/api/exams/{eid}/results", json={"rows": [{"student_id": ids[1], "marks": 51}]}, headers=auth(t1)).status_code == 422   # > max
    assert c.put(f"/api/exams/{eid}/results", json={"rows": [{"student_id": ids[3], "marks": 10}]}, headers=auth(t1)).status_code == 422   # not in exam
    assert c.put(f"/api/exams/{eid}/results", json={"rows": rows}, headers=auth(t1)).json() == {"saved": 2, "notified": 2}
    a = c.get("/api/exams/mine", headers=auth(s[1])).json()[0]["result"]
    b = c.get("/api/exams/mine", headers=auth(s[2])).json()[0]["result"]
    assert (a["marks"], a["passed"], a["percent"]) == (45, True, 90.0) and (b["marks"], b["passed"]) == (12, False)
    assert c.put(f"/api/exams/{eid}/results", json={"rows": [{"student_id": ids[1], "absent": True}]}, headers=auth(t1)).status_code == 200
    assert c.get("/api/exams/mine", headers=auth(s[1])).json()[0]["result"]["absent"] is True
    assert c.delete(f"/api/exams/{eid}", headers=auth(t2)).status_code == 404
    assert c.delete(f"/api/exams/{eid}", headers=auth(t1)).status_code == 204


def test_exam_validation(world):
    c, t1, _, s = world
    assert c.post("/api/exams", json=exam_body(exam_date="05/06/2026"), headers=auth(t1)).status_code == 422
    assert c.post("/api/exams", json=exam_body(end="09:00"), headers=auth(t1)).status_code == 422
    assert c.post("/api/exams", json=exam_body(min_marks=60), headers=auth(t1)).status_code == 422
    assert c.post("/api/exams", json=exam_body(audience={"section": "Q"}), headers=auth(t1)).status_code == 422
    assert c.post("/api/exams", json=exam_body(), headers=auth(s[1])).status_code == 403


# ------------------------------------------------------------------ events
def test_events(world):
    c, t1, t2, s = world
    ev = {"title": "Tech Fest", "kind": "event", "start_date": d(3), "end_date": d(4), "location": "Auditorium", "audience": {"section": "B"}}
    r = c.post("/api/events", json=ev, headers=auth(t1))
    assert r.status_code == 201 and r.json()["recipients"] == 1
    assert [e["title"] for e in c.get("/api/events/mine", headers=auth(s[3])).json()] == ["Tech Fest"]
    assert c.get("/api/events/mine", headers=auth(s[1])).json() == []
    assert c.post("/api/events", json={**ev, "end_date": d(1)}, headers=auth(t1)).status_code == 422
    assert c.post("/api/events", json={**ev, "kind": "party"}, headers=auth(t1)).status_code == 422
    own = c.post("/api/events", json={"title": "Staff meeting", "kind": "meeting", "start_date": d(1)}, headers=auth(t1)).json()   # no audience: teacher-only
    assert own["recipients"] == 0
    assert c.delete(f"/api/events/{r.json()['id']}", headers=auth(t2)).status_code == 404
    assert len(c.get("/api/events/sent", headers=auth(t1)).json()) == 2


# ------------------------------------------------------------------ leaves
def test_leave_flow_needs_mentor_and_only_mentor_decides(world):
    c, t1, t2, s = world
    body = {"kind": "Medical", "from_date": d(1), "to_date": d(2), "reason": "Fever"}
    assert c.post("/api/leaves", json=body, headers=auth(s[1])).status_code == 409           # no mentor yet
    c.post("/api/mentor/groups", json={"label": "A", "audience": {"section": "A"}}, headers=auth(t1))
    r = c.post("/api/leaves", json=body, headers=auth(s[1]))
    assert r.status_code == 201 and r.json()["status"] == "pending"
    lid = r.json()["id"]
    assert c.post("/api/leaves", json={**body, "from_date": d(2), "to_date": d(3)}, headers=auth(s[1])).status_code == 409   # overlap
    assert c.post("/api/leaves", json={**body, "kind": "Holiday"}, headers=auth(s[2])).status_code == 422
    assert c.post("/api/leaves", json={**body, "to_date": d(-3)}, headers=auth(s[2])).status_code == 422
    assert len(c.get("/api/leaves/inbox", headers=auth(t1)).json()) == 1
    assert c.get("/api/leaves/inbox", headers=auth(t2)).json() == []
    assert c.post(f"/api/leaves/{lid}/decide", json={"approve": True}, headers=auth(t2)).status_code == 404
    assert c.post(f"/api/leaves/{lid}/decide", json={"approve": True}, headers=auth(s[1])).status_code == 403
    done = c.post(f"/api/leaves/{lid}/decide", json={"approve": False, "note": "Exam week"}, headers=auth(t1)).json()
    assert done["status"] == "declined" and done["decision_note"] == "Exam week"
    assert c.post(f"/api/leaves/{lid}/decide", json={"approve": True}, headers=auth(t1)).status_code == 409   # already decided
    assert "declined" in c.get("/api/notifications", headers=auth(s[1])).json()["items"][0]["title"]
    assert c.get("/api/leaves/mine", headers=auth(s[2])).json() == []                         # nobody else's leaves
    # a declined request frees the dates; a pending one can be cancelled by its owner only
    r2 = c.post("/api/leaves", json=body, headers=auth(s[1])).json()
    assert c.delete(f"/api/leaves/{r2['id']}", headers=auth(s[2])).status_code == 404
    assert c.delete(f"/api/leaves/{r2['id']}", headers=auth(s[1])).status_code == 204


# ------------------------------------------------------------ lesson plans
def test_lesson_plans(world):
    c, t1, t2, s = world
    p = c.post("/api/lessonplans", json={"subject": "ML", "title": "Regression", "class_label": "CSE 3 A", "progress": 40, "audience": {"section": "A"}}, headers=auth(t1)).json()
    c.post("/api/lessonplans", json={"subject": "ML", "title": "Trees", "progress": 80, "audience": {"section": "A"}}, headers=auth(t1))
    mine = c.get("/api/lessonplans/mine", headers=auth(s[1])).json()
    assert mine["subjects"] == [{"subject": "ML", "progress": 60, "topics": 2}]
    assert c.get("/api/lessonplans/mine", headers=auth(s[3])).json() == {"plans": [], "subjects": []}
    assert c.put(f"/api/lessonplans/{p['id']}", json={"progress": 100}, headers=auth(t2)).status_code == 404
    assert c.put(f"/api/lessonplans/{p['id']}", json={"progress": 101}, headers=auth(t1)).status_code == 422
    assert c.put(f"/api/lessonplans/{p['id']}", json={"progress": 100}, headers=auth(t1)).json()["progress"] == 100
    assert c.get("/api/lessonplans/mine", headers=auth(s[1])).json()["subjects"][0]["progress"] == 90
    assert c.delete(f"/api/lessonplans/{p['id']}", headers=auth(t1)).status_code == 204


# ------------------------------------------------------------------- todos
def test_todos_are_private(world):
    c, t1, _, s = world
    t = c.post("/api/todos", json={"title": "Revise ML", "due_date": d(1), "due_time": "18:30"}, headers=auth(s[1])).json()
    assert c.post("/api/todos", json={"due_date": d(1)}, headers=auth(s[1])).status_code == 422
    assert c.post("/api/todos", json={"title": "x", "status": "later"}, headers=auth(s[1])).status_code == 422
    assert c.get("/api/todos", headers=auth(s[2])).json() == []
    assert c.put(f"/api/todos/{t['id']}", json={"status": "done"}, headers=auth(s[2])).status_code == 404
    assert c.put(f"/api/todos/{t['id']}", json={"status": "done"}, headers=auth(s[1])).json()["status"] == "done"
    assert c.put(f"/api/todos/{t['id']}", json={"user_id": 9}, headers=auth(s[1])).status_code == 422
    assert c.delete(f"/api/todos/{t['id']}", headers=auth(t1)).status_code == 404
    assert c.delete(f"/api/todos/{t['id']}", headers=auth(s[1])).status_code == 204


# ------------------------------------------------------------------ people
def test_people_lists_are_teacher_only(world):
    c, t1, _, s = world
    assert c.get("/api/people/students", headers=auth(s[1])).status_code == 403
    r = c.get("/api/people/students?limit=2", headers=auth(t1)).json()
    assert r["total"] == 3 and len(r["items"]) == 2
    assert c.get("/api/people/students?section=b", headers=auth(t1)).json()["total"] == 1
    assert c.get("/api/people/students?q=student 2", headers=auth(t1)).json()["items"][0]["name"] == "Student 2"
    assert c.get("/api/people/students?q=%25", headers=auth(t1)).json()["total"] == 3          # wildcard stripped, not a match-all injection of LIKE
    assert [x["students"] for x in c.get("/api/people/classes", headers=auth(t1)).json()] == [2, 1]


# --------------------------------------------------------------- dashboards
def test_dashboards_reflect_attendance_statuses_and_scope(world):
    c, t1, t2, s = world
    ids = {n: s[n]["user"]["id"] for n in s}
    body = {"subject": "DBMS", "on_date": TODAY.isoformat(), "audience": {"section": "A"},
            "present_student_ids": [ids[1]], "late_student_ids": [ids[2]]}
    assert c.post("/api/attendance/mark", json=body, headers=auth(t1)).json() == {"students": 2, "present": 1, "late": 1, "halfday": 0, "absent": 0}
    both = {**body, "on_date": d(-1), "present_student_ids": [ids[1]], "halfday_student_ids": [ids[1]]}
    assert c.post("/api/attendance/mark", json=both, headers=auth(t1)).status_code == 422       # one status per student
    a = c.get("/api/dashboard/student", headers=auth(s[2])).json()["attendance"]
    assert (a["present"], a["late"], a["absent"], a["working_days"]) == (0, 1, 0, 1)
    assert c.get("/api/dashboard/student", headers=auth(s[3])).json()["attendance"]["working_days"] == 0
    assert c.get("/api/dashboard/student", headers=auth(t1)).status_code == 403
    assert c.get("/api/dashboard/teacher", headers=auth(s[1])).status_code == 403
    td = c.get("/api/dashboard/teacher", headers=auth(t1)).json()
    assert td["attendance"]["present"] == 1 and td["attendance"]["late"] == 1
    assert c.get("/api/dashboard/teacher", headers=auth(t2)).json()["attendance"]["working_days"] == 0   # another teacher's marks are not mine
    # exam analytics feed the teacher dashboard
    eid = c.post("/api/exams", json=exam_body(), headers=auth(t1)).json()["id"]
    c.put(f"/api/exams/{eid}/results", json={"rows": [{"student_id": ids[1], "marks": 40}, {"student_id": ids[2], "marks": 25}]}, headers=auth(t1))
    td = c.get("/api/dashboard/teacher", headers=auth(t1)).json()
    assert td["best_performers"][0]["percent"] == 65 and td["student_progress"][0]["percent"] == 80
    assert td["marks_table"]["rows"][0]["marks"] == 40
    sd = c.get("/api/dashboard/student", headers=auth(s[1])).json()
    assert sd["result_latest"]["subjects"][0]["marks"] == 40 and sd["exams_upcoming"][0]["name"] == "Unit Test 1"
