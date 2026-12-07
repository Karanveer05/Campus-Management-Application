"""Live meetings. Anyone can start one and invite people; only invited people can join (no open links).

Roles: the host and invited teachers moderate. In a *class* meeting everyone else watches and the host lets people speak after they raise a hand
(this is what keeps 50+ people smooth); in an *open* meeting everyone may use camera and mic. The media itself flows through LiveKit."""
import json
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NonBlank
from ..deps import current_user
from ..models import Meeting, MeetingMember, MeetingRecording, User
from ..services import livekit
from ..services.chat_core import person
from ..services.common import iso, now_utc, parse_client_dt
from ..services.notify import notify
from ..services.targeting import AudienceFilter, resolve_student_ids

router = APIRouter(prefix="/api/meetings", tags=["meetings"])
MAX_INVITED = 300
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def _code() -> str:
    return "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3))


def _is_admin(m: MeetingMember) -> bool:
    return m.role in ("host", "cohost")


def _get(db: Session, mid: int, user: User) -> tuple[Meeting, MeetingMember]:
    me = db.get(MeetingMember, (mid, user.id))
    meeting = db.get(Meeting, mid)
    if not me or not meeting:
        raise HTTPException(404, "Meeting not found")
    return meeting, me


def _admin(db: Session, mid: int, user: User) -> tuple[Meeting, MeetingMember]:
    meeting, me = _get(db, mid, user)
    if not _is_admin(me):
        raise HTTPException(403, "Only the host or invited teachers can do that")
    return meeting, me


def guest_sources(mt: Meeting) -> list[str]:
    """What a non-host who may publish is allowed to publish, from the Host controls switches."""
    out = []
    if mt.cam_on:
        out.append("camera")
    if mt.mic_on:
        out.append("microphone")
    if mt.present_on:
        out += ["screen_share", "screen_share_audio"]
    return out


def _can_publish(meeting: Meeting, m: MeetingMember) -> bool:
    return _is_admin(m) or meeting.mode == "open" or m.speaker


def _meta(m: MeetingMember) -> str:
    return json.dumps({"role": m.role, "hand": m.hand})


def _push(room: str, fn, *a) -> None:
    """Tell LiveKit about a change; if nobody is in the room yet that's fine, the next join ticket carries the new state."""
    try:
        fn(room, *a)
    except livekit.MediaServerError:
        pass


def _out(db: Session, meeting: Meeting, me: MeetingMember, full: bool = False) -> dict:
    host = db.get(User, meeting.host_id)
    d = {"id": meeting.id, "code": meeting.code, "title": meeting.title, "mode": meeting.mode, "status": meeting.status, "lobby": meeting.lobby, "locked": meeting.locked,
         "scheduled_at": iso(meeting.scheduled_at), "started_at": iso(meeting.started_at), "created_at": iso(meeting.created_at), "ended_at": iso(meeting.ended_at), "host": {"id": host.id, "name": host.name, "role": host.role},
         "my_role": me.role, "my_state": me.state, "can_publish": _can_publish(meeting, me), "invited": db.scalar(select(func.count()).select_from(MeetingMember).where(MeetingMember.meeting_id == meeting.id)),
         "chat_on": meeting.chat_on, "present_on": meeting.present_on, "mic_on": meeting.mic_on, "cam_on": meeting.cam_on, "recording": None,
         "recordings": db.scalar(select(func.count()).select_from(MeetingRecording).where(MeetingRecording.meeting_id == meeting.id, MeetingRecording.status == "ready"))}
    if meeting.recording_id:
        r = db.get(MeetingRecording, meeting.recording_id)
        if r:
            d["recording"] = {"on": True, "by": db.get(User, r.started_by).name, "since": iso(r.started_at)}
    if full and _is_admin(me):
        rows = db.execute(select(MeetingMember, User).join(User, User.id == MeetingMember.user_id).where(MeetingMember.meeting_id == meeting.id).order_by(User.name)).all()
        d["members"] = [{"id": u.id, "name": u.name, "user_role": u.role, "role": m.role, "state": m.state, "speaker": m.speaker, "hand": m.hand} for m, u in rows]
        d["waiting"] = [x for x in d["members"] if x["state"] == "waiting"]
    return d


# ================================================================== list / create
@router.get("")
def my_meetings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Meeting, MeetingMember).join(MeetingMember, MeetingMember.meeting_id == Meeting.id)       # every meeting you were part of, finished ones included
                      .where(MeetingMember.user_id == user.id, MeetingMember.state != "removed")
                      .order_by(Meeting.id.desc()).limit(200)).all()
    order = {"live": 0, "scheduled": 1, "ended": 2}
    return sorted((_out(db, mt, me) for mt, me in rows), key=lambda x: (order[x["status"]], x["scheduled_at"] or "9", -x["id"]))


class MeetingIn(BaseModel):
    title: NonBlank = Field(min_length=1, max_length=120)
    mode: str = Field(default="class", pattern="^(class|open)$")
    scheduled_at: str | None = None
    lobby: bool = False
    audience: AudienceFilter | None = None            # teachers: invite whole classes
    member_ids: list[int] = Field(default=[], max_length=MAX_INVITED)


@router.post("", status_code=201)
def create(body: MeetingIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.audience is not None and user.role != "teacher":
        raise HTTPException(403, "Only teachers can invite a whole class. Pick people by name instead.")
    ids = set(body.member_ids) | (set(resolve_student_ids(db, body.audience)) if body.audience is not None else set())
    ids.discard(user.id)
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids), User.is_active.is_(True)))} if ids else {}
    if not people:
        raise HTTPException(422, "Invite at least one person")
    if len(people) > MAX_INVITED:
        raise HTTPException(422, f"A meeting can have at most {MAX_INVITED} invited people")
    when = parse_client_dt(body.scheduled_at) if body.scheduled_at else None
    mt = Meeting(code=_code(), title=body.title.strip(), host_id=user.id, mode=body.mode, scheduled_at=when, lobby=body.lobby)
    db.add(mt)
    db.flush()
    db.add(MeetingMember(meeting_id=mt.id, user_id=user.id, role="host", state="admitted"))
    db.add_all(MeetingMember(meeting_id=mt.id, user_id=u.id, role="cohost" if u.role == "teacher" else "guest") for u in people.values())
    notify(db, people.keys(), "meeting", f"{user.name} invited you to “{mt.title}”", "Open Meetings to join", "meetings")
    db.commit()
    return _out(db, mt, db.get(MeetingMember, (mt.id, user.id)), full=True)


@router.get("/{mid}")
def details(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _get(db, mid, user)
    d = _out(db, mt, me, full=True)
    for w in d.get("waiting", []):                                   # who is asking to join: class, and CRN / URN / roll number when the viewer is a teacher
        who = db.get(User, w["id"])
        w["info"] = person(who, user)
    return d


# ================================================================== joining
@router.post("/{mid}/join")
def join(mid: int, request: Request, again: bool = Query(False), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Idempotent: call it again to check on a waiting request. state: ready (ticket included) | waiting (host must admit) | denied (host said no) | not_started."""
    mt, me = _get(db, mid, user)
    if mt.status == "ended":
        raise HTTPException(410, "This meeting has ended")
    if me.state == "removed":
        raise HTTPException(403, "The host removed you from this meeting")
    if me.state == "denied":                               # the host said no: stay out until the person asks again on purpose
        if not again:
            return {"state": "denied", "meeting": _out(db, mt, me)}
        me.state = "invited"
    admin = _is_admin(me)
    if not admin and mt.status != "live":
        return {"state": "not_started", "meeting": _out(db, mt, me)}
    if mt.locked and not admin and me.state != "admitted":
        raise HTTPException(403, "The host locked this meeting")
    if not admin and mt.lobby and me.state != "admitted":
        if me.state != "waiting":
            me.state, me.asked_at = "waiting", now_utc()
            db.commit()
        return {"state": "waiting", "meeting": _out(db, mt, me)}
    if not livekit.is_up():
        raise HTTPException(503, "The meeting server is not running. Ask an admin to start it (start_meetings.bat).")
    me.state, me.joined_at, me.left_at, me.joins = "admitted", now_utc(), None, (me.joins or 0) + 1
    if me.first_joined_at is None:
        me.first_joined_at = me.joined_at
    if admin and mt.status == "scheduled":
        mt.status, mt.started_at = "live", now_utc()
        guests = db.scalars(select(MeetingMember.user_id).where(MeetingMember.meeting_id == mid, MeetingMember.user_id != user.id)).all()
        notify(db, guests, "meeting", f"“{mt.title}” is live", f"{user.name} started the meeting. Join now.", "meetings")
    db.commit()
    room, publish = livekit.room_name(mid), _can_publish(mt, me)
    return {"state": "ready", "meeting": _out(db, mt, me), "url": livekit.public_url(request.headers.get("host", "localhost")), "identity": str(user.id),
            "token": livekit.ticket(room, str(user.id), user.name, can_publish=publish, admin=admin, metadata=_meta(me), sources=None if admin else guest_sources(mt))}


class HandIn(BaseModel):
    up: bool


@router.post("/{mid}/hand")
def hand(mid: int, body: HandIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _get(db, mid, user)
    if me.state != "admitted" or mt.status != "live":
        raise HTTPException(409, "Join the meeting first")
    me.hand = body.up
    db.commit()
    _push(livekit.room_name(mid), livekit.set_metadata, str(user.id), {"role": me.role, "hand": me.hand})
    return {"hand": me.hand}


# ================================================================== host controls
@router.post("/{mid}/admit/{uid}")
def admit(mid: int, uid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _admin(db, mid, user)
    target = db.get(MeetingMember, (mid, uid))
    if not target or target.state == "removed":
        raise HTTPException(404, "That person is not waiting")
    target.state = "admitted"
    db.commit()
    return {"ok": True}


@router.post("/{mid}/admit-all")
def admit_all(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _admin(db, mid, user)
    n = 0
    for t in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.state == "waiting")):
        t.state, n = "admitted", n + 1
    db.commit()
    return {"admitted": n}


@router.post("/{mid}/deny/{uid}")
def deny(mid: int, uid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _admin(db, mid, user)
    target = db.get(MeetingMember, (mid, uid))
    if target and target.state == "waiting":
        target.state = "denied"
        db.commit()
    return {"ok": True}


@router.post("/{mid}/remove/{uid}")
def remove(mid: int, uid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _admin(db, mid, user)
    target = db.get(MeetingMember, (mid, uid))
    if not target or uid == mt.host_id or (target.role == "cohost" and me.role != "host"):
        raise HTTPException(403, "You can't remove this person")
    target.state, target.hand, target.speaker = "removed", False, False
    db.commit()
    _push(livekit.room_name(mid), livekit.remove, str(uid))
    return {"ok": True}


class SpeakerIn(BaseModel):
    on: bool


@router.post("/{mid}/speaker/{uid}")
def speaker(mid: int, uid: int, body: SpeakerIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Class mode: let a person use camera and mic (or take it away). Applies live, no reconnect."""
    mt, _ = _admin(db, mid, user)
    target = db.get(MeetingMember, (mid, uid))
    if not target or target.state != "admitted":
        raise HTTPException(404, "That person is not in the meeting")
    target.speaker = body.on
    if body.on:
        target.hand = False
    db.commit()
    room = livekit.room_name(mid)
    if not _is_admin(target) and mt.mode == "class":
        _push(room, livekit.set_permissions, str(uid), body.on, guest_sources(mt))
    _push(room, livekit.set_metadata, str(uid), {"role": target.role, "hand": target.hand})
    return {"speaker": target.speaker}


@router.post("/{mid}/mute/{uid}")
def mute_one(mid: int, uid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Mute one person's microphone (Meet: the mute button on a person's row or tile). Hosts and invited teachers only."""
    mt, me = _admin(db, mid, user)
    target = db.get(MeetingMember, (mid, uid))
    if not target or target.state != "admitted":
        raise HTTPException(404, "That person is not in the meeting")
    try:
        n = livekit.mute_user(livekit.room_name(mid), str(uid))
    except livekit.MediaServerError as e:
        raise HTTPException(503, str(e))
    return {"muted": n}


@router.post("/{mid}/mute-all")
def mute_all(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, _ = _admin(db, mid, user)
    admins = {str(i) for i in db.scalars(select(MeetingMember.user_id).where(MeetingMember.meeting_id == mid, MeetingMember.role.in_(("host", "cohost"))))}
    try:
        n = livekit.mute_everyone_except(livekit.room_name(mid), admins)
    except livekit.MediaServerError as e:
        raise HTTPException(503, str(e))
    if mt.mode == "class":                                   # in class mode muting also takes speaking rights back
        for t in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.speaker.is_(True))):
            t.speaker = False
            _push(livekit.room_name(mid), livekit.set_permissions, str(t.user_id), False, guest_sources(mt))
        db.commit()
    return {"muted": n}


class SettingsIn(BaseModel):
    lobby: bool | None = None
    locked: bool | None = None
    chat_on: bool | None = None
    present_on: bool | None = None
    mic_on: bool | None = None
    cam_on: bool | None = None


@router.put("/{mid}/settings")
def settings(mid: int, body: SettingsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _admin(db, mid, user)
    if body.lobby is not None:
        mt.lobby = body.lobby
    if body.locked is not None:
        mt.locked = body.locked
    if body.chat_on is not None:
        mt.chat_on = body.chat_on
    before = guest_sources(mt)
    for k in ("present_on", "mic_on", "cam_on"):
        if getattr(body, k) is not None:
            setattr(mt, k, getattr(body, k))
    changed_present = guest_sources(mt) != before
    db.commit()
    if changed_present:                                    # apply to people who can already publish, without making them rejoin
        room = livekit.room_name(mid)
        for g in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.state == "admitted", MeetingMember.role == "guest")):
            if _can_publish(mt, g):
                _push(room, livekit.set_permissions, str(g.user_id), True, guest_sources(mt))
    livekit.send_data(livekit.room_name(mid), "settings", {"chat_on": mt.chat_on, "present_on": mt.present_on, "mic_on": mt.mic_on, "cam_on": mt.cam_on, "lobby": mt.lobby, "locked": mt.locked})
    return _out(db, mt, me, full=True)


@router.post("/{mid}/end")
def end_for_all(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mt, me = _get(db, mid, user)
    if me.role != "host":
        raise HTTPException(403, "Only the host can end the meeting for everyone")
    mt.status, mt.ended_at = "ended", now_utc()
    for g in db.scalars(select(MeetingMember).where(MeetingMember.meeting_id == mid, MeetingMember.joined_at.is_not(None), MeetingMember.left_at.is_(None))):
        g.seconds += max(0, int((mt.ended_at - g.joined_at).total_seconds()))
        g.left_at = mt.ended_at
    from .meeting_extra import _finish_recording
    _finish_recording(db, mt)
    db.commit()
    livekit.end(livekit.room_name(mid))
    return {"ok": True}
