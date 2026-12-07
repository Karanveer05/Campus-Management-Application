"""Messaging core: conversations, invitations, groups (owner / admins / members, group rules) and messages.

Membership decides everything: a non-member gets a 404 for any conversation, message or file. Invited people (not yet accepted)
can only see the invitation itself. Teachers cannot read student-only groups: they are simply not members."""
import json
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..schemas import NonBlank
from ..deps import current_user
from ..models import Conversation, ConversationMember, Message, MessageHidden, PinnedMessage, User
from ..services import chat_rules as rules
from ..services.chat_core import (active_member, any_member, badge_number, check_can_send, conv_out, hydrate, members, other_direct_member, person, short_preview)
from ..services.common import now_utc
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids
from ..services.uploads import save_upload

router = APIRouter(prefix="/api/chat", tags=["chat"])
IMAGE_EXT = {".jpg", ".jpeg", ".png"}
VOICE_EXT = {".webm", ".ogg", ".mp3", ".m4a", ".wav"}
IMAGE_MAX, FILE_MAX, VOICE_MAX, AVATAR_MAX = 5 * 1024 * 1024, 10 * 1024 * 1024, 5 * 1024 * 1024, 2 * 1024 * 1024
MAX_BODY, PER_MINUTE, STUDENT_GROUP_MAX = 4000, 30, 100


def chat_user(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    """The signed-in user; also records 'last seen' for the online indicator."""
    rules.touch(db, user)
    return user


def _fresh(db: Session, cid: int, user: User) -> dict:
    return conv_out(db, db.get(Conversation, cid), db.get(ConversationMember, (cid, user.id)), user)


# ================================================================ conversations
@router.get("/conversations")
def conversations(user: User = Depends(chat_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Conversation, ConversationMember).join(ConversationMember, ConversationMember.conversation_id == Conversation.id)
                      .where(ConversationMember.user_id == user.id).order_by(Conversation.last_message_at.desc())).all()
    return [conv_out(db, c, m, user) for c, m in rows]


@router.get("/unread")
def unread(user: User = Depends(chat_user), db: Session = Depends(get_db)):
    mems = db.scalars(select(ConversationMember).where(ConversationMember.user_id == user.id, ConversationMember.state == "active")).all()
    invites = db.scalar(select(func.count()).select_from(ConversationMember).where(ConversationMember.user_id == user.id, ConversationMember.state == "invited"))
    return {"total": sum(badge_number(db, m, user.id) for m in mems) + invites, "invites": invites}


class DirectIn(BaseModel):
    user_id: int


@router.post("/direct")
def start_direct(body: DirectIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    other = db.get(User, body.user_id)
    if not other or not other.is_active or other.id == user.id:
        raise HTTPException(404, "Person not found")
    student_pair = user.role == "student" and other.role == "student"
    if other.role == user.role and not student_pair:
        raise HTTPException(403, "Private chats are between a student and a teacher, or two students")
    key = f"{min(user.id, other.id)}:{max(user.id, other.id)}"
    conv = db.scalar(select(Conversation).where(Conversation.direct_key == key))
    if conv:
        return _fresh(db, conv.id, user)
    if user.role == "student":
        rules.assert_can_speak(db, user)
    if student_pair and rules.is_blocked(db, user.id, other.id):
        raise HTTPException(403, "You can't chat with this person")
    conv = Conversation(kind="direct", direct_key=key, created_by=user.id)
    db.add(conv)
    db.flush()
    db.add(ConversationMember(conversation_id=conv.id, user_id=user.id, role="member"))
    # a student asking another student must be accepted first; student <-> teacher chats open immediately
    db.add(ConversationMember(conversation_id=conv.id, user_id=other.id, role="member", state="invited" if student_pair else "active", invited_by=user.id if student_pair else None))
    if student_pair:
        notify(db, [other.id], "chat", f"{user.name} wants to chat", "Open Chat to accept or decline", "messages")
    db.commit()
    return _fresh(db, conv.id, user)


@router.get("/conversations/{cid}")
def details(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    mine = any_member(db, cid, user)
    conv = db.get(Conversation, cid)
    out = conv_out(db, conv, mine, user)
    if mine.state != "active":
        return out
    people = db.execute(select(User, ConversationMember).join(ConversationMember, ConversationMember.user_id == User.id)
                        .where(ConversationMember.conversation_id == cid, ConversationMember.state == "active")).all()
    order = {"owner": 0, "admin": 1, "member": 2}
    out["member_list"] = [{**person(u, user), "group_role": m.role} for u, m in sorted(people, key=lambda x: (order[x[1].role], x[0].name.lower()))]
    if conv.kind == "group" and rules.is_admin(mine):
        inv = db.execute(select(User, ConversationMember).join(ConversationMember, ConversationMember.user_id == User.id)
                         .where(ConversationMember.conversation_id == cid, ConversationMember.state == "invited")).all()
        out["invited_list"] = [person(u, user) for u, _ in inv]
    pins = db.scalars(select(Message).join(PinnedMessage, PinnedMessage.message_id == Message.id).where(PinnedMessage.conversation_id == cid)
                      .order_by(PinnedMessage.pinned_at.desc())).all()
    out["pinned"] = [short_preview(db, m) for m in pins if not m.deleted]
    out["permissions"] = {"can_send": not (conv.kind == "group" and conv.only_admins_send and not rules.is_admin(mine)),
                          "can_edit_info": conv.kind == "group" and (not conv.only_admins_edit or rules.is_admin(mine)),
                          "can_add": conv.kind == "group" and (not conv.only_admins_add or rules.is_admin(mine)),
                          "can_pin": conv.kind == "direct" or rules.is_admin(mine)}
    return out


@router.post("/conversations/{cid}/accept")
def accept(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    m = any_member(db, cid, user)
    if m.state == "invited":
        m.state = "active"
        db.commit()
    return _fresh(db, cid, user)


@router.post("/conversations/{cid}/decline", status_code=204)
def decline(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    m = any_member(db, cid, user)
    if m.state != "invited":
        raise HTTPException(409, "You already accepted this chat. Use Leave instead.")
    conv = db.get(Conversation, cid)
    db.delete(m)
    if conv.kind == "direct":                              # a declined private request disappears for both
        _purge_conversation(db, conv)
    db.commit()


# ===================================================================== groups
class GroupIn(BaseModel):
    name: NonBlank = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    audience: AudienceFilter | None = None          # teachers: add a whole class
    member_ids: list[int] = Field(default=[], max_length=STUDENT_GROUP_MAX)


def _usable_people(db: Session, actor: User, ids: list[int]) -> tuple[list[User], int]:
    """People the actor may add (students and teachers); blocked pairs are skipped. Returns (people, skipped)."""
    out, skipped = [], 0
    for uid in dict.fromkeys(ids):
        u = db.get(User, uid)
        if not u or not u.is_active or u.id == actor.id:
            skipped += 1
        elif actor.role == "student" and rules.is_blocked(db, actor.id, u.id):
            skipped += 1
        else:
            out.append(u)
    return out, skipped


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    if user.role == "student":
        rules.assert_can_speak(db, user)
        if body.audience is not None:
            raise HTTPException(403, "Only teachers can add a whole class. Pick students by name instead.")
    people, skipped = _usable_people(db, user, list(body.member_ids))
    ids = {u.id for u in people} | (set(resolve_student_ids(db, body.audience)) if body.audience is not None else set())
    ids.discard(user.id)
    if not ids:
        raise HTTPException(422, "Choose at least one person for the group" if body.audience is None else "No students match this audience, so the group was not created")
    if len(ids) + 1 > STUDENT_GROUP_MAX:
        raise HTTPException(422, f"A group can have at most {STUDENT_GROUP_MAX} people")
    conv = Conversation(kind="group", name=body.name.strip(), description=(body.description or "").strip() or None, created_by=user.id,
                        only_admins_send=False, only_admins_edit=True, only_admins_add=True)
    db.add(conv)
    db.flush()
    db.add(ConversationMember(conversation_id=conv.id, user_id=user.id, role="owner"))
    direct = user.role == "teacher"                      # teachers add people directly; students send invitations that must be accepted
    db.add_all(ConversationMember(conversation_id=conv.id, user_id=i, role="member", state="active" if direct else "invited", invited_by=None if direct else user.id) for i in ids)
    notify(db, ids, "chat", f"You were added to “{conv.name}”" if direct else f"{user.name} invited you to “{conv.name}”", "Open Chat to see it" if direct else "Open Chat to accept or decline", "messages")
    db.commit()
    return {**_fresh(db, conv.id, user), "skipped": skipped}


def _group(db: Session, cid: int, user: User) -> tuple[Conversation, ConversationMember]:
    mine = active_member(db, cid, user)
    conv = db.get(Conversation, cid)
    if conv.kind != "group":
        raise HTTPException(404, "Group not found")
    return conv, mine


def _need_admin(mine: ConversationMember) -> None:
    if not rules.is_admin(mine):
        raise HTTPException(403, "Only group admins can do that")


def _need_owner(mine: ConversationMember) -> None:
    if mine.role != "owner":
        raise HTTPException(403, "Only the group owner can do that")


def _need_info_rights(conv: Conversation, mine: ConversationMember) -> None:
    if conv.only_admins_edit and not rules.is_admin(mine):
        raise HTTPException(403, "Only admins can change the group info")


class GroupEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)


@router.put("/groups/{cid}")
def edit_group(cid: int, body: GroupEdit, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    conv, mine = _group(db, cid, user)
    _need_info_rights(conv, mine)
    if body.name:
        conv.name = body.name.strip()
    if body.description is not None:
        conv.description = body.description.strip() or None
    db.commit()
    return _fresh(db, cid, user)


class GroupRules(BaseModel):
    only_admins_send: bool | None = None
    only_admins_edit: bool | None = None
    only_admins_add: bool | None = None


@router.put("/groups/{cid}/settings")
def group_settings(cid: int, body: GroupRules, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    conv, mine = _group(db, cid, user)
    _need_admin(mine)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(conv, k, v)
    db.commit()
    return _fresh(db, cid, user)


class AddMembers(BaseModel):
    audience: AudienceFilter | None = None
    user_ids: list[int] = Field(default=[], max_length=STUDENT_GROUP_MAX)


@router.post("/groups/{cid}/members")
def add_members(cid: int, body: AddMembers, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    conv, mine = _group(db, cid, user)
    if conv.only_admins_add and not rules.is_admin(mine):
        raise HTTPException(403, "Only admins can add people to this group")
    if user.role == "student":
        rules.assert_can_speak(db, user)
        if body.audience is not None:
            raise HTTPException(403, "Only teachers can add a whole class")
    people, skipped = _usable_people(db, user, list(body.user_ids))
    ids = {u.id for u in people} | (set(resolve_student_ids(db, body.audience)) if body.audience is not None else set())
    have = {m.user_id: m for m in members(db, cid, active_only=False)}
    new = [i for i in ids if i not in have]
    if len(have) + len(new) > STUDENT_GROUP_MAX:
        raise HTTPException(422, f"A group can have at most {STUDENT_GROUP_MAX} people")
    direct = user.role == "teacher"
    db.add_all(ConversationMember(conversation_id=cid, user_id=i, role="member", state="active" if direct else "invited", invited_by=None if direct else user.id) for i in new)
    if new:
        notify(db, new, "chat", f"You were added to “{conv.name}”" if direct else f"{user.name} invited you to “{conv.name}”", "Open Chat to see it" if direct else "Open Chat to accept or decline", "messages")
    db.commit()
    return {"added": len(new) if direct else 0, "invited": 0 if direct else len(new), "skipped": skipped + (len(ids) - len(new))}


@router.delete("/groups/{cid}/members/{uid}", status_code=204)
def remove_member(cid: int, uid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    _, mine = _group(db, cid, user)
    _need_admin(mine)
    target = db.get(ConversationMember, (cid, uid))
    if not target:
        raise HTTPException(404, "That person is not in this group")
    if target.state == "active" and not rules.can_remove(mine, target):
        raise HTTPException(403 if target.role != "owner" else 409,
                            "The group owner cannot be removed" if target.role == "owner" else "You can't remove this person")
    db.delete(target)
    db.commit()


@router.post("/groups/{cid}/admins/{uid}")
def make_admin(cid: int, uid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    _, mine = _group(db, cid, user)
    _need_owner(mine)
    t = db.get(ConversationMember, (cid, uid))
    if not t or t.state != "active":
        raise HTTPException(404, "That person is not in this group")
    if t.role == "member":
        t.role = "admin"
        db.commit()
    return {"role": t.role}


@router.delete("/groups/{cid}/admins/{uid}")
def remove_admin(cid: int, uid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    _, mine = _group(db, cid, user)
    _need_owner(mine)
    t = db.get(ConversationMember, (cid, uid))
    if not t or t.state != "active":
        raise HTTPException(404, "That person is not in this group")
    if t.role == "owner":
        raise HTTPException(409, "The owner stays an admin. Transfer ownership first.")
    t.role = "member"
    db.commit()
    return {"role": t.role}


class Transfer(BaseModel):
    user_id: int


@router.post("/groups/{cid}/transfer")
def transfer_ownership(cid: int, body: Transfer, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    _, mine = _group(db, cid, user)
    _need_owner(mine)
    t = db.get(ConversationMember, (cid, body.user_id))
    if not t or t.state != "active" or t.user_id == user.id:
        raise HTTPException(404, "Choose another member of this group")
    t.role, mine.role = "owner", "admin"                  # the previous owner stays on as an admin
    notify(db, [t.user_id], "chat", "You are now the group owner", f"{db.get(Conversation, cid).name}", "messages")
    db.commit()
    return _fresh(db, cid, user)


@router.post("/groups/{cid}/leave", status_code=204)
def leave_group(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    _, mine = _group(db, cid, user)
    if mine.role == "owner":
        raise HTTPException(409, "The owner can't leave. Transfer ownership to someone else first, or delete the group.")
    db.delete(mine)
    db.commit()


def _purge_conversation(db: Session, conv: Conversation) -> None:
    for stored in db.scalars(select(Message.file_stored).where(Message.conversation_id == conv.id, Message.file_stored.is_not(None))):
        (config.UPLOAD_DIR / stored).unlink(missing_ok=True)
    if conv.avatar_path:
        (config.UPLOAD_DIR / conv.avatar_path).unlink(missing_ok=True)
    db.query(Message).filter(Message.conversation_id == conv.id).delete()
    db.query(ConversationMember).filter(ConversationMember.conversation_id == conv.id).delete()
    db.query(PinnedMessage).filter(PinnedMessage.conversation_id == conv.id).delete()
    db.delete(conv)


@router.delete("/groups/{cid}", status_code=204)
def delete_group(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    conv, mine = _group(db, cid, user)
    _need_owner(mine)
    _purge_conversation(db, conv)
    db.commit()


@router.post("/groups/{cid}/avatar")
async def set_group_photo(cid: int, file: UploadFile = File(...), user: User = Depends(chat_user), db: Session = Depends(get_db)):
    conv, mine = _group(db, cid, user)
    _need_info_rights(conv, mine)
    stored = await save_upload(file, "image", max_bytes=AVATAR_MAX)
    old, conv.avatar_path = conv.avatar_path, stored.stored_name
    db.commit()
    if old:
        (config.UPLOAD_DIR / old).unlink(missing_ok=True)
    return {"has_avatar": True}


@router.delete("/groups/{cid}/avatar", status_code=204)
def remove_group_photo(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    conv, mine = _group(db, cid, user)
    _need_info_rights(conv, mine)
    old, conv.avatar_path = conv.avatar_path, None
    db.commit()
    if old:
        (config.UPLOAD_DIR / old).unlink(missing_ok=True)


@router.get("/groups/{cid}/avatar")
def group_photo(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    any_member(db, cid, user)
    conv = db.get(Conversation, cid)
    if not conv.avatar_path or not (config.UPLOAD_DIR / conv.avatar_path).is_file():
        raise HTTPException(404, "No photo")
    return FileResponse(config.UPLOAD_DIR / conv.avatar_path, headers={"Cache-Control": "private, max-age=300"})


# =================================================================== messages
@router.get("/conversations/{cid}/messages")
def list_messages(cid: int, after: int | None = None, before: int | None = None, around: int | None = None, limit: int = Query(50, ge=1, le=100),
                  user: User = Depends(chat_user), db: Session = Depends(get_db)):
    active_member(db, cid, user)
    conv = db.get(Conversation, cid)
    hidden = select(MessageHidden.message_id).where(MessageHidden.user_id == user.id)
    q = select(Message).where(Message.conversation_id == cid, Message.id.not_in(hidden))
    has_newer = False
    if around is not None:                      # jump to a found message: some before it, some after
        older = list(db.scalars(q.where(Message.id <= around).order_by(Message.id.desc()).limit(limit // 2 + 1)))[::-1]
        newer = list(db.scalars(q.where(Message.id > around).order_by(Message.id).limit(limit // 2)))
        rows = older + newer
        has_newer = bool(rows) and db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id == cid, Message.id > rows[-1].id)) > 0
    elif after is not None:                     # polling: only what is new
        rows = list(db.scalars(q.where(Message.id > after).order_by(Message.id).limit(limit)))
    else:                                       # open / scroll back: newest `limit`, oldest first
        if before is not None:
            q = q.where(Message.id < before)
        rows = list(db.scalars(q.order_by(Message.id.desc()).limit(limit)))[::-1]
    has_more = bool(rows) and after is None and db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id == cid, Message.id < rows[0].id)) > 0
    typing = [db.get(User, u).name for u in rules.typing_users(db, cid, user)]
    return {"messages": hydrate(db, rows, user, conv), "has_more": has_more, "has_newer": has_newer, "typing": typing}


@router.post("/conversations/{cid}/messages", status_code=201)
async def send(cid: int, body: str = Form("", max_length=MAX_BODY), reply_to_id: int | None = Form(None), mentions: str = Form(""), duration: int | None = Form(None),
               file: UploadFile | None = File(None), user: User = Depends(chat_user), db: Session = Depends(get_db)):
    mine = active_member(db, cid, user)
    conv = db.get(Conversation, cid)
    check_can_send(db, conv, mine, user)
    text = body.strip()
    has_file = bool(file and file.filename)
    if not text and not has_file:
        raise HTTPException(422, "Write a message or attach a file")
    recent = db.scalar(select(func.count()).select_from(Message).where(Message.sender_id == user.id, Message.created_at > now_utc() - timedelta(minutes=1)))
    if recent >= PER_MINUTE:
        raise HTTPException(429, "You are sending messages too fast. Wait a moment and try again.")
    if reply_to_id is not None:
        target = db.get(Message, reply_to_id)
        if not target or target.conversation_id != cid:
            raise HTTPException(422, "The message you are replying to is not in this chat")
    mention_ids: list[int] = []
    if mentions.strip():
        try:
            wanted = [int(x) for x in json.loads(mentions)][:20]
        except (ValueError, TypeError):
            raise HTTPException(422, "Invalid mentions")
        active = {m.user_id for m in members(db, cid)}
        mention_ids = [i for i in dict.fromkeys(wanted) if i in active and i != user.id]
    m = Message(conversation_id=cid, sender_id=user.id, body=text or None, kind="text", reply_to_id=reply_to_id, mentions_json=json.dumps(mention_ids) if mention_ids else None)
    if has_file:
        ext = ("." + file.filename.rsplit(".", 1)[-1].lower()) if "." in file.filename else ""
        if ext in VOICE_EXT:
            stored = await save_upload(file, "voice", max_bytes=VOICE_MAX)
            m.kind, m.duration = "voice", max(0, min(duration or 0, 600))
        else:
            stored = await save_upload(file, "chat", max_bytes=IMAGE_MAX if ext in IMAGE_EXT else FILE_MAX)
            m.kind = "image" if stored.extension in IMAGE_EXT else "file"
        m.file_name, m.file_stored, m.file_size = stored.original_name, stored.stored_name, stored.size
    db.add(m)
    db.flush()
    mine.last_read_id = m.id                    # your own message is never "unread" for you
    conv.last_message_at = m.created_at
    if mention_ids:
        notify(db, mention_ids, "chat", f"{user.name} mentioned you in {conv.name or 'a chat'}", (text or "")[:100], "messages")
    db.commit()
    return hydrate(db, [m], user, conv)[0]


@router.post("/conversations/{cid}/read", status_code=204)
def mark_read(cid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    mine = active_member(db, cid, user)
    newest = db.scalar(select(func.max(Message.id)).where(Message.conversation_id == cid)) or 0
    if newest > mine.last_read_id:
        mine.last_read_id = newest
        db.commit()


def _member_message(db: Session, mid: int, user: User) -> tuple[Message, ConversationMember]:
    m = db.get(Message, mid)
    mem = db.get(ConversationMember, (m.conversation_id, user.id)) if m else None
    if not m or not mem or mem.state != "active":
        raise HTTPException(404, "Message not found")
    return m, mem


@router.delete("/messages/{mid}", status_code=204)
def delete_message(mid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    """Delete for everyone: the sender; in groups also the owner (anyone's) and admins (members' messages)."""
    m, mem = _member_message(db, mid, user)
    conv = db.get(Conversation, m.conversation_id)
    allowed = m.sender_id == user.id
    if conv.kind == "group" and not allowed:
        author = db.get(ConversationMember, (conv.id, m.sender_id))
        allowed = mem.role == "owner" or (mem.role == "admin" and (author is None or author.role == "member"))
    if not allowed:
        raise HTTPException(403, "You can only delete your own messages")
    if m.file_stored:
        (config.UPLOAD_DIR / m.file_stored).unlink(missing_ok=True)
    m.deleted, m.body, m.file_stored = True, None, None
    db.query(PinnedMessage).filter(PinnedMessage.message_id == mid).delete()
    db.commit()


@router.get("/messages/{mid}/file")
def message_file(mid: int, user: User = Depends(chat_user), db: Session = Depends(get_db)):
    m, _ = _member_message(db, mid, user)
    path = config.UPLOAD_DIR / (m.file_stored or "")
    if m.deleted or not m.file_stored or not path.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=m.file_name)
