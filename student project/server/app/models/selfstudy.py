"""Self study: books the quiz and the 'ask about a topic' box read from, each student's study plan and chosen time slots, and the daily quiz."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


class Book(Base):
    """A book (PDF) added for a subject. Shared with the subject's department when a teacher added it, private when a student did."""
    __tablename__ = "study_books"

    id: Mapped[int] = mapped_column(primary_key=True)
    dept: Mapped[str] = mapped_column(String(8), index=True)
    subject: Mapped[str] = mapped_column(String(160))                    # the course title as the person chose it ("Design and Analysis of Algorithms")
    subject_key: Mapped[str] = mapped_column(String(160), index=True)    # that title reduced for matching (no spaces, no plural s)
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(200), default="")
    file_id: Mapped[int | None] = mapped_column(Integer, index=True)       # the Notes & Files upload this book was made from
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)   # None: fetched from a free source named in the syllabus
    source_url: Mapped[str] = mapped_column(String(600), default="")
    private: Mapped[bool] = mapped_column(Boolean, default=False)       # True: only the uploader sees it
    status: Mapped[str] = mapped_column(String(12), default="processing")   # processing | ready | failed
    note: Mapped[str] = mapped_column(String(300), default="")
    pages: Mapped[int] = mapped_column(Integer, default=0)
    passages: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BookPassage(Base):
    __tablename__ = "study_passages"

    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("study_books.id", ondelete="CASCADE"), index=True)
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class StudySettings(Base):
    """How much a student can study and when."""
    __tablename__ = "study_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    hours_per_day: Mapped[float] = mapped_column(Float, default=3.0)
    window_start: Mapped[str] = mapped_column(String(5), default="17:00")      # on class days
    window_end: Mapped[str] = mapped_column(String(5), default="22:00")
    weekend_start: Mapped[str] = mapped_column(String(5), default="09:00")
    weekend_end: Mapped[str] = mapped_column(String(5), default="21:00")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class StudyExam(Base):
    """One exam of one subject the student is preparing for (MST 1, MST 2, final): its date and which units it covers."""
    __tablename__ = "study_exams"
    __table_args__ = (UniqueConstraint("user_id", "subject_key", "kind", name="uq_study_exam"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(String(160))
    subject_key: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(8))                         # mst1 | mst2 | final
    exam_date: Mapped[str] = mapped_column(String(10))                   # YYYY-MM-DD
    units_json: Mapped[str] = mapped_column(Text, default="[]")          # unit numbers it covers


class StudyBlock(Base):
    """A piece of studying: one topic, some hours, on one day. It gets a clock time when the student picks a free slot for it."""
    __tablename__ = "study_blocks"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(String(160))
    subject_key: Mapped[str] = mapped_column(String(160), index=True)
    exam_kind: Mapped[str] = mapped_column(String(8))
    exam_date: Mapped[str] = mapped_column(String(10))
    unit_no: Mapped[int] = mapped_column(Integer, default=0)
    topic: Mapped[str] = mapped_column(String(300))
    revision: Mapped[bool] = mapped_column(Boolean, default=False)
    day: Mapped[str] = mapped_column(String(10), index=True)             # the day it is planned for
    hours: Mapped[float] = mapped_column(Float)
    start: Mapped[str | None] = mapped_column(String(5))                 # chosen slot (None: not chosen yet)
    end: Mapped[str | None] = mapped_column(String(5))
    status: Mapped[str] = mapped_column(String(8), default="planned")   # planned | done | skipped


class QuizAttempt(Base):
    """One quiz of one subject for one student. The student can take as many as they like in a day."""
    __tablename__ = "study_quizzes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(String(160))
    subject_key: Mapped[str] = mapped_column(String(160), index=True)
    day: Mapped[str] = mapped_column(String(10), index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)             # the 1st, 2nd... quiz of that subject that day
    scope_json: Mapped[str] = mapped_column(Text, default="{}")         # which units of the syllabus the questions come from
    questions_json: Mapped[str] = mapped_column(Text)                    # with the answers: never sent to the student before they submit
    answers_json: Mapped[str] = mapped_column(Text, default="[]")
    score: Mapped[int | None] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer, default=0)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class StudyRoutine(Base):
    """The days of the week and the clock time at which a student studies one subject, and for how long. The plan puts its topics into these sessions."""
    __tablename__ = "study_routines"
    __table_args__ = (UniqueConstraint("user_id", "subject_key", name="uq_study_routine"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject_key: Mapped[str] = mapped_column(String(160))
    days_json: Mapped[str] = mapped_column(Text, default="[]")           # weekdays, Monday = 0
    start: Mapped[str] = mapped_column(String(5), default="17:00")
    hours: Mapped[float] = mapped_column(Float, default=1.0)


class PyqPaper(Base):
    """A previous year question paper of a subject. Shared with the department when a teacher (or a student who chose to share) added it, otherwise private."""
    __tablename__ = "study_pyq_papers"

    id: Mapped[int] = mapped_column(primary_key=True)
    dept: Mapped[str] = mapped_column(String(8), index=True)
    subject: Mapped[str] = mapped_column(String(160))
    subject_key: Mapped[str] = mapped_column(String(160), index=True)
    title: Mapped[str] = mapped_column(String(200))
    exam: Mapped[str] = mapped_column(String(8), default="other")       # mst1 | mst2 | final | other
    year: Mapped[int | None] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(200), default="")
    file_id: Mapped[int | None] = mapped_column(Integer, index=True)       # the Notes & Files upload this paper was made from
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    private: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(12), default="processing")   # processing | ready | failed
    note: Mapped[str] = mapped_column(String(300), default="")
    questions: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PyqQuestion(Base):
    __tablename__ = "study_pyq_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("study_pyq_papers.id", ondelete="CASCADE"), index=True)
    no: Mapped[str] = mapped_column(String(16))
    section: Mapped[str] = mapped_column(String(8), default="")
    text: Mapped[str] = mapped_column(Text)
    marks: Mapped[int | None] = mapped_column(Integer)


class UserFile(Base):
    """A file a student keeps in Notes & Files. Notes and assignments become study material, a PYQ becomes a previous paper; the rest is only stored."""
    __tablename__ = "user_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(160), default="Other")    # a syllabus course title, or "Other"
    subject_key: Mapped[str] = mapped_column(String(160), default="", index=True)
    kind: Mapped[str] = mapped_column(String(12), default="notes")        # notes | pyq | assignment | lab | syllabus
    original_name: Mapped[str] = mapped_column(String(200))
    stored_name: Mapped[str] = mapped_column(String(80))
    content_type: Mapped[str] = mapped_column(String(120), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)          # classmates' Self Study may use it too
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
