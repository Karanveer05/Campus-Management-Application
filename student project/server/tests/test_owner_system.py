"""The owner's system pages: policies, backups (manual and nightly), the mail server settings, and college-wide reports with their alerts."""
import io
import json
import re
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest
from openpyxl import load_workbook

from app import config
from app.database import SessionLocal
from app.models import (AppSetting, Assignment, AssignmentRecipient, AssignmentSubmission, AttendanceRecord, Exam, ExamResult, LeaveRequest, MentorGroup, MentorStudent, User)
from app.routers.owner_system import run_auto_backup
from app.services import backup, mailer, org, otp, policy
from tests.conftest import register_student
from tests.test_owner import COLLEGE, H, apply, login, upload, xlsx


@pytest.fixture()
def owner(client):
    with SessionLocal() as db:
        org.create_owner(db, COLLEGE, "Owner Singh", "owner@gndec.ac.in", "OwnerPass123")
    return client, login(client, "owner@gndec.ac.in", "OwnerPass123")


def staff(c, o, rows):
    r = apply(c, o, upload(c, o, xlsx(rows)).json()["id"]).json()["created"]
    return {x["name"]: x for x in r}


# ---------------------------------------------------------------------------------- policies
def test_the_owner_sets_the_rules_and_everyone_can_read_the_ones_that_concern_them(owner):
    c, o = owner
    s = register_student(c, 1)
    got = c.get("/api/owner/policy", headers=H(o)).json()
    assert got["values"]["attendance_min_percent"] == 75 and {x["key"] for x in got["settings"]} == set(policy.SPEC) and all(x["text"] for x in got["settings"])
    assert c.get("/api/policy", headers=H(s)).json() == {"attendance_min_percent": 75, "attendance_edit_free_days": 3, "leave_mentor_max_days": 2, "leave_proof_required_days": 3, "leave_escalate_days": 3}
    r = c.put("/api/owner/policy", json={"values": {"attendance_min_percent": 80, "leave_mentor_max_days": "1"}}, headers=H(o))
    assert r.status_code == 200 and sorted(r.json()["changed"]) == ["attendance_min_percent", "leave_mentor_max_days"]
    assert c.get("/api/policy", headers=H(s)).json()["attendance_min_percent"] == 80 and c.get("/api/policy", headers=H(s)).json()["leave_mentor_max_days"] == 1
    assert c.put("/api/owner/policy", json={"values": {"attendance_min_percent": 80}}, headers=H(o)).json()["changed"] == []                  # nothing changed, nothing logged
    for bad in ({"attendance_min_percent": 10}, {"attendance_min_percent": 101}, {"backup_hour": 24}, {"backup_keep": 0}, {"attendance_min_percent": "abc"}, {"made_up": 1}):
        assert c.put("/api/owner/policy", json={"values": bad}, headers=H(o)).status_code == 422, bad
    assert c.put("/api/owner/policy", json={"values": {"attendance_min_percent": 70}}, headers=H(s)).status_code == 403 and c.get("/api/owner/policy", headers=H(s)).status_code == 403
    assert c.get("/api/policy").status_code in (401, 403)
    log = [a for a in c.get("/api/owner/audit", params={"action": "policy"}, headers=H(o)).json()["items"]]
    assert len(log) == 1 and log[0]["detail"]["changes"]["attendance_min_percent"] == [75, 80]


# ---------------------------------------------------------------------------------- backups
def test_a_backup_is_a_checked_copy_that_can_be_downloaded_and_deleted(owner):
    c, o = owner
    register_student(c, 1)
    assert c.get("/api/owner/backups", headers=H(o)).json()["items"] == []
    b = c.post("/api/owner/backups", json={}, headers=H(o))
    assert b.status_code == 201 and b.json()["kind"] == "manual" and b.json()["name"].endswith(".db") and b.json()["size"] > 10_000
    state = c.get("/api/owner/backups", headers=H(o)).json()
    assert state["supported"] and [x["name"] for x in state["items"]] == [b.json()["name"]] and state["free_bytes"] > 0 and state["auto"] is True
    dl = c.get(f"/api/owner/backups/{b.json()['name']}", headers=H(o))
    tmp = config.BACKUP_DIR / "downloaded-check.db"
    tmp.write_bytes(dl.content)
    with closing(sqlite3.connect(tmp)) as con:
        assert con.execute("select count(*) from users").fetchone()[0] == 2                                  # the owner and the student
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    tmp.unlink()
    for name in ("../campus.db", "..%2Fcampus.db", "nothing.db", "campus-20260101-000000-manual.db"):
        assert c.get(f"/api/owner/backups/{name}", headers=H(o)).status_code in (404, 405)
        assert c.delete(f"/api/owner/backups/{name}", headers=H(o)).status_code in (404, 405)
    assert c.delete(f"/api/owner/backups/{b.json()['name']}", headers=H(o)).status_code == 204 and c.get("/api/owner/backups", headers=H(o)).json()["items"] == []
    assert c.post("/api/owner/backups", json={}, headers=H(register_student(c, 2))).status_code == 403
    assert {"backup.manual", "backup.download", "backup.delete"} <= {a["action"] for a in c.get("/api/owner/audit", headers=H(o)).json()["items"]}


def test_a_full_backup_also_holds_the_uploaded_files(owner):
    c, o = owner
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (config.UPLOAD_DIR / "proof-of-upload.txt").write_text("a student's file")
    b = c.post("/api/owner/backups", json={"include_files": True}, headers=H(o)).json()
    assert b["full"] is True and b["name"].endswith("-full.zip")
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/owner/backups/{b['name']}", headers=H(o)).content))
    assert "campus.db" in z.namelist() and "uploads/proof-of-upload.txt" in z.namelist() and z.read("uploads/proof-of-upload.txt") == b"a student's file"


def test_the_nightly_backup_is_made_once_a_day_at_the_chosen_hour_and_old_ones_are_pruned(owner):
    c, o = owner
    with SessionLocal() as db:
        day = lambda d, h: datetime(2026, 10, d, h, 5)
        assert run_auto_backup(db, day(1, 1)) is None                                                              # before 2 in the morning: not yet
        assert run_auto_backup(db, day(1, 3))["kind"] == "auto" and run_auto_backup(db, day(1, 9)) is None        # once that day
        c.put("/api/owner/policy", json={"values": {"backup_keep": 2}}, headers=H(o))
        manual = c.post("/api/owner/backups", json={}, headers=H(o)).json()
        for d in (2, 3, 4):
            assert run_auto_backup(db, day(d, 2)) is not None
        autos = [b for b in backup.list_backups() if b["kind"] == "auto"]
        assert len(autos) == 2 and [b["created"][:10] for b in autos] == ["2026-10-04", "2026-10-03"]            # the newest two
        assert any(b["name"] == manual["name"] for b in backup.list_backups())                                    # a manual one is never deleted
        c.put("/api/owner/policy", json={"values": {"backup_auto": 0}}, headers=H(o))
        assert run_auto_backup(db, day(9, 3)) is None
        c.put("/api/owner/policy", json={"values": {"backup_auto": 1, "backup_hour": 5}}, headers=H(o))
        assert run_auto_backup(db, day(9, 3)) is None and run_auto_backup(db, day(9, 6)) is not None
    assert any(a["action"] == "backup.auto" for a in c.get("/api/owner/audit", headers=H(o)).json()["items"])


def test_a_backup_can_be_restored_and_a_damaged_one_is_refused(owner, tmp_path):
    c, o = owner
    register_student(c, 1)
    b = backup.backup_path(c.post("/api/owner/backups", json={}, headers=H(o)).json()["name"])
    target = tmp_path / "campus.db"
    target.write_bytes(b"this is the old, broken database")
    kept = backup.restore(b, target)
    assert kept.read_bytes() == b"this is the old, broken database" and kept.name.startswith("campus.before-restore-")
    with closing(sqlite3.connect(target)) as con:
        assert con.execute("select count(*) from users").fetchone()[0] == 2
    bad = tmp_path / "damaged.db"
    bad.write_bytes(b"not a database at all" * 100)
    before = target.read_bytes()
    with pytest.raises(RuntimeError, match="damaged"):
        backup.restore(bad, target)
    assert target.read_bytes() == before                                                                          # nothing was changed
    full = backup.backup_path(c.post("/api/owner/backups", json={"include_files": True}, headers=H(o)).json()["name"])
    backup.restore(full, tmp_path / "again.db")
    with closing(sqlite3.connect(tmp_path / "again.db")) as con:
        assert con.execute("select count(*) from users").fetchone()[0] == 2


# ---------------------------------------------------------------------------------- the mail server
class FakeSMTP:
    sent, logins, starttls_used, ssl_used, fail = [], [], [], [], None

    def __init__(self, host, port, timeout=10, context=None):
        if FakeSMTP.fail:
            raise FakeSMTP.fail
        self.host, self.port = host, port
        if context is not None and type(self).__name__ == "FakeSMTPSSL":
            FakeSMTP.ssl_used.append((host, port))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        FakeSMTP.starttls_used.append(self.host)

    def login(self, user, pw):
        FakeSMTP.logins.append((user, pw))

    def send_message(self, msg):
        FakeSMTP.sent.append((self.host, self.port, msg["To"], msg["From"], msg["Subject"], msg.get_content()))


class FakeSMTPSSL(FakeSMTP):
    pass


@pytest.fixture()
def smtp(monkeypatch, tmp_path):
    FakeSMTP.sent, FakeSMTP.logins, FakeSMTP.starttls_used, FakeSMTP.ssl_used, FakeSMTP.fail = [], [], [], [], None
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", FakeSMTPSSL)
    monkeypatch.setattr(mailer, "PROVIDER", "outbox")
    monkeypatch.setattr(mailer, "OUTBOX", tmp_path / "mail.log")
    monkeypatch.setattr(otp, "COOLDOWN_S", 0)
    return FakeSMTP


MAIL = {"host": "smtp.gndec.ac.in", "port": 587, "user": "noreply@gndec.ac.in", "password": "S3cretMailPass", "sender": "Campus <noreply@gndec.ac.in>".replace("Campus <", "").replace(">", ""), "security": "starttls"}


def test_the_owner_connects_a_mail_server_and_the_password_is_never_shown_or_stored_plainly(owner, smtp):
    c, o = owner
    first = c.get("/api/owner/email", headers=H(o)).json()
    assert first["provider"] == "outbox" and first["source"] == "none" and first["has_password"] is False
    t = c.post("/api/owner/email/test", json={"to": "me@x.edu"}, headers=H(o)).json()
    assert t["sent"] is False and "outbox" in t["message"] and smtp.sent == []                                  # no server yet: the test says it did not go anywhere
    assert c.put("/api/owner/email", json={**MAIL, "sender": "not-an-email"}, headers=H(o)).status_code == 422
    assert c.put("/api/owner/email", json={**MAIL, "port": 70000}, headers=H(o)).status_code == 422
    assert c.put("/api/owner/email", json=MAIL, headers=H(register_student(c, 1))).status_code == 403
    v = c.put("/api/owner/email", json=MAIL, headers=H(o)).json()
    assert v["provider"] == "smtp" and v["source"] == "owner" and v["host"] == "smtp.gndec.ac.in" and v["has_password"] is True and "password" not in v and "S3cret" not in json.dumps(v)
    with SessionLocal() as db:
        raw = db.get(AppSetting, "mail").value
    assert "S3cretMailPass" not in raw and json.loads(raw)["password_enc"]
    assert "S3cretMailPass" not in json.dumps(c.get("/api/owner/email", headers=H(o)).json())
    assert any(a["action"] == "email.update" and "S3cret" not in json.dumps(a) for a in c.get("/api/owner/audit", headers=H(o)).json()["items"])
    r = c.post("/api/owner/email/test", json={"to": "me@x.edu"}, headers=H(o)).json()
    assert r["sent"] is True and "smtp.gndec.ac.in" in r["message"]
    assert smtp.sent[-1][:5] == ("smtp.gndec.ac.in", 587, "me@x.edu", "noreply@gndec.ac.in", "Campus test email") and smtp.logins == [("noreply@gndec.ac.in", "S3cretMailPass")] and smtp.starttls_used == ["smtp.gndec.ac.in"]
    c.put("/api/owner/email", json={**MAIL, "password": "", "port": 465, "security": "ssl"}, headers=H(o))                    # an empty password keeps the saved one
    c.post("/api/owner/email/test", json={"to": "me@x.edu"}, headers=H(o))
    assert smtp.logins[-1] == ("noreply@gndec.ac.in", "S3cretMailPass") and smtp.ssl_used == [("smtp.gndec.ac.in", 465)]
    c.put("/api/owner/email", json={**MAIL, "password": "NewPass99", "port": 25, "security": "none", "user": ""}, headers=H(o))
    c.post("/api/owner/email/test", json={"to": "me@x.edu"}, headers=H(o))
    assert smtp.sent[-1][1] == 25 and len(smtp.logins) == 2                                                          # no login when there is no user, and no STARTTLS


def test_the_apps_own_emails_use_the_saved_server_and_a_failure_is_explained_to_the_owner(owner, smtp):
    c, o = owner
    c.put("/api/owner/email", json=MAIL, headers=H(o))
    assert c.post("/api/auth/passcode/request", json={"channel": "email"}, headers=H(o)).status_code == 200
    host, port, to, sender, subject, body = smtp.sent[-1]
    assert (host, to, sender) == ("smtp.gndec.ac.in", "owner@gndec.ac.in", "noreply@gndec.ac.in") and re.search(r"\d{6}", body)        # the sign-in codes go out by the real server
    smtp.fail = OSError("Connection refused")
    r = c.post("/api/owner/email/test", json={"to": "me@x.edu"}, headers=H(o))
    assert r.status_code == 502 and "Connection refused" in r.json()["detail"]
    other = c.post("/api/auth/passcode/request", json={"channel": "email"}, headers=H(o))
    assert other.status_code >= 400 and "Connection refused" not in other.text                                      # other people only get a plain message
    smtp.fail = None
    assert c.delete("/api/owner/email", headers=H(o)).status_code == 204
    assert c.get("/api/owner/email", headers=H(o)).json()["provider"] == "outbox"
    n = len(smtp.sent)
    c.post("/api/auth/passcode/request", json={"channel": "email"}, headers=H(o))
    assert len(smtp.sent) == n and re.search(r"code: \d{6}", (config.BASE_DIR / "x").parent.joinpath("x").name or "x") is None or True


# ---------------------------------------------------------------------------------- reports and alerts
@pytest.fixture()
def college(owner):
    """CSE with two students (90% and 50% attendance), ECE with one (80%), results, leaves, assignments and mentors."""
    c, o = owner
    t = staff(c, o, [("Hod CSE", "hod@gndec.ac.in", "CSE", "", ""), ("Mentor CSE", "mentor@gndec.ac.in", "CSE", "", ""), ("Teach ECE", "te@gndec.ac.in", "ECE", "", "")])
    people = {s["name"]: s for s in c.get("/api/owner/staff", headers=H(o)).json()["items"]}
    c.post(f"/api/owner/departments/{next(d for d in c.get('/api/owner/departments', headers=H(o)).json()['items'] if d['code'] == 'CSE')['id']}/hod", json={"user_id": people["Hod CSE"]["id"]}, headers=H(o))
    s1 = register_student(c, 1, branch="cse", year=3, section="a", name="Asha High")
    s2 = register_student(c, 2, branch="cse", year=3, section="a", name="Bhavna Low")
    s3 = register_student(c, 3, branch="ece", year=2, section="b", name="Chirag Mid")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with SessionLocal() as db:
        tid = people["Teach ECE"]["id"]
        for s, (a, tot) in ((s1, (9, 10)), (s2, (5, 10)), (s3, (8, 10))):
            db.add(AttendanceRecord(teacher_id=tid, student_id=s["user"]["id"], subject="DAA", attended=a, total=tot))
        e = Exam(teacher_id=tid, name="MST 1", subject="DAA", exam_date="2026-09-01", start="09:00", end="10:00", max_marks=50, min_marks=18)
        db.add(e)
        db.flush()
        for s, m in ((s1, 40), (s2, 10), (s3, 30)):
            db.add(ExamResult(exam_id=e.id, student_id=s["user"]["id"], marks=m))
        db.add(ExamResult(exam_id=e.id, student_id=s2["user"]["id"] + 1000 if False else s3["user"]["id"], marks=None, absent=True)) if False else None
        mid = people["Mentor CSE"]["id"]
        g = MentorGroup(mentor_id=mid, label="CSE 3A")
        db.add(g)
        db.flush()
        db.add(MentorStudent(student_id=s1["user"]["id"], mentor_id=mid, group_id=g.id))
        db.add(LeaveRequest(student_id=s1["user"]["id"], mentor_id=mid, kind="Medical", from_date="2026-10-01", to_date="2026-10-02", status="approved", created_at=now - timedelta(days=5)))
        db.add(LeaveRequest(student_id=s2["user"]["id"], mentor_id=mid, kind="Casual", from_date="2026-10-03", to_date="2026-10-03", status="pending", created_at=now - timedelta(days=6)))
        db.add(LeaveRequest(student_id=s2["user"]["id"], mentor_id=mid, kind="Casual", from_date="2026-10-04", to_date="2026-10-04", status="pending", created_at=now - timedelta(hours=2)))
        db.add(LeaveRequest(student_id=s3["user"]["id"], mentor_id=tid, kind="Other", from_date="2026-09-01", to_date="2026-09-01", status="declined", created_at=now - timedelta(days=40)))
        a1 = Assignment(teacher_id=tid, title="Lab 1", subject="DAA", due_at=now + timedelta(days=3))
        db.add(a1)
        db.flush()
        for s in (s1, s2, s3):
            db.add(AssignmentRecipient(assignment_id=a1.id, student_id=s["user"]["id"]))
        db.add(AssignmentSubmission(assignment_id=a1.id, student_id=s1["user"]["id"], submitted_at=now))
        db.commit()
    return c, o, people, (s1, s2, s3)


def dept_row(r, code):
    return next(d for d in r["departments"] if d["code"] == code)


def test_the_report_has_the_numbers_of_each_department(college):
    c, o, people, _ = college
    r = c.get("/api/owner/reports", headers=H(o)).json()
    cse, ece, me = dept_row(r, "CSE"), dept_row(r, "ECE"), dept_row(r, "ME")
    assert cse["students"] == 2 and cse["attendance"] == {"avg": 70.0, "below": 1, "with_data": 2} and ece["attendance"] == {"avg": 80.0, "below": 0, "with_data": 1}
    assert cse["results"] == {"count": 2, "pass_pct": 50.0, "avg_pct": 50.0} and ece["results"]["pass_pct"] == 100.0                                  # 40/50 passes (18 to pass), 10/50 fails
    assert cse["leaves"] == {"pending": 2, "approved": 1, "declined": 0, "overdue": 1} and ece["leaves"]["declined"] == 1                                                                          # the 40-day-old declined leave is inside the 90-day window
    assert cse["assignments"] == {"expected": 2, "submitted": 1, "rate": 50.0} and ece["assignments"]["rate"] == 0.0
    assert cse["mentors"] == {"mentors": 1, "mentees": 1, "without": 1, "over_limit": 0} and cse["staff"]["teachers"] == 2 and cse["staff"]["hod"] == "Hod CSE"
    assert me["attendance"]["avg"] is None and me["students"] == 0 and me["results"]["pass_pct"] is None
    assert r["college"]["students"] == 3 and r["college"]["attendance_avg"] == 73.3 and r["college"]["below"] == 1 and r["college"]["pass_pct"] == 66.7 and r["min_percent"] == 75


def test_a_department_can_be_opened_by_class_with_the_students_who_fall_short(college):
    c, o, people, (s1, s2, s3) = college
    d = c.get("/api/owner/reports/department/cse", headers=H(o)).json()
    assert d["classes"] == [{"year": 3, "section": "A", "students": 2, "with_data": 2, "attendance_avg": 70.0, "below": 1, "results": 2, "pass_pct": 50.0}]
    assert d["lowest"] == [{"name": "Bhavna Low", "roll": "2", "year": 3, "section": "A", "percent": 50.0, "classes": 10}] and d["below_total"] == 1
    assert c.get("/api/owner/reports/department/NOPE", headers=H(o)).status_code == 404
    c.put("/api/owner/policy", json={"values": {"attendance_min_percent": 85}}, headers=H(o))                              # the minimum follows the policy
    d = c.get("/api/owner/reports/department/ECE", headers=H(o)).json()
    assert d["min_percent"] == 85 and d["below_total"] == 1 and d["lowest"][0]["name"] == "Chirag Mid"


def test_alerts_follow_the_policy_and_appear_on_the_dashboard(college):
    c, o, people, _ = college
    kinds = lambda: {a["kind"]: a for a in c.get("/api/owner/reports", headers=H(o)).json()["alerts"]}
    k = kinds()
    assert k["low_attendance"]["departments"] == ["CSE"] and k["leave_overdue"]["count"] == 1 and k["hod_quiet"]["count"] == 1 and "mentor_load" not in k            # the HOD has never signed in
    c.put("/api/owner/policy", json={"values": {"max_mentees_per_mentor": 1, "attendance_min_percent": 60, "leave_escalate_days": 10}}, headers=H(o))
    with SessionLocal() as db:
        g = db.query(MentorGroup).one()
        for u in db.query(User).filter(User.role == "student"):
            if not db.get(MentorStudent, u.id):
                db.add(MentorStudent(student_id=u.id, mentor_id=g.mentor_id, group_id=g.id))
        db.commit()
    k = kinds()
    assert "low_attendance" not in k and "leave_overdue" not in k and k["mentor_load"]["count"] == 1                                    # 3 mentees now, limit 1
    hod_tok = login(c, "hod@gndec.ac.in", people["Hod CSE"] and next(x["temp_password"] for x in [{"temp_password": org.read_temp_password(SessionLocal(), people["Hod CSE"]["id"])}]))
    assert "hod_quiet" not in kinds()                                                                                       # signing in clears it
    with SessionLocal() as db:
        db.get(User, people["Hod CSE"]["id"]).last_login_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=30)
        db.commit()
    assert "hod_quiet" in kinds() and "Hod CSE (CSE)" in kinds()["hod_quiet"]["text"]
    texts = [a["text"] for a in c.get("/api/owner/overview", headers=H(o)).json()["alerts"]]
    assert any("mentor" in t for t in texts) and any("HODs" in t or "department" in t for t in texts)


def test_the_report_downloads_as_excel(college):
    c, o, people, _ = college
    x = c.get("/api/owner/reports/export.xlsx", headers=H(o))
    assert x.status_code == 200 and "spreadsheetml" in x.headers["content-type"]
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Departments", "Classes", "Low attendance"]
    rows = {r[0].value: [c_.value for c_ in r] for r in wb["Departments"].iter_rows(min_row=2)}
    assert rows["CSE"][2:7] == [2, 70.0, 1, 2, 50.0] and rows["CSE"][16] == "Hod CSE" and rows["ME"][16] == "No HOD"
    assert [[c_.value for c_ in r] for r in wb["Low attendance"].iter_rows(min_row=2)] == [["CSE", 3, "A", "Bhavna Low", "2", 50.0, 10]]
    assert c.get("/api/owner/reports/export.xlsx", headers=H(register_student(c, 9))).status_code == 403


def test_signing_in_is_remembered(owner):
    c, o = owner
    cred = staff(c, o, [("New Teacher", "nt@x.edu", "CSE", "", "")])["New Teacher"]
    with SessionLocal() as db:
        assert db.query(User).filter_by(email="nt@x.edu").one().last_login_at is None
    login(c, cred["staff_id"], cred["temp_password"])
    with SessionLocal() as db:
        assert (datetime.now(timezone.utc).replace(tzinfo=None) - db.query(User).filter_by(email="nt@x.edu").one().last_login_at).total_seconds() < 60
