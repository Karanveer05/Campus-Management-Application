import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..schemas import HAS_TEXT
from ..deps import current_user, require_student, require_teacher
from ..models import Assignment, AssignmentRecipient, AssignmentSubmission, User
from ..services.common import iso, now_utc, parse_client_dt, parse_json_field
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids
from ..services.uploads import save_upload

router = APIRouter(prefix="/api/assignments", tags=["assignments"])


def _status(sub: AssignmentSubmission | None, due, now) -> str:
    if sub is None:
        return "overdue" if now > due else "pending"
    if sub.reviewed_at:
        return "reviewed"
    return "late" if sub.is_late else "submitted"


def _sub_out(s: AssignmentSubmission | None) -> dict | None:
    if not s:
        return None
    return {"id": s.id, "text": s.text, "file_name": s.file_name, "submitted_at": iso(s.submitted_at),
            "is_late": s.is_late, "marks": s.marks, "feedback": s.feedback, "reviewed_at": iso(s.reviewed_at)}


def _assignment_out(a: Assignment, teacher_name: str) -> dict:
    return {"id": a.id, "title": a.title, "subject": a.subject, "description": a.description, "teacher": teacher_name,
            "due_at": iso(a.due_at), "max_marks": a.max_marks, "allow_resubmit": a.allow_resubmit,
            "file_name": a.file_name, "created_at": iso(a.created_at)}


# ------------------------------------------------------------------ teacher
@router.post("", status_code=201)
async def create(title: str = Form(..., min_length=1, max_length=200, pattern=HAS_TEXT), subject: str = Form(..., min_length=1, max_length=120, pattern=HAS_TEXT),
                 description: str = Form("", max_length=10000), due_at: str = Form(...),
                 max_marks: int | None = Form(None, ge=1, le=1000), allow_resubmit: bool = Form(True),
                 audience: str = Form(...), file: UploadFile | None = File(None),
                 teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    try:
        flt = AudienceFilter(**parse_json_field(audience, "audience"))
    except ValidationError as e:
        raise HTTPException(422, e.errors()[0]["msg"].replace("Value error, ", ""))
    due = parse_client_dt(due_at)
    if due <= now_utc():
        raise HTTPException(422, "Due date must be in the future")
    ids = resolve_student_ids(db, flt)
    if not ids:
        raise HTTPException(422, "No students match this audience, so the assignment was not published")
    stored = await save_upload(file, "assignment") if file and file.filename else None
    a = Assignment(teacher_id=teacher.id, title=title.strip(), subject=subject.strip(), description=description.strip(),
                   due_at=due, max_marks=max_marks, allow_resubmit=allow_resubmit,
                   audience_json=flt.model_dump_json(exclude_defaults=True),
                   file_name=stored.original_name if stored else None, file_stored=stored.stored_name if stored else None)
    db.add(a)
    db.flush()
    db.add_all(AssignmentRecipient(assignment_id=a.id, student_id=i) for i in ids)
    notify(db, ids, "assignment", f"New assignment: {a.title}", f"{a.subject} - due {a.due_at:%d %b %H:%M} UTC", "assignments")
    db.commit()
    return {**_assignment_out(a, teacher.name), "recipients": len(ids)}


@router.get("/sent")
def sent(teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    out = []
    for a in db.scalars(select(Assignment).where(Assignment.teacher_id == teacher.id).order_by(Assignment.id.desc())):
        rec = db.scalar(select(func.count()).select_from(AssignmentRecipient).where(AssignmentRecipient.assignment_id == a.id))
        subs = db.scalar(select(func.count()).select_from(AssignmentSubmission).where(AssignmentSubmission.assignment_id == a.id))
        out.append({**_assignment_out(a, teacher.name), "recipients": rec, "submitted": subs, "audience": json.loads(a.audience_json)})
    return out


def _owned(db: Session, aid: int, teacher: User) -> Assignment:
    a = db.get(Assignment, aid)
    if not a or a.teacher_id != teacher.id:  # 404 (not 403) so other teachers' IDs aren't confirmable
        raise HTTPException(404, "Assignment not found")
    return a


@router.get("/{aid}/submissions")
def submissions(aid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    a = _owned(db, aid, teacher)
    now = now_utc()
    subs = {s.student_id: s for s in db.scalars(select(AssignmentSubmission).where(AssignmentSubmission.assignment_id == aid))}
    rows = db.scalars(select(User).join(AssignmentRecipient, AssignmentRecipient.student_id == User.id)
                      .where(AssignmentRecipient.assignment_id == aid)).all()
    out = []
    for u in rows:
        s = subs.get(u.id)
        p = u.student
        out.append({"student": {"id": u.id, "name": u.name, "roll_number": p.roll_number, "crn": p.crn, "urn": p.urn,
                                "year": p.year, "branch": p.branch, "section": p.section, "subsection": p.subsection},
                    "status": _status(s, a.due_at, now), "submission": _sub_out(s)})
    out.sort(key=lambda r: (r["student"]["section"], r["student"]["roll_number"]))
    return {"assignment": _assignment_out(a, teacher.name), "items": out}


class GradeIn(BaseModel):
    marks: int | None = Field(default=None, ge=0, le=1000)
    feedback: str | None = Field(default=None, max_length=5000)


@router.put("/submissions/{sid}/grade")
def grade(sid: int, body: GradeIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    s = db.get(AssignmentSubmission, sid)
    a = db.get(Assignment, s.assignment_id) if s else None
    if not s or a.teacher_id != teacher.id:
        raise HTTPException(404, "Submission not found")
    if body.marks is not None and a.max_marks is not None and body.marks > a.max_marks:
        raise HTTPException(422, f"Marks cannot exceed the maximum ({a.max_marks})")
    s.marks, s.feedback, s.reviewed_at = body.marks, body.feedback, now_utc()
    notify(db, [s.student_id], "grade", f"Reviewed: {a.title}",
           f"Marks: {body.marks}" if body.marks is not None else "Your submission was reviewed", "assignments")
    db.commit()
    return _sub_out(s)


# ------------------------------------------------------------------ student
@router.get("/mine")
def mine(student: User = Depends(require_student), db: Session = Depends(get_db)):
    now = now_utc()
    rows = db.execute(select(Assignment, User.name).join(User, User.id == Assignment.teacher_id)
                      .join(AssignmentRecipient, AssignmentRecipient.assignment_id == Assignment.id)
                      .where(AssignmentRecipient.student_id == student.id).order_by(Assignment.due_at)).all()
    subs = {s.assignment_id: s for s in db.scalars(
        select(AssignmentSubmission).where(AssignmentSubmission.student_id == student.id))}
    return [{**_assignment_out(a, tname), "status": _status(subs.get(a.id), a.due_at, now),
             "submission": _sub_out(subs.get(a.id))} for a, tname in rows]


@router.post("/{aid}/submit")
async def submit(aid: int, text: str = Form("", max_length=20000), file: UploadFile | None = File(None),
                 student: User = Depends(require_student), db: Session = Depends(get_db)):
    a = db.get(Assignment, aid)
    is_recipient = a and db.get(AssignmentRecipient, (aid, student.id))
    if not is_recipient:  # same response whether it doesn't exist or belongs to someone else
        raise HTTPException(404, "Assignment not found")
    existing = db.scalar(select(AssignmentSubmission).where(
        AssignmentSubmission.assignment_id == aid, AssignmentSubmission.student_id == student.id))
    if existing and not a.allow_resubmit:
        raise HTTPException(409, "You have already submitted and this assignment does not allow resubmission")
    has_file = bool(file and file.filename)
    if not text.strip() and not has_file and not (existing and existing.file_stored):
        raise HTTPException(422, "Add a text answer or attach a file before submitting")
    stored = await save_upload(file, "assignment") if has_file else None
    now = now_utc()
    if existing:
        existing.text = text.strip()
        if stored:
            existing.file_name, existing.file_stored = stored.original_name, stored.stored_name
        existing.submitted_at, existing.is_late = now, now > a.due_at
        existing.marks = existing.feedback = existing.reviewed_at = None  # a resubmission needs a fresh review
        sub = existing
    else:
        sub = AssignmentSubmission(assignment_id=aid, student_id=student.id, text=text.strip(), submitted_at=now,
                                   is_late=now > a.due_at, file_name=stored.original_name if stored else None,
                                   file_stored=stored.stored_name if stored else None)
        db.add(sub)
    notify(db, [a.teacher_id], "submission", f"{student.name} submitted {a.title}",
           "Late submission" if sub.is_late else "", "assignments")
    db.commit()
    return {"status": _status(sub, a.due_at, now), "submission": _sub_out(sub)}


# -------------------------------------------------------------------- files
def _send(stored: str, name: str):
    path = config.UPLOAD_DIR / stored
    if not path.is_file():
        raise HTTPException(404, "File is no longer available")
    return FileResponse(path, filename=name)


@router.get("/{aid}/file")
def assignment_file(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Assignment, aid)
    allowed = a and a.file_stored and (a.teacher_id == user.id or (
        user.role == "student" and db.get(AssignmentRecipient, (aid, user.id))))
    if not allowed:
        raise HTTPException(404, "File not found")
    return _send(a.file_stored, a.file_name)


@router.get("/submissions/{sid}/file")
def submission_file(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(AssignmentSubmission, sid)
    a = db.get(Assignment, s.assignment_id) if s else None
    allowed = s and s.file_stored and (s.student_id == user.id or a.teacher_id == user.id)
    if not allowed:
        raise HTTPException(404, "File not found")
    return _send(s.file_stored, s.file_name)
