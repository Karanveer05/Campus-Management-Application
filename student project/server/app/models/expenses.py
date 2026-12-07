"""Expenses: each student's own spending and monthly budget, and groups of students that split shared costs. All money is whole paise (1 rupee = 100 paise)."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


class PersonalExpense(Base):
    __tablename__ = "personal_expenses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    amount: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(30), default="Miscellaneous")
    day: Mapped[str] = mapped_column(String(10), index=True)
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ExpenseBudget(Base):
    __tablename__ = "expense_budgets"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)         # YYYY-MM
    amount: Mapped[int] = mapped_column(Integer)


class ExpenseGroup(Base):
    __tablename__ = "expense_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    emoji: Mapped[str] = mapped_column(String(8), default="👥")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ExpenseMember(Base):
    __tablename__ = "expense_members"
    __table_args__ = (UniqueConstraint("group_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("expense_groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(8), default="invited")        # invited | active | left
    role: Mapped[str] = mapped_column(String(8), default="member")           # admin | member
    invited_by: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class GroupExpense(Base):
    __tablename__ = "group_expenses"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("expense_groups.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    amount: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(30), default="Miscellaneous")
    day: Mapped[str] = mapped_column(String(10), index=True)                 # when it was spent
    time: Mapped[str] = mapped_column(String(5), default="")
    note: Mapped[str] = mapped_column(String(500), default="")
    split_type: Mapped[str] = mapped_column(String(8), default="equal")      # equal | exact | percent | shares
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    receipt_file: Mapped[str] = mapped_column(String(80), default="", server_default=text("''"))     # a photo or PDF of the bill, stored under a random name
    receipt_name: Mapped[str] = mapped_column(String(200), default="", server_default=text("''"))


class ExpensePayer(Base):
    """Who paid the bill, and how much each (one row for one payer, more when several paid part of it)."""
    __tablename__ = "expense_payers"

    id: Mapped[int] = mapped_column(primary_key=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("group_expenses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(Integer)


class ExpenseShare(Base):
    """What each person owes for the expense. `value` is what was typed (percent, shares or exact paise); `amount` is the result in paise."""
    __tablename__ = "expense_shares"

    id: Mapped[int] = mapped_column(primary_key=True)
    expense_id: Mapped[int] = mapped_column(ForeignKey("group_expenses.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    value: Mapped[float] = mapped_column(Float, default=0)


class GroupSettlement(Base):
    """'A paid B': recorded by one of the two and confirmed by the other. Only confirmed ones change the balances."""
    __tablename__ = "group_settlements"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("expense_groups.id", ondelete="CASCADE"), index=True)
    from_user: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))   # who paid
    to_user: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))     # who received
    amount: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(8), default="cash")                       # cash | upi | other
    note: Mapped[str] = mapped_column(String(200), default="")
    recorded_by: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="pending")                   # pending | confirmed | rejected
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)


class GroupActivity(Base):
    """The group's history: who added, changed or deleted what, and when."""
    __tablename__ = "group_activity"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("expense_groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ExpenseUpi(Base):
    """A student's UPI address, shown to the other members of their groups so they can pay."""
    __tablename__ = "expense_upi"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    upi_id: Mapped[str] = mapped_column(String(60))


class GroupRecurring(Base):
    """An expense that repeats every month (rent, Wi-Fi): the next one is added by itself on its day of the month."""
    __tablename__ = "group_recurring"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("expense_groups.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day_of_month: Mapped[int] = mapped_column(Integer)
    last_month: Mapped[str] = mapped_column(String(7))                       # the last month an expense was made for (YYYY-MM)
    body_json: Mapped[str] = mapped_column(Text)                             # the expense as it was entered (people, payers, split)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
