"""Lesson plans / syllabus progress. Teachers keep a progress % per topic; students see progress per subject."""
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NonBlank
from ..deps import require_student, require_teacher
from ..models import LessonPlan, LessonPlanRecipient, User
from ..services.common import iso, now_utc
from ..services.targeting import AudienceFilter, resolve_student_ids

router = APIRouter(prefix="/api/lessonplans", tags=["lessonplans"])


class PlanIn(BaseModel):
    subject: NonBlank = Field(min_length=1, max_length=120)
    title: NonBlank = Field(min_length=1, max_length=200)
    class_label: str = Field(default="", max_length=80)
    progress: int = Field(default=0, ge=0, le=100)
    audience: AudienceFilter


class ProgressIn(BaseModel):
    progress: int = Field(ge=0, le=100)
    title: str | None = Field(default=None, min_length=1, max_length=200)


def _out(p: LessonPlan, teacher_name: str | None = None, students: int | None = None) -> dict:
    d = {"id": p.id, "subject": p.subject, "title": p.title, "class_label": p.class_label, "progress": p.progress, "updated_at": iso(p.updated_at)}
    if teacher_name is not None:
        d["teacher"] = teacher_name
    if students is not None:
        d["students"] = students
    return d


def _owned(db: Session, pid: int, teacher: User) -> LessonPlan:
    p = db.get(LessonPlan, pid)
    if not p or p.teacher_id != teacher.id:
        raise HTTPException(404, "Lesson plan not found")
    return p


@router.post("", status_code=201)
def create(body: PlanIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    ids = resolve_student_ids(db, body.audience)
    if not ids:
        raise HTTPException(422, "No students match this audience")
    p = LessonPlan(teacher_id=teacher.id, subject=body.subject.strip(), title=body.title.strip(), class_label=body.class_label.strip(),
                   progress=body.progress, audience_json=body.audience.model_dump_json(exclude_defaults=True))
    db.add(p)
    db.flush()
    db.add_all(LessonPlanRecipient(plan_id=p.id, student_id=i) for i in ids)
    db.commit()
    return _out(p, teacher.name, len(ids))


@router.get("/sent")
def sent(teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(LessonPlan).where(LessonPlan.teacher_id == teacher.id).order_by(LessonPlan.updated_at.desc(), LessonPlan.id.desc())):
        n = db.scalar(select(func.count()).select_from(LessonPlanRecipient).where(LessonPlanRecipient.plan_id == p.id))
        out.append(_out(p, teacher.name, n))
    return out


@router.put("/{pid}")
def update(pid: int, body: ProgressIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    p = _owned(db, pid, teacher)
    p.progress = body.progress
    if body.title:
        p.title = body.title.strip()
    p.updated_at = now_utc()
    db.commit()
    return _out(p, teacher.name)


@router.delete("/{pid}", status_code=204)
def delete(pid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    p = _owned(db, pid, teacher)
    db.query(LessonPlanRecipient).filter(LessonPlanRecipient.plan_id == pid).delete()
    db.delete(p)
    db.commit()


@router.get("/mine")
def mine(student: User = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.execute(select(LessonPlan, User.name).join(User, User.id == LessonPlan.teacher_id)
                      .join(LessonPlanRecipient, LessonPlanRecipient.plan_id == LessonPlan.id)
                      .where(LessonPlanRecipient.student_id == student.id).order_by(LessonPlan.subject, LessonPlan.id)).all()
    plans = [_out(p, name) for p, name in rows]
    by = defaultdict(list)
    for p in plans:
        by[p["subject"]].append(p["progress"])
    return {"plans": plans, "subjects": [{"subject": s, "progress": round(sum(v) / len(v)), "topics": len(v)} for s, v in by.items()]}
