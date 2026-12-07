"""Exams: a teacher schedules an exam for an audience, later enters marks; each student sees only their own result."""
import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NonBlank
from ..deps import require_student, require_teacher
from ..models import Exam, ExamRecipient, ExamResult, User
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids
from ..services.validators import check_date, check_time

router = APIRouter(prefix="/api/exams", tags=["exams"])


class ExamIn(BaseModel):
    name: NonBlank = Field(min_length=1, max_length=120)
    subject: NonBlank = Field(min_length=1, max_length=120)
    exam_date: str
    start: str
    end: str
    room: str | None = Field(default=None, max_length=64)
    max_marks: int = Field(default=100, ge=1, le=1000)
    min_marks: int = Field(default=35, ge=0, le=1000)
    audience: AudienceFilter

    _d = field_validator("exam_date")(lambda v: check_date(v, "exam_date"))
    _t = field_validator("start", "end")(lambda v: check_time(v))

    @model_validator(mode="after")
    def _ok(self):
        if self.end <= self.start:
            raise ValueError("end time must be after start time")
        if self.min_marks > self.max_marks:
            raise ValueError("pass marks cannot exceed maximum marks")
        return self


def _exam_out(e: Exam) -> dict:
    return {"id": e.id, "name": e.name, "subject": e.subject, "exam_date": e.exam_date, "start": e.start, "end": e.end,
            "room": e.room, "max_marks": e.max_marks, "min_marks": e.min_marks}


def _identity(u: User) -> dict:
    p = u.student
    return {"id": u.id, "name": u.name, "roll_number": p.roll_number, "urn": p.urn, "year": p.year, "branch": p.branch,
            "section": p.section, "subsection": p.subsection, "has_avatar": bool(p.avatar_path)}


def _owned(db: Session, eid: int, teacher: User) -> Exam:
    e = db.get(Exam, eid)
    if not e or e.teacher_id != teacher.id:
        raise HTTPException(404, "Exam not found")
    return e


@router.post("", status_code=201)
def create(body: ExamIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    ids = resolve_student_ids(db, body.audience)
    if not ids:
        raise HTTPException(422, "No students match this audience, so the exam was not scheduled")
    e = Exam(teacher_id=teacher.id, name=body.name.strip(), subject=body.subject.strip(), exam_date=body.exam_date, start=body.start,
             end=body.end, room=(body.room or "").strip() or None, max_marks=body.max_marks, min_marks=body.min_marks,
             audience_json=body.audience.model_dump_json(exclude_defaults=True))
    db.add(e)
    db.flush()
    db.add_all(ExamRecipient(exam_id=e.id, student_id=i) for i in ids)
    notify(db, ids, "exam", f"{e.name}: {e.subject}", f"{e.exam_date} {e.start}-{e.end}" + (f" · Room {e.room}" if e.room else ""), "exams")
    db.commit()
    return {**_exam_out(e), "recipients": len(ids)}


@router.get("/sent")
def sent(teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    out = []
    for e in db.scalars(select(Exam).where(Exam.teacher_id == teacher.id).order_by(Exam.exam_date.desc(), Exam.id.desc())):
        rec = db.scalar(select(func.count()).select_from(ExamRecipient).where(ExamRecipient.exam_id == e.id))
        done = db.scalar(select(func.count()).select_from(ExamResult).where(ExamResult.exam_id == e.id))
        out.append({**_exam_out(e), "recipients": rec, "results_entered": done, "audience": json.loads(e.audience_json)})
    return out


@router.get("/{eid}/sheet")
def sheet(eid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    e = _owned(db, eid, teacher)
    results = {r.student_id: r for r in db.scalars(select(ExamResult).where(ExamResult.exam_id == eid))}
    users = db.scalars(select(User).join(ExamRecipient, ExamRecipient.student_id == User.id).where(ExamRecipient.exam_id == eid)).all()
    rows = [{**_identity(u), "marks": results[u.id].marks if u.id in results else None, "absent": bool(u.id in results and results[u.id].absent)} for u in users]
    rows.sort(key=lambda r: (r["section"], r["roll_number"]))
    return {"exam": _exam_out(e), "rows": rows}


class ResultRow(BaseModel):
    student_id: int
    marks: float | None = Field(default=None, ge=0)
    absent: bool = False


class ResultsIn(BaseModel):
    rows: list[ResultRow] = Field(min_length=1, max_length=2000)


@router.put("/{eid}/results")
def save_results(eid: int, body: ResultsIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    e = _owned(db, eid, teacher)
    allowed = set(db.scalars(select(ExamRecipient.student_id).where(ExamRecipient.exam_id == eid)))
    for r in body.rows:
        if r.student_id not in allowed:
            raise HTTPException(422, "A result refers to a student who is not part of this exam. Nothing was saved.")
        if r.marks is not None and r.marks > e.max_marks:
            raise HTTPException(422, f"Marks cannot exceed the maximum ({e.max_marks}). Nothing was saved.")
    changed = []
    for r in body.rows:
        cur = db.get(ExamResult, (eid, r.student_id))
        marks = None if r.absent else r.marks
        if cur is None:
            db.add(ExamResult(exam_id=eid, student_id=r.student_id, marks=marks, absent=r.absent)); changed.append(r.student_id)
        elif (cur.marks, cur.absent) != (marks, r.absent):
            cur.marks, cur.absent = marks, r.absent; changed.append(r.student_id)
    notify(db, changed, "result", f"Result published: {e.name} · {e.subject}", "", "exams")
    db.commit()
    return {"saved": len(body.rows), "notified": len(changed)}


@router.delete("/{eid}", status_code=204)
def delete(eid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    e = _owned(db, eid, teacher)
    db.query(ExamResult).filter(ExamResult.exam_id == eid).delete()
    db.query(ExamRecipient).filter(ExamRecipient.exam_id == eid).delete()
    db.delete(e)
    db.commit()


@router.get("/mine")
def mine(student: User = Depends(require_student), db: Session = Depends(get_db)):
    """Only this student's exams and only this student's marks."""
    rows = db.execute(select(Exam, User.name).join(User, User.id == Exam.teacher_id)
                      .join(ExamRecipient, ExamRecipient.exam_id == Exam.id)
                      .where(ExamRecipient.student_id == student.id).order_by(Exam.exam_date, Exam.start)).all()
    res = {r.exam_id: r for r in db.scalars(select(ExamResult).where(ExamResult.student_id == student.id))}
    out = []
    for e, tname in rows:
        r = res.get(e.id)
        result = None if r is None else {"marks": r.marks, "absent": r.absent,
                                          "passed": (not r.absent and r.marks is not None and r.marks >= e.min_marks),
                                          "percent": None if r.marks is None else round(r.marks * 100 / e.max_marks, 1)}
        out.append({**_exam_out(e), "teacher": tname, "result": result, "upcoming": e.exam_date >= date.today().isoformat()})
    return out
