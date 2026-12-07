"""The college itself: its official details, its departments (each with one HOD), the audit log, staff list imports, temporary logins and the owner's notices to staff."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


class College(Base):
    """One row: the college the single owner registered."""
    __tablename__ = "college"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    short_name: Mapped[str] = mapped_column(String(40), default="")
    code: Mapped[str] = mapped_column(String(40), default="")                 # the college code or AICTE / university code
    affiliation: Mapped[str] = mapped_column(String(200), default="")          # the university it is affiliated to
    address: Mapped[str] = mapped_column(String(400), default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    state: Mapped[str] = mapped_column(String(80), default="")
    pincode: Mapped[str] = mapped_column(String(12), default="")
    official_email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    website: Mapped[str] = mapped_column(String(200), default="")
    principal: Mapped[str] = mapped_column(String(120), default="")
    established: Mapped[str] = mapped_column(String(8), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)     # CSE: also what a student's branch and a teacher's department say
    name: Mapped[str] = mapped_column(String(120))
    hod_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), unique=True)   # one HOD per department and one department per HOD
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditLog(Base):
    """Who did what to whom, and when. Never edited."""
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(Integer, index=True)
    actor_name: Mapped[str] = mapped_column(String(120), default="")
    actor_role: Mapped[str] = mapped_column(String(16), default="")
    action: Mapped[str] = mapped_column(String(40), index=True)                 # e.g. staff.import, hod.appoint, staff.suspend
    target: Mapped[str] = mapped_column(String(200), default="")               # who or what it was done to, in words
    department: Mapped[str] = mapped_column(String(16), default="", index=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class StaffImport(Base):
    """A staff list the owner uploaded: read, shown as a preview, and applied only when the owner confirms."""
    __tablename__ = "staff_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10))                               # teachers | hods
    filename: Mapped[str] = mapped_column(String(200))
    stored_name: Mapped[str] = mapped_column(String(80), default="")           # the original file, kept as a record
    status: Mapped[str] = mapped_column(String(10), default="preview")         # preview | applied | discarded
    rows_json: Mapped[str] = mapped_column(Text, default="[]")
    summary_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime)


class StaffCredential(Base):
    """The temporary password of an account that has not been used yet, encrypted. It is deleted the moment the person sets their own."""
    __tablename__ = "staff_credentials"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    secret: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AppSetting(Base):
    """A college-wide setting kept as JSON (the policies, the mail server)."""
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class StaffNotice(Base):
    """A notice from the owner to the HODs and teachers: text, links and files."""
    __tablename__ = "staff_notices"

    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    links_json: Mapped[str] = mapped_column(Text, default="[]")
    priority: Mapped[str] = mapped_column(String(10), default="normal")        # normal | important | urgent
    audience_json: Mapped[str] = mapped_column(Text, default="{}")
    requires_ack: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class StaffNoticeFile(Base):
    __tablename__ = "staff_notice_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    notice_id: Mapped[int] = mapped_column(ForeignKey("staff_notices.id", ondelete="CASCADE"), index=True)
    stored_name: Mapped[str] = mapped_column(String(80))
    original_name: Mapped[str] = mapped_column(String(200))
    size: Mapped[int] = mapped_column(Integer, default=0)


class DeptDocument(Base):
    """A file in a department's library: the HOD uploads it and every teacher of that department can open it."""
    __tablename__ = "dept_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    department: Mapped[str] = mapped_column(String(16), index=True)
    uploader_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40), default="General")              # General | Circular | Syllabus | Timetable | Form | Minutes
    stored_name: Mapped[str] = mapped_column(String(80))
    original_name: Mapped[str] = mapped_column(String(200))
    size: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DeptChangeRequest(Base):
    """A student moving to another department. The HOD they leave releases them, the HOD they join accepts them (and gives their new class);
    when either says no, or a department has no HOD, the owner decides."""
    __tablename__ = "dept_change_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    from_dept: Mapped[str] = mapped_column(String(16), index=True)
    to_dept: Mapped[str] = mapped_column(String(16), index=True)
    reason: Mapped[str] = mapped_column(String(500), default="")
    started_by: Mapped[int | None] = mapped_column(Integer)
    started_as: Mapped[str] = mapped_column(String(10), default="student")          # student | from_hod | to_hod
    status: Mapped[str] = mapped_column(String(10), default="open", index=True)     # open (with the HODs) | owner (the owner decides) | approved | rejected | cancelled
    from_answer: Mapped[str | None] = mapped_column(String(10))                     # release | refuse
    from_by: Mapped[int | None] = mapped_column(Integer)
    from_note: Mapped[str | None] = mapped_column(String(300))
    from_at: Mapped[datetime | None] = mapped_column(DateTime)
    to_answer: Mapped[str | None] = mapped_column(String(10))                       # accept | refuse
    to_by: Mapped[int | None] = mapped_column(Integer)
    to_note: Mapped[str | None] = mapped_column(String(300))
    to_at: Mapped[datetime | None] = mapped_column(DateTime)
    placement_json: Mapped[str] = mapped_column(Text, default="{}")                 # the new class: year, section, subsection, semester, roll_number, mentor_id
    owner_note: Mapped[str | None] = mapped_column(String(300))
    closed_by: Mapped[int | None] = mapped_column(Integer)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class StaffNoticeRecipient(Base):
    __tablename__ = "staff_notice_recipients"
    __table_args__ = (UniqueConstraint("notice_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    notice_id: Mapped[int] = mapped_column(ForeignKey("staff_notices.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    acked_at: Mapped[datetime | None] = mapped_column(DateTime)
