"""Meeting extras: chat (reply, reactions, images and documents, kept afterwards), private notes and screenshots, polls, Q&A,
recording (uploaded in chunks by the host's browser), attendance and inviting more people during the call."""
import csv
import io
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..schemas import NonBlank
from ..deps import current_user
from ..models import (Meeting, MeetingMember, MeetingMessage, MeetingNote, MeetingPoll, MeetingPollOption, MeetingPollVote, MeetingQuestion, MeetingQuestionVote,
                      MeetingReaction, MeetingRecording, MeetingShot, User)
from ..services import livekit
from ..services.common import iso, now_utc
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids
from ..services.uploads import save_upload
from .meetings import MAX_INVITED, _admin, _get, _is_admin

router = APIRouter(prefix="/api/meetings", tags=["meetings-extra"])
REACTIONS = ("👍", "❤️", "😂", "😮", "😢", "🙏")
IMAGE_EXT, IMAGE_MAX, FILE_MAX, SHOT_MAX = {".jpg", ".jpeg", ".png"}, 5 * 1024 * 1024, 10 * 1024 * 1024, 5 * 1024 * 1024
CHUNK_MAX, REC_MAX = 16 * 1024 * 1024, 2 * 1024 * 1024 * 1024
PER_MINUTE = 20


def _room(mid: int) -> str:
    return livekit.room_name(mid)


def _bcast(mid: int, topic: str, payload: dict) -> None:
    livekit.send_data(_room(mid), topic, payload)


def _member(db: Session, mid: int, user: User) -> tuple[Meeting, MeetingMember]:
    mt, me = _get(db, mid, user)
    if me.state == "removed":
        raise HTTPException(404, "Meeting not found")
    return mt, me


def _in_call(mt: Meeting, me: MeetingMember) -> None:
    if mt.status == "ended":
        raise HTTPException(409, "This meeting has ended")
    if me.state != "admitted":
        raise HTTPException(409, "Join the meeting first")


# ===================================================================== chat
def _hydrate(db: Session, rows: list[MeetingMessage]) -> list[dict]:
    if not rows:
        return []
    ids = [m.id for m in rows]
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_({m.sender_id for m in rows})))}
    parents = {m.id: m for m in db.scalars(select(MeetingMessage).where(MeetingMessage.id.in_({m.reply_to_id for m in rows if m.reply_to_id})))} if any(m.reply_to_id for m in rows) else {}
    for p in parents.values():
        users.setdefault(p.sender_id, db.get(User, p.sender_id))
    react = defaultdict(lambda: defaultdict(list))
    for r, u in db.execute(select(MeetingReaction, User).join(User, User.id == MeetingReaction.user_id).where(MeetingReaction.message_id.in_(ids)).order_by(MeetingReaction.emoji)):
        react[r.message_id][r.emoji].append(u)
    out = []
    for m in rows:
        u = users[m.sender_id]
        p = parents.get(m.reply_to_id) if m.reply_to_id else None
        quote = None
        if p:
            quote = {"id": p.id, "sender": users[p.sender_id].name, "text": "This message was deleted" if p.deleted else (p.body or ("📷 Photo" if p.kind == "image" else "📎 " + (p.file_name or "File")))[:100]}
        out.append({"id": m.id, "sender": {"id": u.id, "name": u.name, "role": u.role}, "kind": m.kind, "body": None if m.deleted else m.body, "deleted": m.deleted,
                    "file": None if m.deleted or not m.file_stored else {"name": m.file_name, "size": m.file_size}, "reply_to": quote, "created_at": iso(m.created_at),
                    "reactions": [] if m.deleted else [{"emoji": e, "count": len(us), "user_ids": [x.id for x in us], "users": [x.name for x in us]} for e, us in react[m.id].items()]})
    return out


def _one(db: Session, m: MeetingMessage) -> dict:
    return _hydrate(db, [m])[0]


@router.get("/{mid}/messages")
def messages(mid: int, before: int | None = None, limit: int = Query(80, ge=1, le=200), user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, mid, user)
    stmt = select(MeetingMessage).where(MeetingMessage.meeting_id == mid)
    if before:
        stmt = stmt.where(MeetingMessage.id < before)
    rows = list(reversed(db.scalars(stmt.order_by(MeetingMessage.id.desc()).limit(limit)).all()))
    return _hydrate(db, rows)


@router.post("/{mid}/messages", status_code=201)
async def send_message(mid: int, body: str = Form(""), reply_to_id: int | None = Form(None), file: UploadFile | None = File(None),
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _member(db, mid, user)
    _in_call(mt, me)
    if not mt.chat_on and not _is_admin(me):
        raise HTTPException(403, "The host turned chat off for guests")
    text = body.strip()
    if not text and not file:
        raise HTTPException(422, "Write a message or attach a file")
    if len(text) > 2000:
        raise HTTPException(422, "Message is too long (2000 characters)")
    if db.scalar(select(func.count()).select_from(MeetingMessage).where(MeetingMessage.sender_id == user.id, MeetingMessage.created_at > now_utc().replace(tzinfo=None) - timedelta(minutes=1))) >= PER_MINUTE:
        raise HTTPException(429, "You are sending messages too fast. Wait a moment.")
    if reply_to_id:
        parent = db.get(MeetingMessage, reply_to_id)
        if not parent or parent.meeting_id != mid:
            raise HTTPException(404, "The message you are replying to was not found")
    msg = MeetingMessage(meeting_id=mid, sender_id=user.id, body=text or None, reply_to_id=reply_to_id)
    if file:
        ext = "." + (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
        stored = await save_upload(file, "chat", IMAGE_MAX if ext in IMAGE_EXT else FILE_MAX)
        msg.kind, msg.file_stored, msg.file_name, msg.file_size = ("image" if ext in IMAGE_EXT else "file"), stored.stored_name, stored.original_name, stored.size
    db.add(msg)
    db.commit()
    out = _one(db, msg)
    _bcast(mid, "chat", {"type": "new", "message": out})
    return out


class ReactIn(BaseModel):
    emoji: str


def _msg(db: Session, msg_id: int, user: User) -> tuple[Meeting, MeetingMember, MeetingMessage]:
    m = db.get(MeetingMessage, msg_id)
    if not m:
        raise HTTPException(404, "Message not found")
    mt, me = _member(db, m.meeting_id, user)
    return mt, me, m


@router.put("/messages/{msg_id}/reaction")
def react(msg_id: int, body: ReactIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """One reaction per person per message, like WhatsApp: the same emoji again removes it, a different one replaces it."""
    mt, me, m = _msg(db, msg_id, user)
    _in_call(mt, me)
    if body.emoji not in REACTIONS or m.deleted:
        raise HTTPException(422, "Pick one of the reactions")
    cur = db.get(MeetingReaction, (msg_id, user.id))
    if cur and cur.emoji == body.emoji:
        db.delete(cur)
    elif cur:
        cur.emoji = body.emoji
    else:
        db.add(MeetingReaction(message_id=msg_id, user_id=user.id, emoji=body.emoji))
    db.commit()
    out = _one(db, m)
    _bcast(m.meeting_id, "chat", {"type": "update", "message": out})
    return out


@router.delete("/messages/{msg_id}", status_code=204)
def delete_message(msg_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me, m = _msg(db, msg_id, user)
    if m.sender_id != user.id and not _is_admin(me):
        raise HTTPException(403, "You can only delete your own messages")
    m.deleted, m.body = True, None
    db.execute(delete(MeetingReaction).where(MeetingReaction.message_id == msg_id))
    if m.file_stored:
        (config.UPLOAD_DIR / m.file_stored).unlink(missing_ok=True)
        m.file_stored = None
    db.commit()
    _bcast(m.meeting_id, "chat", {"type": "update", "message": _one(db, m)})


@router.get("/messages/{msg_id}/file")
def message_file(msg_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _, _, m = _msg(db, msg_id, user)
    path = config.UPLOAD_DIR / (m.file_stored or "missing")
    if m.deleted or not m.file_stored or not path.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=m.file_name, content_disposition_type="inline" if m.kind == "image" else "attachment")


# ===================================================================== private notes + screenshots
class NoteIn(BaseModel):
    body: str = Field(max_length=20000)


@router.get("/{mid}/notes")
def get_notes(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, mid, user)
    n = db.get(MeetingNote, (mid, user.id))
    return {"body": n.body if n else "", "updated_at": iso(n.updated_at) if n else None}


@router.put("/{mid}/notes")
def put_notes(mid: int, body: NoteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, mid, user)
    n = db.get(MeetingNote, (mid, user.id))
    if not n:
        n = MeetingNote(meeting_id=mid, user_id=user.id)
        db.add(n)
    n.body, n.updated_at = body.body, now_utc().replace(tzinfo=None)
    db.commit()
    return {"saved": True}


@router.post("/{mid}/shots", status_code=201)
async def add_shot(mid: int, file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, mid, user)
    if db.scalar(select(func.count()).select_from(MeetingShot).where(MeetingShot.meeting_id == mid, MeetingShot.user_id == user.id)) >= 100:
        raise HTTPException(409, "You can keep up to 100 screenshots per meeting. Delete some first.")
    stored = await save_upload(file, "image", SHOT_MAX)
    s = MeetingShot(meeting_id=mid, user_id=user.id, file_stored=stored.stored_name)
    db.add(s)
    db.commit()
    return {"id": s.id, "created_at": iso(s.created_at)}


@router.get("/{mid}/shots")
def list_shots(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, mid, user)
    return [{"id": s.id, "created_at": iso(s.created_at)} for s in db.scalars(select(MeetingShot).where(MeetingShot.meeting_id == mid, MeetingShot.user_id == user.id).order_by(MeetingShot.id.desc()))]


def _shot(db: Session, sid: int, user: User) -> MeetingShot:
    s = db.get(MeetingShot, sid)
    if not s or s.user_id != user.id:                      # private: nobody else, not even the host, can see it
        raise HTTPException(404, "Screenshot not found")
    return s


@router.get("/shots/{sid}/file")
def shot_file(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _shot(db, sid, user)
    return FileResponse(config.UPLOAD_DIR / s.file_stored, filename=f"meeting-screenshot-{s.id}.png", content_disposition_type="inline")


@router.delete("/shots/{sid}", status_code=204)
def delete_shot(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _shot(db, sid, user)
    (config.UPLOAD_DIR / s.file_stored).unlink(missing_ok=True)
    db.delete(s)
    db.commit()


# ===================================================================== polls
class PollIn(BaseModel):
    question: NonBlank = Field(min_length=1, max_length=200)
    options: list[str] = Field(min_length=2, max_length=8)
    multiple: bool = False


def _poll_out(db: Session, p: MeetingPoll, user: User) -> dict:
    opts = db.scalars(select(MeetingPollOption).where(MeetingPollOption.poll_id == p.id).order_by(MeetingPollOption.position)).all()
    votes = db.execute(select(MeetingPollVote.option_id, func.count()).where(MeetingPollVote.poll_id == p.id).group_by(MeetingPollVote.option_id)).all()
    count = dict(votes)
    mine = set(db.scalars(select(MeetingPollVote.option_id).where(MeetingPollVote.poll_id == p.id, MeetingPollVote.user_id == user.id)))
    voters = db.scalar(select(func.count(func.distinct(MeetingPollVote.user_id))).where(MeetingPollVote.poll_id == p.id))
    return {"id": p.id, "question": p.question, "multiple": p.multiple, "open": p.open, "created_at": iso(p.created_at), "total_voters": voters,
            "options": [{"id": o.id, "text": o.label, "votes": count.get(o.id, 0), "mine": o.id in mine} for o in opts]}


@router.post("/{mid}/polls", status_code=201)
def create_poll(mid: int, body: PollIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, _ = _admin(db, mid, user)
    if mt.status == "ended":
        raise HTTPException(409, "This meeting has ended")
    options = [o.strip() for o in body.options if o.strip()]
    if len(options) < 2:
        raise HTTPException(422, "Give at least two options")
    p = MeetingPoll(meeting_id=mid, created_by=user.id, question=body.question.strip(), multiple=body.multiple)
    db.add(p)
    db.flush()
    db.add_all(MeetingPollOption(poll_id=p.id, label=o[:100], position=i) for i, o in enumerate(options))
    db.commit()
    _bcast(mid, "activity", {"kind": "poll", "id": p.id, "new": True, "question": p.question})
    return _poll_out(db, p, user)


@router.get("/{mid}/polls")
def list_polls(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, mid, user)
    return [_poll_out(db, p, user) for p in db.scalars(select(MeetingPoll).where(MeetingPoll.meeting_id == mid).order_by(MeetingPoll.id.desc()))]


class VoteIn(BaseModel):
    option_ids: list[int] = Field(max_length=8)


def _poll(db: Session, pid: int, user: User) -> tuple[Meeting, MeetingMember, MeetingPoll]:
    p = db.get(MeetingPoll, pid)
    if not p:
        raise HTTPException(404, "Poll not found")
    mt, me = _member(db, p.meeting_id, user)
    return mt, me, p


@router.put("/polls/{pid}/vote")
def vote(pid: int, body: VoteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me, p = _poll(db, pid, user)
    _in_call(mt, me)
    if not p.open:
        raise HTTPException(409, "This poll is closed")
    valid = set(db.scalars(select(MeetingPollOption.id).where(MeetingPollOption.poll_id == pid)))
    ids = set(body.option_ids)
    if not ids <= valid or (len(ids) > 1 and not p.multiple):
        raise HTTPException(422, "Pick a valid option" if len(ids) <= 1 else "Pick only one option")
    db.execute(delete(MeetingPollVote).where(MeetingPollVote.poll_id == pid, MeetingPollVote.user_id == user.id))
    db.add_all(MeetingPollVote(poll_id=pid, option_id=i, user_id=user.id) for i in ids)
    db.commit()
    _bcast(p.meeting_id, "activity", {"kind": "poll", "id": pid})
    return _poll_out(db, p, user)


@router.post("/polls/{pid}/close")
def close_poll(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me, p = _poll(db, pid, user)
    if not _is_admin(me):
        raise HTTPException(403, "Only the host or invited teachers can close a poll")
    p.open = False
    db.commit()
    _bcast(p.meeting_id, "activity", {"kind": "poll", "id": pid})
    return _poll_out(db, p, user)


@router.delete("/polls/{pid}", status_code=204)
def delete_poll(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me, p = _poll(db, pid, user)
    if not _is_admin(me):
        raise HTTPException(403, "Only the host or invited teachers can delete a poll")
    mid = p.meeting_id
    db.delete(p)
    db.commit()
    _bcast(mid, "activity", {"kind": "poll", "id": pid})


# ===================================================================== Q&A
class QuestionIn(BaseModel):
    text: NonBlank = Field(min_length=1, max_length=300)


def _q_out(db: Session, user: User) -> callable:
    def build(mid: int) -> list[dict]:
        rows = db.execute(select(MeetingQuestion, User).join(User, User.id == MeetingQuestion.user_id).where(MeetingQuestion.meeting_id == mid)).all()
        votes = defaultdict(set)
        for qid, uid in db.execute(select(MeetingQuestionVote.question_id, MeetingQuestionVote.user_id).where(MeetingQuestionVote.question_id.in_([q.id for q, _ in rows]))) if rows else []:
            votes[qid].add(uid)
        out = [{"id": q.id, "text": q.body, "author": {"id": u.id, "name": u.name}, "votes": len(votes[q.id]), "voted": user.id in votes[q.id], "answered": q.answered, "created_at": iso(q.created_at)} for q, u in rows]
        return sorted(out, key=lambda x: (x["answered"], -x["votes"], x["created_at"]))
    return build


@router.get("/{mid}/questions")
def list_questions(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, mid, user)
    return _q_out(db, user)(mid)


@router.post("/{mid}/questions", status_code=201)
def ask(mid: int, body: QuestionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _member(db, mid, user)
    _in_call(mt, me)
    if not mt.chat_on and not _is_admin(me):
        raise HTTPException(403, "The host turned chat and questions off for guests")
    if db.scalar(select(func.count()).select_from(MeetingQuestion).where(MeetingQuestion.meeting_id == mid, MeetingQuestion.user_id == user.id, MeetingQuestion.answered.is_(False))) >= 5:
        raise HTTPException(429, "You already have 5 open questions. Wait for answers first.")
    q = MeetingQuestion(meeting_id=mid, user_id=user.id, body=body.text.strip())
    db.add(q)
    db.commit()
    _bcast(mid, "activity", {"kind": "qa"})
    return _q_out(db, user)(mid)


def _question(db: Session, qid: int, user: User) -> tuple[Meeting, MeetingMember, MeetingQuestion]:
    q = db.get(MeetingQuestion, qid)
    if not q:
        raise HTTPException(404, "Question not found")
    mt, me = _member(db, q.meeting_id, user)
    return mt, me, q


@router.put("/questions/{qid}/vote")
def vote_question(qid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me, q = _question(db, qid, user)
    _in_call(mt, me)
    cur = db.get(MeetingQuestionVote, (qid, user.id))
    if cur:
        db.delete(cur)
    else:
        db.add(MeetingQuestionVote(question_id=qid, user_id=user.id))
    db.commit()
    _bcast(q.meeting_id, "activity", {"kind": "qa"})
    return _q_out(db, user)(q.meeting_id)


class AnsweredIn(BaseModel):
    answered: bool


@router.put("/questions/{qid}/answered")
def mark_answered(qid: int, body: AnsweredIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me, q = _question(db, qid, user)
    if not _is_admin(me):
        raise HTTPException(403, "Only the host or invited teachers can mark a question answered")
    q.answered = body.answered
    db.commit()
    _bcast(q.meeting_id, "activity", {"kind": "qa"})
    return _q_out(db, user)(q.meeting_id)


@router.delete("/questions/{qid}", status_code=204)
def delete_question(qid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me, q = _question(db, qid, user)
    if q.user_id != user.id and not _is_admin(me):
        raise HTTPException(403, "You can only delete your own question")
    mid = q.meeting_id
    db.delete(q)
    db.commit()
    _bcast(mid, "activity", {"kind": "qa"})


# ===================================================================== recording (host's browser captures, uploads in chunks)
def _rec_out(r: MeetingRecording, starter: str | None = None) -> dict:
    return {"id": r.id, "meeting_id": r.meeting_id, "status": r.status, "size": r.size, "duration_s": r.duration_s, "started_at": iso(r.started_at), "by": starter}


def _finish_recording(db: Session, mt: Meeting, duration_s: int | None = None) -> dict | None:
    r = db.get(MeetingRecording, mt.recording_id) if mt.recording_id else None
    mt.recording_id = None
    if not r:
        return None
    if r.chunks == 0:
        (config.UPLOAD_DIR / r.file_stored).unlink(missing_ok=True)
        db.delete(r)
        return None
    r.status, r.ended_at = "ready", now_utc().replace(tzinfo=None)
    r.duration_s = duration_s if duration_s is not None else max(0, int((r.ended_at - r.started_at).total_seconds()))
    return _rec_out(r)


@router.post("/{mid}/recording/start", status_code=201)
def start_recording(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _admin(db, mid, user)
    if mt.status != "live":
        raise HTTPException(409, "Start the meeting before recording")
    if mt.recording_id:
        raise HTTPException(409, "This meeting is already being recorded")
    (config.UPLOAD_DIR / "meetings").mkdir(parents=True, exist_ok=True)
    r = MeetingRecording(meeting_id=mid, started_by=user.id, file_stored=f"meetings/{uuid.uuid4().hex}.webm")
    db.add(r)
    db.flush()
    mt.recording_id = r.id
    db.commit()
    _bcast(mid, "recording", {"on": True, "by": user.name, "since": iso(r.started_at)})
    return _rec_out(r, user.name)


@router.put("/{mid}/recording/{rid}/chunk")
async def recording_chunk(mid: int, rid: int, request: Request, seq: int = Query(ge=0), user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _admin(db, mid, user)
    r = db.get(MeetingRecording, rid)
    if not r or r.meeting_id != mid or r.status != "recording" or r.started_by != user.id:
        raise HTTPException(404, "Recording not found")
    if int(request.headers.get("content-length") or 0) > CHUNK_MAX:
        raise HTTPException(413, "Chunk too large")
    data = await request.body()
    if not data or len(data) > CHUNK_MAX:
        raise HTTPException(400, "Empty or oversized chunk")
    if seq != r.chunks:
        raise HTTPException(409, f"Expected chunk {r.chunks}")
    if seq == 0 and not data.startswith(bytes([0x1A, 0x45, 0xDF, 0xA3])):
        raise HTTPException(415, "Not a WebM recording")
    if r.size + len(data) > REC_MAX:
        raise HTTPException(413, "Recording is too large (2 GB limit)")
    with open(config.UPLOAD_DIR / r.file_stored, "ab") as f:
        f.write(data)
    r.chunks, r.size = r.chunks + 1, r.size + len(data)
    db.commit()
    return {"chunks": r.chunks}


class StopIn(BaseModel):
    duration_s: int | None = Field(default=None, ge=0, le=60 * 60 * 24)


@router.post("/{mid}/recording/stop")
def stop_recording(mid: int, body: StopIn | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _admin(db, mid, user)
    out = _finish_recording(db, mt, body.duration_s if body else None)
    db.commit()
    _bcast(mid, "recording", {"on": False})
    return {"saved": bool(out), "recording": out}


@router.get("/{mid}/recordings")
def list_recordings(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _member(db, mid, user)
    rows = db.execute(select(MeetingRecording, User).join(User, User.id == MeetingRecording.started_by).where(MeetingRecording.meeting_id == mid, MeetingRecording.status == "ready")
                      .order_by(MeetingRecording.id.desc())).all()
    return [_rec_out(r, u.name) | {"can_delete": me.role == "host"} for r, u in rows]


def _rec_token(rid: int, uid: int) -> str:
    return jwt.encode({"kind": "rec", "rid": rid, "uid": uid, "exp": datetime.now(timezone.utc) + timedelta(hours=2)}, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


@router.post("/recordings/{rid}/url")
def recording_url(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A short-lived link a <video> tag can use (it cannot send the sign-in header). Only for invited people."""
    r = db.get(MeetingRecording, rid)
    if not r or r.status != "ready":
        raise HTTPException(404, "Recording not found")
    _member(db, r.meeting_id, user)
    return {"url": f"/api/meetings/recordings/{rid}/stream?t={_rec_token(rid, user.id)}"}


@router.get("/recordings/{rid}/stream")
def recording_stream(rid: int, t: str, db: Session = Depends(get_db)):
    try:
        data = jwt.decode(t, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(401, "This link expired. Open the recording again.")
    r = db.get(MeetingRecording, rid)
    me = db.get(MeetingMember, (r.meeting_id, data.get("uid"))) if r else None
    if data.get("kind") != "rec" or data.get("rid") != rid or not r or r.status != "ready" or not me or me.state == "removed":
        raise HTTPException(404, "Recording not found")
    path = config.UPLOAD_DIR / r.file_stored
    if not path.is_file():
        raise HTTPException(404, "Recording file is missing")
    return FileResponse(path, media_type="video/webm", content_disposition_type="inline", filename=f"meeting-{r.meeting_id}-recording-{r.id}.webm")


@router.delete("/recordings/{rid}", status_code=204)
def delete_recording(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.get(MeetingRecording, rid)
    if not r:
        raise HTTPException(404, "Recording not found")
    mt, me = _member(db, r.meeting_id, user)
    if me.role != "host":
        raise HTTPException(403, "Only the host can delete a recording")
    (config.UPLOAD_DIR / r.file_stored).unlink(missing_ok=True)
    db.delete(r)
    db.commit()


# ===================================================================== attendance, leaving, inviting
@router.post("/{mid}/leave", status_code=204)
def leave(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _, me = _get(db, mid, user)
    if me.joined_at and me.left_at is None:
        me.seconds += max(0, int((now_utc().replace(tzinfo=None) - me.joined_at).total_seconds()))
        me.left_at = now_utc().replace(tzinfo=None)
        db.commit()


STATUS_ORDER = {"host": 0, "cohost": 1, "guest": 2}


def _local(dt, tz: int) -> str:
    return (dt + timedelta(minutes=tz)).strftime("%Y-%m-%d %H:%M:%S") if dt else ""


def _tz_label(tz: int) -> str:
    sign = "+" if tz >= 0 else "-"
    return f"UTC{sign}{abs(tz) // 60:02d}:{abs(tz) % 60:02d}"


def _attendance(db: Session, mt: Meeting, viewer: User, tz: int = 0) -> dict:
    """The roll call: everyone invited, present or absent, with when they came, how long they stayed and how they took part.
    Student ID numbers and email are included only when the viewer is a teacher (students never see each other's)."""
    now = now_utc().replace(tzinfo=None)
    end = mt.ended_at or now
    length = max(0.0, (end - mt.started_at).total_seconds() / 60) if mt.started_at else 0.0
    chat = dict(db.execute(select(MeetingMessage.sender_id, func.count()).where(MeetingMessage.meeting_id == mt.id, MeetingMessage.deleted.is_(False)).group_by(MeetingMessage.sender_id)).all())
    asked = dict(db.execute(select(MeetingQuestion.user_id, func.count()).where(MeetingQuestion.meeting_id == mt.id).group_by(MeetingQuestion.user_id)).all())
    voted = dict(db.execute(select(MeetingPollVote.user_id, func.count(func.distinct(MeetingPollVote.poll_id))).join(MeetingPoll, MeetingPoll.id == MeetingPollVote.poll_id)
                            .where(MeetingPoll.meeting_id == mt.id).group_by(MeetingPollVote.user_id)).all())
    teacher_view = viewer.role == "teacher"
    rows = []
    for m, u in db.execute(select(MeetingMember, User).join(User, User.id == MeetingMember.user_id).where(MeetingMember.meeting_id == mt.id)).all():
        live = mt.status == "live" and m.left_at is None and m.joined_at is not None
        secs = m.seconds + (int((now - m.joined_at).total_seconds()) if live else 0)
        status = "Removed" if m.state == "removed" else "Denied entry" if m.state == "denied" else "Waiting (never admitted)" if m.state == "waiting" and not m.joins else "Present" if m.joins else "Absent"
        prof = u.student or u.teacher
        row = {"id": u.id, "name": u.name, "role": "Host" if m.role == "host" else "Teacher" if u.role == "teacher" else "Student", "status": status, "joins": m.joins or 0,
               "first_joined": _local(m.first_joined_at or (m.joined_at if m.joins else None), tz), "last_joined": _local(m.joined_at if m.joins else None, tz),
               "last_left": _local(m.left_at, tz), "minutes": round(secs / 60, 1), "percent": min(100, round(secs / 60 * 100 / length)) if length >= 1 and m.joins else None,
               "in_call": bool(live), "messages": chat.get(u.id, 0), "questions": asked.get(u.id, 0), "polls": voted.get(u.id, 0),
               "class": f"{u.student.branch} · Year {u.student.year} · {u.student.section}" + (f"/{u.student.subsection}" if u.student.subsection else "") if u.student else (u.teacher.department if u.teacher else "")}
        if teacher_view:
            row.update({"email": u.email, "phone": prof.phone if prof.phone_public and prof.phone else "",
                        "id_number": u.teacher.teacher_id if u.teacher else "", "crn": u.student.crn if u.student else "", "urn": u.student.urn if u.student else "",
                        "roll_number": u.student.roll_number if u.student else "", "year": u.student.year if u.student else "", "branch": u.student.branch if u.student else "",
                        "section": (u.student.section + (("/" + u.student.subsection) if u.student.subsection else "")) if u.student else ""})
        rows.append((STATUS_ORDER.get(m.role, 2), 0 if row["role"] == "Student" else -1, row))
    rows = [r for _, _, r in sorted(rows, key=lambda x: (x[0], x[1], x[2]["name"].lower()))]
    present = sum(1 for r in rows if r["status"] == "Present")
    host = db.get(User, mt.host_id)
    return {"meeting": {"id": mt.id, "title": mt.title, "code": mt.code, "host": host.name, "status": mt.status, "mode": mt.mode, "started": _local(mt.started_at, tz), "ended": _local(mt.ended_at, tz),
                        "scheduled": _local(mt.scheduled_at, tz), "duration_min": round(length, 1), "timezone": _tz_label(tz), "invited": len(rows) - 0, "present": present,
                        "absent": sum(1 for r in rows if r["status"] == "Absent")},
            "identity": teacher_view, "rows": rows}


@router.get("/{mid}/attendance")
def attendance(mid: int, tz: int = Query(0, ge=-840, le=840), user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, _ = _admin(db, mid, user)
    return _attendance(db, mt, user, tz)


@router.get("/{mid}/attendance.csv")
def attendance_csv(mid: int, tz: int = Query(0, ge=-840, le=840), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The attendance sheet as a spreadsheet file: a few lines about the meeting, then one line per invited person. Opens in Excel."""
    mt, _ = _admin(db, mid, user)
    data = _attendance(db, mt, user, tz)
    info, rows, identity = data["meeting"], data["rows"], data["identity"]
    from ..services.formexport import csv_safe as safe                                          # spreadsheets run cells starting with = + - @ as formulas
    buf = io.StringIO()
    w = csv.writer(buf)
    for k, v in (("Meeting", info["title"]), ("Meeting code", info["code"]), ("Host", info["host"]), ("Type", "Class (viewers raise a hand to speak)" if info["mode"] == "class" else "Open meeting"),
                 ("Scheduled for", info["scheduled"]), ("Started", info["started"]), ("Ended", info["ended"] or ("In progress" if info["status"] == "live" else "")), ("Length (minutes)", info["duration_min"]),
                 ("Invited", info["invited"]), ("Present", info["present"]), ("Absent", info["absent"]), ("Times are in", info["timezone"])):
        w.writerow([k, safe(v)])
    w.writerow([])
    head = ["No.", "Name", "Role", "Status"] + (["Email", "Teacher ID", "CRN", "URN", "Roll number", "Year", "Branch", "Section", "Phone (if shared)"] if identity else ["Class / department"]) + \
           ["First joined", "Last joined", "Last left", "Times joined", "Minutes in call", "Attendance %", "Still in call", "Chat messages", "Questions asked", "Polls answered"]
    w.writerow(head)
    for i, r in enumerate(rows, 1):
        mid_cols = [r["email"], r["id_number"], r["crn"], r["urn"], r["roll_number"], r["year"], r["branch"], r["section"], r["phone"]] if identity else [r["class"]]
        w.writerow([i, safe(r["name"]), r["role"], r["status"]] + [safe(c) for c in mid_cols] +
                   [r["first_joined"], r["last_joined"], r["last_left"], r["joins"], r["minutes"], "" if r["percent"] is None else r["percent"], "yes" if r["in_call"] else "no", r["messages"], r["questions"], r["polls"]])
    body = ("\ufeff" + buf.getvalue()).encode("utf-8")                                      # the byte-order mark makes Excel read names with accents correctly
    return Response(body, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="attendance-{mt.code}.csv"'})


class InviteIn(BaseModel):
    audience: AudienceFilter | None = None
    member_ids: list[int] = Field(default=[], max_length=MAX_INVITED)


@router.post("/{mid}/invite")
def invite_more(mid: int, body: InviteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, _ = _admin(db, mid, user)
    if mt.status == "ended":
        raise HTTPException(409, "This meeting has ended")
    if body.audience is not None and user.role != "teacher":
        raise HTTPException(403, "Only teachers can invite a whole class")
    ids = set(body.member_ids) | (set(resolve_student_ids(db, body.audience)) if body.audience is not None else set())
    have = {m.user_id for m in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid))}
    people = [u for u in db.scalars(select(User).where(User.id.in_(ids - have), User.is_active.is_(True)))] if ids - have else []
    if len(have) + len(people) > MAX_INVITED:
        raise HTTPException(422, f"A meeting can have at most {MAX_INVITED} invited people")
    db.add_all(MeetingMember(meeting_id=mid, user_id=u.id, role="cohost" if u.role == "teacher" else "guest") for u in people)
    notify(db, [u.id for u in people], "meeting", f"{user.name} invited you to “{mt.title}”", "Open Meetings to join", "meetings")
    db.commit()
    return {"added": len(people), "already": len(ids & have)}
