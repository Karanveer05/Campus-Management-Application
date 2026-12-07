"""Weekly timetable slots."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ._common import utcnow


class TimetableEntry(Base):
    """One slot of a teacher's or student's weekly timetable (owner = the user who saved it)."""
    __tablename__ = "timetable_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[int] = mapped_column(Integer)  # 0 = Monday ... 6 = Sunday
    start: Mapped[str] = mapped_column(String(5))  # "HH:MM" 24h
    end: Mapped[str] = mapped_column(String(5))
    subject: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(12), default="lecture")  # lecture | lab | break | free
    room: Mapped[str | None] = mapped_column(String(64))
    teacher_name: Mapped[str | None] = mapped_column(String(120))  # used on student timetables
    class_label: Mapped[str | None] = mapped_column(String(80))  # e.g. "CSE 3rd Year, Section A" on teacher timetables
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default=text("'manual'"))   # manual | college (imported from the college website)
    import_id: Mapped[int | None] = mapped_column(Integer)                                              # which import wrote it


class TimetableImport(Base):
    """One version of a department's timetable read from the college website, waiting for a teacher or already applied."""
    __tablename__ = "timetable_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    dept: Mapped[str] = mapped_column(String(8), index=True)
    session: Mapped[str] = mapped_column(String(40))                                 # "July-Dec 2026"
    wef: Mapped[str] = mapped_column(String(10))                                     # "2026-08-19": effective from
    url: Mapped[str] = mapped_column(String(500))
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)   # pending | applied | dismissed | superseded
    auto_applied: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime)
    applied_by: Mapped[int | None] = mapped_column(Integer)
    data_json: Mapped[str] = mapped_column(Text, default="")                         # the parsed groups, so applying never needs the website again
    summary_json: Mapped[str] = mapped_column(Text, default="{}")


class SourceCheck(Base):
    """When we last looked at a college page, and whether it worked."""
    __tablename__ = "source_checks"

    source_key: Mapped[str] = mapped_column(String(40), primary_key=True)           # "timetable:CSE"
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_hash: Mapped[str | None] = mapped_column(String(64))
    last_error: Mapped[str | None] = mapped_column(Text)
