"""Teacher-only people lists: students (grid/list with filters) and classes."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_teacher
from ..models import AttendanceRecord, MentorStudent, StudentProfile, User

router = APIRouter(prefix="/api/people", tags=["people"])


@router.get("/students")
def students(q: str = "", year: int | None = Query(None, ge=1, le=6), branch: str = "", section: str = "", sort: str = "name",
             limit: int = Query(24, ge=1, le=100), offset: int = Query(0, ge=0), teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    base = select(User).join(StudentProfile, StudentProfile.user_id == User.id).where(User.role == "student", User.is_active.is_(True))
    if year:
        base = base.where(StudentProfile.year == year)
    if branch.strip():
        base = base.where(StudentProfile.branch == branch.strip().upper())
    if section.strip():
        base = base.where(StudentProfile.section == section.strip().upper())
    if q.strip():
        like = f"%{q.strip().lower().replace('%', '').replace('_', '')}%"
        base = base.where(or_(func.lower(User.name).like(like), func.lower(StudentProfile.urn).like(like), func.lower(StudentProfile.crn).like(like),
                              func.lower(StudentProfile.roll_number).like(like)))
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    order = {"name": User.name, "class": StudentProfile.section, "newest": User.id.desc()}.get(sort, User.name)
    users = db.scalars(base.order_by(order, User.id).limit(limit).offset(offset)).unique().all()
    ids = [u.id for u in users]
    att = {sid: (a, t) for sid, a, t in db.execute(select(AttendanceRecord.student_id, func.sum(AttendanceRecord.attended), func.sum(AttendanceRecord.total))
                                                   .where(AttendanceRecord.student_id.in_(ids)).group_by(AttendanceRecord.student_id))} if ids else {}
    mentees = set(db.scalars(select(MentorStudent.student_id).where(MentorStudent.mentor_id == teacher.id, MentorStudent.student_id.in_(ids)))) if ids else set()
    items = []
    for u in users:
        p = u.student
        a, t = att.get(u.id, (0, 0))
        items.append({"id": u.id, "name": u.name, "email": u.email, "roll_number": p.roll_number, "crn": p.crn, "urn": p.urn, "year": p.year,
                      "branch": p.branch, "section": p.section, "subsection": p.subsection, "has_avatar": bool(p.avatar_path),
                      "phone": p.phone if p.phone_public else None, "attendance": round(a * 100 / t, 1) if t else None, "is_mentee": u.id in mentees})
    return {"total": total, "items": items}


@router.get("/classes")
def classes(teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    rows = db.execute(select(StudentProfile.year, StudentProfile.branch, StudentProfile.section, func.count())
                      .join(User, User.id == StudentProfile.user_id).where(User.is_active.is_(True))
                      .group_by(StudentProfile.year, StudentProfile.branch, StudentProfile.section)
                      .order_by(StudentProfile.year, StudentProfile.branch, StudentProfile.section)).all()
    return [{"year": y, "branch": b, "section": s, "students": n, "label": f"{b} · Year {y} · Section {s}"} for y, b, s, n in rows]
