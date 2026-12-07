"""Expenses: a student's own spending and budget, and groups of students that split shared costs (who paid what, who owes whom, settling up). Money is in paise."""
import calendar
import json
import re
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NonBlank
from ..deps import require_student
from .. import config
from ..models import (ExpenseUpi, GroupRecurring, ExpenseBudget, ExpenseGroup, ExpenseMember, ExpensePayer, ExpenseShare, GroupActivity, GroupExpense, GroupSettlement, PersonalExpense, StudentProfile, User)
from ..services import splitwise as sw
from ..services.common import iso, now_utc
from ..services.notify import notify
from ..services.uploads import save_upload

router = APIRouter(prefix="/api/expenses", tags=["expenses"])
MAX_PAISE = 100_000_000                          # one amount or budget is at most 10 lakh rupees
CATEGORIES = ["Food", "Transport", "Stationery", "Books", "Entertainment", "Health", "Clothing", "Groceries", "Rent", "Utilities", "Trip", "Miscellaneous"]
ISO_DAY = r"^\d{4}-\d{2}-\d{2}$"
MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"


def rupees(p: int) -> str:
    return f"₹{p / 100:,.2f}".replace(".00", "")


def _names(db: Session, ids) -> dict[int, str]:
    ids = set(ids)
    return {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def _check_day(day: str) -> str:
    try:
        d = date.fromisoformat(day)
    except ValueError:
        raise HTTPException(422, "That is not a real date.")
    if d > date.today():
        raise HTTPException(422, "The date cannot be in the future.")
    return day


# ---------------------------------------------------------------------------------- finding classmates to invite
@router.get("/students")
def find_students(q: str = Query("", max_length=60), department: str = Query("", max_length=20), year: int | None = Query(None, ge=1, le=6), section: str = Query("", max_length=8),
                  group_id: int | None = None, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Other students, found by name, roll number or CRN and narrowed by department, year and section. Needs a word to search or a filter, shows 20 at most, and never shows e-mail or phone."""
    q = q.strip()
    if len(q) < 2 and not (department.strip() or year or section.strip()):
        return {"items": [], "hint": "Type a name, roll number or CRN, or pick a department or year."}
    base = select(User).join(StudentProfile, StudentProfile.user_id == User.id).where(User.role == "student", User.is_active.is_(True), User.id != user.id)
    if department.strip():
        base = base.where(StudentProfile.branch == department.strip().upper())
    if year:
        base = base.where(StudentProfile.year == year)
    if section.strip():
        base = base.where(StudentProfile.section == section.strip().upper())
    if q:
        like = f"%{q.lower().replace('%', '').replace('_', '')}%"
        base = base.where(or_(func.lower(User.name).like(like), func.lower(StudentProfile.roll_number).like(like), func.lower(StudentProfile.crn).like(like)))
    already = {}
    if group_id:
        already = {m.user_id: m.status for m in db.scalars(select(ExpenseMember).where(ExpenseMember.group_id == group_id, ExpenseMember.status.in_(("active", "invited"))))}
    rows = db.scalars(base.order_by(User.name, User.id).limit(20)).unique().all()
    return {"items": [{"id": u.id, "name": u.name, "roll_number": u.student.roll_number, "department": u.student.branch, "year": u.student.year, "section": u.student.section,
                       "crn_tail": (u.student.crn or "")[-3:], "member": already.get(u.id), "demo": u.email.endswith("@campus365.demo")} for u in rows], "hint": ""}


# ---------------------------------------------------------------------------------- groups
class GroupIn(BaseModel):
    name: NonBlank = Field(min_length=1, max_length=80)
    emoji: str = Field(default="👥", max_length=8)
    user_ids: list[int] = Field(default=[], max_length=30)


def _log(db: Session, gid: int, uid: int | None, text: str) -> None:
    db.add(GroupActivity(group_id=gid, user_id=uid, text=text[:500], created_at=now_utc()))


def _membership(db: Session, gid: int, uid: int) -> ExpenseMember | None:
    return db.scalar(select(ExpenseMember).where(ExpenseMember.group_id == gid, ExpenseMember.user_id == uid))


def _group(db: Session, gid: int, user: User) -> ExpenseGroup:
    """The group, if the signed-in student is an active member of it."""
    m = _membership(db, gid, user.id)
    g = db.get(ExpenseGroup, gid)
    if not g or not m or m.status != "active":
        raise HTTPException(404, "Group not found")
    return g


def _invite(db: Session, g: ExpenseGroup, by: User, ids: list[int]) -> int:
    n = 0
    students = {u.id: u for u in db.scalars(select(User).where(User.id.in_(set(ids)), User.role == "student", User.is_active.is_(True)))}
    for uid in set(ids):
        if uid not in students or uid == by.id:
            continue
        m = _membership(db, g.id, uid)
        if m and m.status in ("active", "invited"):
            continue
        if m:
            m.status, m.invited_by = "invited", by.id
        else:
            db.add(ExpenseMember(group_id=g.id, user_id=uid, status="invited", invited_by=by.id, created_at=now_utc()))
        notify(db, [uid], "expense", f"{by.name} invited you to “{g.name}”", "Accept to share expenses with this group.", "expense")
        _log(db, g.id, by.id, f"{by.name} invited {students[uid].name}")
        n += 1
    return n


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    g = ExpenseGroup(name=body.name.strip(), emoji=body.emoji or "👥", created_by=user.id, created_at=now_utc())
    db.add(g)
    db.flush()
    db.add(ExpenseMember(group_id=g.id, user_id=user.id, status="active", role="admin", created_at=now_utc()))
    _log(db, g.id, user.id, f"{user.name} created the group")
    _invite(db, g, user, body.user_ids)
    db.commit()
    return {"id": g.id}


def _expense_rows(db: Session, gid: int) -> list[dict]:
    exps = db.scalars(select(GroupExpense).where(GroupExpense.group_id == gid, GroupExpense.deleted.is_(False)).order_by(GroupExpense.day.desc(), GroupExpense.time.desc(), GroupExpense.id.desc())).all()
    ids = [e.id for e in exps]
    payers, shares = {}, {}
    if ids:
        for p in db.scalars(select(ExpensePayer).where(ExpensePayer.expense_id.in_(ids))):
            payers.setdefault(p.expense_id, {})[p.user_id] = p.amount
        for s in db.scalars(select(ExpenseShare).where(ExpenseShare.expense_id.in_(ids))):
            shares.setdefault(s.expense_id, {})[s.user_id] = (s.amount, s.value)
    return [{"e": e, "payers": payers.get(e.id, {}), "shares": shares.get(e.id, {})} for e in exps]


def _state(db: Session, g: ExpenseGroup, me: User) -> dict:
    members = db.scalars(select(ExpenseMember).where(ExpenseMember.group_id == g.id, ExpenseMember.status.in_(("active", "invited"))).order_by(ExpenseMember.id)).all()
    rows = _expense_rows(db, g.id)
    sets = db.scalars(select(GroupSettlement).where(GroupSettlement.group_id == g.id).order_by(GroupSettlement.id.desc())).all()
    confirmed = [(s.from_user, s.to_user, s.amount) for s in sets if s.status == "confirmed"]
    net = sw.balances([(r["payers"], {u: a for u, (a, _) in r["shares"].items()}) for r in rows], confirmed)
    ids = {m.user_id for m in members} | {u for r in rows for u in list(r["payers"]) + list(r["shares"])} | {s.from_user for s in sets} | {s.to_user for s in sets} | {r["e"].created_by for r in rows}
    names = _names(db, ids)
    profiles = {p.user_id: p for p in db.scalars(select(StudentProfile).where(StudentProfile.user_id.in_(ids)))} if ids else {}
    upis = {u.user_id: u.upi_id for u in db.scalars(select(ExpenseUpi).where(ExpenseUpi.user_id.in_(ids)))} if ids else {}
    recurring = db.scalars(select(GroupRecurring).where(GroupRecurring.group_id == g.id, GroupRecurring.active.is_(True)).order_by(GroupRecurring.id)).all()
    who = lambda u: {"id": u, "name": names.get(u, "Former member")}
    return {
        "id": g.id, "name": g.name, "emoji": g.emoji, "created_by": g.created_by, "me": me.id,
        "members": [{**who(m.user_id), "status": m.status, "role": m.role, "balance": net.get(m.user_id, 0), "upi_id": upis.get(m.user_id) if m.status == "active" else None, "roll_number": profiles[m.user_id].roll_number if m.user_id in profiles else None,
                     "department": profiles[m.user_id].branch if m.user_id in profiles else None, "year": profiles[m.user_id].year if m.user_id in profiles else None} for m in members],
        "expenses": [{"id": r["e"].id, "title": r["e"].title, "amount": r["e"].amount, "category": r["e"].category, "day": r["e"].day, "time": r["e"].time, "note": r["e"].note,
                      "split_type": r["e"].split_type, "created_by": who(r["e"].created_by), "created_at": iso(r["e"].created_at), "edited_at": iso(r["e"].edited_at),
                      "payers": [{**who(u), "amount": a} for u, a in r["payers"].items()], "shares": [{**who(u), "amount": a, "value": v} for u, (a, v) in r["shares"].items()],
                      "my_share": r["shares"].get(me.id, (0, 0))[0], "my_paid": r["payers"].get(me.id, 0), "receipt": r["e"].receipt_name or None} for r in rows],
        "recurring": [{"id": x.id, "title": json.loads(x.body_json)["title"], "amount": json.loads(x.body_json)["amount"], "day_of_month": x.day_of_month, "created_by": who(x.created_by)} for x in recurring],
        "suggestions": [{"from": who(a), "to": who(b), "amount": amt, "to_upi": upis.get(b)} for a, b, amt in sw.simplify(net)],
        "settlements": [{"id": s.id, "from": who(s.from_user), "to": who(s.to_user), "amount": s.amount, "method": s.method, "note": s.note, "status": s.status, "recorded_by": s.recorded_by,
                         "created_at": iso(s.created_at), "decided_at": iso(s.decided_at)} for s in sets[:60]],
        "my_balance": net.get(me.id, 0), "total_spent": sum(r["e"].amount for r in rows),
    }


@router.get("/groups")
def my_groups(user: User = Depends(require_student), db: Session = Depends(get_db)):
    out = []
    for m in db.scalars(select(ExpenseMember).where(ExpenseMember.user_id == user.id, ExpenseMember.status == "active").order_by(ExpenseMember.id.desc())):
        g = db.get(ExpenseGroup, m.group_id)
        if run_recurring(db, g):
            db.commit()
        st = _state(db, g, user)
        out.append({"id": g.id, "name": g.name, "emoji": g.emoji, "members": sum(1 for x in st["members"] if x["status"] == "active"), "my_balance": st["my_balance"], "total_spent": st["total_spent"],
                    "pending_settlements": sum(1 for s in st["settlements"] if s["status"] == "pending" and s["recorded_by"] != user.id and user.id in (s["from"]["id"], s["to"]["id"]))})
    invites = []
    for m in db.scalars(select(ExpenseMember).where(ExpenseMember.user_id == user.id, ExpenseMember.status == "invited")):
        g = db.get(ExpenseGroup, m.group_id)
        invites.append({"group_id": g.id, "name": g.name, "emoji": g.emoji, "invited_by": _names(db, [m.invited_by]).get(m.invited_by, "Someone")})
    return {"groups": out, "invites": invites}


@router.get("/groups/{gid}")
def group_detail(gid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    g = _group(db, gid, user)
    if run_recurring(db, g):
        db.commit()
    st = _state(db, g, user)
    st["activity"] = [{"text": a.text, "at": iso(a.created_at)} for a in db.scalars(select(GroupActivity).where(GroupActivity.group_id == gid).order_by(GroupActivity.id.desc()).limit(60))]
    return st


class InviteIn(BaseModel):
    user_ids: list[int] = Field(min_length=1, max_length=30)


@router.post("/groups/{gid}/invite")
def invite(gid: int, body: InviteIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    g = _group(db, gid, user)
    n = _invite(db, g, user, body.user_ids)
    db.commit()
    return {"invited": n}


@router.post("/invites/{gid}/{action}")
def answer_invite(gid: int, action: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    if action not in ("accept", "decline"):
        raise HTTPException(404, "Not found")
    m = _membership(db, gid, user.id)
    if not m or m.status != "invited":
        raise HTTPException(404, "That invitation is no longer open.")
    g = db.get(ExpenseGroup, gid)
    m.status = "active" if action == "accept" else "left"
    _log(db, gid, user.id, f"{user.name} {'joined' if action == 'accept' else 'declined the invitation'}")
    if action == "accept":
        notify(db, [x for x in db.scalars(select(ExpenseMember.user_id).where(ExpenseMember.group_id == gid, ExpenseMember.status == "active")) if x != user.id], "expense", f"{user.name} joined “{g.name}”", "", "expense")
    db.commit()
    return {"ok": True}


@router.post("/groups/{gid}/leave")
def leave(gid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Leave a group, once settled up. If the admin leaves, the member who has been in longest becomes admin; if nobody is left, the group is removed."""
    g = _group(db, gid, user)
    st = _state(db, g, user)
    if st["my_balance"] != 0:
        raise HTTPException(409, f"Settle up first: the group's balance for you is {rupees(abs(st['my_balance']))} ({'you are owed' if st['my_balance'] > 0 else 'you owe'}).")
    if any(s["status"] == "pending" and user.id in (s["from"]["id"], s["to"]["id"]) for s in st["settlements"]):
        raise HTTPException(409, "A payment involving you is waiting to be confirmed.")
    me = _membership(db, gid, user.id)
    was_admin = me.role == "admin"
    me.status, me.role = "left", "member"
    _log(db, gid, user.id, f"{user.name} left the group")
    db.flush()                                                              # the session does not flush by itself: the member who left must not count below
    rest = db.scalars(select(ExpenseMember).where(ExpenseMember.group_id == gid, ExpenseMember.status == "active").order_by(ExpenseMember.id)).all()
    if not rest:
        db.delete(g)
    elif was_admin and not any(m.role == "admin" for m in rest):
        rest[0].role = "admin"
        _log(db, gid, None, f"{_names(db, [rest[0].user_id])[rest[0].user_id]} is now the group's admin")
        notify(db, [rest[0].user_id], "expense", f"You are now the admin of “{g.name}”", f"{user.name} left the group.", "expense")
    db.commit()
    return {"ok": True}


@router.delete("/groups/{gid}", status_code=204)
def delete_group(gid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """The group's admin deletes the whole group: its expenses, payments and history disappear for everyone, and the members are told."""
    g = _group(db, gid, user)
    if _membership(db, gid, user.id).role != "admin":
        raise HTTPException(403, "Only the group's admin can delete the group.")
    others = [m for m in db.scalars(select(ExpenseMember.user_id).where(ExpenseMember.group_id == gid, ExpenseMember.status.in_(("active", "invited")))) if m != user.id]
    for f in db.scalars(select(GroupExpense.receipt_file).where(GroupExpense.group_id == gid, GroupExpense.receipt_file != "")):
        (config.UPLOAD_DIR / f).unlink(missing_ok=True)
    notify(db, others, "expense", f"“{g.name}” was deleted", f"{user.name} deleted the group, so its expenses and balances are gone.", "expense")
    db.delete(g)
    db.commit()


class RoleIn(BaseModel):
    role: str = Field(pattern="^(admin|member)$")


@router.post("/groups/{gid}/members/{uid}/role")
def set_role(gid: int, uid: int, body: RoleIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """An admin makes another member an admin, or steps an admin down (a group always keeps at least one admin)."""
    g = _group(db, gid, user)
    if _membership(db, gid, user.id).role != "admin":
        raise HTTPException(403, "Only an admin can change who is an admin.")
    m = _membership(db, gid, uid)
    if not m or m.status != "active":
        raise HTTPException(404, "That person is not an active member.")
    admins = db.scalar(select(func.count()).select_from(ExpenseMember).where(ExpenseMember.group_id == gid, ExpenseMember.status == "active", ExpenseMember.role == "admin"))
    if body.role == "member" and m.role == "admin" and admins <= 1:
        raise HTTPException(409, "A group needs at least one admin: make someone else an admin first.")
    if m.role != body.role:
        m.role = body.role
        name = _names(db, [uid])[uid]
        _log(db, gid, user.id, f"{user.name} made {name} an admin" if body.role == "admin" else f"{user.name} made {name} a regular member")
        if body.role == "admin" and uid != user.id:
            notify(db, [uid], "expense", f"You are now an admin of “{g.name}”", f"{user.name} made you an admin.", "expense")
    db.commit()
    return {"ok": True}


UPI_RE = re.compile(r"^[A-Za-z0-9._-]{2,40}@[A-Za-z]{2,20}$")


class UpiIn(BaseModel):
    upi_id: str = Field(default="", max_length=60)


@router.get("/upi")
def get_upi(user: User = Depends(require_student), db: Session = Depends(get_db)):
    row = db.get(ExpenseUpi, user.id)
    return {"upi_id": row.upi_id if row else ""}


@router.put("/upi")
def put_upi(body: UpiIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """The student's UPI address (like name@okaxis). The members of their groups see it so they can pay with one tap; leave it empty to remove it."""
    value = body.upi_id.strip()
    row = db.get(ExpenseUpi, user.id)
    if not value:
        if row:
            db.delete(row)
    elif not UPI_RE.match(value):
        raise HTTPException(422, "A UPI address looks like name@bank, for example asha@okaxis.")
    elif row:
        row.upi_id = value
    else:
        db.add(ExpenseUpi(user_id=user.id, upi_id=value))
    db.commit()
    return {"upi_id": value}


RECEIPT_MAX = 5 * 1024 * 1024


@router.post("/groups/{gid}/expenses/{eid}/receipt")
async def add_receipt(gid: int, eid: int, file: UploadFile = File(...), user: User = Depends(require_student), db: Session = Depends(get_db)):
    """A photo (JPG or PNG) or PDF of the bill, up to 5 MB, for the person who added the expense or an admin."""
    g, e = _own_expense(db, gid, eid, user)
    stored = await save_upload(file, "receipt", max_bytes=RECEIPT_MAX)
    old, e.receipt_file, e.receipt_name = e.receipt_file, stored.stored_name, stored.original_name[:200]
    _log(db, gid, user.id, f"{user.name} attached a receipt to “{e.title}”")
    db.commit()
    if old:
        (config.UPLOAD_DIR / old).unlink(missing_ok=True)
    return {"receipt": e.receipt_name}


@router.get("/groups/{gid}/expenses/{eid}/receipt")
def get_receipt(gid: int, eid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    _group(db, gid, user)
    e = db.get(GroupExpense, eid)
    path = e and e.group_id == gid and e.receipt_file and config.UPLOAD_DIR / e.receipt_file
    if not path or not path.is_file():
        raise HTTPException(404, "No receipt")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=300"})


@router.delete("/groups/{gid}/expenses/{eid}/receipt", status_code=204)
def remove_receipt(gid: int, eid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    g, e = _own_expense(db, gid, eid, user)
    old, e.receipt_file, e.receipt_name = e.receipt_file, "", ""
    db.commit()
    if old:
        (config.UPLOAD_DIR / old).unlink(missing_ok=True)


# ---------------------------------------------------------------------------------- the shared expenses
class Person(BaseModel):
    user_id: int
    value: float = Field(default=0, ge=0, le=100_000_000)         # paise (exact), percent, or shares; ignored for an equal split


class Payer(BaseModel):
    user_id: int
    amount: int = Field(gt=0, le=MAX_PAISE)


class ExpenseIn(BaseModel):
    title: NonBlank = Field(min_length=1, max_length=120)
    amount: int = Field(gt=0, le=MAX_PAISE)
    category: str = Field(default="Miscellaneous", max_length=30)
    day: str = Field(pattern=ISO_DAY)
    time: str = Field(default="", pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")
    note: str = Field(default="", max_length=500)
    split_type: str = "equal"
    participants: list[Person] = Field(min_length=1, max_length=40)
    payers: list[Payer] = Field(default=[], max_length=40)
    repeat_monthly: bool = False


def _apply(db: Session, g: ExpenseGroup, e: GroupExpense, body: ExpenseIn, me: User) -> tuple[dict[int, int], dict[int, int]]:
    """Check the people and the sums of an expense and write its payers and shares. Raises 422 with a clear message when the numbers do not add up."""
    active = set(db.scalars(select(ExpenseMember.user_id).where(ExpenseMember.group_id == g.id, ExpenseMember.status == "active")))
    ids = [p.user_id for p in body.participants]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "A person is listed twice.")
    payers = {p.user_id: p.amount for p in body.payers} or {me.id: body.amount}
    if len(payers) != (len(body.payers) or 1):
        raise HTTPException(422, "A payer is listed twice.")
    if not set(ids) <= active or not set(payers) <= active:
        raise HTTPException(422, "Everyone in an expense must be an active member of the group.")
    try:
        shares = sw.split_amount(body.amount, body.split_type, {p.user_id: p.value for p in body.participants})
        sw.check_payers(body.amount, payers)
    except sw.SplitError as err:
        raise HTTPException(422, str(err))
    for table in (ExpensePayer, ExpenseShare):
        for row in db.scalars(select(table).where(table.expense_id == e.id)):
            db.delete(row)
    db.flush()
    db.add_all(ExpensePayer(expense_id=e.id, user_id=u, amount=a) for u, a in payers.items())
    db.add_all(ExpenseShare(expense_id=e.id, user_id=u, amount=a, value={p.user_id: p.value for p in body.participants}[u]) for u, a in shares.items())
    return payers, shares


def _fill(e: GroupExpense, body: ExpenseIn) -> None:
    e.title, e.amount, e.day, e.time, e.note, e.split_type = body.title.strip(), body.amount, _check_day(body.day), body.time, body.note.strip(), body.split_type
    e.category = body.category if body.category in CATEGORIES else "Miscellaneous"


def _create_expense(db: Session, g: ExpenseGroup, creator: User, body: ExpenseIn, automatic: bool = False) -> GroupExpense:
    e = GroupExpense(group_id=g.id, created_by=creator.id, created_at=now_utc(), amount=body.amount, title="", day=body.day)
    _fill(e, body)
    db.add(e)
    db.flush()
    payers, shares = _apply(db, g, e, body, creator)
    names = _names(db, set(payers) | set(shares))
    how = f"paid by {', '.join(names[u] for u in payers)}, split with {len(shares)} {'person' if len(shares) == 1 else 'people'}"
    _log(db, g.id, creator.id, f"Added automatically (monthly): “{e.title}” {rupees(e.amount)} {how}" if automatic else f"{creator.name} added “{e.title}” {rupees(e.amount)} {how}")
    for u, amount in shares.items():
        if u != creator.id or automatic:
            notify(db, [u], "expense", f"{'Monthly expense' if automatic else 'New expense'} in “{g.name}”", f"{'Added automatically' if automatic else creator.name + ' added'} “{e.title}” {rupees(e.amount)}. Your share is {rupees(amount)}.", "expense")
    return e


@router.post("/groups/{gid}/expenses", status_code=201)
def add_expense(gid: int, body: ExpenseIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    g = _group(db, gid, user)
    e = _create_expense(db, g, user, body)
    if body.repeat_monthly:                                                 # the same expense again, on the same day of every following month
        db.add(GroupRecurring(group_id=gid, created_by=user.id, day_of_month=int(body.day[8:]), last_month=body.day[:7], body_json=body.model_dump_json(exclude={"repeat_monthly"}), created_at=now_utc()))
        _log(db, gid, user.id, f"{user.name} set “{e.title}” to repeat every month on day {int(body.day[8:])}")
    db.commit()
    return {"id": e.id}


def exshift(month: str) -> str:
    y, m = int(month[:4]), int(month[5:])
    return f"{y + (m // 12)}-{(m % 12) + 1:02d}"


def run_recurring(db: Session, g: ExpenseGroup) -> int:
    """Add the monthly expenses that fell due since the last time (one per missed month). One whose people have left, or whose adder has left, is stopped.
    Returns how many changes were made (expenses added or monthly expenses stopped), so the caller knows to commit."""
    today, made = date.today(), 0
    for r in db.scalars(select(GroupRecurring).where(GroupRecurring.group_id == g.id, GroupRecurring.active.is_(True)).order_by(GroupRecurring.id)):
        creator = db.get(User, r.created_by)
        active = set(db.scalars(select(ExpenseMember.user_id).where(ExpenseMember.group_id == g.id, ExpenseMember.status == "active")))
        body = ExpenseIn.model_validate_json(r.body_json)
        month = exshift(r.last_month)
        while month <= today.strftime("%Y-%m"):
            y, m = int(month[:4]), int(month[5:])
            day = date(y, m, min(r.day_of_month, calendar.monthrange(y, m)[1]))
            if day > today:
                break
            people = [p for p in body.participants if p.user_id in active]
            payers = [p for p in body.payers if p.user_id in active]
            changed = len(people) != len(body.participants) or len(payers) != len(body.payers)
            if r.created_by not in active or not people or (changed and (body.split_type in ("exact", "percent") or len(payers) != len(body.payers))):
                r.active = False
                _log(db, g.id, None, f"The monthly “{body.title}” stopped because someone in it left the group")
                made += 1
                break
            this = body.model_copy(update={"day": day.isoformat(), "participants": people, "payers": payers})
            _create_expense(db, g, creator, this, automatic=True)
            r.last_month = month
            made += 1
            month = exshift(month)
    return made


@router.delete("/groups/{gid}/recurring/{rid}", status_code=204)
def stop_recurring(gid: int, rid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    g = _group(db, gid, user)
    r = db.get(GroupRecurring, rid)
    if not r or r.group_id != gid or not r.active:
        raise HTTPException(404, "Not found")
    if r.created_by != user.id and _membership(db, gid, user.id).role != "admin":
        raise HTTPException(403, "Only the person who set it up, or an admin, can stop a monthly expense.")
    r.active = False
    _log(db, gid, user.id, f"{user.name} stopped the monthly “{json.loads(r.body_json)['title']}”")
    db.commit()


def _own_expense(db: Session, gid: int, eid: int, user: User) -> tuple[ExpenseGroup, GroupExpense]:
    g = _group(db, gid, user)
    e = db.get(GroupExpense, eid)
    if not e or e.group_id != gid or e.deleted:
        raise HTTPException(404, "Expense not found")
    admin = _membership(db, gid, user.id).role == "admin"
    if e.created_by != user.id and not admin:
        raise HTTPException(403, "Only the person who added an expense, or the group's admin, can change it.")
    return g, e


@router.put("/groups/{gid}/expenses/{eid}")
def edit_expense(gid: int, eid: int, body: ExpenseIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    g, e = _own_expense(db, gid, eid, user)
    old = f"“{e.title}” {rupees(e.amount)}"
    _fill(e, body)
    e.edited_at = now_utc()
    _apply(db, g, e, body, user)
    _log(db, gid, user.id, f"{user.name} changed {old} to “{e.title}” {rupees(e.amount)}")
    db.commit()
    return {"ok": True}


@router.delete("/groups/{gid}/expenses/{eid}", status_code=204)
def delete_expense(gid: int, eid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    g, e = _own_expense(db, gid, eid, user)
    e.deleted = True
    _log(db, gid, user.id, f"{user.name} deleted “{e.title}” {rupees(e.amount)}")
    db.commit()


# ---------------------------------------------------------------------------------- settling up
class SettleIn(BaseModel):
    from_user: int
    to_user: int
    amount: int = Field(gt=0, le=MAX_PAISE)
    method: str = Field(default="cash", pattern="^(cash|upi|other)$")
    note: str = Field(default="", max_length=200)


@router.post("/groups/{gid}/settlements", status_code=201)
def record_payment(gid: int, body: SettleIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """'A paid B', recorded by A or by B. The other person confirms it before it changes the balances."""
    g = _group(db, gid, user)
    if user.id not in (body.from_user, body.to_user) or body.from_user == body.to_user:
        raise HTTPException(422, "A payment is between you and one other member.")
    active = set(db.scalars(select(ExpenseMember.user_id).where(ExpenseMember.group_id == gid, ExpenseMember.status == "active")))
    if not {body.from_user, body.to_user} <= active:
        raise HTTPException(422, "Both people must be active members of the group.")
    s = GroupSettlement(group_id=gid, from_user=body.from_user, to_user=body.to_user, amount=body.amount, method=body.method, note=body.note.strip(), recorded_by=user.id, created_at=now_utc())
    db.add(s)
    other = body.to_user if user.id == body.from_user else body.from_user
    names = _names(db, [body.from_user, body.to_user])
    _log(db, gid, user.id, f"{user.name} recorded that {names[body.from_user]} paid {names[body.to_user]} {rupees(body.amount)} ({body.method})")
    notify(db, [other], "expense", f"Confirm a payment in “{g.name}”", f"{names[body.from_user]} paid {names[body.to_user]} {rupees(body.amount)} ({body.method}). Open Expenses to confirm.", "expense")
    db.commit()
    return {"id": s.id}


@router.post("/settlements/{sid}/{action}")
def decide_payment(sid: int, action: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """The other person confirms or rejects a recorded payment; the person who recorded it can cancel it."""
    if action not in ("confirm", "reject", "cancel"):
        raise HTTPException(404, "Not found")
    s = db.get(GroupSettlement, sid)
    if not s or _membership(db, s.group_id, user.id) is None or user.id not in (s.from_user, s.to_user):
        raise HTTPException(404, "Payment not found")
    if s.status != "pending":
        raise HTTPException(409, f"That payment was already {s.status}.")
    if action == "cancel":
        if s.recorded_by != user.id:
            raise HTTPException(403, "Only the person who recorded a payment can cancel it.")
        db.delete(s)
        db.commit()
        return {"ok": True}
    if s.recorded_by == user.id:
        raise HTTPException(403, "The other person has to confirm this payment.")
    s.status, s.decided_at = ("confirmed" if action == "confirm" else "rejected"), now_utc()
    names = _names(db, [s.from_user, s.to_user])
    _log(db, s.group_id, user.id, f"{user.name} {s.status} the {rupees(s.amount)} payment from {names[s.from_user]} to {names[s.to_user]}")
    notify(db, [s.recorded_by], "expense", f"Payment {s.status}", f"{user.name} {s.status} the {rupees(s.amount)} payment.", "expense")
    db.commit()
    return {"ok": True, "status": s.status}


# ---------------------------------------------------------------------------------- my own spending and budget
def _month_bounds(month: str) -> tuple[str, str, int]:
    y, m = int(month[:4]), int(month[5:])
    days = calendar.monthrange(y, m)[1]
    return f"{month}-01", f"{month}-{days:02d}", days


@router.get("/personal")
def personal(month: str | None = Query(None, pattern=MONTH), user: User = Depends(require_student), db: Session = Depends(get_db)):
    """One month: the budget, everything spent (own expenses and my share of group expenses), by category, and how much can still be spent a day."""
    month = month or date.today().strftime("%Y-%m")
    lo, hi, days = _month_bounds(month)
    items = [{"kind": "personal", "id": p.id, "title": p.title, "amount": p.amount, "category": p.category, "day": p.day, "note": p.note, "sort": (p.day, p.id)}
             for p in db.scalars(select(PersonalExpense).where(PersonalExpense.user_id == user.id, PersonalExpense.day >= lo, PersonalExpense.day <= hi))]
    rows = db.execute(select(GroupExpense, ExpenseShare, ExpenseGroup).join(ExpenseShare, ExpenseShare.expense_id == GroupExpense.id).join(ExpenseGroup, ExpenseGroup.id == GroupExpense.group_id)
                      .where(ExpenseShare.user_id == user.id, GroupExpense.deleted.is_(False), GroupExpense.day >= lo, GroupExpense.day <= hi)).all()
    items += [{"kind": "group", "id": e.id, "title": e.title, "amount": s.amount, "category": e.category, "day": e.day, "note": e.note, "group_id": g.id, "group": g.name, "total": e.amount, "sort": (e.day, e.id)} for e, s, g in rows]
    items.sort(key=lambda i: i["sort"], reverse=True)
    for i in items:
        del i["sort"]
    spent = sum(i["amount"] for i in items)
    cats: dict[str, int] = {}
    for i in items:
        cats[i["category"]] = cats.get(i["category"], 0) + i["amount"]
    b = db.get(ExpenseBudget, (user.id, month))
    today = date.today()
    elapsed = days if month < today.strftime("%Y-%m") else (today.day if month == today.strftime("%Y-%m") else 0)
    left = days - elapsed if month == today.strftime("%Y-%m") else (0 if month < today.strftime("%Y-%m") else days)
    insight = {"days_left": left, "projected": round(spent / elapsed * days) if elapsed and month == today.strftime("%Y-%m") else None,
               "daily_allowance": max(0, (b.amount - spent) // max(left, 1)) if b and left else None}
    return {"month": month, "budget": b.amount if b else None, "spent": spent, "own": sum(i["amount"] for i in items if i["kind"] == "personal"), "group_share": sum(i["amount"] for i in items if i["kind"] == "group"),
            "categories": dict(sorted(cats.items(), key=lambda kv: -kv[1])), "items": items, "insight": insight, "category_names": CATEGORIES}


class BudgetIn(BaseModel):
    month: str = Field(pattern=MONTH)
    amount: int = Field(gt=0, le=MAX_PAISE)


@router.put("/personal/budget")
def set_budget(body: BudgetIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    b = db.get(ExpenseBudget, (user.id, body.month))
    if b:
        b.amount = body.amount
    else:
        db.add(ExpenseBudget(user_id=user.id, month=body.month, amount=body.amount))
    db.commit()
    return {"ok": True}


class PersonalIn(BaseModel):
    title: NonBlank = Field(min_length=1, max_length=120)
    amount: int = Field(gt=0, le=MAX_PAISE)
    category: str = Field(default="Miscellaneous", max_length=30)
    day: str = Field(pattern=ISO_DAY)
    note: str = Field(default="", max_length=300)


@router.post("/personal/expenses", status_code=201)
def add_personal(body: PersonalIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    p = PersonalExpense(user_id=user.id, title=body.title.strip(), amount=body.amount, category=body.category if body.category in CATEGORIES else "Miscellaneous", day=_check_day(body.day), note=body.note.strip(), created_at=now_utc())
    db.add(p)
    db.commit()
    return {"id": p.id}


@router.delete("/personal/expenses/{pid}", status_code=204)
def delete_personal(pid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    p = db.get(PersonalExpense, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Expense not found")
    db.delete(p)
    db.commit()


@router.delete("/personal/expenses", status_code=204)
def clear_personal(month: str = Query(pattern=MONTH), user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Remove the student's own expenses of one month (shared expenses stay: they belong to the group)."""
    lo, hi, _ = _month_bounds(month)
    for p in db.scalars(select(PersonalExpense).where(PersonalExpense.user_id == user.id, PersonalExpense.day >= lo, PersonalExpense.day <= hi)):
        db.delete(p)
    db.commit()
