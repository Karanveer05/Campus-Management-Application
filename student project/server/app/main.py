import asyncio
import math
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .database import Base, engine
from .services.migrate import ensure_columns, match_staff_ids, migrate_data, mark_admins, quiz_table_after, quiz_table_before
from .routers import preview  # noqa: E402  (the in-app file viewer)
from .routers import (deptchange, hod, owner_system, owner, forms, expenses, fitness, collegebot as collegebot_router, files as files_router, selfstudy, announcements, assignments, attendance, auth, chat, chat_extra, college, dashboard, events, exams, leaves, lessonplans, mentor, meeting_extra, meetings, notifications, passcode, people, profile,
                      targeting, teachers, timetable, todos)

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent


@asynccontextmanager
async def lifespan(_):
    quiz_table_before(engine)
    Base.metadata.create_all(engine)
    quiz_table_after(engine)
    ensure_columns(engine, Base.metadata)  # adds new columns to an existing database
    migrate_data(engine)
    match_staff_ids()                                        # staff IDs follow a move to another department
    mark_admins(engine, config.ADMIN_EMAILS)
    from .services import books as _books
    _books.repair_stored()                                  # mend odd letters in books read by an older version
    tasks = []
    from .services.scheduler import backup_loop, nightly_loop, reminder_loop
    tasks.append(asyncio.create_task(reminder_loop()))
    tasks.append(asyncio.create_task(backup_loop()))     # gym and meal reminders, every minute
    if config.COLLEGE_SYNC_ENABLED:                        # the nightly look at the college website
        tasks.append(asyncio.create_task(nightly_loop()))
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="Campus API", lifespan=lifespan, **({} if config.API_DOCS else {"docs_url": None, "redoc_url": None, "openapi_url": None}))
@app.middleware("http")
async def revalidate_pages(request, call_next):
    """The app's own pages, scripts and styles are re-checked on every load, so an update shows up at once instead of an old cached copy."""
    if config.FORCE_HTTPS and request.url.path != "/api/health":
        proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() if config.TRUST_PROXY else ""
        if (proto or request.url.scheme) != "https":
            return RedirectResponse(str(request.url.replace(scheme="https")), status_code=308)       # 308 keeps a POST a POST
    resp = await call_next(request)
    if config.FORCE_HTTPS:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")   # the browser will not use plain http for this site for a year
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")                  # a file is never run as something it is not
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")                      # no other site can show the app inside a frame (clickjacking)
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.path == "/" or request.url.path.startswith(("/js/", "/css/", "/views/")):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def _safe_detail(v):
    """A validation error as JSON that can always be sent: NaN / Infinity (which JSON cannot carry, and which used to turn a 422 into a 500) become text,
    and a long input is not echoed back in full (a 50,000-character message came straight back in the error)."""
    if isinstance(v, float) and not math.isfinite(v):
        return str(v)
    if isinstance(v, str) and len(v) > 200:
        return v[:200] + "…"
    if isinstance(v, dict):
        return {k: _safe_detail(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_safe_detail(x) for x in v]
    return v


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": _safe_detail(jsonable_encoder(exc.errors()))})


app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])

app.include_router(auth.router)
app.include_router(auth.demo_router)
app.include_router(passcode.router)
app.include_router(college.router)
app.include_router(selfstudy.router)
app.include_router(files_router.router)
app.include_router(collegebot_router.router)
app.include_router(meetings.router)
app.include_router(meeting_extra.router)
app.include_router(owner.router)
app.include_router(owner_system.router)
app.include_router(owner_system.public_router)
app.include_router(owner.staff_router)
app.include_router(hod.router)
app.include_router(hod.docs_router)
app.include_router(deptchange.router)
app.include_router(forms.router)
app.include_router(forms.student_router)
app.include_router(dashboard.router)
app.include_router(preview.router)
for r in (targeting, timetable, assignments, attendance, announcements, notifications, profile, teachers, mentor,
          exams, events, expenses, fitness, leaves, lessonplans, todos, people, chat, chat_extra):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# Serve the existing frontend from the same origin (no CORS needed): http://localhost:8000
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


# Only these folders are public; never mount FRONTEND_DIR itself (it contains server/, the DB and .git).
app.mount("/css", StaticFiles(directory=FRONTEND_DIR / "css"), name="css")
app.mount("/js", StaticFiles(directory=FRONTEND_DIR / "js"), name="js")
app.mount("/views", StaticFiles(directory=FRONTEND_DIR / "views"), name="views")
app.mount("/pwa", StaticFiles(directory=FRONTEND_DIR / "pwa"), name="pwa")            # the phone app: manifest and icons


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    """Served from the root so it may look after the whole app (what lets a phone install it)."""
    return FileResponse(FRONTEND_DIR / "pwa" / "sw.js", media_type="application/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(FRONTEND_DIR / "pwa" / "favicon.png", media_type="image/png")
