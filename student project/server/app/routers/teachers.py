"""Teacher directory: every signed-in user can browse teachers (decided in the profile design)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user
from ..models import MentorStudent, TeacherProfile, User

router = APIRouter(prefix="/api/teachers", tags=["teachers"])


def public_teacher(u: User, mentor_id: int | None) -> dict:
    t = u.teacher
    return {"user_id": u.id, "name": u.name, "teacher_id": t.teacher_id, "department": t.department,
            "subjects": [s for s in t.subjects.split(",") if s], "bio": t.bio, "office_hours": t.office_hours,
            "cabin": t.cabin, "public_contact": t.public_contact, "designation": t.designation, "qualification": t.qualification, "joining_date": t.joining_date,
            "phone": t.phone if t.phone_public else None,  # private unless the teacher opted in
            "has_avatar": bool(t.avatar_path), "is_my_mentor": mentor_id == u.id}


def _my_mentor_id(db: Session, viewer: User) -> int | None:
    link = db.get(MentorStudent, viewer.id) if viewer.role == "student" else None
    return link.mentor_id if link else None


@router.get("")
def list_teachers(q: str = "", viewer: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(User).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.is_active.is_(True))
    q = q.strip().lower()
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        query = query.where(or_(User.name.ilike(like), TeacherProfile.department.ilike(like), TeacherProfile.subjects.ilike(like)))
    mid = _my_mentor_id(db, viewer)
    rows = [public_teacher(u, mid) for u in db.scalars(query.order_by(User.name)).unique()]
    return sorted(rows, key=lambda r: (not r["is_my_mentor"], r["name"].lower()))


@router.get("/{user_id}")
def get_teacher(user_id: int, viewer: User = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u or u.role != "teacher" or not u.is_active:
        raise HTTPException(404, "Teacher not found")
    return public_teacher(u, _my_mentor_id(db, viewer))
