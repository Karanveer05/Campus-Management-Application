"""Attendance totals and history."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ._common import utcnow


class AttendanceRecord(Base):
    """Running totals per (teacher, student, subject). A student only ever reads their own rows."""
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("teacher_id", "student_id", "subject", name="uq_attendance"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(String(120))
    attended: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: utcnow().replace(tzinfo=None))


class AttendanceLog(Base):
    """History: one row per class taken or import applied (feeds 'attendance history')."""
    __tablename__ = "attendance_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(String(120))
    on_date: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    present: Mapped[bool | None] = mapped_column(Boolean)  # None for bulk imports
    source: Mapped[str] = mapped_column(String(12))  # "mark" | "import"
    status: Mapped[str] = mapped_column(String(10), default="present", server_default=text("'present'"))  # present | absent | late | halfday
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: utcnow().replace(tzinfo=None))
