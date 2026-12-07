"""The college's organisation: the audit log, temporary passwords (made, kept encrypted until first use), staff IDs, department matching, and reading a staff list
from Excel, CSV or PDF."""
import csv
import io
import json
import re
import secrets
from datetime import datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import AuditLog, Department, StaffCredential, TeacherProfile, User
from .common import now_utc

DEFAULT_DEPARTMENTS = [("CSE", "Computer Science and Engineering"), ("IT", "Information Technology"), ("ECE", "Electronics and Communication Engineering"), ("EE", "Electrical Engineering"),
                       ("ME", "Mechanical Engineering"), ("CE", "Civil Engineering"), ("PE", "Production Engineering"), ("AS", "Applied Sciences")]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ID_ORDERS = {"dept_name": "Department, then name A to Z", "name": "Name A to Z", "file": "Order in the file", "hod_first": "HODs first, then department and name"}


# ---------------------------------------------------------------------------------- audit
def audit(db: Session, actor: User | None, action: str, target: str = "", department: str = "", **detail) -> None:
    """Record something an owner or HOD did. The caller commits."""
    db.add(AuditLog(actor_id=actor.id if actor else None, actor_name=actor.name if actor else "System", actor_role=actor.role if actor else "", action=action, target=target[:200],
                    department=(department or "")[:16], detail=json.dumps(detail, ensure_ascii=False, default=str) if detail else "", created_at=now_utc()))


# ---------------------------------------------------------------------------------- temporary passwords
def _fernet() -> Fernet:
    """The key lives in its own file next to the database (created on first use), so it survives restarts and is not the JWT secret."""
    path = Path(config.BASE_DIR) / ".staff_key"
    if not path.exists():
        path.write_bytes(Fernet.generate_key())
    return Fernet(path.read_bytes())


_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"            # no 0 O 1 l I: easy to read from a printed sheet


def temp_password() -> str:
    while True:
        pw = "".join(secrets.choice(_ALPHABET) for _ in range(10))
        if any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def keep_temp_password(db: Session, user: User, password: str) -> None:
    row = db.get(StaffCredential, user.id)
    token = _fernet().encrypt(password.encode()).decode()
    if row:
        row.secret, row.created_at = token, now_utc()
    else:
        db.add(StaffCredential(user_id=user.id, secret=token))


def read_temp_password(db: Session, user_id: int) -> str | None:
    row = db.get(StaffCredential, user_id)
    if not row:
        return None
    try:
        return _fernet().decrypt(row.secret.encode()).decode()
    except InvalidToken:
        return None


def password_changed(db: Session, user: User) -> None:
    """The person chose their own password: the temporary one is forgotten for good."""
    user.must_change_password = False
    row = db.get(StaffCredential, user.id)
    if row:
        db.delete(row)


# ---------------------------------------------------------------------------------- departments and IDs
def abbreviation(name: str) -> str:
    """'Computer Science and Engineering' becomes CSE, 'Applied Sciences' becomes AS."""
    words = [w for w in re.findall(r"[A-Za-z]+", name) if w.lower() not in ("and", "of", "the", "department", "dept")]
    if len(words) == 1:
        return words[0][:4].upper()
    return ("".join(w[0] for w in words).upper() or "DEPT")[:8]


def match_department(db: Session, text_value: str) -> Department | None:
    """A department the sheet names by code ('CSE'), by name ('Computer Science and Engineering') or by a close spelling."""
    t = (text_value or "").strip()
    if not t:
        return None
    key = re.sub(r"[^a-z0-9]+", "", t.lower())
    for d in db.scalars(select(Department)):
        if key in (re.sub(r"[^a-z0-9]+", "", d.code.lower()), re.sub(r"[^a-z0-9]+", "", d.name.lower())):
            return d
    for d in db.scalars(select(Department)):
        nm = re.sub(r"[^a-z0-9]+", "", d.name.lower())
        if len(key) >= 6 and (key in nm or nm in key):
            return d
        if abbreviation(t).lower() == d.code.lower() and len(t.split()) > 1:
            return d
    return None


def next_staff_numbers(db: Session) -> dict[str, int]:
    """The highest number already used in each department's IDs (CSE-007 gives CSE: 7)."""
    out: dict[str, int] = {}
    for (tid,) in db.execute(select(TeacherProfile.teacher_id)):
        m = re.match(r"^([A-Z]+)-(\d+)$", tid or "")
        if m:
            out[m.group(1)] = max(out.get(m.group(1), 0), int(m.group(2)))
    return out


def move_teacher(db: Session, user: User, code: str, actor: User | None) -> str | None:
    """Put a teacher in another department. A staff ID of the old department (CSE-002) is replaced by the next ID of the new one (ECE-005); the old ID keeps
    working for signing in, and the person is told. Returns the new ID, or None when it did not change. The caller commits."""
    from .notify import notify
    t = user.teacher
    t.department = code
    m = re.match(r"^([A-Z]+)-(\d+)$", t.teacher_id or "")
    if not m or m.group(1) == code:
        return None
    n = next_staff_numbers(db).get(code, 0) + 1
    new = f"{code}-{n:03d}"
    while db.scalar(select(TeacherProfile.user_id).where(TeacherProfile.teacher_id == new)):
        n += 1
        new = f"{code}-{n:03d}"
    old = t.teacher_id
    t.old_ids = (t.old_ids or ",").rstrip(",") + f",{old},"
    t.teacher_id = new
    db.flush()
    notify(db, [user.id], "profile", f"Your staff ID is now {new}", f"You moved to {code}. Sign in with {new} (your old ID {old} and your email still work).", "profile")
    audit(db, actor, "staff.new_id", f"{user.name}: {old} to {new}", code, old=old, new=new)
    return new


# ---------------------------------------------------------------------------------- reading a staff list
SYNONYMS = {
    "name": ("name", "fullname", "teachername", "staffname", "facultyname", "employeename", "nameofteacher", "nameofhod", "hodname", "nameofthefaculty", "nameofstaff", "faculty"),
    "employee_code": ("employeeid", "empid", "employeecode", "empcode", "staffid", "facultyid", "employeeno", "empno", "id", "teacherid", "staffcode"),
    "email": ("email", "emailid", "officialemail", "emailaddress", "mail", "mailid", "gmail", "eid"),
    "phone": ("phone", "mobile", "mobileno", "mobilenumber", "contact", "contactno", "phoneno", "phonenumber", "contactnumber"),
    "department": ("department", "dept", "departmentname", "branch", "deptname", "nameofdepartment"),
    "designation": ("designation", "post", "position", "rank", "title", "posting"),
    "qualification": ("qualification", "qualifications", "degree", "education"),
    "subjects": ("subjects", "subject", "subjectstaught", "teachingsubjects", "subjectsteaching", "courses"),
    "joining_date": ("dateofjoining", "doj", "joiningdate", "joinedon", "dateofjoin", "joined"),
    "role": ("role", "type", "category", "staffrole", "stafftype"),
}
LABELS = {"name": "Name", "employee_code": "Employee ID", "email": "Email", "phone": "Phone", "department": "Department", "designation": "Designation", "qualification": "Qualification",
          "subjects": "Subjects", "joining_date": "Date of joining", "role": "Role"}
_NORM = {s: field for field, names in SYNONYMS.items() for s in names}


def _key(cell) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(cell or "").lower())


def _find_header(rows: list[list]) -> tuple[int, dict[int, str]] | None:
    """The row that names the columns, and which column is which field. Looks in the first 20 rows, so a title line above the table is fine."""
    best = None
    for i, row in enumerate(rows[:20]):
        cols = {}
        for j, cell in enumerate(row):
            f = _NORM.get(_key(cell))
            if f and f not in cols.values():
                cols[j] = f
        if len(cols) >= 2 and ("name" in cols.values() or "email" in cols.values()) and (best is None or len(cols) > len(best[1])):
            best = (i, cols)
    return best


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return re.sub(r"\s+", " ", str(v)).strip()


def table_rows(filename: str, data: bytes) -> list[list]:
    """Every row of the first sheet, table or page of the file as plain text cells."""
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        text = data.decode("utf-8-sig", errors="replace")
        first = next((ln for ln in text.splitlines() if ln.strip()), "")
        delim = max(",;\t|", key=lambda d: first.count(d)) if any(d in first for d in ",;\t|") else ","     # the separator the title row uses most
        return [list(r) for r in csv.reader(io.StringIO(text), delimiter=delim)]
    if ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        for ws in wb.worksheets:
            rows = [[_cell(c) for c in r] for r in ws.iter_rows(values_only=True)]
            if _find_header(rows):
                return rows
        return [[_cell(c) for c in r] for r in wb.worksheets[0].iter_rows(values_only=True)] if wb.worksheets else []
    if ext == ".pdf":
        import pymupdf
        rows: list[list] = []
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for page in doc:
                found = False
                try:
                    for t in page.find_tables().tables:
                        rows += [[_cell(c) for c in r] for r in t.extract()]
                        found = True
                except Exception:
                    found = False
                if not found:                                                              # no ruled table: split each line where there is a wide gap or a tab
                    for line in page.get_text().splitlines():
                        if line.strip():
                            rows.append([c.strip() for c in re.split(r"\s{2,}|\t", line.strip())])
        return rows
    raise ValueError("Upload an Excel (.xlsx), CSV or PDF file. If the file is an old .xls, open it and save it as .xlsx first.")


def read_staff_list(filename: str, data: bytes) -> tuple[list[dict], dict[str, str], list[str]]:
    """(rows, which column became which field, warnings). Each row is a dict of the known fields plus `n`, its row number in the file."""
    rows = table_rows(filename, data)
    found = _find_header(rows)
    if not found:
        raise ValueError("I could not find the column titles. The first row of the table should have headings such as Name, Email and Department.")
    hdr_i, cols = found
    out = []
    for i, r in enumerate(rows[hdr_i + 1:], hdr_i + 2):
        rec = {f: _cell(r[j]) if j < len(r) else "" for j, f in cols.items()}
        if not any(rec.values()):
            continue
        rec["n"] = i
        out.append(rec)
    warnings = []
    if "email" not in cols.values():
        warnings.append("There is no Email column. Every person needs an email to get an account.")
    if "department" not in cols.values():
        warnings.append("There is no Department column.")
    return out, {LABELS[f]: str(rows[hdr_i][j]) for j, f in cols.items()}, warnings


# ---------------------------------------------------------------------------------- the owner
def create_owner(db: Session, college: dict, owner_name: str, email: str, password: str, defaults: bool = True) -> User:
    """Register the college and its one owner. Refuses when an owner already exists: there is only ever one."""
    from ..models import College
    from ..security import hash_password
    if db.scalar(select(User.id).where(User.role == "owner")):
        raise ValueError("This college already has an owner. There can be only one.")
    name = (college.get("name") or "").strip()
    off = (college.get("official_email") or "").strip()
    if len(name) < 3:
        raise ValueError("The college name is required.")
    if not EMAIL_RE.match(off):
        raise ValueError("The college's official email is required and must be a real email address.")
    if not (college.get("city") or "").strip():
        raise ValueError("The college's city is required.")
    if not EMAIL_RE.match(email.strip()):
        raise ValueError("The owner's email is not valid.")
    if len(password) < 8:
        raise ValueError("The password must be at least 8 characters.")
    if db.scalar(select(User.id).where(User.email == email.strip().lower())):
        raise ValueError("An account with that email already exists.")
    fields = ("name", "short_name", "code", "affiliation", "address", "city", "state", "pincode", "official_email", "phone", "website", "principal", "established")
    db.add(College(**{k: (college.get(k) or "").strip() for k in fields}))
    owner = User(email=email.strip().lower(), password_hash=hash_password(password), role="owner", name=owner_name.strip(), created_at=now_utc())
    db.add(owner)
    db.flush()
    if defaults and not db.scalar(select(Department.id)):
        db.add_all(Department(code=c, name=n) for c, n in DEFAULT_DEPARTMENTS)
    audit(db, owner, "college.register", name, official_email=off)
    db.commit()
    return owner
