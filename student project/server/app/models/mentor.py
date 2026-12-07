"""Mentor groups: the college assigns each student group one mentor teacher."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


class MentorGroup(Base):
    __tablename__ = "mentor_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(80))
    audience_json: Mapped[str] = mapped_column(Text, default="{}")  # filter used, so the group can be re-synced
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: utcnow().replace(tzinfo=None))


class MentorStudent(Base):
    """student_id is the primary key, so a student can have only ONE mentor."""
    __tablename__ = "mentor_students"

    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    mentor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("mentor_groups.id", ondelete="CASCADE"), index=True)
