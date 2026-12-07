"""Exams + results, events, leave requests, lesson plans (syllabus progress), personal to-dos."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ._common import utcnow


def _now():
    return utcnow().replace(tzinfo=None)


# ------------------------------------------------------------------ exams
class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))          # e.g. "Unit Test 1"
    subject: Mapped[str] = mapped_column(String(120))
    exam_date: Mapped[str] = mapped_column(String(10), index=True)   # YYYY-MM-DD
    start: Mapped[str] = mapped_column(String(5))
    end: Mapped[str] = mapped_column(String(5))
    room: Mapped[str | None] = mapped_column(String(64))
    max_marks: Mapped[int] = mapped_column(Integer, default=100)
    min_marks: Mapped[int] = mapped_column(Integer, default=35)
    audience_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ExamRecipient(Base):
    __tablename__ = "exam_recipients"

    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)


class ExamResult(Base):
    __tablename__ = "exam_results"

    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    marks: Mapped[float | None] = mapped_column(Float)
    absent: Mapped[bool] = mapped_column(Boolean, default=False)


# ----------------------------------------------------------------- events
class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(16), default="event")   # event | meeting | holiday
    start_date: Mapped[str] = mapped_column(String(10), index=True)
    end_date: Mapped[str] = mapped_column(String(10))
    start_time: Mapped[str | None] = mapped_column(String(5))
    end_time: Mapped[str | None] = mapped_column(String(5))
    location: Mapped[str | None] = mapped_column(String(120))
    audience_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class EventRecipient(Base):
    __tablename__ = "event_recipients"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)


# ----------------------------------------------------------------- leaves
class LeaveRequest(Base):
    """A student's leave request, decided by their mentor teacher."""
    __tablename__ = "leave_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))            # Medical | Casual | Emergency | Other
    from_date: Mapped[str] = mapped_column(String(10))
    to_date: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)   # pending (with the mentor) | verified (mentor checked it, waiting for the HOD) | approved | declined
    decision_note: Mapped[str | None] = mapped_column(String(300))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    mentor_note: Mapped[str | None] = mapped_column(String(300))                     # what the mentor wrote when verifying a leave the HOD approves
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    decided_by: Mapped[int | None] = mapped_column(Integer)                           # who gave the final answer (the mentor or the HOD)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    files: Mapped[list["LeaveFile"]] = relationship(order_by="LeaveFile.id", cascade="all, delete-orphan", passive_deletes=True)


class LeaveFile(Base):
    """A document with a leave request: the student's proof (medical certificate, letter) or a file the mentor or HOD added to their answer."""
    __tablename__ = "leave_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    leave_id: Mapped[int] = mapped_column(ForeignKey("leave_requests.id", ondelete="CASCADE"), index=True)
    uploader_id: Mapped[int | None] = mapped_column(Integer)
    added_as: Mapped[str] = mapped_column(String(8), default="student")             # student | mentor | hod
    stored_name: Mapped[str] = mapped_column(String(80))
    original_name: Mapped[str] = mapped_column(String(200))
    size: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


# ------------------------------------------------------------ lesson plans
class LessonPlan(Base):
    """Syllabus / lesson-plan item for a class, with a progress percentage the teacher keeps updated."""
    __tablename__ = "lesson_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(200))
    class_label: Mapped[str] = mapped_column(String(80), default="")
    progress: Mapped[int] = mapped_column(Integer, default=0)       # 0-100
    audience_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class LessonPlanRecipient(Base):
    __tablename__ = "lesson_plan_recipients"

    plan_id: Mapped[int] = mapped_column(ForeignKey("lesson_plans.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)


# ------------------------------------------------------------------- todos
class Todo(Base):
    __tablename__ = "todos"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[str | None] = mapped_column(String(10))
    due_time: Mapped[str | None] = mapped_column(String(5))
    status: Mapped[str] = mapped_column(String(12), default="todo")  # todo | inprogress | done
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
