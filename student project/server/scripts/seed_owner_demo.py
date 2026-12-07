"""Demo data for the owner panel, so every page has something real to show: HODs, teachers, students, attendance, results, leave, mentors, notices, audit entries and a backup.

    cd server
    python -m scripts.seed_owner_demo              # adds the demo (does nothing if it is already there)
    python -m scripts.seed_owner_demo --reset      # removes the demo people and notices, then makes them again
    python -m scripts.seed_owner_demo --remove     # removes the demo people and notices and stops

Needs the owner to exist (run setup_owner first). Demo staff use @staff.campus365.demo and demo students @students.campus365.demo; every demo password is Demo@1234,
except the staff who have "not signed in yet": their temporary passwords are printed at the end and are in the owner's Excel download."""
import random
import sys
from datetime import datetime, timedelta

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import (Assignment, AssignmentRecipient, AssignmentSubmission, AttendanceRecord, Department, Exam, ExamResult, LeaveRequest, MentorGroup, MentorStudent, StaffNotice,
                        StaffNoticeRecipient, StudentProfile, TeacherProfile, User)
from app.routers.owner import set_hod
from app.security import hash_password
from app.services import backup, org
from app.services.common import now_utc
from app.services.migrate import ensure_columns

STAFF_DOMAIN, STUDENT_DOMAIN, PASSWORD, TAG = "@staff.campus365.demo", "@students.campus365.demo", "Demo@1234", "[Demo] "
rng = random.Random(2026)
# department -> (HOD, [teachers]); a name starting with "!" is suspended, "~" has not signed in yet (still on the temporary password)
STAFF = {
    "CSE": ("Dr Meera Rao", ["Prof Arjun Mehta", "Ms Sneha Iyer", "~Mr Rohan Verma", "Dr Kavita Sharma"]),
    "ECE": ("Dr Harpreet Singh", ["Prof Gurpreet Kaur", "Mr Navdeep Gill", "~Ms Simran Bedi"]),
    "ME": ("~Dr Balwinder Sandhu", ["Prof Charanjit Dhillon", "!Mr Karan Grewal"]),
    "IT": ("Dr Anita Chopra", ["Prof Vikram Malhotra", "Ms Jasleen Kaur"]),
    "EE": (None, ["Dr Sukhdev Brar", "Mr Amit Khanna"]),                         # no HOD yet: the dashboard warns about it
    "CE": (None, ["Prof Ravinder Sidhu"]),
}
SUBJECTS = {"CSE": ["DAA", "OS", "DBMS"], "ECE": ["DSP", "VLSI", "Networks"], "ME": ["Thermodynamics", "Fluid Mechanics", "CAD"], "IT": ["Web Technology", "Cloud Computing", "Data Mining"]}
CLASSES = {"CSE": [(3, "A", 9), (3, "B", 8), (2, "A", 7)], "ECE": [(3, "A", 8), (2, "A", 6)], "ME": [(3, "A", 7), (2, "A", 5)], "IT": [(3, "A", 7), (2, "A", 6)]}
AVG = {"CSE": 71, "ECE": 82, "ME": 77, "IT": 86}                                 # CSE falls below the usual 75% so the report and the alert show something
FIRST = ["Aarav", "Vivaan", "Aditya", "Arjun", "Ishaan", "Kabir", "Rohan", "Dev", "Karan", "Ananya", "Diya", "Isha", "Meera", "Priya", "Riya", "Sara", "Tanvi", "Kavya", "Nisha", "Pooja", "Simran", "Harsh", "Manav", "Nikhil",
         "Pranav", "Rahul", "Sahil", "Tarun", "Varun", "Yash", "Zoya", "Neha", "Gurleen", "Jaspreet", "Amrit", "Navjot"]
LAST = ["Sharma", "Verma", "Singh", "Kapoor", "Mehta", "Gupta", "Nair", "Iyer", "Reddy", "Patel", "Malhotra", "Bhatia", "Chopra", "Joshi", "Kaur", "Gill", "Dhillon", "Sandhu", "Grewal", "Brar"]


def clean(db) -> int:
    n = db.query(User).filter((User.email.like(f"%{STAFF_DOMAIN}")) | (User.email.like(f"%{STUDENT_DOMAIN}"))).delete(synchronize_session=False)
    for notice in db.scalars(select(StaffNotice).where(StaffNotice.title.like(TAG + "%"))).all():
        db.delete(notice)
    db.commit()
    return n


def slug(name: str) -> str:
    return "".join(c for c in name.lower().replace("dr ", "").replace("prof ", "").replace("mr ", "").replace("ms ", "") if c.isalnum() or c == " ").strip().replace(" ", ".")


def main() -> int:
    Base.metadata.create_all(engine)
    ensure_columns(engine, Base.metadata)
    db = SessionLocal()
    owner = db.scalar(select(User).where(User.role == "owner"))
    if not owner:
        print("There is no owner yet. Run setup_owner.bat first.")
        return 1
    if "--reset" in sys.argv or "--remove" in sys.argv:
        print(f"removed {clean(db)} demo people and their notices")
        if "--remove" in sys.argv:
            return 0
    if db.scalar(select(User.id).where(User.email.like(f"%{STAFF_DOMAIN}"))):
        print("The demo is already there. Use --reset to make it again, or --remove to take it out.")
        return 0
    for code, name in org.DEFAULT_DEPARTMENTS:
        if not db.scalar(select(Department.id).where(Department.code == code)):
            db.add(Department(code=code, name=name))
    db.flush()
    pw_hash, now = hash_password(PASSWORD), now_utc()
    numbers = org.next_staff_numbers(db)
    staff, temp, teacher_of = {}, [], {}                                  # staff[(dept, name)] = user
    for code, (hod, teachers) in STAFF.items():
        people = ([hod] if hod else []) + teachers
        for raw in sorted(people, key=lambda x: x.lstrip("!~").lower()):
            pending, suspended, name = raw.startswith("~"), raw.startswith("!"), raw.lstrip("!~")
            numbers[code] = numbers.get(code, 0) + 1
            sid = f"{code}-{numbers[code]:03d}"
            u = User(email=f"{slug(name)}{STAFF_DOMAIN}", password_hash=pw_hash, role="teacher", name=name, created_at=now - timedelta(days=rng.randint(20, 60)))
            u.teacher = TeacherProfile(teacher_id=sid, department=code, subjects=",".join(SUBJECTS.get(code, ["General"])[:2]), public_contact=f"{slug(name)}{STAFF_DOMAIN}", phone=f"98{rng.randint(10000000, 99999999)}",
                                       designation="Head of Department" if raw == hod else rng.choice(["Professor", "Associate Professor", "Assistant Professor"]),
                                       qualification=rng.choice(["PhD", "M.Tech", "M.Tech, PhD"]), joining_date=f"{rng.randint(2005, 2022)}-0{rng.randint(1, 9)}-15")
            if pending:
                pw = org.temp_password()
                u.password_hash, u.must_change_password = hash_password(pw), True
            else:
                u.last_login_at = now - timedelta(days=rng.randint(0, 3))
            u.is_active = not suspended
            db.add(u)
            db.flush()
            if pending:
                org.keep_temp_password(db, u, pw)
                temp.append((sid, name, pw))
            staff[(code, name)] = u
            if not suspended:
                teacher_of.setdefault(code, []).append(u)
    db.flush()
    org.audit(db, owner, "staff.import", "Teacher list 2026.xlsx (teacher list)", created=sum(len(v) for v in teacher_of.values()), updated=0, hods=4, order="dept_name")
    for code, (hod, _) in STAFF.items():
        if hod:
            set_hod(db, db.scalar(select(Department).where(Department.code == code)), staff[(code, hod.lstrip("!~"))], owner)
    cse_hod = staff[("CSE", "Dr Meera Rao")]
    cse_hod.last_login_at = now - timedelta(days=30)                       # a HOD who has gone quiet: the dashboard flags it
    org.audit(db, owner, "staff.suspend", f"Mr Karan Grewal ({staff[('ME', 'Mr Karan Grewal')].teacher.teacher_id})", "ME", reason="On long leave")

    students, mentors = {}, {}
    n = 0
    for code, classes in CLASSES.items():
        pool = [u for u in teacher_of.get(code, []) if u.id != (db.scalar(select(Department.hod_user_id).where(Department.code == code)) or 0)] or teacher_of[code]
        mentors[code] = pool[0]
        for year, sec, count in classes:
            for k in range(count):
                n += 1
                name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
                u = User(email=f"{slug(name)}.{n}{STUDENT_DOMAIN}", password_hash=pw_hash, role="student", name=name, created_at=now - timedelta(days=90))
                u.student = StudentProfile(roll_number=str(100 + k + 1), crn=f"DEMO{2000 + n}", urn=f"DEMOU{2000 + n}", year=year, branch=code, section=sec, subsection=f"{sec}{1 + k % 2}", semester=2 * year - 1)
                db.add(u)
                db.flush()
                students.setdefault(code, []).append((u, year, sec))
    for code, rows in students.items():
        t = teacher_of[code][min(1, len(teacher_of[code]) - 1)]
        subs = SUBJECTS[code]
        for u, year, sec in rows:
            base = max(35, min(99, rng.gauss(AVG[code], 11)))
            for s in subs:
                total = rng.randint(28, 38)
                db.add(AttendanceRecord(teacher_id=t.id, student_id=u.id, subject=s, attended=max(0, min(total, round(total * max(25, min(100, base + rng.randint(-6, 6))) / 100))), total=total, updated_at=now))
        ex = Exam(teacher_id=t.id, name="MST 1", subject=subs[0], exam_date=(now - timedelta(days=25)).date().isoformat(), start="10:00", end="11:30", max_marks=50, min_marks=18)
        db.add(ex)
        db.flush()
        for u, _, _ in rows:
            absent = rng.random() < 0.04
            db.add(ExamResult(exam_id=ex.id, student_id=u.id, marks=None if absent else max(0, min(50, round(rng.gauss(0.6 * 50 + (AVG[code] - 78) * 0.3, 9)))), absent=absent))
        a = Assignment(teacher_id=t.id, title=f"{subs[0]} Lab 1", subject=subs[0], due_at=now + timedelta(days=2))
        db.add(a)
        db.flush()
        for u, _, _ in rows:
            db.add(AssignmentRecipient(assignment_id=a.id, student_id=u.id))
            if rng.random() < 0.7:
                db.add(AssignmentSubmission(assignment_id=a.id, student_id=u.id, submitted_at=now - timedelta(hours=rng.randint(1, 30))))
        m = mentors[code]
        first_class = rows[0][1:]
        grp = MentorGroup(mentor_id=m.id, label=f"{code} Year {first_class[0]} {first_class[1]}")
        db.add(grp)
        db.flush()
        for u, year, sec in rows:
            if (year, sec) == first_class:
                db.add(MentorStudent(student_id=u.id, mentor_id=m.id, group_id=grp.id))
        for u, _, _ in rng.sample(rows, min(4, len(rows))):
            status = rng.choice(["pending", "pending", "approved", "declined", "approved"])
            db.add(LeaveRequest(student_id=u.id, mentor_id=m.id, kind=rng.choice(["Medical", "Casual", "Emergency"]), from_date=(now - timedelta(days=4)).date().isoformat(), to_date=(now - timedelta(days=3)).date().isoformat(),
                                reason="Demo leave request", status=status, created_at=now - timedelta(days=rng.choice([1, 2, 5, 6, 9]))))
    db.flush()

    everyone = [u for rows in teacher_of.values() for u in rows]
    hods = [u for u in everyone if db.scalar(select(Department.id).where(Department.hod_user_id == u.id))]
    n1 = StaffNotice(sender_id=owner.id, title=TAG + "Odd semester datesheet", body="The datesheet is final. Please share it with your classes and report any clash to the owner's office by Friday.",
                     links_json='[{"label": "College website", "url": "https://gndec.ac.in"}]', priority="important", audience_json='{"scope": "all"}', requires_ack=True, created_at=now - timedelta(days=2))
    n2 = StaffNotice(sender_id=owner.id, title=TAG + "HODs: department review meeting", body="Review meeting on Monday at 11 am in the conference hall. Bring your attendance and results summary.", priority="urgent",
                     audience_json='{"scope": "hods"}', requires_ack=True, created_at=now - timedelta(hours=20))
    db.add_all([n1, n2])
    db.flush()
    for u in everyone:
        db.add(StaffNoticeRecipient(notice_id=n1.id, user_id=u.id, read_at=now - timedelta(days=1) if rng.random() < 0.6 else None, acked_at=now - timedelta(hours=30) if rng.random() < 0.4 else None))
    for u in hods:
        db.add(StaffNoticeRecipient(notice_id=n2.id, user_id=u.id, read_at=now - timedelta(hours=5) if rng.random() < 0.7 else None))
    org.audit(db, owner, "notice.send", n1.title, audience="All HODs and teachers", recipients=len(everyone), files=0)
    org.audit(db, owner, "notice.send", n2.title, audience="All HODs", recipients=len(hods), files=0)
    db.commit()
    try:
        backup.make_backup("manual")
    except Exception as e:                                                         # a backup is a nice extra: the demo works without it
        print("(no backup made: " + str(e) + ")")

    print(f"Demo added: {sum(len(v) for v in teacher_of.values())} staff in {len(STAFF)} departments, {n} students, with attendance, MST results, leave, assignments, mentors, 2 notices and a backup.\n")
    print("Sign in as the OWNER (Owner tab): the owner you created.\n\nHOD and teacher logins (Teacher tab, Staff ID or email, password " + PASSWORD + "):")
    for code in ("CSE", "ECE", "IT"):
        u = staff[(code, STAFF[code][0])]
        print(f"  HOD of {code}: {u.teacher.teacher_id}  ({u.name}, {u.email})")
    t = staff[("CSE", "Prof Arjun Mehta")]
    print(f"  Teacher:     {t.teacher.teacher_id}  ({t.name})")
    s = students["CSE"][0][0]
    print(f"  Student:     {s.email}  ({s.name})  password {PASSWORD}")
    print("\nStaff who have NOT signed in yet (they must set their own password; the owner's Excel shows these):")
    for sid, name, pw in temp:
        print(f"  {sid}  {name}  temporary password: {pw}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
