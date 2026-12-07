"""Fill the database with believable DEMO data so every dashboard and menu has something to show.

    cd server
    python -m scripts.seed_demo            # adds demo data (does nothing if it is already there)
    python -m scripts.seed_demo --reset    # removes the demo users (and everything they own), then re-creates them

Demo logins (password for ALL of them: Demo@1234)
    Teacher: teacher@campus365.demo       (Dr Meera Rao, mentor of CSE 3rd Year A)
    Student: student@campus365.demo       (Aarav Sharma, CSE 3rd Year A)
All demo accounts use the e-mail domain @campus365.demo, which is how --reset finds them. Names are made up.
Dates are relative to today, so the data always looks current.
"""
import json
import random
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import (Conversation, ConversationMember, Message, Announcement, AnnouncementRecipient, Assignment, AssignmentRecipient, AssignmentSubmission, AttendanceLog, AttendanceRecord, Event,
                        EventRecipient, Exam, ExamRecipient, ExamResult, LeaveRequest, LessonPlan, LessonPlanRecipient, MentorGroup, MentorStudent,
                        Notification, StudentProfile, TeacherProfile, TimetableEntry, Todo, User)
from app.security import hash_password
from app.services.migrate import ensure_columns

DOMAIN = "@campus365.demo"
PASSWORD = "Demo@1234"
rng = random.Random(365)
NOW = datetime.utcnow().replace(microsecond=0)
TODAY = date.today()

TEACHERS = [  # name, subject, short, topics for lesson plans, assignment titles
    ("Dr Meera Rao", "Machine Learning", ["Linear Regression", "Logistic Regression", "Decision Trees", "Neural Networks", "Clustering"],
     ["Regression lab report", "Decision tree from scratch", "Mini project proposal"], "ML, AI"),
    ("Prof Arjun Mehta", "Database Management Systems", ["ER Modelling", "Normalisation", "SQL Joins", "Transactions", "Indexing"],
     ["Normalisation worksheet", "SQL practice set 3", "Schema design for a library"], "DBMS"),
    ("Dr Kavita Sharma", "Operating Systems", ["Processes & Threads", "CPU Scheduling", "Deadlocks", "Memory Management", "File Systems"],
     ["Scheduling simulation", "Deadlock detection problems", "Page replacement exercise"], "OS"),
    ("Mr Rohan Verma", "Computer Networks", ["OSI & TCP/IP", "IP Addressing", "Routing", "Transport Layer", "Application Layer"],
     ["Subnetting practice", "Wireshark capture analysis", "Routing algorithms"], "CN"),
    ("Ms Sneha Iyer", "Discrete Mathematics", ["Logic & Proofs", "Sets & Relations", "Graph Theory", "Combinatorics", "Recurrences"],
     ["Proof techniques sheet", "Graph colouring problems", "Counting problems"], "DM"),
    ("Dr Harpreet Singh", "Software Engineering", ["SDLC Models", "Requirements", "UML Design", "Testing", "Agile & Scrum"],
     ["SRS document draft", "UML diagrams", "Test plan for a mini app"], "SE"),
]
CLASSES = [(3, "CSE", "A", "B-204", ["A1", "A2"], 14), (3, "CSE", "B", "B-205", ["B1", "B2"], 14), (3, "ECE", "A", "C-110", ["A1", "A2"], 8)]
MENTOR_OF = {0: 0, 1: 1, 2: 2}  # class index -> teacher index
FIRST = ["Aarav", "Vivaan", "Aditya", "Arjun", "Reyansh", "Ishaan", "Kabir", "Rohan", "Dev", "Karan", "Ananya", "Diya", "Isha", "Meera", "Priya", "Riya", "Saanvi", "Sneha",
         "Tanvi", "Kavya", "Nisha", "Pooja", "Simran", "Aisha", "Harsh", "Manav", "Nikhil", "Pranav", "Rahul", "Sahil", "Tarun", "Varun", "Yash", "Zoya", "Neha", "Jiya"]
LAST = ["Sharma", "Verma", "Singh", "Kapoor", "Mehta", "Gupta", "Nair", "Iyer", "Reddy", "Patel", "Malhotra", "Bhatia", "Chopra", "Joshi", "Kulkarni", "Das", "Menon", "Bose"]
PERIODS = [("09:00", "09:55"), ("09:55", "10:50"), ("11:10", "12:05"), ("12:05", "13:00"), ("13:45", "14:40"), ("14:40", "15:35")]
BREAKS = [("10:50", "11:10", "Short Break"), ("13:00", "13:45", "Lunch Break")]
ORD = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def d(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def class_label(c):
    return f"{c[1]} {ORD[c[0]]} Year, Section {c[2]}"


def audience(c):
    return json.dumps({"year": c[0], "branch": c[1], "section": c[2]})


def subject_index(ci: int, day: int, period: int) -> int:
    """Rotation: for the same (day, period) the three classes always get three different subjects, so no teacher is double-booked."""
    return (period + day + 2 * ci) % 6


def reset(db):
    n = db.query(User).filter(User.email.like(f"%{DOMAIN}")).delete(synchronize_session=False)
    db.commit()
    print(f"removed {n} demo users and everything they own")


def main():
    Base.metadata.create_all(engine)
    ensure_columns(engine, Base.metadata)
    db = SessionLocal()
    if "--reset" in sys.argv:
        reset(db)
    if db.scalar(select(User.id).where(User.email == f"teacher{DOMAIN}")):
        print("Demo data is already there. Use --reset to rebuild it.")
        return
    pw = hash_password(PASSWORD)  # one hash reused: all demo accounts share the same password

    # ------------------------------------------------------------ teachers
    teachers = []
    for i, (name, subject, topics, hw, short) in enumerate(TEACHERS):
        u = User(email=f"teacher{DOMAIN}" if i == 0 else f"teacher{i + 1}{DOMAIN}", password_hash=pw, role="teacher", name=name)
        u.teacher = TeacherProfile(teacher_id=f"T{1001 + i}", department="Computer Science", subjects=short, public_contact=f"{name.split()[-1].lower()}@college.edu",
                                   bio=f"Teaches {subject}. Happy to help during office hours.", office_hours=rng.choice(["Mon & Wed 2-4 pm", "Tue & Thu 3-5 pm", "Fri 11 am-1 pm"]),
                                   cabin=f"Block B, Cabin {10 + i}", phone="+91 98" + str(rng.randint(10000000, 99999999)), phone_public=(i % 2 == 0))
        db.add(u)
        teachers.append(u)
    db.flush()

    # ------------------------------------------------------------ students
    students, by_class = [], defaultdict(list)
    n = 0
    for ci, c in enumerate(CLASSES):
        for k in range(c[5]):
            fn, ln = FIRST[n % len(FIRST)], LAST[(n * 7 + ci) % len(LAST)]
            first = (n == 0)
            u = User(email=f"student{DOMAIN}" if first else f"{fn.lower()}.{ln.lower()}{n}{DOMAIN}", password_hash=pw, role="student",
                     name="Aarav Sharma" if first else f"{fn} {ln}")
            u.student = StudentProfile(roll_number=str(1 + k), crn=f"{2315000 + n}", urn=f"{2302000 + n}", year=c[0], branch=c[1], section=c[2],
                                       subsection=c[4][k % 2], bio=None, phone="+91 97" + str(rng.randint(10000000, 99999999)))
            db.add(u)
            students.append(u)
            by_class[ci].append(u)
            n += 1
    db.flush()
    sid = {ci: [u.id for u in us] for ci, us in by_class.items()}
    diligence = {u.id: rng.uniform(0.6, 0.98) for u in students}
    ability = {u.id: rng.uniform(0.45, 0.95) for u in students}

    # mentors
    for ci, ti in MENTOR_OF.items():
        g = MentorGroup(mentor_id=teachers[ti].id, label=class_label(CLASSES[ci]), audience_json=audience(CLASSES[ci]))
        db.add(g)
        db.flush()
        db.add_all(MentorStudent(student_id=i, mentor_id=teachers[ti].id, group_id=g.id) for i in sid[ci])
    # a little profile colour for the first few students
    for u in students[:6]:
        u.student.bio = rng.choice(["Coding, chess and chai.", "Aspiring ML engineer.", "Cricket on weekends.", "Love building small web apps."])
    students[0].student.phone, students[0].student.phone_public = "+91 98765 43210", True

    # ----------------------------------------------------------- timetables
    sched = defaultdict(list)  # (class, day) -> [(period, subject index)]
    for ci, c in enumerate(CLASSES):
        for day in range(6):
            for p in range(6 if day < 5 else 3):
                si = subject_index(ci, day, p)
                sched[(ci, day)].append((p, si))
                s, e = PERIODS[p]
                subj, tname = TEACHERS[si][1], TEACHERS[si][0]
                db.add(TimetableEntry(owner_id=teachers[si].id, day=day, start=s, end=e, subject=subj, kind="lecture", room=c[3], class_label=class_label(c)))
                for sid_ in sid[ci]:
                    db.add(TimetableEntry(owner_id=sid_, day=day, start=s, end=e, subject=subj, kind="lecture", room=c[3], teacher_name=tname))
            if day < 5:
                for s, e, label in BREAKS:
                    for sid_ in sid[ci]:
                        db.add(TimetableEntry(owner_id=sid_, day=day, start=s, end=e, subject=label, kind="break"))
    db.flush()

    # ---------------------------------------------------------- attendance
    records = defaultdict(lambda: [0, 0])
    logs = []
    for back in range(36, -1, -1):
        day = TODAY - timedelta(days=back)
        if day.weekday() == 6:
            continue
        for ci in range(len(CLASSES)):
            for p, si in sched[(ci, day.weekday())]:
                for stu in sid[ci]:
                    r = rng.random()
                    base = diligence[stu]
                    status = "present" if r < base else rng.choices(["absent", "late", "halfday"], [0.6, 0.25, 0.15])[0]
                    key = (teachers[si].id, stu, TEACHERS[si][1])
                    records[key][1] += 1
                    records[key][0] += 0 if status == "absent" else 1
                    logs.append(AttendanceLog(teacher_id=teachers[si].id, student_id=stu, subject=TEACHERS[si][1], on_date=day.isoformat(),
                                              present=(status != "absent"), source="mark", status=status))
    db.add_all(AttendanceRecord(teacher_id=k[0], student_id=k[1], subject=k[2], attended=v[0], total=v[1], updated_at=NOW) for k, v in records.items())
    db.add_all(logs)
    db.flush()

    # --------------------------------------------------------- assignments
    for ti, (tname, subject, topics, hw, short) in enumerate(TEACHERS):
        for ci, c in enumerate(CLASSES):
            for j, (title, due_off) in enumerate([(hw[0], -9), (hw[1], 4 + ti), (hw[2], 11 + ti)]):
                due = datetime.combine(TODAY + timedelta(days=due_off), datetime.min.time()).replace(hour=23, minute=59)
                a = Assignment(teacher_id=teachers[ti].id, title=title, subject=subject, description=f"{title}. Submit a PDF or type your answer. Show your working.",
                               due_at=due, max_marks=10 if j != 2 else 20, allow_resubmit=True, audience_json=audience(c), created_at=due - timedelta(days=12))
                db.add(a)
                db.flush()
                db.add_all(AssignmentRecipient(assignment_id=a.id, student_id=s) for s in sid[ci])
                for s in sid[ci]:
                    submit_p = 0.8 if due_off < 0 else (0.35 if due_off < 7 else 0.1)
                    if rng.random() < submit_p * (0.6 + 0.4 * diligence[s]):
                        at = (due - timedelta(days=rng.randint(0, 3), hours=rng.randint(0, 20))) if due_off < 0 else NOW - timedelta(hours=rng.randint(2, 70))
                        late = rng.random() < 0.08 and due_off < 0
                        if late:
                            at = due + timedelta(hours=rng.randint(2, 30))
                        sub = AssignmentSubmission(assignment_id=a.id, student_id=s, text=f"My answer for “{title}”. Completed with working shown.", submitted_at=at, is_late=late)
                        if due_off < 0 and rng.random() < 0.75:
                            sub.marks = max(0, min(a.max_marks, round(a.max_marks * (0.45 + 0.5 * ability[s]) + rng.randint(-1, 1))))
                            sub.feedback = rng.choice(["Good work.", "Clear steps, check the last part.", "Well presented.", "Needs more detail in part 2."])
                            sub.reviewed_at = at + timedelta(days=1)
                        db.add(sub)

    # ------------------------------------------------------- announcements
    notes = [(0, 0, "Mid-semester schedule released", "The Mid Semester Test timetable is on the notice board. Please check your room numbers."),
             (1, 0, "DBMS lab moved", "This week's DBMS lab is shifted to the Computer Centre, Lab 2."),
             (5, 1, "SRS review slots", "Book your SRS review slot with me before Friday."),
             (2, 2, "OS quiz on Monday", "A short quiz on CPU scheduling will be held in the first 15 minutes."),
             (3, 1, "Wireshark installation", "Install Wireshark on your laptop before the next networks class."),
             (4, 0, "Extra class – Discrete Maths", "An extra class for Graph Theory is planned on Saturday, 11 am."),
             (0, 1, "Project proposals", "Submit your ML mini-project proposals by next week.")]
    for k, (ti, ci, title, body) in enumerate(notes):
        a = Announcement(teacher_id=teachers[ti].id, title=title, body=body, audience_json=audience(CLASSES[ci]), created_at=NOW - timedelta(days=k * 1.3, hours=k))
        db.add(a)
        db.flush()
        db.add_all(AnnouncementRecipient(announcement_id=a.id, student_id=s) for s in sid[ci])

    # --------------------------------------------------------------- exams
    def exam_set(name, base_date, subj_gap=1, graded=True, spread=0):
        for ci, c in enumerate(CLASSES):
            for ti, (tname, subject, topics, hw, short) in enumerate(TEACHERS):
                ed = base_date + timedelta(days=ti * subj_gap)
                while ed.weekday() == 6:
                    ed += timedelta(days=1)
                e = Exam(teacher_id=teachers[ti].id, name=name, subject=subject, exam_date=ed.isoformat(), start="10:00", end="11:30", room=c[3],
                         max_marks=50 if "Test" in name and "Mid" not in name else 100, min_marks=20 if "Test" in name and "Mid" not in name else 35, audience_json=audience(c))
                db.add(e)
                db.flush()
                db.add_all(ExamRecipient(exam_id=e.id, student_id=s) for s in sid[ci])
                if graded:
                    for s in sid[ci]:
                        absent = rng.random() < 0.03
                        m = None if absent else max(0, min(e.max_marks, round(e.max_marks * (ability[s] + rng.uniform(-0.12, 0.12) + spread))))
                        db.add(ExamResult(exam_id=e.id, student_id=s, marks=m, absent=absent))

    for back_months in (3, 2, 1):
        first = (TODAY.replace(day=1) - timedelta(days=30 * (back_months - 1))).replace(day=1)
        mon = first - timedelta(days=1) if False else (TODAY.replace(day=1) - timedelta(days=30 * back_months)).replace(day=8)
        exam_set(f"{MONTHS[mon.month - 1]} Monthly Test", mon, spread=-0.05 + 0.03 * (3 - back_months))
    exam_set("Unit Test 1", TODAY - timedelta(days=24), spread=0.0)
    exam_set("Unit Test 2", TODAY - timedelta(days=9), spread=0.03)
    exam_set("Mid Semester Test", TODAY + timedelta(days=11), graded=False)

    # -------------------------------------------------------------- events
    events = [(5, "Tech Fest 2026", "event", 6, 7, "09:30", "17:00", "Main Auditorium", None, "Two days of hackathons, talks and demos."),
              (0, "Parent–Teacher Meeting", "meeting", 10, 10, "10:00", "13:00", "Seminar Hall", 0, "Meet your mentors and discuss progress."),
              (3, "Guest Lecture: Cloud Computing", "event", 3, 3, "14:00", "15:30", "Seminar Hall 2", None, "An industry speaker on cloud architectures."),
              (4, "College Foundation Day", "holiday", 20, 20, None, None, None, None, "No classes."),
              (1, "Inter-college Sports Meet", "event", 25, 26, "08:00", "16:00", "Sports Ground", None, "Volunteers needed."),
              (2, "Freshers' Interaction", "event", -12, -12, "11:00", "13:00", "Lawns", None, "Seniors meet the new batch.")]
    for ti, title, kind, a, b, st, en, loc, ci, desc in events:
        classes = [ci] if ci is not None else list(range(len(CLASSES)))
        ev = Event(teacher_id=teachers[ti].id, title=title, kind=kind, start_date=d(a), end_date=d(b), start_time=st, end_time=en, location=loc, description=desc,
                   audience_json=json.dumps({"year": 3}))
        db.add(ev)
        db.flush()
        db.add_all(EventRecipient(event_id=ev.id, student_id=s) for cc in classes for s in sid[cc])
    for ti, title, off, st, en in [(0, "Department meeting", 2, "09:00", "10:00"), (0, "Project review", 5, "15:00", "16:30"), (1, "Lab inspection", 4, "11:00", "12:00")]:
        db.add(Event(teacher_id=teachers[ti].id, title=title, kind="meeting", start_date=d(off), end_date=d(off), start_time=st, end_time=en, location="Dept. office"))

    # ------------------------------------------------------------- leaves
    kinds = ["Medical", "Casual", "Emergency", "Other"]
    for ci, ti in MENTOR_OF.items():
        for k, stu in enumerate(sid[ci][:4]):
            status = ["approved", "declined", "pending", "pending"][k]
            off = [-14, -6, 2, 5][k]
            lv = LeaveRequest(student_id=stu, mentor_id=teachers[ti].id, kind=kinds[k % 4], from_date=d(off), to_date=d(off + (1 if k % 2 else 2)),
                              reason=["Fever and rest advised", "Family function", "Medical check-up", "Travel for a cousin's wedding"][k], status=status,
                              created_at=NOW - timedelta(days=abs(off) + 2))
            if status != "pending":
                lv.decided_at = NOW - timedelta(days=abs(off))
                lv.decision_note = "Approved. Get well soon." if status == "approved" else "Internal exams that week."
            db.add(lv)

    # -------------------------------------------------------- lesson plans
    for ti, (tname, subject, topics, hw, short) in enumerate(TEACHERS):
        for ci, c in enumerate(CLASSES):
            done = rng.randint(2, 4)
            for k, topic in enumerate(topics):
                prog = 100 if k < done - 1 else (rng.choice([40, 60, 75, 90]) if k == done - 1 else (rng.choice([0, 10, 20]) if k == done else 0))
                lp = LessonPlan(teacher_id=teachers[ti].id, subject=subject, title=topic, class_label=class_label(c), progress=prog, audience_json=audience(c),
                                created_at=NOW - timedelta(days=40), updated_at=NOW - timedelta(days=rng.randint(0, 12)))
                db.add(lp)
                db.flush()
                db.add_all(LessonPlanRecipient(plan_id=lp.id, student_id=s) for s in sid[ci])

    # ---------------------------------------------------------- todos, notifications
    stu0 = students[0]
    for title, off, tm, st in [("Revise normalisation notes", 0, "18:00", "inprogress"), ("Submit ML regression report", 1, "23:00", "todo"),
                               ("Prepare for Unit Test", 3, "09:00", "todo"), ("Return library books", -1, "16:00", "done"), ("Update resume", 6, "20:00", "todo")]:
        db.add(Todo(user_id=stu0.id, title=title, due_date=d(off), due_time=tm, status=st))
    for title, off, tm, st in [("Evaluate regression lab reports", 0, "17:00", "inprogress"), ("Prepare Unit Test 3 paper", 4, "12:00", "todo"),
                               ("Mentor meeting notes", 1, "15:00", "todo"), ("Upload lecture slides", -1, "10:00", "done")]:
        db.add(Todo(user_id=teachers[0].id, title=title, due_date=d(off), due_time=tm, status=st))
    for i, (kind, title, body) in enumerate([("assignment", "New assignment: Decision tree from scratch", "Machine Learning - due soon"),
                                             ("announcement", "Dr Meera Rao: Mid-semester schedule released", "Check the notice board."),
                                             ("exam", "Mid Semester Test: Machine Learning", "Scheduled - see Examinations"),
                                             ("attendance", "Attendance updated: Operating Systems", ""), ("grade", "Reviewed: Regression lab report", "Marks: 9")]):
        db.add(Notification(user_id=stu0.id, kind=kind, title=title, body=body, link=None, is_read=(i > 2), created_at=NOW - timedelta(hours=i * 5 + 1)))
    for i, (kind, title, body) in enumerate([("submission", "Aarav Sharma submitted Decision tree from scratch", ""), ("leave", "Leave request from Riya Kapoor", "Medical"),
                                             ("submission", "Ananya Nair submitted Regression lab report", "Late submission")]):
        db.add(Notification(user_id=teachers[0].id, kind=kind, title=title, body=body, is_read=(i == 2), created_at=NOW - timedelta(hours=i * 4 + 1)))

    # ---------------------------------------------------------------- chat
    def conversation(kind, members, msgs, name=None, creator=None, desc=None, read=None):
        """members: [(user, role)], msgs: [(user, text, minutes_ago)], read: {user_id: how many messages they have read}"""
        ids = sorted(u.id for u, _ in members)
        conv = Conversation(kind=kind, name=name, description=desc, created_by=(creator or members[0][0]).id, direct_key=(f"{ids[0]}:{ids[1]}" if kind == "direct" else None),
                            created_at=NOW - timedelta(minutes=max(m[2] for m in msgs) + 5), last_message_at=NOW - timedelta(minutes=min(m[2] for m in msgs)))
        db.add(conv)
        db.flush()
        rows = []
        for u, text, ago in sorted(msgs, key=lambda m: -m[2]):
            m = Message(conversation_id=conv.id, sender_id=u.id, kind="text", body=text, created_at=NOW - timedelta(minutes=ago))
            db.add(m)
            db.flush()
            rows.append(m)
        for u, role in members:
            n = (read or {}).get(u.id, len(rows))
            db.add(ConversationMember(conversation_id=conv.id, user_id=u.id, role=role, last_read_id=rows[n - 1].id if n else 0))

    meera, aarav = teachers[0], students[0]
    classA = by_class[0]
    conversation("direct", [(aarav, "member"), (meera, "member")], [
        (aarav, "Good afternoon ma'am. Is the regression report due this Friday?", 95), (meera, "Good afternoon Aarav. Yes, please submit the PDF by Friday 11:59 pm.", 90),
        (aarav, "Thank you ma'am!", 88), (meera, "Also bring your laptop for the lab on Monday.", 12)], read={aarav.id: 3})
    conversation("direct", [(classA[2], "member"), (meera, "member")], [(classA[2], "Ma'am, I will miss tomorrow's class because of a medical appointment. I will send the leave request.", 30)], read={meera.id: 0})
    conversation("direct", [(classA[5], "member"), (meera, "member")], [(classA[5], "Could you please share the dataset link for the mini project?", 6)], read={meera.id: 0})
    conversation("direct", [(aarav, "member"), (teachers[1], "member")], [(aarav, "Sir, I could not open the DBMS lab sheet. Could you resend it?", 200), (teachers[1], "Sure, I have attached it to the Home Work page.", 180)])
    conversation("group", [(meera, "owner")] + [(u, "member") for u in classA], [
        (meera, "Welcome to the CSE 3rd Year A class group! Share your doubts here.", 300), (classA[1], "Thank you ma'am 🙏", 290),
        (classA[4], "Is the Mid Semester syllabus up to Unit 4?", 120), (meera, "Yes, up to Unit 4. Revise decision trees well.", 110), (classA[0], "Thanks ma'am!", 100),
        (classA[7], "Can someone share the OS notes from today?", 25)], name="CSE 3 A – Class Chat", creator=meera, desc="Doubts, notices and discussions", read={aarav.id: 5})
    db.commit()
    print(f"Seeded {len(teachers)} teachers, {len(students)} students, {db.query(TimetableEntry).count()} timetable rows, {db.query(AttendanceLog).count()} attendance marks, "
          f"{db.query(Assignment).count()} assignments, {db.query(Exam).count()} exams, {db.query(Conversation).count()} chats.")
    print(f"Teacher login: teacher{DOMAIN} / {PASSWORD}\nStudent login: student{DOMAIN} / {PASSWORD}")


if __name__ == "__main__":
    main()
