"""Messaging: direct chats, class groups and student groups, with replies, reactions, polls, voice notes, pins, stars, blocks and chat restrictions."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ._common import utcnow


def _now():
    return utcnow().replace(tzinfo=None)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), index=True)               # direct | group
    direct_key: Mapped[str | None] = mapped_column(String(32), unique=True)  # "min_id:max_id" -> one direct chat per pair
    name: Mapped[str | None] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(300))
    avatar_path: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    last_message_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)
    # group rules (the owner and admins can change them)
    only_admins_send: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    only_admins_edit: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))   # rename / photo / description
    only_admins_add: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))    # add or invite members


class ConversationMember(Base):
    __tablename__ = "conversation_members"

    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(8), default="member")         # owner | admin | member
    state: Mapped[str] = mapped_column(String(8), default="active", server_default=text("'active'"))  # active | invited (must accept first)
    invited_by: Mapped[int | None] = mapped_column(Integer)
    last_read_id: Mapped[int] = mapped_column(Integer, default=0)          # newest message this member has seen
    muted_until: Mapped[datetime | None] = mapped_column(DateTime)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8), default="text")           # text | image | file | voice | poll
    body: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_stored: Mapped[str | None] = mapped_column(String(80))
    file_size: Mapped[int | None] = mapped_column(Integer)
    duration: Mapped[int | None] = mapped_column(Integer)                  # voice note length in seconds
    reply_to_id: Mapped[int | None] = mapped_column(Integer)
    forwarded: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    mentions_json: Mapped[str | None] = mapped_column(Text)                # [user ids]
    edited_at: Mapped[datetime | None] = mapped_column(DateTime)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)


class Poll(Base):
    __tablename__ = "polls"

    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    question: Mapped[str] = mapped_column(String(300))
    multiple: Mapped[bool] = mapped_column(Boolean, default=False)


class PollOption(Base):
    __tablename__ = "poll_options"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer, default=0)


class PollVote(Base):
    __tablename__ = "poll_votes"

    option_id: Mapped[int] = mapped_column(ForeignKey("poll_options.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), index=True)


class Reaction(Base):
    __tablename__ = "message_reactions"

    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    emoji: Mapped[str] = mapped_column(String(8))


class MessageHidden(Base):
    """'Delete for me': the message stays for everyone else."""
    __tablename__ = "message_hidden"

    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class StarredMessage(Base):
    __tablename__ = "starred_messages"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)


class PinnedMessage(Base):
    __tablename__ = "pinned_messages"

    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    pinned_by: Mapped[int] = mapped_column(Integer)
    pinned_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class UserBlock(Base):
    """A student blocking another student: no new chats, no invites, no messages between them."""
    __tablename__ = "user_blocks"

    blocker_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    blocked_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ChatRestriction(Base):
    """A teacher switching chat off for a student (read-only), for a time or until lifted."""
    __tablename__ = "chat_restrictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(String(300), default="")
    until: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    lifted_at: Mapped[datetime | None] = mapped_column(DateTime)


class ChatPrefs(Base):
    __tablename__ = "chat_prefs"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    show_typing: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))
    show_online: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("1"))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime)
