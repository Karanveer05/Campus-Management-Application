import math
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NonBlank
from ..deps import require_student, require_teacher
from ..models import AttendanceLog, AttendanceRecord, StudentProfile, User
from ..services.attendance_parser import parse_sheet
from ..services.common import now_utc, parse_json_field
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_students
from ..services.uploads import save_upload

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
DEFAULT_TARGET = 75


def _identity(u: User) -> dict:
    p = u.student
    return {"id": u.id, "name": u.name, "roll_number": p.roll_number, "crn": p.crn, "urn": p.urn,
            "year": p.year, "branch": p.branch, "section": p.section, "subsection": p.subsection}


def _pct(attended: int, total: int) -> float:
    return round(attended * 100 / total, 1) if total else 0.0


def _plan(attended: int, total: int, target: int) -> dict:
    """How many classes can still be skipped, or must be attended in a row, to stay at/above the target."""
    t = target / 100
    if total and attended / total >= t:
        return {"can_skip": max(0, math.floor(attended / t - total)), "must_attend": 0}
    if t >= 1:
        return {"can_skip": 0, "must_attend": None}
    return {"can_skip": 0, "must_attend": max(0, math.ceil((t * total - attended) / (1 - t)))}


# ------------------------------------------------------------ teacher: import
@router.post("/import/preview")
async def import_preview(file: UploadFile = File(...), mapping: str = Form(""), audience: str = Form(""),
                         teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Parse + match only. Nothing is saved until the teacher confirms via /import/commit."""
    stored = await save_upload(file, "attendance")
    try:
        override = {k: int(v) for k, v in parse_json_field(mapping, "mapping").items()} if mapping.strip() else None
        parsed = parse_sheet(stored.original_name, stored.path.read_bytes(), override)
    finally:
        stored.path.unlink(missing_ok=True)  # preview files are not kept

    scope = None
    if audience.strip():
        try:
            scope = AudienceFilter(**parse_json_field(audience, "audience"))
        except ValidationError as e:
            raise HTTPException(422, e.errors()[0]["msg"].replace("Value error, ", ""))
    students = resolve_students(db, scope or AudienceFilter(all_students=True))
    by = {"urn": {}, "crn": {}, "roll": {}, "name": {}}
    for u in students:
        p = u.student
        for key, val in (("urn", p.urn), ("crn", p.crn), ("roll", p.roll_number), ("name", u.name.strip().lower())):
            if val:
                by[key].setdefault(val.upper() if key != "name" else val, []).append(u)

    rows = []
    for r in parsed["rows"]:
        match, issues = None, list(r["issues"])
        for key, val in (("urn", r["urn"].upper()), ("crn", r["crn"].upper()), ("roll", r["roll"].upper()),
                         ("name", r["name"].strip().lower())):
            if not val:
                continue
            cands = by[key].get(val, [])
            if len(cands) == 1:
                match = cands[0]
                break
            if len(cands) > 1:
                issues.append(f"More than one student matches {key.upper()} '{val}'. Add the URN/CRN column or narrow the audience.")
                break
        if not match and not any("More than one" in i for i in issues):
            issues.append("Student not found")
        rows.append({**r, "student": _identity(match) if match else None, "issues": issues,
                     "ok": bool(match) and not issues})
    return {"header": parsed["header"], "mapping": parsed["mapping"], "rows": rows, "truncated": parsed["truncated"],
            "summary": {"total": len(rows), "ok": sum(r["ok"] for r in rows), "problems": sum(not r["ok"] for r in rows)}}


class CommitRow(BaseModel):
    student_id: int
    attended: int = Field(ge=0, le=5000)
    total: int = Field(ge=0, le=5000)


class CommitIn(BaseModel):
    subject: NonBlank = Field(min_length=1, max_length=120)
    rows: list[CommitRow] = Field(min_length=1, max_length=2000)

    @field_validator("subject")
    @classmethod
    def _s(cls, v):
        if not v.strip():
            raise ValueError("subject is required")
        return v.strip()


def _upsert(db: Session, teacher_id: int, student_id: int, subject: str) -> AttendanceRecord:
    rec = db.scalar(select(AttendanceRecord).where(
        AttendanceRecord.teacher_id == teacher_id, AttendanceRecord.student_id == student_id,
        func.lower(AttendanceRecord.subject) == subject.lower()))
    if not rec:
        rec = AttendanceRecord(teacher_id=teacher_id, student_id=student_id, subject=subject, attended=0, total=0)
        db.add(rec)
    return rec


@router.post("/import/commit")
def import_commit(body: CommitIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    ids = {r.student_id for r in body.rows}
    valid = set(db.scalars(select(User.id).where(User.id.in_(ids), User.role == "student")))
    unknown = ids - valid
    if unknown:
        raise HTTPException(422, f"{len(unknown)} row(s) refer to unknown students. Nothing was saved.")
    bad = [r.student_id for r in body.rows if r.attended > r.total]
    if bad:
        raise HTTPException(422, "Attended classes cannot exceed total classes. Nothing was saved.")
    today = date.today().isoformat()
    for r in body.rows:
        rec = _upsert(db, teacher.id, r.student_id, body.subject)
        rec.attended, rec.total, rec.updated_at = r.attended, r.total, now_utc()
        db.add(AttendanceLog(teacher_id=teacher.id, student_id=r.student_id, subject=body.subject,
                             on_date=today, present=None, source="import"))
    notify(db, valid, "attendance", f"Attendance updated: {body.subject}", "", "attendance")
    db.commit()
    return {"saved": len(body.rows)}


# --------------------------------------------------------- teacher: mark class
class MarkIn(BaseModel):
    subject: NonBlank = Field(min_length=1, max_length=120)
    on_date: date
    audience: AudienceFilter
    present_student_ids: list[int] = []
    late_student_ids: list[int] = []      # counted as attended
    halfday_student_ids: list[int] = []   # counted as attended


@router.post("/mark/roster")
def roster(body: AudienceFilter, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    return [_identity(u) for u in resolve_students(db, body)]


@router.post("/mark")
def mark_class(body: MarkIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Record one class: everyone in the audience gets total+1, those listed as present also get attended+1."""
    if body.on_date > date.today():
        raise HTTPException(422, "Cannot mark attendance for a future date")
    students = resolve_students(db, body.audience)
    if not students:
        raise HTTPException(422, "No students match this audience")
    roster_ids = {u.id for u in students}
    present, late, half = set(body.present_student_ids), set(body.late_student_ids), set(body.halfday_student_ids)
    if (present & late) or (present & half) or (late & half):
        raise HTTPException(422, "A student can have only one status for a class")
    attending = present | late | half
    if attending - roster_ids:
        raise HTTPException(422, "Some 'present' students are not in the selected audience")
    subject, day = body.subject.strip(), body.on_date.isoformat()
    already = db.scalar(select(func.count()).select_from(AttendanceLog).where(
        AttendanceLog.teacher_id == teacher.id, func.lower(AttendanceLog.subject) == subject.lower(),
        AttendanceLog.on_date == day, AttendanceLog.student_id.in_(roster_ids), AttendanceLog.source == "mark"))
    if already:
        raise HTTPException(409, f"Attendance for {subject} on {day} was already marked for some of these students")
    status_of = lambda uid: 'present' if uid in present else 'late' if uid in late else 'halfday' if uid in half else 'absent'
    for u in students:
        rec = _upsert(db, teacher.id, u.id, subject)
        rec.total += 1
        rec.attended += 1 if u.id in attending else 0
        rec.updated_at = now_utc()
        db.add(AttendanceLog(teacher_id=teacher.id, student_id=u.id, subject=subject, on_date=day,
                             present=u.id in attending, source="mark", status=status_of(u.id)))
    notify(db, roster_ids, "attendance", f"Attendance marked: {subject}", day, "attendance")
    db.commit()
    return {"students": len(students), "present": len(present), "late": len(late), "halfday": len(half),
            "absent": len(students) - len(attending)}


@router.get("/low")
def low_attendance(subject: str | None = None, threshold: int = Query(DEFAULT_TARGET, ge=1, le=100),
                   teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    q = select(AttendanceRecord, User).join(User, User.id == AttendanceRecord.student_id).where(
        AttendanceRecord.teacher_id == teacher.id, AttendanceRecord.total > 0)
    if subject:
        q = q.where(func.lower(AttendanceRecord.subject) == subject.strip().lower())
    out = []
    for rec, u in db.execute(q):
        pct = _pct(rec.attended, rec.total)
        if pct < threshold:
            out.append({**_identity(u), "subject": rec.subject, "attended": rec.attended, "total": rec.total, "percent": pct})
    return sorted(out, key=lambda r: r["percent"])


@router.get("/subjects")
def my_subjects(teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    return sorted(set(db.scalars(select(AttendanceRecord.subject).where(AttendanceRecord.teacher_id == teacher.id))))


# ------------------------------------------------------------------ student
@router.get("/me")
def my_attendance(target: int = Query(DEFAULT_TARGET, ge=1, le=100),
                  student: User = Depends(require_student), db: Session = Depends(get_db)):
    """A student only ever receives rows where student_id is their own authenticated id."""
    recs = db.execute(select(AttendanceRecord, User.name).join(User, User.id == AttendanceRecord.teacher_id)
                      .where(AttendanceRecord.student_id == student.id).order_by(AttendanceRecord.subject)).all()
    subjects, att, tot = [], 0, 0
    for r, tname in recs:
        att, tot = att + r.attended, tot + r.total
        subjects.append({"subject": r.subject, "teacher": tname, "attended": r.attended, "total": r.total,
                         "percent": _pct(r.attended, r.total), "below_target": bool(r.total) and _pct(r.attended, r.total) < target,
                         **_plan(r.attended, r.total, target)})
    history = db.scalars(select(AttendanceLog).where(AttendanceLog.student_id == student.id,
                                                     AttendanceLog.source == "mark").order_by(AttendanceLog.id.desc()).limit(900))
    return {"target": target, "overall": {"attended": att, "total": tot, "percent": _pct(att, tot)},
            "subjects": subjects,
            "history": [{"subject": h.subject, "date": h.on_date, "present": h.present, "status": h.status} for h in history]}
