"""Chat extras: reactions, edit, forward, delete-for-me, star, pin, message info, search, mute, polls, typing,
privacy settings, people search, person cards, student blocks and teacher chat restrictions."""
import json
import re
import shutil
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, literal, or_, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..schemas import NonBlank
from ..deps import require_teacher
from ..models import (ChatRestriction, Conversation, ConversationMember, Message, MessageHidden, PinnedMessage, Poll, PollOption, PollVote, Reaction, StarredMessage,
                      StudentProfile, TeacherProfile, User, UserBlock)
from ..services import chat_rules as rules
from ..services.chat_core import (EDIT_WINDOW_MINUTES, FOREVER, REACTIONS, active_member, check_can_send, conv_out, hydrate, members, person, preview_text)
from ..services.common import iso, now_utc
from ..services.notify import notify
from .chat import _member_message, chat_user

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _one(db: Session, m: Message, user: User) -> dict:
    return hydrate(db, [m], user, db.get(Conversation, m.conversation_id))[0]


# ============================================================ message actions
class ReactionIn(BaseModel):
    emoji: str | None = None


@router.put("/messages/{mid}/reaction")
def react(mid: int, body: ReactionIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    m, _ = _member_message(db, mid, user)
    if m.deleted:
        raise HTTPException(409, "This message was deleted")
    rules.assert_can_speak(db, user)
    cur = db.get(Reaction, (mid, user.id))
    if body.emoji is None or (cur and cur.emoji == body.emoji):     # tapping your own reaction again removes it
        if cur:
            db.delete(cur)
    else:
        if body.emoji not in REACTIONS:
            raise HTTPException(422, "That reaction is not available")
        if cur:
            cur.emoji = body.emoji
        else:
            db.add(Reaction(message_id=mid, user_id=user.id, emoji=body.emoji))
    db.commit()
    return _one(db, m, user)


class EditIn(BaseModel):
    body: str = Field(max_length=4000)


@router.put("/messages/{mid}")
def edit_message(mid: int, body: EditIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    m, _ = _member_message(db, mid, user)
    if m.sender_id != user.id:
        raise HTTPException(403, "You can only edit your own messages")
    if m.deleted or m.kind not in ("text", "image", "file"):
        raise HTTPException(409, "This message can't be edited")
    if now_utc() - m.created_at > timedelta(minutes=EDIT_WINDOW_MINUTES):
        raise HTTPException(409, f"Messages can only be edited within {EDIT_WINDOW_MINUTES} minutes")
    rules.assert_can_speak(db, user)
    text = body.body.strip()
    if not text and m.kind == "text":
        raise HTTPException(422, "A message can't be empty")
    m.body, m.edited_at = text or None, now_utc()
    db.commit()
    return _one(db, m, user)


class ForwardIn(BaseModel):
    conversation_ids: list[int] = Field(min_length=1, max_length=5)


@router.post("/messages/{mid}/forward")
def forward(mid: int, body: ForwardIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    src, _ = _member_message(db, mid, user)
    if src.deleted or src.kind == "poll":
        raise HTTPException(409, "This message can't be forwarded")
    sent, failed = 0, []
    for cid in dict.fromkeys(body.conversation_ids):
        try:
            mem = active_member(db, cid, user)
            conv = db.get(Conversation, cid)
            check_can_send(db, conv, mem, user)
        except HTTPException as e:
            failed.append({"id": cid, "reason": e.detail})
            continue
        copy = Message(conversation_id=cid, sender_id=user.id, kind=src.kind, body=src.body, duration=src.duration, forwarded=True,
                       file_name=src.file_name, file_size=src.file_size)
        if src.file_stored and (config.UPLOAD_DIR / src.file_stored).is_file():       # own copy, so deleting the original doesn't break it
            ext = "." + src.file_stored.rsplit(".", 1)[-1]
            copy.file_stored = uuid.uuid4().hex + ext
            shutil.copyfile(config.UPLOAD_DIR / src.file_stored, config.UPLOAD_DIR / copy.file_stored)
        db.add(copy)
        db.flush()
        mem.last_read_id = copy.id
        conv.last_message_at = copy.created_at
        sent += 1
    db.commit()
    return {"sent": sent, "failed": failed}


@router.post("/messages/{mid}/hide", status_code=204)
def delete_for_me(mid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    _member_message(db, mid, user)
    if not db.get(MessageHidden, (mid, user.id)):
        db.add(MessageHidden(message_id=mid, user_id=user.id))
        db.commit()


class StarIn(BaseModel):
    starred: bool


@router.put("/messages/{mid}/star")
def star(mid: int, body: StarIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    m, _ = _member_message(db, mid, user)
    cur = db.get(StarredMessage, (user.id, mid))
    if body.starred and not cur and not m.deleted:
        db.add(StarredMessage(user_id=user.id, message_id=mid))
    elif not body.starred and cur:
        db.delete(cur)
    db.commit()
    return _one(db, m, user)


@router.get("/starred")
def starred(user: User = Depends(chat_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Message, Conversation).join(StarredMessage, StarredMessage.message_id == Message.id).join(Conversation, Conversation.id == Message.conversation_id)
                      .join(ConversationMember, (ConversationMember.conversation_id == Conversation.id) & (ConversationMember.user_id == user.id))
                      .where(StarredMessage.user_id == user.id, ConversationMember.state == "active", Message.deleted.is_(False)).order_by(Message.id.desc()).limit(100)).all()
    out = []
    for m, c in rows:
        title = c.name if c.kind == "group" else db.scalar(select(User.name).join(ConversationMember, ConversationMember.user_id == User.id)
                                                              .where(ConversationMember.conversation_id == c.id, User.id != user.id))
        out.append({"id": m.id, "conversation_id": c.id, "title": title, "sender": db.get(User, m.sender_id).name, "kind": m.kind, "text": preview_text(m)[:120], "created_at": iso(m.created_at)})
    return out


class PinIn(BaseModel):
    pinned: bool


@router.put("/messages/{mid}/pin")
def pin(mid: int, body: PinIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    m, mem = _member_message(db, mid, user)
    conv = db.get(Conversation, m.conversation_id)
    if conv.kind == "group" and not rules.is_admin(mem):
        raise HTTPException(403, "Only group admins can pin messages")
    cur = db.get(PinnedMessage, (conv.id, mid))
    if body.pinned and not cur:
        if m.deleted:
            raise HTTPException(409, "This message was deleted")
        if db.scalar(select(func.count()).select_from(PinnedMessage).where(PinnedMessage.conversation_id == conv.id)) >= 3:
            raise HTTPException(409, "You can pin up to 3 messages. Unpin one first.")
        db.add(PinnedMessage(conversation_id=conv.id, message_id=mid, pinned_by=user.id))
    elif not body.pinned and cur:
        db.delete(cur)
    db.commit()
    return _one(db, m, user)


@router.get("/messages/{mid}/info")
def message_info(mid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    """Who has read your message (your own messages only)."""
    m, _ = _member_message(db, mid, user)
    if m.sender_id != user.id:
        raise HTTPException(403, "Message info is only available for your own messages")
    rows = db.execute(select(User, ConversationMember).join(ConversationMember, ConversationMember.user_id == User.id)
                      .where(ConversationMember.conversation_id == m.conversation_id, ConversationMember.state == "active", User.id != user.id)).all()
    people = [{"id": u.id, "name": u.name, "read": cm.last_read_id >= m.id} for u, cm in rows]
    return {"sent_at": iso(m.created_at), "read": [p for p in people if p["read"]], "unread": [p for p in people if not p["read"]]}


# ================================================================ chat tools
@router.get("/conversations/{cid}/search")
def search(cid: int, q: str = Query(min_length=2, max_length=60), user: User = Depends(chat_user), db: Session = Depends(get_db)):
    active_member(db, cid, user)
    like = "%" + q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    hidden = select(MessageHidden.message_id).where(MessageHidden.user_id == user.id)
    rows = db.scalars(select(Message).where(Message.conversation_id == cid, Message.deleted.is_(False), Message.id.not_in(hidden),
                                           func.lower(Message.body).like(like, escape="\\")).order_by(Message.id.desc()).limit(30)).all()
    names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_({m.sender_id for m in rows})))} if rows else {}
    return [{"id": m.id, "text": (m.body or "")[:140], "sender": names.get(m.sender_id), "created_at": iso(m.created_at)} for m in rows]


class ArchiveIn(BaseModel):
    archived: bool


@router.put("/conversations/{cid}/archive")
def archive(cid: int, body: ArchiveIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    """Tuck a chat away (or bring it back). Archiving is private to you and never changes anything for the others."""
    mem = active_member(db, cid, user)
    mem.archived = body.archived
    db.commit()
    return conv_out(db, db.get(Conversation, cid), mem, user)


class MuteIn(BaseModel):
    hours: int | None = Field(default=None, ge=1, le=24 * 365)
    forever: bool = False


@router.put("/conversations/{cid}/mute")
def mute(cid: int, body: MuteIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    mem = active_member(db, cid, user)
    mem.muted_until = FOREVER if body.forever else (now_utc() + timedelta(hours=body.hours) if body.hours else None)
    db.commit()
    return conv_out(db, db.get(Conversation, cid), mem, user)


@router.post("/conversations/{cid}/typing", status_code=204)
def typing(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    active_member(db, cid, user)
    if rules.prefs(db, user).show_typing:
        rules.set_typing(cid, user.id)


# ==================================================================== polls
class PollIn(BaseModel):
    question: NonBlank = Field(min_length=1, max_length=300)
    options: list[str] = Field(min_length=2, max_length=10)
    multiple: bool = False


@router.post("/conversations/{cid}/polls", status_code=201)
def create_poll(cid: int, body: PollIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    mine = active_member(db, cid, user)
    conv = db.get(Conversation, cid)
    check_can_send(db, conv, mine, user)
    opts = [o.strip() for o in body.options if o.strip()]
    if len(opts) < 2 or any(len(o) > 100 for o in opts) or len(set(o.lower() for o in opts)) != len(opts):
        raise HTTPException(422, "A poll needs 2 to 10 different options (up to 100 characters each)")
    m = Message(conversation_id=cid, sender_id=user.id, kind="poll")
    db.add(m)
    db.flush()
    db.add(Poll(message_id=m.id, question=body.question.strip(), multiple=body.multiple))
    db.add_all(PollOption(message_id=m.id, text=t, position=i) for i, t in enumerate(opts))
    mine.last_read_id = m.id
    conv.last_message_at = m.created_at
    db.commit()
    return _one(db, m, user)


class VoteIn(BaseModel):
    option_ids: list[int] = Field(max_length=10)


@router.put("/messages/{mid}/vote")
def vote(mid: int, body: VoteIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    m, _ = _member_message(db, mid, user)
    poll = db.get(Poll, mid) if m.kind == "poll" and not m.deleted else None
    if not poll:
        raise HTTPException(404, "Poll not found")
    rules.assert_can_speak(db, user)
    valid = set(db.scalars(select(PollOption.id).where(PollOption.message_id == mid)))
    chosen = list(dict.fromkeys(body.option_ids))
    if any(i not in valid for i in chosen):
        raise HTTPException(422, "That option isn't part of this poll")
    if len(chosen) > 1 and not poll.multiple:
        raise HTTPException(422, "This poll allows one choice")
    db.query(PollVote).filter(PollVote.message_id == mid, PollVote.user_id == user.id).delete()
    db.add_all(PollVote(option_id=i, user_id=user.id, message_id=mid) for i in chosen)
    db.commit()
    return _one(db, m, user)


# ===================================================== privacy settings + people
class PrefsIn(BaseModel):
    show_typing: bool | None = None
    show_online: bool | None = None


def _prefs_out(db: Session, user: User) -> dict:
    p = rules.prefs(db, user)
    r = rules.active_restriction(db, user)
    return {"show_typing": p.show_typing, "show_online": p.show_online,
            "restriction": None if not r else {"reason": r.reason, "until": iso(r.until), "by": db.get(User, r.by_id).name}}


@router.get("/prefs")
def get_prefs(user: User = Depends(chat_user), db: Session = Depends(get_db)):
    return _prefs_out(db, user)


@router.put("/prefs")
def set_prefs(body: PrefsIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    p = rules.prefs(db, user)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    db.commit()
    return _prefs_out(db, user)


@router.get("/people/filters")
def people_filters(user: User = Depends(chat_user), db: Session = Depends(get_db)):
    """Choices for the student picker: years, branches and sections that actually exist."""
    rows = db.execute(select(StudentProfile.year, StudentProfile.branch, StudentProfile.section).distinct()).all()
    s = user.student
    trows = db.execute(select(TeacherProfile.department, TeacherProfile.subjects)).all()
    return {"years": sorted({r[0] for r in rows}), "branches": sorted({r[1] for r in rows}), "sections": sorted({r[2] for r in rows}),
            "mine": {"year": s.year, "branch": s.branch, "section": s.section} if s else None,
            "departments": sorted({r[0] for r in trows}), "subjects": sorted({x.strip() for r in trows for x in r[1].split(",") if x.strip()})}


@router.get("/people")
def people(q: str = Query("", max_length=60), kind: str = Query("student", pattern="^(student|teacher)$"), department: str = Query("", max_length=64), subject: str = Query("", max_length=64), year: int | None = Query(None, ge=1, le=6), branch: str = Query("", max_length=32), section: str = Query("", max_length=16),
           limit: int = Query(10, ge=1, le=60), user: User = Depends(chat_user), db: Session = Depends(get_db)):
    """Find students by name or roll number and/or class filters (year, branch, section). Needs either 2+ characters or a filter. Blocked pairs are left out."""
    q = q.strip()
    if kind == "teacher":
        return _find_teachers(db, user, q, department.strip(), subject.strip(), limit)
    if len(q) < 1 and not (year or branch.strip() or section.strip()):
        return []
    stmt = select(User).join(StudentProfile, StudentProfile.user_id == User.id).where(User.role == "student", User.is_active.is_(True), User.id != user.id)
    if q:
        like = "%" + q.lower().replace("%", "").replace("_", "") + "%"
        stmt = stmt.where(or_(func.lower(User.name).like(like), func.lower(StudentProfile.roll_number).like(like)))
    if year:
        stmt = stmt.where(StudentProfile.year == year)
    if branch.strip():
        stmt = stmt.where(StudentProfile.branch == branch.strip())
    if section.strip():
        stmt = stmt.where(StudentProfile.section == section.strip())
    rows = db.scalars(stmt.order_by(User.name).limit(limit * 2)).unique().all()
    out = []
    for u in rows:
        if user.role == "student" and rules.is_blocked(db, user.id, u.id):
            continue
        out.append({**person(u, user), "roll": u.student.roll_number})
        if len(out) >= limit:
            break
    return out


def _find_teachers(db: Session, user: User, q: str, department: str, subject: str, limit: int) -> list[dict]:
    """Teachers by name or teacher ID, narrowed by department and/or subject. Browsing with no input lists everyone (there are few)."""
    stmt = select(User).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.role == "teacher", User.is_active.is_(True), User.id != user.id)
    if q:
        like = "%" + q.lower().replace("%", "").replace("_", "") + "%"
        stmt = stmt.where(or_(func.lower(User.name).like(like), func.lower(TeacherProfile.teacher_id).like(like)))
    if department:
        stmt = stmt.where(TeacherProfile.department == department)
    if subject:
        stmt = stmt.where(func.lower(literal(",").op("||")(func.replace(TeacherProfile.subjects, ", ", ",")).op("||")(literal(","))).like("%," + subject.lower().replace("%", "").replace("_", "") + ",%"))
    return [{**person(u, user), "teacher_id": u.teacher.teacher_id} for u in db.scalars(stmt.order_by(User.name).limit(limit)).unique().all()]


_URL = re.compile(r"https?://[^\s<>\"']+", re.I)


@router.get("/conversations/{cid}/library")
def library(cid: int, kind: str = Query("media", pattern="^(media|docs|links)$"), user: User = Depends(chat_user), db: Session = Depends(get_db)):
    """Media (photos), docs (files) and links shared in this chat, newest first. Messages you deleted for yourself are left out."""
    active_member(db, cid, user)
    hidden = select(MessageHidden.message_id).where(MessageHidden.user_id == user.id)
    stmt = select(Message).where(Message.conversation_id == cid, Message.deleted.is_(False), Message.id.not_in(hidden))
    if kind == "media":
        stmt = stmt.where(Message.kind == "image")
    elif kind == "docs":
        stmt = stmt.where(Message.kind == "file")
    else:
        stmt = stmt.where(Message.kind == "text", Message.body.like("%http%"))
    rows = db.scalars(stmt.order_by(Message.id.desc()).limit(200 if kind == "links" else 100)).all()
    names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_({m.sender_id for m in rows})))} if rows else {}
    out = []
    for m in rows:
        base = {"id": m.id, "sender": names.get(m.sender_id), "created_at": iso(m.created_at)}
        if kind == "links":
            for url in dict.fromkeys(_URL.findall(m.body or "")):
                out.append({**base, "url": url.rstrip(".,;)"), "text": (m.body or "")[:120]})
        elif m.file_stored:
            out.append({**base, "name": m.file_name, "size": m.file_size})
    return out[:150]


@router.get("/person/{uid}")
def person_card(uid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    """What you see when you tap a name or photo. Students never see another student's CRN, URN or email; teachers see everything."""
    u = db.get(User, uid)
    if not u or not u.is_active or not (u.student or u.teacher):                  # the owner has no chat profile
        raise HTTPException(404, "Person not found")
    prof = u.student or u.teacher
    d = {**person(u, user), "bio": prof.bio, "phone": prof.phone if prof.phone_public else None, "presence": rules.presence(db, u, user), "me": u.id == user.id}
    mine_active = select(ConversationMember.conversation_id).where(ConversationMember.user_id == user.id, ConversationMember.state == "active")
    common = db.execute(select(Conversation.name).join(ConversationMember, ConversationMember.conversation_id == Conversation.id)
                        .where(Conversation.kind == "group", ConversationMember.user_id == u.id, ConversationMember.state == "active", Conversation.id.in_(mine_active))).all()
    d["common_groups"] = [n for (n,) in common]
    if u.role == "teacher":
        t = u.teacher
        d.update(office_hours=t.office_hours, cabin=t.cabin, contact=t.public_contact, teacher_id=t.teacher_id)
    elif user.role == "teacher":
        d["email"] = u.email
        r = rules.active_restriction(db, u)
        d["restriction"] = None if not r else {"reason": r.reason, "until": iso(r.until), "by": db.get(User, r.by_id).name}
    elif u.id != user.id:
        d.update(blocked_by_me=rules.i_blocked(db, user.id, u.id), blocked_me=rules.i_blocked(db, u.id, user.id))
    return d


# ==================================================== student blocks + teacher restrictions
class BlockIn(BaseModel):
    user_id: int


@router.post("/blocks", status_code=201)
def block(body: BlockIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    other = db.get(User, body.user_id)
    if not other or other.id == user.id:
        raise HTTPException(404, "Person not found")
    if user.role != "student" or other.role != "student":
        raise HTTPException(403, "You can block other students. For a teacher's chat, use Mute instead.")
    if not db.get(UserBlock, (user.id, other.id)):
        db.add(UserBlock(blocker_id=user.id, blocked_id=other.id))
        db.commit()
    return {"blocked": True}


@router.delete("/blocks/{uid}", status_code=204)
def unblock(uid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    b = db.get(UserBlock, (user.id, uid))
    if b:
        db.delete(b)
        db.commit()


@router.get("/blocks")
def my_blocks(user: User = Depends(chat_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).join(UserBlock, UserBlock.blocked_id == User.id).where(UserBlock.blocker_id == user.id).order_by(User.name)).all()
    return [person(u, user) for u in rows]


class RestrictIn(BaseModel):
    user_id: int
    reason: str = Field(default="", max_length=300)
    hours: int | None = Field(default=None, ge=1, le=24 * 365)


@router.post("/restrictions", status_code=201)
def restrict(body: RestrictIn, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    s = db.get(User, body.user_id)
    if not s or s.role != "student":
        raise HTTPException(404, "Student not found")
    for r in db.scalars(select(ChatRestriction).where(ChatRestriction.user_id == s.id, ChatRestriction.lifted_at.is_(None))):
        r.lifted_at = now_utc()                       # replace any earlier restriction
    until = now_utc() + timedelta(hours=body.hours) if body.hours else None
    db.add(ChatRestriction(user_id=s.id, by_id=teacher.id, reason=body.reason.strip(), until=until))
    notify(db, [s.id], "chat", "Chat has been switched off for you", (body.reason.strip() or "A teacher turned chat off for your account") + (f" · until {until:%d %b %H:%M} UTC" if until else ""), "messages")
    db.commit()
    return {"restricted": True, "until": iso(until)}


@router.delete("/restrictions/{uid}", status_code=204)
def lift(uid: int, teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    lifted = False
    for r in db.scalars(select(ChatRestriction).where(ChatRestriction.user_id == uid, ChatRestriction.lifted_at.is_(None))):
        r.lifted_at, lifted = now_utc(), True
    if lifted:
        notify(db, [uid], "chat", "Chat is switched on again", "You can send messages again", "messages")
    db.commit()


@router.get("/restrictions")
def list_restrictions(teacher: User = Depends(require_teacher), db: Session = Depends(get_db)):
    now = now_utc()
    rows = db.execute(select(ChatRestriction, User).join(User, User.id == ChatRestriction.user_id)
                      .where(ChatRestriction.lifted_at.is_(None), (ChatRestriction.until.is_(None)) | (ChatRestriction.until > now)).order_by(ChatRestriction.id.desc())).all()
    return [{"student": person(u, teacher), "reason": r.reason, "until": iso(r.until), "by": db.get(User, r.by_id).name, "since": iso(r.created_at)} for r, u in rows]
