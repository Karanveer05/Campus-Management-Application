"""Codes by SMS or email: forgot / change passcode, and optional two-step sign-in. A new password signs the account out of every device."""
import jwt
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user
from ..models import User
from ..security import create_token, decode_challenge, hash_password
from ..services import otp
from .auth import serialize_user
from .. import schemas

router = APIRouter(prefix="/api/auth", tags=["passcode"])
SENT = "If that email belongs to an account, a code has been sent."
CODE = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
CHANNEL = Field(default="sms", pattern="^(sms|email)$")


class ForgotIn(BaseModel):
    email: EmailStr
    channel: str = CHANNEL


class ResetIn(BaseModel):
    email: EmailStr
    code: str = CODE
    new_password: str = Field(min_length=8, max_length=128)


class ChannelIn(BaseModel):
    channel: str = CHANNEL


class ChangeIn(BaseModel):
    code: str = CODE
    new_password: str = Field(min_length=8, max_length=128)


class TwoFaIn(BaseModel):
    code: str = CODE
    enabled: bool
    channel: str = CHANNEL


class ChallengeIn(BaseModel):
    challenge: str = Field(max_length=2000)


class VerifyIn(ChallengeIn):
    code: str = CODE


def _by_email(db: Session, email: str) -> User | None:
    u = db.scalar(select(User).where(User.email == email.lower()))
    return u if u and u.is_active else None


# ------------------------------------------------------------------------- forgot passcode
@router.post("/forgot")
def forgot(body: ForgotIn, db: Session = Depends(get_db)):
    """Same answer whether or not the account exists, so this can't be used to find out who has an account."""
    u = _by_email(db, body.email)
    if u:
        try:
            otp.issue(db, u, "reset", body.channel)
        except HTTPException as e:
            if e.status_code == 429:
                raise                                    # the wait message is safe to show and tells a real owner what to do
            # no saved number / provider down: stay quiet here, the owner is told at the next step
    return {"message": SENT, "resend_after": otp.COOLDOWN_S}


@router.post("/reset")
def reset(body: ResetIn, db: Session = Depends(get_db)):
    u = _by_email(db, body.email)
    if not u:
        raise HTTPException(400, otp.BAD)
    otp.check(db, u, "reset", body.code)
    from ..services import org
    org.password_changed(db, u)
    u.password_hash = hash_password(body.new_password)
    u.token_version += 1                                 # every signed-in device is logged out
    db.commit()
    return {"message": "Passcode changed. You have been signed out of all devices. Sign in with the new one."}


# ------------------------------------------------------------------------- change while signed in
@router.post("/passcode/request")
def request_change(body: ChannelIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    dest = otp.issue(db, user, "change", body.channel)
    return {"message": f"Code sent to {dest}", "resend_after": otp.COOLDOWN_S}


@router.post("/passcode/confirm")
def confirm_change(body: ChangeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    otp.check(db, user, "change", body.code)
    from ..services import org
    org.password_changed(db, user)
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1                              # signs out every other device
    db.commit()
    return {"access_token": create_token(user.id, user.role, user.token_version), "message": "Passcode changed. All other devices were signed out."}


# ------------------------------------------------------------------------- change the email (staff)
class EmailConfirmIn(BaseModel):
    code: str = CODE
    new_email: EmailStr


@router.post("/email/request")
def request_email_change(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A code to the email the account has now, to prove it is really the owner of the account changing it."""
    if user.role == "student":
        raise HTTPException(403, "Students cannot change their email here.")
    dest = otp.issue(db, user, "email", "email")
    return {"message": f"Code sent to {dest}", "resend_after": otp.COOLDOWN_S}


@router.post("/email/confirm")
def confirm_email_change(body: EmailConfirmIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "student":
        raise HTTPException(403, "Students cannot change their email here.")
    new = body.new_email.lower()
    if new != user.email and db.scalar(select(User.id).where(User.email == new)):
        raise HTTPException(409, "Another account already uses that email.")
    otp.check(db, user, "email", body.code)
    from ..services import org
    old, user.email = user.email, new
    if user.teacher and (user.teacher.public_contact or "").lower() == old:
        user.teacher.public_contact = new
    org.audit(db, user, "account.email_change", f"{user.name}", user.teacher.department if user.teacher else "", old=old, new=new)
    db.commit()
    return {"email": new, "message": "Your email was changed. Use it to sign in from now on."}


# ------------------------------------------------------------------------- two-step sign-in
@router.get("/2fa")
def twofa_status(user: User = Depends(current_user)):
    return {"enabled": user.twofa_enabled, "channel": user.twofa_channel, "has_phone": bool(otp.phone_of(user))}


@router.post("/2fa/request")
def twofa_request(body: ChannelIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A code to prove you can receive it before turning two-step on (or to confirm turning it off)."""
    dest = otp.issue(db, user, "2fa", body.channel)
    return {"message": f"Code sent to {dest}", "resend_after": otp.COOLDOWN_S}


@router.post("/2fa/confirm")
def twofa_confirm(body: TwoFaIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    otp.check(db, user, "2fa", body.code)
    user.twofa_enabled, user.twofa_channel = body.enabled, body.channel
    db.commit()
    return {"enabled": user.twofa_enabled, "channel": user.twofa_channel}


def _challenge_user(db: Session, token: str) -> User:
    try:
        data = decode_challenge(token)
    except jwt.PyJWTError:
        raise HTTPException(401, "Sign-in expired. Enter your email and password again.")
    u = db.get(User, int(data["sub"]))
    if not u or not u.is_active or u.token_version != data.get("tv") or not u.twofa_enabled:
        raise HTTPException(401, "Sign-in expired. Enter your email and password again.")
    return u


@router.post("/login/verify", response_model=schemas.TokenOut)
def login_verify(body: VerifyIn, db: Session = Depends(get_db)):
    u = _challenge_user(db, body.challenge)
    otp.check(db, u, "login", body.code)
    from ..services.common import now_utc
    u.last_login_at = now_utc()
    db.commit()
    return schemas.TokenOut(access_token=create_token(u.id, u.role, u.token_version), user=serialize_user(u))


@router.post("/login/resend")
def login_resend(body: ChallengeIn, db: Session = Depends(get_db)):
    u = _challenge_user(db, body.challenge)
    return {"message": f"New code sent to {send_login_code(db, u)}", "resend_after": otp.COOLDOWN_S}


def send_login_code(db: Session, u: User) -> str:
    """Sends the sign-in code the way the person chose. Falls back to email if that way isn't possible, so nobody is locked out."""
    try:
        return otp.issue(db, u, "login", u.twofa_channel)
    except HTTPException as e:
        if u.twofa_channel == "sms" and e.status_code in (422, 429, 503) and "wait" not in e.detail.lower() and "too many" not in e.detail.lower():
            return otp.issue(db, u, "login", "email")
        raise
