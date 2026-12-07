"""Timetable import from the college website: plan (a preview), apply, check for a newer version, and the nightly run.

Policy (chosen with the user): the website wins, but never silently over somebody's own work.
  * a teacher always sees a preview and confirms, OR
  * the nightly run applies by itself only when it would not replace anything entered by hand (first run and manual edits wait for a person).
"""
import hashlib
import json
import re
import logging
import threading
from dataclasses import asdict

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..models import CurriculumSubject, SourceCheck, StudentProfile, TeacherProfile, TimetableEntry, TimetableImport, User
from . import gndec
from .common import now_utc
from .notify import notify

log = logging.getLogger("campus365.sync")
PARSER_VERSION = 2                                       # bump when the timetable reader changes, so saved copies are re-read
_LOCK = threading.Lock()                                  # one website check at a time


class Busy(Exception):
    pass


# ---------------------------------------------------------------------------------- data in / out of the database
def dump(parsed: dict) -> str:
    return json.dumps({"generated": parsed["generated"], "groups": {k: [asdict(s) for s in v] for k, v in parsed["groups"].items()}})


def load(text: str) -> dict:
    d = json.loads(text)
    return {"generated": d["generated"], "groups": {k: [gndec.Slot(**s) for s in v] for k, v in d["groups"].items()}}


_KEY = lambda e: (e["day"], e["start"], e["end"], e["subject"], e["kind"], e["room"] or "", e["teacher_name"] or "", e["class_label"] or "")
_ROW = lambda e: (e.day, e.start, e.end, e.subject, e.kind, e.room or "", e.teacher_name or "", e.class_label or "")


# ---------------------------------------------------------------------------------- the plan: what would change
def plan(db: Session, parsed: dict, dept: str = "CSE") -> dict:
    """Work out, without writing anything, whose timetable would change and what of theirs would be replaced. Only the department's own students and teachers are considered."""
    existing: dict[int, list[TimetableEntry]] = {}
    for e in db.scalars(select(TimetableEntry)):
        existing.setdefault(e.owner_id, []).append(e)
    people = []
    codes = gndec._codes_for(parsed, dept, dept) or set()
    found_groups, used_groups = {g for g in parsed["groups"] if (k := gndec.parse_group(g)) and k[1] in codes}, set()      # this department's own classes

    def diff(uid: int, new: list[dict]) -> dict:
        old = existing.get(uid, [])
        same = sorted(_ROW(e) for e in old) == sorted(_KEY(e) for e in new)
        manual = sum(1 for e in old if e.source != "college")
        return {"changed": not same, "old": len(old), "new": len(new), "manual_replaced": manual if not same else 0, "added": max(0, len(new) - len(old)) if not same else 0}

    students = []
    for sp, u in db.execute(select(StudentProfile, User).join(User, User.id == StudentProfile.user_id).where(User.is_active.is_(True))).all():
        label = gndec.class_label(parsed, sp.year, sp.branch, sp.section, dept)
        if not label:
            continue                                                       # a branch, year or section the college file does not have: left alone
        new = gndec.entries_for_student(parsed, sp.year, sp.branch, sp.section, sp.subsection, dept)
        if not new:
            continue
        used_groups.add(label)
        students.append({"user_id": u.id, "name": u.name, "group": f"{label}{(sp.subsection or '')[len(sp.section):] if sp.subsection else ''}", "entries": new, **diff(u.id, new)})

    teachers, unmatched = [], []
    ours = [(u.id, u.name) for u, tp in db.execute(select(User, TeacherProfile).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.is_active.is_(True))).all()
            if gndec.dept_for_branch(tp.department) == dept]               # a teacher of another department keeps their own timetable
    for printed, entries in gndec.entries_by_teacher(parsed).items():
        uid = gndec.match_teacher(printed, ours)
        if uid is None:
            unmatched.append(printed)
            continue
        teachers.append({"user_id": uid, "name": next(n for i, n in ours if i == uid), "printed": printed, "entries": entries, **diff(uid, entries)})

    changed = [x for x in students + teachers if x["changed"]]
    return {"students": students, "teachers": teachers, "unmatched_teachers": sorted(unmatched), "groups_in_file": sorted(found_groups),
            "groups_without_students": sorted(g for g in found_groups if gndec.parse_group(g) and g not in used_groups and not any(g.startswith(u) for u in used_groups)),
            "totals": {"students_matched": len(students), "students_changed": sum(1 for s in students if s["changed"]), "teachers_matched": len(teachers),
                       "teachers_changed": sum(1 for t in teachers if t["changed"]), "teachers_unmatched": len(unmatched),
                       "entries_new": sum(x["new"] for x in changed), "manual_replaced": sum(x["manual_replaced"] for x in changed)}}


def summarise(p: dict) -> dict:
    """The small version kept with the import and shown to the teacher: counts, plus a short list of examples, never the full entries."""
    pick = lambda xs: [{"user_id": x["user_id"], "name": x["name"], "group": x.get("group") or x.get("printed"), "old": x["old"], "new": x["new"], "manual_replaced": x["manual_replaced"], "changed": x["changed"]} for x in xs]
    return {"totals": p["totals"], "unmatched_teachers": p["unmatched_teachers"][:60], "groups_without_students": p["groups_without_students"],
            "students": pick(p["students"])[:300], "teachers": pick(p["teachers"])[:200], "groups_in_file": p["groups_in_file"]}


# ---------------------------------------------------------------------------------- apply
def apply_import(db: Session, imp: TimetableImport, by: int | None = None, auto: bool = False) -> dict:
    """Replace the timetable of every matched person whose timetable differs, with the college one. Imported entries are marked as such."""
    p = plan(db, load(imp.data_json), imp.dept)
    changed = [x for x in p["students"] + p["teachers"] if x["changed"]]
    for x in changed:
        db.execute(delete(TimetableEntry).where(TimetableEntry.owner_id == x["user_id"]))
        db.add_all(TimetableEntry(owner_id=x["user_id"], source="college", import_id=imp.id, **e) for e in x["entries"])
    when = f"{imp.session}, from {imp.wef[8:10]}/{imp.wef[5:7]}/{imp.wef[:4]}"
    for x in changed:
        notify(db, [x["user_id"]], "timetable", "Your timetable was updated from the college website", f"{imp.dept} {when}. Open Time Table to see it.", "timetable")
    imp.status, imp.applied_at, imp.applied_by, imp.auto_applied = "applied", now_utc(), by, auto
    for old in db.scalars(select(TimetableImport).where(TimetableImport.dept == imp.dept, TimetableImport.id != imp.id, TimetableImport.status.in_(("pending", "applied")))):
        old.status = "superseded"                                           # only the newest applied version is "current"
    db.commit()
    return {"people_updated": len(changed), "students": sum(1 for x in changed if x in p["students"]), "teachers": sum(1 for x in changed if x in p["teachers"]),
            "entries_written": sum(x["new"] for x in changed), "manual_replaced": sum(x["manual_replaced"] for x in changed)}


def dismiss(db: Session, imp: TimetableImport) -> None:
    imp.status = "dismissed"
    db.commit()


# ---------------------------------------------------------------------------------- check the website
def _record(db: Session, key: str, ok: bool, digest: str | None = None, error: str | None = None) -> None:
    row = db.get(SourceCheck, key) or SourceCheck(source_key=key)
    db.add(row)
    row.last_checked_at = now_utc()
    if ok:
        row.last_ok_at, row.last_hash, row.last_error = row.last_checked_at, digest, None
    else:
        row.last_error = (error or "")[:500]
    db.commit()


def check_for_update(db: Session, dept: str = "CSE", auto_apply_if_safe: bool = False, fetch=None, wait: float = 0) -> dict:
    """Read the website now. Returns {'state': 'current' | 'pending' | 'applied', 'import': TimetableImport}.
    Raises gndec.FetchError (plain-words message) when the website cannot be read, and Busy if a check is already running (and still is after
    `wait` seconds: a sign-up waits its turn, a button press does not)."""
    if not _LOCK.acquire(timeout=wait):
        raise Busy("A check of the college website is already running. Try again in a minute.")
    key = f"timetable:{dept}"
    try:
        try:
            got = (fetch or gndec.fetch_latest)(dept)
        except gndec.FetchError as e:
            _record(db, key, False, error=str(e))
            raise
        digest = hashlib.sha256(got["html"].encode("utf-8")).hexdigest()
        _record(db, key, True, digest)
        same = db.scalar(select(TimetableImport).where(TimetableImport.dept == dept, TimetableImport.content_hash == digest, TimetableImport.status.in_(("pending", "applied"))).order_by(TimetableImport.id.desc()))
        if same:
            if json.loads(same.summary_json or "{}").get("parser") != PARSER_VERSION:           # the reader improved since this copy was saved: refresh it
                same.data_json = dump(got["parsed"])
                p0 = plan(db, got["parsed"], dept)
                same.summary_json = json.dumps({**summarise(p0), "parser": PARSER_VERSION})
                db.commit()
                if same.status == "applied" and p0["totals"]["manual_replaced"] == 0 and (p0["totals"]["students_changed"] or p0["totals"]["teachers_changed"]):
                    apply_import(db, same, auto=True)
            return {"state": "pending" if same.status == "pending" else "current", "import": same}
        imp = TimetableImport(dept=dept, session=got["session"], wef=got["wef"], url=got["url"], content_hash=digest, data_json=dump(got["parsed"]))
        p = plan(db, got["parsed"], dept)
        imp.summary_json = json.dumps({**summarise(p), "parser": PARSER_VERSION})
        db.add(imp)
        db.commit()
        if auto_apply_if_safe and p["totals"]["manual_replaced"] == 0 and (p["totals"]["students_changed"] or p["totals"]["teachers_changed"]):
            apply_import(db, imp, auto=True)                                # nothing of anyone's own would be replaced: no need to ask
            return {"state": "applied", "import": imp}
        if auto_apply_if_safe and not (p["totals"]["students_changed"] or p["totals"]["teachers_changed"]):
            imp.status = "applied"                                          # the website changed but nobody's timetable did
            db.commit()
            return {"state": "current", "import": imp}
        return {"state": "pending", "import": imp}
    finally:
        _LOCK.release()


def active_departments(db: Session) -> list[str]:
    """Departments somebody here belongs to (a student's branch or a teacher's department), plus CSE, which is always kept fresh. Only these are
    checked at night, so the college sites are not visited for departments nobody uses."""
    used = {"CSE"}
    for (branch,) in db.execute(select(StudentProfile.branch).distinct()):
        used.add(gndec.dept_for_branch(branch))
    for (dep,) in db.execute(select(TeacherProfile.department).distinct()):
        used.add(gndec.dept_for_branch(dep))
    return [d for d in gndec.DEPARTMENTS if d in used]


def dept_teacher_ids(db: Session, dept: str) -> list[int]:
    return [u.id for u, tp in db.execute(select(User, TeacherProfile).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.is_active.is_(True))).all()
            if gndec.dept_for_branch(tp.department) == dept]


def prime(db_factory) -> list[dict]:
    """Save a first copy of the timetable of every department that has none, so the sign-up form can list that department's real classes.
    Nothing is applied to anyone: it only waits as a version for the department's teachers."""
    out = []
    for dept in gndec.DEPARTMENTS:
        with db_factory() as db:
            if db.scalar(select(func.count()).select_from(TimetableImport).where(TimetableImport.dept == dept)):
                continue
            try:
                out.append({"dept": dept, "state": check_for_update(db, dept)["state"]})
            except (gndec.FetchError, Busy) as e:
                log.warning("First read of the %s timetable failed: %s", dept, e)
                out.append({"dept": dept, "state": "error", "error": str(e)})
    return out


def nightly(db_factory) -> list[dict]:
    """The once-a-night job: look at every department in use, apply what is safe, and tell that department's teachers about anything that needs their OK."""
    out = []
    with db_factory() as db:
        depts = active_departments(db)
    for dept in depts:
        with db_factory() as db:
            try:
                r = check_for_update(db, dept, auto_apply_if_safe=True)
            except (gndec.FetchError, Busy) as e:
                log.warning("Nightly timetable check for %s failed: %s", dept, e)
                out.append({"dept": dept, "state": "error", "error": str(e)})
            else:
                imp = r["import"]
                if r["state"] == "pending" and db.scalar(select(func.count()).select_from(TimetableImport).where(TimetableImport.id == imp.id, TimetableImport.status == "pending")):
                    notify(db, dept_teacher_ids(db, dept), "timetable", "New timetable on the college website",
                           f"{dept} {imp.session}, from {imp.wef[8:10]}/{imp.wef[5:7]}/{imp.wef[:4]}. Open Time Table > Import from college website to review and apply it.", "timetable")
                    db.commit()
                out.append({"dept": dept, "state": r["state"], "import_id": imp.id})
        out.append(_nightly_syllabus(db_factory, dept))
    return out


def _nightly_syllabus(db_factory, dept: str) -> dict:
    from . import gndec_syllabus, syllabus_sync                      # imported here: syllabus_sync imports this module
    with db_factory() as db:
        try:
            r = syllabus_sync.check_for_update(db, dept)
        except (gndec.FetchError, Busy) as e:
            log.warning("Nightly syllabus check for %s failed: %s", dept, e)
            return {"dept": dept, "what": "syllabus", "state": "error", "error": str(e)}
        if r["state"] == "pending":
            notify(db, dept_teacher_ids(db, dept), "syllabus", "Syllabus changed on the college website", f"{dept}: open Syllabus > College syllabus to review and apply it.", "syllabus")
            db.commit()
        return {"dept": dept, "what": "syllabus", "state": r["state"], "import_id": r["import"].id}


# ---------------------------------------------------------------------------------- one student: sign-up, refresh, class list
_G = re.compile(r"^D(\d)\s+([A-Z]+)\s+([A-Z])(\d*)$")


def classes(db: Session, dept: str = "CSE") -> dict:
    """The real classes in the newest college timetable file: {'branch': 'CSE', 'years': {'3': {'C': ['C1','C2',...]}}}. Empty when nothing is saved yet."""
    imp = db.scalar(select(TimetableImport).where(TimetableImport.dept == dept, TimetableImport.status.in_(("applied", "pending"))).order_by(TimetableImport.id.desc()))
    if not imp:
        return {"branch": dept, "years": {}}
    years: dict[str, dict[str, set]] = {}
    parsed = load(imp.data_json)
    codes = gndec._codes_for(parsed, dept, dept) or set()                  # a department's file also carries other branches' first-year tables: not listed
    labels = set(parsed["groups"]) | {g for ss in parsed["groups"].values() for s in ss for g in s.groups}
    for lab in labels:
        g = gndec.parse_group(lab)
        if not g or g[1] not in codes:
            continue
        y, _code, sec, num = str(g[0]), g[1], g[2], g[3]
        subs = years.setdefault(y, {}).setdefault(sec, set())
        if num:
            subs.add(f"{sec}{num}")
    return {"branch": dept, "years": {y: {sec: sorted(subs, key=lambda x: (len(x), x)) for sec, subs in sorted(secs.items())} for y, secs in sorted(years.items())}}


def _write_student(db: Session, sp: StudentProfile, uid: int, parsed: dict, import_id: int | None, dept: str | None = None) -> dict:
    """Replace this student's college-imported slots with their class's slots. Anything they added by hand stays."""
    new = gndec.entries_for_student(parsed, sp.year, sp.branch, sp.section, sp.subsection, dept)
    if not new:
        return {"state": "no_class", "entries": 0}
    db.execute(delete(TimetableEntry).where(TimetableEntry.owner_id == uid, TimetableEntry.source == "college"))
    manual = list(db.scalars(select(TimetableEntry).where(TimetableEntry.owner_id == uid)))
    kept = [e for e in new if not any(m.day == e["day"] and e["start"] < m.end and m.start < e["end"] for m in manual)]
    db.add_all(TimetableEntry(owner_id=uid, source="college", import_id=import_id, **e) for e in kept)
    db.commit()
    return {"state": "ok", "entries": len(kept), "skipped_for_own_slots": len(new) - len(kept)}


def class_exists(parsed: dict, sp: StudentProfile, dept: str | None = None) -> bool:
    return bool(gndec.class_label(parsed, sp.year, sp.branch, sp.section, dept))


SIGN_UP_WAIT = 240                                                      # seconds a sign-up waits for another department's check to finish
FRESH_HOURS = 6                                                          # a copy of the department's timetable read this recently is not read again at sign-up


def _saved_import(db: Session, dept: str) -> TimetableImport | None:
    return db.scalar(select(TimetableImport).where(TimetableImport.dept == dept, TimetableImport.status.in_(("applied", "pending"))).order_by(TimetableImport.id.desc()))


def _read_recently(db: Session, dept: str, hours: float = FRESH_HOURS) -> bool:
    chk = db.get(SourceCheck, f"timetable:{dept}")
    return bool(chk and chk.last_ok_at and (now_utc() - chk.last_ok_at).total_seconds() < hours * 3600)


def sync_student(db: Session, user: User, dept: str = "CSE", fetch=None, from_saved: bool = False, refresh: bool = False) -> dict:
    """Get one student's timetable (and make sure the syllabus is loaded) from the college website. Used at sign-up and by the refresh button.
    from_saved=True skips the website and uses the copy already saved (instant; used when a profile changes). Otherwise the website is read,
    unless the department's timetable was read in the last few hours (the nightly check keeps it fresh); refresh=True always reads it."""
    from . import gndec_syllabus, syllabus_sync                          # imported here: both import this module
    sp = user.student
    if sp is None:
        raise ValueError("Only students have a class timetable")
    note = []
    imp = None
    if from_saved or (not refresh and _read_recently(db, dept)):
        imp = _saved_import(db, dept)
    if imp is None:
        imp = check_for_update(db, dept, fetch=fetch, wait=SIGN_UP_WAIT)["import"]      # raises gndec.FetchError / Busy
    parsed = load(imp.data_json)
    if not class_exists(parsed, sp, dept):
        return {"state": "no_class", "entries": 0, "session": imp.session,
                "message": f"We couldn't find {sp.branch} year {sp.year} section {sp.section} on the college timetable ({imp.session}). Check your details, or upload your timetable below."}
    month = re.search(r"jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec", imp.session or "", re.I)
    if month:
        odd_session = month.group(0).lower() in ("jul", "aug", "sep", "oct", "nov", "dec")
    else:
        odd_session = int(imp.wef[5:7]) >= 7 if imp.wef else None            # no session written on the page: judge by the date the timetable starts
    if sp.semester and odd_session is not None and (sp.semester % 2 == 1) != odd_session:
        note.append(f"The college timetable on the website is for {imp.session}, which is for {'odd' if odd_session else 'even'} semesters, but you are in semester {sp.semester}. "
                    f"It was loaded for your class anyway; check it, and press Update when the college publishes your semester's timetable.")
    r = _write_student(db, sp, user.id, parsed, imp.id, dept)
    if r["state"] == "no_class":                                           # the class exists but the file only has it per lab batch and the student has none on their profile
        return {**r, "session": imp.session, "message": f"Your class is on the college timetable ({imp.session}), but it is published by lab batch and your profile has no batch (like A1). "
                                                         "Ask your mentor to add your batch, or upload your timetable."}
    syl = {"courses": db.scalar(select(func.count()).select_from(CurriculumSubject).where(CurriculumSubject.dept == dept))}
    if not from_saved and (not syl["courses"]):
        try:
            sr = syllabus_sync.check_for_update(db, dept, wait=SIGN_UP_WAIT)
            syl["state"] = sr["state"]
        except (gndec.FetchError, Busy) as e:
            note.append(f"Your timetable is ready, but the syllabus could not be loaded yet ({e}). It will appear after the next nightly check.")
    if not from_saved:                                                    # a rebuild after a mentor fixes the class is already announced by the mentor's own notice
        notify(db, [user.id], "timetable", "Your timetable is ready", f"Loaded from the college website: {imp.dept} {imp.session}.", "timetable")
    db.commit()
    return {**r, "session": imp.session, "wef": imp.wef, "syllabus": syl, "notes": note,
            "message": f"Your timetable has {r['entries']} classes from the college website ({imp.session})."}
