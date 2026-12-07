"""Leave requests: a student asks and their mentor teacher answers. A leave longer than the college allows a mentor to approve alone is only verified by
the mentor, and the HOD of the student's department gives the final answer (see routers/hod.py)."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..deps import current_user, require_student, require_teacher
from ..models import Department, LeaveFile, LeaveRequest, MentorStudent, User
from ..services import policy
from ..services.common import iso, now_utc, one_at_a_time
from ..services.notify import notify
from ..services.uploads import save_upload
from ..services.validators import check_date

router = APIRouter(prefix="/api/leaves", tags=["leaves"])
KINDS = ("Medical", "Casual", "Emergency", "Other")
_PROOF_DAYS = [3]                                     # the latest leave_proof_required_days, for the "needs a document" flag on each request (refreshed on every request below)


class LeaveIn(BaseModel):
    kind: str
    from_date: str
    to_date: str
    reason: str = Field(default="", max_length=1000)

    _d = field_validator("from_date", "to_date")(lambda v: check_date(v))

    @field_validator("kind")
    @classmethod
    def _k(cls, v):
        if v not in KINDS:
            raise ValueError(f"must be one of {', '.join(KINDS)}")
        return v

    @model_validator(mode="after")
    def _ok(self):
        a, b = date.fromisoformat(self.from_date), date.fromisoformat(self.to_date)
        if b < a:
            raise ValueError("the last day cannot be before the first day")
        if (b - a).days > 60:
            raise ValueError("a single request can cover at most 60 days")
        if a < date.today() - timedelta(days=7):
            raise ValueError("leave cannot start more than a week in the past")
        return self


def leave_days(l: LeaveRequest) -> int:
    return (date.fromisoformat(l.to_date) - date.fromisoformat(l.from_date)).days + 1


def needs_proof(l: LeaveRequest, pol: dict) -> bool:
    """The college rule: a medical leave, or one of leave_proof_required_days or more, needs a document from the student before it can be approved."""
    return l.kind == "Medical" or leave_days(l) >= pol["leave_proof_required_days"]


def check_proof(l: LeaveRequest, pol: dict) -> None:
    if needs_proof(l, pol) and not any(f.added_as == "student" for f in l.files):
        raise HTTPException(409, f"This leave needs a document from the student (a medical leave, or {pol['leave_proof_required_days']} days or more) before it can be approved. "
                                 "Ask them to add it with “+ File”, or decline it.")


def hod_for(db: Session, student: User) -> User | None:
    """The HOD of the student's department, if it has one."""
    hid = db.scalar(select(Department.hod_user_id).where(Department.code == (student.student.branch if student.student else "")))
    return db.get(User, hid) if hid else None


def needs_hod(db: Session, l: LeaveRequest, student: User) -> User | None:
    """The HOD who must give the final answer on this leave, or None when the mentor's answer is final (a short leave, no HOD, or the mentor is the HOD)."""
    hod = hod_for(db, student)
    if not hod or not hod.is_active or hod.id == l.mentor_id:
        return None
    return hod if leave_days(l) > policy.get_policy(db)["leave_mentor_max_days"] else None


def _out(l: LeaveRequest, student: User | None = None) -> dict:
    d = {"id": l.id, "kind": l.kind, "from_date": l.from_date, "to_date": l.to_date, "reason": l.reason, "status": l.status,
         "decision_note": l.decision_note, "mentor_note": l.mentor_note, "verified_at": iso(l.verified_at), "created_at": iso(l.created_at), "decided_at": iso(l.decided_at),
         "days": leave_days(l), "needs_proof": l.kind == "Medical" or leave_days(l) >= _PROOF_DAYS[0], "files": [{"id": f.id, "name": f.original_name, "size": f.size, "by": f.added_as} for f in l.files]}
    if student is not None:
        p = student.student
        d["student"] = {"id": student.id, "name": student.name, "urn": p.urn, "year": p.year, "branch": p.branch, "section": p.section,
                        "has_avatar": bool(p.avatar_path)}
    return d


@router.post("", status_code=201)
def apply(body: LeaveIn, student: User = Depends(require_student), db: Session = Depends(get_db)):
    link = db.get(MentorStudent, student.id)
    if not link:
        raise HTTPException(409, "You do not have a mentor teacher yet, so there is nobody to approve a leave. Ask your teacher to add you to their mentee group.")
    with one_at_a_time(f"leave-apply:{student.id}"):                    # a double click on "Send": the second one finds the first and is refused
        clash = db.scalar(select(LeaveRequest.id).where(LeaveRequest.student_id == student.id, LeaveRequest.status != "declined",
                                                        LeaveRequest.from_date <= body.to_date, LeaveRequest.to_date >= body.from_date))
        if clash:
            raise HTTPException(409, "You already have a leave request that overlaps these dates")
        l = LeaveRequest(student_id=student.id, mentor_id=link.mentor_id, kind=body.kind, from_date=body.from_date, to_date=body.to_date,
                         reason=body.reason.strip())
        db.add(l)
        notify(db, [link.mentor_id], "leave", f"Leave request from {student.name}", f"{body.kind} · {body.from_date} to {body.to_date}", "leaves")
        db.commit()
    return _out(l)


@router.get("/mine")
def mine(student: User = Depends(require_student), db: Session = Depends(get_db)):
    _PROOF_DAYS[0] = policy.get_policy(db)["leave_proof_required_days"]
    return [_out(l) for l in db.scalars(select(LeaveRequest).where(LeaveRequest.student_id == student.id).order_by(LeaveRequest.id.desc()))]


@router.delete("/{lid}", status_code=204)
def cancel(lid: int, student: User = Depends(require_student), db: Session = Depends(get_db)):
    with one_at_a_time(f"leave:{lid}"):                              # not while the mentor is approving it
        l = db.get(LeaveRequest, lid)
        if not l or l.student_id != student.id:
            raise HTTPException(404, "Leave request not found")
        if l.status not in ("pending", "verified"):
            raise HTTPException(409, "Only a request that has not been answered yet can be cancelled")
        db.delete(l)
        db.commit()


@router.get("/inbox")
def inbox(status: str = "all", mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    _PROOF_DAYS[0] = policy.get_policy(db)["leave_proof_required_days"]
    q = select(LeaveRequest, User).join(User, User.id == LeaveRequest.student_id).where(LeaveRequest.mentor_id == mentor.id)
    if status in ("pending", "verified", "approved", "declined"):
        q = q.where(LeaveRequest.status == status)
    return [_out(l, u) for l, u in db.execute(q.order_by(LeaveRequest.status.desc(), LeaveRequest.id.desc()).limit(200))]


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=300)


@router.post("/{lid}/decide")
def decide(lid: int, body: DecisionIn, mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    with one_at_a_time(f"leave:{lid}"):                              # a double click on Approve: the second sees "already approved"
        l = db.get(LeaveRequest, lid)
        if not l or l.mentor_id != mentor.id:
            raise HTTPException(404, "Leave request not found")
        if l.status != "pending":
            raise HTTPException(409, f"This request was already {l.status}")
        student = db.get(User, l.student_id)
        if body.approve:
            check_proof(l, policy.get_policy(db))
        hod = needs_hod(db, l, student) if body.approve else None
        note = (body.note or "").strip() or None
        if hod:                                                         # too long for the mentor alone: verified, and the HOD answers
            l.status, l.mentor_note, l.verified_at = "verified", note, now_utc()
            notify(db, [l.student_id], "leave", "Your leave was verified by your mentor", f"{l.from_date} to {l.to_date} · now waiting for the HOD", "leaves")
            notify(db, [hod.id], "leave", f"Leave to approve: {student.name}", f"{l.kind} · {l.from_date} to {l.to_date} · verified by {mentor.name}", "hodleaves")
        else:
            l.status = "approved" if body.approve else "declined"
            l.decision_note, l.decided_at, l.decided_by = note, now_utc(), mentor.id
            notify(db, [l.student_id], "leave", f"Your leave was {l.status}", f"{l.from_date} to {l.to_date}" + (f" · {l.decision_note}" if l.decision_note else ""), "leaves")
        db.commit()
    return _out(l)


# ---------------------------------------------------------------------------------- documents with a leave
MAX_LEAVE_FILES = 5


def _role_on(db: Session, l: LeaveRequest, user: User) -> str | None:
    """How this person stands to the leave: the student, their mentor, the HOD of their department, the owner, or nobody."""
    if user.id == l.student_id:
        return "student"
    if user.role == "owner":
        return "owner"
    student = db.get(User, l.student_id)
    hod = student and hod_for(db, student)
    if hod and hod.id == user.id:
        return "hod"
    if user.id == l.mentor_id:
        return "mentor"
    return None


@router.post("/{lid}/files", status_code=201)
async def add_files(lid: int, files: list[UploadFile] = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The student adds proof (a medical certificate, a letter, a photo) while the request is open; the mentor or HOD adds a file to their answer."""
    l = db.get(LeaveRequest, lid)
    role = l and _role_on(db, l, user)
    if not role or role == "owner":
        raise HTTPException(404, "Leave request not found")
    if role == "student" and l.status not in ("pending", "verified"):
        raise HTTPException(409, "Files can be added only while the request is waiting for an answer")
    files = [f for f in files if f and f.filename]
    if not files:
        raise HTTPException(422, "Choose a file.")
    if len(l.files) + len(files) > MAX_LEAVE_FILES:
        raise HTTPException(422, f"A leave request can have at most {MAX_LEAVE_FILES} files.")
    for f in files:
        s = await save_upload(f, "leave")
        db.add(LeaveFile(leave_id=l.id, uploader_id=user.id, added_as=role, stored_name=s.stored_name, original_name=s.original_name[:200], size=s.size))
    student = db.get(User, l.student_id)
    if role == "student":
        notify(db, {l.mentor_id} | ({h.id} if (h := hod_for(db, student)) and l.status == "verified" else set()), "leave", f"{student.name} added a document to their leave", ", ".join(f.filename for f in files)[:200], "leaves")
    else:
        notify(db, [l.student_id], "leave", f"Your {'HOD' if role == 'hod' else 'mentor'} added a document to your leave", ", ".join(f.filename for f in files)[:200], "leaves")
    db.commit()
    db.refresh(l)
    return _out(l)


@router.get("/files/{fid}")
def leave_file(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = db.get(LeaveFile, fid)
    l = f and db.get(LeaveRequest, f.leave_id)
    if not l or not _role_on(db, l, user):
        raise HTTPException(404, "File not found")
    path = config.UPLOAD_DIR / f.stored_name
    if not path.is_file():
        raise HTTPException(404, "The file is no longer on the server")
    return FileResponse(path, filename=f.original_name)


@router.delete("/files/{fid}", status_code=204)
def remove_file(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Whoever added a file may take it back (a student only while the request is open)."""
    f = db.get(LeaveFile, fid)
    l = f and db.get(LeaveRequest, f.leave_id)
    if not l or f.uploader_id != user.id or (f.added_as == "student" and l.status not in ("pending", "verified")):
        raise HTTPException(404, "File not found")
    (config.UPLOAD_DIR / f.stored_name).unlink(missing_ok=True)
    db.delete(f)
    db.commit()
