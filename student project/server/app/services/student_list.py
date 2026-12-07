"""The owner's student list: an Excel / CSV / PDF with a row per student becomes accounts with a temporary password (students no longer sign up).
A student signs in with their URN (or their email) and the temporary password, and must choose their own password the first time."""
import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import StudentProfile, User
from . import org
from .common import now_utc

SYNONYMS = {
    "name": ("name", "studentname", "fullname", "nameofstudent", "nameofthestudent", "candidatename", "student"),
    "urn": ("urn", "universityrollno", "universityrollnumber", "universityroll", "unirollno", "urnno", "registrationno", "regno", "enrollmentno", "enrolmentno"),
    "crn": ("crn", "collegerollno", "collegerollnumber", "collegeroll", "crnno", "classrollno"),
    "roll": ("rollno", "roll", "rollnumber", "srno"),
    "email": ("email", "emailid", "emailaddress", "mail", "mailid", "gmail", "studentemail"),
    "phone": ("phone", "mobile", "mobileno", "mobilenumber", "contact", "contactno", "phoneno", "phonenumber"),
    "branch": ("branch", "department", "dept", "course", "stream", "programme", "program", "branchname"),
    "year": ("year", "studyyear", "currentyear", "yr", "classyear", "yearofstudy"),
    "section": ("section", "sec", "class", "classsection"),
    "subsection": ("group", "subsection", "subgroup", "batch", "labgroup", "practicalgroup"),
    "semester": ("semester", "sem", "currentsemester"),
}
LABELS = {"name": "Name", "urn": "URN", "crn": "CRN", "roll": "Roll no.", "email": "Email", "phone": "Phone", "branch": "Branch", "year": "Year", "section": "Section",
          "subsection": "Group", "semester": "Semester"}
_NORM = {s: f for f, names in SYNONYMS.items() for s in names}
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
NO_EMAIL_DOMAIN = "students.invalid"                    # a reserved name that never receives mail: the student has no email of their own yet


def _key(v) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(v or "").lower())


def _find_header(rows: list[list]):
    best = None
    for i, row in enumerate(rows[:20]):
        cols = {}
        for j, cell in enumerate(row):
            f = _NORM.get(_key(cell))
            if f and f not in cols.values():
                cols[j] = f
        if "name" in cols.values() and len(cols) >= 3 and (best is None or len(cols) > len(best[1])):
            best = (i, cols)
    return best


def number(v, lo: int, hi: int) -> int | None:
    """'3', '3rd', 'III', 'Year 3', 3.0 -> 3 (None when it is not a number in range)."""
    s = str(v or "").strip().lower()
    m = re.search(r"\d+", s)
    n = int(m.group()) if m else _ROMAN.get(re.sub(r"(year|yr|sem|semester|[^a-z])", "", s))
    return n if n is not None and lo <= n <= hi else None


def clean_id(v) -> str:
    return re.sub(r"[^A-Za-z0-9._/-]", "", str(v or "")).upper()[:32]


def read_student_list(filename: str, data: bytes) -> tuple[list[dict], dict[str, str], list[str]]:
    rows = org.table_rows(filename, data)
    found = _find_header(rows)
    if not found:
        raise ValueError("I could not find the column titles. The first row of the table should have headings such as Name, URN, Branch, Year and Section.")
    hdr, cols = found
    out = []
    for i, r in enumerate(rows[hdr + 1:], hdr + 2):
        rec = {f: org._cell(r[j]) if j < len(r) else "" for j, f in cols.items()}
        if any(rec.values()):
            rec["n"] = i
            out.append(rec)
    warnings = []
    if "urn" not in cols.values() and "email" not in cols.values():
        warnings.append("There is no URN and no Email column: students sign in with one of them.")
    for f, msg in (("branch", "There is no Branch (department) column."), ("year", "There is no Year column."), ("section", "There is no Section column.")):
        if f not in cols.values():
            warnings.append(msg)
    return out, {LABELS[f]: str(rows[hdr][j]) for j, f in cols.items()}, warnings


def _existing(db: Session) -> tuple[dict, dict, dict, dict]:
    """Everything the preview compares against, read once (a list of 50,000 students is checked in seconds, not one query per row)."""
    by_urn, by_crn, students = {}, {}, {}
    for uid, name, email, role, urn, crn, roll, year, branch, section, sub, sem, phone in db.execute(
            select(User.id, User.name, User.email, User.role, StudentProfile.urn, StudentProfile.crn, StudentProfile.roll_number, StudentProfile.year, StudentProfile.branch,
                   StudentProfile.section, StudentProfile.subsection, StudentProfile.semester, StudentProfile.phone).join(StudentProfile, StudentProfile.user_id == User.id)):
        students[uid] = {"name": name, "email": email, "role": role, "urn": urn, "crn": crn, "roll": roll, "year": year, "branch": branch, "section": section,
                         "subsection": sub, "semester": sem, "phone": phone}
        if urn:
            by_urn[urn] = uid
        if crn:
            by_crn[crn] = uid
    by_email = {e: (uid, role) for uid, e, role in db.execute(select(User.id, User.email, User.role))}
    return by_urn, by_crn, by_email, students


def build_preview(db: Session, raw: list[dict]) -> list[dict]:
    rows, seen = [], {"urn": {}, "crn": {}, "email": {}, "roll": {}}
    by_urn, by_crn, by_email, students = _existing(db)
    taken_rolls = {(v["roll"], v["year"], v["branch"], v["section"]): uid for uid, v in students.items()}
    depts: dict[str, object] = {}                                                  # a branch name is matched once, not on every row
    for x in raw:
        r = {"n": x["n"], "name": re.sub(r"\s+", " ", x.get("name", "")).strip(), "urn": clean_id(x.get("urn")), "crn": clean_id(x.get("crn")), "roll": clean_id(x.get("roll")),
             "email": x.get("email", "").strip().lower(), "phone": re.sub(r"[^0-9+ ]", "", x.get("phone", "")).strip()[:20], "branch_text": x.get("branch", "").strip(),
             "year": number(x.get("year"), 1, 6), "section": clean_id(x.get("section"))[:16], "subsection": clean_id(x.get("subsection"))[:16] or None, "semester": number(x.get("semester"), 1, 8)}
        p = []
        if not r["name"]:
            p.append("The name is missing.")
        if not r["urn"] and not r["email"]:
            p.append("Give a URN or an email: the student signs in with one of them.")
        if r["email"] and not org.EMAIL_RE.match(r["email"]):
            p.append("The email is not valid.")
        for f in ("urn", "crn", "email"):
            if r[f] and r[f] in seen[f]:
                p.append(f"This {f.upper() if f != 'email' else 'email'} is listed twice in the file (also row {seen[f][r[f]]}).")
            elif r[f]:
                seen[f][r[f]] = r["n"]
        key = r["branch_text"].lower()
        if key not in depts:
            depts[key] = org.match_department(db, r["branch_text"])
        dept = depts[key]
        r["branch"] = dept.code if dept else None
        if not r["branch_text"]:
            p.append("The branch (department) is missing.")
        elif not dept:
            p.append(f"There is no department “{r['branch_text']}”. Add it under Departments first, or correct the name.")
        if not r["year"]:
            p.append("The year is missing or not 1-6.")
        if not r["section"]:
            p.append("The section is missing.")
        if r["semester"] and r["year"] and (r["semester"] + 1) // 2 != r["year"]:
            p.append(f"Semester {r['semester']} is not in year {r['year']}.")
        uid = (by_urn.get(r["urn"]) if r["urn"] else None) or (by_crn.get(r["crn"]) if r["crn"] else None)
        role = "student" if uid else None
        if not uid and r["email"] and r["email"] in by_email:
            uid, role = by_email[r["email"]]
        r["action"], r["user_id"], r["changes"] = "create", None, {}
        if uid:
            if role != "student":
                p.append(f"This URN or email already belongs to a {role} account.")
            else:
                s = students[uid]
                r.update(action="update", user_id=uid)
                if r["branch"] and r["branch"] != s["branch"]:
                    p.append(f"Already a student of {s['branch']}. To move them to {r['branch']}, their HOD starts a department change.")
                for f, cur, new in (("name", s["name"], r["name"]), ("year", s["year"], r["year"]), ("section", s["section"], r["section"]), ("group", s["subsection"], r["subsection"]),
                                    ("semester", s["semester"], r["semester"]), ("phone", s["phone"], r["phone"]), ("crn", s["crn"], r["crn"]), ("urn", s["urn"], r["urn"])):
                    if new and new != cur:
                        r["changes"][f] = [cur, new]
        # the roll number must be free in the class: not used by another student already in the system, nor twice in this file
        roll = r["roll"] or r["urn"] or r["crn"]
        if roll and r["year"] and r["branch"] and r["section"]:
            k = (roll, r["year"], r["branch"], r["section"])
            if k in seen["roll"]:
                p.append(f"Roll number {roll} is listed twice for {r['branch']} year {r['year']} section {r['section']} (also row {seen['roll'][k]}).")
            else:
                seen["roll"][k] = r["n"]
            other = taken_rolls.get(k)
            if other and other != r["user_id"]:
                p.append(f"Roll number {roll} is already taken in {r['branch']} year {r['year']} section {r['section']}.")
        r["problems"] = p
        rows.append(r)
    return rows


def summary(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r["problems"]]
    return {"rows": len(rows), "create": sum(r["action"] == "create" for r in ok), "update": sum(r["action"] == "update" for r in ok), "hods": 0,
            "problems": sum(1 for r in rows if r["problems"]), "new_departments": []}


BATCH = 500


def apply(db: Session, rows: list[dict], owner: User, progress=None) -> dict:
    """Make the new accounts (temporary password, must choose their own at first sign-in) and update the students already in the system.
    Saved in batches of 500, so a list of 50,000 takes minutes and the progress can be shown; `progress(done, total)` is called after each batch. Commits.
    The college timetable of a new student is fetched at their first sign-in (not here: 50,000 at once would take hours)."""
    from ..models import StaffCredential
    from ..security import hash_temp_passwords
    created, updated, skipped = [], 0, []
    new = sorted((x for x in rows if x["action"] == "create"), key=lambda x: (x["branch"], x["year"], x["section"], x["name"].lower()))
    ups = [x for x in rows if x["action"] == "update"]
    total, done = len(new) + len(ups), 0
    pws = [org.temp_password() for _ in new]
    hashes = hash_temp_passwords(pws)                                             # all at once, on several threads
    fernet = org._fernet()
    now = now_utc()

    def make(r, pw, h):
        u = User(email=r["email"] or f"{r['urn'].lower()}@{NO_EMAIL_DOMAIN}", password_hash=h, role="student", name=r["name"], must_change_password=True, created_at=now)
        u.student = StudentProfile(roll_number=r["roll"] or r["urn"] or r["crn"], crn=r["crn"] or None, urn=r["urn"] or None, phone=r["phone"] or None, year=r["year"],
                                   branch=r["branch"], section=r["section"], subsection=r["subsection"], semester=r["semester"])
        db.add(u)
        db.flush()
        db.add(StaffCredential(user_id=u.id, secret=fernet.encrypt(pw.encode()).decode(), created_at=now))
        return u

    def keep(r, u, pw):
        r["user_id"] = u.id
        created.append({"user_id": u.id, "name": u.name, "urn": r["urn"], "crn": r["crn"], "login": r["urn"] or r["email"], "email": r["email"],
                        "class": f"{r['branch']} · Y{r['year']} · {r['section']}" + (f" · {r['subsection']}" if r["subsection"] else ""), "temp_password": pw})

    for i in range(0, len(new), BATCH):
        chunk = list(zip(new[i:i + BATCH], pws[i:i + BATCH], hashes[i:i + BATCH]))
        try:
            made = [(r, make(r, pw, h), pw) for r, pw, h in chunk]
            db.commit()
            for r, u, pw in made:
                keep(r, u, pw)
        except IntegrityError:                                                     # someone in this batch clashes: do it one by one, skip only the clashing ones
            db.rollback()
            for r, pw, h in chunk:
                try:
                    u = make(r, pw, h)
                    db.commit()
                    keep(r, u, pw)
                except IntegrityError:
                    db.rollback()
                    skipped.append({"n": r["n"], "name": r["name"], "why": f"Roll number {r['roll'] or r['urn']} is already taken in {r['branch']} year {r['year']} section {r['section']}."})
        done += len(chunk)
        if progress:
            progress(done, total)
    from sqlalchemy import update as sql_update

    def changes(r):
        prof = {"user_id": r["user_id"], **{f: r[f] for f in ("year", "section", "subsection", "semester", "phone", "crn", "urn") if r[f]}}
        return prof, ({"id": r["user_id"], "name": r["name"]} if r["name"] else None)

    for i in range(0, len(ups), BATCH):                                            # a whole batch in one statement each (a next-semester list of 50,000 takes seconds)
        chunk = ups[i:i + BATCH]
        try:
            groups: dict[tuple, list] = {}
            names = []
            for r in chunk:
                prof, nm = changes(r)
                groups.setdefault(tuple(sorted(prof)), []).append(prof)             # rows that change the same columns go together
                if nm:
                    names.append(nm)
            for rows_ in groups.values():
                if len(rows_[0]) > 1:
                    db.execute(sql_update(StudentProfile), rows_)
            if names:
                db.execute(sql_update(User), names)
            db.commit()
            updated += len(chunk)
        except IntegrityError:                                                     # a new CRN / URN / roll clashes with another student: one by one, skip only that one
            db.rollback()
            for r in chunk:
                prof, nm = changes(r)
                try:
                    if len(prof) > 1:
                        db.execute(sql_update(StudentProfile), [prof])
                    if nm:
                        db.execute(sql_update(User), [nm])
                    db.commit()
                    updated += 1
                except IntegrityError:
                    db.rollback()
                    skipped.append({"n": r["n"], "name": r["name"], "why": "Its new roll number, CRN or URN is already used by another student."})
        done += len(chunk)
        if progress:
            progress(done, total)
    org.audit(db, owner, "students.import", f"{len(created)} new students, {updated} updated", "", created=len(created), updated=updated, skipped=len(skipped))
    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped}
