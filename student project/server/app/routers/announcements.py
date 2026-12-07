"""Notices to students (the Notice Board): a teacher or HOD sends them, with files if they like; the sender sees who has read each one."""
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..schemas import NonBlank
from ..deps import current_user, require_student, require_teacher
from ..models import Announcement, AnnouncementFile, AnnouncementRecipient, StudentProfile, User
from ..services.common import iso, now_utc
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids

router = APIRouter(prefix="/api/announcements", tags=["announcements"])


class AnnouncementIn(BaseModel):
    title: NonBlank = Field(min_length=1, max_length=200)
    body: NonBlank = Field(min_length=1, max_length=5000)
    audience: AudienceFilter


def _files(db: Session, aid: int) -> list[dict]:
    return [{"id": f.id, "name": f.original_name, "size": f.size} for f in db.scalars(select(AnnouncementFile).where(AnnouncementFile.announcement_id == aid))]


def _out(db: Session, a: Announcement, teacher_name: str, count: int | None = None, read: int | None = None) -> dict:
    d = {"id": a.id, "title": a.title, "body": a.body, "teacher": teacher_name, "created_at": iso(a.created_at), "files": _files(db, a.id)}
    if count is not None:
        d.update(audience=json.loads(a.audience_json), recipients=count, read=read or 0)
    return d


def send(db: Session, teacher: User, title: str, body: str, ids: list[int], audience_json: str) -> Announcement:
    """Make the notice and its recipients and tell them; the caller adds files and commits."""
    a = Announcement(teacher_id=teacher.id, title=title.strip(), body=body.strip(), audience_json=audience_json)
    db.add(a)
    db.flush()
    db.add_all(AnnouncementRecipient(announcement_id=a.id, student_id=i) for i in ids)
    notify(db, ids, "announcement", f"{teacher.name}: {a.title}", a.body[:200], "announcements")
    return a


@router.post("", status_code=201)
def create(body: AnnouncementIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    ids = resolve_student_ids(db, body.audience)
    if not ids:
        raise HTTPException(422, "No students match this audience, so nothing was sent")
    a = send(db, teacher, body.title, body.body, ids, body.audience.model_dump_json(exclude_defaults=True))
    db.commit()
    return _out(db, a, teacher.name, len(ids))


def read_counts(db: Session, ids: list[int]) -> dict[int, tuple[int, int]]:
    rows = db.execute(select(AnnouncementRecipient.announcement_id, func.count(), func.count(AnnouncementRecipient.read_at))
                      .where(AnnouncementRecipient.announcement_id.in_(ids or [0])).group_by(AnnouncementRecipient.announcement_id)).all()
    return {aid: (n, r) for aid, n, r in rows}


@router.get("/sent")
def sent(teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    rows = db.scalars(select(Announcement).where(Announcement.teacher_id == teacher.id).order_by(Announcement.id.desc()).limit(50)).all()
    counts = read_counts(db, [a.id for a in rows])
    return [_out(db, a, teacher.name, *counts.get(a.id, (0, 0))) for a in rows]


@router.get("/mine")
def mine(student: User = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.execute(select(Announcement, User.name, AnnouncementRecipient).join(User, User.id == Announcement.teacher_id)
                      .join(AnnouncementRecipient, AnnouncementRecipient.announcement_id == Announcement.id)
                      .where(AnnouncementRecipient.student_id == student.id)
                      .order_by(Announcement.id.desc()).limit(50)).all()
    out = [_out(db, a, name) | {"new": rec.read_at is None} for a, name, rec in rows]
    now = now_utc()
    for _, _, rec in rows:                                                       # opening the Notice Board counts as seeing them
        if rec.read_at is None:
            rec.read_at = now
    db.commit()
    return out


@router.get("/{aid}/recipients")
def recipients(aid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Who the notice went to, and who has seen it (the sender only)."""
    a = db.get(Announcement, aid)
    if not a or a.teacher_id != teacher.id:
        raise HTTPException(404, "Notice not found")
    rows = db.execute(select(User, StudentProfile, AnnouncementRecipient).join(AnnouncementRecipient, AnnouncementRecipient.student_id == User.id)
                      .join(StudentProfile, StudentProfile.user_id == User.id).where(AnnouncementRecipient.announcement_id == aid)
                      .order_by(StudentProfile.branch, StudentProfile.year, StudentProfile.section, StudentProfile.roll_number)).all()
    return {"title": a.title, "kind": "students", "requires_ack": False,
            "recipients": [{"name": u.name, "id_text": p.roll_number, "group": f"{p.branch} Y{p.year} {p.section}", "read_at": iso(r.read_at), "acked_at": None} for u, p, r in rows]}


@router.get("/files/{fid}")
def file(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = db.get(AnnouncementFile, fid)
    a = f and db.get(Announcement, f.announcement_id)
    if not a or not (a.teacher_id == user.id or db.get(AnnouncementRecipient, (a.id, user.id))):
        raise HTTPException(404, "File not found")
    path = config.UPLOAD_DIR / f.stored_name
    if not path.is_file():
        raise HTTPException(404, "The file is no longer on the server")
    return FileResponse(path, filename=f.original_name)
