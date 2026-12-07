"""Mentor groups. A teacher builds a mentee group with the shared audience filter; each student can have only one mentor.

The mentor can correct the academic identity of their own mentees (year, branch, section, CRN, URN ...).
"""
import json
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_teacher
from ..models import Exam, ExamResult, LeaveRequest, MentorGroup, MentorStudent, StudentProfile, User
from ..schemas import NonBlank, _clean_id
from .leaves import needs_proof
from ..services import policy, reports
from ..services.common import iso
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids

router = APIRouter(prefix="/api/mentor", tags=["mentor"])


def _group_out(db: Session, g: MentorGroup) -> dict:
    n = db.scalar(select(func.count()).select_from(MentorStudent).where(MentorStudent.group_id == g.id))
    return {"id": g.id, "label": g.label, "audience": json.loads(g.audience_json), "students": n}


def _identity(u: User) -> dict:
    p = u.student
    return {"id": u.id, "name": u.name, "email": u.email, "roll_number": p.roll_number, "crn": p.crn, "urn": p.urn,
            "year": p.year, "branch": p.branch, "section": p.section, "subsection": p.subsection,
            "phone": p.phone if p.phone_public else None}  # only if the student chose to share it


class GroupIn(BaseModel):
    label: NonBlank = Field(min_length=1, max_length=80)
    audience: AudienceFilter


def _claim(db: Session, mentor: User, group: MentorGroup, ids: list[int]) -> tuple[int, int]:
    """Add students to a group. Returns (added, already_mine). Raises 409 listing students owned by another mentor."""
    links = {l.student_id: l for l in db.scalars(select(MentorStudent).where(MentorStudent.student_id.in_(ids)))}
    taken = [sid for sid, l in links.items() if l.mentor_id != mentor.id]
    if taken:
        names = [db.get(User, sid).name for sid in taken[:5]]
        raise HTTPException(409, f"{len(taken)} of these students already have another mentor "
                                 f"({', '.join(names)}{'…' if len(taken) > 5 else ''}). Narrow the filter and try again.")
    new = [sid for sid in ids if sid not in links]
    db.add_all(MentorStudent(student_id=sid, mentor_id=mentor.id, group_id=group.id) for sid in new)
    return len(new), len(ids) - len(new)


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    ids = resolve_student_ids(db, body.audience)
    if not ids:
        raise HTTPException(422, "No students match this filter")
    g = MentorGroup(mentor_id=mentor.id, label=body.label.strip(), audience_json=body.audience.model_dump_json(exclude_defaults=True))
    db.add(g)
    db.flush()
    added, _ = _claim(db, mentor, g, ids)  # raises before commit if anyone belongs to another mentor
    notify(db, ids, "mentor", "You have a mentor", f"{mentor.name} is your mentor teacher", "profile")
    db.commit()
    return {**_group_out(db, g), "added": added}


@router.get("/groups")
def list_groups(mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    return [_group_out(db, g) for g in db.scalars(select(MentorGroup).where(MentorGroup.mentor_id == mentor.id).order_by(MentorGroup.id))]


def _own_group(db: Session, gid: int, mentor: User) -> MentorGroup:
    g = db.get(MentorGroup, gid)
    if not g or g.mentor_id != mentor.id:
        raise HTTPException(404, "Group not found")
    return g


@router.delete("/groups/{gid}", status_code=204)
def delete_group(gid: int, mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    g = _own_group(db, gid, mentor)
    db.query(MentorStudent).filter(MentorStudent.group_id == g.id).delete()
    db.delete(g)
    db.commit()


@router.post("/groups/{gid}/sync")
def sync_group(gid: int, mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Re-run the group's filter to pick up students who registered later. Students with another mentor are skipped."""
    g = _own_group(db, gid, mentor)
    ids = resolve_student_ids(db, AudienceFilter(**json.loads(g.audience_json)))
    links = {l.student_id: l for l in db.scalars(select(MentorStudent).where(MentorStudent.student_id.in_(ids)))} if ids else {}
    free = [i for i in ids if i not in links]
    db.add_all(MentorStudent(student_id=i, mentor_id=mentor.id, group_id=g.id) for i in free)
    if free:
        notify(db, free, "mentor", "You have a mentor", f"{mentor.name} is your mentor teacher", "profile")
    db.commit()
    return {"added": len(free), "skipped_other_mentor": sum(1 for l in links.values() if l.mentor_id != mentor.id)}


@router.get("/students")
def my_mentees(mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    rows = db.execute(select(User, MentorGroup.label).join(MentorStudent, MentorStudent.student_id == User.id)
                      .join(MentorGroup, MentorGroup.id == MentorStudent.group_id)
                      .join(StudentProfile, StudentProfile.user_id == User.id)
                      .where(MentorStudent.mentor_id == mentor.id)
                      .order_by(StudentProfile.year, StudentProfile.branch, StudentProfile.section, StudentProfile.roll_number)).all()
    return [{**_identity(u), "group": label} for u, label in rows]


class IdentityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int = Field(ge=1, le=6)
    branch: str
    section: str
    subsection: str | None = None
    semester: int | None = Field(default=None, ge=1, le=8)
    crn: str | None = None
    urn: str | None = None
    roll_number: str | None = None

    _ids = field_validator("branch", "section", "subsection", "crn", "urn", "roll_number")(_clean_id)

    @field_validator("branch", "section")
    @classmethod
    def _required(cls, v):
        if not v:
            raise ValueError("is required")
        return v


@router.put("/students/{student_id}/identity")
def fix_identity(student_id: int, body: IdentityIn, mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    link = db.get(MentorStudent, student_id)
    if not link or link.mentor_id != mentor.id:  # 404, not 403: don't reveal whether the student exists
        raise HTTPException(404, "Student not found among your mentees")
    u = db.get(User, student_id)
    p = u.student
    before = (p.year, p.branch, p.section, p.subsection, p.crn, p.urn, p.roll_number, p.semester)
    p.year, p.branch, p.section, p.subsection = body.year, body.branch, body.section, body.subsection
    p.semester = body.semester if body.semester and (body.semester + 1) // 2 == body.year else None   # a semester that does not belong to the year is dropped
    p.crn, p.urn = body.crn, body.urn
    if body.roll_number:
        p.roll_number = body.roll_number
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another student already has that CRN, URN or roll number in this class")
    if before != (p.year, p.branch, p.section, p.subsection, p.crn, p.urn, p.roll_number, p.semester):
        notify(db, [u.id], "profile", "Your academic details were updated", f"Updated by your mentor {mentor.name}", "profile")
    db.commit()
    if before[:4] != (p.year, p.branch, p.section, p.subsection):              # a different class: their college timetable follows (from the saved copy, instantly)
        from .deptchange import resync                                         # never blocks the correction if the timetable cannot be rebuilt
        resync(db, u)
    return _identity(u)


# ---------------------------------------------------------------------------------- the mentor's dashboard
@router.get("/overview")
def overview(mentor: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Everything about the mentor's own mentees: attendance, results, leave and who needs a word."""
    pol = policy.get_policy(db)
    low = pol["attendance_min_percent"]
    rows = db.execute(select(User, StudentProfile).join(MentorStudent, MentorStudent.student_id == User.id).join(StudentProfile, StudentProfile.user_id == User.id)
                      .where(MentorStudent.mentor_id == mentor.id, User.is_active.is_(True))).all()
    ids = {u.id for u, _ in rows}
    att = {k: v for k, v in reports.student_attendance(db).items() if k in ids}
    pct = {sid: 100 * a / t for sid, (a, t, _) in att.items()}
    today = date.today()
    since = (today - timedelta(days=45)).isoformat()
    ex = {e.id: e for e in db.scalars(select(Exam))}
    res = [(r, ex[r.exam_id]) for r in db.scalars(select(ExamResult).where(ExamResult.student_id.in_(ids or {0}), ExamResult.absent.is_(False), ExamResult.marks.is_not(None)))
           if r.exam_id in ex and ex[r.exam_id].max_marks]
    who = {u.id: (u, p) for u, p in rows}

    classes = defaultdict(lambda: {"students": 0, "att": [], "res": 0, "pass": 0})
    for u, p in rows:
        c = classes[(p.branch, p.year, p.section)]
        c["students"] += 1
        if u.id in pct:
            c["att"].append(pct[u.id])
    for r, e in res:
        p = who[r.student_id][1]
        c = classes[(p.branch, p.year, p.section)]
        c["res"] += 1
        c["pass"] += r.marks >= e.min_marks
    class_rows = [{"label": f"{b} Y{y} {s}", "students": c["students"], "attendance_avg": round(sum(c["att"]) / len(c["att"]), 1) if c["att"] else None,
                   "pass_pct": round(100 * c["pass"] / c["res"], 1) if c["res"] else None} for (b, y, s), c in sorted(classes.items())]

    def card(sid: int, **extra) -> dict:
        u, p = who[sid]
        return {"id": u.id, "name": u.name, "class": f"{p.branch} Y{p.year} {p.section}", "roll": p.roll_number, "has_avatar": bool(p.avatar_path), **extra}

    short = sorted((card(sid, percent=round(v, 1)) for sid, v in pct.items() if v < low), key=lambda x: x["percent"])
    failed = sorted((card(r.student_id, exam=f"{e.name} · {e.subject}", date=e.exam_date, marks=r.marks, max=e.max_marks) for r, e in res
                     if r.marks < e.min_marks and e.exam_date >= since), key=lambda x: x["date"], reverse=True)

    leaves = db.execute(select(LeaveRequest).where(LeaveRequest.mentor_id == mentor.id, LeaveRequest.student_id.in_(ids or {0})).order_by(LeaveRequest.id.desc())).scalars().all()
    def leave(l: LeaveRequest) -> dict:
        mine = [f for f in l.files if f.added_as == "student"]
        return card(l.student_id, leave_id=l.id, kind=l.kind, from_date=l.from_date, to_date=l.to_date, reason=l.reason, status=l.status,
                    days=(date.fromisoformat(l.to_date) - date.fromisoformat(l.from_date)).days + 1, created_at=iso(l.created_at),
                    documents=len(mine), needs_proof=needs_proof(l, pol) and not mine)           # needs_proof: a document is required and the student has not added one yet
    week = (today + timedelta(days=7)).isoformat()
    pending = [leave(l) for l in leaves if l.status == "pending"]
    with_hod = [leave(l) for l in leaves if l.status == "verified"]
    away = sorted((leave(l) for l in leaves if l.status == "approved" and l.from_date <= week and l.to_date >= today.isoformat()), key=lambda x: x["from_date"])
    vals = list(pct.values())
    passed = sum(r.marks >= e.min_marks for r, e in res)
    return {"min_percent": low, "mentor_max_days": pol["leave_mentor_max_days"], "max_mentees": pol["max_mentees_per_mentor"],
            "totals": {"mentees": len(ids), "attendance_avg": round(sum(vals) / len(vals), 1) if vals else None, "below": len(short),
                       "pass_pct": round(100 * passed / len(res), 1) if res else None, "results": len(res), "failed_recent": len(failed),
                       "pending": len(pending), "with_hod": len(with_hod), "away": sum(1 for a in away if a["from_date"] <= today.isoformat())},
            "groups": [_group_out(db, g) for g in db.scalars(select(MentorGroup).where(MentorGroup.mentor_id == mentor.id).order_by(MentorGroup.id))],
            "classes": class_rows, "short": short[:10], "failed": failed[:8], "pending": pending, "with_hod": with_hod, "away": away[:10]}
