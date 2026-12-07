"""The college's published syllabus: one row per course, plus the import records the teachers review."""
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


class CurriculumSubject(Base):
    __tablename__ = "curriculum_subjects"
    __table_args__ = (UniqueConstraint("dept", "code", name="uq_curriculum_dept_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dept: Mapped[str] = mapped_column(String(8), index=True)
    code: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(160))
    semester: Mapped[int] = mapped_column(Integer, index=True)
    scheme: Mapped[str] = mapped_column(String(10), default="")
    credits: Mapped[str | None] = mapped_column(String(6))
    ltp: Mapped[str] = mapped_column(String(12), default="")            # "3-0-2"
    kind: Mapped[str] = mapped_column(String(16), default="Theory")
    data_json: Mapped[str] = mapped_column(Text, default="{}")           # units with topics, outcomes, experiments, books
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    import_id: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SyllabusImport(Base):
    __tablename__ = "syllabus_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    dept: Mapped[str] = mapped_column(String(8), index=True)
    url: Mapped[str] = mapped_column(String(500))
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)   # pending | applied | dismissed | superseded
    auto_applied: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime)
    data_json: Mapped[str] = mapped_column(Text, default="[]")
    summary_json: Mapped[str] = mapped_column(Text, default="{}")


class UserTeacher(Base):
    """The teacher a student typed in by hand for a subject (used instead of the name read from the timetable). Private to that person."""
    __tablename__ = "user_teachers"
    __table_args__ = (UniqueConstraint("owner_id", "subject", name="uq_user_teacher_subject"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    subject: Mapped[str] = mapped_column(String(160))                 # the subject as printed on their timetable, or its title
    teacher: Mapped[str] = mapped_column(String(160))


class UserSyllabus(Base):
    """A syllabus a person uploaded themselves for a subject the college files did not have. Private to that person."""
    __tablename__ = "user_syllabi"
    __table_args__ = (UniqueConstraint("owner_id", "subject", name="uq_user_syllabus_subject"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    subject: Mapped[str] = mapped_column(String(120))                 # the name as printed on their timetable ("JPAL")
    title: Mapped[str] = mapped_column(String(160))
    data_json: Mapped[str] = mapped_column(Text, default="{}")
    filename: Mapped[str] = mapped_column(String(200), default="")
    curriculum_id: Mapped[int | None] = mapped_column(Integer)         # set when the person chose a course from the college syllabus for this subject (no upload)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
