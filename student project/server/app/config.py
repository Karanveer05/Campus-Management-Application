"""Central configuration, read from environment variables."""
import json
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'campus.db'}")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", BASE_DIR / "uploads"))

# The key that signs sign-in tokens. Anyone who knows it can sign in as anyone, so it is never a value written in the project:
# JWT_SECRET from the environment, or else a random key made on the first start and kept in server/.jwt_secret (gitignored), so sign-ins survive a restart.
_PLACEHOLDERS = {"", "change-this-to-a-long-random-string-before-real-use"}


def _jwt_secret() -> str:
    env = os.getenv("JWT_SECRET", "")
    if env not in _PLACEHOLDERS:
        return env
    path = BASE_DIR / ".jwt_secret"
    try:
        if not path.exists():
            path.write_text(secrets.token_urlsafe(48), encoding="utf-8")
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return secrets.token_urlsafe(48)                                     # a read-only disk: a fresh key, good until the next restart


JWT_SECRET = _jwt_secret()
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

# Teacher self-registration is refused unless this invite code is configured.
TEACHER_INVITE_CODE = os.getenv("TEACHER_INVITE_CODE", "")
# Nobody makes their own account: the owner creates every account with a temporary password. SELF_SIGNUP=1 turns sign-up back on (the automated tests use it).
SELF_SIGNUP = os.getenv("SELF_SIGNUP", "") == "1"

# Teachers with these e-mail addresses (comma separated) are made admins at start: they upload the college documents the assistant answers from.
ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}

# Times in Excel sheets and notifications are shown this many minutes ahead of UTC (330 = India, UTC+5:30).
TZ_OFFSET_MIN = int(os.getenv("TZ_OFFSET_MIN", "330"))

# Where database backups are kept (a folder next to the database by default).
BACKUP_DIR = Path(os.getenv("BACKUP_DIR", BASE_DIR / "backups"))

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024

CORS_ORIGINS = [o for o in os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5500,http://127.0.0.1:5500,http://localhost:8000,http://127.0.0.1:8000",
).split(",") if o]

# Behind a reverse proxy (nginx, a college gateway) every request comes from the proxy's address: set TRUST_PROXY=1 so the sign-in limits use the visitor's real address
# from the X-Forwarded-For header. Never set it when the app is reachable directly, because anyone could then write that header.
TRUST_PROXY = os.getenv("TRUST_PROXY", "0") == "1"

# The API documentation pages (/docs, /openapi.json): off for a real college, on for the demo copy or when API_DOCS=1.
API_DOCS = os.getenv("API_DOCS", os.getenv("DEMO_MODE", "0")) == "1"

# HTTPS: set FORCE_HTTPS=1 for a real college. Plain http:// requests are then redirected to https:// and browsers are told to use https only (HSTS). The encryption itself
# is done by a reverse proxy in front of the app (see DEPLOY.md) or by uvicorn with --ssl-keyfile/--ssl-certfile. /api/health is never redirected (for monitors).
FORCE_HTTPS = os.getenv("FORCE_HTTPS", "0") == "1"


# Live meetings run on a LiveKit media server (tools/livekit). The app and that server must use the SAME key and secret. They are LIVEKIT_API_KEY / LIVEKIT_API_SECRET
# from the environment, or else the pair that secure_meetings.bat made (server/.livekit_keys, git-ignored, and written into tools/livekit/livekit.yaml too).
# Only when neither exists does the well-known development pair apply: fine on a laptop, flagged as a failure by check_production.bat.
DEV_LIVEKIT = ("campus365", "campus365-dev-secret-change-me-in-production-0123456789")


def _livekit_keys() -> tuple[str, str]:
    key, secret = os.getenv("LIVEKIT_API_KEY", ""), os.getenv("LIVEKIT_API_SECRET", "")
    if key and secret:
        return key, secret
    try:
        d = json.loads((BASE_DIR / ".livekit_keys").read_text(encoding="utf-8"))
        if d.get("key") and d.get("secret"):
            return d["key"], d["secret"]
    except (OSError, ValueError, AttributeError):
        pass
    return DEV_LIVEKIT


LIVEKIT_API_KEY, LIVEKIT_API_SECRET = _livekit_keys()
LIVEKIT_DEV_KEYS = (LIVEKIT_API_KEY, LIVEKIT_API_SECRET) == DEV_LIVEKIT
LIVEKIT_API_URL = os.getenv("LIVEKIT_API_URL", "http://127.0.0.1:7880")        # how this server talks to LiveKit
LIVEKIT_PUBLIC_URL = os.getenv("LIVEKIT_PUBLIC_URL", "")                      # how browsers reach it, e.g. wss://meet.college.edu (default: ws://<this host>:7880)


# Nightly look at the college website (timetable now, syllabus later). Off by switching COLLEGE_SYNC=0.
COLLEGE_SYNC_ENABLED = os.getenv("COLLEGE_SYNC", "1") == "1"
COLLEGE_SYNC_HOUR = int(os.getenv("COLLEGE_SYNC_HOUR", "2"))                 # local time of the server, 0-23

# The demo copy only (start_demo.bat sets it): /?demo=<staff ID or email> opens a tab already signed in as a demo person. Never set it for real data.
DEMO_MODE = os.getenv("DEMO_MODE", "0") == "1"
