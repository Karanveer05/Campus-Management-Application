"""Sending an email. The mail server comes from, in this order:

  1. the owner's Email setup page (kept in the database, the password encrypted),
  2. the environment: MAIL_PROVIDER=smtp with MAIL_HOST, MAIL_PORT, MAIL_USER, MAIL_PASSWORD, MAIL_FROM (STARTTLS is used),
  3. otherwise the development outbox: nothing leaves the machine; each email is appended to server/email_outbox.log.
"""
import json
import logging
import os
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

from .. import config

log = logging.getLogger("campus365.mail")
PROVIDER = os.getenv("MAIL_PROVIDER", "outbox").lower()
OUTBOX = config.BASE_DIR / "email_outbox.log"


class MailError(Exception):
    """`str(e)` is safe to show anyone; `e.reason` is the real cause, for the owner who is setting the server up."""

    def __init__(self, message: str, reason: str = ""):
        super().__init__(message)
        self.reason = reason or message


def saved_settings() -> dict | None:
    """The mail server the owner saved, with the password decrypted, or None when none was saved."""
    try:
        from ..database import SessionLocal
        from ..models import AppSetting
        with SessionLocal() as db:
            row = db.get(AppSetting, "mail")
            cfg = json.loads(row.value) if row and row.value else None
    except Exception:
        return None
    if not cfg or cfg.get("provider") != "smtp":
        return None
    if cfg.get("password_enc"):
        from .org import _fernet
        try:
            cfg["password"] = _fernet().decrypt(cfg["password_enc"].encode()).decode()
        except Exception:
            cfg["password"] = ""
    return cfg


def effective() -> dict:
    """Which mail server is in use right now: {provider, host, port, user, password, sender, security, source}."""
    cfg = saved_settings()
    if cfg:
        return {**cfg, "source": "owner"}
    if PROVIDER == "smtp":
        user = os.getenv("MAIL_USER", "")
        return {"provider": "smtp", "host": os.getenv("MAIL_HOST", ""), "port": int(os.getenv("MAIL_PORT", "587")), "user": user, "password": os.getenv("MAIL_PASSWORD", ""),
                "sender": os.getenv("MAIL_FROM", user), "security": "starttls", "source": "environment"}
    return {"provider": "outbox", "source": "none"}


def send_mail(to: str, subject: str, body: str) -> None:
    cfg = effective()
    if cfg["provider"] == "smtp":
        if not (cfg.get("host") and cfg.get("sender")):
            raise MailError("Email is not configured on this server")
        msg = EmailMessage()
        msg["To"], msg["From"], msg["Subject"] = to, cfg["sender"], subject
        msg.set_content(body)
        try:
            if cfg.get("security") == "ssl":
                client = smtplib.SMTP_SSL(cfg["host"], int(cfg["port"]), timeout=10, context=ssl.create_default_context())
            else:
                client = smtplib.SMTP(cfg["host"], int(cfg["port"]), timeout=10)
            with client as s:
                if cfg.get("security") == "starttls":
                    s.starttls(context=ssl.create_default_context())
                if cfg.get("user"):
                    s.login(cfg["user"], cfg.get("password", ""))
                s.send_message(msg)
        except (smtplib.SMTPException, OSError) as e:
            log.warning("Email to %s failed: %s", to, e)
            raise MailError("Could not send the email. Try again in a minute.", reason=f"{type(e).__name__}: {e}")
        return
    with open(OUTBOX, "a", encoding="utf8") as f:                        # development outbox
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  to {to}  [{subject}] {body}\n")


def mask(email: str) -> str:
    name, _, dom = email.partition("@")
    return (name[:2] + "•" * max(1, len(name) - 2)) + "@" + dom
