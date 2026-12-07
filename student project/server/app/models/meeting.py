"""Live meetings: who may join (invited), their role, waiting-room state, raised hands."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


def _now():
    return utcnow().replace(tzinfo=None)


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)       # in the join link, e.g. kq7m-x2ab-9tdw
    title: Mapped[str] = mapped_column(String(120))
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(8), default="class")                # class: invited people watch, host lets some speak | open: everyone may use camera and mic
    status: Mapped[str] = mapped_column(String(8), default="scheduled", index=True)  # scheduled | live | ended
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime)
    lobby: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))    # host admits people one by one
    locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))   # nobody new can join
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    chat_on: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))       # guests may send chat messages
    present_on: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))    # guests who can publish may share their screen
    mic_on: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))        # Host controls: guests may turn on their microphone
    cam_on: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))        # Host controls: guests may turn on their camera
    recording_id: Mapped[int | None] = mapped_column(Integer)                                     # the recording running right now, if any


class MeetingMember(Base):
    __tablename__ = "meeting_members"

    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(8), default="guest")                # host | cohost | guest
    state: Mapped[str] = mapped_column(String(8), default="invited")             # invited | waiting | admitted | removed
    speaker: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))   # class mode: allowed to use camera / mic
    hand: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    joined_at: Mapped[datetime | None] = mapped_column(DateTime)
    asked_at: Mapped[datetime | None] = mapped_column(DateTime)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    first_joined_at: Mapped[datetime | None] = mapped_column(DateTime)
    left_at: Mapped[datetime | None] = mapped_column(DateTime)
    seconds: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))           # total time in the call (attendance)
    joins: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))


class MeetingMessage(Base):
    """In-meeting chat. Kept after the meeting so invited people can read it and open the shared files later."""
    __tablename__ = "meeting_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8), default="text")                 # text | image | file
    body: Mapped[str | None] = mapped_column(Text)
    reply_to_id: Mapped[int | None] = mapped_column(Integer)
    file_stored: Mapped[str | None] = mapped_column(String(80))
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_size: Mapped[int | None] = mapped_column(Integer)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MeetingReaction(Base):
    __tablename__ = "meeting_reactions"

    message_id: Mapped[int] = mapped_column(ForeignKey("meeting_messages.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    emoji: Mapped[str] = mapped_column(String(8))


class MeetingNote(Base):
    """Private notes: one document per person per meeting."""
    __tablename__ = "meeting_notes"

    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    body: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MeetingShot(Base):
    """A private screenshot of the meeting view."""
    __tablename__ = "meeting_shots"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    file_stored: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MeetingRecording(Base):
    __tablename__ = "meeting_recordings"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    started_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    file_stored: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(10), default="recording")         # recording | ready
    chunks: Mapped[int] = mapped_column(Integer, default=0)
    size: Mapped[int] = mapped_column(Integer, default=0)
    duration_s: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)


class MeetingPoll(Base):
    __tablename__ = "meeting_polls"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(String(200))
    multiple: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    open: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MeetingPollOption(Base):
    __tablename__ = "meeting_poll_options"

    id: Mapped[int] = mapped_column(primary_key=True)
    poll_id: Mapped[int] = mapped_column(ForeignKey("meeting_polls.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column("text", String(100))
    position: Mapped[int] = mapped_column(Integer, default=0)


class MeetingPollVote(Base):
    __tablename__ = "meeting_poll_votes"

    option_id: Mapped[int] = mapped_column(ForeignKey("meeting_poll_options.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    poll_id: Mapped[int] = mapped_column(ForeignKey("meeting_polls.id", ondelete="CASCADE"), index=True)


class MeetingQuestion(Base):
    __tablename__ = "meeting_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column("text", String(300))
    answered: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class MeetingQuestionVote(Base):
    __tablename__ = "meeting_question_votes"

    question_id: Mapped[int] = mapped_column(ForeignKey("meeting_questions.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
