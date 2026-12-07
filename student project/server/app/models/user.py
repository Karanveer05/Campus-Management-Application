"""Identity: users, student profiles, teacher profiles."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base
from ._common import utcnow


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), index=True)  # "student" | "teacher"
    name: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # bump to revoke issued tokens
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))    # a teacher who may upload the college documents the assistant answers from
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)                                       # when this person last signed in (to notice a HOD who has gone quiet)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))   # a temporary password made by the owner: set your own at first sign-in
    twofa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))   # ask for a code at every sign-in
    twofa_channel: Mapped[str] = mapped_column(String(5), default="email", server_default=text("'email'"))   # email | sms
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    student: Mapped["StudentProfile | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    teacher: Mapped["TeacherProfile | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    __table_args__ = (UniqueConstraint("roll_number", "year", "branch", "section", name="uq_student_roll_class"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    roll_number: Mapped[str] = mapped_column(String(32), index=True)
    crn: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    urn: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    branch: Mapped[str] = mapped_column(String(32), index=True)
    section: Mapped[str] = mapped_column(String(16), index=True)
    subsection: Mapped[str | None] = mapped_column(String(16), index=True)
    semester: Mapped[int | None] = mapped_column(Integer)                  # 1-8; asked at sign-up, picks the syllabus (and which session's timetable)
    avatar_path: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(20))
    phone_public: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    bio: Mapped[str | None] = mapped_column(String(500))
    phone_changed_at: Mapped[datetime | None] = mapped_column(DateTime)   # codes are held back for a day after the number changes

    user: Mapped[User] = relationship(back_populates="student")


class TeacherProfile(Base):
    __tablename__ = "teacher_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    teacher_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    old_ids: Mapped[str] = mapped_column(String(300), default="", server_default=text("''"))   # ",CSE-002," : earlier staff IDs from before a move to another department; still good for signing in
    department: Mapped[str] = mapped_column(String(64))
    subjects: Mapped[str] = mapped_column(Text, default="")  # comma-separated until a Subject table exists (Phase 2)
    public_contact: Mapped[str | None] = mapped_column(String(120))  # always visible to students (e.g. office email)
    avatar_path: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(20))  # visible only when phone_public is on
    phone_public: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    bio: Mapped[str | None] = mapped_column(String(500))
    designation: Mapped[str] = mapped_column(String(80), default="", server_default=text("''"))      # official details, set from the owner's staff list and shown to everyone
    qualification: Mapped[str] = mapped_column(String(200), default="", server_default=text("''"))
    joining_date: Mapped[str] = mapped_column(String(10), default="", server_default=text("''"))
    office_hours: Mapped[str | None] = mapped_column(String(200))
    cabin: Mapped[str | None] = mapped_column(String(80))
    phone_changed_at: Mapped[datetime | None] = mapped_column(DateTime)

    user: Mapped[User] = relationship(back_populates="teacher")


class RevokedSession(Base):
    """One signed-in browser tab or device that was signed out (Logout). Its token is refused until it would have expired anyway; other sessions of the same person stay."""
    __tablename__ = "revoked_sessions"

    sid: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class LoginFailure(Base):
    """One wrong password: who it was tried on (ident), from where (ip), and when. Counted to pause guessing; forgotten after the pause window."""
    __tablename__ = "login_failures"

    id: Mapped[int] = mapped_column(primary_key=True)
    ident: Mapped[str] = mapped_column(String(255), index=True)
    ip: Mapped[str] = mapped_column(String(64), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, index=True)
