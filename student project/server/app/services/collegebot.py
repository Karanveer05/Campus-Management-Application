"""The college assistant in the search bar: it answers from three places and never writes text of its own.

  * the college documents an admin uploaded (rules, fees, admission, hostel, holidays, circulars...), searched by meaning-of-words (TF-IDF) and quoted with the
    document name and page;
  * the Notice Board and the Events the person can see;
  * the person's own data, for questions that are about them: timetable, exams, attendance, syllabus.
A question none of them can answer gets an honest "not found" and a hint, not a guess.
"""
import logging
import re
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import (Announcement, AnnouncementRecipient, CollegeDoc, CollegeDocPassage, Event, EventRecipient, Exam, ExamRecipient, TimetableEntry, User)
from . import books as bookslib
from . import studytext
from .pyq import _stem

log = logging.getLogger("campus365.collegebot")
CATEGORIES = {"rules": "Rules & regulations", "fees": "Fees & scholarships", "admission": "Admission", "exams": "Exams & results", "holidays": "Holidays & calendar",
              "hostel": "Hostel & facilities", "circular": "Circular", "contact": "Contacts & departments", "other": "Other"}
_QUESTION_WORDS = {"what", "when", "where", "who", "whom", "which", "how", "why", "tell", "please", "can", "could", "does", "did", "will", "would", "should", "give", "show", "know", "need",
                   "want", "college", "campus", "gndec", "about", "explain", "details", "detail", "information", "info", "regarding"}
DAYS = {"monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6}
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ---------------------------------------------------------------------------------- searching words
def _tokens(text: str) -> list[str]:
    ws = [_stem(w) for w in re.findall(r"[a-z][a-z0-9]+", text.lower()) if w not in studytext.STOP and w not in _QUESTION_WORDS]
    return ws + [f"{a}_{b}" for a, b in zip(ws, ws[1:])]


class Idx:
    """TF-IDF over passages, with plural and -ing endings folded so "hostel fees" finds "Hostel fee"."""

    def __init__(self, items: list[dict]):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.items = items
        self.vec = TfidfVectorizer(analyzer=_tokens, sublinear_tf=True)
        try:
            self.matrix = self.vec.fit_transform([it["text"] for it in items]) if items else None
        except ValueError:                                                  # nothing but stop words
            self.matrix = None

    def search(self, query: str, k: int = 5, min_score: float = 0.08) -> list[dict]:
        if self.matrix is None or not _tokens(query):
            return []
        scores = (self.matrix @ self.vec.transform([query]).T).toarray().ravel()
        return [{**self.items[i], "score": float(scores[i])} for i in scores.argsort()[::-1][:k] if scores[i] >= min_score]


_CACHE: dict[tuple, Idx] = {}


def clear_cache() -> None:
    _CACHE.clear()


# ---------------------------------------------------------------------------------- the documents
def ingest_doc(doc_id: int, data: bytes, filename: str) -> None:
    """Read an uploaded document into passages (runs in the background after the upload)."""
    with SessionLocal() as db:
        doc = db.get(CollegeDoc, doc_id)
        if not doc:
            return
        try:
            pages, note = bookslib.extract_pages(data, filename=filename)
            rows = [CollegeDocPassage(doc_id=doc_id, page=p, text=t) for i, text in enumerate(pages, 1) for p, t in bookslib.passages_of(text, i)]
            if not rows:
                raise ValueError("No readable text was found in this file.")
            db.add_all(rows)
            doc.pages, doc.passages, doc.status, doc.note = len(pages), len(rows), "ready", note
        except Exception as e:
            log.warning("Reading college document %s failed: %s", doc_id, e)
            doc.status, doc.note = "failed", str(e)[:280] if isinstance(e, ValueError) else f"The file could not be read ({e.__class__.__name__})."
        db.commit()
    clear_cache()


def visible_docs(db: Session, dept: str) -> list[CollegeDoc]:
    return [d for d in db.scalars(select(CollegeDoc).where(CollegeDoc.status == "ready").order_by(CollegeDoc.created_at.desc())) if d.dept in ("", dept)]


def _doc_index(db: Session, docs: list[CollegeDoc]) -> Idx:
    key = tuple(sorted((d.id, d.passages) for d in docs))
    if key not in _CACHE:
        if len(_CACHE) > 8:
            _CACHE.clear()
        by_id = {d.id: d for d in docs}
        rows = db.execute(select(CollegeDocPassage.id, CollegeDocPassage.doc_id, CollegeDocPassage.page, CollegeDocPassage.text).where(CollegeDocPassage.doc_id.in_(list(by_id))).order_by(CollegeDocPassage.id)).all() if by_id else []
        _CACHE[key] = Idx([{"id": r.id, "doc_id": r.doc_id, "source": by_id[r.doc_id].title, "category": by_id[r.doc_id].category, "page": r.page, "text": r.text, "kind": "document"} for r in rows])
    return _CACHE[key]


# ---------------------------------------------------------------------------------- notices and events
def _nice(iso: str) -> str:
    try:
        return date.fromisoformat(iso[:10]).strftime("%d %b %Y")
    except ValueError:
        return iso


def _notice_items(db: Session, user: User) -> list[dict]:
    q = select(Announcement).order_by(Announcement.created_at.desc()).limit(150)
    if user.role == "student":
        q = q.join(AnnouncementRecipient, AnnouncementRecipient.announcement_id == Announcement.id).where(AnnouncementRecipient.student_id == user.id)
    else:
        q = q.where(Announcement.teacher_id == user.id)
    return [{"id": a.id, "source": "Notice Board", "title": a.title, "page": None, "date": a.created_at.strftime("%d %b %Y"), "text": f"{a.title}. {a.body}", "kind": "notice", "go": "announcements"} for a in db.scalars(q)]


def _event_items(db: Session, user: User) -> list[dict]:
    since = (date.today() - timedelta(days=60)).isoformat()
    q = select(Event).where(Event.end_date >= since).order_by(Event.start_date).limit(150)
    if user.role == "student":
        q = q.join(EventRecipient, EventRecipient.event_id == Event.id).where(EventRecipient.student_id == user.id)
    else:
        q = q.where(Event.teacher_id == user.id)
    out = []
    for e in db.scalars(q):
        when = _nice(e.start_date) + (f" to {_nice(e.end_date)}" if e.end_date != e.start_date else "") + (f", {e.start_time}" + (f" to {e.end_time}" if e.end_time else "") if e.start_time else "")
        out.append({"id": e.id, "source": "Holiday" if e.kind == "holiday" else "Events", "title": e.title, "page": None, "date": when, "kind": "holiday" if e.kind == "holiday" else "event", "go": "events",
                    "text": f"{e.title}. {e.description or ''} {('Date: ' + when + '.')} {('Venue: ' + e.location + '.') if e.location else ''}"})
    return out


# ---------------------------------------------------------------------------------- the person's own data
def _hm(t: str) -> str:
    h, m = divmod(int(t[:2]) * 60 + int(t[3:5]), 60)
    return f"{(h % 12) or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


def _timetable(db: Session, user: User, ql: str, now: datetime) -> dict:
    rows = db.scalars(select(TimetableEntry).where(TimetableEntry.owner_id == user.id, TimetableEntry.kind != "break").order_by(TimetableEntry.day, TimetableEntry.start)).all()
    if not rows:
        return {"title": "Your timetable", "lines": ["Your Time Table is empty. Add it in the Time Table page and I can answer this."], "go": "timetable"}

    def line(r):
        return f"{_hm(r.start)} to {_hm(r.end)}  {r.subject}" + (f" ({r.kind})" if r.kind and r.kind != "lecture" else "") + (f", room {r.room}" if r.room else "") + (f", {r.teacher_name}" if r.teacher_name and user.role == "student" else "")
    today = now.date()
    if re.search(r"next (class|lecture|period)|what.*next|\bnow\b", ql):
        for add in range(0, 8):
            d = today + timedelta(days=add)
            later = [r for r in rows if r.day == d.weekday() and (add > 0 or r.start > now.strftime("%H:%M"))]
            if later:
                r = later[0]
                return {"title": "Your next class", "lines": [f"{'Today' if add == 0 else 'Tomorrow' if add == 1 else d.strftime('%A')}: " + line(r)], "go": "timetable"}
        return {"title": "Your next class", "lines": ["You have no class coming up."], "go": "timetable"}
    if re.search(r"\bweek\b|whole|full|all days|every day", ql):
        lines = [f"{DAY_NAMES[d]}: " + "; ".join(f"{_hm(r.start)} {r.subject}" for r in rows if r.day == d) for d in range(7) if any(r.day == d for r in rows)]
        return {"title": "Your week", "lines": lines, "go": "timetable"}
    day = today
    if "tomorrow" in ql:
        day = today + timedelta(days=1)
    elif "yesterday" in ql:
        day = today - timedelta(days=1)
    else:
        for w, n in DAYS.items():
            if re.search(rf"\b{w}\b", ql):
                day = today + timedelta(days=(n - today.weekday()) % 7)
                break
    todays = [r for r in rows if r.day == day.weekday()]
    label = "today" if day == today else "tomorrow" if day == today + timedelta(days=1) else day.strftime("%A")
    return {"title": f"Your classes {label} ({day.strftime('%d %b')})", "lines": [line(r) for r in todays] or ["No class."], "go": "timetable"}


def _exams(db: Session, user: User, ql: str, now: datetime) -> dict:
    today = date.today().isoformat()
    q = select(Exam).where(Exam.exam_date >= today).order_by(Exam.exam_date, Exam.start).limit(60)
    if user.role == "student":
        q = q.join(ExamRecipient, ExamRecipient.exam_id == Exam.id).where(ExamRecipient.student_id == user.id)
    else:
        q = q.where(Exam.teacher_id == user.id)
    rows = list(db.scalars(q))
    words = [w for w in re.findall(r"[a-z]{3,}", ql) if w not in studytext.STOP and w not in _QUESTION_WORDS and w not in {"exam", "exams", "mst", "date", "dates", "test", "next", "upcoming", "when", "sheet", "datesheet", "paper", "papers", "final", "schedule"}]
    narrowed = [e for e in rows if any(w in (e.subject + " " + e.name).lower() for w in words)] if words else []
    rows = narrowed or rows
    if not rows:
        return {"title": "Your exams", "lines": ["No upcoming exam is set for you."], "go": "exams"}
    nxt = bool(re.search(r"\bnext\b|\bfirst\b|\bwhen\b", ql)) and not re.search(r"all|upcoming|list|dates", ql)
    rows = rows[:1] if nxt else rows[:8]
    return {"title": "Your next exam" if nxt else "Your upcoming exams", "go": "exams",
            "lines": [f"{_nice(e.exam_date)} ({date.fromisoformat(e.exam_date).strftime('%a')}), {_hm(e.start)} to {_hm(e.end)}: {e.subject}, {e.name}" + (f", room {e.room}" if e.room else "") for e in rows]}


def _attendance(db: Session, user: User, ql: str) -> dict:
    from ..models import AttendanceRecord
    from ..routers.attendance import DEFAULT_TARGET
    recs = list(db.scalars(select(AttendanceRecord).where(AttendanceRecord.student_id == user.id).order_by(AttendanceRecord.subject)))
    if not recs:
        return {"title": "Your attendance", "lines": ["No attendance has been marked for you yet."], "go": "attendance"}
    att, tot = sum(r.attended for r in recs), sum(r.total for r in recs)
    pct = lambda a, t: round(100 * a / t) if t else 0                                   # noqa: E731
    lines = [f"Overall: {pct(att, tot)}% ({att} of {tot} classes)"]
    low = [r for r in recs if r.total and pct(r.attended, r.total) < DEFAULT_TARGET]
    lines += [f"{r.subject}: {pct(r.attended, r.total)}% ({r.attended}/{r.total})" + (" - below " + str(DEFAULT_TARGET) + "%" if r in low else "") for r in recs if r.total]
    if low:
        lines.append(f"{len(low)} subject{'s are' if len(low) != 1 else ' is'} below {DEFAULT_TARGET}%. Attend the next classes to recover.")
    return {"title": "Your attendance", "lines": lines, "go": "attendance"}


def _syllabus(db: Session, user: User, ql: str) -> dict | None:
    from ..routers.college import syllabus_mine
    subs = syllabus_mine(None, user, db)["subjects"]
    hit = next((s for s in subs if s["title"].lower() in ql or (s.get("printed") and re.search(rf"\b{re.escape(s['printed'].lower())}\b", ql)) or (s.get("code") and s["code"].lower() in ql)), None)
    if not hit:
        return {"title": "Your syllabus", "lines": ["Ask with the subject name, for example “syllabus of " + (subs[0]["title"] if subs else "Operating Systems") + "”."] + [s["title"] for s in subs[:8]], "go": "syllabus"} if subs else None
    units = hit.get("units") or []
    n = re.search(r"unit\s*(\d+)", ql)
    if n and (u := next((u for u in units if u["no"] == int(n.group(1))), None)):
        return {"title": f"{hit['title']}: Unit {u['no']} {u['title']}", "lines": [t for t in (u.get("topics") or [u.get("text", "")]) if t][:15], "go": "syllabus"}
    return {"title": f"Syllabus of {hit['title']}", "lines": [f"Unit {u['no']}: {u['title']}" + (f" ({u['hours']} hours)" if u.get("hours") else "") for u in units] or ["The units are not listed."], "go": "syllabus"}


def personal(db: Session, user: User, q: str, now: datetime | None = None) -> list[dict]:
    """Cards for the questions that are about the person themselves. Only their own rows are ever read."""
    ql, now, cards = q.lower(), now or datetime.now(), []
    ex = bool(re.search(r"\bexams?\b|\bmst\b|date ?sheet|\btests?\b|\bpapers?\b", ql))
    if ex:
        cards.append(_exams(db, user, ql, now))
    if re.search(r"time ?table|\bclass(es)?\b|lectures?|\bperiods?\b|my day|next class", ql) or (re.search(r"\bschedule\b", ql) and not ex):
        cards.append(_timetable(db, user, ql, now))
    if user.role == "student":
        if re.search(r"attendance|\bpresent\b|\babsent\b|shortage|\bbunk", ql):
            cards.append(_attendance(db, user, ql))
        if re.search(r"syllabus|\bunits?\b|\btopics?\b|curriculum", ql):
            c = _syllabus(db, user, ql)
            if c:
                cards.append(c)
    return cards


# ---------------------------------------------------------------------------------- the answer
GREETING = re.compile(r"^\s*(hi|hello|hey|hii+|namaste|sat sri akal|good (morning|afternoon|evening)|help|what can you do)\W*$", re.I)
THANKS = re.compile(r"^\s*(thanks?|thank you|ok|okay|great|cool|bye)\W*$", re.I)


def ask(db: Session, user: User, dept: str, q: str) -> dict:
    q = re.sub(r"\s+", " ", q).strip()
    docs = visible_docs(db, dept)
    base = {"q": q, "cards": [], "passages": [], "docs": len(docs)}
    if GREETING.match(q):
        return {**base, "intro": "Hello! Ask me about the college: fees, rules, hostel, holidays, admission, exams, notices and events, or about you: your timetable, exams" + (", attendance and syllabus." if user.role == "student" else ".")}
    if THANKS.match(q):
        return {**base, "intro": "You are welcome. Ask me anything else about the college."}
    cards = personal(db, user, q)
    found = []
    if docs:
        found += _doc_index(db, docs).search(q, k=4, min_score=0.07)
    found += Idx(_notice_items(db, user) + _event_items(db, user)).search(q, k=3, min_score=0.1)
    found.sort(key=lambda h: -h["score"])
    passages = []
    for h in found[:5]:
        passages.append({"kind": h["kind"], "source": h["source"], "title": h.get("title"), "page": h["page"], "date": h.get("date"), "doc_id": h.get("doc_id"), "go": h.get("go"), "category": CATEGORIES.get(h.get("category", ""), None),
                         "score": round(h["score"], 3), "sentences": bookslib._highlight(h["text"], q)})
    out = {**base, "cards": cards, "passages": passages}
    if not cards and not passages:
        out["none"] = True
        out["intro"] = ("I could not find that in the college documents, notices or events. Try other words, or ask the college office." if docs
                        else "No college document has been uploaded yet, so I can only answer from notices, events and your own data. Ask an admin to upload the college documents.")
    elif passages:
        out["intro"] = "This is what the college documents say:" if any(p["kind"] == "document" for p in passages) else "This is what I found:"
    return out
