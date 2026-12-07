import io
import json
from datetime import datetime, timedelta, timezone

import pytest

from .conftest import auth, register_student, register_teacher

PDF = b"%PDF-1.4 test"


def future(hours=48):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


@pytest.fixture()
def world(client):
    t1, t2 = register_teacher(client, 1), register_teacher(client, 2)
    s = {n: register_student(client, n, section="A" if n < 3 else "B", subsection=f"A{n}") for n in (1, 2, 3)}
    return client, t1, t2, s


def publish(c, t, aud, **over):
    data = {"title": "Lab 1", "subject": "ML", "description": "Do it", "due_at": future(), "audience": json.dumps(aud)}
    data.update(over)
    files = {"file": ("q.pdf", io.BytesIO(PDF), "application/pdf")}
    return c.post("/api/assignments", data=data, files=files, headers=auth(t))


# ---------------------------------------------------------------- assignments
def test_only_targeted_students_see_assignment(world):
    c, t1, t2, s = world
    r = publish(c, t1, {"section": "A"})
    assert r.status_code == 201 and r.json()["recipients"] == 2
    assert len(c.get("/api/assignments/mine", headers=auth(s[1])).json()) == 1
    assert len(c.get("/api/assignments/mine", headers=auth(s[2])).json()) == 1
    assert c.get("/api/assignments/mine", headers=auth(s[3])).json() == []
    aid = r.json()["id"]
    # non-recipient cannot download the attachment or submit
    assert c.get(f"/api/assignments/{aid}/file", headers=auth(s[3])).status_code == 404
    assert c.post(f"/api/assignments/{aid}/submit", data={"text": "x"}, headers=auth(s[3])).status_code == 404
    assert c.get(f"/api/assignments/{aid}/file", headers=auth(s[1])).status_code == 200


def test_assignment_validation(world):
    c, t1, _, s = world
    assert publish(c, t1, {"section": "Z"}).status_code == 422  # matches nobody
    assert publish(c, t1, {}).status_code == 422                # empty filter
    assert publish(c, t1, {"section": "A"}, due_at=future(-5)).status_code == 422  # past due
    bad = c.post("/api/assignments", data={"title": "x", "subject": "y", "due_at": future(), "audience": '{"section":"A"}'},
                 files={"file": ("a.exe", io.BytesIO(b"MZ"), "application/octet-stream")}, headers=auth(t1))
    assert bad.status_code == 415
    assert c.post("/api/assignments", data={"title": "x", "subject": "y", "due_at": future(), "audience": '{"section":"A"}'},
                  headers=auth(s[1])).status_code == 403


def test_submission_grading_and_isolation(world):
    c, t1, t2, s = world
    aid = publish(c, t1, {"section": "A"}, max_marks="10").json()["id"]
    assert c.post(f"/api/assignments/{aid}/submit", data={"text": ""}, headers=auth(s[1])).status_code == 422
    r = c.post(f"/api/assignments/{aid}/submit", data={"text": "my answer"}, headers=auth(s[1]))
    assert r.status_code == 200 and r.json()["status"] == "submitted"
    # teacher sees it; another teacher cannot
    subs = c.get(f"/api/assignments/{aid}/submissions", headers=auth(t1)).json()["items"]
    assert sorted(i["status"] for i in subs) == ["pending", "submitted"]
    assert c.get(f"/api/assignments/{aid}/submissions", headers=auth(t2)).status_code == 404
    sid = next(i["submission"]["id"] for i in subs if i["submission"])
    assert c.put(f"/api/assignments/submissions/{sid}/grade", json={"marks": 11}, headers=auth(t1)).status_code == 422
    assert c.put(f"/api/assignments/submissions/{sid}/grade", json={"marks": 9}, headers=auth(t2)).status_code == 404
    assert c.put(f"/api/assignments/submissions/{sid}/grade", json={"marks": 9, "feedback": "good"}, headers=auth(t1)).status_code == 200
    mine = c.get("/api/assignments/mine", headers=auth(s[1])).json()[0]
    assert mine["status"] == "reviewed" and mine["submission"]["marks"] == 9
    # student 2 cannot read student 1's submission file
    c.post(f"/api/assignments/{aid}/submit", data={"text": "a"}, files={"file": ("a.pdf", io.BytesIO(PDF), "application/pdf")}, headers=auth(s[1]))
    sid = c.get(f"/api/assignments/{aid}/submissions", headers=auth(t1)).json()["items"][0]["submission"]["id"]
    assert c.get(f"/api/assignments/submissions/{sid}/file", headers=auth(s[2])).status_code == 404


def test_no_resubmit_when_disabled(world):
    c, t1, _, s = world
    aid = publish(c, t1, {"section": "A"}, allow_resubmit="false").json()["id"]
    assert c.post(f"/api/assignments/{aid}/submit", data={"text": "1"}, headers=auth(s[1])).status_code == 200
    assert c.post(f"/api/assignments/{aid}/submit", data={"text": "2"}, headers=auth(s[1])).status_code == 409


# ----------------------------------------------------------------- attendance
def csv_file(text):
    return {"file": ("att.csv", io.BytesIO(text.encode()), "text/csv")}


def test_import_preview_detects_columns_and_commits(world):
    c, t1, _, s = world
    sheet = "Attendance Report\n\nStudent Name,URN,Classes Attended,Total Classes\nStudent 1,U1,22,25\nStudent 2,U2,10,25\nGhost,U99,1,2\nStudent 3,U3,30,25\n"
    r = c.post("/api/attendance/import/preview", files=csv_file(sheet), headers=auth(t1))
    assert r.status_code == 200, r.text
    j = r.json()
    assert set(j["mapping"]) >= {"name", "urn", "attended", "total"}
    rows = {x["urn"]: x for x in j["rows"]}
    assert rows["U1"]["ok"] and rows["U1"]["student"]["name"] == "Student 1"
    assert not rows["U99"]["ok"] and "not found" in rows["U99"]["issues"][0]
    assert not rows["U3"]["ok"] and "cannot exceed" in rows["U3"]["issues"][0]
    good = [{"student_id": x["student"]["id"], "attended": x["attended"], "total": x["total"]} for x in j["rows"] if x["ok"]]
    assert c.post("/api/attendance/import/commit", json={"subject": "ML", "rows": good}, headers=auth(t1)).json()["saved"] == 2
    me = c.get("/api/attendance/me", headers=auth(s[1])).json()
    assert me["subjects"][0]["percent"] == 88.0 and me["overall"]["total"] == 25
    assert c.get("/api/attendance/me", headers=auth(s[3])).json()["subjects"] == []  # nothing leaks to others
    low = c.get("/api/attendance/low", headers=auth(t1)).json()
    assert [x["name"] for x in low] == ["Student 2"]


def test_percent_only_and_manual_mapping(world):
    c, t1, _, _ = world
    r = c.post("/api/attendance/import/preview", files=csv_file("Roll,Total,Percentage\n1,20,75\n"), headers=auth(t1))
    row = r.json()["rows"][0]
    assert row["attended"] == 15 and row["ok"]
    r = c.post("/api/attendance/import/preview", files=csv_file("A,B,C,D\nU1,Student 1,5,10\n"),
               data={"mapping": json.dumps({"urn": 0, "attended": 2, "total": 3})}, headers=auth(t1))
    assert r.status_code == 200 and r.json()["rows"][0]["ok"]
    assert c.post("/api/attendance/import/preview", files=csv_file("foo,bar\n1,2\n"), headers=auth(t1)).status_code == 422
    pdf = {"file": ("a.pdf", io.BytesIO(PDF), "application/pdf")}
    assert c.post("/api/attendance/import/preview", files=pdf, headers=auth(t1)).status_code == 415


def test_commit_rejects_bad_data_and_students(world):
    c, t1, _, s = world
    sid = s[1]["user"]["id"]
    assert c.post("/api/attendance/import/commit", json={"subject": "ML", "rows": [{"student_id": sid, "attended": 9, "total": 3}]}, headers=auth(t1)).status_code == 422
    assert c.post("/api/attendance/import/commit", json={"subject": "ML", "rows": [{"student_id": 9999, "attended": 1, "total": 3}]}, headers=auth(t1)).status_code == 422
    assert c.post("/api/attendance/import/commit", json={"subject": "ML", "rows": [{"student_id": sid, "attended": 1, "total": 3}]}, headers=auth(s[1])).status_code == 403


def test_mark_class_and_calculator(world):
    c, t1, _, s = world
    ids = {n: s[n]["user"]["id"] for n in s}
    body = {"subject": "DBMS", "on_date": datetime.now().date().isoformat(), "audience": {"section": "A"}, "present_student_ids": [ids[1]]}
    assert c.post("/api/attendance/mark", json=body, headers=auth(t1)).json() == {"students": 2, "present": 1, "late": 0, "halfday": 0, "absent": 1}
    assert c.post("/api/attendance/mark", json=body, headers=auth(t1)).status_code == 409  # no double marking
    body2 = {**body, "on_date": "2999-01-01"}
    assert c.post("/api/attendance/mark", json=body2, headers=auth(t1)).status_code == 422
    body3 = {**body, "on_date": "2020-01-01", "present_student_ids": [ids[3]]}
    assert c.post("/api/attendance/mark", json=body3, headers=auth(t1)).status_code == 422  # outside audience
    me1 = c.get("/api/attendance/me", headers=auth(s[1])).json()
    me2 = c.get("/api/attendance/me", headers=auth(s[2])).json()
    assert me1["subjects"][0]["percent"] == 100.0 and me1["subjects"][0]["can_skip"] == 0 or me1["subjects"][0]["can_skip"] >= 0
    assert me2["subjects"][0]["percent"] == 0.0 and me2["subjects"][0]["must_attend"] == 3  # 0/1 -> need 3 straight to reach 3/4
    assert len(me1["history"]) == 1 and me1["history"][0]["present"] is True


# -------------------------------------------------- timetable + announcements
def test_timetable_validation_and_next_class(world):
    c, t1, t2, s = world
    e = {"day": 0, "start": "09:00", "end": "10:00", "subject": "ML", "room": "B-204", "class_label": "CSE 3 A"}
    assert c.post("/api/timetable", json=e, headers=auth(t1)).status_code == 201
    assert c.post("/api/timetable", json={**e, "start": "09:30", "end": "10:30"}, headers=auth(t1)).status_code == 409  # overlap
    assert c.post("/api/timetable", json={**e, "start": "11:00", "end": "10:00"}, headers=auth(t1)).status_code == 422
    assert c.post("/api/timetable", json={**e, "start": "9am"}, headers=auth(t1)).status_code == 422
    assert c.post("/api/timetable", json={**e, "start": "14:00", "end": "15:00", "subject": "DBMS"}, headers=auth(t1)).status_code == 201
    now = c.get("/api/timetable/now?day=0&time=09:30", headers=auth(t1)).json()
    assert now["current"]["subject"] == "ML" and now["next"]["subject"] == "DBMS"
    wrap = c.get("/api/timetable/now?day=0&time=16:00", headers=auth(t1)).json()  # rolls to next week's Monday
    assert wrap["current"] is None and wrap["next"]["subject"] == "ML" and wrap["next"]["day_offset"] == 7
    # isolation
    assert c.get("/api/timetable", headers=auth(t2)).json() == []
    tid = c.get("/api/timetable", headers=auth(t1)).json()[0]["id"]
    assert c.delete(f"/api/timetable/{tid}", headers=auth(t2)).status_code == 404
    assert c.put(f"/api/timetable/{tid}", json=e, headers=auth(s[1])).status_code == 404


def test_announcements_and_notifications(world):
    c, t1, _, s = world
    r = c.post("/api/announcements", json={"title": "Class shifted", "body": "Room 5", "audience": {"section": "B"}}, headers=auth(t1))
    assert r.status_code == 201 and r.json()["recipients"] == 1
    assert len(c.get("/api/announcements/mine", headers=auth(s[3])).json()) == 1
    assert c.get("/api/announcements/mine", headers=auth(s[1])).json() == []
    n = c.get("/api/notifications", headers=auth(s[3])).json()
    assert n["unread"] == 1 and n["items"][0]["kind"] == "announcement"
    assert c.get("/api/notifications", headers=auth(s[1])).json()["unread"] == 0
    c.post(f"/api/notifications/{n['items'][0]['id']}/read", headers=auth(s[1]))  # someone else's -> 404, no effect
    assert c.get("/api/notifications", headers=auth(s[3])).json()["unread"] == 1
    c.post("/api/notifications/read-all", headers=auth(s[3]))
    assert c.get("/api/notifications", headers=auth(s[3])).json()["unread"] == 0
    assert c.post("/api/announcements", json={"title": "x", "body": "y", "audience": {"section": "A"}}, headers=auth(s[1])).status_code == 403
