"""Is this installation ready for real use? Reads the same settings the server will use and says what is still missing.

    check_production.bat

PASS = fine, WARN = should be looked at, FAIL = do not go live before this is fixed. The exit code is 1 when anything FAILs.
(Put the real settings in production_settings.bat: start_server.bat and this check both read it.)"""
import os
import sys
from pathlib import Path

from sqlalchemy import select

from app import config
from app.services import mailer, sms

ROOT = Path(config.BASE_DIR).parent


def checks() -> list[tuple[str, str, str, str]]:
    """(level, name, what was found, how to fix it); level is PASS, WARN or FAIL."""
    out = []
    add = lambda level, name, found, fix="": out.append((level, name, found, fix))

    env_jwt = os.getenv("JWT_SECRET", "")
    if env_jwt and env_jwt not in config._PLACEHOLDERS:
        add("PASS", "Sign-in key", "set in the environment", "")
    elif (config.BASE_DIR / ".jwt_secret").exists():
        add("PASS", "Sign-in key", "private random key in server\\.jwt_secret", "")
    else:
        add("WARN", "Sign-in key", "will be made on the first start", "Start the app once, or set JWT_SECRET.")

    add("FAIL" if config.LIVEKIT_DEV_KEYS else "PASS", "Video meeting key", "the public development key is in use" if config.LIVEKIT_DEV_KEYS else "private key in use",
        "Run secure_meetings.bat, then restart start_server.bat and start_meetings.bat." if config.LIVEKIT_DEV_KEYS else "")
    pub = config.LIVEKIT_PUBLIC_URL
    add("PASS" if pub.startswith("wss://") else "WARN", "Video meeting address", pub or "not set (browsers use ws://<server>:7880)",
        "" if pub.startswith("wss://") else "Behind HTTPS set LIVEKIT_PUBLIC_URL=wss://meet.your-college.edu (browsers refuse insecure video on an https page).")

    add("PASS" if config.FORCE_HTTPS else "FAIL", "HTTPS", "plain http is redirected to https" if config.FORCE_HTTPS else "plain http is allowed",
        "" if config.FORCE_HTTPS else "Put the app behind HTTPS (see DEPLOY.md), then set FORCE_HTTPS=1 in production_settings.bat.")
    if config.FORCE_HTTPS and not config.TRUST_PROXY:
        add("WARN", "Reverse proxy", "TRUST_PROXY is off", "If a proxy (Caddy, nginx) does the HTTPS, set TRUST_PROXY=1, or every visitor looks like the proxy and shares one sign-in limit.")
    elif config.TRUST_PROXY and not config.FORCE_HTTPS:
        add("WARN", "Reverse proxy", "TRUST_PROXY is on without FORCE_HTTPS", "Only turn TRUST_PROXY on when a proxy really sits in front of the app.")

    demo = os.getenv("DEMO_MODE", "0") == "1"
    add("FAIL" if demo else "PASS", "Demo mode", "ON: anyone can sign in as a demo person" if demo else "off", "Remove DEMO_MODE from the settings." if demo else "")
    add("WARN" if config.API_DOCS else "PASS", "API documentation pages", "public (/docs)" if config.API_DOCS else "off", "Remove API_DOCS from the settings." if config.API_DOCS else "")

    code = config.TEACHER_INVITE_CODE
    weak = bool(code) and (code.lower() in {"teacher2026", "teacher", "invite", "invite-123"} or len(code) < 12)
    open_ = config.SELF_SIGNUP
    add("FAIL" if open_ else "PASS", "Self sign-up", "OPEN: anyone can make a student account (and a teacher account with the invite code)" if open_ else "closed: every account is made by the owner with a temporary password",
        "Remove SELF_SIGNUP=1 from the settings." if open_ else "")
    add("WARN" if open_ and code else "PASS", "Teacher self-sign-up", ("open with the invite code" + (" (easy to guess!)" if weak else "")) if open_ and code else "closed: teachers come from the owner's staff list",
        "Remove TEACHER_INVITE_CODE so only staff the owner uploads can sign in." if open_ and code else "")

    mail = mailer.effective()
    add("PASS" if mail.get("provider") == "smtp" and mail.get("host") else "FAIL", "Email (reset codes)", f"{mail.get('provider')} ({mail.get('source')})",
        "" if mail.get("provider") == "smtp" and mail.get("host") else "Owner → Email setup (SMTP host, user, password), or MAIL_PROVIDER=smtp with MAIL_HOST / MAIL_USER / MAIL_PASSWORD / MAIL_FROM.")
    real_sms = sms.PROVIDER == "twilio" and all(os.getenv(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"))
    add("PASS" if real_sms else "WARN", "SMS (codes)", sms.PROVIDER if real_sms else f"{sms.PROVIDER}: messages are only written to a log file",
        "" if real_sms else "SMS_PROVIDER=twilio with TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN / TWILIO_FROM (email alone is enough if students and staff use email).")

    url = config.DATABASE_URL
    db_file = Path(url.split("sqlite:///", 1)[1]) if url.startswith("sqlite:///") else None
    is_demo_db = "campus_demo" in url or (db_file is not None and "demo" in [p.lower() for p in db_file.parts])
    if is_demo_db:
        add("FAIL", "Database", "this is the DEMO database", "Run the real app with start_server.bat (server\\campus.db), not the demo.")
    elif db_file is not None and not db_file.exists():
        add("WARN", "Database", f"{db_file} does not exist yet", "It is created on the first start; then run setup_owner.bat.")
    else:
        add("PASS", "Database", str(db_file) if db_file else "external database", "")
    try:
        from app.database import SessionLocal
        from app.models import User
        from app.services import policy
        with SessionLocal() as db:
            add("PASS" if db.scalar(select(User.id).where(User.role == "owner")) else "WARN", "College owner", "registered" if db.scalar(select(User.id).where(User.role == "owner")) else "not registered yet",
                "" if db.scalar(select(User.id).where(User.role == "owner")) else "Run setup_owner.bat.")
            on = policy.get_policy(db).get("backup_auto")
            add("PASS" if on else "WARN", "Nightly backup", "on" if on else "off", "" if on else "Owner → College rules → turn on the nightly backup.")
    except Exception as e:
        add("WARN", "Database content", f"could not be read ({type(e).__name__})", "Start the app once, then check again.")

    gi = (config.BASE_DIR / ".gitignore").read_text(encoding="utf-8", errors="ignore") if (config.BASE_DIR / ".gitignore").exists() else ""
    missing = [f for f in (".jwt_secret", ".staff_key", ".livekit_keys", "*.db", "backups/") if f not in gi]
    add("PASS" if not missing else "FAIL", "Secrets kept out of git", "all listed in .gitignore" if not missing else "not ignored: " + ", ".join(missing), "" if not missing else "Add them to server\\.gitignore.")
    return out


def main() -> int:
    rows = checks()
    width = max(len(r[1]) for r in rows)
    for level, name, found, fix in rows:
        print(f"{level:4s}  {name:<{width}}  {found}")
        if fix:
            print(f"      {'':<{width}}  → {fix}")
    n = {k: sum(1 for r in rows if r[0] == k) for k in ("PASS", "WARN", "FAIL")}
    print(f"\n{n['PASS']} fine, {n['WARN']} to look at, {n['FAIL']} must be fixed before going live.")
    return 1 if n["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
