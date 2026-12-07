"""The owner's side: the college profile, departments and their HODs, all staff (with the staff list upload and the Excel download), the audit log and notices to staff.
Only the single owner account can use these."""
import io
import json
import re
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, contains_eager

from .. import config
from ..database import get_db
from ..schemas import HAS_TEXT
from ..deps import current_user, require_owner
from ..models import (AuditLog, College, Department, MentorStudent, StaffCredential, StaffImport, StaffNotice, StaffNoticeFile, StaffNoticeRecipient, StudentProfile, TeacherProfile, User)
from ..security import hash_password
from ..services import formexport, org, student_list
from ..services.common import iso, now_utc, parse_client_dt
from ..services.notify import notify
from ..services.uploads import save_upload

router = APIRouter(prefix="/api/owner", tags=["owner"])
HOD_LABEL = {"hod": "HOD", "teacher": "Teacher", "both": "HOD and teacher"}


# ---------------------------------------------------------------------------------- the college
class CollegeIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    short_name: str = Field(default="", max_length=40)
    code: str = Field(default="", max_length=40)
    affiliation: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=400)
    city: str = Field(default="", max_length=80)
    state: str = Field(default="", max_length=80)
    pincode: str = Field(default="", max_length=12)
    official_email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40)
    website: str = Field(default="", max_length=200)
    principal: str = Field(default="", max_length=120)
    established: str = Field(default="", pattern=r"^(\d{4})?$")


def college_of(db: Session) -> College | None:
    return db.scalar(select(College).order_by(College.id))


def college_out(c: College | None) -> dict | None:
    if not c:
        return None
    return {k: getattr(c, k) for k in ("name", "short_name", "code", "affiliation", "address", "city", "state", "pincode", "official_email", "phone", "website", "principal", "established")}


@router.get("/college")
def get_college(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    return college_out(college_of(db))


@router.put("/college")
def put_college(body: CollegeIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    if body.official_email and not org.EMAIL_RE.match(body.official_email):
        raise HTTPException(422, "The official email is not valid.")
    c = college_of(db) or College(name=body.name)
    for k, v in body.model_dump().items():
        setattr(c, k, v.strip())
    db.add(c)
    org.audit(db, owner, "college.update", c.name)
    db.commit()
    return college_out(c)


# ---------------------------------------------------------------------------------- helpers on staff and departments
def _teachers(db: Session):
    return select(User).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.role == "teacher").options(contains_eager(User.teacher))


def _hod_map(db: Session) -> dict[int, Department]:
    return {d.hod_user_id: d for d in db.scalars(select(Department)) if d.hod_user_id}


def _mentees(db: Session) -> dict[int, int]:
    return {m: n for m, n in db.execute(select(MentorStudent.mentor_id, func.count()).group_by(MentorStudent.mentor_id))}


def staff_card(u: User, hods: dict[int, Department], mentees: dict[int, int]) -> dict:
    t, hod = u.teacher, hods.get(u.id)
    return {"id": u.id, "staff_id": t.teacher_id, "name": u.name, "email": u.email, "phone": t.phone or "", "department": t.department, "designation": t.designation, "qualification": t.qualification,
            "subjects": [s for s in (t.subjects or "").split(",") if s], "joining_date": t.joining_date, "is_hod": bool(hod), "hod_of": hod.code if hod else None, "mentees": mentees.get(u.id, 0),
            "role": "HOD" if hod else "Teacher", "status": "suspended" if not u.is_active else "pending" if u.must_change_password else "active", "created_at": iso(u.created_at)}


def _audit_dept(code: str) -> str:
    return code or ""


def set_hod(db: Session, dept: Department, user: User, actor: User) -> None:
    """Make a teacher the HOD of a department. A department has one HOD and a person heads one department, so any earlier role is ended first."""
    other = db.scalar(select(Department).where(Department.hod_user_id == user.id, Department.id != dept.id))
    if other:
        other.hod_user_id = None
        org.audit(db, actor, "hod.remove", f"{user.name} (HOD of {other.code})", other.code, reason="became HOD of " + dept.code)
        db.flush()
    old = dept.hod_user_id and db.get(User, dept.hod_user_id)
    if old and old.id != user.id:
        old.is_admin = False
        org.audit(db, actor, "hod.replace", f"{old.name} replaced by {user.name}", dept.code)
        notify(db, [old.id], "profile", f"You are no longer the HOD of {dept.code}", f"{user.name} is the new HOD. Your teacher and mentor pages stay as they were.", "dashboard")
    if dept.hod_user_id != user.id:
        dept.hod_user_id = user.id
        org.audit(db, actor, "hod.appoint", f"{user.name} (HOD of {dept.code})", dept.code)
        notify(db, [user.id], "profile", f"You are now the HOD of {dept.code}", "The Department menu and dashboard are open for you.", "dashboard")
    user.is_admin = True
    if user.teacher.department != dept.code:
        org.move_teacher(db, user, dept.code, actor)
    db.flush()


def clear_hod(db: Session, dept: Department, actor: User, reason: str = "") -> User | None:
    old = dept.hod_user_id and db.get(User, dept.hod_user_id)
    dept.hod_user_id = None
    if old:
        old.is_admin = False
        org.audit(db, actor, "hod.remove", f"{old.name} (HOD of {dept.code})", dept.code, reason=reason)
        notify(db, [old.id], "profile", f"You are no longer the HOD of {dept.code}", reason.capitalize() if reason else "", "dashboard")
    db.flush()
    return old


# ---------------------------------------------------------------------------------- the dashboard
def _staff_counts(db: Session) -> dict[str, dict[str, int]]:
    """Per department: active teachers, those still on a temporary password, suspended, mentors. Counted by the database (10,000 staff in milliseconds)."""
    from sqlalchemy import case
    out: dict[str, dict[str, int]] = {}
    q = (select(TeacherProfile.department, func.sum(case((User.is_active.is_(True), 1), else_=0)), func.sum(case(((User.is_active.is_(True)) & (User.must_change_password.is_(True)), 1), else_=0)),
                func.sum(case((User.is_active.is_(False), 1), else_=0)))
         .join(User, User.id == TeacherProfile.user_id).where(User.role == "teacher").group_by(TeacherProfile.department))
    for dept, active, pending, suspended in db.execute(q):
        out[dept] = {"teachers": int(active or 0), "pending": int(pending or 0), "suspended": int(suspended or 0), "mentors": 0}
    mq = (select(TeacherProfile.department, func.count(func.distinct(MentorStudent.mentor_id))).join(TeacherProfile, TeacherProfile.user_id == MentorStudent.mentor_id)
          .group_by(TeacherProfile.department))
    for dept, n in db.execute(mq):
        out.setdefault(dept, {"teachers": 0, "pending": 0, "suspended": 0, "mentors": 0})["mentors"] = int(n)
    return out


def _dept_stats(db: Session) -> list[dict]:
    counts = _staff_counts(db)
    students = dict(db.execute(select(StudentProfile.branch, func.count()).group_by(StudentProfile.branch)).all())
    out = []
    for d in db.scalars(select(Department).order_by(Department.code)):
        hod = db.get(User, d.hod_user_id) if d.hod_user_id else None
        c = counts.get(d.code, {"teachers": 0, "pending": 0, "suspended": 0, "mentors": 0})
        out.append({"id": d.id, "code": d.code, "name": d.name, "active": d.active, "hod": {"id": hod.id, "name": hod.name, "staff_id": hod.teacher.teacher_id, "email": hod.email} if hod and hod.teacher else None,
                    **c, "students": int(students.get(d.code, 0))})
    return out


@router.get("/overview")
def overview(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    depts = _dept_stats(db)
    known = {d["code"] for d in depts}
    week_ago = now_utc() - timedelta(days=7)
    base = select(func.count()).select_from(TeacherProfile).join(User, User.id == TeacherProfile.user_id).where(User.role == "teacher", User.is_active.is_(True))
    stray = range(db.scalar(base.where(TeacherProfile.department.not_in(known))) or 0) if known else []          # only the numbers are needed: counted by the database
    stale = range(db.scalar(base.where(User.must_change_password.is_(True), User.created_at < week_ago)) or 0)
    alerts = []
    bare = [d["code"] for d in depts if d["active"] and not d["hod"]]
    if bare:
        alerts.append({"kind": "no_hod", "text": f"{len(bare)} department{'s have' if len(bare) > 1 else ' has'} no HOD: {', '.join(bare)}.", "departments": bare})
    if stale:
        alerts.append({"kind": "stale", "text": f"{len(stale)} staff have not signed in with their temporary password for over a week.", "count": len(stale)})
    if stray:
        alerts.append({"kind": "stray", "text": f"{len(stray)} teachers belong to a department that is not on your list.", "count": len(stray)})
    from ..services import policy as _policy, reports as _reports
    alerts += _reports.alerts(db, _policy.get_policy(db))
    from ..models import DeptChangeRequest
    moves = db.scalar(select(func.count()).select_from(DeptChangeRequest).where(DeptChangeRequest.status == "owner")) or 0
    if moves:
        alerts.insert(0, {"kind": "dept_change", "text": f"{moves} department change request{'s need' if moves > 1 else ' needs'} your decision.", "count": moves})
    recent = [{"id": a.id, "actor": a.actor_name, "action": a.action, "target": a.target, "department": a.department, "at": iso(a.created_at)}
              for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(8))]
    notices = [{"id": n.id, "title": n.title, "created_at": iso(n.created_at), "sent": sent, "read": read, "acked": acked, "requires_ack": n.requires_ack}
               for n, sent, read, acked in _notice_rows(db, 3)]
    return {"college": college_out(college_of(db)), "owner": {"name": owner.name, "email": owner.email},
            "totals": {"departments": sum(1 for d in depts if d["active"]), "hods": sum(1 for d in depts if d["hod"]), "teachers": db.scalar(base) or 0,
                       "pending": db.scalar(base.where(User.must_change_password.is_(True))) or 0,
                       "mentors": db.scalar(select(func.count(func.distinct(MentorStudent.mentor_id)))) or 0, "students": db.scalar(select(func.count()).select_from(StudentProfile)) or 0},
            "departments": depts, "alerts": alerts, "recent": recent, "notices": notices}


# ---------------------------------------------------------------------------------- departments
class DeptIn(BaseModel):
    code: str = Field(min_length=2, max_length=16, pattern=r"^[A-Za-z0-9]+$")
    name: str = Field(min_length=3, max_length=120)


class DeptEdit(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    active: bool | None = None


@router.get("/departments")
def departments(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    return {"items": _dept_stats(db)}


@router.post("/departments", status_code=201)
def add_department(body: DeptIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    code = body.code.upper()
    if db.scalar(select(Department.id).where(Department.code == code)):
        raise HTTPException(409, f"A department with the code {code} already exists.")
    d = Department(code=code, name=body.name.strip())
    db.add(d)
    org.audit(db, owner, "department.add", f"{code}: {d.name}", code)
    db.commit()
    return {"id": d.id}


@router.post("/departments/defaults")
def add_default_departments(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Add the usual college departments that are not on the list yet."""
    have = set(db.scalars(select(Department.code)))
    new = [(c, n) for c, n in org.DEFAULT_DEPARTMENTS if c not in have]
    db.add_all(Department(code=c, name=n) for c, n in new)
    if new:
        org.audit(db, owner, "department.add", f"{len(new)} starter departments")
    db.commit()
    return {"added": len(new)}


@router.put("/departments/{did}")
def edit_department(did: int, body: DeptEdit, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    d = db.get(Department, did)
    if not d:
        raise HTTPException(404, "Department not found")
    if body.name is not None and body.name.strip() != d.name:
        org.audit(db, owner, "department.rename", f"{d.name} to {body.name.strip()}", d.code)
        d.name = body.name.strip()
    if body.active is not None and body.active != d.active:
        d.active = body.active
        org.audit(db, owner, "department.activate" if body.active else "department.deactivate", d.code, d.code)
    db.commit()
    return {"ok": True}


@router.delete("/departments/{did}", status_code=204)
def delete_department(did: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    d = db.get(Department, did)
    if not d:
        raise HTTPException(404, "Department not found")
    staff = db.scalar(select(func.count()).select_from(TeacherProfile).where(TeacherProfile.department == d.code)) or 0
    students = db.scalar(select(func.count()).select_from(StudentProfile).where(StudentProfile.branch == d.code)) or 0
    if staff or students:
        raise HTTPException(409, f"{d.code} still has {staff} staff and {students} students. Move them to another department, or deactivate this department instead.")
    org.audit(db, owner, "department.delete", f"{d.code}: {d.name}", d.code)
    db.delete(d)
    db.commit()


class HodIn(BaseModel):
    user_id: int | None = None
    move: bool = False                                   # also move the teacher into this department when they are in another


@router.post("/departments/{did}/hod")
def appoint_hod(did: int, body: HodIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Appoint a teacher as HOD, replace the HOD, or (with no teacher) remove the HOD designation."""
    d = db.get(Department, did)
    if not d:
        raise HTTPException(404, "Department not found")
    if body.user_id is None:
        if not d.hod_user_id:
            raise HTTPException(409, f"{d.code} has no HOD.")
        old = clear_hod(db, d, owner, "removed by the owner")
        db.commit()
        return {"removed": old.name if old else None}
    u = db.get(User, body.user_id)
    if not u or u.role != "teacher" or not u.is_active:
        raise HTTPException(404, "That teacher was not found or is suspended.")
    if u.teacher.department != d.code and not body.move:
        raise HTTPException(409, f"{u.name} belongs to {u.teacher.department}. A HOD heads their own department: confirm to move them to {d.code}.")
    set_hod(db, d, u, owner)
    db.commit()
    return {"hod": u.name}


# ---------------------------------------------------------------------------------- staff
def _filtered(db: Session, q: str, department: str, role: str, status: str):
    stmt = _teachers(db)
    if q.strip():
        like = f"%{q.strip().lower().replace('%', '').replace('_', '')}%"
        stmt = stmt.where(or_(func.lower(User.name).like(like), func.lower(User.email).like(like), func.lower(TeacherProfile.teacher_id).like(like), func.lower(TeacherProfile.subjects).like(like),
                              func.lower(TeacherProfile.designation).like(like)))
    if department.strip():
        stmt = stmt.where(TeacherProfile.department == department.strip().upper())
    if status == "suspended":
        stmt = stmt.where(User.is_active.is_(False))
    elif status == "pending":
        stmt = stmt.where(User.is_active.is_(True), User.must_change_password.is_(True))
    elif status == "active":
        stmt = stmt.where(User.is_active.is_(True), User.must_change_password.is_(False))
    rows = db.scalars(stmt).unique().all()
    hods, men = _hod_map(db), _mentees(db)
    if role == "hod":
        rows = [u for u in rows if u.id in hods]
    elif role == "teacher":
        rows = [u for u in rows if u.id not in hods]
    elif role == "mentor":
        rows = [u for u in rows if men.get(u.id)]
    return rows, hods, men


def _sorted(rows: list[User], sort: str) -> list[User]:
    key = {"name": lambda u: u.name.lower(), "id": lambda u: (u.teacher.department, u.teacher.teacher_id), "new": lambda u: -u.id}.get(sort, lambda u: (u.teacher.department, u.name.lower()))
    return sorted(rows, key=key)


@router.get("/staff")
def staff(q: str = Query("", max_length=80), department: str = Query("", max_length=16), role: str = Query("", pattern="^(|hod|teacher|mentor)$"), status: str = Query("", pattern="^(|active|pending|suspended)$"),
          sort: str = Query("dept", pattern="^(dept|name|id|new)$"), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    rows, hods, men = _filtered(db, q, department, role, status)
    rows = _sorted(rows, sort)
    return {"total": len(rows), "items": [staff_card(u, hods, men) for u in rows[offset:offset + limit]]}


class StaffEdit(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=20)
    department: str | None = Field(default=None, max_length=16)
    designation: str | None = Field(default=None, max_length=80)
    qualification: str | None = Field(default=None, max_length=200)
    subjects: str | None = Field(default=None, max_length=500)
    joining_date: str | None = Field(default=None, pattern=r"^(\d{4}-\d{2}-\d{2})?$")


def _staff(db: Session, uid: int) -> User:
    u = db.get(User, uid)
    if not u or u.role != "teacher":
        raise HTTPException(404, "Staff member not found")
    return u


@router.put("/staff/{uid}")
def edit_staff(uid: int, body: StaffEdit, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    u, t, changed = _staff(db, uid), None, {}
    t = u.teacher
    data = body.model_dump(exclude_unset=True)
    if "email" in data:
        email = (data["email"] or "").strip().lower()
        if not org.EMAIL_RE.match(email):
            raise HTTPException(422, "That email is not valid.")
        if email != u.email and db.scalar(select(User.id).where(User.email == email)):
            raise HTTPException(409, "Another account already uses that email.")
        if email != u.email:
            changed["email"] = [u.email, email]
            u.email = email
    if "name" in data and data["name"].strip() != u.name:
        changed["name"] = [u.name, data["name"].strip()]
        u.name = data["name"].strip()
    hod_note = None
    if "department" in data and data["department"].strip().upper() != t.department:
        dept = db.scalar(select(Department).where(Department.code == data["department"].strip().upper()))
        if not dept:
            raise HTTPException(422, "Choose a department from the list.")
        was = db.scalar(select(Department).where(Department.hod_user_id == u.id))
        if was:
            clear_hod(db, was, owner, "moved to " + dept.code)
            hod_note = f"{u.name} is no longer HOD of {was.code}."
        changed["department"] = [t.department, dept.code]
        old_id = t.teacher_id
        new_id = org.move_teacher(db, u, dept.code, owner)
        if new_id:
            changed["staff_id"] = [old_id, new_id]
            hod_note = ((hod_note + " ") if hod_note else "") + f"Their staff ID is now {new_id} (the old one still works for signing in)."
    for f in ("phone", "designation", "qualification", "joining_date"):
        if f in data and (data[f] or "") != (getattr(t, f) or ""):
            changed[f] = [getattr(t, f), data[f]]
            setattr(t, f, data[f] or ("" if f != "phone" else None))
    if "subjects" in data:
        new = ",".join(s.strip() for s in re.split(r"[,;\n]", data["subjects"] or "") if s.strip())
        if new != t.subjects:
            changed["subjects"] = [t.subjects, new]
            t.subjects = new
    if changed:
        org.audit(db, owner, "staff.update", f"{u.name} ({t.teacher_id})", t.department, changes=changed)
    db.commit()
    return {"ok": True, "hod_note": hod_note, "changed": list(changed)}


class ReasonIn(BaseModel):
    reason: str = Field(default="", max_length=300)


@router.post("/staff/{uid}/suspend")
def suspend(uid: int, body: ReasonIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    u = _staff(db, uid)
    u.is_active = False
    u.token_version += 1                                                        # signed out everywhere
    hod = db.scalar(select(Department).where(Department.hod_user_id == u.id))
    if hod:
        clear_hod(db, hod, owner, "suspended")
    org.audit(db, owner, "staff.suspend", f"{u.name} ({u.teacher.teacher_id})", u.teacher.department, reason=body.reason)
    db.commit()
    return {"ok": True, "hod_removed": hod.code if hod else None}


@router.post("/staff/{uid}/reactivate")
def reactivate(uid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    u = _staff(db, uid)
    u.is_active = True
    org.audit(db, owner, "staff.reactivate", f"{u.name} ({u.teacher.teacher_id})", u.teacher.department)
    db.commit()
    return {"ok": True}


@router.post("/staff/{uid}/reset-password")
def reset_password(uid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """A new temporary password for someone who forgot theirs and cannot receive a code. They must change it at once."""
    u = _staff(db, uid)
    pw = org.temp_password()
    u.password_hash, u.must_change_password = hash_password(pw), True
    u.token_version += 1
    org.keep_temp_password(db, u, pw)
    org.audit(db, owner, "staff.reset_password", f"{u.name} ({u.teacher.teacher_id})", u.teacher.department)
    db.commit()
    return {"staff_id": u.teacher.teacher_id, "temp_password": pw}


@router.delete("/staff/{uid}", status_code=204)
def delete_staff(uid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Remove an account that was never used (still on its temporary password). Anyone who has signed in is suspended instead, so their work is kept."""
    u = _staff(db, uid)
    if not u.must_change_password:
        raise HTTPException(409, "This person has already signed in and may have work in the system. Suspend them instead.")
    if db.scalar(select(Department.id).where(Department.hod_user_id == u.id)):
        raise HTTPException(409, "Remove them as HOD first.")
    org.audit(db, owner, "staff.delete", f"{u.name} ({u.teacher.teacher_id})", u.teacher.department)
    db.delete(u)
    db.commit()


# ---------------------------------------------------------------------------------- the staff list upload
def _row_problems(r: dict, seen: dict) -> list[str]:
    p = []
    if not r["name"]:
        p.append("The name is missing.")
    if not r["email"]:
        p.append("The email is missing.")
    elif not org.EMAIL_RE.match(r["email"]):
        p.append("The email is not valid.")
    elif r["email"] in seen:
        p.append(f"This email is listed twice in the file (also row {seen[r['email']]}).")
    if not r["department_text"]:
        p.append("The department is missing.")
    return p


def build_preview(db: Session, kind: str, raw: list[dict]) -> list[dict]:
    rows, seen = [], {}
    by_email = {e: uid for uid, e in db.execute(select(User.id, User.email))}                      # read once: a list of 10,000 staff is checked in seconds
    by_code = {tid: uid for uid, tid in db.execute(select(TeacherProfile.user_id, TeacherProfile.teacher_id))}
    depts: dict[str, Department | None] = {}
    for x in raw:
        email = x.get("email", "").strip().lower()
        role_cell = (x.get("role") or "").lower()
        role = "hod" if kind == "hods" else ("both" if "hod" in role_cell or "head" in role_cell else "teacher")
        r = {"n": x["n"], "name": x.get("name", "").strip(), "email": email, "phone": re.sub(r"[^0-9+ ]", "", x.get("phone", "")).strip(), "department_text": x.get("department", "").strip(),
             "designation": x.get("designation", ""), "qualification": x.get("qualification", ""), "subjects": ", ".join(s.strip() for s in re.split(r"[,;/]", x.get("subjects", "")) if s.strip()),
             "joining_date": x.get("joining_date", ""), "employee_code": re.sub(r"[^A-Za-z0-9._-]", "", x.get("employee_code", "")).upper(), "role": role}
        r["problems"] = _row_problems(r, seen)
        if email and email not in seen:
            seen[email] = r["n"]
        dkey = r["department_text"].lower()
        if dkey not in depts:
            depts[dkey] = org.match_department(db, r["department_text"])
        dept = depts[dkey]
        r["dept_code"] = dept.code if dept else None
        r["new_department"] = None if dept or not r["department_text"] else {"code": org.abbreviation(r["department_text"]), "name": r["department_text"]}
        uid = (by_email.get(email) if email else None) or (by_code.get(r["employee_code"]) if r["employee_code"] else None)
        existing = db.get(User, uid) if uid else None                                    # only the people already in the system are read in full
        r["action"], r["user_id"], r["staff_id"], r["changes"] = "create", None, None, {}
        if existing:
            if existing.role != "teacher":
                r["problems"].append(f"This email already belongs to a {existing.role} account.")
            else:
                t = existing.teacher
                r.update(action="update", user_id=existing.id, staff_id=t.teacher_id)
                for f, cur in (("name", existing.name), ("phone", t.phone or ""), ("department", t.department), ("designation", t.designation), ("qualification", t.qualification), ("subjects", t.subjects.replace(",", ", ")),
                               ("joining_date", t.joining_date)):
                    new = r["dept_code"] or r["department_text"] if f == "department" else r[f if f != "department" else "department_text"]
                    if new and new != cur:
                        r["changes"][f] = [cur, new]
        rows.append(r)
    return rows


def _summary(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r["problems"]]
    return {"rows": len(rows), "create": sum(1 for r in ok if r["action"] == "create"), "update": sum(1 for r in ok if r["action"] == "update"), "hods": sum(1 for r in ok if r["role"] in ("hod", "both")),
            "problems": sum(1 for r in rows if r["problems"]), "new_departments": sorted({r["new_department"]["code"] for r in ok if r["new_department"]})}


def _import_out(b: StaffImport) -> dict:
    return {"id": b.id, "kind": b.kind, "filename": b.filename, "status": b.status, "created_at": iso(b.created_at), "applied_at": iso(b.applied_at), "summary": json.loads(b.summary_json or "{}")}


@router.post("/staff-import", status_code=201)
async def upload_staff_list(file: UploadFile = File(...), kind: str = Form("teachers"), owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Read an Excel, CSV or PDF list of teachers (or of HODs) and show what would happen. Nothing is saved to accounts until it is confirmed."""
    if kind not in ("teachers", "hods", "students"):
        raise HTTPException(422, "The list must be of teachers, of HODs or of students.")
    name = (file.filename or "list")[:200]
    data = await file.read(25 * 1024 * 1024 + 1)                                       # a list of 50,000 students is about 4 MB as CSV
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "The file is too large (25 MB is the most). Save it as CSV, which is much smaller, or split it into a few files.")
    stored = None
    try:
        raw, columns, warnings = (student_list.read_student_list if kind == "students" else org.read_staff_list)(name, data)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "That file could not be read. Check that it is not damaged or password protected.")
    if not raw:
        raise HTTPException(422, "The file has column titles but no rows below them.")
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    import uuid
    stored = f"{uuid.uuid4().hex}{name[name.rfind('.'):].lower()}"
    (config.UPLOAD_DIR / stored).write_bytes(data)
    rows = student_list.build_preview(db, raw) if kind == "students" else build_preview(db, kind, raw)
    summ = student_list.summary(rows) if kind == "students" else _summary(rows)
    b = StaffImport(owner_id=owner.id, kind=kind, filename=name, stored_name=stored, rows_json=json.dumps(rows, ensure_ascii=False), summary_json=json.dumps(summ), created_at=now_utc())
    db.add(b)
    db.commit()
    return {**_import_out(b), "columns": columns, "warnings": warnings, "rows": rows, "departments": [{"code": d.code, "name": d.name} for d in db.scalars(select(Department).order_by(Department.code))], "id_orders": org.ID_ORDERS}


@router.get("/staff-import")
def import_history(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    return {"items": [_import_out(b) for b in db.scalars(select(StaffImport).order_by(StaffImport.id.desc()).limit(30))]}


@router.get("/staff-import/{bid}")
def import_detail(bid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    b = db.get(StaffImport, bid)
    if not b:
        raise HTTPException(404, "Upload not found")
    return {**_import_out(b), "rows": json.loads(b.rows_json), "departments": [{"code": d.code, "name": d.name} for d in db.scalars(select(Department).order_by(Department.code))], "id_orders": org.ID_ORDERS}


@router.get("/staff-import/{bid}/file")
def import_file(bid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    b = db.get(StaffImport, bid)
    if not b or not b.stored_name or not (config.UPLOAD_DIR / b.stored_name).is_file():
        raise HTTPException(404, "The original file is not available")
    return FileResponse(config.UPLOAD_DIR / b.stored_name, filename=b.filename)


@router.get("/staff-import/{bid}/logins")
def import_logins(bid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """The accounts an applied list created, with each one's temporary password while the person has not chosen their own yet (shown again on request;
    the viewing is written to the audit log)."""
    b = db.get(StaffImport, bid)
    if not b or b.status != "applied":
        raise HTTPException(404, "This upload has not been applied, so it made no accounts.")
    from ..models import StaffCredential
    made = [r for r in json.loads(b.rows_json) if r.get("action") == "create" and r.get("user_id")]
    ids = [r["user_id"] for r in made]
    users, studs, staff, secrets_ = {}, {}, {}, {}
    for i in range(0, len(ids), 900):                                                 # read in blocks (a list of 50,000 is a few queries, not 200,000)
        part = ids[i:i + 900]
        users.update({u.id: u for u in db.scalars(select(User).where(User.id.in_(part)))})
        studs.update({p.user_id: p for p in db.scalars(select(StudentProfile).where(StudentProfile.user_id.in_(part)))})
        staff.update({p.user_id: p for p in db.scalars(select(TeacherProfile).where(TeacherProfile.user_id.in_(part)))})
        secrets_.update(dict(db.execute(select(StaffCredential.user_id, StaffCredential.secret).where(StaffCredential.user_id.in_(part))).all()))
    fernet = org._fernet()
    out = []
    for r in made:
        u = users.get(r["user_id"])
        if not u:
            out.append({"name": r.get("name", ""), "login": "", "where": "", "temp_password": None, "state": "removed"})
            continue
        pw = None
        if u.must_change_password and u.id in secrets_:
            try:
                pw = fernet.decrypt(secrets_[u.id].encode()).decode()
            except Exception:
                pw = None
        s, t = studs.get(u.id), staff.get(u.id)
        if s:
            login, where = s.urn or u.email, f"{s.branch} · Y{s.year} · {s.section}" + (f" · {s.subsection}" if s.subsection else "")
        else:
            login, where = (t.teacher_id if t else u.email), (t.department if t else "")
        out.append({"name": u.name, "login": login, "email": "" if u.email.endswith("@" + student_list.NO_EMAIL_DOMAIN) else u.email, "where": where,
                    "temp_password": pw, "state": "waiting" if pw else ("set" if not u.must_change_password else "unknown"), "active": u.is_active})
    org.audit(db, owner, "logins.view", f"{b.filename} ({len(out)} accounts)", "")
    db.commit()
    return {"id": b.id, "kind": b.kind, "filename": b.filename, "applied_at": iso(b.applied_at), "items": out,
            "waiting": sum(1 for x in out if x["state"] == "waiting")}


@router.post("/staff-import/{bid}/discard", status_code=204)
def discard_import(bid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    b = db.get(StaffImport, bid)
    if not b or b.status != "preview":
        raise HTTPException(404, "Upload not found")
    b.status = "discarded"
    db.commit()


class ApplyIn(BaseModel):
    order: str = Field(default="dept_name", pattern="^(dept_name|name|file|hod_first)$")
    id_source: str = Field(default="generate", pattern="^(generate|file)$")           # make every ID, or use the Employee ID column where the file has one
    create_departments: bool = True
    exclude: list[int] = []                                                          # row numbers the owner unticked


def _order_key(order: str):
    return {"dept_name": lambda r: (r["code"], r["name"].lower()), "name": lambda r: (r["name"].lower(), r["code"]), "file": lambda r: r["n"],
            "hod_first": lambda r: (r["role"] == "teacher", r["code"], r["name"].lower())}[order]


IMPORT_JOBS: dict[int, dict] = {}            # an upload being applied in the background: {done, total, result, error} (one server process, so memory is enough)
SYNC_LIMIT = 1000                            # up to this many rows the answer comes straight back; a bigger list runs in the background with a progress bar


def _apply_rows(db: Session, b: StaffImport, rows: list[dict], body: ApplyIn, owner: User, progress=None) -> dict:
    """Create / update the accounts of one upload and mark it applied. Commits (in batches for a big list). Returns what the owner is shown."""
    if b.kind == "students":                                                          # a student list: accounts with a temporary password, signed in with the URN
        res = student_list.apply(db, rows, owner, progress)
        b.status, b.applied_at, b.rows_json = "applied", now_utc(), json.dumps(rows, ensure_ascii=False)
        b.summary_json = json.dumps({**json.loads(b.summary_json), "applied": {"created": len(res["created"]), "updated": res["updated"], "hods": 0, "departments": [], "skipped": len(res["skipped"])}})
        db.commit()
        return {"created": res["created"], "updated": res["updated"], "hods": 0, "departments_created": [], "skipped": len(res["skipped"]), "skipped_rows": res["skipped"]}
    from ..models import StaffCredential
    from ..security import hash_temp_passwords
    made_depts, skipped = [], 0
    by_text: dict[str, Department] = {}
    known = {d.code: d for d in db.scalars(select(Department))}                     # read once, not once per row
    for r in rows:                                                                    # departments the file names that are not on the list yet
        d = known.get(r["dept_code"]) if r["dept_code"] else None
        if not d and r["new_department"]:
            key = r["department_text"].lower()
            d = by_text.get(key)
            if not d and body.create_departments:
                code, n = r["new_department"]["code"], 1
                while code in known:
                    n += 1
                    code = f"{r['new_department']['code']}{n}"
                d = Department(code=code, name=r["new_department"]["name"])
                db.add(d)
                db.flush()
                known[d.code] = d
                made_depts.append(d.code)
                org.audit(db, owner, "department.add", f"{d.code}: {d.name}", d.code, source="staff list")
            if d:
                by_text[key] = d
        r["code"] = d.code if d else None
    usable = [r for r in rows if r["code"]]
    skipped = len(rows) - len(usable)
    numbers = org.next_staff_numbers(db)
    taken = set(db.scalars(select(TeacherProfile.teacher_id)))
    created, updated, hods = [], 0, 0
    new = sorted((x for x in usable if x["action"] == "create"), key=_order_key(body.order))
    total, done = len(usable), 0
    pws = [org.temp_password() for _ in new]
    hashes = hash_temp_passwords(pws)                                                 # all at once, on several threads: 10,000 staff in seconds
    fernet, now = org._fernet(), now_utc()
    for i, (r, pw, h) in enumerate(zip(new, pws, hashes), 1):
        sid = None
        if body.id_source == "file" and r["employee_code"] and r["employee_code"] not in taken:
            sid = r["employee_code"]
        if not sid:
            numbers[r["code"]] = numbers.get(r["code"], 0) + 1
            sid = f"{r['code']}-{numbers[r['code']]:03d}"
            while sid in taken:
                numbers[r["code"]] += 1
                sid = f"{r['code']}-{numbers[r['code']]:03d}"
        taken.add(sid)
        u = User(email=r["email"], password_hash=h, role="teacher", name=r["name"], must_change_password=True, created_at=now)
        u.teacher = TeacherProfile(teacher_id=sid, department=r["code"], subjects=r["subjects"].replace(", ", ","), phone=r["phone"] or None, public_contact=r["email"], designation=r["designation"],
                                   qualification=r["qualification"], joining_date=r["joining_date"] if re.match(r"^\d{4}-\d{2}-\d{2}$", r["joining_date"] or "") else "")
        db.add(u)
        db.flush()
        db.add(StaffCredential(user_id=u.id, secret=fernet.encrypt(pw.encode()).decode(), created_at=now))
        r["user_id"], r["staff_id"] = u.id, sid
        created.append({"staff_id": sid, "name": u.name, "email": u.email, "department": r["code"], "role": HOD_LABEL[r["role"]], "temp_password": pw})
        if i % student_list.BATCH == 0:
            db.commit()
            done = i
            if progress:
                progress(done, total)
    db.commit()
    done = len(new)
    for r in usable:
        if r["action"] != "update":
            continue
        u = db.get(User, r["user_id"])
        t = u.teacher
        u.name = r["name"] or u.name
        if r["code"] != t.department:
            was = db.scalar(select(Department).where(Department.hod_user_id == u.id))
            if was and was.code != r["code"]:
                clear_hod(db, was, owner, "moved by a staff list")
            org.move_teacher(db, u, r["code"], owner)
        for f in ("designation", "qualification"):
            if r[f]:
                setattr(t, f, r[f])
        if r["phone"]:
            t.phone = r["phone"]
        if r["subjects"]:
            t.subjects = r["subjects"].replace(", ", ",")
        if re.match(r"^\d{4}-\d{2}-\d{2}$", r["joining_date"] or ""):
            t.joining_date = r["joining_date"]
        updated += 1
        done += 1
        if updated % student_list.BATCH == 0:
            db.commit()
            if progress:
                progress(done, total)
    for r in usable:                                                                  # HODs: after everyone exists, so a person on both lists is one account
        if r["role"] in ("hod", "both") and r.get("user_id"):
            set_hod(db, known.get(r["code"]) or db.scalar(select(Department).where(Department.code == r["code"])), db.get(User, r["user_id"]), owner)
            hods += 1
    b.status, b.applied_at, b.rows_json = "applied", now_utc(), json.dumps(rows, ensure_ascii=False)
    b.summary_json = json.dumps({**json.loads(b.summary_json), "applied": {"created": len(created), "updated": updated, "hods": hods, "departments": made_depts, "skipped": skipped, "order": body.order}})
    org.audit(db, owner, "staff.import", f"{b.filename} ({'HOD list' if b.kind == 'hods' else 'teacher list'})", created=len(created), updated=updated, hods=hods, departments=made_depts, order=body.order)
    db.commit()
    if progress:
        progress(total, total)
    return {"created": created, "updated": updated, "hods": hods, "departments_created": made_depts, "skipped": skipped}


def _run_in_background(bid: int, rows: list[dict], body: ApplyIn, owner_id: int) -> None:
    from ..database import SessionLocal
    job = IMPORT_JOBS[bid]
    with SessionLocal() as db:
        try:
            b, owner = db.get(StaffImport, bid), db.get(User, owner_id)
            job["result"] = _apply_rows(db, b, rows, body, owner, lambda d, t: job.update(done=d, total=t))
            job["done"] = job["total"]
        except Exception as e:                                                        # nothing is half-hidden: the owner is told; re-uploading the same list continues safely
            db.rollback()
            b = db.get(StaffImport, bid)
            if b and b.status == "applying":
                b.status = "preview"
                db.commit()
            job["error"] = f"The upload stopped: {e.__class__.__name__}. Accounts saved so far are kept; upload the same list again to finish (nobody is made twice)."


@router.post("/staff-import/{bid}/apply")
def apply_import(bid: int, body: ApplyIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Create the accounts, give each new person a staff ID (staff) or sign-in by URN (students) and a temporary password, update the people already in the system,
    and appoint the HODs. A list of more than 1,000 rows is applied in the background: the answer says so, and /progress tells how far it is."""
    import threading
    b = db.get(StaffImport, bid)
    if not b or b.status != "preview":
        raise HTTPException(404, "This upload was already applied or discarded." if not b or b.status != "applying" else "This upload is already being applied.")
    rows = [r for r in json.loads(b.rows_json) if r["n"] not in set(body.exclude) and not r["problems"]]
    if not rows:
        raise HTTPException(422, "There are no rows to apply. Fix the problems in the file or untick fewer rows.")
    if len(rows) <= SYNC_LIMIT:
        return _apply_rows(db, b, rows, body, owner)
    b.status = "applying"
    db.commit()
    IMPORT_JOBS[bid] = {"done": 0, "total": len(rows), "result": None, "error": None}
    threading.Thread(target=_run_in_background, args=(bid, rows, body, owner.id), daemon=True, name=f"import-{bid}").start()
    return {"job": bid, "total": len(rows), "background": True}


@router.get("/staff-import/{bid}/progress")
def import_progress(bid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """How far a big upload is: done / total, and when it is finished, what it made (the same as a small upload's answer)."""
    job = IMPORT_JOBS.get(bid)
    if job:
        return {"done": job["done"], "total": job["total"], "finished": job["result"] is not None or job["error"] is not None, "error": job["error"], "result": job["result"]}
    b = db.get(StaffImport, bid)
    if not b:
        raise HTTPException(404, "Upload not found")
    if b.status == "applying":                                                        # the server restarted in the middle
        return {"done": 0, "total": 0, "finished": True, "result": None,
                "error": "The server restarted while this list was being applied. Accounts saved before that are kept; upload the same list again to finish (nobody is made twice)."}
    return {"done": 1, "total": 1, "finished": True, "error": None, "result": None, "status": b.status}


# ---------------------------------------------------------------------------------- the Excel of all staff
def staff_workbook(db: Session, rows: list[User], hods: dict, men: dict, college: College | None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Staff"
    head = ["#", "Staff ID (username)", "Name", "Role", "Department", "Designation", "Qualification", "Subjects", "Email", "Phone", "Date of joining", "Mentees", "Status", "Password"]
    formexport._header(ws, 1, head)
    body = []
    cards = [staff_card(u, hods, men) for u in rows]
    pending = [u.id for u, c in zip(rows, cards) if c["status"] == "pending"]
    secrets_ = {}
    for i in range(0, len(pending), 900):  # one read per block, not one per person
        secrets_.update(db.execute(select(StaffCredential.user_id, StaffCredential.secret).where(StaffCredential.user_id.in_(pending[i:i + 900]))).all())
    fernet = org._fernet()
    for n, (u, c) in enumerate(zip(rows, cards), 1):
        pw = None
        if u.id in secrets_:
            try:
                pw = fernet.decrypt(secrets_[u.id].encode()).decode()
            except Exception:
                pass
        body.append([n, c["staff_id"], c["name"], c["role"], c["department"], c["designation"], c["qualification"], ", ".join(c["subjects"]), c["email"], c["phone"], c["joining_date"], c["mentees"],
                     {"active": "Active", "pending": "Has not signed in yet", "suspended": "Suspended"}[c["status"]], pw or ("Set by the person" if c["status"] != "pending" else "Reset needed")])
    formexport._body(ws, 2, body)
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{formexport.get_column_letter(len(head))}{max(2, len(body) + 1)}"
    formexport._widths(ws)
    ws2 = wb.create_sheet("Departments")
    formexport._header(ws2, 1, ["Code", "Department", "HOD", "HOD staff ID", "Teachers", "Mentors", "Students"])
    formexport._body(ws2, 2, [[d["code"], d["name"], d["hod"]["name"] if d["hod"] else "No HOD", d["hod"]["staff_id"] if d["hod"] else "", d["teachers"], d["mentors"], d["students"]] for d in _dept_stats(db)])
    formexport._widths(ws2)
    ws3 = wb.create_sheet("College")
    for i, (k, v) in enumerate(([("College", college.name), ("Code", college.code), ("Affiliation", college.affiliation), ("Address", ", ".join(x for x in (college.address, college.city, college.state, college.pincode) if x)),
                                 ("Official email", college.official_email), ("Phone", college.phone), ("Website", college.website), ("Principal", college.principal)] if college else []), 1):
        ws3.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws3.cell(row=i, column=2, value=v).alignment = Alignment(wrap_text=True)
    ws3.column_dimensions["A"].width, ws3.column_dimensions["B"].width = 18, 70
    formexport.harden(wb)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.get("/staff/export.xlsx")
def export_staff(q: str = Query("", max_length=80), department: str = Query("", max_length=16), role: str = Query("", pattern="^(|hod|teacher|mentor)$"), status: str = Query("", pattern="^(|active|pending|suspended)$"),
                 order: str = Query("dept_name", pattern="^(dept_name|name|file|hod_first)$"), owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Every detail of the staff with their username and, for those who have not yet signed in, the temporary password. The staff IDs are fixed once made: the order only decides the rows."""
    rows, hods, men = _filtered(db, q, department, role, status)
    if order == "name":
        rows.sort(key=lambda u: u.name.lower())
    elif order == "hod_first":
        rows.sort(key=lambda u: (u.id not in hods, u.teacher.department, u.name.lower()))
    elif order == "file":
        rows.sort(key=lambda u: u.id)
    else:
        rows.sort(key=lambda u: (u.teacher.department, u.name.lower()))
    org.audit(db, owner, "staff.export", f"{len(rows)} staff", department.upper())
    db.commit()
    data = staff_workbook(db, rows, hods, men, college_of(db))
    from urllib.parse import quote
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename=\"staff.xlsx\"; filename*=UTF-8''{quote('Staff details.xlsx')}"})


# ---------------------------------------------------------------------------------- the audit log
def _audit_stmt(q: str, action: str, department: str, actor: str, date_from: str | None, date_to: str | None):
    stmt = select(AuditLog)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(AuditLog.target).like(like), func.lower(AuditLog.actor_name).like(like), func.lower(AuditLog.action).like(like), func.lower(AuditLog.detail).like(like)))
    if action:
        stmt = stmt.where(AuditLog.action.like(action + "%"))
    if department.strip():
        stmt = stmt.where(AuditLog.department == department.strip().upper())
    if actor.strip():
        stmt = stmt.where(func.lower(AuditLog.actor_name).like(f"%{actor.strip().lower()}%"))
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        stmt = stmt.where(AuditLog.created_at < datetime.fromisoformat(date_to) + timedelta(days=1))
    return stmt


@router.get("/audit")
def audit_log(q: str = Query("", max_length=80), action: str = Query("", max_length=40), department: str = Query("", max_length=16), actor: str = Query("", max_length=80),
              date_from: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), date_to: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
              owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    stmt = _audit_stmt(q, action, department, actor, date_from, date_to)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    actions = sorted(set(db.scalars(select(AuditLog.action))))
    return {"total": total, "actions": actions, "items": [{"id": a.id, "actor": a.actor_name, "role": a.actor_role, "action": a.action, "target": a.target, "department": a.department,
                                                            "detail": json.loads(a.detail) if a.detail else {}, "at": iso(a.created_at)} for a in rows]}


# ---------------------------------------------------------------------------------- notices to staff
def _recipients(db: Session, aud: dict) -> list[User]:
    scope = aud.get("scope", "all")
    depts = [d.upper() for d in aud.get("departments", []) if d]
    users = [u for u in db.scalars(_teachers(db)).unique() if u.is_active]
    hods = set(_hod_map(db))
    if depts:
        users = [u for u in users if u.teacher.department in depts]
    if scope == "hods":
        users = [u for u in users if u.id in hods]
    elif scope == "teachers":
        users = [u for u in users if u.id not in hods]
    return users


def _notice_rows(db: Session, limit: int = 50, offset: int = 0):
    out = []
    for n in db.scalars(select(StaffNotice).join(User, User.id == StaffNotice.sender_id).where(User.role == "owner").order_by(StaffNotice.id.desc()).limit(limit).offset(offset)):   # a HOD's notices to their department are theirs
        sent = db.scalar(select(func.count()).select_from(StaffNoticeRecipient).where(StaffNoticeRecipient.notice_id == n.id)) or 0
        read = db.scalar(select(func.count()).select_from(StaffNoticeRecipient).where(StaffNoticeRecipient.notice_id == n.id, StaffNoticeRecipient.read_at.is_not(None))) or 0
        acked = db.scalar(select(func.count()).select_from(StaffNoticeRecipient).where(StaffNoticeRecipient.notice_id == n.id, StaffNoticeRecipient.acked_at.is_not(None))) or 0
        out.append((n, sent, read, acked))
    return out


def audience_text(aud: dict) -> str:
    who = {"all": "All HODs and teachers", "hods": "All HODs", "teachers": "Teachers (not HODs)"}.get(aud.get("scope", "all"), "All staff")
    return who + (f" in {', '.join(aud['departments'])}" if aud.get("departments") else "")


def notice_out(n: StaffNotice, files: list[StaffNoticeFile]) -> dict:
    aud = json.loads(n.audience_json or "{}")
    return {"id": n.id, "title": n.title, "body": n.body, "links": json.loads(n.links_json or "[]"), "priority": n.priority, "requires_ack": n.requires_ack, "expires_at": iso(n.expires_at), "created_at": iso(n.created_at),
            "audience": audience_text(aud), "files": [{"id": f.id, "name": f.original_name, "size": f.size} for f in files]}


@router.post("/notices", status_code=201)
async def send_notice(title: str = Form(..., min_length=1, max_length=200, pattern=HAS_TEXT), body: str = Form("", max_length=20000), links: str = Form("[]"), priority: str = Form("normal", pattern="^(normal|important|urgent)$"),
                      requires_ack: bool = Form(False), expires_at: str | None = Form(None), audience: str = Form('{"scope": "all"}'), files: list[UploadFile] = File(default=[]),
                      owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """A notice to the HODs and teachers: text, links and files, to everyone, to the HODs only, or to one or more departments."""
    try:
        aud, link_list = json.loads(audience), json.loads(links)
        assert isinstance(aud, dict) and isinstance(link_list, list)
    except (ValueError, AssertionError):
        raise HTTPException(422, "The audience or the links are not valid.")
    clean = []
    for l in link_list[:10]:
        url = str(l.get("url", "")).strip()
        if not re.match(r"^https?://", url, re.I):
            raise HTTPException(422, f"“{url[:40]}” is not a web link. Links must start with http:// or https://")
        clean.append({"label": str(l.get("label", ""))[:120] or url, "url": url[:500]})
    if aud.get("scope", "all") not in ("all", "hods", "teachers"):
        raise HTTPException(422, "Choose who receives it.")
    users = _recipients(db, aud)
    if not users:
        raise HTTPException(422, "That audience has no staff, so nobody would receive it.")
    files = [f for f in files if f and f.filename]
    if len(files) > 5:
        raise HTTPException(422, "Attach at most 5 files.")
    expiry = parse_client_dt(expires_at) if expires_at else None
    n = StaffNotice(sender_id=owner.id, title=title.strip(), body=body.strip(), links_json=json.dumps(clean), priority=priority, audience_json=json.dumps(aud), requires_ack=requires_ack, expires_at=expiry, created_at=now_utc())
    db.add(n)
    db.flush()
    for f in files:
        s = await save_upload(f, "staffnotice")
        db.add(StaffNoticeFile(notice_id=n.id, stored_name=s.stored_name, original_name=s.original_name[:200], size=s.size))
    db.add_all(StaffNoticeRecipient(notice_id=n.id, user_id=u.id) for u in users)
    notify(db, [u.id for u in users], "notice", f"{'URGENT: ' if priority == 'urgent' else ''}Notice from the owner: {n.title}", n.body[:200], "notices")
    org.audit(db, owner, "notice.send", n.title, ",".join(aud.get("departments", [])), audience=audience_text(aud), recipients=len(users), files=len(files))
    db.commit()
    return {"id": n.id, "sent": len(users)}


@router.get("/notices")
def notices(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0), owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(StaffNotice).join(User, User.id == StaffNotice.sender_id).where(User.role == "owner")) or 0
    files = {}
    for f in db.scalars(select(StaffNoticeFile)):
        files.setdefault(f.notice_id, []).append(f)
    return {"total": total, "items": [{**notice_out(n, files.get(n.id, [])), "sent": s, "read": r, "acked": a} for n, s, r, a in _notice_rows(db, limit, offset)]}


@router.get("/notices/{nid}")
def notice_detail(nid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    n = db.get(StaffNotice, nid)
    if not n:
        raise HTTPException(404, "Notice not found")
    files = db.scalars(select(StaffNoticeFile).where(StaffNoticeFile.notice_id == nid)).all()
    rec = db.execute(select(StaffNoticeRecipient, User).join(User, User.id == StaffNoticeRecipient.user_id).where(StaffNoticeRecipient.notice_id == nid)).all()
    people = sorted(({"name": u.name, "staff_id": u.teacher.teacher_id, "department": u.teacher.department, "read_at": iso(r.read_at), "acked_at": iso(r.acked_at)} for r, u in rec), key=lambda p: (p["department"], p["name"]))
    return {**notice_out(n, files), "recipients": people}


@router.delete("/notices/{nid}", status_code=204)
def retract_notice(nid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    n = db.get(StaffNotice, nid)
    if not n:
        raise HTTPException(404, "Notice not found")
    for f in db.scalars(select(StaffNoticeFile).where(StaffNoticeFile.notice_id == nid)):
        (config.UPLOAD_DIR / f.stored_name).unlink(missing_ok=True)
    org.audit(db, owner, "notice.retract", n.title)
    db.delete(n)
    db.commit()


# ---------------------------------------------------------------------------------- what staff see of those notices
staff_router = APIRouter(prefix="/api/staff-notices", tags=["notices from the owner"])


def _mine(db: Session, nid: int, user: User) -> tuple[StaffNotice, StaffNoticeRecipient]:
    rec = db.scalar(select(StaffNoticeRecipient).where(StaffNoticeRecipient.notice_id == nid, StaffNoticeRecipient.user_id == user.id))
    n = db.get(StaffNotice, nid)
    if not rec or not n:
        raise HTTPException(404, "Notice not found")
    return n, rec


@staff_router.get("")
def my_notices(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "teacher":
        raise HTTPException(403, "These notices are for teachers and HODs.")
    now = now_utc()
    rows = db.execute(select(StaffNotice, StaffNoticeRecipient).join(StaffNoticeRecipient, StaffNoticeRecipient.notice_id == StaffNotice.id).where(StaffNoticeRecipient.user_id == user.id)
                      .order_by(StaffNotice.id.desc())).all()
    files = {}
    for f in db.scalars(select(StaffNoticeFile).where(StaffNoticeFile.notice_id.in_([n.id for n, _ in rows] or [0]))):
        files.setdefault(f.notice_id, []).append(f)
    items = [{**notice_out(n, files.get(n.id, [])), "read": r.read_at is not None, "acked": r.acked_at is not None, "expired": bool(n.expires_at and n.expires_at < now), "from": db.get(User, n.sender_id).name}
             for n, r in rows]
    return {"items": items, "unread": sum(1 for i in items if not i["read"]), "to_acknowledge": sum(1 for i in items if i["requires_ack"] and not i["acked"])}


@staff_router.post("/{nid}/read")
def mark_read(nid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n, rec = _mine(db, nid, user)
    if not rec.read_at:
        rec.read_at = now_utc()
        db.commit()
    return {"ok": True}


@staff_router.post("/{nid}/ack")
def acknowledge(nid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n, rec = _mine(db, nid, user)
    rec.read_at = rec.read_at or now_utc()
    rec.acked_at = rec.acked_at or now_utc()
    db.commit()
    return {"ok": True}


@staff_router.get("/files/{fid}")
def notice_file(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = db.get(StaffNoticeFile, fid)
    if not f:
        raise HTTPException(404, "File not found")
    n = db.get(StaffNotice, f.notice_id)
    if user.role != "owner" and not (n and n.sender_id == user.id):            # the owner, the HOD who sent it, and the people it was sent to
        _mine(db, f.notice_id, user)
    path = config.UPLOAD_DIR / f.stored_name
    if not path.is_file():
        raise HTTPException(404, "The file is no longer on the server")
    return FileResponse(path, filename=f.original_name)
