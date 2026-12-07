"""Gym Planner: each student's body and diet answers, the clock slots chosen for gym and meals, and what they tick off, weigh and lift."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


class FitnessProfile(Base):
    __tablename__ = "fitness_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    data_json: Mapped[str] = mapped_column(Text, default="{}")             # the questionnaire answers (see services/fitness.py PROFILE_FIELDS)
    calorie_adjust: Mapped[int] = mapped_column(Integer, default=0)       # kcal a day added or taken off by the weekly review
    last_review: Mapped[str | None] = mapped_column(String(10))           # the day the weekly review last ran
    diet_seed: Mapped[int] = mapped_column(Integer, default=0)            # "shuffle meals" bumps this
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FitnessSlot(Base):
    """The clock time chosen for the gym session or one meal on one day, found in the student's free time."""
    __tablename__ = "fitness_slots"
    __table_args__ = (UniqueConstraint("user_id", "day", "key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[str] = mapped_column(String(10), index=True)               # YYYY-MM-DD
    key: Mapped[str] = mapped_column(String(24))                           # gym | breakfast | lunch | pre | post | snack | dinner
    start: Mapped[str | None] = mapped_column(String(5))                   # None: nothing was free
    end: Mapped[str | None] = mapped_column(String(5))
    note: Mapped[str] = mapped_column(String(300), default="")             # why it is there or what clashes
    reminded: Mapped[bool] = mapped_column(Boolean, default=False)


class FitnessLog(Base):
    """Ticks, weigh-ins, lifts and swaps. One row per (day, kind, key)."""
    __tablename__ = "fitness_logs"
    __table_args__ = (UniqueConstraint("user_id", "day", "kind", "key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[str] = mapped_column(String(10), index=True)
    kind: Mapped[str] = mapped_column(String(12))                          # done | water | weight | waist | lift | swap | adjust
    key: Mapped[str] = mapped_column(String(40), default="")
    value: Mapped[float] = mapped_column(Float, default=0)
    extra_json: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
