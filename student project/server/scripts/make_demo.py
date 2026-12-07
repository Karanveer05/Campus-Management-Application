"""Build the separate DEMO copy of Campus: its own database, uploads and backups in server/demo, filled with every kind of demo data, plus the demo
guide (logins + a checklist) and sample files to upload. The real campus.db is never touched: this refuses to run unless DATABASE_URL points into server/demo.

    make_demo.bat          (sets the demo paths, then runs this)
    start_demo.bat         (runs the demo on http://localhost:8100)

Every demo password is Demo@1234 (the owner's too), except staff who have "not signed in yet": the guide lists their temporary passwords."""
import io
import os
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
DEMO = SERVER / "demo"
OWNER_EMAIL, PASSWORD = "owner@demo.campus365.in", "Demo@1234"
COLLEGE = {"name": "Campus Demo Engineering College", "short-name": "C365 DEMO", "code": "DEMO01", "affiliation": "Demo Technical University", "address": "1 College Road",
           "city": "Ludhiana", "state": "Punjab", "pincode": "141006", "official-email": "office@demo.campus365.in", "phone": "0161-0000000", "website": "https://example.com",
           "principal": "Dr Demo Principal", "established": "1990"}
RENAME = {"Dr Meera Rao": "Dr Neha Bansal", "Prof Arjun Mehta": "Prof Rajat Arora", "Dr Kavita Sharma": "Dr Pooja Sethi", "Mr Rohan Verma": "Mr Tushar Goyal",
          "Ms Sneha Iyer": "Ms Ritu Aggarwal", "Dr Harpreet Singh": "Dr Manpreet Sodhi"}      # seed_demo's teachers share names with the owner demo's staff


def run(*args, env=None):
    print(">", "python -m", *args)
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", *args], cwd=SERVER, env=env or os.environ.copy())
    if r.returncode:
        raise SystemExit(f"Stopped: {args[0]} failed.")


def pdf(title: str, lines: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(60, 780, title)
    c.setFont("Helvetica", 11)
    for i, line in enumerate(lines):
        c.drawString(60, 750 - 18 * i, line)
    c.save()
    return buf.getvalue()


def main() -> int:
    from app import config
    db_file = Path(config.DATABASE_URL.split("sqlite:///", 1)[-1])
    db_file = db_file if db_file.is_absolute() else (SERVER / db_file)
    inside = lambda p: DEMO.resolve() in Path(p if Path(p).is_absolute() else SERVER / p).resolve().parents
    if not config.DATABASE_URL.startswith("sqlite:///") or not all(inside(p) for p in (db_file, config.UPLOAD_DIR, config.BACKUP_DIR)):
        print("Refusing to run: the database, uploads and backups must all be in server/demo. Use make_demo.bat, which sets them.")
        return 1
    db_file = db_file.resolve()
    for p in (db_file, Path(str(db_file) + "-wal"), Path(str(db_file) + "-shm")):
        p.unlink(missing_ok=True)
    for d in (config.UPLOAD_DIR, config.BACKUP_DIR):
        shutil.rmtree(d, ignore_errors=True)
        Path(d).mkdir(parents=True, exist_ok=True)

    env = {**os.environ, "OWNER_PASSWORD": PASSWORD}
    run("scripts.setup_owner", *[x for k, v in COLLEGE.items() for x in (f"--{k}", v)], "--owner-name", "College Owner", "--owner-email", OWNER_EMAIL, env=env)
    run("scripts.seed_owner_demo")
    run("scripts.seed_demo")
    run("scripts.seed_expense_demo", "student@campus365.demo")
    tidy()
    extras()
    from scripts import demo_sheets
    demo_sheets.build(DEMO)
    print(f"\nDemo ready. Start it with start_demo.bat and open http://localhost:8100\nGuide: {DEMO / 'Campus365 Demo Guide.xlsx'}\nUpload samples: {DEMO / 'upload samples'}")
    return 0


def tidy():
    """seed_demo's teachers: give them distinct names and put them in CSE (the department code), so nobody is listed twice or in an unknown department."""
    from sqlalchemy import select, update
    from app.database import SessionLocal
    from app.models import TimetableEntry, User
    from app.services import org
    with SessionLocal() as db:
        n = org.next_staff_numbers(db).get("CSE", 0)
        for u in db.scalars(select(User).where(User.email.like("teacher%@campus365.demo")).order_by(User.id)):
            new = RENAME.get(u.name)
            if new:
                db.execute(update(TimetableEntry).where(TimetableEntry.teacher_name == u.name).values(teacher_name=new))
                u.name = new
            n += 1
            u.teacher.department, u.teacher.teacher_id = "CSE", f"CSE-{n:03d}"                # staff IDs like everyone else's
        db.commit()


def extras():
    """Cases the seeds do not make, made through the real API so they behave exactly like the app: a leave waiting for the HOD, HOD notices and documents,
    an owner notice with a file, and department change requests in every state."""
    from fastapi.testclient import TestClient
    from sqlalchemy import select
    from app.database import SessionLocal
    from app.main import app
    from app.models import Department, User

    c = TestClient(app)                                                             # no "with": the background jobs do not start

    def login(email, pw=PASSWORD):
        r = c.post("/api/auth/login", json={"email": email, "password": pw})
        assert r.status_code == 200, (email, r.text)
        return {"Authorization": "Bearer " + r.json()["access_token"]}

    def ok(r, what):
        if r.status_code >= 400:
            raise SystemExit(f"Demo step failed ({what}): {r.status_code} {r.text}")
        return r.json() if r.content else None

    with SessionLocal() as db:
        hod_email = {d.code: db.get(User, d.hod_user_id).email for d in db.scalars(select(Department)) if d.hod_user_id and db.get(User, d.hod_user_id).is_active
                     and not db.get(User, d.hod_user_id).must_change_password}
    owner = login(OWNER_EMAIL)
    hods = {code: login(e) for code, e in hod_email.items()}
    cse, ece, it = hods["CSE"], hods["ECE"], hods["IT"]

    # a 5-day leave: the mentor verifies it, the CSE HOD must approve
    students = ok(c.get("/api/hod/students", headers=cse), "CSE students")["students"]
    mentored = [s for s in students if s["mentor"]]
    s = mentored[0]
    mentor = login(next(t["email"] for t in ok(c.get("/api/hod/teachers", headers=cse), "CSE teachers") if t["id"] == s["mentor"]["id"]))
    stu = login(s["email"])
    f, t = (date.today() + timedelta(days=6)).isoformat(), (date.today() + timedelta(days=10)).isoformat()
    lv = ok(c.post("/api/leaves", json={"kind": "Medical", "from_date": f, "to_date": t, "reason": "Demo: surgery and rest, doctor's note with the office"}, headers=stu), "leave")
    ok(c.post(f"/api/leaves/{lv['id']}/files", files=[("files", ("Medical certificate.pdf", pdf("Medical certificate", ["Rest advised for 5 days."]), "application/pdf"))], headers=stu),
       "leave document")                                                          # a medical leave needs one before it can be approved
    ok(c.post(f"/api/leaves/{lv['id']}/decide", json={"approve": True, "note": "Checked the doctor's note"}, headers=mentor), "mentor verifies")

    # notices and documents from the CSE HOD, a notice with a file from the owner
    files = {"files": ("Lab schedule.pdf", pdf("CSE lab schedule", ["Monday: DBMS lab, Lab 2", "Wednesday: OS lab, Lab 4", "Friday: DAA lab, Lab 2"]), "application/pdf")}
    ok(c.post("/api/hod/notices", data={"title": "Lab schedule for this month", "body": "Please follow the attached lab schedule and tell me about clashes by Friday.",
                                        "priority": "important", "requires_ack": "true"}, files=files, headers=cse), "HOD notice")
    for title, cat, name in (("Department meeting minutes", "Minutes", "Minutes.pdf"), ("Leave application form", "Form", "Leave form.pdf"), ("Odd semester syllabus", "Syllabus", "Syllabus.pdf")):
        ok(c.post("/api/hod/documents", data={"title": title, "category": cat}, files={"file": (name, pdf(title, ["Campus demo document.", f"Category: {cat}"]), "application/pdf")}, headers=cse), "dept doc")
    ok(c.post("/api/announcements", json={"title": "CSE: mid semester test dates", "body": "MST 2 starts next Monday. The datesheet is on the Notice Board.", "audience": {"branch": "CSE"}}, headers=cse),
       "HOD announcement")
    ok(c.post("/api/owner/notices", data={"title": "[Demo] Holiday list for the year", "body": "The holiday list is attached.", "priority": "normal", "links": "[]",
                                          "audience": '{"scope": "all"}'}, files={"files": ("Holidays.pdf", pdf("Holiday list", ["26 Jan: Republic Day", "15 Aug: Independence Day"]), "application/pdf")},
                                    headers=owner), "owner notice")

    # department changes in every state
    pool = [x for x in students if not x["mentor"]] + [x for x in mentored[1:]]
    s1, s2, s3 = pool[0], pool[1], pool[2]
    ok(c.post("/api/dept-change", json={"to_dept": "ECE", "reason": "Demo: the university approved my branch change to ECE"}, headers=login(s1["email"])), "dc waiting both")
    r2 = ok(c.post("/api/dept-change", json={"to_dept": "IT", "reason": "Demo: I want to move to IT after first year"}, headers=login(s2["email"])), "dc 2")
    ok(c.post(f"/api/dept-change/{r2['id']}/answer", json={"yes": True, "note": "Fine by CSE"}, headers=cse), "dc 2 released")
    r3 = ok(c.post("/api/dept-change", json={"to_dept": "CE", "reason": "Demo: I would like to study civil engineering"}, headers=login(s3["email"])), "dc 3")
    ok(c.post(f"/api/dept-change/{r3['id']}/answer", json={"yes": False, "note": "CE has no seats left this year"}, headers=cse), "dc 3 refused")
    ece_students = ok(c.get("/api/hod/students", headers=ece), "ECE students")["students"]
    s4 = ece_students[0]
    r4 = ok(c.post("/api/dept-change/hod", json={"student_id": s4["id"], "to_dept": "IT", "reason": "Demo: transfer approved by the board"}, headers=ece), "dc 4")
    it_teachers = ok(c.get("/api/hod/teachers", headers=it), "IT teachers")
    ok(c.post(f"/api/dept-change/{r4['id']}/answer", json={"yes": True, "placement": {"year": s4["year"], "section": "A", "roll_number": "D901",
                                                                                      "mentor_id": next((x["id"] for x in it_teachers if not x["is_me"] and x["status"] == "active"), None)}},
              headers=it), "dc 4 accepted")
    # files of every kind, so each sharing rule can be tried: homework with a file, a submitted answer, a chat file, a private note
    teacher, student = login("teacher@campus365.demo"), login("student@campus365.demo")
    due = (date.today() + timedelta(days=5)).isoformat() + "T23:59"
    a = ok(c.post("/api/assignments", data={"title": "DBMS worksheet (with a file)", "subject": "Database Management Systems", "description": "Solve the attached worksheet.", "due_at": due,
                                           "audience": '{"branch": "CSE", "year": 3, "section": "A"}'},
                  files={"file": ("DBMS worksheet.pdf", pdf("DBMS worksheet", ["1. Normalise the table to 3NF.", "2. Write the SQL for the joins."]), "application/pdf")}, headers=teacher), "homework file")
    ok(c.post(f"/api/assignments/{a['id']}/submit", data={"text": "My answers are attached."},
              files={"file": ("My answers.pdf", pdf("Answers", ["1. Done.", "2. Done."]), "application/pdf")}, headers=student), "submission file")
    convs = ok(c.get("/api/chat/conversations", headers=student), "chats")
    convs = convs.get("items", convs) if isinstance(convs, dict) else convs
    group = next((x for x in convs if x.get("kind") == "group"), convs[0] if convs else None)
    if group:
        ok(c.post(f"/api/chat/conversations/{group['id']}/messages", data={"body": "Notes from today's class"},
                  files={"file": ("Class notes.pdf", pdf("Class notes", ["Joins, keys and indexes."]), "application/pdf")}, headers=student), "chat file")
    ok(c.post("/api/files", data={"subject": "Other", "kind": "notes", "title": "My private DBMS notes"},
              files={"file": ("DBMS notes.pdf", pdf("My DBMS notes", ["Only I can see these."]), "application/pdf")}, headers=student), "private note")
    print("Demo extras: a leave waiting for the CSE HOD, HOD notice + 3 documents + announcement, owner notice with a file, 4 department changes, "
          "homework file + submission, chat file, private note")


if __name__ == "__main__":
    sys.path.insert(0, str(SERVER))
    raise SystemExit(main())
