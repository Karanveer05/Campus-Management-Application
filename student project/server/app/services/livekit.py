"""Talking to the LiveKit media server: join tickets (signed JWTs) and room controls (its HTTP admin API).

Browsers only ever hold a ticket for one room with exactly the permissions they were given; the secret never leaves this server."""
import json
import logging
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import jwt

from .. import config

log = logging.getLogger("campus365.livekit")


class MediaServerError(Exception):
    pass


def room_name(meeting_id: int) -> str:
    return f"meeting-{meeting_id}"


ALL_SOURCES = ["camera", "microphone", "screen_share", "screen_share_audio"]


def ticket(room: str, identity: str, name: str, *, can_publish: bool, admin: bool = False, metadata: str = "", ttl_hours: int = 6, sources: list[str] | None = None) -> str:
    grant = {"room": room, "roomJoin": True, "canSubscribe": True, "canPublish": can_publish, "canPublishData": True, "canUpdateOwnMetadata": False,
             "roomAdmin": admin, "hidden": False}
    if can_publish:
        grant["canPublishSources"] = list(ALL_SOURCES if sources is None else sources)
    now = datetime.now(timezone.utc)
    return jwt.encode({"iss": config.LIVEKIT_API_KEY, "sub": identity, "name": name, "metadata": metadata, "video": grant,
                       "nbf": now - timedelta(seconds=30), "exp": now + timedelta(hours=ttl_hours)}, config.LIVEKIT_API_SECRET, algorithm="HS256")


def public_url(request_host: str) -> str:
    """Where browsers should connect. Behind HTTPS set LIVEKIT_PUBLIC_URL to a wss:// address."""
    if config.LIVEKIT_PUBLIC_URL:
        return config.LIVEKIT_PUBLIC_URL
    return f"ws://{request_host.split(':')[0]}:7880"


def _admin_token(room: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"iss": config.LIVEKIT_API_KEY, "sub": "campus365-server", "nbf": now - timedelta(seconds=30), "exp": now + timedelta(minutes=5),
                       "video": {"roomAdmin": True, "roomCreate": True, "roomList": True, "room": room}}, config.LIVEKIT_API_SECRET, algorithm="HS256")


def call(method: str, room: str, payload: dict) -> dict:
    """One RoomService call, e.g. call('RemoveParticipant', room, {'room': room, 'identity': '12'})."""
    req = urllib.request.Request(f"{config.LIVEKIT_API_URL}/twirp/livekit.RoomService/{method}", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + _admin_token(room)})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        if e.code == 404:                                   # the person / room isn't there (yet): nothing to do
            return {}
        log.warning("LiveKit %s failed: %s", method, e)
        raise MediaServerError("The meeting server rejected that request")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log.warning("LiveKit %s unreachable: %s", method, e)
        raise MediaServerError("The meeting server is not running. Ask an admin to start it.")


def is_up() -> bool:
    try:
        urllib.request.urlopen(config.LIVEKIT_API_URL, timeout=2).read()
        return True
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


# ---------------------------------------------------------------- controls used by the host
def set_permissions(room: str, identity: str, can_publish: bool, sources: list[str] | None = None) -> None:
    sources = list(ALL_SOURCES if sources is None else sources)
    perm = {"canSubscribe": True, "canPublish": can_publish, "canPublishData": True, "canPublishSources": sources if can_publish else []}
    call("UpdateParticipant", room, {"room": room, "identity": identity, "permission": perm})


def set_metadata(room: str, identity: str, data: dict) -> None:
    call("UpdateParticipant", room, {"room": room, "identity": identity, "metadata": json.dumps(data)})


def remove(room: str, identity: str) -> None:
    call("RemoveParticipant", room, {"room": room, "identity": identity})


def mute_everyone_except(room: str, keep: set[str]) -> int:
    muted = 0
    for p in call("ListParticipants", room, {"room": room}).get("participants", []):
        if p.get("identity") in keep:
            continue
        for t in p.get("tracks", []):
            if t.get("type") in ("AUDIO", 0, "0") and not t.get("muted"):
                call("MutePublishedTrack", room, {"room": room, "identity": p["identity"], "trackSid": t["sid"], "muted": True})
                muted += 1
    return muted


def end(room: str) -> None:
    try:
        call("DeleteRoom", room, {"room": room})
    except MediaServerError:
        pass


def send_data(room: str, topic: str, payload: dict) -> None:
    """Push a small JSON message to everyone in the room (chat, activity and recording changes). Fire and forget."""
    import base64
    try:
        if not call("ListParticipants", room, {"room": room}).get("participants"):      # nobody is connected: LiveKit would make us wait ~3 s for nothing
            return
        call("SendData", room, {"room": room, "data": base64.b64encode(json.dumps(payload).encode()).decode(), "kind": "RELIABLE", "topic": topic})
    except MediaServerError:
        pass


def mute_user(room: str, identity: str) -> int:
    """Switch off one person's published microphone. Returns how many tracks were muted."""
    n = 0
    for p in call("ListParticipants", room, {"room": room}).get("participants", []):
        if p.get("identity") != identity:
            continue
        for t in p.get("tracks", []):
            if t.get("type") in ("AUDIO", 0, "0") and not t.get("muted"):
                call("MutePublishedTrack", room, {"room": room, "identity": identity, "trackSid": t["sid"], "muted": True})
                n += 1
    return n
