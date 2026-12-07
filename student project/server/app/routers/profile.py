"""Own-profile endpoints: view/edit details, photo, password, sign-out-everywhere.

Identity fields (year, branch, section, subsection, CRN, URN, roll number, teacher ID) are NOT editable here.
Students get them fixed by their mentor teacher (see routers/mentor.py).
"""
import re

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..deps import current_user
from ..models import MentorStudent, User
from ..schemas import _clean_phone
from ..security import create_token, hash_password, verify_password
from ..services.common import now_utc
from ..services.uploads import save_upload
from .auth import serialize_user

router = APIRouter(prefix="/api/profile", tags=["profile"])
AVATAR_MAX = 2 * 1024 * 1024
_PHONE = re.compile(r"^\+?[0-9 ()-]{7,20}$")


def _extras(u: User) -> dict:
    """Role-specific profile fields, plus the student's mentor (shown to the student)."""
    p = u.student or u.teacher
    if p is None:                                                                      # the owner has no student or teacher profile
        return {"phone": None, "phone_public": False, "bio": None, "has_avatar": False}
    out = {"phone": p.phone, "phone_public": p.phone_public, "bio": p.bio, "has_avatar": bool(p.avatar_path)}
    if u.teacher:
        out.update(office_hours=u.teacher.office_hours, cabin=u.teacher.cabin)
    return out


def profile_payload(u: User, db: Session) -> dict:
    data = serialize_user(u).model_dump()
    data.update(_extras(u))
    if u.student:
        link = db.get(MentorStudent, u.id)
        mentor = db.get(User, link.mentor_id) if link else None
        data["mentor"] = None if not mentor else {
            "user_id": mentor.id, "name": mentor.name, "department": mentor.teacher.department,
            "public_contact": mentor.teacher.public_contact, "has_avatar": bool(mentor.teacher.avatar_path)}
    return data


@router.get("/me")
def get_me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return profile_payload(user, db)


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # sending year/branch/section/CRN/... is rejected, not ignored

    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=20)

    _ph = field_validator("phone")(_clean_phone)                                 # the same check as at sign-up (reset codes are texted to it)

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        if v is not None and len(v.strip()) < 2:
            raise ValueError("write your name (at least 2 letters)")
        return v
    phone_public: bool | None = None
    bio: str | None = Field(default=None, max_length=500)
    # teacher-only (rejected for students below)
    department: str | None = Field(default=None, min_length=2, max_length=64)
    subjects: list[str] | None = None
    public_contact: str | None = Field(default=None, max_length=120)
    office_hours: str | None = Field(default=None, max_length=200)
    cabin: str | None = Field(default=None, max_length=80)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v is None or not v.strip():
            return ""
        if not _PHONE.match(v.strip()):
            raise ValueError("enter a valid phone number")
        return v.strip()


TEACHER_ONLY = ("department", "subjects", "public_contact", "office_hours", "cabin")


@router.put("/me")
def update_me(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sent = body.model_dump(exclude_unset=True)
    if user.role == "student" and any(k in sent for k in TEACHER_ONLY):
        raise HTTPException(422, "Those fields are only for teachers")
    p = user.student or user.teacher
    if p is None:                                                                      # the owner: only a name here (the college details are on their own page)
        if set(sent) - {"name"}:
            raise HTTPException(422, "The owner's profile has only a name.")
        if sent.get("name"):
            user.name = sent["name"].strip()
        db.commit()
        return profile_payload(user, db)
    if user.role == "teacher":                                                         # official details come from the college's staff list, set by the owner
        if sent.get("name") and sent["name"].strip() != user.name:
            raise HTTPException(403, "Your name is an official detail set by the college. Ask the owner to change it.")
        if sent.get("department") and sent["department"].strip().upper() != user.teacher.department.upper():
            raise HTTPException(403, "Your department is set by the college. Ask the owner to move you.")
        sent.pop("department", None)
    if sent.get("name"):
        user.name = sent["name"].strip()
    for k in ("phone", "bio"):
        if k in sent:
            new = (sent[k] or "").strip() or None
            if k == "phone" and new != p.phone:
                p.phone_changed_at = now_utc()          # a fresh number can't receive reset codes for a day (stops a hijacked session redirecting them)
            setattr(p, k, new)
    if sent.get("phone_public") is not None:
        p.phone_public = bool(sent["phone_public"]) and bool(p.phone)  # nothing to show without a number
    if user.teacher:
        t = user.teacher
        if "department" in sent and sent["department"] and not db.scalar(select(User.id).where(User.role == "owner")):   # set by the owner once the college is registered
            t.department = sent["department"].strip()
        if "subjects" in sent and sent["subjects"] is not None:
            t.subjects = ",".join(s.strip() for s in sent["subjects"] if s.strip())
        for k in ("public_contact", "office_hours", "cabin"):
            if k in sent:
                setattr(t, k, (sent[k] or "").strip() or None)
    db.commit()
    return profile_payload(user, db)


# --------------------------------------------------------------------- photo
@router.post("/avatar")
async def upload_avatar(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = user.student or user.teacher
    if p is None:
        raise HTTPException(422, "The owner's account has no photo.")
    stored = await save_upload(file, "image", max_bytes=AVATAR_MAX)  # jpg/png only, 2 MB, signature-checked
    old = p.avatar_path
    p.avatar_path = stored.stored_name
    db.commit()
    if old:
        (config.UPLOAD_DIR / old).unlink(missing_ok=True)
    return {"has_avatar": True}


@router.delete("/avatar", status_code=204)
def delete_avatar(user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = user.student or user.teacher
    if p is None:
        return
    old, p.avatar_path = p.avatar_path, None
    db.commit()
    if old:
        (config.UPLOAD_DIR / old).unlink(missing_ok=True)


@router.get("/avatar/{user_id}")
def get_avatar(user_id: int, viewer: User = Depends(current_user), db: Session = Depends(get_db)):
    """Teacher photos: any signed-in user. Student photos: the student themself and teachers only."""
    target = db.get(User, user_id)
    p = target and (target.student or target.teacher)
    allowed = p and p.avatar_path and (target.role == "teacher" or viewer.id == target.id or viewer.role == "teacher")
    if not allowed or not (config.UPLOAD_DIR / p.avatar_path).is_file():
        raise HTTPException(404, "No photo")
    return FileResponse(config.UPLOAD_DIR / p.avatar_path, headers={"Cache-Control": "private, max-age=300"})


# ------------------------------------------------------------------ security
class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/password")
def change_password(body: PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "Current password is incorrect")
    if body.current_password == body.new_password:
        raise HTTPException(422, "Choose a password different from the current one")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # signs out every other device
    db.commit()
    return {"access_token": create_token(user.id, user.role, user.token_version)}


@router.post("/logout-others")
def logout_others(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.token_version += 1
    db.commit()
    return {"access_token": create_token(user.id, user.role, user.token_version)}
