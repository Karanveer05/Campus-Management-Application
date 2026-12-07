"""One-time passcodes for resetting / changing a password. 6 digits, 10 minutes, 5 wrong tries, one text per 45 seconds, 5 per hour."""
import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import config
from ..models.otp import OtpCode
from ..models.user import User
from . import mailer, sms
from .common import now_utc

TTL_MIN, MAX_TRIES, COOLDOWN_S, PER_HOUR, HOLD_HOURS = 10, 5, 45, 5, 24
BAD = "That code is wrong or has expired. Ask for a new one."


def _hash(user_id: int, code: str) -> str:
    return hmac.new(config.JWT_SECRET.encode(), f"{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


def phone_of(user: User) -> str | None:
    prof = user.student or user.teacher
    p = prof.phone if prof else None                                                  # the owner has no profile and no saved phone: codes go by email
    return p.strip() if p and p.strip() else None


MAIL_BODY = "\n".join(["Hi {name},", "", "Your Campus {what} is {code}.", "It works for {ttl} minutes and only once.", "",
                       "If you did not ask for this, someone may know your password. Change it and ignore this email. Never share the code with anyone."])
PURPOSE_TEXT = {"reset": "passcode reset code", "change": "passcode change code", "login": "sign-in code", "2fa": "two-step verification code", "email": "email change code"}


def issue(db: Session, user: User, purpose: str, channel: str = "sms") -> str:
    """Send a fresh code by SMS (to the saved mobile number) or email (to the account email). Returns the masked destination.
    Raises 429 when asked too often, 422 when SMS is chosen but no number is saved."""
    if channel not in ("sms", "email"):
        raise HTTPException(422, "Choose SMS or email")
    now = now_utc()
    if channel == "sms":
        phone = phone_of(user)
        if not phone:
            raise HTTPException(422, "No mobile number is saved on this account, so a text can't be sent. Choose email instead.")
        changed = (user.student or user.teacher).phone_changed_at
        if changed and now - changed < timedelta(hours=HOLD_HOURS):
            raise HTTPException(429, f"You changed your mobile number recently. For safety, codes can be texted to it {HOLD_HOURS} hours after the change. Choose email instead.")
    last = db.scalar(select(func.max(OtpCode.created_at)).where(OtpCode.user_id == user.id, OtpCode.purpose == purpose))
    if last and (now - last).total_seconds() < COOLDOWN_S:
        raise HTTPException(429, f"Please wait {COOLDOWN_S - int((now - last).total_seconds())} seconds before asking for another code")
    if db.scalar(select(func.count()).select_from(OtpCode).where(OtpCode.user_id == user.id, OtpCode.purpose == purpose, OtpCode.created_at > now - timedelta(hours=1))) >= PER_HOUR:
        raise HTTPException(429, "Too many codes requested. Try again in an hour.")
    code = f"{secrets.randbelow(10**6):06d}"
    what = PURPOSE_TEXT.get(purpose, "code")
    try:
        if channel == "sms":
            sms.send_sms(phone, f"Campus: {code} is your {what}. It works for {TTL_MIN} minutes. Never share it with anyone.")
            dest = sms.mask(phone)
        else:
            mailer.send_mail(user.email, f"Campus {what}: {code}", MAIL_BODY.format(name=user.name, what=what, code=code, ttl=TTL_MIN))
            dest = mailer.mask(user.email)
    except (sms.SmsError, mailer.MailError) as e:
        raise HTTPException(503, str(e))
    db.execute(delete(OtpCode).where(OtpCode.user_id == user.id, OtpCode.created_at < now - timedelta(hours=1)))   # old rows; recent ones stay so the hourly limit counts them
    db.add(OtpCode(user_id=user.id, purpose=purpose, code_hash=_hash(user.id, code), expires_at=now + timedelta(minutes=TTL_MIN)))
    db.commit()
    return dest


def check(db: Session, user: User, purpose: str, code: str) -> None:
    """Consumes the code on success. Wrong tries are counted, and the code is burned after MAX_TRIES."""
    row = db.scalar(select(OtpCode).where(OtpCode.user_id == user.id, OtpCode.purpose == purpose).order_by(OtpCode.id.desc()))
    if not row or row.expires_at < now_utc() or row.attempts >= MAX_TRIES:
        raise HTTPException(400, BAD)
    if not hmac.compare_digest(row.code_hash, _hash(user.id, code.strip())):
        row.attempts += 1
        db.commit()
        raise HTTPException(400, BAD)
    db.delete(row)
