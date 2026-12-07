"""Chat permission rules shared by the chat routers: restrictions, blocks, presence, typing, group roles."""
import time
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ChatPrefs, ChatRestriction, ConversationMember, User, UserBlock
from .common import iso, now_utc

ADMIN_ROLES = ("owner", "admin")
ONLINE_SECONDS = 45
TYPING_SECONDS = 6
_TYPING: dict[int, dict[int, float]] = {}   # {conversation_id: {user_id: expires_at}}  (in memory; fine for one server process)


# ------------------------------------------------------------------ prefs + presence
def prefs(db: Session, user: User) -> ChatPrefs:
    p = db.get(ChatPrefs, user.id)
    if not p:
        p = ChatPrefs(user_id=user.id)
        db.add(p)
        db.flush()
    return p


def touch(db: Session, user: User) -> None:
    """Record 'last seen' (at most every 15 seconds, so polling stays cheap)."""
    p = prefs(db, user)
    now = now_utc()
    if p.last_seen_at is None or now - p.last_seen_at > timedelta(seconds=15):
        p.last_seen_at = now
    db.commit()


def presence(db: Session, target: User, viewer: User) -> dict:
    """Online / last seen. Shown only when BOTH people have it switched on (privacy works both ways)."""
    a, b = prefs(db, target), prefs(db, viewer)
    if not (a.show_online and b.show_online) or target.id == viewer.id:
        return {"visible": False, "online": False, "last_seen": None}
    online = bool(a.last_seen_at and now_utc() - a.last_seen_at < timedelta(seconds=ONLINE_SECONDS))
    return {"visible": True, "online": online, "last_seen": iso(a.last_seen_at)}


def set_typing(cid: int, uid: int) -> None:
    _TYPING.setdefault(cid, {})[uid] = time.monotonic() + TYPING_SECONDS


def typing_users(db: Session, cid: int, viewer: User) -> list[int]:
    """Ids currently typing in a conversation, as the viewer is allowed to see them."""
    now = time.monotonic()
    bucket = _TYPING.get(cid, {})
    for u in [u for u, e in bucket.items() if e <= now]:     # forget people who stopped typing
        bucket.pop(u, None)
    if not bucket or not prefs(db, viewer).show_typing:      # if you hide your own typing you don't see others' either
        return []
    out = []
    for u in bucket:
        other = db.get(User, u) if u != viewer.id else None
        if other and prefs(db, other).show_typing:
            out.append(u)
    return out


# ---------------------------------------------------------------- restrictions + blocks
def active_restriction(db: Session, user: User) -> ChatRestriction | None:
    now = now_utc()
    return db.scalar(select(ChatRestriction).where(ChatRestriction.user_id == user.id, ChatRestriction.lifted_at.is_(None),
                                                   (ChatRestriction.until.is_(None)) | (ChatRestriction.until > now)).order_by(ChatRestriction.id.desc()))


def assert_can_speak(db: Session, user: User) -> None:
    r = active_restriction(db, user)
    if r:
        until = f" until {r.until:%d %b %H:%M} UTC" if r.until else ""
        why = f" Reason: {r.reason}" if r.reason else ""
        raise HTTPException(403, f"Chat has been switched off for you{until}.{why}")


def is_blocked(db: Session, a_id: int, b_id: int) -> bool:
    """True when either person has blocked the other."""
    return db.scalar(select(UserBlock.blocker_id).where(((UserBlock.blocker_id == a_id) & (UserBlock.blocked_id == b_id)) |
                                                        ((UserBlock.blocker_id == b_id) & (UserBlock.blocked_id == a_id))).limit(1)) is not None


def i_blocked(db: Session, me_id: int, other_id: int) -> bool:
    return db.get(UserBlock, (me_id, other_id)) is not None


# ------------------------------------------------------------------------ group roles
def is_admin(m: ConversationMember) -> bool:
    return m.role in ADMIN_ROLES


def can_remove(actor: ConversationMember, target: ConversationMember) -> bool:
    """Owner removes anyone; an admin removes plain members only."""
    if target.role == "owner" or actor.user_id == target.user_id:
        return False
    return actor.role == "owner" or (actor.role == "admin" and target.role == "member")
