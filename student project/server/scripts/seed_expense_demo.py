"""Demo groups for the Expenses page, so every part of it can be tried out.

    cd server
    python -m scripts.seed_expense_demo                         # adds the demo classmates and groups for every student named Karanveer
    python -m scripts.seed_expense_demo you@example.com         # ... or for the student with this e-mail
    python -m scripts.seed_expense_demo --reset                 # removes the demo groups and classmates first, then makes them again
    python -m scripts.seed_expense_demo --remove                # removes the demo groups and classmates and stops

Demo classmates use the e-mail domain @campus365.demo (password Demo@1234), like the other demo accounts. The groups: a hostel room (rent, bills, a payment
waiting for you to confirm), a Manali trip (exact, percentage and share splits, two people paying one bill), a project team (settled up) and an invitation to accept.
Dates are relative to today."""
import sys
from datetime import datetime, timedelta

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import (ExpenseGroup, ExpenseMember, ExpensePayer, ExpenseShare, GroupActivity, GroupExpense, GroupSettlement, StudentProfile, User)
from app.security import hash_password
from app.services import splitwise as sw
from app.services.migrate import ensure_columns
from app.services.notify import notify

DOMAIN = "@campus365.demo"
CLASSMATES = [("Riya Sharma", "riya"), ("Aman Verma", "aman"), ("Simran Kaur", "simran"), ("Harpreet Gill", "harpreet")]
GROUP_NAMES = ["Hostel Room 204", "Manali Trip", "DAA Project Team", "Birthday Party"]
NOW = datetime.utcnow().replace(microsecond=0)


def rs(r: float) -> int:
    return int(round(r * 100))


def money(p: int) -> str:
    return f"₹{p / 100:,.2f}".replace(".00", "")


def when(days_ago: int, hhmm: str) -> datetime:
    d = (NOW - timedelta(days=days_ago)).replace(hour=int(hhmm[:2]), minute=int(hhmm[3:]), second=0)
    return d


def ensure_classmates(db) -> dict[str, User]:
    out = {}
    for i, (name, key) in enumerate(CLASSMATES):
        email = f"{key}.demo{DOMAIN}"
        u = db.scalar(select(User).where(User.email == email))
        if not u:
            u = User(email=email, password_hash=hash_password("Demo@1234"), role="student", name=name)
            u.student = StudentProfile(roll_number=str(9101 + i), crn=f"DEMO{9101 + i}", urn=f"DEMOU{9101 + i}", year=1, branch="CSE", section="A", subsection="A1", semester=1)
            db.add(u)
            db.flush()
        out[key] = u
    return out


def log(db, g, user, text, at):
    db.add(GroupActivity(group_id=g.id, user_id=user.id, text=text, created_at=at))


def make_group(db, name, emoji, creator, members, days_ago):
    g = ExpenseGroup(name=name, emoji=emoji, created_by=creator.id, created_at=when(days_ago, "10:00"))
    db.add(g)
    db.flush()
    for u in members:
        db.add(ExpenseMember(group_id=g.id, user_id=u.id, status="active", role="admin" if u.id == creator.id else "member", invited_by=creator.id, created_at=when(days_ago, "10:00")))
    log(db, g, creator, f"{creator.name} created the group", when(days_ago, "10:00"))
    return g


def add_expense(db, g, by, title, amount, cat, days_ago, time, payers, split="equal", entries=None, note="", people=None):
    """amount and payers in rupees; entries: {user: value} (rupees for 'exact', percent for 'percent', shares for 'shares'); people: who shares an equal split."""
    total = rs(amount)
    pay = {u.id: rs(a) for u, a in payers.items()}
    if split == "equal":
        e_in = {u.id: 0 for u in people}
    else:
        e_in = {u.id: (rs(v) if split == "exact" else v) for u, v in entries.items()}
    shares = sw.split_amount(total, split, e_in)
    sw.check_payers(total, pay)
    at = when(days_ago, time)
    e = GroupExpense(group_id=g.id, title=title, amount=total, category=cat, day=at.date().isoformat(), time=time, note=note, split_type=split, created_by=by.id, created_at=at)
    db.add(e)
    db.flush()
    db.add_all(ExpensePayer(expense_id=e.id, user_id=u, amount=a) for u, a in pay.items())
    db.add_all(ExpenseShare(expense_id=e.id, user_id=u, amount=a, value=e_in[u]) for u, a in shares.items())
    names = {u.id: u.name for u in list(payers) + list((entries or {}).keys()) + list(people or [])}
    log(db, g, by, f"{by.name} added “{title}” {money(total)} paid by {', '.join(names[u] for u in pay)}, split with {len(shares)} people", at)


def settle(db, g, frm, to, amount, method, status, days_ago, by, note=""):
    at = when(days_ago, "19:30")
    db.add(GroupSettlement(group_id=g.id, from_user=frm.id, to_user=to.id, amount=rs(amount), method=method, note=note, recorded_by=by.id, status=status, created_at=at,
                           decided_at=at + timedelta(minutes=20) if status != "pending" else None))
    log(db, g, by, f"{by.name} recorded that {frm.name} paid {to.name} {money(rs(amount))} ({method})", at)
    if status == "confirmed":
        other = to if by.id == frm.id else frm
        log(db, g, other, f"{other.name} confirmed the {money(rs(amount))} payment from {frm.name} to {to.name}", at + timedelta(minutes=20))


def reset(db):
    for g in db.scalars(select(ExpenseGroup).where(ExpenseGroup.name.in_(GROUP_NAMES))).all():
        db.delete(g)
    db.flush()
    n = db.query(User).filter(User.email.like(f"%.demo{DOMAIN}")).delete(synchronize_session=False)
    db.commit()
    print(f"removed the demo groups and {n} demo classmates")


def seed_for(db, me, c):
    riya, aman, simran, harp = c["riya"], c["aman"], c["simran"], c["harpreet"]

    # ---- 1. a hostel room: rent, bills, a payment waiting for you
    g = make_group(db, "Hostel Room 204", "🏠", aman, [aman, me, harp], 20)
    add_expense(db, g, aman, "Room rent (October)", 6000, "Rent", 18, "10:30", {aman: 6000}, people=[aman, me, harp], note="Paid to the warden’s office, receipt with Aman")
    add_expense(db, g, me, "Water cans (4)", 180, "Utilities", 15, "18:45", {me: 180}, people=[aman, me, harp])
    add_expense(db, g, harp, "Electricity bill", 1260, "Utilities", 12, "20:10", {harp: 1260}, people=[aman, me, harp], note="Meter reading 4521 to 4690")
    add_expense(db, g, aman, "Groceries: Maggi, milk, eggs", 730, "Groceries", 9, "17:20", {aman: 730}, "shares", {aman: 2, me: 1, harp: 1}, note="Aman eats double, so he has 2 shares")
    add_expense(db, g, me, "Wi-Fi recharge", 999, "Utilities", 6, "21:00", {me: 999}, people=[aman, me, harp])
    add_expense(db, g, harp, "Late night biryani", 820, "Food", 3, "23:10", {me: 500, harp: 320}, "exact", {aman: 320, me: 300, harp: 200}, note="Two of us paid: me 500 and Harpreet 320. Everyone owes what they ordered")
    settle(db, g, harp, aman, 1500, "upi", "confirmed", 8, harp, "PhonePe")
    settle(db, g, aman, me, 500, "cash", "pending", 1, aman, "Gave cash after class: please confirm")
    notify(db, [me.id], "expense", "Confirm a payment in “Hostel Room 204”", f"{aman.name} paid {me.name} ₹500 (cash). Open Expenses to confirm.", "expense")

    # ---- 2. a trip: exact, percentage and share splits, a bill paid by two people
    g = make_group(db, "Manali Trip", "✈️", me, [me, riya, simran, harp], 14)
    add_expense(db, g, me, "Volvo bus tickets", 4800, "Trip", 13, "09:15", {me: 4800}, people=[me, riya, simran, harp], note="Chandigarh to Manali, return included")
    add_expense(db, g, riya, "Hotel (2 nights)", 9000, "Trip", 11, "20:00", {riya: 5000, simran: 4000}, people=[me, riya, simran, harp], note="Riya paid 5000 and Simran 4000. Booked on the app")
    add_expense(db, g, harp, "Dinner at Mall Road", 2150, "Food", 11, "21:40", {harp: 2150}, "percent", {me: 30, riya: 20, simran: 30, harp: 20}, note="Split by who ate more: 30 / 20 / 30 / 20")
    add_expense(db, g, me, "Cab to Solang Valley", 3000, "Transport", 10, "08:30", {me: 3000}, "shares", {me: 1, riya: 1, simran: 1}, note="Harpreet stayed back, so only 3 share it")
    add_expense(db, g, simran, "Paragliding", 1800, "Entertainment", 10, "13:20", {simran: 1800}, "exact", {riya: 900, simran: 900}, note="Only Riya and Simran went")
    add_expense(db, g, me, "Snacks and chai", 640, "Food", 9, "16:05", {me: 640}, people=[me, riya, simran, harp])
    settle(db, g, riya, me, 1000, "upi", "confirmed", 5, riya, "GPay")
    settle(db, g, harp, simran, 500, "cash", "pending", 2, harp, "Gave her cash on the bus")

    # ---- 3. a project team that is nearly settled up
    g = make_group(db, "DAA Project Team", "🎓", simran, [simran, me, riya], 10)
    add_expense(db, g, me, "Printouts and spiral binding", 240, "Stationery", 9, "11:30", {me: 240}, people=[simran, me, riya], note="Report: 40 pages x 3 copies")
    add_expense(db, g, simran, "Chart paper and markers", 180, "Stationery", 8, "15:10", {simran: 180}, people=[simran, me, riya])
    settle(db, g, riya, me, 80, "cash", "confirmed", 6, riya)

    # ---- 4. an invitation waiting for you
    g = ExpenseGroup(name="Birthday Party", emoji="🍕", created_by=harp.id, created_at=when(1, "12:00"))
    db.add(g)
    db.flush()
    db.add(ExpenseMember(group_id=g.id, user_id=harp.id, status="active", role="admin", created_at=when(1, "12:00")))
    db.add(ExpenseMember(group_id=g.id, user_id=me.id, status="invited", invited_by=harp.id, created_at=when(1, "12:00")))
    log(db, g, harp, f"{harp.name} created the group", when(1, "12:00"))
    log(db, g, harp, f"{harp.name} invited {me.name}", when(1, "12:00"))
    notify(db, [me.id], "expense", f"{harp.name} invited you to “Birthday Party”", "Accept to share expenses with this group.", "expense")


def main():
    Base.metadata.create_all(engine)
    ensure_columns(engine, Base.metadata)
    db = SessionLocal()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--reset" in sys.argv or "--remove" in sys.argv:
        reset(db)
    if "--remove" in sys.argv:
        return
    if args:
        mine = db.scalars(select(User).where(User.email == args[0], User.role == "student")).all()
    else:
        mine = [u for u in db.scalars(select(User).where(User.role == "student")) if u.name.lower().startswith("karanveer")]
    if not mine:
        print("No student found. Sign up first, or pass the student's e-mail: python -m scripts.seed_expense_demo you@example.com")
        return
    if db.scalar(select(ExpenseGroup.id).where(ExpenseGroup.name.in_(GROUP_NAMES))):
        print("Demo groups are already there. Use --reset to rebuild them.")
        return
    c = ensure_classmates(db)
    for me in mine:
        seed_for(db, me, c)
    db.commit()
    print("Demo groups added for: " + ", ".join(f"{u.name} <{u.email}>" for u in mine))
    print("Open Expenses > Groups. Demo classmates sign in with password Demo@1234, e.g. aman.demo@campus365.demo")


if __name__ == "__main__":
    main()
