"""The HOD's part of the teacher panel: their own department at a glance, its teachers and mentors, its students, the leaves waiting for the HOD,
notices to the department's teachers and the department's document library. A HOD only ever sees and changes their own department."""
import json
import re
import shutil
import uuid
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..deps import current_user, require_teacher
from ..models import (Announcement, AnnouncementFile, AuditLog, Department, DeptDocument, Exam, ExamResult, LeaveRequest, MentorGroup, MentorStudent, StaffNotice, StaffNoticeFile, StaffNoticeRecipient, StudentProfile,
                      TeacherProfile, User)
from ..schemas import HAS_TEXT, _clean_id
from ..services import org, policy, reports
from ..services.common import iso, now_utc, one_at_a_time
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids
from ..services.uploads import save_upload
from . import announcements
from .leaves import _PROOF_DAYS, DecisionIn, check_proof, _out as leave_out

router = APIRouter(prefix="/api/hod", tags=["hod"])
docs_router = APIRouter(prefix="/api/dept-docs", tags=["department documents"])
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DOC_CATEGORIES = ("General", "Circular", "Syllabus", "Timetable", "Form", "Minutes")
HOD_GROUP = "Assigned by HOD"


def require_hod(user: User = Depends(require_teacher), db: Session = Depends(get_db)) -> tuple[User, Department]:
    dept = db.scalar(select(Department).where(Department.hod_user_id == user.id))
    if not dept:
        raise HTTPException(403, "Only the HOD of a department can do this")
    return user, dept


# ---------------------------------------------------------------------------------- who is in the department
def _students(db: Session, code: str) -> list[tuple[User, StudentProfile]]:
    return db.execute(select(User, StudentProfile).join(StudentProfile, StudentProfile.user_id == User.id)
                      .where(StudentProfile.branch == code, User.is_active.is_(True))
                      .order_by(StudentProfile.year, StudentProfile.section, StudentProfile.roll_number)).all()


def _teachers(db: Session, code: str, active_only: bool = True) -> list[User]:
    q = select(User).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.role == "teacher", TeacherProfile.department == code)
    if active_only:
        q = q.where(User.is_active.is_(True))
    return list(db.scalars(q.order_by(User.name)).unique())


def _mentor_links(db: Session, student_ids) -> dict[int, MentorStudent]:
    ids = list(student_ids)
    return {l.student_id: l for l in db.scalars(select(MentorStudent).where(MentorStudent.student_id.in_(ids or [0])))}


def _escalated(l: LeaveRequest, pol: dict) -> bool:
    """A leave the mentor has not answered for too long: the HOD may answer it instead."""
    return l.status == "pending" and l.created_at < now_utc() - timedelta(days=pol["leave_escalate_days"])


def _dept_leaves(db: Session, code: str, limit: int | None = None):
    q = (select(LeaveRequest, User).join(User, User.id == LeaveRequest.student_id).join(StudentProfile, StudentProfile.user_id == User.id)
         .where(StudentProfile.branch == code).order_by(LeaveRequest.id.desc()))
    return db.execute(q.limit(limit) if limit else q).all()


def _last_months(n: int = 6) -> list[tuple[str, str]]:
    d, out = date.today().replace(day=1), []
    for _ in range(n):
        out.append((d.strftime("%Y-%m"), MONTHS[d.month - 1]))
        d = (d - timedelta(days=1)).replace(day=1)
    return out[::-1]


# ---------------------------------------------------------------------------------- the dashboard
@router.get("/overview")
def overview(hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    pol = policy.get_policy(db)
    code, low = dept.code, pol["attendance_min_percent"]
    students = _students(db, code)
    sids = {u.id for u, _ in students}
    att = {k: v for k, v in reports.student_attendance(db).items() if k in sids}
    pcts = [100 * a / t for a, t, _ in att.values()]
    teachers = _teachers(db, code)
    links = _mentor_links(db, sids)
    load = Counter(l.mentor_id for l in links.values())
    tids = {u.id for u in teachers}
    ex = {e.id: e for e in db.scalars(select(Exam))}
    res = [(r, ex[r.exam_id]) for r in db.scalars(select(ExamResult).where(ExamResult.student_id.in_(sids or [0]), ExamResult.absent.is_(False), ExamResult.marks.is_not(None)))
           if r.exam_id in ex and ex[r.exam_id].max_marks]
    passed = sum(r.marks >= e.min_marks for r, e in res)

    leaves = [l for l, _ in _dept_leaves(db, code)]
    to_approve = [l for l in leaves if l.status == "verified"]
    escalated = [l for l in leaves if _escalated(l, pol)]
    months = _last_months()
    keys = {k for k, _ in months}
    by_month = defaultdict(Counter)
    for l in leaves:
        m = l.from_date[:7]
        if m in keys:
            by_month[m]["waiting" if l.status in ("pending", "verified") else l.status] += 1

    classes = reports.classes(db, code, pol)
    overloaded = [(db.get(User, mid), n) for mid, n in load.items() if n > pol["max_mentees_per_mentor"]]
    without = len(sids) - len(links)
    not_signed = [u for u in teachers if u.must_change_password]
    actions = []
    if to_approve:
        actions.append({"kind": "leave_verified", "go": "hodleaves", "count": len(to_approve), "text": f"{len(to_approve)} leave request{'s' if len(to_approve) > 1 else ''} verified by mentors, waiting for your approval."})
    if escalated:
        actions.append({"kind": "leave_escalated", "go": "hodleaves", "count": len(escalated), "text": f"{len(escalated)} leave request{'s have' if len(escalated) > 1 else ' has'} waited over {pol['leave_escalate_days']} days for a mentor's answer."})
    if without:
        actions.append({"kind": "no_mentor", "go": "hodstudents", "count": without, "text": f"{without} student{'s have' if without > 1 else ' has'} no mentor."})
    if overloaded:
        actions.append({"kind": "mentor_load", "go": "hodteachers", "count": len(overloaded), "text": f"Over {pol['max_mentees_per_mentor']} mentees: " + ", ".join(f"{u.name} ({n})" for u, n in overloaded if u) + "."})
    if not_signed:
        actions.append({"kind": "not_signed_in", "go": "hodteachers", "count": len(not_signed), "text": f"{len(not_signed)} teacher{'s have' if len(not_signed) > 1 else ' has'} not signed in yet: " + ", ".join(u.name for u in not_signed[:4]) + ("…" if len(not_signed) > 4 else "") + "."})
    short = sum(p < low for p in pcts)
    if short:
        actions.append({"kind": "low_attendance", "go": "hodstudents", "count": short, "text": f"{short} student{'s are' if short > 1 else ' is'} below {low}% attendance."})

    recent = [{"id": a.id, "actor": a.actor_name, "action": a.action, "target": a.target, "at": iso(a.created_at)}
              for a in db.scalars(select(AuditLog).where(AuditLog.department == code).order_by(AuditLog.id.desc()).limit(10))]
    return {"department": {"code": code, "name": dept.name}, "hod": {"id": hod.id, "name": hod.name}, "min_percent": low,
            "totals": {"students": len(sids), "teachers": len(teachers), "mentors": sum(1 for m in load if m in tids), "without_mentor": without,
                       "attendance_avg": round(sum(pcts) / len(pcts), 1) if pcts else None, "below": short, "pass_pct": round(100 * passed / len(res), 1) if res else None,
                       "results": len(res), "to_approve": len(to_approve), "escalated": len(escalated)},
            "classes": classes["classes"], "lowest": classes["lowest"][:8],
            "leave_months": [{"month": label, **{k: by_month[m][k] for k in ("approved", "declined", "waiting")}} for m, label in months],
            "actions": actions, "recent": recent}


# ---------------------------------------------------------------------------------- teachers and mentors
@router.get("/teachers")
def teachers(hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    staff = _teachers(db, dept.code, active_only=False)
    load = dict(db.execute(select(MentorStudent.mentor_id, func.count()).where(MentorStudent.mentor_id.in_([u.id for u in staff] or [0])).group_by(MentorStudent.mentor_id)).all())
    return [{"id": u.id, "staff_id": u.teacher.teacher_id, "name": u.name, "email": u.email, "designation": u.teacher.designation, "subjects": [s for s in (u.teacher.subjects or "").split(",") if s],
             "mentees": load.get(u.id, 0), "is_me": u.id == hod.id, "has_avatar": bool(u.teacher.avatar_path), "last_login": iso(u.last_login_at),
             "status": "suspended" if not u.is_active else "pending" if u.must_change_password else "active"} for u in staff]


class AssignIn(BaseModel):
    mentor_id: int
    student_ids: list[int] = Field(min_length=1, max_length=500)


def _hod_group(db: Session, mentor: User) -> MentorGroup:
    g = db.scalar(select(MentorGroup).where(MentorGroup.mentor_id == mentor.id, MentorGroup.label == HOD_GROUP))
    if not g:
        g = MentorGroup(mentor_id=mentor.id, label=HOD_GROUP, audience_json="{}")
        db.add(g)
        db.flush()
    return g


def _refresh_group(db: Session, g: MentorGroup) -> None:
    """The HOD's group is a plain list of students, so a mentor's 'sync' of it only re-adds those same students."""
    ids = list(db.scalars(select(MentorStudent.student_id).where(MentorStudent.group_id == g.id)))
    g.audience_json = json.dumps({"student_ids": ids}) if ids else "{}"


def _dept_mentor(db: Session, dept: Department, mentor_id: int) -> User:
    mentor = db.get(User, mentor_id)
    if not mentor or mentor.role != "teacher" or not mentor.is_active or mentor.teacher.department != dept.code:
        raise HTTPException(404, "That teacher is not an active teacher of your department")
    return mentor


@router.post("/mentees")
def assign_mentees(body: AssignIn, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    """Give students to a mentor of the department. Students who already have a mentor move to the new one, with their unanswered leave requests."""
    hod, dept = hd
    mentor = _dept_mentor(db, dept, body.mentor_id)
    rows = {u.id: u for u, _ in _students(db, dept.code) if u.id in set(body.student_ids)}
    if len(rows) != len(set(body.student_ids)):
        raise HTTPException(404, "Some of these students are not in your department")
    added, moved = _give(db, hod, dept, mentor, rows)
    db.commit()
    return {"added": len(added), "moved": len(moved), "unchanged": len(rows) - len(added) - len(moved)}


def _give(db: Session, hod: User, dept: Department, mentor: User, rows: dict[int, User]) -> tuple[list[int], list[int]]:
    """Give these students to the mentor (moving them from any earlier mentor, with their unanswered leaves); tells everyone and records it. The caller commits."""
    g = _hod_group(db, mentor)
    links = _mentor_links(db, rows)
    added, moved, old_groups, old_mentors = [], [], set(), set()
    for sid in rows:
        l = links.get(sid)
        if l and l.mentor_id == mentor.id:
            continue
        if l:
            old_groups.add(l.group_id)
            old_mentors.add(l.mentor_id)
            l.mentor_id, l.group_id = mentor.id, g.id
            db.query(LeaveRequest).filter(LeaveRequest.student_id == sid, LeaveRequest.status == "pending").update({"mentor_id": mentor.id})
            moved.append(sid)
        else:
            db.add(MentorStudent(student_id=sid, mentor_id=mentor.id, group_id=g.id))
            added.append(sid)
    db.flush()
    for gid in old_groups | {g.id}:
        og = db.get(MentorGroup, gid)
        if og and og.label == HOD_GROUP:
            _refresh_group(db, og)
    changed = added + moved
    if changed:
        notify(db, changed, "mentor", "You have a new mentor", f"{mentor.name} is now your mentor teacher (assigned by your HOD)", "profile")
        notify(db, [mentor.id], "mentor", f"{len(changed)} mentee{'s' if len(changed) > 1 else ''} assigned to you", f"By {hod.name}, HOD of {dept.code}", "mentees")
        others = old_mentors - {mentor.id}
        if others:
            notify(db, others, "mentor", "Some of your mentees moved to another mentor", f"{hod.name} moved them to {mentor.name}", "mentees")
        org.audit(db, hod, "mentor.assign", f"{len(changed)} student(s) to {mentor.name}", dept.code, added=len(added), moved=len(moved),
                  students=[rows[i].name for i in changed[:20]])
    return added, moved


# ---------------------------------------------------------------------------------- a mentor list uploaded as Excel or CSV
MENTOR_LIST_COLS = {
    "crn": ("crn", "classrollno", "classrollnumber"),
    "urn": ("urn", "universityrollno", "universityrollnumber", "univrollno"),
    "roll": ("roll", "rollno", "rollnumber"),
    "email": ("email", "studentemail", "emailid", "mail"),
    "name": ("name", "student", "studentname", "nameofstudent", "nameofthestudent"),
    "year": ("year", "studyyear"),
    "section": ("section", "sec"),
    "mentor": ("mentor", "mentorname", "mentorteacher", "mentorid", "mentorstaffid", "mentoremail", "facultymentor", "mentorstaffidoremail", "teacher", "teachername", "staffid"),
}
_TITLES = re.compile(r"^(dr|prof|professor|mr|mrs|ms|miss|er)\.?\s+", re.I)


def _key(v) -> str:
    return re.sub(r"[^a-z0-9]", "", str(v or "").lower())


_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6}


def _text(v) -> str:
    """A cell as text. Excel keeps whole numbers as decimals (3 is stored as 3.0, a roll number 101 as 101.0): those are written without the .0."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _year_number(v: str) -> str:
    """1, 3rd, III, \"Year 2\" and \"3rd year\" all mean a year number (empty when it cannot be read)."""
    t = str(v or "").strip().lower()
    m = re.search(r"\d+", t)
    if m:
        return str(int(m.group()))
    word = re.sub(r"[^a-z]", "", t.replace("year", ""))
    return str(_ROMAN[word]) if word in _ROMAN else ""


def _person(v) -> str:
    return " ".join(_TITLES.sub("", str(v or "").strip()).lower().split())


def read_mentor_list(filename: str, data: bytes) -> tuple[list[dict], dict]:
    """The rows of an Excel or CSV mentor list: which student, which mentor. The header is the row (among the first 15) naming the most known columns."""
    from ..services.attendance_parser import _read_rows
    if not filename.lower().endswith((".xlsx", ".csv")):
        raise HTTPException(415, "Upload the mentor list as Excel (.xlsx) or CSV. (An old .xls: open it and save it as .xlsx.)")
    rows = [r for r in _read_rows(filename, data) if any(str(c or "").strip() for c in r)]
    best_i, best = 0, {}
    for i, r in enumerate(rows[:15]):
        cols = {}
        for j, h in enumerate(r):
            k = _key(h)
            for field, names in MENTOR_LIST_COLS.items():
                if field not in cols and (k in names or (field == "mentor" and k.startswith("mentor"))):        # "Mentor (staff ID, email or name)" too
                    cols[field] = j
                    break
        if len(cols) > len(best):
            best_i, best = i, cols
    if "mentor" not in best or not ({"crn", "urn", "roll", "email", "name"} & set(best)):
        raise HTTPException(422, "I could not find the columns. The first row needs a Mentor column (staff ID, email or name) and at least one of: Roll No, CRN, URN, Email or Student Name.")
    out = []
    for n, r in enumerate(rows[best_i + 1:best_i + 1 + 3000], best_i + 2):
        cell = lambda f: _text(r[best[f]]) if f in best and best[f] < len(r) else ""
        row = {f: cell(f) for f in MENTOR_LIST_COLS}
        row["year"] = _year_number(row["year"]) if row["year"] else ""
        if any(row.values()):
            out.append({"n": n, **row})
    return out, {f: str(rows[best_i][j]) for f, j in best.items()}


def match_mentor_rows(db: Session, dept: Department, rows: list[dict]) -> list[dict]:
    """Find each row's student (CRN, URN, email, then roll number with year/section, then name) and mentor (staff ID or an old one, email, name), only in the HOD's department."""
    studs = _students(db, dept.code)
    teachers = [u for u in _teachers(db, dept.code)]
    links = _mentor_links(db, [u.id for u, _ in studs])
    by = {"crn": {}, "urn": {}, "email": {}}
    for u, p in studs:
        if p.crn:
            by["crn"][_key(p.crn)] = (u, p)
        if p.urn:
            by["urn"][_key(p.urn)] = (u, p)
        by["email"][u.email.lower()] = (u, p)
    names = {u.id: u.name for u, _ in studs} | {t.id: t.name for t in teachers}
    seen, out = {}, []
    for r in rows:
        problems, student, mentor = [], None, None
        if r["crn"] and _key(r["crn"]) in by["crn"]:
            student = by["crn"][_key(r["crn"])]
        elif r["urn"] and _key(r["urn"]) in by["urn"]:
            student = by["urn"][_key(r["urn"])]
        elif r["email"] and r["email"].lower() in by["email"]:
            student = by["email"][r["email"].lower()]
        elif r["roll"]:
            hits = [(u, p) for u, p in studs if _key(p.roll_number) == _key(r["roll"]) and (not r["year"] or str(p.year) == r["year"]) and (not r["section"] or p.section == r["section"].strip().upper())]
            if len(hits) == 1:
                student = hits[0]
            elif len(hits) > 1:
                problems.append(f"Roll number {r['roll']} is in more than one class: add Year and Section (or the CRN)")
        if not student and not problems and r["name"]:
            hits = [(u, p) for u, p in studs if _person(u.name) == _person(r["name"])]
            if len(hits) == 1:
                student = hits[0]
            elif len(hits) > 1:
                problems.append(f"More than one student is called {r['name']}: add the CRN or roll number")
        if not student and not problems:
            problems.append("No student of your department matches this row")
        m = r["mentor"]
        if not m:
            problems.append("No mentor given")
        else:
            hits = [t for t in teachers if _key(t.teacher.teacher_id) == _key(m) or f",{m.strip().upper()}," in (t.teacher.old_ids or "")]
            hits = hits or [t for t in teachers if t.email.lower() == m.strip().lower()]
            hits = hits or [t for t in teachers if _person(t.name) == _person(m)]
            if len(hits) == 1:
                mentor = hits[0]
            elif len(hits) > 1:
                problems.append(f"More than one teacher matches “{m}”: use their staff ID")
            else:
                problems.append(f"“{m}” is not an active teacher of {dept.code}")
        if student and student[0].id in seen:
            problems.append(f"This student is already in row {seen[student[0].id]}")
        if student:
            seen.setdefault(student[0].id, r["n"])
        now = links.get(student[0].id) if student else None
        action = None if problems else "same" if now and now.mentor_id == mentor.id else "move" if now else "add"
        out.append({"n": r["n"], "given": {k: r[k] for k in ("crn", "urn", "roll", "email", "name", "mentor") if r[k]},
                    "student": {"id": student[0].id, "name": student[0].name, "roll_number": student[1].roll_number, "year": student[1].year, "section": student[1].section} if student else None,
                    "mentor": {"id": mentor.id, "name": mentor.name, "staff_id": mentor.teacher.teacher_id} if mentor else None,
                    "now": {"id": now.mentor_id, "name": names.get(now.mentor_id, "")} if now else None, "action": action, "problems": problems})
    return out


@router.post("/mentor-list/preview")
async def mentor_list_preview(file: UploadFile = File(...), hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    """Read an uploaded mentor list and show what would happen. Nothing changes until it is applied."""
    _, dept = hd
    data = await file.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "The file is too large (limit 5 MB).")
    rows, columns = read_mentor_list(file.filename or "", data)
    if not rows:
        raise HTTPException(422, "The file has column titles but no rows below them.")
    out = match_mentor_rows(db, dept, rows)
    return {"filename": (file.filename or "")[:200], "columns": columns, "rows": out,
            "summary": {"rows": len(out), "add": sum(r["action"] == "add" for r in out), "move": sum(r["action"] == "move" for r in out),
                        "same": sum(r["action"] == "same" for r in out), "problems": sum(bool(r["problems"]) for r in out)}}


class MentorListIn(BaseModel):
    pairs: list[dict[str, int]] = Field(min_length=1, max_length=3000)                # [{"student_id": .., "mentor_id": ..}]


@router.post("/mentor-list/apply")
def mentor_list_apply(body: MentorListIn, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    """Give each student to the mentor chosen in the preview. Every pair is checked again: both must be in the HOD's department."""
    hod, dept = hd
    studs = {u.id: u for u, _ in _students(db, dept.code)}
    groups: dict[int, dict[int, User]] = defaultdict(dict)
    for p in body.pairs:
        sid, mid = p.get("student_id"), p.get("mentor_id")
        if sid not in studs:
            raise HTTPException(404, "Some of these students are not in your department")
        if any(sid in g for g in groups.values()):
            raise HTTPException(422, f"{studs[sid].name} is given two mentors in this list")
        groups[mid][sid] = studs[sid]
    added = moved = 0
    for mid, rows in groups.items():
        a, m = _give(db, hod, dept, _dept_mentor(db, dept, mid), rows)
        added, moved = added + len(a), moved + len(m)
    org.audit(db, hod, "mentor.list", f"Mentor list: {added} added, {moved} moved", dept.code, mentors=len(groups), students=len(body.pairs))
    db.commit()
    return {"added": added, "moved": moved, "unchanged": len(body.pairs) - added - moved, "mentors": len(groups)}


@router.delete("/mentees/{student_id}", status_code=204)
def remove_mentee(student_id: int, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    u = db.get(User, student_id)
    l = db.get(MentorStudent, student_id)
    if not u or not u.student or u.student.branch != dept.code or not l:
        raise HTTPException(404, "This student of your department has no mentor")
    mentor, g = db.get(User, l.mentor_id), db.get(MentorGroup, l.group_id)
    db.delete(l)
    db.flush()
    if g and g.label == HOD_GROUP:
        _refresh_group(db, g)
    notify(db, [mentor.id], "mentor", f"{u.name} is no longer your mentee", f"Removed by {hod.name}, HOD of {dept.code}", "mentees")
    org.audit(db, hod, "mentor.remove", f"{u.name} from {mentor.name}", dept.code)
    db.commit()


# ---------------------------------------------------------------------------------- students and classes
@router.get("/students")
def students(hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    rows = _students(db, dept.code)
    att = reports.student_attendance(db)
    links = _mentor_links(db, [u.id for u, _ in rows])
    names = dict(db.execute(select(User.id, User.name).where(User.id.in_({l.mentor_id for l in links.values()} or {0}))).all())
    out = []
    for u, p in rows:
        a, l = att.get(u.id), links.get(u.id)
        out.append({"id": u.id, "name": u.name, "email": u.email, "roll_number": p.roll_number, "crn": p.crn, "urn": p.urn, "year": p.year, "section": p.section,
                    "subsection": p.subsection, "semester": p.semester, "has_avatar": bool(p.avatar_path),
                    "attendance": round(100 * a[0] / a[1], 1) if a else None, "mentor": {"id": l.mentor_id, "name": names.get(l.mentor_id, "")} if l else None})
    return {"department": dept.code, "min_percent": policy.get_policy(db)["attendance_min_percent"], "students": out}


class CorrectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int = Field(ge=1, le=6)
    section: str
    subsection: str | None = None
    semester: int | None = Field(default=None, ge=1, le=8)
    crn: str | None = None
    urn: str | None = None
    roll_number: str | None = None
    reason: str = Field(min_length=3, max_length=300)

    _ids = field_validator("section", "subsection", "crn", "urn", "roll_number")(_clean_id)

    @field_validator("section")
    @classmethod
    def _required(cls, v):
        if not v:
            raise ValueError("is required")
        return v


@router.put("/students/{student_id}")
def correct_student(student_id: int, body: CorrectionIn, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    """Correct a student's academic details. The department stays the same (moving a student to another department is a department change request), and the change is logged with its reason."""
    hod, dept = hd
    u = db.get(User, student_id)
    if not u or not u.student or u.student.branch != dept.code:
        raise HTTPException(404, "Student not found in your department")
    p = u.student
    fields = ("year", "section", "subsection", "semester", "crn", "urn", "roll_number")
    before = {f: getattr(p, f) for f in fields}
    p.year, p.section, p.subsection = body.year, body.section, body.subsection
    p.semester = body.semester if body.semester and (body.semester + 1) // 2 == body.year else None
    p.crn, p.urn = body.crn, body.urn
    if body.roll_number:
        p.roll_number = body.roll_number
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another student already has that CRN, URN or roll number in this class")
    changes = {f: [before[f], getattr(p, f)] for f in fields if before[f] != getattr(p, f)}
    if not changes:
        db.rollback()
        return {"changed": 0}
    org.audit(db, hod, "student.correct", f"{u.name} ({p.roll_number})", dept.code, reason=body.reason.strip(), changes=changes)
    link = db.get(MentorStudent, u.id)
    notify(db, [u.id], "profile", "Your academic details were updated", f"Updated by your HOD {hod.name}: {body.reason.strip()}", "profile")
    if link and link.mentor_id != hod.id:
        notify(db, [link.mentor_id], "profile", f"{u.name}'s details were corrected by the HOD", body.reason.strip(), "mentees")
    db.commit()
    if {"year", "section", "subsection"} & set(changes):                     # a different class: their college timetable follows
        from .deptchange import resync
        resync(db, u)
    return {"changed": len(changes)}


# ---------------------------------------------------------------------------------- leave approvals
@router.get("/leaves")
def leaves(status: str = Query("waiting", pattern="^(waiting|all|pending|verified|approved|declined)$"), hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    pol = policy.get_policy(db)
    _PROOF_DAYS[0] = pol["leave_proof_required_days"]
    rows = _dept_leaves(db, dept.code, limit=300)
    if status == "waiting":
        rows = [(l, u) for l, u in rows if l.status == "verified" or _escalated(l, pol)]
    elif status != "all":
        rows = [(l, u) for l, u in rows if l.status == status]
    mentors = dict(db.execute(select(User.id, User.name).where(User.id.in_({l.mentor_id for l, _ in rows} or {0}))).all())
    out = []
    for l, u in rows:
        d = leave_out(l, u)
        d.update(mentor=mentors.get(l.mentor_id, ""), escalated=_escalated(l, pol), can_decide=l.status == "verified" or _escalated(l, pol))
        out.append(d)
    return {"items": out, "mentor_max_days": pol["leave_mentor_max_days"], "escalate_days": pol["leave_escalate_days"]}


@router.post("/leaves/{lid}/decide")
def decide_leave(lid: int, body: DecisionIn, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    with one_at_a_time(f"leave:{lid}"):                                         # the same lock as the mentor's answer: one decision, however many clicks
        l = db.get(LeaveRequest, lid)
        u = l and db.get(User, l.student_id)
        if not l or not u or not u.student or u.student.branch != dept.code:
            raise HTTPException(404, "Leave request not found in your department")
        pol = policy.get_policy(db)
        if not (l.status == "verified" or _escalated(l, pol)):
            raise HTTPException(409, "This leave is with the mentor" if l.status == "pending" else f"This request was already {l.status}")
        if body.approve:
            check_proof(l, pol)
        l.status = "approved" if body.approve else "declined"
        l.decision_note, l.decided_at, l.decided_by = (body.note or "").strip() or None, now_utc(), hod.id
        notify(db, [l.student_id], "leave", f"Your leave was {l.status} by the HOD", f"{l.from_date} to {l.to_date}" + (f" · {l.decision_note}" if l.decision_note else ""), "leaves")
        if l.mentor_id != hod.id:
            notify(db, [l.mentor_id], "leave", f"HOD {l.status} {u.name}'s leave", f"{l.from_date} to {l.to_date}", "leaves")
        org.audit(db, hod, "leave.decide", f"{u.name}: {l.from_date} to {l.to_date}", dept.code, decision=l.status, note=l.decision_note or "")
        db.commit()
    return leave_out(l, u)


# ---------------------------------------------------------------------------------- notices to the department's teachers
@router.post("/notices", status_code=201)
async def send_notice(title: str = Form(..., min_length=1, max_length=200, pattern=HAS_TEXT), body: str = Form("", max_length=20000), priority: str = Form("normal", pattern="^(normal|important|urgent)$"),
                      requires_ack: bool = Form(False), to: str = Form("teachers", pattern="^(teachers|students|both)$"), year: int | None = Form(None, ge=1, le=6),
                      section: str = Form("", max_length=16), files: list[UploadFile] = File(default=[]), hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    """A notice from the HOD to the department's teachers, its students (all, or one year / section), or both, with up to 5 files."""
    hod, dept = hd
    teachers = [u for u in _teachers(db, dept.code) if u.id != hod.id] if to in ("teachers", "both") else []
    students = resolve_student_ids(db, AudienceFilter(branch=dept.code, year=year, section=section or None)) if to in ("students", "both") else []
    if to == "teachers" and not teachers:
        raise HTTPException(422, "Your department has no other teachers yet, so nobody would receive it.")
    if to == "students" and not students:
        raise HTTPException(422, "No students of your department match, so nobody would receive it.")
    if not teachers and not students:
        raise HTTPException(422, "Nobody would receive it.")
    if to != "teachers" and not body.strip():
        raise HTTPException(422, "Write a message for the students.")
    files = [f for f in files if f and f.filename]
    if len(files) > 5:
        raise HTTPException(422, "Attach at most 5 files.")
    saved = [await save_upload(f, "staffnotice") for f in files]
    out = {"teachers": len(teachers), "students": len(students)}
    if teachers:
        n = StaffNotice(sender_id=hod.id, title=title.strip(), body=body.strip(), links_json="[]", priority=priority, requires_ack=requires_ack, created_at=now_utc(),
                        audience_json=json.dumps({"scope": "teachers", "departments": [dept.code]}))
        db.add(n)
        db.flush()
        db.add_all(StaffNoticeFile(notice_id=n.id, stored_name=s.stored_name, original_name=s.original_name[:200], size=s.size) for s in saved)
        db.add_all(StaffNoticeRecipient(notice_id=n.id, user_id=u.id) for u in teachers)
        notify(db, [u.id for u in teachers], "notice", f"{'URGENT: ' if priority == 'urgent' else ''}Notice from your HOD: {n.title}", n.body[:200], "notices")
        out["id"] = n.id
    if students:
        aud = {"branch": dept.code, **({"year": year} if year else {}), **({"section": section.strip().upper()} if section.strip() else {})}
        a = announcements.send(db, hod, title, body, students, json.dumps(aud))
        for s in saved:
            name = s.stored_name
            if teachers:                                                          # the students get their own copy, so withdrawing one notice leaves the other's files
                name = f"{uuid.uuid4().hex}{Path(s.stored_name).suffix}"
                shutil.copyfile(config.UPLOAD_DIR / s.stored_name, config.UPLOAD_DIR / name)
            db.add(AnnouncementFile(announcement_id=a.id, stored_name=name, original_name=s.original_name[:200], size=s.size))
        out["announcement_id"] = a.id
    org.audit(db, hod, "hod.notice", title.strip(), dept.code, to=to, teachers=len(teachers), students=len(students), files=len(saved))
    db.commit()
    out["sent"] = len(teachers) + len(students)
    return out


@router.get("/notices")
def my_sent_notices(hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    """What the HOD sent: notices to teachers and notices to students, newest first, with how many have read each."""
    hod, _ = hd
    out = []
    for n in db.scalars(select(StaffNotice).where(StaffNotice.sender_id == hod.id).order_by(StaffNotice.id.desc()).limit(50)):
        rec = list(db.scalars(select(StaffNoticeRecipient).where(StaffNoticeRecipient.notice_id == n.id)))
        names = dict(db.execute(select(User.id, User.name).where(User.id.in_([r.user_id for r in rec] or [0]))).all())
        out.append({"id": n.id, "kind": "teachers", "not_read": sorted(names.get(r.user_id, "") for r in rec if not r.read_at), "to": "Teachers", "title": n.title, "body": n.body, "priority": n.priority, "requires_ack": n.requires_ack, "created_at": iso(n.created_at),
                    "sent": len(rec), "read": sum(1 for r in rec if r.read_at), "acked": sum(1 for r in rec if r.acked_at),
                    "files": [{"id": f.id, "name": f.original_name} for f in db.scalars(select(StaffNoticeFile).where(StaffNoticeFile.notice_id == n.id))]})
    rows = list(db.scalars(select(Announcement).where(Announcement.teacher_id == hod.id).order_by(Announcement.id.desc()).limit(50)))
    counts = announcements.read_counts(db, [a.id for a in rows])
    for a in rows:
        sent, read = counts.get(a.id, (0, 0))
        aud = json.loads(a.audience_json or "{}")
        to = " ".join(x for x in (aud.get("branch", ""), f"Year {aud['year']}" if aud.get("year") else "", f"Section {aud['section']}" if aud.get("section") else "") if x)
        out.append({"id": a.id, "kind": "students", "to": "Students" + (f" ({to})" if to else ""), "title": a.title, "body": a.body, "priority": "normal", "requires_ack": False,
                    "created_at": iso(a.created_at), "sent": sent, "read": read, "acked": 0, "not_read": [], "files": [{"id": f["id"], "name": f["name"]} for f in announcements._files(db, a.id)]})
    return sorted(out, key=lambda x: x["created_at"] or "", reverse=True)


@router.get("/notices/{nid}/recipients")
def notice_recipients(nid: int, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    """Who a notice to teachers reached, who has read it and who confirmed it (the HOD who sent it only)."""
    hod, _ = hd
    n = db.get(StaffNotice, nid)
    if not n or n.sender_id != hod.id:
        raise HTTPException(404, "Notice not found")
    rows = db.execute(select(User, StaffNoticeRecipient).join(StaffNoticeRecipient, StaffNoticeRecipient.user_id == User.id).where(StaffNoticeRecipient.notice_id == nid).order_by(User.name)).all()
    return {"title": n.title, "kind": "teachers", "requires_ack": n.requires_ack,
            "recipients": [{"name": u.name, "id_text": u.teacher.teacher_id if u.teacher else "", "group": u.teacher.department if u.teacher else "",
                            "read_at": iso(r.read_at), "acked_at": iso(r.acked_at)} for u, r in rows]}


@router.delete("/notices/{nid}", status_code=204)
def retract_notice(nid: int, kind: str = Query("teachers", pattern="^(teachers|students)$"), hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    if kind == "students":
        a = db.get(Announcement, nid)
        if not a or a.teacher_id != hod.id:
            raise HTTPException(404, "Notice not found")
        for f in db.scalars(select(AnnouncementFile).where(AnnouncementFile.announcement_id == nid)):
            (config.UPLOAD_DIR / f.stored_name).unlink(missing_ok=True)
        org.audit(db, hod, "hod.notice_retract", a.title, dept.code)
        db.delete(a)
        db.commit()
        return
    n = db.get(StaffNotice, nid)
    if not n or n.sender_id != hod.id:
        raise HTTPException(404, "Notice not found")
    for f in db.scalars(select(StaffNoticeFile).where(StaffNoticeFile.notice_id == nid)):
        (config.UPLOAD_DIR / f.stored_name).unlink(missing_ok=True)
    org.audit(db, hod, "hod.notice_retract", n.title, dept.code)
    db.delete(n)
    db.commit()


# ---------------------------------------------------------------------------------- the department's documents
def _doc_out(d: DeptDocument, names: dict) -> dict:
    return {"id": d.id, "title": d.title, "category": d.category, "name": d.original_name, "size": d.size, "created_at": iso(d.created_at), "by": names.get(d.uploader_id, "")}


@router.post("/documents", status_code=201)
async def add_document(title: str = Form(..., min_length=1, max_length=200, pattern=HAS_TEXT), category: str = Form("General"), file: UploadFile = File(...),
                       hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    if category not in DOC_CATEGORIES:
        raise HTTPException(422, f"Category must be one of {', '.join(DOC_CATEGORIES)}")
    s = await save_upload(file, "staffnotice")
    d = DeptDocument(department=dept.code, uploader_id=hod.id, title=title.strip(), category=category, stored_name=s.stored_name, original_name=s.original_name[:200], size=s.size, created_at=now_utc())
    db.add(d)
    db.flush()
    notify(db, [u.id for u in _teachers(db, dept.code) if u.id != hod.id], "notice", f"New in the {dept.code} documents: {d.title}", category, "deptdocs")
    org.audit(db, hod, "document.add", d.title, dept.code, file=d.original_name)
    db.commit()
    return _doc_out(d, {hod.id: hod.name})


@router.delete("/documents/{did}", status_code=204)
def delete_document(did: int, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    d = db.get(DeptDocument, did)
    if not d or d.department != dept.code:
        raise HTTPException(404, "Document not found")
    (config.UPLOAD_DIR / d.stored_name).unlink(missing_ok=True)
    org.audit(db, hod, "document.delete", d.title, dept.code)
    db.delete(d)
    db.commit()


def _my_dept(user: User) -> str:
    if user.role != "teacher" or not user.teacher:
        raise HTTPException(403, "Department documents are for the department's teachers")
    return user.teacher.department


@docs_router.get("")
def list_documents(user: User = Depends(current_user), db: Session = Depends(get_db)):
    code = _my_dept(user)
    docs = list(db.scalars(select(DeptDocument).where(DeptDocument.department == code).order_by(DeptDocument.id.desc())))
    names = dict(db.execute(select(User.id, User.name).where(User.id.in_({d.uploader_id for d in docs} or {0}))).all())
    is_hod = db.scalar(select(Department.id).where(Department.hod_user_id == user.id, Department.code == code)) is not None
    return {"department": code, "can_manage": is_hod, "categories": list(DOC_CATEGORIES), "items": [_doc_out(d, names) for d in docs]}


@docs_router.get("/{did}/file")
def document_file(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = db.get(DeptDocument, did)
    if not d or d.department != _my_dept(user):
        raise HTTPException(404, "Document not found")
    path = config.UPLOAD_DIR / d.stored_name
    if not path.is_file():
        raise HTTPException(404, "The file is no longer on the server")
    return FileResponse(path, filename=d.original_name)
