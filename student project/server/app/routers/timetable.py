import re

from starlette.concurrency import run_in_threadpool

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NonBlank
from ..deps import current_user
from ..models import TimetableEntry, User
from ..services import timetable_reader
from ..services.schedule import current_and_next

router = APIRouter(prefix="/api/timetable", tags=["timetable"])
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class EntryIn(BaseModel):
    day: int = Field(ge=0, le=6)
    start: str
    end: str
    subject: NonBlank = Field(min_length=1, max_length=120)
    kind: str = "lecture"
    room: str | None = Field(default=None, max_length=64)
    teacher_name: str | None = Field(default=None, max_length=120)
    class_label: str | None = Field(default=None, max_length=80)

    @field_validator("start", "end")
    @classmethod
    def _time(cls, v):
        if not _HHMM.match(v):
            raise ValueError("must be HH:MM (24-hour)")
        return v

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in ("lecture", "lab", "break", "free"):
            raise ValueError("must be lecture, lab, break or free")
        return v

    @field_validator("subject", "room", "teacher_name", "class_label")
    @classmethod
    def _strip(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @model_validator(mode="after")
    def _order(self):
        if self.end <= self.start:
            raise ValueError("end time must be after start time")
        if not self.subject:
            raise ValueError("subject is required")
        return self


def _out(e: TimetableEntry) -> dict:
    return {"id": e.id, "day": e.day, "start": e.start, "end": e.end, "subject": e.subject, "kind": e.kind,
            "room": e.room, "teacher_name": e.teacher_name, "class_label": e.class_label, "source": e.source}


def _mine(db: Session, user: User) -> list[TimetableEntry]:
    return list(db.scalars(select(TimetableEntry).where(TimetableEntry.owner_id == user.id)
                           .order_by(TimetableEntry.day, TimetableEntry.start)))


def _check_overlap(entries, body: EntryIn, ignore_id: int | None = None):
    for e in entries:
        if e.id != ignore_id and e.day == body.day and body.start < e.end and e.start < body.end:
            raise HTTPException(409, f"Overlaps with {e.subject} ({e.start}-{e.end}) on the same day")


@router.get("")
def list_entries(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_out(e) for e in _mine(db, user)]


@router.post("/upload")
async def upload(file: UploadFile = File(...), user: User = Depends(current_user)):
    """Read a timetable out of a PDF, Word, Excel file or a photo. Returns a DRAFT to check; nothing is saved here."""
    data = await file.read(timetable_reader.MAX_BYTES + 1)
    try:
        entries, notes = await run_in_threadpool(timetable_reader.read_timetable, file.filename or "", data)
    except timetable_reader.ReadError as e:
        raise HTTPException(422, str(e))
    return {"entries": entries, "notes": notes}


class BulkIn(BaseModel):
    entries: list[EntryIn] = Field(min_length=1, max_length=80)
    replace_all: bool = False


@router.post("/bulk", status_code=201)
def bulk(body: BulkIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Save a checked draft (from an upload). With replace_all the person's whole current timetable is replaced."""
    if body.replace_all:
        db.execute(delete(TimetableEntry).where(TimetableEntry.owner_id == user.id))
        db.flush()
    have = _mine(db, user)
    for i, e in enumerate(body.entries):
        _check_overlap(have, e, ignore_id=-1)               # rows added in this loop have no id yet
        row = TimetableEntry(owner_id=user.id, source="upload", **e.model_dump())
        have.append(row)
        db.add(row)
    db.commit()
    return [_out(e) for e in _mine(db, user)]


@router.post("", status_code=201)
def add_entry(body: EntryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_overlap(_mine(db, user), body)
    e = TimetableEntry(owner_id=user.id, **body.model_dump())
    db.add(e)
    db.commit()
    return _out(e)


@router.put("/{entry_id}")
def update_entry(entry_id: int, body: EntryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    e = db.get(TimetableEntry, entry_id)
    if not e or e.owner_id != user.id:
        raise HTTPException(404, "Timetable entry not found")
    _check_overlap(_mine(db, user), body, ignore_id=e.id)
    for k, v in body.model_dump().items():
        setattr(e, k, v)
    e.source, e.import_id = "manual", None                       # edited by hand: from now on it is yours, and a later import will ask before replacing it
    db.commit()
    return _out(e)


@router.delete("/{entry_id}", status_code=204)
def delete_entry(entry_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    e = db.get(TimetableEntry, entry_id)
    if not e or e.owner_id != user.id:
        raise HTTPException(404, "Timetable entry not found")
    db.delete(e)
    db.commit()


@router.get("/now")
def now_view(day: int = Query(ge=0, le=6), time: str = Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$"),
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Current/next class. The browser passes its own local day (0=Mon) and HH:MM so time zones are right."""
    return current_and_next(_mine(db, user), day, time)
