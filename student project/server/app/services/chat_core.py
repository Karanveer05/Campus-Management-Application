"""Chat building blocks: who is who, membership checks, conversation and message payloads."""
import json
from collections import defaultdict
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import (Conversation, ConversationMember, Message, MessageHidden, PinnedMessage, Poll, PollOption, PollVote, Reaction, StarredMessage, User)
from . import chat_rules as rules
from .common import iso, now_utc

REACTIONS = ("👍", "❤️", "😂", "😮", "😢", "🙏")
EDIT_WINDOW_MINUTES = 15
FOREVER = datetime(2999, 1, 1)


# ----------------------------------------------------------------------- people
def person(u: User, viewer: User) -> dict:
    """Who someone is. Academic identity comes from the account (never from message text) and only teachers see a student's."""
    p = u.student or u.teacher
    d = {"id": u.id, "name": u.name, "role": u.role, "has_avatar": bool(p.avatar_path)}
    if u.role == "student":
        s = u.student
        d["klass"] = f"{s.branch} · Year {s.year} · {s.section}" + (f"/{s.subsection}" if s.subsection else "")
        if viewer.role == "teacher":
            d["identity"] = {"year": s.year, "branch": s.branch, "section": s.section, "subsection": s.subsection, "crn": s.crn, "urn": s.urn, "roll_number": s.roll_number}
    else:
        d["department"] = u.teacher.department
        d["subjects"] = [x for x in u.teacher.subjects.split(",") if x]
    return d


# ------------------------------------------------------------------- membership
def any_member(db: Session, cid: int, user: User) -> ConversationMember:
    m = db.get(ConversationMember, (cid, user.id))
    if not m:
        raise HTTPException(404, "Conversation not found")
    return m


def active_member(db: Session, cid: int, user: User) -> ConversationMember:
    m = any_member(db, cid, user)
    if m.state != "active":
        raise HTTPException(404, "Conversation not found")      # an invitation is not access
    return m


def members(db: Session, cid: int, active_only: bool = True) -> list[ConversationMember]:
    q = select(ConversationMember).where(ConversationMember.conversation_id == cid)
    if active_only:
        q = q.where(ConversationMember.state == "active")
    return list(db.scalars(q))


def other_direct_member(db: Session, cid: int, me_id: int) -> ConversationMember | None:
    return db.scalar(select(ConversationMember).where(ConversationMember.conversation_id == cid, ConversationMember.user_id != me_id))


def is_muted(m: ConversationMember) -> bool:
    return bool(m.muted_until and m.muted_until > now_utc())


# ----------------------------------------------------------------- sending rules
def check_can_send(db: Session, conv: Conversation, mine: ConversationMember, me: User, allow_poll_vote: bool = False) -> None:
    rules.assert_can_speak(db, me)
    if conv.kind == "group":
        if conv.only_admins_send and not rules.is_admin(mine):
            raise HTTPException(403, "Only admins can send messages in this group")
        return
    other = other_direct_member(db, conv.id, me.id)
    if other is None:
        raise HTTPException(409, "The other person has left this chat")
    if other.state != "active":
        raise HTTPException(409, "Waiting for the other person to accept your request")
    if me.role == "student" and db.get(User, other.user_id).role == "student" and rules.is_blocked(db, me.id, other.user_id):
        raise HTTPException(403, "You can't send messages in this chat")


# ------------------------------------------------------------------- message text
def preview_text(m: Message, poll_question: str | None = None) -> str:
    if m.deleted:
        return "This message was deleted"
    if m.body:
        return m.body
    return {"image": "📷 Photo", "file": "📎 " + (m.file_name or "File"), "voice": "🎤 Voice message", "poll": "📊 " + (poll_question or "Poll")}.get(m.kind, "")


def _poll_question(db: Session, m: Message) -> str | None:
    if m.kind != "poll":
        return None
    p = db.get(Poll, m.id)
    return p.question if p else None


def short_preview(db: Session, m: Message | None) -> dict | None:
    if not m:
        return None
    return {"id": m.id, "text": preview_text(m, _poll_question(db, m))[:80], "kind": m.kind, "sender_id": m.sender_id, "created_at": iso(m.created_at), "deleted": m.deleted}


# ------------------------------------------------------------------ unread counts
def unread_for(db: Session, mem: ConversationMember, me_id: int) -> tuple[int, int]:
    """(unread messages, unread messages that @mention me). Messages hidden by me or deleted do not count."""
    hidden = select(MessageHidden.message_id).where(MessageHidden.user_id == me_id)
    rows = db.execute(select(Message.id, Message.mentions_json).where(Message.conversation_id == mem.conversation_id, Message.id > mem.last_read_id,
                                                                      Message.sender_id != me_id, Message.deleted.is_(False), Message.id.not_in(hidden))).all()
    mentioned = sum(1 for _, mj in rows if mj and me_id in json.loads(mj))
    return len(rows), mentioned


def badge_number(db: Session, mem: ConversationMember, me_id: int) -> int:
    """What counts toward the menu badge: everything, except muted chats which only count @mentions."""
    unread, mentioned = unread_for(db, mem, me_id)
    return mentioned if is_muted(mem) else unread


# --------------------------------------------------------------- conversation payload
def conv_out(db: Session, conv: Conversation, mine: ConversationMember, me: User) -> dict:
    out = {"id": conv.id, "kind": conv.kind, "state": mine.state, "my_role": mine.role, "muted": is_muted(mine), "muted_until": iso(mine.muted_until) if is_muted(mine) else None, "archived": bool(mine.archived),
           "last_message_at": iso(conv.last_message_at)}
    inviter = db.get(User, mine.invited_by) if mine.invited_by else None
    out["invited_by"] = inviter.name if inviter else None
    if mine.state != "active":                                      # an invitation: show only what is needed to decide
        other = other_direct_member(db, conv.id, me.id) if conv.kind == "direct" else None
        out.update(title=(db.get(User, other.user_id).name if other else conv.name), unread=0, last=None, mentioned=0,
                   partner=person(db.get(User, other.user_id), me) if other else None)
        return out
    hidden = select(MessageHidden.message_id).where(MessageHidden.user_id == me.id)
    last = db.scalar(select(Message).where(Message.conversation_id == conv.id, Message.id.not_in(hidden)).order_by(Message.id.desc()).limit(1))
    unread, mentioned = unread_for(db, mine, me.id)
    out.update(unread=unread, mentioned=mentioned, last=short_preview(db, last))
    if conv.kind == "direct":
        other = other_direct_member(db, conv.id, me.id)
        ou = db.get(User, other.user_id)
        out.update(title=ou.name, partner=person(ou, me), waiting=other.state != "active", presence=rules.presence(db, ou, me),
                   blocked_by_me=rules.i_blocked(db, me.id, ou.id), blocked_me=rules.i_blocked(db, ou.id, me.id))
    else:
        n = db.scalar(select(func.count()).select_from(ConversationMember).where(ConversationMember.conversation_id == conv.id, ConversationMember.state == "active"))
        out.update(title=conv.name, description=conv.description, members=n, has_avatar=bool(conv.avatar_path),
                   settings={"only_admins_send": conv.only_admins_send, "only_admins_edit": conv.only_admins_edit, "only_admins_add": conv.only_admins_add})
    return out


# ------------------------------------------------------------------ message payloads
def hydrate(db: Session, msgs: list[Message], me: User, conv: Conversation) -> list[dict]:
    """Turn messages into API dicts, loading replies, reactions, polls, stars and pins in a few queries."""
    if not msgs:
        return []
    ids = [m.id for m in msgs]
    senders = {u.id: u for u in db.scalars(select(User).where(User.id.in_({m.sender_id for m in msgs})))}
    readers = {mm.user_id: mm.last_read_id for mm in members(db, conv.id)}
    react = defaultdict(lambda: defaultdict(list))
    for r, name in db.execute(select(Reaction, User.name).join(User, User.id == Reaction.user_id).where(Reaction.message_id.in_(ids))):
        react[r.message_id][r.emoji].append((r.user_id, name))
    starred = set(db.scalars(select(StarredMessage.message_id).where(StarredMessage.user_id == me.id, StarredMessage.message_id.in_(ids))))
    pinned = set(db.scalars(select(PinnedMessage.message_id).where(PinnedMessage.conversation_id == conv.id)))
    reply_ids = {m.reply_to_id for m in msgs if m.reply_to_id}
    replied = {m.id: m for m in db.scalars(select(Message).where(Message.id.in_(reply_ids), Message.conversation_id == conv.id))} if reply_ids else {}
    polls = {}
    poll_ids = [m.id for m in msgs if m.kind == "poll" and not m.deleted]
    if poll_ids:
        pq = {p.message_id: p for p in db.scalars(select(Poll).where(Poll.message_id.in_(poll_ids)))}
        opts = defaultdict(list)
        for o in db.scalars(select(PollOption).where(PollOption.message_id.in_(poll_ids)).order_by(PollOption.position)):
            opts[o.message_id].append(o)
        votes = defaultdict(lambda: defaultdict(list))
        for v, name in db.execute(select(PollVote, User.name).join(User, User.id == PollVote.user_id).where(PollVote.message_id.in_(poll_ids))):
            votes[v.message_id][v.option_id].append((v.user_id, name))
        for mid, p in pq.items():
            polls[mid] = {"question": p.question, "multiple": p.multiple, "total_voters": len({u for lst in votes[mid].values() for u, _ in lst}),
                          "options": [{"id": o.id, "text": o.text, "votes": len(votes[mid][o.id]), "mine": any(u == me.id for u, _ in votes[mid][o.id]),
                                       "voters": [n for _, n in votes[mid][o.id]][:12]} for o in opts[mid]]}
    mention_ids = {i for m in msgs if m.mentions_json for i in json.loads(m.mentions_json)}
    mention_names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(mention_ids)))} if mention_ids else {}

    out = []
    for m in msgs:
        s = senders[m.sender_id]
        d = {"id": m.id, "conversation_id": m.conversation_id, "kind": m.kind, "created_at": iso(m.created_at), "deleted": m.deleted, "mine": m.sender_id == me.id,
             "edited": bool(m.edited_at), "forwarded": m.forwarded, "starred": m.id in starred, "pinned": m.id in pinned, "duration": m.duration,
             "sender": {"id": s.id, "name": s.name, "role": s.role, "has_avatar": bool((s.student or s.teacher).avatar_path)},
             "body": None if m.deleted else m.body,
             "file": None if (m.deleted or not m.file_stored) else {"name": m.file_name, "size": m.file_size}}
        if m.deleted:
            d.update(reactions=[], reply_to=None, mentions=[], poll=None)
        else:
            d["reactions"] = [{"emoji": e, "count": len(us), "mine": any(u == me.id for u, _ in us), "users": [n for _, n in us][:10]}
                              for e, us in sorted(react[m.id].items(), key=lambda kv: REACTIONS.index(kv[0]) if kv[0] in REACTIONS else 99)]
            r = replied.get(m.reply_to_id) if m.reply_to_id else None
            d["reply_to"] = None if not r else {"id": r.id, "text": preview_text(r, polls.get(r.id, {}).get("question") or _poll_question(db, r))[:120], "kind": r.kind, "deleted": r.deleted,
                                                "sender": senders.get(r.sender_id, db.get(User, r.sender_id)).name, "mine": r.sender_id == me.id}
            d["mentions"] = [{"id": i, "name": mention_names.get(i, "?")} for i in (json.loads(m.mentions_json) if m.mentions_json else [])]
            d["poll"] = polls.get(m.id)
        if m.sender_id == me.id:
            others = [r for uid, r in readers.items() if uid != m.sender_id]
            d["recipients"] = len(others)
            d["seen_by"] = sum(1 for r in others if r >= m.id)
        out.append(d)
    return out
