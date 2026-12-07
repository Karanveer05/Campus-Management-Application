"""Forms and quizzes: built by a teacher, sent to a filtered group of students, answered (with file uploads) and collected for download."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


class Form(Base):
    __tablename__ = "forms"

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    subject: Mapped[str] = mapped_column(String(120), default="")
    kind: Mapped[str] = mapped_column(String(12), default="form")                   # form | quiz (marks, graded) | feedback (ratings, can be anonymous) | submission (files) | survey (results can be shown)
    anonymous: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))   # feedback: the teacher sees who submitted, never who answered what
    status: Mapped[str] = mapped_column(String(10), default="draft", index=True)    # draft | published | closed (closed by hand; a deadline that passed closes it too)
    compulsory: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))   # students must fill it: shown in their To-Do, reminded, listed when pending
    opens_at: Mapped[datetime | None] = mapped_column(DateTime)
    closes_at: Mapped[datetime | None] = mapped_column(DateTime)
    time_limit_min: Mapped[int | None] = mapped_column(Integer)                     # a timer for a quiz, counted from the moment the student starts
    max_attempts: Mapped[int] = mapped_column(Integer, default=1)
    keep_attempt: Mapped[str] = mapped_column(String(5), default="best")           # best | last, when there are several attempts
    show_results: Mapped[str] = mapped_column(String(12), default="never")         # never | after_submit | after_close
    allow_edit: Mapped[bool] = mapped_column(Boolean, default=False)                # students may change their answers until the deadline
    audience_json: Mapped[str] = mapped_column(Text, default="[]")                  # the filters it was sent with (a list: more can be added later)
    last_reminded_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime)


class FormQuestion(Base):
    __tablename__ = "form_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    form_id: Mapped[int] = mapped_column(ForeignKey("forms.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    qtype: Mapped[str] = mapped_column(String(12))        # short | paragraph | single | multi | dropdown | number | date | yesno | scale | file
    text: Mapped[str] = mapped_column(String(1000))
    help: Mapped[str] = mapped_column(String(500), default="")
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    marks: Mapped[float] = mapped_column(Float, default=0)
    config_json: Mapped[str] = mapped_column(Text, default="{}")    # options, correct answers, scale range, number range, file types and limits


class FormRecipient(Base):
    """A student the form was sent to (decided when it is sent, so a later change of class does not change who got it)."""
    __tablename__ = "form_recipients"
    __table_args__ = (UniqueConstraint("form_id", "student_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    form_id: Mapped[int] = mapped_column(ForeignKey("forms.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    reminded_day: Mapped[bool] = mapped_column(Boolean, default=False)             # the reminder one day before it closes
    reminded_hour: Mapped[bool] = mapped_column(Boolean, default=False)            # the reminder an hour before it closes
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FormResponse(Base):
    __tablename__ = "form_responses"

    id: Mapped[int] = mapped_column(primary_key=True)
    form_id: Mapped[int] = mapped_column(ForeignKey("forms.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(10), default="inprogress")          # inprogress | submitted
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    timed_out: Mapped[bool] = mapped_column(Boolean, default=False)                  # submitted after the timer ran out (the saved draft was used)
    answers_json: Mapped[str] = mapped_column(Text, default="{}")                    # {question id: answer}
    marks_json: Mapped[str] = mapped_column(Text, default="{}")                      # {question id: marks given}, automatic or by the teacher
    score: Mapped[float | None] = mapped_column(Float)
    max_score: Mapped[float] = mapped_column(Float, default=0)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)              # a text answer is waiting for the teacher's marks
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FormFile(Base):
    __tablename__ = "form_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    response_id: Mapped[int] = mapped_column(ForeignKey("form_responses.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(Integer, index=True)
    stored_name: Mapped[str] = mapped_column(String(80))
    original_name: Mapped[str] = mapped_column(String(200))
    size: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
