"""The college website as a source: timetable now, syllabus next. Everyone can see what was imported; teachers run and confirm imports."""
import json
import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..schemas import NonBlank
from ..deps import current_user, require_student, require_teacher
from ..models import UserSyllabus, UserTeacher,TimetableEntry, CurriculumSubject, SourceCheck, StudentProfile, SyllabusImport, TimetableImport, User
from ..services import college_sync, gndec, syllabus_sync, syllabus_upload, timetable_reader
from starlette.concurrency import run_in_threadpool
from ..services.ebooks import search as ebooks_search
from ..services.common import iso

router = APIRouter(prefix="/api/college", tags=["college"])


def _dept_of(user: User, asked: str | None = None) -> str:
    """The department a request is about: the one asked for, else the person's own (a student's branch, a teacher's department), else CSE."""
    if asked:
        if asked not in gndec.DEPARTMENTS:
            raise HTTPException(404, "That department is not set up yet")
        return asked
    own = None
    if user.role == "student" and user.student:
        own = gndec.dept_for_branch(user.student.branch)
    elif user.role == "teacher" and user.teacher:
        own = gndec.dept_for_branch(user.teacher.department)
    return own or "CSE"


def _out(imp: TimetableImport, with_summary: bool = True) -> dict:
    d = {"id": imp.id, "dept": imp.dept, "session": imp.session, "wef": imp.wef, "url": imp.url, "status": imp.status, "auto_applied": imp.auto_applied,
         "created_at": iso(imp.created_at), "applied_at": iso(imp.applied_at)}
    if with_summary:
        d["summary"] = json.loads(imp.summary_json or "{}")
    return d


def _get(db: Session, iid: int) -> TimetableImport:
    imp = db.get(TimetableImport, iid)
    if not imp:
        raise HTTPException(404, "Import not found")
    return imp


@router.get("/timetable")
def status(dept: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What was last read from the college website and what is waiting. Safe for students to see (counts only)."""
    dept = _dept_of(user, dept)
    last = db.scalar(select(TimetableImport).where(TimetableImport.dept == dept, TimetableImport.status == "applied").order_by(TimetableImport.applied_at.desc()))
    pending = db.scalar(select(TimetableImport).where(TimetableImport.dept == dept, TimetableImport.status == "pending").order_by(TimetableImport.id.desc()))
    chk = db.get(SourceCheck, f"timetable:{dept}")
    return {"departments": list(gndec.DEPARTMENTS), "dept": dept, "dept_name": gndec.DEPARTMENTS[dept]["name"], "nightly": config.COLLEGE_SYNC_ENABLED, "nightly_hour": config.COLLEGE_SYNC_HOUR,
            "source": gndec.DEPARTMENTS[dept]["site"] + (gndec.DEPARTMENTS[dept]["page"] or ""),
            "last_check": {"at": iso(chk.last_checked_at), "ok_at": iso(chk.last_ok_at), "error": chk.last_error} if chk else None,
            "applied": _out(last, False) if last else None, "pending": _out(pending, user.role == "teacher") if pending else None}


@router.get("/classes")
def class_list(dept: str = "CSE", db: Session = Depends(get_db)):
    """Public (used by the sign-up form): the real years, sections and sub-sections from the saved college timetable."""
    if dept not in gndec.DEPARTMENTS:
        raise HTTPException(404, "That department is not set up yet")
    return college_sync.classes(db, dept)


@router.get("/classes/all")
def class_lists(db: Session = Depends(get_db)):
    """Public (sign-up form): every department the app knows, with the real years, sections and sub-sections of its saved timetable."""
    return {"departments": {key: {"name": cfg["name"], **college_sync.classes(db, key)} for key, cfg in gndec.DEPARTMENTS.items()}}


@router.post("/me/sync")
def sync_me(dept: str | None = None, refresh: bool = False, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Fetch the signed-in student's timetable (and the syllabus if it is not loaded yet) from their department's website. Takes about 20-60 seconds."""
    if dept is None and gndec.dept_for_branch(user.student.branch) is None:
        return {"state": "no_class", "entries": 0, "message": f"The college website timetable is not set up for {user.student.branch} yet. Use \"Upload timetable\" to add yours from a picture or document."}
    dept = _dept_of(user, dept)
    try:
        return college_sync.sync_student(db, user, dept, refresh=refresh)
    except college_sync.Busy as e:
        raise HTTPException(409, str(e))
    except gndec.FetchError as e:
        raise HTTPException(502, str(e))


class CheckIn(BaseModel):
    dept: str | None = Field(default=None, max_length=8)


@router.post("/timetable/check")
def check(body: CheckIn, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Look at the college website now (takes about 20 seconds: the site asks visitors to wait 10 seconds between pages)."""
    dept = _dept_of(user, body.dept)
    try:
        r = college_sync.check_for_update(db, dept)
    except college_sync.Busy as e:
        raise HTTPException(409, str(e))
    except gndec.FetchError as e:
        raise HTTPException(502, str(e))
    return {"state": r["state"], "import": _out(r["import"])}


@router.get("/timetable/imports/{iid}")
def detail(iid: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    return _out(_get(db, iid))


@router.post("/timetable/imports/{iid}/apply")
def apply(iid: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    imp = _get(db, iid)
    if imp.status != "pending":
        raise HTTPException(409, "This version was already applied or replaced by a newer one. Check the website again.")
    return {"result": college_sync.apply_import(db, imp, by=user.id), "import": _out(imp)}


@router.post("/timetable/imports/{iid}/dismiss")
def dismiss(iid: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    imp = _get(db, iid)
    if imp.status == "pending":
        college_sync.dismiss(db, imp)
    return _out(imp, False)


# ------------------------------------------------------------------------------------------------------- syllabus
def _sem_now(year: int, chosen: int | None = None) -> int:
    """The semester the student said they are in at sign-up; if they never said, July to December is the odd one (3rd year: sem 5), January to June the even one."""
    from datetime import date
    return chosen or (2 * year - 1 if date.today().month >= 7 else 2 * year)


def _imp_out(imp: SyllabusImport, with_summary: bool = True) -> dict:
    d = {"id": imp.id, "dept": imp.dept, "url": imp.url, "status": imp.status, "auto_applied": imp.auto_applied, "created_at": iso(imp.created_at), "applied_at": iso(imp.applied_at)}
    if with_summary:
        d["summary"] = json.loads(imp.summary_json or "{}")
    return d


def _subject_out(r: CurriculumSubject, printed: str | None = None) -> dict:
    return {"id": r.id, "code": r.code, "title": r.title, "semester": r.semester, "credits": r.credits, "ltp": r.ltp, "kind": r.kind, "printed": printed, **json.loads(r.data_json or "{}")}


@router.get("/syllabus/mine")
def syllabus_mine(dept: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The syllabus of exactly the subjects on this person's timetable (names matched to the college syllabus), latest version."""
    dept = _dept_of(user, dept)
    names = [n for (n,) in db.execute(select(TimetableEntry.subject).where(TimetableEntry.owner_id == user.id, TimetableEntry.kind != "break").distinct())]
    mine = _sem_now(user.student.year, user.student.semester) if user.role == "student" and user.student else None
    own = {u.subject: u for u in db.scalars(select(UserSyllabus).where(UserSyllabus.owner_id == user.id))}
    # what the person chose or uploaded wins over the automatic match; subjects they added by hand are shown too
    hidden = [n for n, u in own.items() if '"hidden": true' in (u.data_json or "")]
    names = [n for n in dict.fromkeys(names + [n for n in own if n not in names]) if n not in hidden]
    found, unmatched = syllabus_sync.courses_for_timetable(db, dept, [n for n in names if n not in own], [mine] if mine else None)
    unmatched += [n for n in names if n in own]
    found = [(p, r) for p, r in found if p not in hidden]            # a timetable name can be split in two ("MC MC(FY)"): a part the person deleted stays deleted
    unmatched = [n for n in dict.fromkeys(unmatched) if n not in hidden]
    last = db.scalar(select(SyllabusImport).where(SyllabusImport.dept == dept, SyllabusImport.status == "applied").order_by(SyllabusImport.applied_at.desc()))
    subjects = [_subject_out(r, p) for p, r in found]
    for name in list(unmatched):
        if name in own and own[name].curriculum_id and (course := db.get(CurriculumSubject, own[name].curriculum_id)):      # the person picked a course for it
            subjects.append({**_subject_out(course, name), "linked": True})
            unmatched.remove(name)
        elif name in own:                                            # the person uploaded this one themselves
            u = own[name]
            subjects.append({"id": -u.id, "code": "Uploaded", "title": u.title, "semester": mine, "credits": None, "ltp": "", "kind": "Uploaded", "printed": name,
                             "uploaded": True, "filename": u.filename, **json.loads(u.data_json or "{}")})
            unmatched.remove(name)
    slots = list(db.execute(select(TimetableEntry.subject, TimetableEntry.kind, TimetableEntry.teacher_name).where(TimetableEntry.owner_id == user.id, TimetableEntry.teacher_name.is_not(None))))
    full = {}                                                        # short forms on the timetable ("DS") -> the full name printed elsewhere ("Dr. Daljit Singh (DS)")
    for _, _, t in slots:
        for part in t.split(","):
            if m := re.match(r"^(.*\S)\s*\(([^)]{1,8})\)\s*$", part.strip()):
                full.setdefault(m.group(2).strip().upper(), part.strip())
    slots = [(sub, k, ", ".join(full.get(p.strip().upper(), p.strip()) for p in t.split(","))) for sub, k, t in slots]
    for s in subjects:                                               # who teaches it: the lecture teacher, and the lab teacher when that is someone else
        p = (s.get("printed") or "").strip()
        lec = list(dict.fromkeys(t for sub, k, t in slots if sub == p and k != "lab"))
        lab = list(dict.fromkeys(t for sub, k, t in slots if sub != p and sub.lower().startswith(p.lower()) and (k == "lab" or re.search(r"lab|\(l\)", sub, re.I)) and t not in lec)) if p else []
        s["teacher"] = " · ".join(lec + (["Lab: " + ", ".join(lab)] if lab else [])) if lec or lab else ""
    choices = []
    if True:                                                        # what they can pick from (also to change a matched course): all semesters
        rows = db.scalars(select(CurriculumSubject).where(CurriculumSubject.dept == dept)).all()
        rows.sort(key=lambda r: (abs(r.semester - mine) if mine else 0, r.semester, r.title))
        choices = [{"id": r.id, "code": r.code, "title": r.title, "semester": r.semester} for r in rows]
    return {"dept": dept, "semester": mine, "subjects": subjects, "unmatched": unmatched, "timetable_subjects": len(names), "choices": choices, "hidden": hidden,
            "applied": _imp_out(last, False) if last else None}


@router.get("/syllabus")
def syllabus(dept: str | None = None, semester: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The college syllabus for one semester (default: the signed-in student's current semester). Everyone can read it."""
    dept = _dept_of(user, dept)
    mine = None
    if user.role == "student" and user.student:
        mine = _sem_now(user.student.year, user.student.semester)
    sem = semester or mine
    q = select(CurriculumSubject).where(CurriculumSubject.dept == dept)
    sems = sorted({s for (s,) in db.execute(select(CurriculumSubject.semester).where(CurriculumSubject.dept == dept))})
    rows = db.scalars((q.where(CurriculumSubject.semester == sem) if sem else q).order_by(CurriculumSubject.semester, CurriculumSubject.code)).all()
    subjects = [{"id": r.id, "code": r.code, "title": r.title, "semester": r.semester, "credits": r.credits, "ltp": r.ltp, "kind": r.kind, **json.loads(r.data_json or "{}")} for r in rows]
    last = db.scalar(select(SyllabusImport).where(SyllabusImport.dept == dept, SyllabusImport.status == "applied").order_by(SyllabusImport.applied_at.desc()))
    pending = db.scalar(select(SyllabusImport).where(SyllabusImport.dept == dept, SyllabusImport.status == "pending").order_by(SyllabusImport.id.desc()))
    chk = db.get(SourceCheck, f"syllabus:{dept}")
    return {"dept": dept, "dept_name": gndec.DEPARTMENTS[dept]["name"], "semester": sem, "my_semester": mine, "semesters": sems, "subjects": subjects, "source": gndec_sources(db, dept),
            "last_check": {"at": iso(chk.last_checked_at), "ok_at": iso(chk.last_ok_at), "error": chk.last_error} if chk else None,
            "applied": _imp_out(last, False) if last else None, "pending": _imp_out(pending, user.role == "teacher") if pending else None}


def gndec_sources(db: Session, dept: str) -> list[str]:
    """Where the syllabus was read from: the files of the newest applied import."""
    imp = db.scalar(select(SyllabusImport).where(SyllabusImport.dept == dept, SyllabusImport.status == "applied").order_by(SyllabusImport.applied_at.desc()))
    urls = json.loads(imp.summary_json or "{}").get("urls") if imp else None
    return urls or ([imp.url] if imp and imp.url else [])


@router.post("/syllabus/check")
def syllabus_check(body: CheckIn, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    dept = _dept_of(user, body.dept)
    try:
        r = syllabus_sync.check_for_update(db, dept)
    except syllabus_sync.Busy as e:
        raise HTTPException(409, str(e))
    except gndec.FetchError as e:
        raise HTTPException(502, str(e))
    return {"state": r["state"], "import": _imp_out(r["import"])}


def _simp(db: Session, iid: int) -> SyllabusImport:
    imp = db.get(SyllabusImport, iid)
    if not imp:
        raise HTTPException(404, "Import not found")
    return imp


@router.post("/syllabus/imports/{iid}/apply")
def syllabus_apply(iid: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    imp = _simp(db, iid)
    if imp.status != "pending":
        raise HTTPException(409, "This version was already applied or replaced by a newer one. Check the website again.")
    return {"result": syllabus_sync.apply_import(db, imp), "import": _imp_out(imp, False)}


@router.post("/syllabus/imports/{iid}/dismiss")
def syllabus_dismiss(iid: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    imp = _simp(db, iid)
    if imp.status == "pending":
        syllabus_sync.dismiss(db, imp)
    return _imp_out(imp, False)


# ------------------------------------------------------------------------ a syllabus the person uploads for a subject we could not find
@router.post("/syllabus/upload")
async def syllabus_upload_draft(subject: str = Form(..., max_length=120), file: UploadFile = File(...), user: User = Depends(current_user)):
    """Read the syllabus out of an uploaded PDF, Word, text file or photo. Returns a DRAFT to check; nothing is saved here."""
    data = await file.read(timetable_reader.MAX_BYTES + 1)
    try:
        return await run_in_threadpool(syllabus_upload.draft_course, file.filename or "", data, subject)
    except timetable_reader.ReadError as e:
        raise HTTPException(422, str(e))


class UnitIn(BaseModel):
    no: int = 0
    title: str = Field(max_length=200)
    hours: int | None = None
    topics: list[str] = Field(default=[], max_length=80)
    text: str = Field(default="", max_length=6000)


class OwnSyllabusIn(BaseModel):
    title: NonBlank = Field(min_length=1, max_length=160)
    units: list[UnitIn] = Field(min_length=1, max_length=60)
    outcomes: list[str] = Field(default=[], max_length=20)
    experiments: list[str] = Field(default=[], max_length=60)
    books: list[str] = Field(default=[], max_length=12)
    filename: str = Field(default="", max_length=200)


@router.put("/syllabus/mine/{subject}")
def save_own_syllabus(subject: str, body: OwnSyllabusIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Keep a checked syllabus for one subject on the person's own timetable. Only they see it."""
    row = db.scalar(select(UserSyllabus).where(UserSyllabus.owner_id == user.id, UserSyllabus.subject == subject)) or UserSyllabus(owner_id=user.id, subject=subject)
    units = [{**u.model_dump(), "no": i + 1, "text": u.text or ", ".join(u.topics)} for i, u in enumerate(body.units)]
    row.title, row.filename, row.curriculum_id = body.title.strip(), body.filename, None
    row.data_json = json.dumps({"units": units, "outcomes": body.outcomes, "experiments": body.experiments, "books": body.books, "course_type": "Uploaded by you"}, ensure_ascii=False)
    db.add(row)
    db.commit()
    return {"ok": True}


class LinkIn(BaseModel):
    curriculum_id: int


@router.put("/syllabus/link/{subject}")
def link_subject(subject: str, body: LinkIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The person picks which course of the college syllabus a timetable subject is (for names the matcher could not work out)."""
    course = db.get(CurriculumSubject, body.curriculum_id)
    if not course or course.dept != _dept_of(user):
        raise HTTPException(404, "That course is not in your department's syllabus")
    row = db.scalar(select(UserSyllabus).where(UserSyllabus.owner_id == user.id, UserSyllabus.subject == subject)) or UserSyllabus(owner_id=user.id, subject=subject)
    row.title, row.data_json, row.filename, row.curriculum_id = course.title, "{}", "", course.id
    db.add(row)
    db.commit()
    return {"ok": True}


@router.get("/ebooks")
async def ebooks(q: str = Query(max_length=300), user: User = Depends(current_user)):
    """Matches in the GNDEC e-library for one syllabus book (searched in the background by the server)."""
    try:
        return {"results": await run_in_threadpool(ebooks_search, q)}
    except Exception:
        raise HTTPException(502, "The GNDEC e-library did not answer. Try again in a minute.")


@router.get("/teachers")
def my_teachers(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The teachers this person typed in by hand, by subject."""
    return {u.subject: u.teacher for u in db.scalars(select(UserTeacher).where(UserTeacher.owner_id == user.id))}


class TeacherIn(BaseModel):
    subject: NonBlank = Field(min_length=1, max_length=160)
    teacher: str = Field(default="", max_length=160)


@router.put("/teachers")
def set_teacher(body: TeacherIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Type in the teacher of a subject. An empty name goes back to the one read from the timetable."""
    row = db.scalar(select(UserTeacher).where(UserTeacher.owner_id == user.id, UserTeacher.subject == body.subject))
    name = body.teacher.strip()
    if not name:
        if row:
            db.delete(row)
    elif row:
        row.teacher = name
    else:
        db.add(UserTeacher(owner_id=user.id, subject=body.subject, teacher=name))
    db.commit()
    return {"ok": True}


@router.put("/syllabus/hide/{subject}")
def hide_subject(subject: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Take a subject out of the person's own syllabus list (restore it by removing this mark)."""
    row = db.scalar(select(UserSyllabus).where(UserSyllabus.owner_id == user.id, UserSyllabus.subject == subject)) or UserSyllabus(owner_id=user.id, subject=subject)
    row.title, row.data_json, row.filename, row.curriculum_id = subject, json.dumps({"hidden": True}), "", None
    db.add(row)
    db.commit()
    return {"ok": True}


@router.delete("/syllabus/mine/{subject}", status_code=204)
def remove_own_syllabus(subject: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(UserSyllabus).where(UserSyllabus.owner_id == user.id, UserSyllabus.subject == subject))
    db.commit()
