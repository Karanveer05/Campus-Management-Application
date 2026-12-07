"""Reusable audience-targeting engine.

One filter object is used by assignments, meetings, groups, announcements and notifications,
so "who is in this audience?" is answered in exactly one place.

Semantics: every supplied field narrows the result (AND). List fields match ANY value in the list.
An empty filter is rejected unless `all_students=True`, so nothing is broadcast by accident.
"""
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import StudentProfile, User


def _upper_list(v):
    return [x.strip().upper() for x in v if x and x.strip()]


class AudienceFilter(BaseModel):
    year: int | None = Field(default=None, ge=1, le=6)
    branch: str | None = None
    section: str | None = None
    subsection: str | None = None
    roll_numbers: list[str] = []
    crns: list[str] = []
    urns: list[str] = []
    student_ids: list[int] = []
    name: str | None = Field(default=None, max_length=120)  # case-insensitive substring
    all_students: bool = False

    @field_validator("branch", "section", "subsection")
    @classmethod
    def _norm(cls, v):
        return v.strip().upper() if v and v.strip() else None

    @field_validator("roll_numbers", "crns", "urns")
    @classmethod
    def _norm_list(cls, v):
        return _upper_list(v)

    @field_validator("name")
    @classmethod
    def _norm_name(cls, v):
        return v.strip() if v and v.strip() else None

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.all_students and not self.criteria():
            raise ValueError("Select at least one filter (year, branch, section, ...) or choose all students")
        return self

    def criteria(self) -> dict:
        d = {"year": self.year, "branch": self.branch, "section": self.section, "subsection": self.subsection,
             "roll_numbers": self.roll_numbers, "crns": self.crns, "urns": self.urns,
             "student_ids": self.student_ids, "name": self.name}
        return {k: v for k, v in d.items() if v not in (None, [], "")}


def resolve_students(db: Session, flt: AudienceFilter) -> list[User]:
    """Resolve a filter into concrete, active student users (sorted by class then roll number)."""
    q = (select(User).join(StudentProfile, StudentProfile.user_id == User.id)
         .where(User.role == "student", User.is_active.is_(True)))
    if flt.year is not None:
        q = q.where(StudentProfile.year == flt.year)
    if flt.branch:
        q = q.where(StudentProfile.branch == flt.branch)
    if flt.section:
        q = q.where(StudentProfile.section == flt.section)
    if flt.subsection:
        q = q.where(StudentProfile.subsection == flt.subsection)
    if flt.roll_numbers:
        q = q.where(StudentProfile.roll_number.in_(flt.roll_numbers))
    if flt.crns:
        q = q.where(StudentProfile.crn.in_(flt.crns))
    if flt.urns:
        q = q.where(StudentProfile.urn.in_(flt.urns))
    if flt.student_ids:
        q = q.where(User.id.in_(flt.student_ids))
    if flt.name:
        escaped = flt.name.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        q = q.where(func.lower(User.name).like(f"%{escaped}%", escape="\\"))
    q = q.order_by(StudentProfile.year, StudentProfile.branch, StudentProfile.section, StudentProfile.roll_number)
    return list(db.scalars(q).unique())


def resolve_student_ids(db: Session, flt: AudienceFilter) -> list[int]:
    return [u.id for u in resolve_students(db, flt)]
