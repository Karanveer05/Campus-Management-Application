"""Dashboard data for both panels: one call returns everything a dashboard shows. Every query is scoped to the signed-in user."""
from collections import Counter, defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_student, require_teacher
from ..models import (Announcement, AnnouncementRecipient, Assignment, AssignmentRecipient, AssignmentSubmission, AttendanceLog, AttendanceRecord, Event,
                      EventRecipient, Exam, ExamRecipient, ExamResult, LeaveRequest, LessonPlan, LessonPlanRecipient, MentorStudent, TimetableEntry, Todo,
                      User)
from ..services.common import iso, now_utc

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _day_status(statuses: list[str]) -> str | None:
    if not statuses:
        return None
    return "absent" if "absent" in statuses else "late" if "late" in statuses else "halfday" if "halfday" in statuses else "present"


def _last_months(n: int = 6) -> list[tuple[str, str]]:
    d = date.today().replace(day=1)
    out = []
    for _ in range(n):
        out.append((d.strftime("%Y-%m"), MONTHS[d.month - 1]))
        d = (d - timedelta(days=1)).replace(day=1)
    return out[::-1]


def _pct(marks, mx):
    return None if marks is None or not mx else marks * 100 / mx


# ===================================================================== student
@router.get("/student")
def student_dashboard(user: User = Depends(require_student), db: Session = Depends(get_db)):
    today, now = date.today(), now_utc()
    since = (today - timedelta(days=30)).isoformat()

    # attendance (class marks only)
    logs = list(db.scalars(select(AttendanceLog).where(AttendanceLog.student_id == user.id, AttendanceLog.source == "mark")))
    month_logs = [l for l in logs if l.on_date >= since]
    counts = Counter(l.status for l in month_logs)
    by_date = defaultdict(list)
    for l in logs:
        by_date[l.on_date].append(l.status)
    last7 = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        last7.append({"date": d.isoformat(), "label": "MTWTFSS"[d.weekday()], "status": _day_status(by_date.get(d.isoformat(), []))})

    # exams
    exam_rows = db.execute(select(Exam, User.name).join(User, User.id == Exam.teacher_id).join(ExamRecipient, ExamRecipient.exam_id == Exam.id)
                           .where(ExamRecipient.student_id == user.id).order_by(Exam.exam_date, Exam.start)).all()
    results = {r.exam_id: r for r in db.scalars(select(ExamResult).where(ExamResult.student_id == user.id))}
    upcoming = [{"id": e.id, "name": e.name, "subject": e.subject, "exam_date": e.exam_date, "start": e.start, "end": e.end, "room": e.room}
                for e, _ in exam_rows if e.exam_date >= today.isoformat()][:3]
    graded = [(e, results[e.id]) for e, _ in exam_rows if e.id in results]
    latest = None
    if graded:
        newest = max(graded, key=lambda x: x[0].exam_date)[0].name
        latest = {"name": newest, "subjects": [{"subject": e.subject, "marks": r.marks, "absent": r.absent, "max": e.max_marks, "min": e.min_marks}
                                               for e, r in graded if e.name == newest]}
    perf = []
    for key, label in _last_months():
        sc = [_pct(r.marks, e.max_marks) for e, r in graded if e.exam_date.startswith(key) and not r.absent and r.marks is not None]
        ml = [l for l in logs if l.on_date.startswith(key)]
        att = (100 * sum(1 for l in ml if l.status != "absent") / len(ml)) if ml else None
        perf.append({"month": label, "score": round(sum(sc) / len(sc), 1) if sc else None, "attendance": round(att, 1) if att is not None else None})

    # home works
    hw_rows = db.execute(select(Assignment, User.name).join(User, User.id == Assignment.teacher_id)
                         .join(AssignmentRecipient, AssignmentRecipient.assignment_id == Assignment.id)
                         .where(AssignmentRecipient.student_id == user.id).order_by(Assignment.due_at)).all()
    subs = {s.assignment_id: s for s in db.scalars(select(AssignmentSubmission).where(AssignmentSubmission.student_id == user.id))}
    homeworks = []
    for a, tname in hw_rows:
        done = a.id in subs
        span = (a.due_at - a.created_at).total_seconds()
        pct = 100 if done else (100 if span <= 0 else max(0, min(100, int((now - a.created_at).total_seconds() * 100 / span))))
        homeworks.append({"id": a.id, "title": a.title, "subject": a.subject, "teacher": tname, "due_at": iso(a.due_at),
                          "status": "submitted" if done else "overdue" if now > a.due_at else "pending", "progress": pct})
    homeworks.sort(key=lambda h: (h["status"] == "submitted", h["due_at"]))

    # leaves, faculties, notices, syllabus, todos, events
    leaves = [{"id": l.id, "kind": l.kind, "from_date": l.from_date, "to_date": l.to_date, "status": l.status}
              for l in db.scalars(select(LeaveRequest).where(LeaveRequest.student_id == user.id).order_by(LeaveRequest.id.desc()).limit(4))]
    link = db.get(MentorStudent, user.id)
    tids = {link.mentor_id} if link else set()
    for stmt in (select(Assignment.teacher_id).join(AssignmentRecipient, AssignmentRecipient.assignment_id == Assignment.id).where(AssignmentRecipient.student_id == user.id),
                 select(AttendanceRecord.teacher_id).where(AttendanceRecord.student_id == user.id),
                 select(Exam.teacher_id).join(ExamRecipient, ExamRecipient.exam_id == Exam.id).where(ExamRecipient.student_id == user.id),
                 select(LessonPlan.teacher_id).join(LessonPlanRecipient, LessonPlanRecipient.plan_id == LessonPlan.id).where(LessonPlanRecipient.student_id == user.id)):
        tids |= set(db.scalars(stmt))
    faculties = []
    for t in db.scalars(select(User).where(User.id.in_(tids), User.role == "teacher").order_by(User.name)).all() if tids else []:
        subj = [s for s in t.teacher.subjects.split(",") if s]
        faculties.append({"user_id": t.id, "name": t.name, "subject": subj[0] if subj else t.teacher.department, "has_avatar": bool(t.teacher.avatar_path),
                          "contact": t.teacher.public_contact, "is_mentor": bool(link and link.mentor_id == t.id)})
    notices = [{"id": a.id, "title": a.title, "teacher": n, "created_at": iso(a.created_at)} for a, n in db.execute(
        select(Announcement, User.name).join(User, User.id == Announcement.teacher_id).join(AnnouncementRecipient, AnnouncementRecipient.announcement_id == Announcement.id)
        .where(AnnouncementRecipient.student_id == user.id).order_by(Announcement.id.desc()).limit(5))]
    plan_rows = db.execute(select(LessonPlan.subject, func.avg(LessonPlan.progress), func.count()).join(LessonPlanRecipient, LessonPlanRecipient.plan_id == LessonPlan.id)
                           .where(LessonPlanRecipient.student_id == user.id).group_by(LessonPlan.subject).order_by(LessonPlan.subject)).all()
    syllabus = [{"subject": s, "progress": round(avg or 0), "topics": n} for s, avg, n in plan_rows]
    todos = [{"id": t.id, "title": t.title, "due_date": t.due_date, "due_time": t.due_time, "status": t.status}
             for t in db.scalars(select(Todo).where(Todo.user_id == user.id).order_by(Todo.status == "done", Todo.due_date, Todo.due_time, Todo.id).limit(5))]
    ev_rows = db.execute(select(Event, User.name).join(User, User.id == Event.teacher_id).join(EventRecipient, EventRecipient.event_id == Event.id)
                         .where(EventRecipient.student_id == user.id, Event.end_date >= today.isoformat()).order_by(Event.start_date, Event.start_time).limit(30)).all()
    events = [{"id": e.id, "title": e.title, "kind": e.kind, "start_date": e.start_date, "end_date": e.end_date, "start_time": e.start_time,
               "end_time": e.end_time, "location": e.location} for e, _ in ev_rows]

    # calendar marks: assignment deadlines, exams, events
    marks = [{"date": a_due[:10], "kind": "assignment", "title": h["title"]} for h in homeworks if h["status"] != "submitted" for a_due in [h["due_at"]]]
    marks += [{"date": e.exam_date, "kind": "exam", "title": f"{e.name}: {e.subject}"} for e, _ in exam_rows if e.exam_date >= (today - timedelta(days=45)).isoformat()]
    marks += [{"date": e["start_date"], "kind": e["kind"], "title": e["title"]} for e in events]

    held, came = (db.execute(select(func.sum(AttendanceRecord.total), func.sum(AttendanceRecord.attended)).where(AttendanceRecord.student_id == user.id)).one())
    overall = {"held": int(held or 0), "attended": int(came or 0), "percent": round(100 * (came or 0) / held, 1) if held else None}   # every subject, imports included: what the Attendance page shows
    return {"attendance": {"present": counts.get("present", 0), "absent": counts.get("absent", 0), "late": counts.get("late", 0), "halfday": counts.get("halfday", 0),
                           "working_days": len({l.on_date for l in month_logs}), "window": "Last 30 days", "overall": overall},
            "last7": last7, "exams_upcoming": upcoming, "result_latest": latest, "performance": perf, "homeworks": homeworks[:5],
            "leaves": leaves, "faculties": faculties[:8], "notices": notices, "syllabus": syllabus, "todos": todos, "events": events[:4], "marks": marks}


# ===================================================================== teacher
@router.get("/teacher")
def teacher_dashboard(user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    today = date.today()
    since = (today - timedelta(days=30)).isoformat()
    logs = list(db.scalars(select(AttendanceLog).where(AttendanceLog.teacher_id == user.id, AttendanceLog.source == "mark")))
    month_logs = [l for l in logs if l.on_date >= since]
    counts = Counter(l.status for l in month_logs)
    by_date = defaultdict(list)
    for l in logs:
        by_date[l.on_date].append(l.status)
    last7 = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        st = by_date.get(d.isoformat(), [])
        pct = round(100 * sum(1 for s in st if s != "absent") / len(st)) if st else None
        last7.append({"date": d.isoformat(), "label": "MTWTFSS"[d.weekday()], "percent": pct, "status": None if pct is None else ("present" if pct >= 75 else "absent")})

    # exams -> performance analytics
    exams = list(db.scalars(select(Exam).where(Exam.teacher_id == user.id).order_by(Exam.exam_date.desc(), Exam.id.desc())))
    by_exam = {e.id: e for e in exams}
    res_rows = db.execute(select(ExamResult, User).join(User, User.id == ExamResult.student_id).where(ExamResult.exam_id.in_(by_exam.keys()))).all() if by_exam else []
    class_scores, student_scores = defaultdict(list), defaultdict(list)
    for r, u in res_rows:
        pc = _pct(r.marks, by_exam[r.exam_id].max_marks)
        if r.absent or pc is None:
            continue
        p = u.student
        class_scores[(p.branch, p.year, p.section)].append(pc)
        student_scores[u.id].append((pc, u))
    best = sorted(({"label": f"{b} · Year {y} · {s}", "percent": round(sum(v) / len(v))} for (b, y, s), v in class_scores.items()), key=lambda x: -x["percent"])[:4]
    progress = []
    for sid, items in sorted(student_scores.items(), key=lambda kv: -sum(x[0] for x in kv[1]) / len(kv[1]))[:4]:
        u = items[0][1]; p = u.student
        progress.append({"id": u.id, "name": u.name, "class": f"{p.branch} · Year {p.year} · {p.section}", "has_avatar": bool(p.avatar_path),
                         "percent": round(sum(x[0] for x in items) / len(items))})
    marks_table = None
    graded_ids = {r.exam_id for r, _ in res_rows}
    latest = next((e for e in exams if e.id in graded_ids), None)
    if latest:
        rows = [(r, u) for r, u in res_rows if r.exam_id == latest.id]
        marks_table = {"exam": {"id": latest.id, "name": latest.name, "subject": latest.subject, "max": latest.max_marks, "min": latest.min_marks},
                       "rows": [{"id": u.id, "roll": u.student.roll_number, "name": u.name, "class": f"{u.student.branch} {u.student.year}", "section": u.student.section,
                                 "absent": r.absent, "marks": r.marks, "percent": None if _pct(r.marks, latest.max_marks) is None else round(_pct(r.marks, latest.max_marks)),
                                 "passed": (not r.absent and r.marks is not None and r.marks >= latest.min_marks)}
                                for r, u in sorted(rows, key=lambda x: -(x[0].marks or -1))[:6]]}

    plans = list(db.scalars(select(LessonPlan).where(LessonPlan.teacher_id == user.id).order_by(LessonPlan.updated_at.desc(), LessonPlan.id.desc())))
    completed = round(sum(p.progress for p in plans) / len(plans)) if plans else None
    events = [{"id": e.id, "title": e.title, "kind": e.kind, "start_date": e.start_date, "end_date": e.end_date, "start_time": e.start_time, "end_time": e.end_time,
               "location": e.location} for e in db.scalars(select(Event).where(Event.teacher_id == user.id, Event.end_date >= today.isoformat())
                                                           .order_by(Event.start_date, Event.start_time).limit(30))]
    pending = db.execute(select(LeaveRequest, User).join(User, User.id == LeaveRequest.student_id)
                         .where(LeaveRequest.mentor_id == user.id, LeaveRequest.status == "pending").order_by(LeaveRequest.id).limit(20)).all()
    classes_taught = sorted({l for l in db.scalars(select(TimetableEntry.class_label).where(TimetableEntry.owner_id == user.id)) if l})[:4]
    mentees = db.scalar(select(func.count()).select_from(MentorStudent).where(MentorStudent.mentor_id == user.id))
    marks = [{"date": a.due_at.date().isoformat(), "kind": "assignment", "title": a.title} for a in db.scalars(select(Assignment).where(Assignment.teacher_id == user.id))]
    marks += [{"date": e.exam_date, "kind": "exam", "title": f"{e.name}: {e.subject}"} for e in exams]
    marks += [{"date": e["start_date"], "kind": e["kind"], "title": e["title"]} for e in events]

    return {"attendance": {"present": counts.get("present", 0), "absent": counts.get("absent", 0), "late": counts.get("late", 0), "halfday": counts.get("halfday", 0),
                           "working_days": len({l.on_date for l in month_logs}), "window": "Last 30 days"},
            "last7": last7, "best_performers": best, "student_progress": progress, "marks_table": marks_table,
            "syllabus": {"completed": completed, "plans": [{"id": p.id, "subject": p.subject, "title": p.title, "class_label": p.class_label, "progress": p.progress} for p in plans[:8]]},
            "events": events[:4], "leaves_pending": [{"id": l.id, "kind": l.kind, "from_date": l.from_date, "to_date": l.to_date, "reason": l.reason,
                                                       "student": {"id": u.id, "name": u.name, "has_avatar": bool(u.student.avatar_path), "class": f"{u.student.branch} · Year {u.student.year}"}}
                                                      for l, u in pending[:3]], "leaves_pending_count": len(pending),
            "classes_taught": classes_taught, "mentees": mentees, "exams_count": len(exams), "marks": marks}


# ===================================================================== sidebar counts
@router.get("/badges")
def badges(user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """The small numbers on the teacher's menu: leaves to answer as a mentor, leaves waiting for the HOD, unread staff notices."""
    from ..models import Department, StaffNoticeRecipient, StudentProfile
    from ..services import policy
    out = {"leaves": db.scalar(select(func.count()).select_from(LeaveRequest).where(LeaveRequest.mentor_id == user.id, LeaveRequest.status == "pending")) or 0,
           "notices": db.scalar(select(func.count()).select_from(StaffNoticeRecipient).where(StaffNoticeRecipient.user_id == user.id, StaffNoticeRecipient.read_at.is_(None))) or 0}
    code = db.scalar(select(Department.code).where(Department.hod_user_id == user.id))
    if code:
        late = now_utc() - timedelta(days=policy.get_policy(db)["leave_escalate_days"])
        q = select(LeaveRequest).join(StudentProfile, StudentProfile.user_id == LeaveRequest.student_id).where(StudentProfile.branch == code)
        out["hodleaves"] = sum(1 for l in db.scalars(q.where(LeaveRequest.status.in_(("pending", "verified"))))
                               if l.status == "verified" or l.created_at < late)
        from ..models import DeptChangeRequest
        out["hoddeptchange"] = sum(1 for r in db.scalars(select(DeptChangeRequest).where(DeptChangeRequest.status == "open", or_(DeptChangeRequest.from_dept == code, DeptChangeRequest.to_dept == code)))
                                   if not (r.from_answer if r.from_dept == code else r.to_answer))
    return out
