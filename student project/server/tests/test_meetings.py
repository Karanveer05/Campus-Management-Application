"""Live meetings: invitations, roles, waiting room, speaker rights, host controls (LiveKit itself is faked)."""
import jwt
import pytest

from app import config
from app.services import livekit
from tests.conftest import register_student, register_teacher


@pytest.fixture(autouse=True)
def fake_livekit(monkeypatch):
    calls = []
    monkeypatch.setattr(livekit, "is_up", lambda: True)
    monkeypatch.setattr(livekit, "call", lambda method, room, payload: calls.append((method, payload)) or {"participants": [
        {"identity": "9", "tracks": [{"sid": "TR_a", "type": "AUDIO", "muted": False}, {"sid": "TR_v", "type": "VIDEO"}]}]})
    return calls


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def uid(tok):
    return tok["user"]["id"]


def make(c, host, ids, **over):
    body = {"title": "Physics class", "member_ids": ids, **over}
    r = c.post("/api/meetings", json=body, headers=H(host))
    assert r.status_code == 201, r.text
    return r.json()


def test_only_invited_people_can_see_and_join(client):
    t, s1, s2 = register_teacher(client, 1), register_student(client, 1), register_student(client, 2)
    m = make(client, t, [uid(s1)])
    assert client.get(f"/api/meetings/{m['id']}", headers=H(s2)).status_code == 404            # not invited: doesn't even exist
    assert client.post(f"/api/meetings/{m['id']}/join", headers=H(s2)).status_code == 404
    assert [x["id"] for x in client.get("/api/meetings", headers=H(s1)).json()] == [m["id"]] and client.get("/api/meetings", headers=H(s2)).json() == []
    assert client.post("/api/meetings", json={"title": "x", "member_ids": []}, headers=H(t)).status_code == 422
    assert client.post("/api/meetings", json={"title": "x", "audience": {"section": "A"}}, headers=H(s1)).status_code == 403   # students can't invite whole classes
    notes = client.get("/api/notifications", headers=H(s1)).json()
    assert any("Physics class" in n["title"] for n in (notes["items"] if isinstance(notes, dict) else notes))


def test_students_wait_until_host_starts_then_get_a_scoped_ticket(client):
    t, s = register_teacher(client, 1), register_student(client, 1)
    m = make(client, t, [uid(s)])
    assert client.post(f"/api/meetings/{m['id']}/join", headers=H(s)).json()["state"] == "not_started"
    host = client.post(f"/api/meetings/{m['id']}/join", headers=H(t)).json()
    assert host["state"] == "ready" and client.get(f"/api/meetings/{m['id']}", headers=H(t)).json()["status"] == "live"
    hk = jwt.decode(host["token"], config.LIVEKIT_API_SECRET, algorithms=["HS256"])["video"]
    assert hk["roomAdmin"] and hk["canPublish"] and hk["room"] == f"meeting-{m['id']}"
    guest = client.post(f"/api/meetings/{m['id']}/join", headers=H(s)).json()
    gk = jwt.decode(guest["token"], config.LIVEKIT_API_SECRET, algorithms=["HS256"])["video"]
    assert guest["state"] == "ready" and not gk["canPublish"] and not gk["roomAdmin"] and gk["canSubscribe"]       # class mode: watch only
    assert jwt.decode(guest["token"], config.LIVEKIT_API_SECRET, algorithms=["HS256"])["sub"] == str(uid(s))


def test_open_mode_everyone_can_publish_and_student_can_host(client):
    s1, s2, t = register_student(client, 1), register_student(client, 2), register_teacher(client, 1)
    m = make(client, s1, [uid(s2), uid(t)], mode="open", title="Study group")
    mine = client.get(f"/api/meetings/{m['id']}", headers=H(s1)).json()
    assert mine["my_role"] == "host" and {x["role"] for x in mine["members"]} == {"host", "guest", "cohost"}   # the invited teacher moderates
    client.post(f"/api/meetings/{m['id']}/join", headers=H(s1))
    g = client.post(f"/api/meetings/{m['id']}/join", headers=H(s2)).json()
    assert jwt.decode(g["token"], config.LIVEKIT_API_SECRET, algorithms=["HS256"])["video"]["canPublish"] is True


def test_hand_speaker_and_mute_all(client, fake_livekit):
    t, s = register_teacher(client, 1), register_student(client, 1)
    m = make(client, t, [uid(s)]); mid = m["id"]
    client.post(f"/api/meetings/{mid}/join", headers=H(t)); client.post(f"/api/meetings/{mid}/join", headers=H(s))
    assert client.post(f"/api/meetings/{mid}/hand", json={"up": True}, headers=H(s)).json() == {"hand": True}
    assert any(c[0] == "UpdateParticipant" and '"hand": true' in c[1]["metadata"] for c in fake_livekit)
    assert client.post(f"/api/meetings/{mid}/speaker/{uid(s)}", json={"on": True}, headers=H(s)).status_code == 403          # students can't grant themselves
    r = client.post(f"/api/meetings/{mid}/speaker/{uid(s)}", json={"on": True}, headers=H(t)); assert r.json() == {"speaker": True}
    assert any(c[0] == "UpdateParticipant" and c[1].get("permission", {}).get("canPublish") is True for c in fake_livekit)
    assert client.get(f"/api/meetings/{mid}", headers=H(t)).json()["members"][-1]["hand"] is False                            # raising ends once allowed
    tk = client.post(f"/api/meetings/{mid}/join", headers=H(s)).json()["token"]
    assert jwt.decode(tk, config.LIVEKIT_API_SECRET, algorithms=["HS256"])["video"]["canPublish"] is True                     # a rejoin keeps the right
    assert client.post(f"/api/meetings/{mid}/mute-all", headers=H(s)).status_code == 403
    assert client.post(f"/api/meetings/{mid}/mute-all", headers=H(t)).json()["muted"] == 1
    assert any(c[0] == "MutePublishedTrack" for c in fake_livekit)
    assert client.get(f"/api/meetings/{mid}", headers=H(t)).json()["members"][-1]["speaker"] is False                         # class mode: muting takes speaking back


def test_waiting_room_lock_remove_and_end(client, fake_livekit):
    t, s1, s2 = register_teacher(client, 1), register_student(client, 1), register_student(client, 2)
    m = make(client, t, [uid(s1), uid(s2)], lobby=True); mid = m["id"]
    client.post(f"/api/meetings/{mid}/join", headers=H(t))
    w = client.post(f"/api/meetings/{mid}/join", headers=H(s1)).json(); assert w["state"] == "waiting" and "token" not in w
    assert [x["id"] for x in client.get(f"/api/meetings/{mid}", headers=H(t)).json()["waiting"]] == [uid(s1)]
    assert client.post(f"/api/meetings/{mid}/admit/{uid(s1)}", headers=H(s2)).status_code == 403
    client.post(f"/api/meetings/{mid}/admit/{uid(s1)}", headers=H(t))
    assert client.post(f"/api/meetings/{mid}/join", headers=H(s1)).json()["state"] == "ready"
    client.put(f"/api/meetings/{mid}/settings", json={"locked": True}, headers=H(t))
    assert client.post(f"/api/meetings/{mid}/join", headers=H(s2)).status_code == 403                                           # locked for newcomers
    assert client.post(f"/api/meetings/{mid}/join", headers=H(s1)).json()["state"] == "ready"                                   # already-admitted can rejoin
    assert client.post(f"/api/meetings/{mid}/remove/{uid(s1)}", headers=H(t)).status_code == 200
    assert any(c[0] == "RemoveParticipant" and c[1]["identity"] == str(uid(s1)) for c in fake_livekit)
    assert client.post(f"/api/meetings/{mid}/join", headers=H(s1)).status_code == 403                                           # removed people stay out
    assert client.post(f"/api/meetings/{mid}/remove/{uid(t)}", headers=H(t)).status_code == 403                                 # the host can't be removed
    assert client.post(f"/api/meetings/{mid}/end", headers=H(s2)).status_code == 403
    assert client.post(f"/api/meetings/{mid}/end", headers=H(t)).status_code == 200
    assert any(c[0] == "DeleteRoom" for c in fake_livekit)
    assert client.post(f"/api/meetings/{mid}/join", headers=H(t)).status_code == 410


def test_media_server_down_gives_a_clear_error(client, monkeypatch):
    t, s = register_teacher(client, 1), register_student(client, 1)
    m = make(client, t, [uid(s)])
    monkeypatch.setattr(livekit, "is_up", lambda: False)
    r = client.post(f"/api/meetings/{m['id']}/join", headers=H(t))
    assert r.status_code == 503 and "start_meetings" in r.json()["detail"]


def test_waiting_room_shows_who_is_asking_but_only_teachers_see_identity(client):
    t, s1, s2 = register_teacher(client, 1), register_student(client, 1), register_student(client, 2)
    m = make(client, t, [uid(s1)], lobby=True)
    client.post(f"/api/meetings/{m['id']}/join", headers=H(t)); client.post(f"/api/meetings/{m['id']}/join", headers=H(s1))
    w = client.get(f"/api/meetings/{m['id']}", headers=H(t)).json()["waiting"][0]
    assert w["info"]["name"] == "Student 1" and w["info"]["identity"]["urn"] == "U1" and w["info"]["identity"]["crn"] == "C1"      # a teacher sees class, CRN, URN, roll number
    m2 = make(client, s2, [uid(s1), uid(t)], lobby=True)                                                                          # a student hosts; the invited student waits
    client.post(f"/api/meetings/{m2['id']}/join", headers=H(s2)); client.post(f"/api/meetings/{m2['id']}/join", headers=H(s1))
    w2 = client.get(f"/api/meetings/{m2['id']}", headers=H(s2)).json()["waiting"][0]
    assert w2["info"]["klass"] and "identity" not in w2["info"]                                                                 # a student host only sees the class line


def test_denied_request_stays_denied_until_the_person_asks_again(client):
    t, s = register_teacher(client, 1), register_student(client, 1)
    m = make(client, t, [uid(s)], lobby=True); mid = m["id"]
    client.post(f"/api/meetings/{mid}/join", headers=H(t))
    assert client.post(f"/api/meetings/{mid}/join", headers=H(s)).json()["state"] == "waiting"
    client.post(f"/api/meetings/{mid}/deny/{uid(s)}", headers=H(t))
    assert client.get(f"/api/meetings/{mid}", headers=H(t)).json()["waiting"] == []                                        # no longer in the queue
    assert client.post(f"/api/meetings/{mid}/join", headers=H(s)).json()["state"] == "denied"                              # polling does not re-ask by itself
    assert client.post(f"/api/meetings/{mid}/join", headers=H(s)).json()["state"] == "denied"
    assert client.post(f"/api/meetings/{mid}/join?again=true", headers=H(s)).json()["state"] == "waiting"                   # asking again puts them back in the queue
    assert [w["id"] for w in client.get(f"/api/meetings/{mid}", headers=H(t)).json()["waiting"]] == [uid(s)]
    client.post(f"/api/meetings/{mid}/deny/{uid(s)}", headers=H(t)); client.post(f"/api/meetings/{mid}/admit/{uid(s)}", headers=H(t))    # the host can still change their mind
    assert client.post(f"/api/meetings/{mid}/join", headers=H(s)).json()["state"] == "ready"
