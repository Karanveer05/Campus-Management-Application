from typing import Annotated
import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator, model_validator

_ID = re.compile(r"^[A-Za-z0-9._/-]{1,32}$")


def _clean_id(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    v = v.strip().upper()
    if not _ID.match(v):
        raise ValueError("may only contain letters, digits and . _ / -")
    return v


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)          # an email, or a staff ID such as CSE-001
    password: str = Field(min_length=1, max_length=128)


_PHONE = re.compile(r"^\+?[0-9 ()-]{7,20}$")


def _not_blank(v: str) -> str:
    if not v.strip():
        raise ValueError("cannot be only spaces")
    return v


NonBlank = Annotated[str, AfterValidator(_not_blank)]     # text that must have something in it: "   " passes a length check, so it is refused here
HAS_TEXT = r"\S"     # the same rule for a Form(...) field, which drops NonBlank's validator: Form(..., pattern=HAS_TEXT) (the app shows it as "cannot be only spaces")


def _clean_phone(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    if not _PHONE.match(v.strip()):
        raise ValueError("enter a valid mobile number")
    return v.strip()


class StudentRegisterIn(BaseModel):
    name: NonBlank = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = None   # where passcode reset codes are texted
    password: str = Field(min_length=8, max_length=128)
    roll_number: str | None = None  # optional; defaults to the URN
    crn: str | None = None
    urn: str | None = None
    year: int = Field(ge=1, le=6)
    branch: str
    section: str
    subsection: str | None = None
    semester: int | None = Field(default=None, ge=1, le=8)

    _ph = field_validator("phone")(_clean_phone)
    _ids = field_validator("roll_number", "crn", "urn", "branch", "section", "subsection")(_clean_id)

    @field_validator("branch", "section")
    @classmethod
    def _required(cls, v):
        if not v:
            raise ValueError("is required")
        return v

    @model_validator(mode="after")
    def _semester_matches_year(self):
        if self.semester and (self.semester + 1) // 2 != self.year:
            raise ValueError(f"semester {self.semester} belongs to year {(self.semester + 1) // 2}, not year {self.year}")
        return self


class TeacherRegisterIn(BaseModel):
    name: NonBlank = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    teacher_id: str
    phone: str | None = None
    department: str = Field(min_length=2, max_length=64)
    subjects: list[str] = []
    public_contact: str | None = Field(default=None, max_length=120)
    invite_code: str

    _ph = field_validator("phone")(_clean_phone)
    _ids = field_validator("teacher_id")(_clean_id)


class StudentOut(BaseModel):
    model_config = {"from_attributes": True}
    roll_number: str
    crn: str | None
    urn: str | None
    year: int
    branch: str
    section: str
    subsection: str | None
    semester: int | None = None


class TeacherOut(BaseModel):
    teacher_id: str
    department: str
    subjects: list[str]
    public_contact: str | None
    designation: str = ""
    qualification: str = ""
    joining_date: str = ""


class MeOut(BaseModel):
    id: int
    name: str
    email: str                  # what is stored (checked when it was given); a student from the owner's list without an email has a placeholder here
    role: str
    is_admin: bool = False
    has_avatar: bool = False
    student: StudentOut | None = None
    teacher: TeacherOut | None = None
    must_change_password: bool = False
    is_hod: bool = False
    is_mentor: bool = False
    hod_of: str | None = None
    college: dict | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: MeOut
