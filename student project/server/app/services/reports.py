"""College-wide numbers for the owner: attendance, results, leave, assignments and mentor load by department, and the alerts drawn from them."""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (AssignmentRecipient, AssignmentSubmission, AttendanceRecord, Department, Exam, ExamResult, LeaveRequest, MentorStudent, StudentProfile, TeacherProfile, User)
from .common import iso, now_utc


def _pct(a: float, b: float) -> float | None:
    return round(100 * a / b, 1) if b else None


def _students(db: Session) -> dict[int, dict]:
    return {u.id: {"name": u.name, "roll": p.roll_number, "dept": p.branch, "year": p.year, "section": p.section} for u, p in
            db.execute(select(User, StudentProfile).join(StudentProfile, StudentProfile.user_id == User.id).where(User.is_active.is_(True)))}


def student_attendance(db: Session) -> dict[int, tuple[int, int, int]]:
    """{student id: (classes attended, classes held, subjects)} over every subject that has records."""
    out = {}
    for sid, att, tot, subs in db.execute(select(AttendanceRecord.student_id, func.sum(AttendanceRecord.attended), func.sum(AttendanceRecord.total), func.count()).group_by(AttendanceRecord.student_id)):
        if tot:
            out[sid] = (int(att or 0), int(tot), subs)
    return out


def build(db: Session, policy: dict) -> dict:
    """The full report: one entry per department and the college totals."""
    low = policy["attendance_min_percent"]
    students, att = _students(db), student_attendance(db)
    now = now_utc()
    depts = list(db.scalars(select(Department).order_by(Department.code)))
    by = {d.code: {"code": d.code, "name": d.name, "active": d.active, "students": 0, "att_pcts": [], "below": 0, "res_total": 0, "res_pass": 0, "res_pct": [], "leave": {"pending": 0, "approved": 0, "declined": 0, "overdue": 0},
                   "exp": 0, "sub": 0, "mentors": 0, "mentees": 0, "without": 0, "over": 0, "teachers": 0, "hod": None, "hod_last": None} for d in depts}
    unlisted = 0
    for sid, s in students.items():
        d = by.get(s["dept"])
        if not d:
            unlisted += 1
            continue
        d["students"] += 1
        if sid in att:
            p = 100 * att[sid][0] / att[sid][1]
            d["att_pcts"].append(p)
            d["below"] += p < low
    ex = {e.id: e for e in db.scalars(select(Exam))}
    for r in db.scalars(select(ExamResult).where(ExamResult.absent.is_(False), ExamResult.marks.is_not(None))):
        s, e = students.get(r.student_id), ex.get(r.exam_id)
        if s and e and s["dept"] in by and e.max_marks:
            d = by[s["dept"]]
            d["res_total"] += 1
            d["res_pass"] += r.marks >= e.min_marks
            d["res_pct"].append(100 * r.marks / e.max_marks)
    since, overdue_before = now - timedelta(days=90), now - timedelta(days=policy["leave_escalate_days"])
    for l in db.scalars(select(LeaveRequest).where(LeaveRequest.created_at >= since)):
        s = students.get(l.student_id)
        if s and s["dept"] in by:
            st = "pending" if l.status == "verified" else l.status                 # verified by the mentor, still waiting for the HOD: not answered yet
            by[s["dept"]]["leave"][st] = by[s["dept"]]["leave"].get(st, 0) + 1
            if l.status == "pending" and l.created_at.replace(tzinfo=None) < overdue_before:
                by[s["dept"]]["leave"]["overdue"] += 1
    for sid, n in db.execute(select(AssignmentRecipient.student_id, func.count()).group_by(AssignmentRecipient.student_id)):
        if sid in students and students[sid]["dept"] in by:
            by[students[sid]["dept"]]["exp"] += n
    for sid, n in db.execute(select(AssignmentSubmission.student_id, func.count()).group_by(AssignmentSubmission.student_id)):
        if sid in students and students[sid]["dept"] in by:
            by[students[sid]["dept"]]["sub"] += n
    teachers = {u.id: (u, p) for u, p in db.execute(select(User, TeacherProfile).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.role == "teacher", User.is_active.is_(True)))}
    hods = {d.hod_user_id: d.code for d in depts if d.hod_user_id}
    mentees, mentored = defaultdict(int), set()
    for mid, sid in db.execute(select(MentorStudent.mentor_id, MentorStudent.student_id)):
        mentees[mid] += 1
        mentored.add(sid)
    for tid, (u, p) in teachers.items():
        d = by.get(p.department)
        if not d:
            continue
        d["teachers"] += 1
        if mentees.get(tid):
            d["mentors"] += 1
            d["mentees"] += mentees[tid]
            d["over"] += mentees[tid] > policy["max_mentees_per_mentor"]
        if tid in hods:
            d["hod"], d["hod_last"] = u.name, u.last_login_at
    for sid, s in students.items():
        if s["dept"] in by and sid not in mentored:
            by[s["dept"]]["without"] += 1
    out = []
    for d in by.values():
        a = d["att_pcts"]
        out.append({"code": d["code"], "name": d["name"], "active": d["active"], "students": d["students"],
                    "attendance": {"avg": round(sum(a) / len(a), 1) if a else None, "below": d["below"], "with_data": len(a)},
                    "results": {"count": d["res_total"], "pass_pct": _pct(d["res_pass"], d["res_total"]), "avg_pct": round(sum(d["res_pct"]) / len(d["res_pct"]), 1) if d["res_pct"] else None},
                    "leaves": d["leave"], "assignments": {"expected": d["exp"], "submitted": d["sub"], "rate": _pct(d["sub"], d["exp"])},
                    "mentors": {"mentors": d["mentors"], "mentees": d["mentees"], "without": d["without"], "over_limit": d["over"]},
                    "staff": {"teachers": d["teachers"], "hod": d["hod"], "hod_last_login": iso(d["hod_last"])}})
    allp = [x for d in by.values() for x in d["att_pcts"]]
    tot = {"students": sum(d["students"] for d in out), "attendance_avg": round(sum(allp) / len(allp), 1) if allp else None, "below": sum(d["attendance"]["below"] for d in out),
           "results": sum(d["results"]["count"] for d in out), "leaves_pending": sum(d["leaves"]["pending"] for d in out), "unlisted_students": unlisted,
           "min": low}
    res_all = [(d["res_pass"], d["res_total"]) for d in by.values()]
    tot["pass_pct"] = _pct(sum(a for a, _ in res_all), sum(b for _, b in res_all))
    return {"min_percent": low, "departments": out, "college": tot}


def classes(db: Session, code: str, policy: dict) -> dict:
    """One department by class (year and section): attendance and results, plus the students with the lowest attendance."""
    low = policy["attendance_min_percent"]
    students, att = {k: v for k, v in _students(db).items() if v["dept"] == code}, student_attendance(db)
    ex = {e.id: e for e in db.scalars(select(Exam))}
    res = defaultdict(lambda: [0, 0])
    for r in db.scalars(select(ExamResult).where(ExamResult.absent.is_(False), ExamResult.marks.is_not(None))):
        s, e = students.get(r.student_id), ex.get(r.exam_id)
        if s and e:
            res[(s["year"], s["section"])][0] += 1
            res[(s["year"], s["section"])][1] += r.marks >= e.min_marks
    groups: dict[tuple, list] = defaultdict(list)
    for sid, s in students.items():
        groups[(s["year"], s["section"])].append(sid)
    rows, lowest = [], []
    for (year, sec), ids in sorted(groups.items()):
        pcts = [100 * att[i][0] / att[i][1] for i in ids if i in att]
        rows.append({"year": year, "section": sec, "students": len(ids), "with_data": len(pcts), "attendance_avg": round(sum(pcts) / len(pcts), 1) if pcts else None, "below": sum(p < low for p in pcts),
                     "results": res[(year, sec)][0], "pass_pct": _pct(res[(year, sec)][1], res[(year, sec)][0])})
        lowest += [{"name": students[i]["name"], "roll": students[i]["roll"], "year": year, "section": sec, "percent": round(100 * att[i][0] / att[i][1], 1), "classes": att[i][1]} for i in ids if i in att and 100 * att[i][0] / att[i][1] < low]
    lowest.sort(key=lambda x: x["percent"])
    return {"department": code, "min_percent": low, "classes": rows, "lowest": lowest[:25], "below_total": len(lowest)}


def alerts(db: Session, policy: dict, report: dict | None = None) -> list[dict]:
    """What needs the owner's attention, drawn from the report: low attendance, overloaded mentors, overdue leave, quiet HODs."""
    r = report or build(db, policy)
    out, now = [], now_utc()
    low = [d["code"] for d in r["departments"] if d["active"] and d["attendance"]["avg"] is not None and d["attendance"]["avg"] < r["min_percent"]]
    if low:
        out.append({"kind": "low_attendance", "text": f"Average attendance is below {r['min_percent']}% in {', '.join(low)}.", "departments": low})
    over = sum(d["mentors"]["over_limit"] for d in r["departments"])
    if over:
        out.append({"kind": "mentor_load", "text": f"{over} mentor{'s have' if over > 1 else ' has'} more than {policy['max_mentees_per_mentor']} mentees.", "count": over})
    overdue = sum(d["leaves"]["overdue"] for d in r["departments"])
    if overdue:
        out.append({"kind": "leave_overdue", "text": f"{overdue} leave request{'s have' if overdue > 1 else ' has'} waited more than {policy['leave_escalate_days']} days for an answer.", "count": overdue})
    quiet = []
    for d in r["departments"]:
        h = d["staff"]
        if h["hod"]:
            last = h["hod_last_login"]
            from datetime import datetime
            if not last or (now - datetime.fromisoformat(last.rstrip("Z"))).days >= policy["hod_inactive_days"]:
                quiet.append(f"{h['hod']} ({d['code']})")
    if quiet:
        out.append({"kind": "hod_quiet", "text": f"Not signed in for {policy['hod_inactive_days']}+ days: {', '.join(quiet)}.", "count": len(quiet)})
    return out
