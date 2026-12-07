"""Events / meetings / holidays. A teacher creates them (optionally for an audience of students)."""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NonBlank
from ..deps import require_student, require_teacher
from ..models import Event, EventRecipient, User
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids
from ..services.validators import check_date, check_time

router = APIRouter(prefix="/api/events", tags=["events"])


class EventIn(BaseModel):
    title: NonBlank = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=3000)
    kind: str = "event"
    start_date: str
    end_date: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    location: str | None = Field(default=None, max_length=120)
    audience: AudienceFilter | None = None   # None = only visible to the teacher

    _d = field_validator("start_date", "end_date")(lambda v: check_date(v))
    _t = field_validator("start_time", "end_time")(lambda v: check_time(v))

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in ("event", "meeting", "holiday"):
            raise ValueError("must be event, meeting or holiday")
        return v

    @model_validator(mode="after")
    def _order(self):
        self.end_date = self.end_date or self.start_date
        if self.end_date < self.start_date:
            raise ValueError("end date cannot be before the start date")
        if self.start_time and self.end_time and self.start_date == self.end_date and self.end_time <= self.start_time:
            raise ValueError("end time must be after start time")
        return self


def _out(e: Event, teacher_name: str, recipients: int | None = None) -> dict:
    d = {"id": e.id, "title": e.title, "description": e.description, "kind": e.kind, "start_date": e.start_date, "end_date": e.end_date,
         "start_time": e.start_time, "end_time": e.end_time, "location": e.location, "teacher": teacher_name}
    if recipients is not None:
        d["recipients"] = recipients
    return d


@router.post("", status_code=201)
def create(body: EventIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    ids = []
    if body.audience is not None:
        ids = resolve_student_ids(db, body.audience)
        if not ids:
            raise HTTPException(422, "No students match this audience, so the event was not created")
    e = Event(teacher_id=teacher.id, title=body.title.strip(), description=body.description.strip(), kind=body.kind,
              start_date=body.start_date, end_date=body.end_date, start_time=body.start_time, end_time=body.end_time,
              location=(body.location or "").strip() or None,
              audience_json=body.audience.model_dump_json(exclude_defaults=True) if body.audience else "{}")
    db.add(e)
    db.flush()
    db.add_all(EventRecipient(event_id=e.id, student_id=i) for i in ids)
    if ids:
        notify(db, ids, "event", f"New {e.kind}: {e.title}", f"{e.start_date}" + (f" · {e.location}" if e.location else ""), "events")
    db.commit()
    return _out(e, teacher.name, len(ids))


@router.get("/sent")
def sent(teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    out = []
    for e in db.scalars(select(Event).where(Event.teacher_id == teacher.id).order_by(Event.start_date.desc(), Event.id.desc())):
        n = db.scalar(select(func.count()).select_from(EventRecipient).where(EventRecipient.event_id == e.id))
        out.append(_out(e, teacher.name, n))
    return out


@router.get("/mine")
def mine(student: User = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.execute(select(Event, User.name).join(User, User.id == Event.teacher_id).join(EventRecipient, EventRecipient.event_id == Event.id)
                      .where(EventRecipient.student_id == student.id).order_by(Event.start_date, Event.start_time)).all()
    return [_out(e, name) for e, name in rows]


@router.delete("/{eid}", status_code=204)
def delete(eid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    e = db.get(Event, eid)
    if not e or e.teacher_id != teacher.id:
        raise HTTPException(404, "Event not found")
    db.query(EventRecipient).filter(EventRecipient.event_id == eid).delete()
    db.delete(e)
    db.commit()
