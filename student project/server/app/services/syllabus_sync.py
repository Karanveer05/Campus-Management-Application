"""Syllabus import from the college website. Policy (chosen with the user): the first import fills an empty catalogue by itself;
after that a changed syllabus is held for a teacher to review, and teachers are told."""
import hashlib
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CurriculumSubject, SyllabusImport, User
from . import gndec, gndec_syllabus
from .college_sync import Busy, _LOCK, _record, dept_teacher_ids
from .common import now_utc
from .notify import notify


def _hash(course: dict) -> str:
    return hashlib.sha256(json.dumps(course, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def plan(db: Session, dept: str, courses: list[dict]) -> dict:
    have = {s.code: s for s in db.scalars(select(CurriculumSubject).where(CurriculumSubject.dept == dept))}
    new, changed, same = [], [], 0
    for c in courses:
        old = have.get(c["code"])
        row = {"code": c["code"], "title": c["title"], "semester": c["semester"]}
        if not old:
            new.append(row)
        elif old.content_hash != _hash(c):
            changed.append(row)
        else:
            same += 1
    seen = {c["code"] for c in courses}
    removed = [{"code": s.code, "title": s.title, "semester": s.semester} for s in have.values() if s.code not in seen]
    sems = sorted({c["semester"] for c in courses})
    return {"total": len(courses), "semesters": sems, "new": new, "changed": changed, "unchanged": same, "removed": removed,
            "units": sum(len(c["units"]) for c in courses), "topics": sum(len(u["topics"]) for c in courses for u in c["units"])}


PARSER_VERSION = 2                                         # bump when the syllabus reader learns to read more; saved copies are then re-read quietly


def apply_import(db: Session, imp: SyllabusImport, auto: bool = False, quiet: bool = False) -> dict:
    courses = json.loads(imp.data_json)
    p = plan(db, imp.dept, courses)
    have = {s.code: s for s in db.scalars(select(CurriculumSubject).where(CurriculumSubject.dept == imp.dept))}
    for c in courses:
        row = have.get(c["code"]) or CurriculumSubject(dept=imp.dept, code=c["code"])
        row.title, row.semester, row.scheme, row.credits, row.kind = c["title"], c["semester"], c.get("scheme", ""), c.get("credits"), c.get("kind", "Theory")
        row.ltp = f'{c["l"]}-{c["t"]}-{c["p"]}'
        row.data_json = json.dumps({k: c[k] for k in ("units", "outcomes", "experiments", "books", "reference", "online", "course_type") if k in c}, ensure_ascii=False)
        row.content_hash, row.source_url, row.import_id, row.updated_at = _hash(c), imp.url, imp.id, now_utc()
        db.add(row)
    imp.status, imp.applied_at, imp.auto_applied = "applied", now_utc(), auto
    for old in db.scalars(select(SyllabusImport).where(SyllabusImport.dept == imp.dept, SyllabusImport.id != imp.id, SyllabusImport.status.in_(("pending", "applied")))):
        old.status = "superseded"
    db.commit()
    if not quiet and (p["changed"] or (p["new"] and not auto)):        # people are told about changes, not about the very first fill
        teachers = dept_teacher_ids(db, imp.dept)
        notify(db, teachers, "syllabus", "Syllabus updated from the college website", f'{len(p["new"])} new and {len(p["changed"])} changed courses ({imp.dept}).', "syllabus")
        db.commit()
    return {"courses": len(courses), "new": len(p["new"]), "changed": len(p["changed"]), "removed": len(p["removed"])}


def dismiss(db: Session, imp: SyllabusImport) -> None:
    imp.status = "dismissed"
    db.commit()


def check_for_update(db: Session, dept: str = "CSE", fetch=None, auto_first: bool = True, wait: float = 0) -> dict:
    """Read the syllabus file now. {'state': 'current'|'pending'|'applied', 'import': SyllabusImport}."""
    if not _LOCK.acquire(timeout=wait):
        raise Busy("A check of the college website is already running. Try again in a minute.")
    key = f"syllabus:{dept}"
    try:
        try:
            got = (fetch or gndec_syllabus.fetch_syllabus)(dept)
        except gndec.FetchError as e:
            _record(db, key, False, error=str(e))
            raise
        _record(db, key, True, got["hash"])
        same = db.scalar(select(SyllabusImport).where(SyllabusImport.dept == dept, SyllabusImport.content_hash == got["hash"], SyllabusImport.status.in_(("pending", "applied"))).order_by(SyllabusImport.id.desc()))
        if same:
            if json.loads(same.summary_json or "{}").get("parser") != PARSER_VERSION:         # the reader has improved since this copy was saved: read it again, quietly
                same.data_json = json.dumps(got["courses"], ensure_ascii=False)
                same.summary_json = json.dumps({**json.loads(same.summary_json or "{}"), "parser": PARSER_VERSION, "urls": got.get("urls") or [got["url"]]}, ensure_ascii=False)
                db.commit()
                if same.status == "applied":
                    apply_import(db, same, auto=True, quiet=True)
            return {"state": "pending" if same.status == "pending" else "current", "import": same}
        imp = SyllabusImport(dept=dept, url=got["url"], content_hash=got["hash"], data_json=json.dumps(got["courses"], ensure_ascii=False))
        p = plan(db, dept, got["courses"])
        imp.summary_json = json.dumps({**p, "urls": got.get("urls") or [got["url"]], "parser": PARSER_VERSION}, ensure_ascii=False)
        db.add(imp)
        db.commit()
        if auto_first and not p["changed"] and not p["removed"]:       # only additions: nothing existing is touched
            apply_import(db, imp, auto=True)
            return {"state": "applied", "import": imp}
        return {"state": "pending", "import": imp}
    finally:
        _LOCK.release()


# ---------------------------------------------------------------------------------- matching timetable names to courses
import re as _re

_STOP = {"and", "of", "using", "to", "the", "in", "for", "with", "&"}
_NOISE = _re.compile(r"\b(lab|group|tut|tutorial|practical)\b.*$|\(\s*[LTP]\s*\)|\(\s*elective\s*\)|\bMC\b|\bE\d\b", _re.I)


def base_subject(name: str) -> str:
    """'GAI Lab A1' -> 'GAI', 'TOC (L)' -> 'TOC', 'Desg. Think. Lab' -> 'Desg. Think.'"""
    name = (name or "").replace("_", " ")                              # "DS_LAB" is "DS LAB"
    return _re.sub(r"\s+", " ", _NOISE.sub("", name)).strip(" -.")


_ROMAN = _re.compile(r"^(i|ii|iii|iv|v|vi|vii|viii|ix|x)$")


def _words(title: str, keep_number: bool = False) -> list[str]:
    ws = [w for w in _re.findall(r"[A-Za-z]+", title.lower()) if w not in _STOP]
    if not keep_number and len(ws) > 1 and _ROMAN.match(ws[-1]):
        ws = ws[:-1]                                                   # "Mathematics-III": the III is the part number, not an initial
    return ws


def matches(printed: str, title: str) -> bool:
    """The timetable prints short names ('DAA', 'Desg. Think.', 'Cyber Security'). Match by full name, by initials, or by word prefixes."""
    p = base_subject(printed)
    if not p:
        return False
    title = title.replace("&", " and ")                                 # "Probability & Statistics"
    words = _words(title)
    if _re.sub(r"\W+", "", p.lower()) == _re.sub(r"\W+", "", title.lower()):
        return True
    letters = _re.sub(r"[^A-Za-z]", "", p)
    if len(letters) >= 2 and letters.isupper():
        raw = _re.findall(r"[A-Za-z]+", title)
        if len(raw) > 1 and _ROMAN.match(raw[-1].lower()):
            raw = raw[:-1]
        keep = [w for w in raw if w.lower() not in _STOP]
        variants = {"".join(w[0] for w in keep).upper(),                                    # DAA, CNS, DWBI
                    "".join(w[0] for w in raw if w.lower() != "and").upper(),               # TOC (keeps "of")
                    "".join(w[0] for w in raw if w.lower() not in _STOP or w.lower() == "and").upper(),   # PAS (keeps "and")
                    "".join(w if len(w) <= 2 and w.isupper() else w[0] for w in keep).upper()}   # GAI (keeps "AI" whole)
        tries = {letters} | ({letters[:-1]} if len(letters) >= 4 and letters.endswith("S") else set())      # OOPS for Object Oriented Programming
        if any(t in variants or (len(t) >= 3 and any(v.startswith(t) for v in variants)) for t in tries):
            return True
    toks = _re.findall(r"[A-Za-z]+", p.lower())                          # also for capitals: "MATHS-III" is the words Maths and III
    words = _words(title, keep_number=bool(toks) and bool(_ROMAN.match(toks[-1])))
    if any(len(t) < 2 and not _ROMAN.match(t) for t in toks):             # a single letter ("M & I") says too little to match words by prefix
        return False
    return 2 <= len(toks) <= len(words) and all(_abbrev(t, words[i]) for i, t in enumerate(toks))


def loose_matches(printed: str, title: str) -> bool:
    """An abbreviation of four or more capitals whose letters occur in the title in order, starting with the title's first letter
    (MPMC: Microprocessor and Microcontroller). Only trusted when exactly one course fits (see courses_for_timetable). Three letters fit too many
    titles by chance ("EPS" fits Edge Computing Software), so those are left for the person to pick."""
    letters = _re.sub(r"[^A-Za-z]", "", base_subject(printed))
    if len(letters) < 4 or not letters.isupper():
        return False
    squeezed = "".join(_re.findall(r"[a-z]+", title.replace("&", " and ").lower()))
    words = _words(title)
    if not words or squeezed[:1] != letters[0].lower():
        return False
    it = iter(squeezed)
    return all(ch.lower() in it for ch in letters)


def _abbrev(t: str, word: str) -> bool:
    """'think' for 'thinking', 'desg' for 'design' (letters in order, same first letter)."""
    if word.startswith(t):
        return True
    it = iter(word)
    return t[0] == word[0] and len(t) >= 3 and all(ch in it for ch in t)


def _same_title(title: str) -> str:
    """A title reduced so that 'Microprocessor and Microcontroller' and 'Microprocessors and Microcontrollers' count as the same course."""
    return _re.sub(r"s\b", "", _re.sub(r"[^a-z ]+", " ", title.lower())).replace(" ", "")


def _unique(rows: list[CurriculumSubject]) -> CurriculumSubject | None:
    """The one course the rows are about (the same title in two schemes counts once), or None when they are about several."""
    seen: dict[str, CurriculumSubject] = {}
    for r in rows:
        if "lab" not in r.title.lower():                                 # a lab course never counts here: it is reached through its theory course (a guess that lands on a
            seen.setdefault(_same_title(r.title), r)                     # lab, like JPAL on "Java Programming Laboratory", is almost always wrong)
    return next(iter(seen.values())) if len(seen) == 1 else None


def courses_for_timetable(db: Session, dept: str, names: list[str], semesters: list[int] | None = None) -> tuple[list, list[str]]:
    """Courses that match the subjects on someone's timetable, and the timetable names that match nothing (e.g. other departments' subjects).
    Each name is looked for in the person's own semester first, then in the other semesters (nearest first: a timetable can carry a subject
    the syllabus lists one semester away). If nothing fits by name or initials, two looser rules are tried, each only when exactly one course
    fits: an abbreviation of four or more letters whose letters occur in the title in order (MPMC), and a whole word the title starts with
    (Seminar). Anything still unmatched is left for the person to pick or upload."""
    rows = list(db.scalars(select(CurriculumSubject).where(CurriculumSubject.dept == dept)))
    rows.sort(key=lambda r: (r.semester, "lab" in r.title.lower(), r.code.upper().startswith("O"), -int(r.scheme or 0), r.code))   # theory before lab, core before open electives, newest scheme first
    mine = [r for r in rows if not semesters or r.semester in semesters] or rows
    ref = sum(semesters) / len(semesters) if semesters else 0
    nearest = sorted(rows, key=lambda r: abs(r.semester - ref)) if semesters else rows                 # stable: the order above is kept within a semester
    found, unmatched, seen = [], [], set()
    for printed in sorted({base_subject(n) for n in names if base_subject(n)}):
        hit = next((r for r in mine if matches(printed, r.title)), None) or next((r for r in nearest if matches(printed, r.title)), None)
        for pool in (mine, nearest):
            if hit:
                break
            hit = _unique([r for r in pool if loose_matches(printed, r.title)])
        for pool in (mine, nearest):
            if hit:
                break
            if len(printed) >= 5 and " " not in printed:
                hit = _unique([r for r in pool if _re.sub(r"[^a-z ]+", " ", r.title.lower()).split()[:1] == [printed.lower()]])
        if hit and hit.id not in seen:
            seen.add(hit.id)
            found.append((printed, hit))
        elif not hit:
            unmatched.append(printed)
    return found, unmatched
