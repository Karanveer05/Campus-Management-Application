import hmac
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import config, schemas
from ..database import get_db
from ..deps import _bearer, current_user
from ..models import StudentProfile, TeacherProfile, User
from ..security import create_challenge, create_token, decode_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _hod_of(u: User) -> str | None:
    from sqlalchemy.orm import object_session
    from ..models import Department
    db = object_session(u)
    return db.scalar(select(Department.code).where(Department.hod_user_id == u.id)) if db and u.role == "teacher" else None


def _is_mentor(u: User) -> bool:
    """A teacher with a mentee group (their own, or students the HOD gave them)."""
    from sqlalchemy.orm import object_session
    from ..models import MentorGroup, MentorStudent
    db = object_session(u)
    if not db or u.role != "teacher":
        return False
    if db.scalar(select(MentorStudent.student_id).where(MentorStudent.mentor_id == u.id).limit(1)) is not None:
        return True
    from .hod import HOD_GROUP                                    # an emptied "Assigned by HOD" list does not keep someone a mentor; a group they made themselves does
    return db.scalar(select(MentorGroup.id).where(MentorGroup.mentor_id == u.id, MentorGroup.label != HOD_GROUP).limit(1)) is not None


def _college(u: User) -> dict | None:
    if u.role != "owner":
        return None
    from sqlalchemy.orm import object_session
    from .owner import college_of, college_out
    db = object_session(u)
    return college_out(college_of(db)) if db else None


def serialize_user(u: User) -> schemas.MeOut:
    prof = u.student or u.teacher
    return schemas.MeOut(
        id=u.id, name=u.name, email=u.email, role=u.role, is_admin=bool(u.is_admin and u.role == "teacher"), has_avatar=bool(prof and prof.avatar_path),
        must_change_password=bool(u.must_change_password), hod_of=_hod_of(u), is_hod=bool(_hod_of(u)), is_mentor=_is_mentor(u), college=_college(u),
        student=schemas.StudentOut.model_validate(u.student) if u.student else None,
        teacher=schemas.TeacherOut(
            teacher_id=u.teacher.teacher_id, department=u.teacher.department,
            subjects=[s for s in u.teacher.subjects.split(",") if s],
            public_contact=u.teacher.public_contact, designation=u.teacher.designation or "", qualification=u.teacher.qualification or "",
            joining_date=u.teacher.joining_date or "") if u.teacher else None,
    )


def _token_response(u: User) -> schemas.TokenOut:
    return schemas.TokenOut(access_token=create_token(u.id, u.role, u.token_version), user=serialize_user(u))


def _email_taken(db: Session, email: str) -> bool:
    return db.scalar(select(User.id).where(User.email == email.lower())) is not None


NO_SIGNUP = "Accounts are made by the college. Ask your college office for your sign-in ID and temporary password."


@router.post("/register/student", response_model=schemas.TokenOut, status_code=201)
def register_student(body: schemas.StudentRegisterIn, db: Session = Depends(get_db)):
    if not config.SELF_SIGNUP:                                       # every account comes from the owner, with a temporary password
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_SIGNUP)
    if _email_taken(db, body.email):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), role="student", name=body.name.strip())
    user.student = StudentProfile(roll_number=body.roll_number or body.urn or body.crn or f"U{secrets.token_hex(4).upper()}", crn=body.crn, urn=body.urn, phone=body.phone, year=body.year,
                                  branch=body.branch, section=body.section, subsection=body.subsection, semester=body.semester)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Roll number, CRN or URN is already registered")
    return _token_response(user)


@router.post("/register/teacher", response_model=schemas.TokenOut, status_code=201)
def register_teacher(body: schemas.TeacherRegisterIn, db: Session = Depends(get_db)):
    if not config.SELF_SIGNUP:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_SIGNUP)
    if not config.TEACHER_INVITE_CODE:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Teacher registration is disabled. Ask an administrator to create your account.")
    if not hmac.compare_digest(body.invite_code.encode(), config.TEACHER_INVITE_CODE.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid teacher invite code")
    if _email_taken(db, body.email):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), role="teacher", name=body.name.strip())
    user.teacher = TeacherProfile(teacher_id=body.teacher_id, phone=body.phone, department=body.department.strip(),
                                  subjects=",".join(s.strip() for s in body.subjects if s.strip()),
                                  public_contact=body.public_contact)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Teacher ID is already registered")
    return _token_response(user)


# Wrong passwords are counted in the database (so a restart does not reset them) and three limits apply within FAIL_WINDOW seconds:
#   MAX_FAILS     for one account from one address  (a person who forgot their password is paused, from there only)
#   MAX_IP_FAILS  from one address in total         (one computer trying many accounts)
#   MAX_ACCT_FAILS for one account from anywhere     (many computers trying one account)
MAX_FAILS, MAX_IP_FAILS, MAX_ACCT_FAILS, FAIL_WINDOW = 5, 20, 30, 600


def like_text(v: str) -> str:
    """Text for a SQL LIKE that must match literally: % and _ are wildcards otherwise (a staff ID typed as % would match every teacher with an old ID)."""
    return v.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def client_ip(request: Request) -> str:
    if config.TRUST_PROXY:
        fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if fwd:
            return fwd[:64]
    return (request.client.host if request.client else "unknown")[:64]


def _paused_for(db: Session, key: str, ip: str) -> int:
    """Minutes left of a pause (0 = not paused). Also forgets failures older than the window."""
    from datetime import timedelta
    from ..models import LoginFailure
    from ..services.common import now_utc
    now = now_utc()
    db.query(LoginFailure).filter(LoginFailure.at < now - timedelta(seconds=FAIL_WINDOW)).delete()
    worst = None
    for limit, cond in ((MAX_FAILS, (LoginFailure.ident == key, LoginFailure.ip == ip)), (MAX_IP_FAILS, (LoginFailure.ip == ip,)), (MAX_ACCT_FAILS, (LoginFailure.ident == key,))):
        times = [t for (t,) in db.execute(select(LoginFailure.at).where(*cond).order_by(LoginFailure.at))]
        if len(times) >= limit:
            until = times[len(times) - limit] + timedelta(seconds=FAIL_WINDOW)          # the pause ends when the oldest counted failure leaves the window
            worst = until if worst is None else max(worst, until)
    return 0 if worst is None else max(1, int((worst - now).total_seconds() // 60) + 1)


@router.post("/login")
def login(body: schemas.LoginIn, request: Request, db: Session = Depends(get_db)):
    from ..models import LoginFailure
    from ..services.common import now_utc
    ident = body.email.strip()
    key, ip = ident.lower()[:255], client_ip(request)
    wait = _paused_for(db, key, ip)
    if wait:
        db.commit()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Too many wrong passwords. Try again in {wait} minute{'s' if wait > 1 else ''}, or reset your password.")
    if "@" in ident:
        user = db.scalar(select(User).where(User.email == ident.lower()))
    else:                                                                              # a staff ID such as CSE-001, or a student's URN
        user = db.scalar(select(User).join(TeacherProfile, TeacherProfile.user_id == User.id).where(TeacherProfile.teacher_id == ident.upper())) or \
            db.scalar(select(User).join(TeacherProfile, TeacherProfile.user_id == User.id).where(TeacherProfile.old_ids.like(f"%,{like_text(ident.upper())},%", escape="\\"))) or \
            db.scalar(select(User).join(StudentProfile, StudentProfile.user_id == User.id).where(StudentProfile.urn == ident.upper()))   # students from the owner's list sign in with their URN
    # One message for unknown user and wrong password, to avoid account enumeration.
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        db.add(LoginFailure(ident=key, ip=ip, at=now_utc()))
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    db.query(LoginFailure).filter(LoginFailure.ident == key, LoginFailure.ip == ip).delete()        # the right password clears this address's count for this account
    if user.twofa_enabled:                              # password is right; now prove it's really them with a code
        from .passcode import send_login_code
        try:
            note = f"Code sent to {send_login_code(db, user)}"
        except HTTPException as e:
            if e.status_code != 429:
                raise
            note = "A code was already sent a moment ago. Use it, or resend in a little while."
        return {"two_step": True, "challenge": create_challenge(user.id, user.token_version), "message": note, "channel": user.twofa_channel}
    from ..services.common import now_utc
    user.last_login_at = now_utc()
    db.commit()
    return _token_response(user)


class FirstPasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/first-password")
def first_password(body: FirstPasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The first sign-in with a temporary password made by the owner: choose your own."""
    from ..services import org
    if not user.must_change_password:
        raise HTTPException(status.HTTP_409_CONFLICT, "Your password is already your own.")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The temporary password is not correct.")
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Choose a password different from the temporary one.")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    org.password_changed(db, user)
    db.commit()
    if user.role == "student" and user.student:                           # a student from the owner's list: their college timetable is made now (not at the upload, which
        from .deptchange import resync                                     # may hold 50,000 students); from the saved copy, so it is quick and never blocks
        resync(db, user)
    return _token_response(user)


class DemoLoginIn(BaseModel):
    id: str = Field(min_length=1, max_length=200)


demo_router = APIRouter(prefix="/api/demo", tags=["demo"])


@demo_router.post("/login", response_model=schemas.TokenOut)
def demo_login(body: DemoLoginIn, db: Session = Depends(get_db)):
    """Only on the demo copy (DEMO_MODE=1, and only for the demo's own accounts): sign a tab in as a demo person, for trying several people at once."""
    if not config.DEMO_MODE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    ident = body.id.strip()
    u = db.scalar(select(User).where(User.email == ident.lower())) or db.scalar(select(User).join(TeacherProfile).where(TeacherProfile.teacher_id == ident.upper())) or         db.scalar(select(User).join(TeacherProfile).where(TeacherProfile.old_ids.like(f"%,{like_text(ident.upper())},%", escape="\\")))
    if not u or not u.is_active or not u.email.rsplit("@", 1)[-1].endswith(("campus365.demo", "demo.campus365.in")):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such demo account")
    return _token_response(u)


@router.get("/me", response_model=schemas.MeOut)
def me(user: User = Depends(current_user)):
    return serialize_user(user)


@router.post("/logout", status_code=204)
def logout(creds: HTTPAuthorizationCredentials | None = Depends(_bearer), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Signs out this one browser tab or device; the person stays signed in elsewhere ("Sign out other devices" in the profile ends the others)."""
    from datetime import datetime, timezone
    from ..models import RevokedSession
    payload = decode_token(creds.credentials)
    if not payload.get("sid"):                                   # a token from before sessions had ids: the old way, every sign-in ends
        user.token_version += 1
    else:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        db.query(RevokedSession).filter(RevokedSession.expires_at < now).delete()      # forget sign-outs whose tokens have expired anyway
        db.merge(RevokedSession(sid=payload["sid"], user_id=user.id, expires_at=datetime.fromtimestamp(payload["exp"], timezone.utc).replace(tzinfo=None)))
    db.commit()
