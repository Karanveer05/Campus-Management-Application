"""Meeting extras: chat, notes, screenshots, polls, Q&A, recording, attendance, inviting, guest switches (LiveKit is faked)."""
import struct
import zlib

import jwt
import pytest

from app import config
from app.services import livekit
from tests.conftest import register_student, register_teacher


@pytest.fixture(autouse=True)
def fake_livekit(monkeypatch):
    calls = []
    monkeypatch.setattr(livekit, "is_up", lambda: True)
    monkeypatch.setattr(livekit, "call", lambda method, room, payload: calls.append((method, payload)) or {"participants": [{"identity": "1", "tracks": []}]})   # somebody is in the room, so live updates are sent
    return calls


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def uid(tok):
    return tok["user"]["id"]


def png():
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    raw = b"".join(b"\x00" + b"\x40\x80\xe0" * 8 for _ in range(8))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


@pytest.fixture()
def live(client):
    """A live class: teacher host, two admitted students, one invited student who never joined."""
    t, s1, s2, s3 = register_teacher(client, 1), register_student(client, 1), register_student(client, 2), register_student(client, 3)
    m = client.post("/api/meetings", json={"title": "Physics", "member_ids": [uid(s1), uid(s2), uid(s3)]}, headers=H(t)).json()
    for who in (t, s1, s2):
        assert client.post(f"/api/meetings/{m['id']}/join", headers=H(who)).json()["state"] == "ready"
    return client, m["id"], t, s1, s2, s3


def say(c, mid, who, text="", **kw):
    return c.post(f"/api/meetings/{mid}/messages", data={"body": text, **{k: v for k, v in kw.items() if k != "files"}}, files=kw.get("files"), headers=H(who))


# ----------------------------------------------------------------------------------- chat
def test_chat_reply_react_delete_and_privacy(live):
    c, mid, t, s1, s2, s3 = live
    a = say(c, mid, s1, "Sir, what is entropy?"); assert a.status_code == 201
    b = say(c, mid, t, "Disorder of a system", reply_to_id=a.json()["id"]).json()
    assert b["reply_to"] == {"id": a.json()["id"], "sender": "Student 1", "text": "Sir, what is entropy?"}
    assert say(c, mid, s1, "x", reply_to_id=99999).status_code == 404
    r = c.put(f"/api/meetings/messages/{b['id']}/reaction", json={"emoji": "👍"}, headers=H(s1)).json()
    assert r["reactions"][0]["emoji"] == "👍" and r["reactions"][0]["users"] == ["Student 1"]
    r = c.put(f"/api/meetings/messages/{b['id']}/reaction", json={"emoji": "❤️"}, headers=H(s1)).json()          # a different one replaces it
    assert [x["emoji"] for x in r["reactions"]] == ["❤️"]
    assert c.put(f"/api/meetings/messages/{b['id']}/reaction", json={"emoji": "❤️"}, headers=H(s1)).json()["reactions"] == []  # same again removes
    assert c.put(f"/api/meetings/messages/{b['id']}/reaction", json={"emoji": "💩"}, headers=H(s1)).status_code == 422
    assert [m["body"] for m in c.get(f"/api/meetings/{mid}/messages", headers=H(s2)).json()] == ["Sir, what is entropy?", "Disorder of a system"]
    assert c.get(f"/api/meetings/{mid}/messages", headers=H(register_student(c, 9))).status_code == 404              # outsiders never see it
    assert c.delete(f"/api/meetings/messages/{a.json()['id']}", headers=H(s2)).status_code == 403                    # not yours
    assert c.delete(f"/api/meetings/messages/{a.json()['id']}", headers=H(s1)).status_code == 204
    gone = c.get(f"/api/meetings/{mid}/messages", headers=H(s2)).json()[0]
    assert gone["deleted"] and gone["body"] is None
    assert c.delete(f"/api/meetings/messages/{b['id']}", headers=H(t)).status_code == 204                             # host can remove anything
    assert c.delete(f"/api/meetings/messages/{b['id']}", headers=H(s1)).status_code == 403                                   # it is not s1's message
    assert say(c, mid, s3, "I never joined").status_code == 409                                                       # must be in the call to speak


def test_chat_files_images_and_download_access(live):
    c, mid, t, s1, s2, s3 = live
    img = say(c, mid, s1, "my diagram", files={"file": ("diagram.png", png(), "image/png")}).json()
    assert img["kind"] == "image" and img["file"]["name"] == "diagram.png"
    doc = say(c, mid, s1, files={"file": ("notes.pdf", b"%PDF-1.4\n% notes", "application/pdf")}).json()
    assert doc["kind"] == "file"
    assert say(c, mid, s1, files={"file": ("run.exe", b"MZ nope", "application/octet-stream")}).status_code == 415
    assert say(c, mid, s1, files={"file": ("fake.png", b"not a png at all", "image/png")}).status_code == 415        # contents are checked, not just the name
    got = c.get(f"/api/meetings/messages/{img['id']}/file", headers=H(s2)); assert got.status_code == 200 and got.content[:4] == b"\x89PNG"
    assert c.get(f"/api/meetings/messages/{doc['id']}/file", headers=H(register_student(c, 9))).status_code == 404
    c.delete(f"/api/meetings/messages/{img['id']}", headers=H(s1))
    assert c.get(f"/api/meetings/messages/{img['id']}/file", headers=H(s2)).status_code == 404                        # deleting also deletes the file


def test_host_can_switch_guest_chat_off_and_history_survives_the_end(live, fake_livekit):
    c, mid, t, s1, s2, s3 = live
    assert c.put(f"/api/meetings/{mid}/settings", json={"chat_on": False}, headers=H(s1)).status_code == 403
    d = c.put(f"/api/meetings/{mid}/settings", json={"chat_on": False}, headers=H(t)).json(); assert d["chat_on"] is False
    assert say(c, mid, s1, "hello?").status_code == 403 and say(c, mid, t, "Chat is off for guests").status_code == 201
    assert any(x[0] == "SendData" for x in fake_livekit)                                                              # everyone is told live
    c.put(f"/api/meetings/{mid}/settings", json={"chat_on": True}, headers=H(t)); say(c, mid, s1, "kept")
    c.post(f"/api/meetings/{mid}/end", headers=H(t))
    assert "kept" in [m["body"] for m in c.get(f"/api/meetings/{mid}/messages", headers=H(s1)).json()]                # invited people can still read it
    assert say(c, mid, s1, "late").status_code == 409


# ----------------------------------------------------------------------------------- notes + screenshots
def test_notes_and_screenshots_are_private(live):
    c, mid, t, s1, s2, s3 = live
    assert c.get(f"/api/meetings/{mid}/notes", headers=H(s1)).json()["body"] == ""
    c.put(f"/api/meetings/{mid}/notes", json={"body": "Entropy always increases"}, headers=H(s1)); c.put(f"/api/meetings/{mid}/notes", json={"body": "Entropy always increases (2nd law)"}, headers=H(s1))
    assert c.get(f"/api/meetings/{mid}/notes", headers=H(s1)).json()["body"].endswith("(2nd law)") and c.get(f"/api/meetings/{mid}/notes", headers=H(t)).json()["body"] == ""
    assert c.put(f"/api/meetings/{mid}/notes", json={"body": "x" * 20001}, headers=H(s1)).status_code == 422
    shot = c.post(f"/api/meetings/{mid}/shots", files={"file": ("shot.png", png(), "image/png")}, headers=H(s1)); assert shot.status_code == 201
    sid = shot.json()["id"]
    assert [x["id"] for x in c.get(f"/api/meetings/{mid}/shots", headers=H(s1)).json()] == [sid] and c.get(f"/api/meetings/{mid}/shots", headers=H(t)).json() == []
    assert c.get(f"/api/meetings/shots/{sid}/file", headers=H(s1)).content[:4] == b"\x89PNG"
    assert c.get(f"/api/meetings/shots/{sid}/file", headers=H(t)).status_code == 404                                   # not even the host
    assert c.delete(f"/api/meetings/shots/{sid}", headers=H(s2)).status_code == 404
    assert c.post(f"/api/meetings/{mid}/shots", files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")}, headers=H(s1)).status_code == 415
    assert c.delete(f"/api/meetings/shots/{sid}", headers=H(s1)).status_code == 204
    assert c.get(f"/api/meetings/{mid}/notes", headers=H(register_student(c, 9))).status_code == 404


# ----------------------------------------------------------------------------------- polls + Q&A
def test_polls(live):
    c, mid, t, s1, s2, s3 = live
    body = {"question": "Which day for the test?", "options": ["Friday", "Saturday", "Sunday"], "multiple": False}
    assert c.post(f"/api/meetings/{mid}/polls", json=body, headers=H(s1)).status_code == 403
    p = c.post(f"/api/meetings/{mid}/polls", json=body, headers=H(t)).json(); opts = [o["id"] for o in p["options"]]
    assert c.post(f"/api/meetings/{mid}/polls", json={**body, "options": ["only one"]}, headers=H(t)).status_code == 422
    assert c.put(f"/api/meetings/polls/{p['id']}/vote", json={"option_ids": [opts[0], opts[1]]}, headers=H(s1)).status_code == 422   # single choice
    r = c.put(f"/api/meetings/polls/{p['id']}/vote", json={"option_ids": [opts[0]]}, headers=H(s1)).json()
    c.put(f"/api/meetings/polls/{p['id']}/vote", json={"option_ids": [opts[1]]}, headers=H(s2))
    c.put(f"/api/meetings/polls/{p['id']}/vote", json={"option_ids": [opts[1]]}, headers=H(s1))                                  # changing a vote moves it
    r = c.get(f"/api/meetings/{mid}/polls", headers=H(s1)).json()[0]
    assert [o["votes"] for o in r["options"]] == [0, 2, 0] and r["total_voters"] == 2 and [o["mine"] for o in r["options"]] == [False, True, False]
    assert c.put(f"/api/meetings/polls/{p['id']}/vote", json={"option_ids": [999999]}, headers=H(s1)).status_code == 422
    assert c.post(f"/api/meetings/polls/{p['id']}/close", headers=H(s1)).status_code == 403
    c.post(f"/api/meetings/polls/{p['id']}/close", headers=H(t))
    assert c.put(f"/api/meetings/polls/{p['id']}/vote", json={"option_ids": [opts[0]]}, headers=H(s2)).status_code == 409
    assert c.delete(f"/api/meetings/polls/{p['id']}", headers=H(s1)).status_code == 403 and c.delete(f"/api/meetings/polls/{p['id']}", headers=H(t)).status_code == 204
    m = c.post(f"/api/meetings/{mid}/polls", json={**body, "multiple": True}, headers=H(t)).json()
    assert len(c.put(f"/api/meetings/polls/{m['id']}/vote", json={"option_ids": [m["options"][0]["id"], m["options"][2]["id"]]}, headers=H(s1)).json()["options"]) == 3


def test_questions(live):
    c, mid, t, s1, s2, s3 = live
    c.post(f"/api/meetings/{mid}/questions", json={"text": "Is entropy the same as heat?"}, headers=H(s1))
    qs = c.post(f"/api/meetings/{mid}/questions", json={"text": "Will the test cover chapter 4?"}, headers=H(s2)).json(); q2 = next(q["id"] for q in qs if q["author"]["name"] == "Student 2")
    top = c.put(f"/api/meetings/questions/{q2}/vote", headers=H(s1)).json(); c.put(f"/api/meetings/questions/{q2}/vote", headers=H(t))
    assert top[0]["id"] == q2 and top[0]["votes"] == 1                                                                           # most upvoted first
    assert next(q for q in c.put(f"/api/meetings/questions/{q2}/vote", headers=H(s1)).json() if q["id"] == q2)["votes"] == 1       # voting again removes your vote
    assert c.put(f"/api/meetings/questions/{q2}/answered", json={"answered": True}, headers=H(s2)).status_code == 403
    done = c.put(f"/api/meetings/questions/{q2}/answered", json={"answered": True}, headers=H(t)).json(); assert done[-1]["id"] == q2 and done[-1]["answered"]   # answered sink to the bottom
    assert c.delete(f"/api/meetings/questions/{q2}", headers=H(s1)).status_code == 403 and c.delete(f"/api/meetings/questions/{q2}", headers=H(s2)).status_code == 204
    for i in range(5):
        c.post(f"/api/meetings/{mid}/questions", json={"text": f"spam {i}"}, headers=H(s2))
    assert c.post(f"/api/meetings/{mid}/questions", json={"text": "one too many"}, headers=H(s2)).status_code == 429


# ----------------------------------------------------------------------------------- recording
WEBM = bytes([0x1A, 0x45, 0xDF, 0xA3]) + b"\x00" * 60


def test_recording_chunks_stream_and_permissions(live, fake_livekit):
    c, mid, t, s1, s2, s3 = live
    assert c.post(f"/api/meetings/{mid}/recording/start", headers=H(s1)).status_code == 403                                     # students can't record
    rec = c.post(f"/api/meetings/{mid}/recording/start", headers=H(t)).json(); rid = rec["id"]
    assert c.post(f"/api/meetings/{mid}/recording/start", headers=H(t)).status_code == 409
    assert c.get(f"/api/meetings/{mid}", headers=H(s1)).json()["recording"]["on"] is True                                       # everyone can see the banner state
    assert any(x[0] == "SendData" and x[1]["topic"] == "recording" for x in fake_livekit)
    u = f"/api/meetings/{mid}/recording/{rid}/chunk"
    assert c.put(u + "?seq=1", content=WEBM, headers=H(t)).status_code == 409                                                  # chunks must arrive in order
    assert c.put(u + "?seq=0", content=b"plain text, not video", headers=H(t)).status_code == 415
    assert c.put(u + "?seq=0", content=WEBM, headers=H(t)).json() == {"chunks": 1} and c.put(u + "?seq=1", content=b"A" * 1000, headers=H(t)).json() == {"chunks": 2}
    assert c.put(u + "?seq=2", content=b"B", headers=H(s1)).status_code == 403
    assert c.get(f"/api/meetings/{mid}/recordings", headers=H(s1)).json() == []                                                  # not ready until stopped
    stop = c.post(f"/api/meetings/{mid}/recording/stop", json={"duration_s": 95}, headers=H(t)).json()
    assert stop["saved"] and stop["recording"]["size"] == 1064 and stop["recording"]["duration_s"] == 95
    assert c.get(f"/api/meetings/{mid}", headers=H(s1)).json()["recording"] is None and c.get(f"/api/meetings/{mid}", headers=H(s1)).json()["recordings"] == 1
    lst = c.get(f"/api/meetings/{mid}/recordings", headers=H(s1)).json(); assert lst[0]["by"] == "Teacher 1" and not lst[0]["can_delete"]
    url = c.post(f"/api/meetings/recordings/{rid}/url", headers=H(s1)).json()["url"]
    full = c.get(url); assert full.status_code == 200 and full.content[:4] == bytes([0x1A, 0x45, 0xDF, 0xA3]) and len(full.content) == 1064
    part = c.get(url, headers={"Range": "bytes=0-9"}); assert part.status_code == 206 and len(part.content) == 10                 # the player can seek
    assert c.post(f"/api/meetings/recordings/{rid}/url", headers=H(register_student(c, 9))).status_code == 404                  # outsiders get no link
    assert c.get(f"/api/meetings/recordings/{rid}/stream?t=garbage").status_code == 401
    c.post(f"/api/meetings/{mid}/remove/{uid(s2)}", headers=H(t))
    assert c.get(c.post(f"/api/meetings/recordings/{rid}/url", headers=H(s1)).json()["url"]).status_code == 200
    stale = jwt.encode({"kind": "rec", "rid": rid, "uid": uid(s2), "exp": 9999999999}, config.JWT_SECRET, algorithm="HS256")
    assert c.get(f"/api/meetings/recordings/{rid}/stream?t={stale}").status_code == 404                                         # removed people lose access
    assert c.delete(f"/api/meetings/recordings/{rid}", headers=H(s1)).status_code == 403 and c.delete(f"/api/meetings/recordings/{rid}", headers=H(t)).status_code == 204


def test_ending_the_meeting_finishes_a_running_recording_and_empty_ones_vanish(live):
    c, mid, t, s1, s2, s3 = live
    rid = c.post(f"/api/meetings/{mid}/recording/start", headers=H(t)).json()["id"]
    c.put(f"/api/meetings/{mid}/recording/{rid}/chunk?seq=0", content=WEBM, headers=H(t))
    c.post(f"/api/meetings/{mid}/end", headers=H(t))
    assert len(c.get(f"/api/meetings/{mid}/recordings", headers=H(s1)).json()) == 1
    t2 = register_teacher(c, 2); m2 = c.post("/api/meetings", json={"title": "Empty", "member_ids": [uid(s1)]}, headers=H(t2)).json()
    c.post(f"/api/meetings/{m2['id']}/join", headers=H(t2))
    c.post(f"/api/meetings/{m2['id']}/recording/start", headers=H(t2))
    assert c.post(f"/api/meetings/{m2['id']}/recording/stop", headers=H(t2)).json()["saved"] is False                           # nothing captured, nothing kept


# ----------------------------------------------------------------------------------- attendance, invites, present switch
def test_attendance_roll_call_lists_everyone_invited_with_details(live):
    c, mid, t, s1, s2, s3 = live
    assert c.get(f"/api/meetings/{mid}/attendance", headers=H(s1)).status_code == 403
    say(c, mid, s1, "present sir"); c.post(f"/api/meetings/{mid}/leave", headers=H(s1)); c.post(f"/api/meetings/{mid}/join", headers=H(s1))
    c.post(f"/api/meetings/{mid}/questions", json={"text": "doubt?"}, headers=H(s1))
    data = c.get(f"/api/meetings/{mid}/attendance?tz=330", headers=H(t)).json(); rows = {r["name"]: r for r in data["rows"]}
    assert data["meeting"]["title"] == "Physics" and data["meeting"]["timezone"] == "UTC+05:30" and data["identity"] is True
    assert data["meeting"]["invited"] == 4 and data["meeting"]["present"] == 3 and data["meeting"]["absent"] == 1                 # host + 2 students came, Student 3 never did
    assert rows["Student 3"]["status"] == "Absent" and rows["Student 3"]["joins"] == 0 and rows["Student 3"]["first_joined"] == ""   # absent people are listed too
    s1r = rows["Student 1"]
    assert s1r["status"] == "Present" and s1r["joins"] == 2 and s1r["in_call"] and s1r["messages"] == 1 and s1r["questions"] == 1 and s1r["first_joined"]
    assert s1r["crn"] == "C1" and s1r["urn"] == "U1" and s1r["roll_number"] == "1" and s1r["email"] == "s1@x.edu" and s1r["branch"] == "CSE"   # a teacher sees the full identity
    assert rows["Teacher 1"]["role"] == "Host" and rows["Teacher 1"]["id_number"] == "T1"
    assert list(data["rows"][0]["name"] for _ in [0])[0] == "Teacher 1"                                                         # the host comes first
    c.post(f"/api/meetings/{mid}/end", headers=H(t))
    after = c.get(f"/api/meetings/{mid}/attendance", headers=H(t)).json()
    assert not any(r["in_call"] for r in after["rows"]) and after["meeting"]["status"] == "ended"                               # everyone is out when it ends
    assert all(r["last_left"] for r in after["rows"] if r["joins"])


def test_attendance_csv_is_a_complete_sheet(live):
    c, mid, t, s1, s2, s3 = live
    c.post(f"/api/meetings/{mid}/remove/{uid(s2)}", headers=H(t))
    r = c.get(f"/api/meetings/{mid}/attendance.csv?tz=330", headers=H(t))
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and r.content.startswith(b"\xef\xbb\xbf")             # Excel-friendly
    assert c.get(f"/api/meetings/{mid}/attendance.csv", headers=H(s2)).status_code == 403
    import csv as csvmod, io
    rows = list(csvmod.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    top = {x[0]: x[1] for x in rows[:12] if len(x) == 2}
    assert top["Meeting"] == "Physics" and top["Host"] == "Teacher 1" and top["Invited"] == "4" and top["Times are in"] == "UTC+05:30"
    head_i = next(i for i, x in enumerate(rows) if x and x[0] == "No.")
    head = rows[head_i]
    for col in ("Name", "Role", "Status", "Email", "Teacher ID", "CRN", "URN", "Roll number", "Year", "Branch", "Section", "First joined", "Last joined", "Last left", "Times joined", "Minutes in call", "Attendance %", "Chat messages", "Questions asked", "Polls answered"):
        assert col in head, col
    body = {x[head.index("Name")]: dict(zip(head, x)) for x in rows[head_i + 1:] if x}
    assert body["Student 1"]["Status"] == "Present" and body["Student 1"]["CRN"] == "C1" and body["Student 1"]["URN"] == "U1" and body["Student 1"]["Email"] == "s1@x.edu"
    assert body["Student 2"]["Status"] == "Removed" and body["Student 3"]["Status"] == "Absent" and body["Teacher 1"]["Role"] == "Host"
    assert "'" not in body["Student 3"]["First joined"] + body["Student 3"]["Phone (if shared)"] + body["Teacher 1"]["CRN"] and top["Scheduled for"] == ""      # empty cells stay empty


def test_a_student_host_gets_the_sheet_without_other_students_ids(client):
    s1, s2, t = register_student(client, 1), register_student(client, 2), register_teacher(client, 1)
    m = client.post("/api/meetings", json={"title": "Study group", "mode": "open", "member_ids": [uid(s2), uid(t)]}, headers=H(s1)).json()
    client.post(f"/api/meetings/{m['id']}/join", headers=H(s1)); client.post(f"/api/meetings/{m['id']}/join", headers=H(s2))
    d = client.get(f"/api/meetings/{m['id']}/attendance", headers=H(s1)).json()
    assert d["identity"] is False and all("crn" not in r and "urn" not in r and "email" not in r and "roll_number" not in r for r in d["rows"])      # students never see each other's numbers
    text = client.get(f"/api/meetings/{m['id']}/attendance.csv", headers=H(s1)).content.decode("utf-8-sig")
    assert "CRN" not in text and "URN" not in text and "s2@x.edu" not in text and "Class / department" in text


def test_attendance_percentage_and_denied_status(live):
    c, mid, t, s1, s2, s3 = live
    from app.database import SessionLocal
    from app.models import Meeting, MeetingMember
    from datetime import timedelta
    with SessionLocal() as db:                                                                                                  # a 60 minute class where Student 1 stayed 45 minutes
        mt = db.get(Meeting, mid); mt.started_at = mt.started_at - timedelta(minutes=60)
        mm = db.get(MeetingMember, (mid, uid(s1))); mm.seconds, mm.left_at = 45 * 60, mm.joined_at
        db.get(MeetingMember, (mid, uid(s3))).state = "denied"; db.commit()
    rows = {r["name"]: r for r in c.get(f"/api/meetings/{mid}/attendance", headers=H(t)).json()["rows"]}
    assert rows["Student 1"]["minutes"] == 45.0 and 74 <= rows["Student 1"]["percent"] <= 76 and not rows["Student 1"]["in_call"]
    assert rows["Student 3"]["status"] == "Denied entry" and rows["Student 3"]["percent"] is None


def test_csv_neutralises_formula_names(client):
    t = register_teacher(client, 1); s = register_student(client, 1, name="=HYPERLINK(\"http://evil\")")
    m = client.post("/api/meetings", json={"title": "x", "member_ids": [uid(s)]}, headers=H(t)).json()
    client.post(f"/api/meetings/{m['id']}/join", headers=H(t)); client.post(f"/api/meetings/{m['id']}/join", headers=H(s))
    text = client.get(f"/api/meetings/{m['id']}/attendance.csv", headers=H(t)).text
    assert "'=HYPERLINK" in text and "\n=HYPERLINK" not in text


def test_invite_more_people_during_the_call(live):
    c, mid, t, s1, s2, s3 = live
    s4 = register_student(c, 4)
    assert c.post(f"/api/meetings/{mid}/invite", json={"member_ids": [uid(s4)]}, headers=H(s1)).status_code == 403
    assert c.post(f"/api/meetings/{mid}/invite", json={"member_ids": [uid(s4), uid(s1)]}, headers=H(t)).json() == {"added": 1, "already": 1}
    assert c.post(f"/api/meetings/{mid}/join", headers=H(s4)).json()["state"] == "ready"
    assert c.post(f"/api/meetings/{mid}/invite", json={"audience": {"section": "A"}}, headers=H(s1)).status_code == 403


def test_guests_screen_sharing_can_be_switched_off(live, fake_livekit):
    c, mid, t, s1, s2, s3 = live
    c.post(f"/api/meetings/{mid}/speaker/{uid(s1)}", json={"on": True}, headers=H(t))
    c.put(f"/api/meetings/{mid}/settings", json={"present_on": False}, headers=H(t))
    perm = [x[1]["permission"] for x in fake_livekit if x[0] == "UpdateParticipant" and x[1].get("permission")][-1]
    assert "screen_share" not in perm["canPublishSources"] and "camera" in perm["canPublishSources"]                              # camera and mic stay, presenting goes
    tk = jwt.decode(c.post(f"/api/meetings/{mid}/join", headers=H(s1)).json()["token"], config.LIVEKIT_API_SECRET, algorithms=["HS256"])["video"]
    assert "screen_share" not in tk["canPublishSources"]
    host = jwt.decode(c.post(f"/api/meetings/{mid}/join", headers=H(t)).json()["token"], config.LIVEKIT_API_SECRET, algorithms=["HS256"])["video"]
    assert "screen_share" in host["canPublishSources"]                                                                          # hosts can always present


def test_no_live_update_is_sent_to_an_empty_room(live, monkeypatch):
    """LiveKit makes the server wait ~3 s when sending to a room nobody is in, so nothing is sent then."""
    c, mid, t, s1, s2, s3 = live
    sent = []
    monkeypatch.setattr(livekit, "call", lambda method, room, payload: sent.append(method) or {"participants": []})
    say(c, mid, s1, "anyone there?")
    assert "SendData" not in sent


def test_host_controls_can_lock_guest_microphone_and_camera(live, fake_livekit):
    c, mid, t, s1, s2, s3 = live
    c.post(f"/api/meetings/{mid}/speaker/{uid(s1)}", json={"on": True}, headers=H(t))
    assert c.put(f"/api/meetings/{mid}/settings", json={"mic_on": False}, headers=H(s1)).status_code == 403
    d = c.put(f"/api/meetings/{mid}/settings", json={"mic_on": False, "cam_on": False}, headers=H(t)).json()
    assert d["mic_on"] is False and d["cam_on"] is False
    perm = [x[1]["permission"] for x in fake_livekit if x[0] == "UpdateParticipant" and x[1].get("permission")][-1]
    assert "microphone" not in perm["canPublishSources"] and "camera" not in perm["canPublishSources"] and "screen_share" in perm["canPublishSources"]
    tk = jwt.decode(c.post(f"/api/meetings/{mid}/join", headers=H(s1)).json()["token"], config.LIVEKIT_API_SECRET, algorithms=["HS256"])["video"]
    assert tk["canPublishSources"] == ["screen_share", "screen_share_audio"]                                                   # a rejoin keeps the locks
    host = jwt.decode(c.post(f"/api/meetings/{mid}/join", headers=H(t)).json()["token"], config.LIVEKIT_API_SECRET, algorithms=["HS256"])["video"]
    assert {"camera", "microphone"} <= set(host["canPublishSources"])                                                          # locks never apply to the host


def test_host_can_mute_one_person(live, monkeypatch):
    c, mid, t, s1, s2, s3 = live
    calls = []
    monkeypatch.setattr(livekit, "call", lambda method, room, payload: calls.append((method, payload)) or {"participants": [
        {"identity": str(uid(s1)), "tracks": [{"sid": "TR_a", "type": "AUDIO", "muted": False}, {"sid": "TR_v", "type": "VIDEO"}]},
        {"identity": str(uid(s2)), "tracks": [{"sid": "TR_b", "type": "AUDIO", "muted": False}]}]})
    assert c.post(f"/api/meetings/{mid}/mute/{uid(s1)}", headers=H(s2)).status_code == 403                                      # students can't mute others
    assert c.post(f"/api/meetings/{mid}/mute/{uid(s1)}", headers=H(t)).json() == {"muted": 1}
    muted = [x[1] for x in calls if x[0] == "MutePublishedTrack"]
    assert len(muted) == 1 and muted[0]["identity"] == str(uid(s1)) and muted[0]["trackSid"] == "TR_a"                        # only that person's microphone
    assert c.post(f"/api/meetings/{mid}/mute/{uid(s3)}", headers=H(t)).status_code == 404                                      # s3 never joined
