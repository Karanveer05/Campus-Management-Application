"""Forms and quizzes. A teacher builds one (questions, file uploads, rules), sends it to a filtered group of students, searches the ones made before, marks text answers,
and downloads the answers with the students' details as Excel (and the uploaded files as a ZIP). Students answer them from their own page."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..schemas import NonBlank
from ..deps import current_user, require_student, require_teacher
from ..models import Form, FormFile, FormQuestion, FormRecipient, FormResponse, StudentProfile, User
from ..services import formexport, formtools
from ..services.common import iso, now_utc, parse_client_dt
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids
from ..services.uploads import save_upload

router = APIRouter(prefix="/api/forms", tags=["forms"])
student_router = APIRouter(prefix="/api/myforms", tags=["forms (student)"])
GRACE = timedelta(seconds=60)                    # a timer or a deadline is enforced to the minute, so a slow network does not cost a student their answers
REMIND_EVERY = timedelta(minutes=30)


# ---------------------------------------------------------------------------------- shared helpers
def state_of(f: Form, now: datetime | None = None) -> str:
    """draft | upcoming | open | closed: what a form is right now."""
    now = now or now_utc()
    if f.status == "draft":
        return "draft"
    if f.status == "closed" or (f.closes_at and now >= f.closes_at):
        return "closed"
    if f.opens_at and now < f.opens_at:
        return "upcoming"
    return "open"


def questions_of(db: Session, fid: int) -> list[dict]:
    return [{"id": q.id, "position": q.position, "qtype": q.qtype, "text": q.text, "help": q.help, "required": q.required, "marks": q.marks, "config": json.loads(q.config_json or "{}")}
            for q in db.scalars(select(FormQuestion).where(FormQuestion.form_id == fid).order_by(FormQuestion.position, FormQuestion.id))]


def public_question(q: dict) -> dict:
    """A question as the student sees it: never the correct answers."""
    cfg = {k: v for k, v in q["config"].items() if k not in ("correct", "tolerance")}
    return {"id": q["id"], "qtype": q["qtype"], "text": q["text"], "help": q["help"], "required": q["required"], "marks": q["marks"], "config": cfg, "graded": bool(q["config"].get("correct"))}


def student_card(u: User, p: StudentProfile) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "roll": p.roll_number, "crn": p.crn, "urn": p.urn, "branch": p.branch, "year": p.year, "section": p.section, "subsection": p.subsection}


def audience_text(raw: str) -> str:
    out = []
    for a in json.loads(raw or "[]"):
        bits = []
        if a.get("branch"):
            bits.append(a["branch"])
        if a.get("year"):
            bits.append(f"Year {a['year']}")
        if a.get("section"):
            bits.append(f"Section {a['section']}")
        if a.get("subsection"):
            bits.append(a["subsection"])
        for k, label in (("roll_numbers", "roll"), ("crns", "CRN"), ("urns", "URN"), ("student_ids", "chosen students")):
            if a.get(k):
                bits.append(f"{len(a[k])} {label}")
        if a.get("name"):
            bits.append(f"name “{a['name']}”")
        out.append(" · ".join(bits) or "All students")
    return "; ".join(out)


def pick_response(resp: list[FormResponse], keep: str) -> FormResponse | None:
    """The attempt that counts for a student: of the submitted ones the best or the last, else the one in progress."""
    done = [r for r in resp if r.status == "submitted"]
    if done:
        if keep == "best":
            return max(done, key=lambda r: ((r.score or 0) / r.max_score if r.max_score else 0, r.attempt))
        return max(done, key=lambda r: r.attempt)
    return max(resp, key=lambda r: r.attempt) if resp else None


def _owned(db: Session, fid: int, teacher: User) -> Form:
    f = db.get(Form, fid)
    if not f or f.teacher_id != teacher.id:
        raise HTTPException(404, "Form not found")
    return f


def _when(s: str | None, what: str) -> datetime | None:
    if not s:
        return None
    try:
        return parse_client_dt(s)                                                          # naive UTC
    except HTTPException:
        raise HTTPException(422, f"{what} is not a real date and time.")


def _fmt(dt: datetime | None) -> str:
    return (dt + timedelta(minutes=config.TZ_OFFSET_MIN)).strftime("%d %b %Y, %H:%M") if dt else ""


# ---------------------------------------------------------------------------------- writing a form
class QuestionIn(BaseModel):
    qtype: str
    text: str = Field(default="", max_length=1000)
    help: str = Field(default="", max_length=500)
    required: bool = False
    marks: float = Field(default=0, ge=0, le=1000)
    config: dict = {}


class FormIn(BaseModel):
    title: NonBlank = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    subject: str = Field(default="", max_length=120)
    kind: str = Field(default="form", pattern="^(form|quiz|feedback|submission|survey)$")
    anonymous: bool = False
    compulsory: bool = False
    opens_at: str | None = None
    closes_at: str | None = None
    time_limit_min: int | None = Field(default=None, ge=1, le=600)
    max_attempts: int = Field(default=1, ge=1, le=10)
    keep_attempt: str = Field(default="best", pattern="^(best|last)$")
    show_results: str = Field(default="never", pattern="^(never|after_submit|after_close)$")
    allow_edit: bool = False
    questions: list[QuestionIn] = Field(default=[], max_length=formtools.MAX_QUESTIONS)


def _settings(f: Form, body: FormIn) -> None:
    quiz = body.kind == "quiz"
    opens, closes = _when(body.opens_at, "The opening time"), _when(body.closes_at, "The closing time")
    if opens and closes and closes <= opens:
        raise HTTPException(422, "The closing time must be after the opening time.")
    f.title, f.description, f.subject, f.kind, f.compulsory = body.title.strip(), body.description.strip(), body.subject.strip(), body.kind, body.compulsory
    f.opens_at, f.closes_at = opens, closes
    f.time_limit_min = body.time_limit_min if quiz else None
    f.max_attempts, f.keep_attempt = body.max_attempts if quiz else 1, body.keep_attempt
    f.show_results = body.show_results if body.kind in ("quiz", "survey") else "never"              # a survey can show everyone's results to the students
    f.anonymous = bool(body.anonymous) and body.kind == "feedback"
    f.allow_edit = bool(body.allow_edit) and not f.time_limit_min                          # a timed quiz cannot be edited afterwards
    f.updated_at = now_utc()


def _write_questions(db: Session, f: Form, body: FormIn) -> None:
    try:
        cleaned = formtools.clean_questions([q.model_dump() for q in body.questions], body.kind == "quiz")
    except formtools.FormError as e:
        raise HTTPException(422, str(e))
    for old in db.scalars(select(FormQuestion).where(FormQuestion.form_id == f.id)):
        db.delete(old)
    db.flush()
    db.add_all(FormQuestion(form_id=f.id, position=i, qtype=q["qtype"], text=q["text"], help=q["help"], required=q["required"], marks=q["marks"], config_json=formtools.dumps(q["config"])) for i, q in enumerate(cleaned))


def _has_responses(db: Session, fid: int) -> bool:
    return bool(db.scalar(select(func.count()).select_from(FormResponse).where(FormResponse.form_id == fid)))


@router.post("", status_code=201)
def create_form(body: FormIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Save a new form as a draft. Nothing reaches students until it is sent."""
    f = Form(teacher_id=teacher.id, title="x", created_at=now_utc())
    _settings(f, body)
    db.add(f)
    db.flush()
    if body.questions:
        _write_questions(db, f, body)
    db.commit()
    return {"id": f.id}


@router.put("/{fid}")
def update_form(fid: int, body: FormIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Change a form. The questions can only change while nobody has answered; the rules and dates can always change."""
    f = _owned(db, fid, teacher)
    locked = _has_responses(db, fid)
    if locked and body.kind != f.kind:
        raise HTTPException(409, "A form that already has answers cannot change its type.")
    if locked and f.anonymous != bool(body.anonymous and body.kind == "feedback"):
        raise HTTPException(409, "Students have answered: an anonymous feedback stays anonymous (and a named one stays named), so nobody's answers are exposed or hidden later.")
    _settings(f, body)
    if body.questions:
        if locked:
            current = questions_of(db, fid)
            same = [(q["qtype"], q["text"], q["required"], q["marks"]) for q in current] == [(q.qtype, q.text.strip(), q.required, q.marks) for q in body.questions]
            if not same:
                raise HTTPException(409, "Students have already answered, so the questions cannot change. Duplicate the form to make a new version.")
        else:
            _write_questions(db, f, body)
    elif f.status != "draft":
        raise HTTPException(422, "A sent form needs its questions.")
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------------- sending
class SendIn(BaseModel):
    audience: dict


def _audience(raw: dict) -> AudienceFilter:
    try:
        flt = AudienceFilter(**raw)
    except ValidationError as e:
        raise HTTPException(422, e.errors()[0]["msg"].replace("Value error, ", ""))
    return flt


KIND_WORD = {"form": "form", "quiz": "quiz", "feedback": "feedback form", "submission": "submission", "survey": "survey"}


def _announce(db: Session, f: Form, teacher: User, ids: list[int]) -> None:
    due = f"closes {_fmt(f.closes_at)}" if f.closes_at else "no deadline"
    opens = f" It opens {_fmt(f.opens_at)}." if f.opens_at and f.opens_at > now_utc() else ""
    kind = KIND_WORD.get(f.kind, "form")
    notify(db, ids, "form", f"{'Compulsory ' if f.compulsory else 'New '}{kind}: {f.title}", f"From {teacher.name}: {due}.{opens}", "forms")


@router.post("/{fid}/publish")
def publish(fid: int, body: SendIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    f = _owned(db, fid, teacher)
    if f.status != "draft":
        raise HTTPException(409, "This form was already sent. Use “Add students” to send it to more people.")
    qs = questions_of(db, fid)
    if not qs:
        raise HTTPException(422, "Add at least one question before sending.")
    if f.closes_at and f.closes_at <= now_utc():
        raise HTTPException(422, "The closing time has already passed. Change it first.")
    flt = _audience(body.audience)
    ids = resolve_student_ids(db, flt)
    if not ids:
        raise HTTPException(422, "No students match these filters, so nothing was sent.")
    f.status, f.published_at, f.audience_json = "published", now_utc(), json.dumps([flt.model_dump(exclude_defaults=True)])
    db.add_all(FormRecipient(form_id=f.id, student_id=i) for i in ids)
    _announce(db, f, teacher, ids)
    db.commit()
    return {"sent": len(ids)}


@router.post("/{fid}/audience")
def add_audience(fid: int, body: SendIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Send an already sent form to more students (those who already have it are skipped)."""
    f = _owned(db, fid, teacher)
    if f.status == "draft":
        raise HTTPException(409, "Send the form first.")
    flt = _audience(body.audience)
    ids = resolve_student_ids(db, flt)
    have = set(db.scalars(select(FormRecipient.student_id).where(FormRecipient.form_id == fid)))
    new = [i for i in ids if i not in have]
    if not ids:
        raise HTTPException(422, "No students match these filters.")
    if new:
        db.add_all(FormRecipient(form_id=fid, student_id=i) for i in new)
        f.audience_json = json.dumps(json.loads(f.audience_json or "[]") + [flt.model_dump(exclude_defaults=True)])
        if state_of(f) != "closed":
            _announce(db, f, teacher, new)
    db.commit()
    return {"added": len(new), "already": len(ids) - len(new)}


@router.post("/{fid}/close")
def close(fid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    f = _owned(db, fid, teacher)
    if f.status == "draft":
        raise HTTPException(409, "A draft is not open.")
    f.status, f.updated_at = "closed", now_utc()
    db.commit()
    return {"ok": True}


class ReopenIn(BaseModel):
    closes_at: str | None = None


@router.post("/{fid}/reopen")
def reopen(fid: int, body: ReopenIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Open a closed form again, with a new closing time if its deadline had passed."""
    f = _owned(db, fid, teacher)
    if f.status == "draft":
        raise HTTPException(409, "A draft is not closed.")
    new = _when(body.closes_at, "The closing time")
    if f.closes_at and f.closes_at <= now_utc() and not new:
        raise HTTPException(422, "Its deadline has passed. Choose a new closing time.")
    if new:
        if new <= now_utc():
            raise HTTPException(422, "The new closing time must be in the future.")
        f.closes_at = new
        for r in db.scalars(select(FormRecipient).where(FormRecipient.form_id == fid)):
            r.reminded_day = r.reminded_hour = False
    f.status, f.updated_at = "published", now_utc()
    db.commit()
    return {"ok": True}


@router.post("/{fid}/duplicate", status_code=201)
def duplicate(fid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """A new draft with the same questions and rules, to reuse a form that was made before."""
    f = _owned(db, fid, teacher)
    n = Form(teacher_id=teacher.id, title=f"Copy of {f.title}"[:200], description=f.description, subject=f.subject, kind=f.kind, anonymous=f.anonymous, compulsory=f.compulsory, time_limit_min=f.time_limit_min,
             max_attempts=f.max_attempts, keep_attempt=f.keep_attempt, show_results=f.show_results, allow_edit=f.allow_edit, created_at=now_utc(), updated_at=now_utc())
    db.add(n)
    db.flush()
    for q in db.scalars(select(FormQuestion).where(FormQuestion.form_id == fid).order_by(FormQuestion.position, FormQuestion.id)):
        db.add(FormQuestion(form_id=n.id, position=q.position, qtype=q.qtype, text=q.text, help=q.help, required=q.required, marks=q.marks, config_json=q.config_json))
    db.commit()
    return {"id": n.id}


@router.delete("/{fid}", status_code=204)
def delete_form(fid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Delete a form with its questions, answers and uploaded files, for good."""
    f = _owned(db, fid, teacher)
    for name in db.scalars(select(FormFile.stored_name).join(FormResponse, FormResponse.id == FormFile.response_id).where(FormResponse.form_id == fid)):
        (config.UPLOAD_DIR / name).unlink(missing_ok=True)
    db.delete(f)
    db.commit()


# ---------------------------------------------------------------------------------- finding forms
def _counts(db: Session, ids: list[int]) -> dict[int, dict]:
    out = {i: {"sent": 0, "submitted": 0, "pct": []} for i in ids}
    if not ids:
        return out
    for fid, n in db.execute(select(FormRecipient.form_id, func.count()).where(FormRecipient.form_id.in_(ids)).group_by(FormRecipient.form_id)):
        out[fid]["sent"] = n
    seen = set()
    for r in db.scalars(select(FormResponse).where(FormResponse.form_id.in_(ids), FormResponse.status == "submitted")):
        if (r.form_id, r.student_id) not in seen:
            seen.add((r.form_id, r.student_id))
            out[r.form_id]["submitted"] += 1
        if r.score is not None and r.max_score:
            out[r.form_id]["pct"].append(100 * r.score / r.max_score)
    return out


def _item(f: Form, c: dict, nq: int) -> dict:
    return {"id": f.id, "title": f.title, "kind": f.kind, "state": state_of(f), "subject": f.subject, "compulsory": f.compulsory, "created_at": iso(f.created_at), "opens_at": iso(f.opens_at), "closes_at": iso(f.closes_at),
            "sent": c["sent"], "submitted": c["submitted"], "avg_pct": round(sum(c["pct"]) / len(c["pct"]), 1) if c["pct"] else None, "questions": nq, "audience": audience_text(f.audience_json),
            "time_limit_min": f.time_limit_min, "anonymous": f.anonymous}


@router.get("")
def search(q: str = Query("", max_length=100), kind: str = Query("", pattern="^(|form|quiz|feedback|submission|survey)$"), state: str = Query("", pattern="^(|draft|upcoming|open|closed)$"), subject: str = "",
           year: int | None = Query(None, ge=1, le=6), branch: str = Query("", max_length=20), section: str = Query("", max_length=8), compulsory: bool | None = None,
           created_from: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), created_to: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
           sort: str = Query("new", pattern="^(new|old|title|closing)$"), limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
           teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Every form this teacher has made, found by words in the title, description, subject or a question, and narrowed by type, state, who it was sent to and when it was made."""
    base = select(Form).where(Form.teacher_id == teacher.id)
    words = q.strip().lower().replace("%", "").replace("_", "")
    if words:
        like = f"%{words}%"
        base = base.where(or_(func.lower(Form.title).like(like), func.lower(Form.description).like(like), func.lower(Form.subject).like(like),
                              exists().where(FormQuestion.form_id == Form.id, func.lower(FormQuestion.text).like(like))))
    if kind:
        base = base.where(Form.kind == kind)
    if subject.strip():
        base = base.where(func.lower(Form.subject) == subject.strip().lower())
    if compulsory is not None:
        base = base.where(Form.compulsory.is_(compulsory))
    if created_from:
        base = base.where(Form.created_at >= datetime.fromisoformat(created_from))
    if created_to:
        base = base.where(Form.created_at < datetime.fromisoformat(created_to) + timedelta(days=1))
    if year or branch.strip() or section.strip():
        cond = [FormRecipient.form_id == Form.id, FormRecipient.student_id == StudentProfile.user_id]
        if year:
            cond.append(StudentProfile.year == year)
        if branch.strip():
            cond.append(StudentProfile.branch == branch.strip().upper())
        if section.strip():
            cond.append(StudentProfile.section == section.strip().upper())
        base = base.where(exists().where(and_(*cond)))
    order = {"new": (Form.id.desc(),), "old": (Form.id,), "title": (func.lower(Form.title),), "closing": (Form.closes_at.is_(None), Form.closes_at)}[sort]
    rows = db.scalars(base.order_by(*order, Form.id.desc())).all()
    if state:
        rows = [f for f in rows if state_of(f) == state]
    total = len(rows)
    page = rows[offset:offset + limit]
    counts = _counts(db, [f.id for f in page])
    nq = {k: v for k, v in db.execute(select(FormQuestion.form_id, func.count()).where(FormQuestion.form_id.in_([f.id for f in page])).group_by(FormQuestion.form_id))} if page else {}
    subjects = sorted({s for s in db.scalars(select(Form.subject).where(Form.teacher_id == teacher.id)) if s})
    return {"total": total, "items": [_item(f, counts[f.id], nq.get(f.id, 0)) for f in page], "subjects": subjects}


@router.get("/{fid}")
def detail(fid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    f = _owned(db, fid, teacher)
    qs = questions_of(db, fid)
    c = _counts(db, [fid])[fid]
    return {**_item(f, c, len(qs)), "description": f.description, "max_attempts": f.max_attempts, "keep_attempt": f.keep_attempt, "show_results": f.show_results, "allow_edit": f.allow_edit,
            "status": f.status, "locked": _has_responses(db, fid), "questions": qs, "last_reminded_at": iso(f.last_reminded_at), "type_labels": formtools.LABELS, "file_types": list(formtools.FILE_TYPES)}


# ---------------------------------------------------------------------------------- the answers
def _rows(db: Session, f: Form, qs: list[dict]) -> list[dict]:
    """One row per student the form was sent to: their details, how far they got, and the attempt that counts."""
    ids = list(db.scalars(select(FormRecipient.student_id).where(FormRecipient.form_id == f.id)))
    if not ids:
        return []
    cards = {u.id: student_card(u, p) for u, p in db.execute(select(User, StudentProfile).join(StudentProfile, StudentProfile.user_id == User.id).where(User.id.in_(ids)))}
    by_student: dict[int, list[FormResponse]] = {}
    for r in db.scalars(select(FormResponse).where(FormResponse.form_id == f.id)):
        by_student.setdefault(r.student_id, []).append(r)
    chosen = {sid: pick_response(rs, f.keep_attempt) for sid, rs in by_student.items()}
    files: dict[int, list[FormFile]] = {}
    rids = [r.id for r in chosen.values() if r]
    if rids:
        for fl in db.scalars(select(FormFile).where(FormFile.response_id.in_(rids)).order_by(FormFile.id)):
            files.setdefault(fl.response_id, []).append(fl)
    out = []
    for sid in ids:
        if sid not in cards:
            continue
        r = chosen.get(sid)
        marks = json.loads(r.marks_json or "{}").get("final", {}) if r else {}
        fl = files.get(r.id, []) if r else []
        out.append({"student": cards[sid], "status": ("submitted" if r.status == "submitted" else "inprogress") if r else "notstarted", "response_id": r.id if r else None, "attempt": r.attempt if r else 0,
                    "attempts_used": len(by_student.get(sid, [])), "submitted_at": r.submitted_at if r else None, "timed_out": bool(r and r.timed_out), "score": r.score if r and r.status == "submitted" else None,
                    "max": r.max_score if r else 0, "needs_review": bool(r and r.needs_review and r.status == "submitted"), "marks": marks,
                    "answers": {int(k): v for k, v in json.loads(r.answers_json or "{}").items()} if r and r.status == "submitted" else {},
                    "file_rows": [{"id": x.id, "qid": x.question_id, "name": x.original_name, "stored": x.stored_name, "size": x.size} for x in fl],
                    "files": {q["id"]: [x.original_name for x in fl if x.question_id == q["id"]] for q in qs if q["qtype"] == "file"}})
    return out


def _question_stats(qs: list[dict], rows: list[dict]) -> list[dict]:
    done = [r for r in rows if r["status"] == "submitted"]
    out = []
    for q in qs:
        vals = [r["answers"].get(q["id"]) for r in done] if q["qtype"] != "file" else [r["files"].get(q["id"]) for r in done]
        answered = [v for v in vals if not formtools.is_empty(v)]
        item = {"id": q["id"], "text": q["text"], "qtype": q["qtype"], "answered": len(answered), "skipped": len(done) - len(answered)}
        if q["qtype"] in formtools.CHOICE or q["qtype"] == "scale":
            labels = q["config"].get("options") or [str(n) for n in range(q["config"]["min"], q["config"]["max"] + 1)]
            counts = {o: 0 for o in labels}
            for v in answered:
                for it in (v if isinstance(v, list) else [v]):
                    counts[str(it)] = counts.get(str(it), 0) + 1
            item["counts"] = counts
            if q["config"].get("correct"):
                graded = [r for r in done if str(q["id"]) in r["marks"]]
                item["correct_pct"] = round(100 * sum(1 for r in graded if r["marks"][str(q["id"])] >= q["marks"]) / len(graded)) if graded and q["marks"] else None
        elif q["qtype"] == "number" and answered:
            nums = [float(v) for v in answered]
            item.update(min=min(nums), max=max(nums), avg=round(sum(nums) / len(nums), 2))
        out.append(item)
    return out


@router.get("/{fid}/responses")
def responses(fid: int, status: str = Query("all", pattern="^(all|submitted|pending)$"), branch: str = Query("", max_length=20), year: int | None = Query(None, ge=1, le=6),
              section: str = Query("", max_length=8), q: str = Query("", max_length=60), teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    f = _owned(db, fid, teacher)
    qs = questions_of(db, fid)
    rows = _rows(db, f, qs)
    summary = {"sent": len(rows), "submitted": sum(1 for r in rows if r["status"] == "submitted"), "inprogress": sum(1 for r in rows if r["status"] == "inprogress"), "notstarted": sum(1 for r in rows if r["status"] == "notstarted")}
    pct = [100 * r["score"] / r["max"] for r in rows if r["status"] == "submitted" and r["score"] is not None and r["max"]]
    summary.update(avg_pct=round(sum(pct) / len(pct), 1) if pct else None, high_pct=round(max(pct), 1) if pct else None, low_pct=round(min(pct), 1) if pct else None,
                   waiting=sum(1 for r in rows if r["needs_review"]))
    stats = _question_stats(qs, rows)
    word = q.strip().lower()
    keep = [r for r in rows if (status == "all" or (status == "submitted") == (r["status"] == "submitted"))
            and (not branch.strip() or r["student"]["branch"] == branch.strip().upper()) and (not year or r["student"]["year"] == year) and (not section.strip() or r["student"]["section"] == section.strip().upper())
            and (not word or word in r["student"]["name"].lower() or word in str(r["student"]["roll"]).lower() or word in (r["student"]["crn"] or "").lower() or word in (r["student"]["urn"] or "").lower())]
    keep.sort(key=lambda r: (r["status"] != "submitted", r["student"]["year"], r["student"]["branch"], r["student"]["section"], str(r["student"]["roll"])))
    for r in keep:
        r["submitted_at"] = iso(r["submitted_at"])
        r["file_rows"] = [{"id": x["id"], "qid": x["qid"], "name": x["name"], "size": x["size"]} for x in r["file_rows"]]
        r.pop("files")
        if f.anonymous:                                                           # anonymous feedback: the teacher sees who has submitted, not their answers
            r.update(answers={}, file_rows=[], marks={}, response_id=None)
    return {"form": _item(f, _counts(db, [fid])[fid], len(qs)), "summary": summary, "questions": qs, "question_stats": stats, "rows": keep,
            "branches": sorted({r["student"]["branch"] for r in rows}), "years": sorted({r["student"]["year"] for r in rows}), "sections": sorted({r["student"]["section"] for r in rows})}


class MarksIn(BaseModel):
    marks: dict[str, float]


@router.put("/responses/{rid}/marks")
def give_marks(rid: int, body: MarksIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """The teacher's marks for the answers nobody can mark automatically (text, files); the total is worked out again."""
    r = db.get(FormResponse, rid)
    f = r and db.get(Form, r.form_id)
    if not r or f.teacher_id != teacher.id:
        raise HTTPException(404, "Answer not found")
    if r.status != "submitted" or f.kind != "quiz":
        raise HTTPException(409, "Only the submitted answers of a quiz can be marked.")
    qs = {str(q["id"]): q for q in questions_of(db, f.id)}
    data = json.loads(r.marks_json or "{}")
    manual = data.get("manual", {})
    for qid, m in body.marks.items():
        if qid not in qs or qs[qid]["marks"] <= 0:
            raise HTTPException(422, "That question has no marks.")
        if m < 0 or m > qs[qid]["marks"]:
            raise HTTPException(422, f"Marks for “{qs[qid]['text'][:40]}” must be between 0 and {qs[qid]['marks']:g}.")
        manual[qid] = m
    _regrade(r, list(qs.values()), manual)
    r.updated_at = now_utc()
    db.commit()
    return {"score": r.score, "max": r.max_score, "needs_review": r.needs_review}


def _regrade(r: FormResponse, qs: list[dict], manual: dict) -> None:
    answers = json.loads(r.answers_json or "{}")
    score, total, waiting, per = formtools.score_response(qs, answers, manual)
    r.score, r.max_score, r.needs_review = score, total, waiting
    r.marks_json = formtools.dumps({"manual": manual, "final": per})


@router.get("/files/{fid}")
def download_file(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    fl = db.get(FormFile, fid)
    r = fl and db.get(FormResponse, fl.response_id)
    f = r and db.get(Form, r.form_id)
    if not fl or not (user.id == r.student_id or (user.role == "teacher" and f.teacher_id == user.id and not f.anonymous)):
        raise HTTPException(404, "File not found")
    path = config.UPLOAD_DIR / fl.stored_name
    if not path.is_file():
        raise HTTPException(404, "The file is no longer on the server")
    return FileResponse(path, filename=fl.original_name, headers={"Cache-Control": "private, max-age=300"})


def _attachment(name: str) -> dict:
    """A download header that survives a title in Hindi or Punjabi: a plain name for old browsers and the real name in UTF-8."""
    plain = name.encode("ascii", "ignore").decode().strip() or "download"
    return {"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}"}


def _form_info(f: Form, teacher: User) -> dict:
    return {"title": f.title, "kind": f.kind, "anonymous": f.anonymous, "subject": f.subject, "teacher": teacher.name, "created_at": f.created_at, "opens_at": f.opens_at, "closes_at": f.closes_at, "compulsory": f.compulsory,
            "time_limit_min": f.time_limit_min, "max_attempts": f.max_attempts, "audience": audience_text(f.audience_json), "generated_at": now_utc()}


@router.get("/{fid}/export.xlsx")
def export_xlsx(fid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """The Excel workbook: a summary, every answer next to the student's details, who has not submitted, and statistics per question."""
    f = _owned(db, fid, teacher)
    qs = questions_of(db, fid)
    data = formexport.build_workbook(_form_info(f, teacher), qs, _rows(db, f, qs), config.TZ_OFFSET_MIN)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=_attachment(f"{formexport.safe(f.title)}_responses.xlsx"))


@router.get("/{fid}/export.zip")
def export_zip(fid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """The Excel workbook together with every uploaded file, each in a folder named by the student's roll number and name."""
    f = _owned(db, fid, teacher)
    qs = questions_of(db, fid)
    rows = _rows(db, f, qs)
    xlsx = formexport.build_workbook(_form_info(f, teacher), qs, rows, config.TZ_OFFSET_MIN)
    order = {q["id"]: i for i, q in enumerate(qs, 1)}
    files = [(f"{(f'Response_{n:03d}' if f.anonymous else formexport.safe(str(r['student']['roll'])) + '_' + formexport.safe(r['student']['name']))}/Q{order.get(x['qid'], 0)}_{formexport.safe(x['name'])}",
              config.UPLOAD_DIR / x["stored"]) for n, r in enumerate([r for r in rows if r["file_rows"]], 1) for x in r["file_rows"]]
    data = formexport.build_zip(f"{formexport.safe(f.title)}_responses.xlsx", xlsx, files)
    return Response(data, media_type="application/zip", headers=_attachment(f"{formexport.safe(f.title)}_responses.zip"))


@router.post("/{fid}/remind")
def remind(fid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """A notification to every student who has not submitted yet (at most once in 30 minutes)."""
    f = _owned(db, fid, teacher)
    if state_of(f) != "open":
        raise HTTPException(409, "Only an open form can be reminded.")
    if f.last_reminded_at and now_utc() - f.last_reminded_at < REMIND_EVERY:
        raise HTTPException(409, "Students were reminded a moment ago. Try again in a few minutes.")
    done = set(db.scalars(select(FormResponse.student_id).where(FormResponse.form_id == fid, FormResponse.status == "submitted")))
    pending = [i for i in db.scalars(select(FormRecipient.student_id).where(FormRecipient.form_id == fid)) if i not in done]
    if pending:
        notify(db, pending, "form", f"Reminder: {f.title}", f"{teacher.name} is waiting for your answers" + (f". It closes {_fmt(f.closes_at)}." if f.closes_at else "."), "forms")
    f.last_reminded_at = now_utc()
    db.commit()
    return {"reminded": len(pending)}


# ---------------------------------------------------------------------------------- the student's side
def _mine(db: Session, fid: int, user: User) -> tuple[Form, FormRecipient]:
    rec = db.scalar(select(FormRecipient).where(FormRecipient.form_id == fid, FormRecipient.student_id == user.id))
    f = db.get(Form, fid)
    if not rec or not f or f.status == "draft":
        raise HTTPException(404, "Form not found")
    return f, rec


def _can_see_result(f: Form, resp: FormResponse | None) -> bool:
    if not resp or resp.status != "submitted" or f.kind not in ("quiz", "survey"):
        return False
    return f.show_results == "after_submit" or (f.show_results == "after_close" and state_of(f) == "closed")


def _my_status(f: Form, resps: list[FormResponse]) -> dict:
    st = state_of(f)
    r = pick_response(resps, f.keep_attempt)
    done = r is not None and r.status == "submitted"
    status = "submitted" if done else "inprogress" if r else ("missed" if st == "closed" else "todo")
    used = len(resps)
    editable = done and f.allow_edit and st == "open" and not f.time_limit_min
    show = _can_see_result(f, r)
    return {"status": status, "attempts_used": used, "response_id": r.id if r else None, "can_start": st == "open" and not any(x.status == "inprogress" for x in resps) and used < f.max_attempts,
            "can_resume": st == "open" and any(x.status == "inprogress" for x in resps), "can_edit": editable, "score": r.score if show and not r.needs_review else None, "max": r.max_score if show else None,
            "result_pending": bool(done and f.kind in ("quiz", "survey") and f.show_results != "never" and ((f.kind == "quiz" and r.needs_review) or not show)), "result_available": show}


@student_router.get("")
def my_forms(user: User = Depends(require_student), db: Session = Depends(get_db)):
    ids = list(db.scalars(select(FormRecipient.form_id).where(FormRecipient.student_id == user.id)))
    forms = [f for f in db.scalars(select(Form).where(Form.id.in_(ids), Form.status != "draft")) ] if ids else []
    resps: dict[int, list[FormResponse]] = {}
    for r in db.scalars(select(FormResponse).where(FormResponse.student_id == user.id, FormResponse.form_id.in_(ids or [0]))):
        resps.setdefault(r.form_id, []).append(r)
    teachers = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_({f.teacher_id for f in forms})))} if forms else {}
    nq = {k: v for k, v in db.execute(select(FormQuestion.form_id, func.count()).where(FormQuestion.form_id.in_(ids or [0])).group_by(FormQuestion.form_id))}
    items = [{"id": f.id, "title": f.title, "kind": f.kind, "subject": f.subject, "teacher": teachers.get(f.teacher_id, ""), "compulsory": f.compulsory, "state": state_of(f), "opens_at": iso(f.opens_at), "closes_at": iso(f.closes_at),
              "time_limit_min": f.time_limit_min, "max_attempts": f.max_attempts, "questions": nq.get(f.id, 0), "description": f.description[:300], "sent_at": iso(f.published_at), "show_results": f.show_results,
              **_my_status(f, resps.get(f.id, []))} for f in forms]
    rank = {"inprogress": 0, "todo": 1, "submitted": 2, "missed": 3}
    items.sort(key=lambda i: (rank[i["status"]], not i["compulsory"], i["closes_at"] or "9999"))
    return {"items": items}


@student_router.get("/{fid}")
def my_form(fid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """A form to answer: its questions (never the correct answers), the rules, and the student's own attempt so far."""
    f, _ = _mine(db, fid, user)
    resps = db.scalars(select(FormResponse).where(FormResponse.form_id == fid, FormResponse.student_id == user.id).order_by(FormResponse.attempt)).all()
    qs = questions_of(db, fid)
    cur = next((r for r in resps if r.status == "inprogress"), None) or (pick_response(resps, f.keep_attempt) if resps else None)
    mine = None
    if cur:
        fl = db.scalars(select(FormFile).where(FormFile.response_id == cur.id).order_by(FormFile.id)).all()
        mine = {"id": cur.id, "status": cur.status, "attempt": cur.attempt, "started_at": iso(cur.started_at), "answers": json.loads(cur.answers_json or "{}"),
                "files": [{"id": x.id, "qid": x.question_id, "name": x.original_name, "size": x.size} for x in fl],
                "ends_at": iso(cur.started_at + timedelta(minutes=f.time_limit_min)) if f.time_limit_min and cur.status == "inprogress" else None}
    teacher = db.get(User, f.teacher_id)
    return {"id": f.id, "title": f.title, "description": f.description, "kind": f.kind, "subject": f.subject, "teacher": teacher.name if teacher else "", "compulsory": f.compulsory, "state": state_of(f),
            "opens_at": iso(f.opens_at), "closes_at": iso(f.closes_at), "time_limit_min": f.time_limit_min, "max_attempts": f.max_attempts, "keep_attempt": f.keep_attempt, "allow_edit": f.allow_edit,
            "show_results": f.show_results, "questions": [public_question(q) for q in qs], "total_marks": sum(q["marks"] for q in qs), "mine": mine, **_my_status(f, list(resps)), "server_now": iso(now_utc())}


@student_router.post("/{fid}/start")
def start(fid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    f, _ = _mine(db, fid, user)
    st = state_of(f)
    if st != "open":
        raise HTTPException(409, "This form is not open." if st != "upcoming" else f"This form opens {_fmt(f.opens_at)}.")
    resps = db.scalars(select(FormResponse).where(FormResponse.form_id == fid, FormResponse.student_id == user.id)).all()
    cur = next((r for r in resps if r.status == "inprogress"), None)
    if cur:
        return {"response_id": cur.id, "resumed": True}
    if len(resps) >= f.max_attempts:
        raise HTTPException(409, "You have used all your attempts.")
    r = FormResponse(form_id=fid, student_id=user.id, attempt=len(resps) + 1, started_at=now_utc(), updated_at=now_utc())
    db.add(r)
    db.commit()
    return {"response_id": r.id, "resumed": False}


def _own_response(db: Session, rid: int, user: User) -> tuple[FormResponse, Form]:
    r = db.get(FormResponse, rid)
    if not r or r.student_id != user.id:
        raise HTTPException(404, "Answer not found")
    return r, db.get(Form, r.form_id)


def _writable(r: FormResponse, f: Form) -> None:
    """An answer can change while it is in progress, or after it was submitted if the teacher allowed editing and the form is still open."""
    st = state_of(f)
    if r.status == "submitted":
        if not (f.allow_edit and st == "open" and not f.time_limit_min):
            raise HTTPException(409, "This was already submitted and cannot be changed.")
    elif st == "closed" and now_utc() > (f.closes_at or now_utc()) + GRACE:
        raise HTTPException(409, "This form is closed.")


class DraftIn(BaseModel):
    answers: dict = {}


@student_router.put("/responses/{rid}/draft")
def save_draft(rid: int, body: DraftIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Keep the answers typed so far, so nothing is lost if the page closes (and a timed quiz can still be submitted when the timer ends)."""
    r, f = _own_response(db, rid, user)
    if r.status != "inprogress":
        raise HTTPException(409, "This was already submitted.")
    _writable(r, f)
    raw = json.dumps(body.answers, ensure_ascii=False)
    if len(raw) > 400_000:
        raise HTTPException(413, "That is too much text to save.")
    r.answers_json, r.updated_at = raw, now_utc()
    db.commit()
    return {"saved": True}


@student_router.post("/responses/{rid}/files/{qid}", status_code=201)
async def upload_answer_file(rid: int, qid: int, file: UploadFile = File(...), user: User = Depends(require_student), db: Session = Depends(get_db)):
    r, f = _own_response(db, rid, user)
    _writable(r, f)
    q = db.get(FormQuestion, qid)
    if not q or q.form_id != f.id or q.qtype != "file":
        raise HTTPException(404, "That is not a file question.")
    cfg = json.loads(q.config_json)
    if db.scalar(select(func.count()).select_from(FormFile).where(FormFile.response_id == rid, FormFile.question_id == qid)) >= cfg["max_files"]:
        raise HTTPException(409, f"You can upload {cfg['max_files']} file{'s' if cfg['max_files'] > 1 else ''} for this question. Remove one first.")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in cfg["types"]:
        raise HTTPException(415, f"This question accepts {', '.join(cfg['types'])} files.")
    stored = await save_upload(file, "formfile", max_bytes=cfg["max_mb"] * 1024 * 1024)
    row = FormFile(response_id=rid, question_id=qid, stored_name=stored.stored_name, original_name=stored.original_name[:200], size=stored.size, created_at=now_utc())
    db.add(row)
    db.commit()
    return {"id": row.id, "qid": qid, "name": row.original_name, "size": row.size}


@student_router.delete("/responses/{rid}/files/{fid}", status_code=204)
def remove_answer_file(rid: int, fid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    r, f = _own_response(db, rid, user)
    _writable(r, f)
    fl = db.get(FormFile, fid)
    if not fl or fl.response_id != rid:
        raise HTTPException(404, "File not found")
    (config.UPLOAD_DIR / fl.stored_name).unlink(missing_ok=True)
    db.delete(fl)
    db.commit()


class SubmitIn(BaseModel):
    answers: dict = {}


@student_router.post("/responses/{rid}/submit")
def submit(rid: int, body: SubmitIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Check every answer, mark what can be marked, and keep it. Mistakes are listed per question and nothing is lost."""
    r, f = _own_response(db, rid, user)
    _writable(r, f)
    now = now_utc()
    answers_in, timed_out = body.answers, False
    if r.status == "inprogress" and f.time_limit_min and now > r.started_at + timedelta(minutes=f.time_limit_min) + GRACE:
        answers_in, timed_out = json.loads(r.answers_json or "{}"), True                    # the timer ran out: what was saved counts, nothing typed later does
    qs = questions_of(db, f.id)
    nfiles = {k: v for k, v in db.execute(select(FormFile.question_id, func.count()).where(FormFile.response_id == rid).group_by(FormFile.question_id))}
    errors, clean = {}, {}
    for q in qs:
        key = str(q["id"])
        try:
            v = formtools.clean_answer(q["qtype"], q["config"], q["required"] and not timed_out, answers_in.get(key), nfiles.get(q["id"], 0))
        except formtools.FormError as e:
            errors[key] = str(e)
            continue
        if q["qtype"] == "file":
            v = [x.id for x in db.scalars(select(FormFile).where(FormFile.response_id == rid, FormFile.question_id == q["id"]).order_by(FormFile.id))] or None
        if v is not None:
            clean[key] = v
    if errors:
        return JSONResponse(status_code=422, content={"detail": f"{len(errors)} answer{'s need' if len(errors) > 1 else ' needs'} your attention.", "errors": errors})
    old = json.loads(r.answers_json or "{}") if r.status == "submitted" else {}
    manual = {k: m for k, m in json.loads(r.marks_json or "{}").get("manual", {}).items() if old.get(k) == clean.get(k)}      # a changed answer loses the teacher's old marks
    r.answers_json, r.status, r.submitted_at, r.timed_out, r.updated_at = formtools.dumps(clean), "submitted", now, timed_out or r.timed_out, now
    if f.kind == "quiz":
        _regrade(r, qs, manual)
    else:
        r.score, r.max_score, r.needs_review = None, 0, False
    db.commit()
    return {"submitted": True, "timed_out": timed_out, **_my_status(f, list(db.scalars(select(FormResponse).where(FormResponse.form_id == f.id, FormResponse.student_id == user.id))))}


@student_router.get("/{fid}/result")
def my_result(fid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Marks and the correct answers, when the teacher allows students to see them."""
    f, _ = _mine(db, fid, user)
    resps = db.scalars(select(FormResponse).where(FormResponse.form_id == fid, FormResponse.student_id == user.id)).all()
    r = pick_response(list(resps), f.keep_attempt)
    if not _can_see_result(f, r):
        raise HTTPException(403, "Your teacher shows the result after the form closes." if f.show_results == "after_close" else "Your teacher has not turned on results for this quiz.")
    if f.kind == "survey":                                                        # everyone's answers counted together, never who said what
        qs = questions_of(db, fid)
        return {"survey": True, "submitted": sum(1 for row in _rows(db, f, qs) if row["status"] == "submitted"), "questions": _question_stats(qs, _rows(db, f, qs))}
    answers, marks = json.loads(r.answers_json or "{}"), json.loads(r.marks_json or "{}").get("final", {})
    out = []
    for q in questions_of(db, fid):
        key = str(q["id"])
        out.append({"id": q["id"], "text": q["text"], "qtype": q["qtype"], "marks": q["marks"], "got": marks.get(key), "answer": answers.get(key), "correct": q["config"].get("correct"), "graded": bool(q["marks"])})
    return {"score": r.score, "max": r.max_score, "waiting": r.needs_review, "attempt": r.attempt, "questions": out}


# ---------------------------------------------------------------------------------- the To-Do list and reminders
def todo_items(db: Session, user: User) -> list[dict]:
    """Forms the student still has to fill: every open compulsory one, and the others that close within three days."""
    ids = list(db.scalars(select(FormRecipient.form_id).where(FormRecipient.student_id == user.id)))
    if not ids:
        return []
    done = set(db.scalars(select(FormResponse.form_id).where(FormResponse.student_id == user.id, FormResponse.status == "submitted", FormResponse.form_id.in_(ids))))
    now, items = now_utc(), []
    for f in db.scalars(select(Form).where(Form.id.in_(ids), Form.status == "published")):
        if f.id in done or state_of(f, now) != "open":
            continue
        if not f.compulsory and not (f.closes_at and f.closes_at - now <= timedelta(days=3)):
            continue
        word = KIND_WORD.get(f.kind, "form")
        items.append({"src": "form", "ref": f.id, "title": f"{'Compulsory ' + word if f.compulsory else word.capitalize()}: {f.title}",
                      "sub": (f"closes {_fmt(f.closes_at)}" if f.closes_at else "no deadline"), "start": None, "end": None, "done": False, "page": "forms", "compulsory": f.compulsory, "closes_at": iso(f.closes_at)})
    items.sort(key=lambda i: (not i["compulsory"], i["closes_at"] or "9999"))
    return items


def remind_due(db: Session, now: datetime | None = None) -> int:
    """A reminder a day and an hour before a deadline, to the students who have not submitted. Returns how many students were reminded."""
    now = now or now_utc()
    sent = 0
    for f in db.scalars(select(Form).where(Form.status == "published", Form.closes_at.is_not(None), Form.closes_at > now, Form.closes_at <= now + timedelta(days=1))):
        if state_of(f, now) != "open":
            continue
        left = f.closes_at - now
        stage = "hour" if left <= timedelta(hours=1) else "day"
        done = set(db.scalars(select(FormResponse.student_id).where(FormResponse.form_id == f.id, FormResponse.status == "submitted")))
        todo = [r for r in db.scalars(select(FormRecipient).where(FormRecipient.form_id == f.id)) if r.student_id not in done and not (r.reminded_hour if stage == "hour" else r.reminded_day)]
        if todo:
            notify(db, [r.student_id for r in todo], "form", f"{'Closing in an hour' if stage == 'hour' else 'Closes tomorrow'}: {f.title}", f"{'Compulsory. ' if f.compulsory else ''}Closes {_fmt(f.closes_at)}.", "forms")
            for r in todo:
                r.reminded_hour = r.reminded_hour or stage == "hour"
                r.reminded_day = True
            sent += len(todo)
    db.commit()
    return sent
