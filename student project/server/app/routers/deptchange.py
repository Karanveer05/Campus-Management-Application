"""A student moving to another department. The student (or either HOD) starts it; the HOD of the department they leave releases them and the HOD of the
department they join accepts them, giving their new class and, if they like, a mentor. Both yes = the student moves. Either no, or a department with no
HOD, sends it to the owner, whose answer is final."""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user, require_owner, require_student
from ..models import Department, DeptChangeRequest, LeaveRequest, MentorGroup, MentorStudent, StudentProfile, TeacherProfile, User
from ..schemas import NonBlank, _clean_id
from ..services import college_sync, gndec, org
from ..services.common import iso, now_utc, one_at_a_time
from ..services.notify import notify
from .hod import HOD_GROUP, _hod_group, _refresh_group, require_hod

router = APIRouter(prefix="/api/dept-change", tags=["department change"])
OPEN = ("open", "owner")


# ---------------------------------------------------------------------------------- helpers
class PlacementIn(BaseModel):
    """The student's class in the department they join."""
    model_config = ConfigDict(extra="forbid")
    year: int = Field(ge=1, le=6)
    section: str
    subsection: str | None = None
    semester: int | None = Field(default=None, ge=1, le=8)
    roll_number: str | None = None
    mentor_id: int | None = None

    _ids = field_validator("section", "subsection", "roll_number")(_clean_id)

    @field_validator("section")
    @classmethod
    def _required(cls, v):
        if not v:
            raise ValueError("is required")
        return v


def _dept(db: Session, code: str) -> Department | None:
    return db.scalar(select(Department).where(Department.code == code))


def _hod(db: Session, code: str) -> User | None:
    """The department's HOD, if it has an active one."""
    d = _dept(db, code)
    u = d and d.hod_user_id and db.get(User, d.hod_user_id)
    return u if u and u.is_active else None


def _owner(db: Session) -> User | None:
    return db.scalar(select(User).where(User.role == "owner"))


def _mentor_ok(db: Session, mid: int | None, code: str) -> User | None:
    if not mid:
        return None
    m = db.get(User, mid)
    if not m or m.role != "teacher" or not m.is_active or not m.teacher or m.teacher.department != code:
        raise HTTPException(422, f"The mentor must be an active teacher of {code}")
    return m


def _check_placement(db: Session, pl: PlacementIn, code: str) -> dict:
    _mentor_ok(db, pl.mentor_id, code)
    d = pl.model_dump()
    if d["semester"] and (d["semester"] + 1) // 2 != d["year"]:
        raise HTTPException(422, f"Semester {d['semester']} is not in year {d['year']}")
    return d


def _waiting_on(db: Session, r: DeptChangeRequest) -> list[str]:
    if r.status == "owner":
        return ["owner"]
    if r.status != "open":
        return []
    sides = [(side, code) for side, code, ans in (("from_hod", r.from_dept, r.from_answer), ("to_hod", r.to_dept, r.to_answer)) if not ans]
    out = [side for side, code in sides if _hod(db, code)]
    return out + (["owner"] if len(out) < len(sides) else [])               # a department with no HOD: the owner answers once the HODs have


def _out(db: Session, r: DeptChangeRequest, names: dict | None = None) -> dict:
    u = db.get(User, r.student_id)
    p = u.student if u else None
    names = names if names is not None else {}

    def name(uid):
        if uid and uid not in names:
            names[uid] = db.scalar(select(User.name).where(User.id == uid)) or ""
        return names.get(uid, "") if uid else ""

    dn = dict(db.execute(select(Department.code, Department.name).where(Department.code.in_((r.from_dept, r.to_dept)))).all())
    pl = json.loads(r.placement_json or "{}")
    if pl.get("mentor_id"):
        pl["mentor_name"] = name(pl["mentor_id"])
    return {"id": r.id, "status": r.status, "reason": r.reason, "created_at": iso(r.created_at), "closed_at": iso(r.closed_at),
            "student": {"id": r.student_id, "name": u.name if u else "", "email": u.email if u else "", "roll_number": p.roll_number if p else "", "branch": p.branch if p else "",
                        "year": p.year if p else None, "section": p.section if p else "", "semester": p.semester if p else None,
                        "has_avatar": bool(p and p.avatar_path)},
            "from_dept": {"code": r.from_dept, "name": dn.get(r.from_dept, r.from_dept)}, "to_dept": {"code": r.to_dept, "name": dn.get(r.to_dept, r.to_dept)},
            "started_as": r.started_as, "started_by": name(r.started_by),
            "has_hod": {"from": bool(_hod(db, r.from_dept)), "to": bool(_hod(db, r.to_dept))},
            "from": {"answer": r.from_answer, "note": r.from_note, "by": name(r.from_by), "at": iso(r.from_at)},
            "to": {"answer": r.to_answer, "note": r.to_note, "by": name(r.to_by), "at": iso(r.to_at)},
            "placement": pl, "owner_note": r.owner_note, "closed_by": name(r.closed_by), "waiting_on": _waiting_on(db, r)}


def _student_line(u: User, r: DeptChangeRequest) -> str:
    return f"{u.name} ({u.student.roll_number}), {r.from_dept} to {r.to_dept}"


# ---------------------------------------------------------------------------------- moving the student
def _apply(db: Session, r: DeptChangeRequest, actor: User) -> None:
    """Move the student into the new department and class. The caller has checked who may do it; this commits."""
    u = db.get(User, r.student_id)
    if not u or not u.student or not u.is_active:
        raise HTTPException(409, "This student's account is no longer active")
    p = u.student
    if p.branch != r.from_dept:
        raise HTTPException(409, f"The student is no longer in {r.from_dept}")
    to = _dept(db, r.to_dept)
    if not to or not to.active:
        raise HTTPException(409, f"{r.to_dept} is not an active department any more")
    pl = json.loads(r.placement_json or "{}")
    if not pl.get("section"):
        raise HTTPException(422, "Give the student's new class first")
    mentor = _mentor_ok(db, pl.get("mentor_id"), r.to_dept)
    before = {"branch": p.branch, "year": p.year, "section": p.section, "subsection": p.subsection, "semester": p.semester, "roll_number": p.roll_number}
    p.branch, p.year, p.section, p.subsection = r.to_dept, pl["year"], pl["section"], pl.get("subsection")
    keep = before["semester"] if before["semester"] and (before["semester"] + 1) // 2 == p.year else None
    p.semester = pl.get("semester") or keep                             # not given: the old semester stays while it fits the year
    if pl.get("roll_number"):
        p.roll_number = pl["roll_number"]
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"Another student already has roll number {p.roll_number} in {r.to_dept} year {pl['year']} section {pl['section']}. Give a different roll number.")

    old = db.get(MentorStudent, u.id)                                   # the old mentor is from the old department: the link goes
    old_mentor = old.mentor_id if old else None
    if old:
        g = db.get(MentorGroup, old.group_id)
        db.delete(old)
        db.flush()
        if g and g.label == HOD_GROUP:
            _refresh_group(db, g)
    if mentor:
        g = _hod_group(db, mentor)
        db.add(MentorStudent(student_id=u.id, mentor_id=mentor.id, group_id=g.id))
        db.flush()
        _refresh_group(db, g)

    open_leaves = list(db.scalars(select(LeaveRequest).where(LeaveRequest.student_id == u.id, LeaveRequest.status.in_(("pending", "verified")))))
    for l in open_leaves:                                               # unanswered leaves follow the student to the new mentor, or are closed
        if mentor:
            l.mentor_id, l.status, l.mentor_note, l.verified_at = mentor.id, "pending", None, None
        else:
            l.status, l.decided_at, l.decided_by = "declined", now_utc(), actor.id
            l.decision_note = f"Closed because you moved to {r.to_dept}. Ask again once you have a mentor there."

    r.status, r.closed_at, r.closed_by = "approved", now_utc(), actor.id
    line = _student_line(u, r)
    notify(db, [u.id], "profile", f"You are now in {r.to_dept}", f"Year {p.year} · section {p.section}" + (f" · mentor {mentor.name}" if mentor else ""), "profile")
    hods = {x.id for x in (_hod(db, r.from_dept), _hod(db, r.to_dept)) if x} - {actor.id}
    o = _owner(db)
    notify(db, hods, "profile", f"Department change done: {u.name}", line, "hoddeptchange")
    if o and o.id != actor.id:
        notify(db, [o.id], "profile", f"Department change done: {u.name}", line, "deptchanges")
    staff = hods | ({o.id} if o else set())
    if old_mentor and old_mentor not in staff | {actor.id}:
        notify(db, [old_mentor], "mentor", f"{u.name} is no longer your mentee", f"They moved to {r.to_dept}", "mentees")
    if mentor:
        notify(db, [mentor.id], "mentor", f"New mentee: {u.name}", f"Joined {r.to_dept} from {r.from_dept}", "mentees")
    changes = {k: [v, getattr(p, k)] for k, v in before.items() if v != getattr(p, k)}
    org.audit(db, actor, "student.dept_change", line, r.to_dept, request=r.id, changes=changes, mentor=mentor.name if mentor else "", leaves=len(open_leaves))
    org.audit(db, actor, "student.dept_change", line, r.from_dept, request=r.id)
    db.commit()
    resync(db, u)


def resync(db: Session, u: User) -> None:
    """A student's class changed: rebuild their college timetable from the saved copy of their department's (instant; never blocks the change)."""
    dept = gndec.dept_for_branch(u.student.branch)
    if not dept:
        return
    try:
        college_sync.sync_student(db, u, dept, from_saved=True)
    except Exception:
        db.rollback()


def _advance(db: Session, r: DeptChangeRequest, actor: User) -> None:
    """After an answer: move the student, hand it to the owner, or keep waiting for a HOD. Commits."""
    u = db.get(User, r.student_id)
    if r.from_answer == "release" and r.to_answer == "accept":
        return _apply(db, r, actor)
    refused = "refuse" in (r.from_answer, r.to_answer)
    unanswered = [code for code, ans in ((r.from_dept, r.from_answer), (r.to_dept, r.to_answer)) if not ans]
    if refused or all(_hod(db, c) is None for c in unanswered):
        r.status = "owner"
        o = _owner(db)
        why = "a HOD said no" if refused else f"{' and '.join(c for c in unanswered)} {'has' if len(unanswered) == 1 else 'have'} no HOD"
        if o:
            notify(db, [o.id], "profile", f"Department change needs your decision: {u.name}", f"{_student_line(u, r)}: {why}", "deptchanges")
    else:
        for code in unanswered:
            h = _hod(db, code)
            if h and h.id != actor.id:
                notify(db, [h.id], "profile", f"Department change: {u.name}", f"{_student_line(u, r)}. Waiting for your answer.", "hoddeptchange")
    db.commit()


def _open_for(db: Session, student_id: int) -> DeptChangeRequest | None:
    return db.scalar(select(DeptChangeRequest).where(DeptChangeRequest.student_id == student_id, DeptChangeRequest.status.in_(OPEN)))


def _target_dept(db: Session, code: str, current: str) -> Department:
    code = (code or "").strip().upper()
    d = _dept(db, code)
    if not d or not d.active:
        raise HTTPException(404, "That department does not exist")
    if code == current:
        raise HTTPException(422, f"The student is already in {code}")
    return d


# ---------------------------------------------------------------------------------- everyone
@router.get("/departments")
def departments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"code": d.code, "name": d.name, "has_hod": bool(_hod(db, d.code))} for d in db.scalars(select(Department).where(Department.active.is_(True)).order_by(Department.code))]


# ---------------------------------------------------------------------------------- the student
class StudentStartIn(BaseModel):
    to_dept: NonBlank = Field(min_length=1, max_length=16)
    reason: NonBlank = Field(min_length=10, max_length=500)


@router.get("/mine")
def mine(student: User = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.scalars(select(DeptChangeRequest).where(DeptChangeRequest.student_id == student.id).order_by(DeptChangeRequest.id.desc()).limit(10))
    return {"branch": student.student.branch, "requests": [_out(db, r) for r in rows], "departments": departments(student, db)}


@router.post("", status_code=201)
def student_start(body: StudentStartIn, student: User = Depends(require_student), db: Session = Depends(get_db)):
    """Students no longer start a department change themselves: their HOD moves them (POST /api/dept-change/hod). Kept so an old screen gets a clear answer."""
    raise HTTPException(403, "A move to another department is made by your HOD. Please ask your HOD.")


@router.post("/{rid}/cancel")
def cancel(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Whoever started it takes the request back while it is still open: the HOD who started a move (a student only a request they made themselves,
    before students stopped starting them)."""
    with one_at_a_time(f"dept-change:{rid}"):                                    # not while a HOD's yes is moving the student
        r = db.get(DeptChangeRequest, rid)
        if not r or user.id != r.started_by:
            raise HTTPException(404, "Request not found")
        if r.status not in OPEN:
            raise HTTPException(409, f"This request was already {r.status}")
        r.status, r.closed_at, r.closed_by = "cancelled", now_utc(), user.id
        u = db.get(User, r.student_id)
        text = f"{r.from_dept} to {r.to_dept}, withdrawn by {user.name}"
        if r.from_answer or r.to_answer or user.id != r.student_id:
            notify(db, {x.id for x in (_hod(db, r.from_dept), _hod(db, r.to_dept)) if x} - {user.id}, "profile", f"Department change withdrawn: {u.name}", text, "hoddeptchange")
        if user.id != u.id:
            notify(db, [u.id], "profile", "Your department change was withdrawn", text, "profile")
        org.audit(db, user, "dept_change.cancel", _student_line(u, r), r.to_dept)
        db.commit()
    return _out(db, r)


# ---------------------------------------------------------------------------------- the HODs
def _side(r: DeptChangeRequest, code: str) -> str | None:
    return "from" if r.from_dept == code else "to" if r.to_dept == code else None


@router.get("/hod")
def hod_list(status: str = Query("waiting", pattern="^(waiting|open|all)$"), hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    q = select(DeptChangeRequest).where(or_(DeptChangeRequest.from_dept == dept.code, DeptChangeRequest.to_dept == dept.code)).order_by(DeptChangeRequest.id.desc())
    rows = list(db.scalars(q.limit(300)))
    if status == "waiting":
        rows = [r for r in rows if r.status == "open" and not getattr(r, f"{_side(r, dept.code)}_answer")]
    elif status == "open":
        rows = [r for r in rows if r.status in OPEN]
    names: dict = {}
    out = []
    for r in rows:
        d = _out(db, r, names)
        side = _side(r, dept.code)
        d.update(my_side=side, can_answer=r.status == "open" and not getattr(r, f"{side}_answer"), can_cancel=r.status in OPEN and r.started_by == hod.id)
        out.append(d)
    return {"department": dept.code, "items": out}


@router.get("/hod/find")
def hod_find(q: str = Query(min_length=2, max_length=80), hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    """A student of another department, to bring into the HOD's department: by roll number, CRN, URN, email or name."""
    _, dept = hd
    s = q.strip()
    rows = db.execute(select(User, StudentProfile).join(StudentProfile, StudentProfile.user_id == User.id)
                      .where(User.is_active.is_(True), StudentProfile.branch != dept.code,
                             or_(StudentProfile.roll_number == s.upper(), StudentProfile.crn == s.upper(), StudentProfile.urn == s.upper(), User.email == s.lower(), User.name.ilike(f"%{s}%")))
                      .order_by(User.name).limit(10)).all()
    return [{"id": u.id, "name": u.name, "email": u.email, "roll_number": p.roll_number, "branch": p.branch, "year": p.year, "section": p.section, "semester": p.semester,
             "busy": bool(_open_for(db, u.id))} for u, p in rows]


class HodStartIn(BaseModel):
    student_id: int
    to_dept: str | None = Field(default=None, max_length=16)                     # moving one of the HOD's own students out
    reason: NonBlank = Field(min_length=10, max_length=500)
    placement: PlacementIn | None = None                                        # bringing a student in: their class here


@router.post("/hod", status_code=201)
def hod_start(body: HodStartIn, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    with one_at_a_time(f"dept-change-for:{body.student_id}"):                   # the student and a HOD (or both HODs) starting one at the same moment
        u = db.get(User, body.student_id)
        if not u or not u.student or not u.is_active:
            raise HTTPException(404, "Student not found")
        if _open_for(db, u.id):
            raise HTTPException(409, f"{u.name} already has a department change request in progress")
        now = now_utc()
        if u.student.branch == dept.code:                                           # out of the HOD's department: released at once
            d = _target_dept(db, body.to_dept or "", dept.code)
            r = DeptChangeRequest(student_id=u.id, from_dept=dept.code, to_dept=d.code, started_as="from_hod", from_answer="release", from_by=hod.id, from_at=now)
        else:                                                                       # into it: accepted at once, with the new class
            if not body.placement:
                raise HTTPException(422, "Give the student's class in your department")
            r = DeptChangeRequest(student_id=u.id, from_dept=u.student.branch, to_dept=dept.code, started_as="to_hod", to_answer="accept", to_by=hod.id, to_at=now,
                                  placement_json=json.dumps(_check_placement(db, body.placement, dept.code)))
        r.reason, r.started_by, r.created_at = body.reason.strip(), hod.id, now
        db.add(r)
        db.flush()
        org.audit(db, hod, "dept_change.start", _student_line(u, r), dept.code, reason=r.reason)
        notify(db, [u.id], "profile", "A department change was started for you", f"{r.from_dept} to {r.to_dept}, by {hod.name}: {r.reason}", "profile")
        _advance(db, r, hod)
    return _out(db, r)


class AnswerIn(BaseModel):
    yes: bool
    note: str = Field(default="", max_length=300)
    placement: PlacementIn | None = None


@router.post("/{rid}/answer")
def hod_answer(rid: int, body: AnswerIn, hd: tuple = Depends(require_hod), db: Session = Depends(get_db)):
    hod, dept = hd
    with one_at_a_time(f"dept-change:{rid}"):            # both HODs at the same moment: the second one sees the first answer, so the student is moved (not left "open" with two yeses)
        r = db.get(DeptChangeRequest, rid)
        side = r and _side(r, dept.code)
        if not side:
            raise HTTPException(404, "Request not found in your department")
        if r.status != "open":
            raise HTTPException(409, "The owner is deciding this request" if r.status == "owner" else f"This request was already {r.status}")
        if getattr(r, f"{side}_answer"):
            raise HTTPException(409, "You have already answered this request")
        note = body.note.strip() or None
        if not body.yes and not note:
            raise HTTPException(422, "Write why you are saying no; the owner will read it")
        if side == "to" and body.yes:
            if not body.placement:
                raise HTTPException(422, "Give the student's class in your department")
            r.placement_json = json.dumps(_check_placement(db, body.placement, dept.code))
        ans = ("release" if side == "from" else "accept") if body.yes else "refuse"
        setattr(r, f"{side}_answer", ans)
        setattr(r, f"{side}_by", hod.id)
        setattr(r, f"{side}_note", note)
        setattr(r, f"{side}_at", now_utc())
        u = db.get(User, r.student_id)
        org.audit(db, hod, f"dept_change.{ans}", _student_line(u, r), dept.code, note=note or "")
        if not body.yes:
            notify(db, [u.id], "profile", f"HOD of {dept.code} said no to your department change", (note or "") + " The owner will decide.", "profile")
        _advance(db, r, hod)
    return _out(db, r)


# ---------------------------------------------------------------------------------- the owner
@router.get("/owner")
def owner_list(status: str = Query("waiting", pattern="^(waiting|open|all)$"), owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    q = select(DeptChangeRequest).order_by(DeptChangeRequest.id.desc())
    if status == "waiting":
        q = q.where(DeptChangeRequest.status == "owner")
    elif status == "open":
        q = q.where(DeptChangeRequest.status.in_(OPEN))
    names: dict = {}
    return {"items": [_out(db, r, names) for r in db.scalars(q.limit(300))]}


@router.get("/owner/{rid}/mentors")
def owner_mentors(rid: int, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    r = db.get(DeptChangeRequest, rid)
    if not r:
        raise HTTPException(404, "Request not found")
    q = select(User).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.role == "teacher", User.is_active.is_(True), TeacherProfile.department == r.to_dept).order_by(User.name)
    return [{"id": u.id, "name": u.name} for u in db.scalars(q)]


class DecideIn(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=300)
    placement: PlacementIn | None = None


@router.post("/{rid}/decide")
def owner_decide(rid: int, body: DecideIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    with one_at_a_time(f"dept-change:{rid}"):
        r = db.get(DeptChangeRequest, rid)
        if not r:
            raise HTTPException(404, "Request not found")
        if r.status != "owner":
            raise HTTPException(409, "This request is still with the HODs" if r.status == "open" else f"This request was already {r.status}")
        r.owner_note = body.note.strip() or None
        u = db.get(User, r.student_id)
        if body.approve:
            if body.placement:
                r.placement_json = json.dumps(_check_placement(db, body.placement, r.to_dept))
            org.audit(db, owner, "dept_change.owner_approve", _student_line(u, r), r.to_dept, note=r.owner_note or "")
            _apply(db, r, owner)
        else:
            if not r.owner_note:
                raise HTTPException(422, "Write why the change is refused; the student will read it")
            r.status, r.closed_at, r.closed_by = "rejected", now_utc(), owner.id
            notify(db, [u.id], "profile", "Your department change was not approved", r.owner_note, "profile")
            notify(db, {x.id for x in (_hod(db, r.from_dept), _hod(db, r.to_dept)) if x}, "profile", f"Owner refused the department change of {u.name}", r.owner_note, "hoddeptchange")
            org.audit(db, owner, "dept_change.owner_reject", _student_line(u, r), r.to_dept, note=r.owner_note)
            db.commit()
    return _out(db, r)
