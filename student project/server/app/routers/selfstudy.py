"""Self study: books, the study plan with its clock times, the daily quiz, and 'ask about a topic'."""
import json
import random
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user, require_student, require_teacher
from ..models import Book, CurriculumSubject, Exam, ExamRecipient, PyqPaper, PyqQuestion, QuizAttempt, StudyBlock, StudyExam, StudyRoutine, StudySettings, User
from ..services import books as bookslib
from ..services import bookfetch, pyq as pyqlib, quizgen, studyplan
from ..services.common import now_utc
from .college import _dept_of, syllabus_mine

router = APIRouter(prefix="/api/selfstudy", tags=["self study"])
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


# ---------------------------------------------------------------------------------- the student's subjects
def my_subjects(db: Session, user: User) -> list[dict]:
    """The subjects on the timetable that have a syllabus with units, as {title, key, units}."""
    out = []
    for s in syllabus_mine(None, user, db)["subjects"]:
        units = s.get("units") or []
        if units:
            out.append({"title": s["title"], "key": bookslib.subject_key(s["title"]), "code": s.get("code"), "printed": s.get("printed"), "units": units,
                        "books": s.get("books") or [], "reference": s.get("reference") or [], "online": s.get("online") or []})
    return out


def _subject(db: Session, user: User, key: str) -> dict:
    sub = next((s for s in my_subjects(db, user) if s["key"] == key), None)
    if not sub:
        raise HTTPException(404, "That subject is not on your timetable with a syllabus.")
    return sub


def _settings(db: Session, user: User) -> StudySettings:
    row = db.get(StudySettings, user.id)
    if not row:
        row = StudySettings(user_id=user.id)
        db.add(row)
        db.commit()
    return row


def _settings_out(s: StudySettings) -> dict:
    return {"hours_per_day": s.hours_per_day, "window_start": s.window_start, "window_end": s.window_end, "weekend_start": s.weekend_start, "weekend_end": s.weekend_end}


class SettingsIn(BaseModel):
    hours_per_day: float = Field(ge=0.5, le=12)
    window_start: str = Field(pattern=HHMM)
    window_end: str = Field(pattern=HHMM)
    weekend_start: str = Field(pattern=HHMM)
    weekend_end: str = Field(pattern=HHMM)


@router.get("/settings")
def get_settings(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return _settings_out(_settings(db, user))


@router.put("/settings")
def put_settings(body: SettingsIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    if studyplan.mins(body.window_end) <= studyplan.mins(body.window_start) or studyplan.mins(body.weekend_end) <= studyplan.mins(body.weekend_start):
        raise HTTPException(422, "The end of the study window must be after its start.")
    s = _settings(db, user)
    s.hours_per_day, s.window_start, s.window_end, s.weekend_start, s.weekend_end, s.updated_at = body.hours_per_day, body.window_start, body.window_end, body.weekend_start, body.weekend_end, now_utc()
    db.commit()
    return _settings_out(s)


# ---------------------------------------------------------------------------------- routines: the days and time of each subject
def _routine_out(r: StudyRoutine | None) -> dict | None:
    return {"days": json.loads(r.days_json), "start": r.start, "hours": r.hours} if r and json.loads(r.days_json) else None


class RoutineIn(BaseModel):
    days: list[int] = Field(default=[], max_length=7)
    start: str = Field(default="17:00", pattern=HHMM)
    hours: float = Field(default=1.0, ge=0.5, le=4)


@router.put("/routines/{key}")
def put_routine(key: str, body: RoutineIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """The weekdays and the clock time at which the student studies one subject. The answer says on which of those days the time clashes with something."""
    _subject(db, user, key)
    days = sorted({d for d in body.days if 0 <= d <= 6})
    row = db.scalar(select(StudyRoutine).where(StudyRoutine.user_id == user.id, StudyRoutine.subject_key == key))
    if not days:
        if row:
            db.delete(row)
            db.commit()
        return {"ok": True, "routine": None, "checks": []}
    if studyplan.mins(body.start) + round(body.hours * 60) > 23 * 60 + 59:
        raise HTTPException(422, "That session would run past midnight.")
    row = row or StudyRoutine(user_id=user.id, subject_key=key)
    row.days_json, row.start, row.hours = json.dumps(days), body.start, body.hours
    db.add(row)
    db.commit()
    return {"ok": True, "routine": _routine_out(row), "checks": _routine_checks(db, user, row)}


def _routine_checks(db: Session, user: User, r: StudyRoutine) -> list[dict]:
    """For each chosen weekday: does the time fit on the next such day, and if not what is in the way and where it would move to."""
    st = _settings(db, user)
    out, today = [], date.today()
    for wd in json.loads(r.days_json):
        d = today + timedelta(days=(wd - today.weekday()) % 7)
        got = studyplan.time_for(db, user.id, d, r.start, r.hours, _window(st, d), [])
        item = {"weekday": wd, "name": studyplan.DAY_NAMES[wd], "ok": bool(got and not got[2])}
        if got and got[2]:
            item.update(why=got[2], moved_to=got[0], hours=got[1])
        elif not got:
            item.update(why="Nothing is free that day", moved_to=None)
        out.append(item)
    return out


# ---------------------------------------------------------------------------------- exams: dates and what each covers
def _suggest(db: Session, user: User, title: str) -> dict[str, str]:
    """Dates from the Examinations page that look like this subject's MST 1, MST 2 or final."""
    out: dict[str, str] = {}
    key = bookslib.subject_key(title)
    rows = db.scalars(select(Exam).join(ExamRecipient, ExamRecipient.exam_id == Exam.id).where(ExamRecipient.student_id == user.id, Exam.exam_date >= date.today().isoformat()).order_by(Exam.exam_date)).all()
    for e in rows:
        if bookslib.subject_key(e.subject) != key:
            continue
        n = e.name.lower()
        kind = "final" if re.search(r"final|end\s*sem|\bese\b", n) else "mst2" if re.search(r"mst\W*(2|ii)\b|mid\W*(2|ii)\b|unit test\W*(2|ii)\b|second", n) else "mst1" if re.search(r"mst|mid|unit test|first|\b1\b|\bi\b", n) else None
        if kind and kind not in out:
            out[kind] = e.exam_date
    return out


@router.get("/exams")
def exams(user: User = Depends(require_student), db: Session = Depends(get_db)):
    saved = {(e.subject_key, e.kind): e for e in db.scalars(select(StudyExam).where(StudyExam.user_id == user.id))}
    routines = {r.subject_key: r for r in db.scalars(select(StudyRoutine).where(StudyRoutine.user_id == user.id))}
    subs = []
    for s in my_subjects(db, user):
        scope = studyplan.default_scope(s["units"])
        parts = studyplan.unit_parts(s["units"])
        ex = {}
        for kind in studyplan.KINDS:
            row = saved.get((s["key"], kind))
            ex[kind] = {"date": row.exam_date if row else None, "units": json.loads(row.units_json) if row else scope[kind]}
        subs.append({"title": s["title"], "key": s["key"], "routine": _routine_out(routines.get(s["key"])), "units": [{"no": u["no"], "title": u["title"], "hours": u.get("hours"), "topics": len(u.get("topics") or []), "part": parts[u["no"]]} for u in s["units"]],
                     "exams": ex, "suggest": _suggest(db, user, s["title"])})
    return {"subjects": subs, "kinds": studyplan.KINDS, "settings": _settings_out(_settings(db, user))}


class ExamIn(BaseModel):
    kind: str
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    units: list[int] = Field(default=[], max_length=40)


@router.put("/exams/{key}")
def put_exam(key: str, body: ExamIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    if body.kind not in studyplan.KINDS:
        raise HTTPException(422, "The exam must be MST 1, MST 2 or the final.")
    sub = _subject(db, user, key)
    row = db.scalar(select(StudyExam).where(StudyExam.user_id == user.id, StudyExam.subject_key == key, StudyExam.kind == body.kind))
    if body.date is None:
        if row:
            db.delete(row)
            db.commit()
        return {"ok": True}
    try:
        date.fromisoformat(body.date)
    except ValueError:
        raise HTTPException(422, "That is not a real date.")
    valid = {u["no"] for u in sub["units"]}
    units = [n for n in body.units if n in valid] or studyplan.default_scope(sub["units"])[body.kind]
    row = row or StudyExam(user_id=user.id, subject=sub["title"], subject_key=key, kind=body.kind)
    row.exam_date, row.units_json = body.date, json.dumps(sorted(set(units)))
    db.add(row)
    db.commit()
    return {"ok": True, "units": sorted(set(units))}


# ---------------------------------------------------------------------------------- the plan
def _block_out(b: StudyBlock) -> dict:
    return {"id": b.id, "subject": b.subject, "key": b.subject_key, "exam": studyplan.KINDS.get(b.exam_kind, ""), "exam_date": b.exam_date, "unit": b.unit_no, "topic": b.topic,
            "revision": b.revision, "day": b.day, "hours": b.hours, "start": b.start, "end": b.end, "status": b.status}


@router.post("/plan/build")
def build_plan(user: User = Depends(require_student), db: Session = Depends(get_db)):
    """(Re)make the plan. A subject with a weekly routine gets its topics put into those days at that time (moved to a free time when something is on); a subject
    with only exam dates is spread by the hours-a-day setting and its times are picked by the student. Sessions already done or skipped stay."""
    today = date.today()
    st = _settings(db, user)
    subs = {s["key"]: s for s in my_subjects(db, user)}
    weighted = []
    for k, sub_ in subs.items():                                   # units that carry more marks in the previous papers get more study hours
        a = _pyq_analysis(db, user, sub_, "all")
        if a and a["matched"] >= 5:
            sub_["weights"] = pyqlib.unit_factors(a)
            weighted.append(sub_["title"])
    routines = {r.subject_key: {"days": json.loads(r.days_json), "start": r.start, "hours": r.hours} for r in db.scalars(select(StudyRoutine).where(StudyRoutine.user_id == user.id)) if r.subject_key in subs and json.loads(r.days_json)}
    saved = db.scalars(select(StudyExam).where(StudyExam.user_id == user.id)).all()
    by_subject: dict[str, dict] = {}
    for e in saved:
        if e.subject_key in subs:
            by_subject.setdefault(e.subject_key, {})[e.kind] = {"date": e.exam_date, "units": json.loads(e.units_json)}
    auto = {k: v for k, v in by_subject.items() if k not in routines}
    if not routines and not auto:
        raise HTTPException(409, "Choose the days and the time you study at least one subject first.")
    db.execute(delete(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.status == "planned", StudyBlock.day >= today.isoformat()))
    blocks, warn, info = [], [], {"subjects": [], "moved": [], "dropped": [], "notes": []}
    if routines:
        now = datetime.now()
        blocks, info = studyplan.routine_plan(db, user.id, today, now.hour * 60 + now.minute, [subs[k] for k in routines], routines, by_subject, lambda d: _window(st, d))
        warn += info["notes"]
        for r in info["subjects"]:
            if r["left"]:
                warn.append(f"{r['subject']}: {r['left']} sessions of topics did not fit before {r['until']} ({r['per_week']:g} h a week is chosen). Add a day or more hours a day, or move the exam date. Left out: " + "; ".join(r["left_out"][:3]) + ".")
        if info["dropped"]:
            warn.append("No free time, so these days have no session: " + "; ".join(info["dropped"][:4]) + (f" (+{len(info['dropped']) - 4} more)" if len(info["dropped"]) > 4 else "") + ".")
    n_auto = 0
    if auto:
        tasks, notes = [], []
        for key, exams_ in auto.items():
            t, n = studyplan.build_tasks(subs[key]["title"], key, subs[key]["units"], exams_, today, subs[key].get("weights"))
            tasks += t
            notes += n
        warn += notes
        if tasks:
            auto_blocks, ainfo = studyplan.schedule(tasks, today, st.hours_per_day)
            blocks += auto_blocks
            info = {**info, **ainfo}
            n_auto = len(auto_blocks)
            if ainfo["unscheduled"]:
                warn.append(f"There is not enough time for {len(auto)} subject(s) without fixed days: about {ainfo['needed']} hours are needed but you have {ainfo['available']} hours at {st.hours_per_day:g} hours a day. Choose days and a time for them, or add hours.")
    if not blocks:
        raise HTTPException(409, "Nothing to plan: every exam date you set has passed. Set new dates, or choose days for a subject with no exam date.")
    db.add_all(StudyBlock(user_id=user.id, **b) for b in blocks)
    db.commit()
    if weighted:
        warn.append("Study time follows the marks in your previous papers for " + ", ".join(weighted[:3]) + ": units that carry more marks got more hours, units never asked fewer.")
    return {"blocks": len(blocks), "info": info, "warnings": warn, "moved": info["moved"], "auto_sessions": n_auto}


@router.get("/plan")
def get_plan(frm: str | None = None, to: str | None = None, user: User = Depends(require_student), db: Session = Depends(get_db)):
    start = frm or date.today().isoformat()
    end = to or (date.fromisoformat(start) + timedelta(days=13)).isoformat()
    rows = db.scalars(select(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.day >= start, StudyBlock.day <= end).order_by(StudyBlock.day, StudyBlock.start, StudyBlock.id)).all()
    days: dict[str, list] = {}
    for b in rows:
        days.setdefault(b.day, []).append(_block_out(b))
    total = db.scalars(select(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.status != "skipped", StudyBlock.day >= date.today().isoformat())).all()
    done = db.scalars(select(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.status == "done")).all()
    return {"from": start, "to": end, "days": [{"day": d, "weekday": date.fromisoformat(d).strftime("%a"), "blocks": bl, "hours": round(sum(x["hours"] for x in bl), 1)} for d, bl in sorted(days.items())],
            "upcoming_hours": round(sum(b.hours for b in total if b.status == "planned"), 1), "done_hours": round(sum(b.hours for b in done), 1), "has_plan": bool(total)}


def _window(st: StudySettings, day: date) -> tuple[str, str]:
    return (st.weekend_start, st.weekend_end) if day.weekday() >= 5 else (st.window_start, st.window_end)


@router.get("/day/{day}")
def day_view(day: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """One day: the study sessions planned, what already takes the student's time, the free stretches in their study window, and for each session the start times that fit."""
    try:
        d = date.fromisoformat(day)
    except ValueError:
        raise HTTPException(422, "That is not a real date.")
    st = _settings(db, user)
    blocks = db.scalars(select(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.day == day).order_by(StudyBlock.start, StudyBlock.id)).all()
    busy = studyplan.busy_intervals(db, user.id, d)
    free = studyplan.free_intervals(busy, _window(st, d))
    out = []
    for b in blocks:
        o = _block_out(b)
        if b.status == "planned":
            mine = studyplan.free_intervals(studyplan.busy_intervals(db, user.id, d, skip_block_id=b.id), _window(st, d))
            o["options"] = studyplan.slot_options(mine, b.hours)
        out.append(o)
    return {"day": day, "weekday": d.strftime("%A"), "window": list(_window(st, d)), "busy": busy, "free": free, "blocks": out}


@router.get("/week")
def week_view(start: str | None = None, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """One week, Monday to Sunday, with the college timetable and the self study sessions together, each item with its category."""
    try:
        d0 = date.fromisoformat(start) if start else date.today()
    except ValueError:
        raise HTTPException(422, "That is not a real date.")
    monday = d0 - timedelta(days=d0.weekday())
    days, totals = [], {}
    for i in range(7):
        d = monday + timedelta(days=i)
        items = [{"start": b["start"], "end": b["end"], "kind": b["kind"], "title": b["title"], "sub": b["sub"], "why": b["why"]} for b in studyplan.busy_intervals(db, user.id, d)]
        loose = db.scalars(select(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.day == d.isoformat(), StudyBlock.start.is_(None), StudyBlock.status == "planned")).all()
        done = {b.id for b in db.scalars(select(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.day == d.isoformat(), StudyBlock.status == "done"))}
        for it in items:
            totals[it["kind"]] = totals.get(it["kind"], 0) + 1
        days.append({"day": d.isoformat(), "weekday": studyplan.DAY_NAMES[i], "items": items, "untimed": [{"id": b.id, "topic": b.topic, "subject": b.subject, "hours": b.hours} for b in loose],
                     "done": len(done), "study_hours": round(sum(studyplan.mins(x["end"]) - studyplan.mins(x["start"]) for x in items if x["kind"] == "study") / 60, 1)})
    return {"start": monday.isoformat(), "end": (monday + timedelta(days=6)).isoformat(), "days": days, "totals": totals}


class BlockIn(BaseModel):
    start: str | None = Field(default=None, pattern=HHMM)
    clear: bool = False
    day: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    status: str | None = None


@router.put("/blocks/{bid}")
def put_block(bid: int, body: BlockIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    b = db.get(StudyBlock, bid)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Study session not found")
    if body.status:
        if body.status not in ("planned", "done", "skipped"):
            raise HTTPException(422, "The status must be planned, done or skipped.")
        b.status = body.status
    if body.day and body.day != b.day:
        if b.exam_date and date.fromisoformat(body.day) >= date.fromisoformat(b.exam_date):
            raise HTTPException(409, f"That day is on or after the exam ({b.exam_date}).")
        b.day, b.start, b.end = body.day, None, None
    if body.clear:
        b.start = b.end = None
    if body.start:
        end_m = studyplan.mins(body.start) + round(b.hours * 60)
        if end_m > 23 * 60 + 59:
            raise HTTPException(409, "That would run past midnight.")
        end = studyplan.hhmm(end_m)
        hits = studyplan.clash(studyplan.busy_intervals(db, user.id, date.fromisoformat(b.day), skip_block_id=b.id), body.start, end)
        if hits:
            raise HTTPException(409, "Clashes with " + "; ".join(f"{h['why']} ({h['start']}-{h['end']})" for h in hits[:3]) + ". Choose a free time.")
        b.start, b.end = body.start, end
    db.commit()
    return _block_out(b)


# ---------------------------------------------------------------------------------- books
def _book_out(b: Book, user: User) -> dict:
    return {"id": b.id, "subject": b.subject, "title": b.title, "filename": b.filename, "status": b.status, "note": b.note, "pages": b.pages, "passages": b.passages, "private": b.private,
            "mine": b.uploaded_by == user.id, "from_file": b.file_id is not None, "created_at": b.created_at.isoformat()}


@router.get("/catalogue")
def catalogue(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The course titles of the person's department (what a book can be added to)."""
    dept = _dept_of(user)
    titles = sorted({r.title for r in db.scalars(select(CurriculumSubject).where(CurriculumSubject.dept == dept)) if "lab" not in r.title.lower()})
    return {"dept": dept, "titles": titles}


@router.get("/books")
def list_books(key: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    dept = _dept_of(user)
    rows = db.scalars(select(Book).where(Book.dept == dept).order_by(Book.created_at.desc())).all()
    rows = [b for b in rows if (not b.private or b.uploaded_by == user.id) and (key is None or b.subject_key == key)]
    return [_book_out(b, user) for b in rows]


@router.post("/books", status_code=201)
async def add_book(background: BackgroundTasks, subject: str = Form(..., min_length=2, max_length=160), title: str = Form("", max_length=200), file: UploadFile = File(...),
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A teacher's book is shared with the department's students of that subject; a student's own book is private."""
    data = await file.read(bookslib.MAX_BYTES + 1)
    if len(data) > bookslib.MAX_BYTES:
        raise HTTPException(413, "That file is too large (60 MB is the most).")
    if not (file.filename or "").lower().endswith(".pdf") or not data.startswith(b"%PDF"):
        raise HTTPException(422, "Upload the book as a PDF.")
    b = Book(dept=_dept_of(user), subject=subject.strip(), subject_key=bookslib.subject_key(subject), title=(title.strip() or re.sub(r"\.pdf$", "", file.filename or "Book", flags=re.I))[:200],
             filename=(file.filename or "")[:200], uploaded_by=user.id, private=user.role == "student")
    db.add(b)
    db.commit()
    background.add_task(bookslib.ingest, b.id, data)
    return _book_out(b, user)


@router.get("/books/search")
async def search_books(q: str = Query(min_length=3, max_length=120), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Openly licensed books (Creative Commons or public domain) that match a subject or topic, and whether each is already in the library."""
    try:
        found = await run_in_threadpool(bookfetch.search_free, q)
    except Exception:
        raise HTTPException(502, "The book search did not answer. Try again in a minute.")
    have = {b.source_url for b in db.scalars(select(Book).where(Book.dept == _dept_of(user), Book.source_url != "")) if not b.private or b.uploaded_by == user.id}
    return {"results": [{**r, "in_library": r["url"] in have} for r in found]}


class FreeBookIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=120)
    subject: str = Field(min_length=2, max_length=160)
    title: str = Field(default="", max_length=200)


@router.post("/books/add-free", status_code=201)
def add_free_book(body: FreeBookIn, background: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add an openly licensed book found by the search: shared when a teacher adds it, private to a student who adds it. It is downloaded and read in the background."""
    if not bookfetch.ID_OK.match(body.identifier):
        raise HTTPException(422, "That is not a book address.")
    url = f"{bookfetch.ARCHIVE}/details/{body.identifier}"
    dept = _dept_of(user)
    same = db.scalars(select(Book).where(Book.dept == dept, Book.source_url == url, Book.subject_key == bookslib.subject_key(body.subject))).all()
    if any((not b.private) or (b.uploaded_by == user.id and user.role == "student") for b in same):          # a shared copy, or the student's own
        raise HTTPException(409, "That book is already in the library for this subject.")
    b = Book(dept=dept, subject=body.subject.strip(), subject_key=bookslib.subject_key(body.subject), title=(body.title.strip() or body.identifier)[:200], filename="", uploaded_by=user.id,
             private=user.role == "student", source_url=url)
    db.add(b)
    db.commit()
    background.add_task(bookfetch.add_free_book, b.id, body.identifier)
    return _book_out(b, user)


@router.get("/books/{bid:int}")
def book_status(bid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = db.get(Book, bid)
    if not b or (b.private and b.uploaded_by != user.id) or b.dept != _dept_of(user):
        raise HTTPException(404, "Book not found")
    return _book_out(b, user)


@router.delete("/books/{bid:int}", status_code=204)
def remove_book(bid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = db.get(Book, bid)
    if not b or (b.private and b.uploaded_by != user.id) or b.dept != _dept_of(user):
        raise HTTPException(404, "Book not found")
    if b.file_id is not None:
        raise HTTPException(409, "This book comes from a file in Notes & Files. Remove the file there.")
    if b.uploaded_by != user.id and not (user.role == "teacher" and not b.private):
        raise HTTPException(403, "Only the person who added a book, or a teacher of the department, can remove it.")
    db.delete(b)
    db.commit()


# ---------------------------------------------------------------------------------- the books the syllabus names
@router.get("/syllabus-books")
def syllabus_books(key: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """The textbooks, reference books and online material the syllabus names for a subject, and which of them are already in the library."""
    sub = _subject(db, user, key)
    lib = bookslib.visible_books(db, user.id, _dept_of(user), key)
    return {"subject": sub["title"], **bookfetch.summary_for(sub, lib)}


@router.get("/syllabus-books/all")
def syllabus_books_all(user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """For a teacher: every subject of the department with what its syllabus names and how much of it is in the library."""
    dept = _dept_of(user)
    out = []
    for c in db.scalars(select(CurriculumSubject).where(CurriculumSubject.dept == dept).order_by(CurriculumSubject.semester, CurriculumSubject.title)):
        if "lab" in c.title.lower():
            continue
        data = json.loads(c.data_json or "{}")
        lib = [b for b in db.scalars(select(Book).where(Book.subject_key == bookslib.subject_key(c.title), Book.dept == dept, Book.status == "ready")) if not b.private or b.uploaded_by == user.id]
        info = bookfetch.summary_for(data, lib)
        if info["textbooks"] or info["reference"] or info["online"]:
            out.append({"title": c.title, "semester": c.semester, "books_in_library": len(lib), **info})
    return out


_FETCH: dict[str, dict] = {}


@router.post("/books/fetch-open", status_code=202)
def fetch_open(background: BackgroundTasks, user: User = Depends(require_teacher)):
    """Fetch the free, open PDFs that the department's syllabus links to (MIT OpenCourseWare, NPTEL, open textbooks...). Textbooks are never downloaded."""
    dept = _dept_of(user)
    if _FETCH.get(dept, {}).get("running"):
        raise HTTPException(409, "Already looking for free books. Check back in a few minutes.")
    _FETCH[dept] = {"running": True}

    def run():
        try:
            _FETCH[dept] = {"running": False, **bookfetch.fetch_open_books(dept)}
        except Exception as e:
            _FETCH[dept] = {"running": False, "error": str(e)[:200]}
    background.add_task(run)
    return {"started": True}


@router.get("/books/fetch-open")
def fetch_open_state(user: User = Depends(require_teacher)):
    return _FETCH.get(_dept_of(user), {"running": False})


# ---------------------------------------------------------------------------------- ask about a topic
@router.get("/ask")
def ask(key: str, q: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Quotes from the books of a subject for a question or topic. Nothing is written by the app: every line is the book's own, with its page."""
    q = q.strip()
    if len(q) < 2:
        raise HTTPException(422, "Type a topic or a question.")
    title = next((s["title"] for s in my_subjects(db, user) if s["key"] == key), None) if user.role == "student" else None
    if title is None:
        row = db.scalar(select(Book.subject).where(Book.subject_key == key))
        title = row or key
    res = bookslib.answer(db, user.id, _dept_of(user), title, q)
    return {**res, "subject": title}


# ---------------------------------------------------------------------------------- the quiz
def _covered(db: Session, user: User, sub: dict, day: str) -> tuple[set[int], str]:
    """The units of the syllabus the student has covered up to today: those with a study session that is done, or planned for today or an earlier day.
    With no plan there is no way to know, so the whole syllabus counts."""
    rows = db.scalars(select(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.subject_key == sub["key"], StudyBlock.status != "skipped",
                                               (StudyBlock.status == "done") | (StudyBlock.day <= day))).all()
    nos = {b.unit_no for b in rows if b.unit_no} & {u["no"] for u in sub["units"]}
    return (nos, "plan") if nos else ({u["no"] for u in sub["units"]}, "all")


def _attempt_out(a: QuizAttempt, with_questions: bool = True) -> dict:
    qs = json.loads(a.questions_json)
    out = {"id": a.id, "subject": a.subject, "key": a.subject_key, "day": a.day, "attempt": a.attempt, "total": a.total, "score": a.score, "finished": a.finished_at is not None,
           "covered": json.loads(a.scope_json or "{}")}
    if with_questions:
        out["questions"] = [quizgen.public(q) for q in qs]
    if a.finished_at:
        out["result"] = quizgen.grade(qs, json.loads(a.answers_json))
    return out


def _new_quiz(db: Session, user: User, sub: dict, day: str) -> QuizAttempt:
    key = sub["key"]
    earlier = db.scalars(select(QuizAttempt).where(QuizAttempt.user_id == user.id, QuizAttempt.subject_key == key, QuizAttempt.day == day).order_by(QuizAttempt.attempt)).all()
    number = (earlier[-1].attempt + 1) if earlier else 1
    seed = f"{user.id}-{day}-{key}-{number}"
    n = random.Random("n" + seed).randint(10, 20)
    nos, scope = _covered(db, user, sub, day)
    units = [u for u in sub["units"] if u["no"] in nos]
    topics = " ".join(u["title"] + " " + " ".join(u.get("topics") or []) for u in units)
    found = bookslib.visible_books(db, user.id, _dept_of(user), key)
    passages, idf = [], None
    if found:
        idx = bookslib.index_for(db, found)
        passages = idx.search(topics, k=60, min_score=0.03)
        if len(passages) < 6:                                      # the books say little about these units: add some, so there is still a quiz
            have = {p["id"] for p in passages}
            passages += [dict(it, score=0) for it in idx.items if it["id"] not in have][:30]
        idf = idx.idf()
    qs = quizgen.make_quiz(passages, sub["units"], min(40, n * 2), seed, idf, nos)
    seen = {json.loads(e.questions_json)[i]["q"] for e in earlier for i in range(len(json.loads(e.questions_json)))}
    fresh = [q for q in qs if q["q"] not in seen]
    qs = (fresh if len(fresh) >= 5 else qs)[:n]                    # another quiz the same day asks new questions where it can
    for i, q in enumerate(qs):
        q["id"] = i
    if len(qs) < 5:
        raise HTTPException(409, "There is not enough material for a quiz on this subject yet. Add a book for it (Books tab) or check that its syllabus has units.")
    covered = {"scope": scope, "units": [{"no": u["no"], "title": u["title"]} for u in units], "till": day}
    a = QuizAttempt(user_id=user.id, subject=sub["title"], subject_key=key, day=day, attempt=number, scope_json=json.dumps(covered), questions_json=json.dumps(qs), total=len(qs))
    db.add(a)
    db.commit()
    return a


@router.get("/quiz/today")
def quiz_today(key: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """The latest quiz of the subject today (open or finished), or a new one when there is none yet."""
    sub = _subject(db, user, key)
    day = date.today().isoformat()
    a = db.scalar(select(QuizAttempt).where(QuizAttempt.user_id == user.id, QuizAttempt.subject_key == key, QuizAttempt.day == day).order_by(QuizAttempt.attempt.desc()))
    return _attempt_out(a or _new_quiz(db, user, sub, day))


@router.post("/quiz/new")
def quiz_new(key: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Another quiz for the subject (a quiz still open is given back instead of starting a second one)."""
    sub = _subject(db, user, key)
    day = date.today().isoformat()
    a = db.scalar(select(QuizAttempt).where(QuizAttempt.user_id == user.id, QuizAttempt.subject_key == key, QuizAttempt.day == day, QuizAttempt.finished_at.is_(None)))
    return _attempt_out(a or _new_quiz(db, user, sub, day))


@router.get("/quiz/history")
def quiz_history(key: str | None = None, user: User = Depends(require_student), db: Session = Depends(get_db)):
    q = select(QuizAttempt).where(QuizAttempt.user_id == user.id, QuizAttempt.finished_at.is_not(None))
    if key:
        q = q.where(QuizAttempt.subject_key == key)
    rows = db.scalars(q.order_by(QuizAttempt.day.desc(), QuizAttempt.id.desc()).limit(60)).all()
    done = [a for a in rows if a.total]
    return {"attempts": [{"id": a.id, "subject": a.subject, "key": a.subject_key, "day": a.day, "attempt": a.attempt, "score": a.score, "total": a.total} for a in rows],
            "average": round(100 * sum(a.score / a.total for a in done) / len(done)) if done else None}


@router.get("/quiz/{qid}")
def quiz_one(qid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """A finished quiz again, with every answer and its explanation (an open quiz is not shown: its answers are secret until it is submitted)."""
    a = db.get(QuizAttempt, qid)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Quiz not found")
    return _attempt_out(a, with_questions=False) if a.finished_at else _attempt_out(a)


class SubmitIn(BaseModel):
    answers: list = Field(default=[], max_length=40)


@router.post("/quiz/{qid}/submit")
def quiz_submit(qid: int, body: SubmitIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    a = db.get(QuizAttempt, qid)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Quiz not found")
    if a.finished_at:
        return _attempt_out(a, with_questions=False)
    res = quizgen.grade(json.loads(a.questions_json), body.answers)
    a.answers_json, a.score, a.finished_at = json.dumps(body.answers), res["score"], now_utc()
    db.commit()
    return _attempt_out(a, with_questions=False)



# ---------------------------------------------------------------------------------- previous year papers
def _paper_out(p: PyqPaper, user: User) -> dict:
    return {"id": p.id, "subject": p.subject, "key": p.subject_key, "title": p.title, "exam": p.exam, "exam_name": pyqlib.EXAMS.get(p.exam, p.exam), "year": p.year, "status": p.status, "note": p.note,
            "questions": p.questions, "private": p.private, "mine": p.uploaded_by == user.id, "from_file": p.file_id is not None, "created_at": p.created_at.isoformat()}


def _visible_papers(db: Session, user: User, key: str, exam: str = "all") -> list[PyqPaper]:
    rows = db.scalars(select(PyqPaper).where(PyqPaper.dept == _dept_of(user), PyqPaper.subject_key == key).order_by(PyqPaper.year.desc(), PyqPaper.id.desc())).all()
    return [p for p in rows if (not p.private or p.uploaded_by == user.id) and (exam == "all" or p.exam == exam)]


def _pyq_analysis(db: Session, user: User, sub: dict, exam: str) -> dict | None:
    papers = [p for p in _visible_papers(db, user, sub["key"], exam) if p.status == "ready"]
    if not papers:
        return None
    qs = pyqlib.match(pyqlib.questions_of(db, papers), sub["units"])
    return pyqlib.analyse(qs, sub["units"], len(papers))


@router.get("/pyq")
def list_papers(key: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(PyqPaper).where(PyqPaper.dept == _dept_of(user)).order_by(PyqPaper.subject, PyqPaper.year.desc(), PyqPaper.id.desc())).all()
    return [_paper_out(p, user) for p in rows if (not p.private or p.uploaded_by == user.id) and (key is None or p.subject_key == key)]


@router.post("/pyq", status_code=201)
async def add_paper(background: BackgroundTasks, subject: str = Form(..., min_length=2, max_length=160), exam: str = Form("other"), year: int | None = Form(None, ge=1990, le=2100),
                    title: str = Form("", max_length=200), share: bool = Form(False), file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A teacher's paper is shared with the department's students of the subject. A student's is private unless they choose to share it with classmates."""
    if exam not in pyqlib.EXAMS:
        raise HTTPException(422, "The exam must be MST 1, MST 2, the final or other.")
    data = await file.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(413, "That file is too large (8 MB is the most).")
    name = file.filename or "paper"
    if name.rsplit(".", 1)[-1].lower() not in ("pdf", "docx", "txt", "png", "jpg", "jpeg", "webp", "bmp"):
        raise HTTPException(422, "Upload the paper as a PDF, Word (.docx) or text file, or a clear photo (PNG or JPG).")
    label = title.strip() or f"{pyqlib.EXAMS[exam]}{' ' + str(year) if year else ''}"
    p = PyqPaper(dept=_dept_of(user), subject=subject.strip(), subject_key=bookslib.subject_key(subject), title=label[:200], exam=exam, year=year, filename=name[:200], uploaded_by=user.id,
                 private=not (user.role == "teacher" or share))
    db.add(p)
    db.commit()
    background.add_task(pyqlib.ingest, p.id, name, data)
    return _paper_out(p, user)


@router.get("/pyq/analysis")
def pyq_analysis(key: str, exam: str = "all", user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Which topics of the subject carry the marks, which questions came back, and what to do: from the papers the student can see."""
    if exam != "all" and exam not in pyqlib.EXAMS:
        raise HTTPException(422, "The exam must be all, mst1, mst2, final or other.")
    sub = _subject(db, user, key)
    papers = _visible_papers(db, user, key)
    a = _pyq_analysis(db, user, sub, exam)
    return {"subject": sub["title"], "exam": exam, "papers_total": len(papers), "analysis": a}


@router.get("/pyq/{pid}")
def one_paper(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(PyqPaper, pid)
    if not p or p.dept != _dept_of(user) or (p.private and p.uploaded_by != user.id):
        raise HTTPException(404, "Paper not found")
    qs = db.scalars(select(PyqQuestion).where(PyqQuestion.paper_id == pid).order_by(PyqQuestion.id)).all()
    return {**_paper_out(p, user), "list": [{"no": q.no, "section": q.section, "text": q.text, "marks": q.marks} for q in qs]}


@router.delete("/pyq/{pid}", status_code=204)
def remove_paper(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(PyqPaper, pid)
    if not p or p.dept != _dept_of(user) or (p.private and p.uploaded_by != user.id):
        raise HTTPException(404, "Paper not found")
    if p.file_id is not None:
        raise HTTPException(409, "This paper comes from a file in Notes & Files. Remove the file there.")
    if p.uploaded_by != user.id and not (user.role == "teacher" and not p.private):
        raise HTTPException(403, "Only the person who added a paper, or a teacher of the department, can remove it.")
    db.delete(p)
    db.commit()
