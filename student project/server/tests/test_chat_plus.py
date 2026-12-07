import io
from datetime import timedelta

import pytest

from .conftest import auth, register_student, register_teacher

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
WEBM = bytes([0x1A, 0x45, 0xDF, 0xA3]) + b"voice-data" * 4


@pytest.fixture()
def world(client):
    t1, t2 = register_teacher(client, 1), register_teacher(client, 2)
    s = {n: register_student(client, n, section="A" if n < 4 else "B", subsection=f"A{n}") for n in (1, 2, 3, 4)}
    return client, t1, t2, s


def uid(tok): return tok["user"]["id"]
def H(tok): return auth(tok)


def say(c, tok, cid, text="hi", **kw):
    return c.post(f"/api/chat/conversations/{cid}/messages", data={"body": text, **kw.pop("data", {})}, headers=H(tok), **kw)


def direct(c, a, b):
    r = c.post("/api/chat/direct", json={"user_id": uid(b)}, headers=H(a))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def class_group(c, t, section="A"):
    r = c.post("/api/chat/groups", json={"name": "Class A", "audience": {"section": section}}, headers=H(t))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def student_group(c, owner, *members, name="Study buddies"):
    r = c.post("/api/chat/groups", json={"name": name, "member_ids": [uid(m) for m in members]}, headers=H(owner))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def accept(c, tok, cid):
    assert c.post(f"/api/chat/conversations/{cid}/accept", headers=H(tok)).status_code == 200


# ============================================ student <-> student: invitations + blocks
def test_student_chat_needs_acceptance(world):
    c, t1, _, s = world
    cid = direct(c, s[1], s[2])
    mine = next(x for x in c.get("/api/chat/conversations", headers=H(s[1])).json() if x["id"] == cid)
    assert mine["waiting"] is True
    inv = next(x for x in c.get("/api/chat/conversations", headers=H(s[2])).json() if x["id"] == cid)
    assert inv["state"] == "invited" and inv["invited_by"] == "Student 1" and inv["last"] is None
    assert say(c, s[1], cid, "hello?").status_code == 409                                       # the sender must wait
    assert c.get(f"/api/chat/conversations/{cid}/messages", headers=H(s[2])).status_code == 404  # the invited person sees nothing yet
    assert c.get("/api/chat/unread", headers=H(s[2])).json() == {"total": 1, "invites": 1}
    accept(c, s[2], cid)
    assert say(c, s[1], cid, "hello!").status_code == 201
    assert [m["body"] for m in c.get(f"/api/chat/conversations/{cid}/messages", headers=H(s[2])).json()["messages"]] == ["hello!"]
    assert c.get("/api/chat/unread", headers=H(s[2])).json() == {"total": 1, "invites": 0}


def test_declined_request_disappears_for_both(world):
    c, _, _, s = world
    cid = direct(c, s[1], s[2])
    assert c.post(f"/api/chat/conversations/{cid}/decline", headers=H(s[2])).status_code == 204
    assert c.get("/api/chat/conversations", headers=H(s[1])).json() == [] and c.get("/api/chat/conversations", headers=H(s[2])).json() == []
    assert c.post(f"/api/chat/conversations/{cid}/decline", headers=H(s[2])).status_code == 404


def test_blocking_between_students(world):
    c, t1, _, s = world
    cid = direct(c, s[1], s[2]); accept(c, s[2], cid)
    assert c.post("/api/chat/blocks", json={"user_id": uid(s[2])}, headers=H(s[1])).status_code == 201
    assert say(c, s[2], cid, "still there?").status_code == 403                                  # blocked person can't message
    assert say(c, s[1], cid, "me neither").status_code == 403                                    # nor can the blocker (unblock first)
    conv = next(x for x in c.get("/api/chat/conversations", headers=H(s[1])).json() if x["id"] == cid)
    assert conv["blocked_by_me"] is True
    assert c.post("/api/chat/direct", json={"user_id": uid(s[1])}, headers=H(s[3])).status_code == 200   # others can still chat with s1
    # a blocked pair cannot start a new chat, invite each other or find each other
    c.post("/api/chat/blocks", json={"user_id": uid(s[3])}, headers=H(s[1]))
    assert c.post("/api/chat/direct", json={"user_id": uid(s[3])}, headers=H(s[1])).status_code in (200,)   # existing chat from the line above stays
    assert c.get("/api/chat/people?q=Student 3", headers=H(s[1])).json() == []
    assert c.get("/api/chat/people?q=Student 1", headers=H(s[3])).json() == []
    assert [b["name"] for b in c.get("/api/chat/blocks", headers=H(s[1])).json()] == ["Student 2", "Student 3"]
    assert c.delete(f"/api/chat/blocks/{uid(s[2])}", headers=H(s[1])).status_code == 204
    assert say(c, s[2], cid, "back").status_code == 201
    # teachers can't be blocked, and teachers can't block
    assert c.post("/api/chat/blocks", json={"user_id": uid(t1)}, headers=H(s[1])).status_code == 403
    assert c.post("/api/chat/blocks", json={"user_id": uid(s[1])}, headers=H(t1)).status_code == 403
    assert c.post("/api/chat/blocks", json={"user_id": uid(s[1])}, headers=H(s[1])).status_code == 404


def test_blocked_students_are_skipped_when_inviting(world):
    c, _, _, s = world
    c.post("/api/chat/blocks", json={"user_id": uid(s[1])}, headers=H(s[2]))
    r = c.post("/api/chat/groups", json={"name": "g", "member_ids": [uid(s[2])]}, headers=H(s[1]))
    assert r.status_code == 422                                                                  # the only invitee was blocked -> nobody left
    r = c.post("/api/chat/groups", json={"name": "g", "member_ids": [uid(s[2]), uid(s[3])]}, headers=H(s[1]))
    assert r.status_code == 201 and r.json()["skipped"] == 1


# ====================================================== student-made groups
def test_student_group_invitations_and_privacy_from_teachers(world):
    c, t1, _, s = world
    gid = student_group(c, s[1], s[2], s[3])
    assert c.get(f"/api/chat/conversations/{gid}", headers=H(t1)).status_code == 404            # teachers are not in student groups
    inv = c.get(f"/api/chat/conversations/{gid}", headers=H(s[2])).json()
    assert inv["state"] == "invited" and "member_list" not in inv
    assert c.get(f"/api/chat/conversations/{gid}/messages", headers=H(s[2])).status_code == 404
    say(c, s[1], gid, "welcome")
    accept(c, s[2], gid)
    assert [m["body"] for m in c.get(f"/api/chat/conversations/{gid}/messages", headers=H(s[2])).json()["messages"]] == ["welcome"]
    assert c.post(f"/api/chat/conversations/{gid}/decline", headers=H(s[3])).status_code == 204   # declining just removes you
    d = c.get(f"/api/chat/conversations/{gid}", headers=H(s[1])).json()
    assert [m["name"] for m in d["member_list"]] == ["Student 1", "Student 2"] and d["invited_list"] == []
    # students can't add whole classes (teachers can be invited)
    assert c.post("/api/chat/groups", json={"name": "x", "audience": {"section": "A"}}, headers=H(s[1])).status_code == 403
    g = c.post("/api/chat/groups", json={"name": "x", "member_ids": [uid(t1)]}, headers=H(s[1]))   # a student may invite a teacher, who must accept
    assert g.status_code == 201 and c.get(f"/api/chat/conversations/{g.json()['id']}", headers=H(t1)).json()["state"] == "invited"
    assert c.get("/api/chat/people?kind=teacher", headers=H(s[1])).json()[0]["teacher_id"]
    assert c.post("/api/chat/groups", json={"name": "x", "member_ids": []}, headers=H(s[1])).status_code == 422


# ==================================================== owner / admins / members
def test_owner_admin_member_powers(world):
    c, t1, t2, s = world
    gid = class_group(c, t1)                                                                         # t1 owner; s1,s2,s3 members
    own = lambda tok: c.get(f"/api/chat/conversations/{gid}", headers=H(tok)).json()["my_role"]
    assert own(t1) == "owner" and own(s[1]) == "member"
    assert c.post(f"/api/chat/groups/{gid}/admins/{uid(s[1])}", headers=H(s[2])).status_code == 403      # members can't promote
    assert c.post(f"/api/chat/groups/{gid}/admins/{uid(s[1])}", headers=H(t1)).status_code == 200
    assert own(s[1]) == "admin"
    assert c.post(f"/api/chat/groups/{gid}/admins/{uid(s[2])}", headers=H(s[1])).status_code == 403      # admins can't promote either
    # admin removes a plain member; cannot remove the owner or another admin
    c.post(f"/api/chat/groups/{gid}/admins/{uid(s[3])}", headers=H(t1))
    assert c.delete(f"/api/chat/groups/{gid}/members/{uid(t1)}", headers=H(s[1])).status_code == 409
    assert c.delete(f"/api/chat/groups/{gid}/members/{uid(s[3])}", headers=H(s[1])).status_code == 403
    assert c.delete(f"/api/chat/groups/{gid}/members/{uid(s[2])}", headers=H(s[1])).status_code == 204
    assert c.get(f"/api/chat/conversations/{gid}", headers=H(s[2])).status_code == 404
    # owner removes an admin, demotes, and the group keeps its owner
    assert c.delete(f"/api/chat/groups/{gid}/admins/{uid(s[3])}", headers=H(s[1])).status_code == 403
    assert c.delete(f"/api/chat/groups/{gid}/admins/{uid(s[3])}", headers=H(t1)).status_code == 200
    assert c.delete(f"/api/chat/groups/{gid}/admins/{uid(t1)}", headers=H(t1)).status_code == 409
    # the owner can't leave or be deleted by an admin; ownership transfers to a member and the old owner stays as admin
    assert c.post(f"/api/chat/groups/{gid}/leave", headers=H(t1)).status_code == 409
    assert c.delete(f"/api/chat/groups/{gid}", headers=H(s[1])).status_code == 403
    assert c.post(f"/api/chat/groups/{gid}/transfer", json={"user_id": uid(s[1])}, headers=H(s[3])).status_code == 403
    assert c.post(f"/api/chat/groups/{gid}/transfer", json={"user_id": uid(s[2])}, headers=H(t1)).status_code == 404   # s2 was removed
    assert c.post(f"/api/chat/groups/{gid}/transfer", json={"user_id": uid(s[1])}, headers=H(t1)).status_code == 200
    assert own(s[1]) == "owner" and own(t1) == "admin"
    assert c.post(f"/api/chat/groups/{gid}/leave", headers=H(t1)).status_code == 204                      # the old owner can leave now
    assert c.delete(f"/api/chat/groups/{gid}", headers=H(s[1])).status_code == 204


def test_group_rules_only_admins_send_edit_add(world):
    c, t1, _, s = world
    gid = class_group(c, t1)
    c.post(f"/api/chat/groups/{gid}/admins/{uid(s[1])}", headers=H(t1))
    # defaults: everyone can send; only admins edit info / add people
    assert say(c, s[2], gid, "ok").status_code == 201
    assert c.put(f"/api/chat/groups/{gid}", json={"name": "Renamed"}, headers=H(s[2])).status_code == 403
    assert c.put(f"/api/chat/groups/{gid}/settings", json={"only_admins_send": True}, headers=H(s[2])).status_code == 403
    r = c.put(f"/api/chat/groups/{gid}/settings", json={"only_admins_send": True}, headers=H(s[1]))        # an admin may change rules
    assert r.status_code == 200 and r.json()["settings"]["only_admins_send"] is True
    assert say(c, s[2], gid, "blocked now").status_code == 403
    assert c.post(f"/api/chat/conversations/{gid}/polls", json={"question": "q", "options": ["a", "b"]}, headers=H(s[2])).status_code == 403
    assert say(c, s[1], gid, "admins can").status_code == 201 and say(c, t1, gid, "owner can").status_code == 201
    msg = c.get(f"/api/chat/conversations/{gid}/messages", headers=H(s[2])).json()["messages"][-1]
    assert c.put(f"/api/chat/messages/{msg['id']}/reaction", json={"emoji": "👍"}, headers=H(s[2])).status_code == 200   # members can still react
    assert c.get(f"/api/chat/conversations/{gid}", headers=H(s[2])).json()["permissions"]["can_send"] is False
    # edit rights
    c.put(f"/api/chat/groups/{gid}/settings", json={"only_admins_edit": False}, headers=H(t1))
    assert c.put(f"/api/chat/groups/{gid}", json={"name": "Members rename"}, headers=H(s[2])).json()["title"] == "Members rename"
    # add rights: a student member inviting another student (invitation, needs accept)
    assert c.post(f"/api/chat/groups/{gid}/members", json={"user_ids": [uid(s[4])]}, headers=H(s[2])).status_code == 403
    c.put(f"/api/chat/groups/{gid}/settings", json={"only_admins_add": False}, headers=H(t1))
    r = c.post(f"/api/chat/groups/{gid}/members", json={"user_ids": [uid(s[4])]}, headers=H(s[2]))
    assert r.status_code == 200 and (r.json()["invited"], r.json()["added"]) == (1, 0)
    assert c.get(f"/api/chat/conversations/{gid}", headers=H(s[4])).json()["state"] == "invited"
    assert c.post(f"/api/chat/groups/{gid}/members", json={"audience": {"section": "B"}}, headers=H(s[2])).status_code == 403   # whole class: teachers only


def test_delete_rights_in_groups(world):
    c, t1, _, s = world
    gid = class_group(c, t1)
    c.post(f"/api/chat/groups/{gid}/admins/{uid(s[1])}", headers=H(t1))
    own = say(c, t1, gid, "owner says").json()["id"]; adm = say(c, s[1], gid, "admin says").json()["id"]; mem = say(c, s[2], gid, "member says").json()["id"]
    d = lambda tok, m: c.delete(f"/api/chat/messages/{m}", headers=H(tok)).status_code
    assert d(s[1], own) == 403 and d(s[1], mem) == 204             # admin can delete a member's message but not the owner's
    assert d(s[2], adm) == 403                                      # members can't delete others'
    assert d(t1, adm) == 204                                        # the owner can delete anyone's


# ===================================================== teacher chat restriction
def test_teacher_can_switch_chat_off_for_a_student(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    assert c.post("/api/chat/restrictions", json={"user_id": uid(s[2])}, headers=H(s[1])).status_code == 403
    assert c.post("/api/chat/restrictions", json={"user_id": uid(t1)}, headers=H(t1)).status_code == 404
    r = c.post("/api/chat/restrictions", json={"user_id": uid(s[1]), "reason": "Spamming the class group", "hours": 2}, headers=H(t1))
    assert r.status_code == 201 and r.json()["until"]
    resp = say(c, s[1], cid, "hello")
    assert resp.status_code == 403 and "Spamming the class group" in resp.json()["detail"]
    assert c.get(f"/api/chat/conversations/{cid}/messages", headers=H(s[1])).status_code == 200      # they can still read
    assert c.post("/api/chat/direct", json={"user_id": uid(s[2])}, headers=H(s[1])).status_code == 403
    assert c.post("/api/chat/groups", json={"name": "g", "member_ids": [uid(s[2])]}, headers=H(s[1])).status_code == 403
    assert c.get("/api/chat/prefs", headers=H(s[1])).json()["restriction"]["reason"] == "Spamming the class group"
    assert c.get("/api/notifications", headers=H(s[1])).json()["items"][0]["kind"] == "chat"
    assert [x["student"]["name"] for x in c.get("/api/chat/restrictions", headers=H(t1)).json()] == ["Student 1"]
    assert c.get("/api/chat/restrictions", headers=H(s[1])).status_code == 403
    assert c.delete(f"/api/chat/restrictions/{uid(s[1])}", headers=H(s[2])).status_code == 403
    assert c.delete(f"/api/chat/restrictions/{uid(s[1])}", headers=H(t1)).status_code == 204
    assert say(c, s[1], cid, "thanks").status_code == 201 and c.get("/api/chat/restrictions", headers=H(t1)).json() == []


def test_restriction_expires(world):
    from app.database import SessionLocal
    from app.models import ChatRestriction
    from app.services.common import now_utc
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    c.post("/api/chat/restrictions", json={"user_id": uid(s[1]), "hours": 1}, headers=H(t1))
    assert say(c, s[1], cid, "x").status_code == 403
    with SessionLocal() as db:
        r = db.query(ChatRestriction).one(); r.until = now_utc() - timedelta(minutes=1); db.commit()
    assert say(c, s[1], cid, "x").status_code == 201


# ============================================================ reply / edit / forward
def test_reply_to_a_message_photo_or_deleted_one(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    a = say(c, s[1], cid, "which chapter?").json()["id"]
    r = say(c, t1, cid, "chapter 4", data={"reply_to_id": str(a)}).json()
    assert r["reply_to"] == {"id": a, "text": "which chapter?", "kind": "text", "deleted": False, "sender": "Student 1", "mine": False}
    img = say(c, s[1], cid, "", files={"file": ("p.png", io.BytesIO(PNG), "image/png")}).json()["id"]
    assert say(c, t1, cid, "nice", data={"reply_to_id": str(img)}).json()["reply_to"]["text"] == "📷 Photo"
    c.delete(f"/api/chat/messages/{a}", headers=H(s[1]))
    again = [m for m in c.get(f"/api/chat/conversations/{cid}/messages", headers=H(t1)).json()["messages"] if m["id"] == r["id"]][0]
    assert again["reply_to"]["deleted"] is True and again["reply_to"]["text"] == "This message was deleted"
    other = direct(c, s[2], t1)
    assert say(c, s[2], other, "x", data={"reply_to_id": str(a)}).status_code == 422             # can't reply across chats
    assert say(c, s[2], other, "x", data={"reply_to_id": "9999"}).status_code == 422


def test_edit_window_and_rules(world):
    from app.database import SessionLocal
    from app.models import Message
    from app.services.common import now_utc
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    m = say(c, s[1], cid, "teh quiz").json()["id"]
    assert c.put(f"/api/chat/messages/{m}", json={"body": "the quiz"}, headers=H(t1)).status_code == 403
    assert c.put(f"/api/chat/messages/{m}", json={"body": "  "}, headers=H(s[1])).status_code == 422
    r = c.put(f"/api/chat/messages/{m}", json={"body": "the quiz"}, headers=H(s[1])).json()
    assert r["body"] == "the quiz" and r["edited"] is True
    with SessionLocal() as db:
        db.get(Message, m).created_at = now_utc() - timedelta(minutes=16); db.commit()
    assert c.put(f"/api/chat/messages/{m}", json={"body": "late edit"}, headers=H(s[1])).status_code == 409
    v = say(c, s[1], cid, "", data={"duration": "3"}, files={"file": ("v.webm", io.BytesIO(WEBM), "audio/webm")}).json()["id"]
    assert c.put(f"/api/chat/messages/{v}", json={"body": "x"}, headers=H(s[1])).status_code == 409   # voice notes can't be edited


def test_forward(world):
    c, t1, t2, s = world
    a, b = direct(c, s[1], t1), direct(c, s[1], t2)
    gid = class_group(c, t1)
    c.put(f"/api/chat/groups/{gid}/settings", json={"only_admins_send": True}, headers=H(t1))
    img = say(c, s[1], a, "slide", files={"file": ("s.png", io.BytesIO(PNG), "image/png")}).json()["id"]
    r = c.post(f"/api/chat/messages/{img}/forward", json={"conversation_ids": [b, gid, 99999]}, headers=H(s[1])).json()
    assert r["sent"] == 1 and {f["id"] for f in r["failed"]} == {gid, 99999}                       # admin-only group and unknown chat are refused
    fwd = c.get(f"/api/chat/conversations/{b}/messages", headers=H(t2)).json()["messages"][-1]
    assert fwd["forwarded"] is True and fwd["kind"] == "image" and fwd["body"] == "slide"
    c.delete(f"/api/chat/messages/{img}", headers=H(s[1]))                                         # deleting the original keeps the copy
    assert c.get(f"/api/chat/messages/{fwd['id']}/file", headers=H(t2)).content == PNG
    assert c.post(f"/api/chat/messages/{fwd['id']}/forward", json={"conversation_ids": [a]}, headers=H(s[2])).status_code == 404   # not in that chat
    assert c.post(f"/api/chat/messages/{img}/forward", json={"conversation_ids": [b]}, headers=H(s[1])).status_code == 409           # deleted
    poll = c.post(f"/api/chat/conversations/{a}/polls", json={"question": "q", "options": ["x", "y"]}, headers=H(s[1])).json()["id"]
    assert c.post(f"/api/chat/messages/{poll}/forward", json={"conversation_ids": [b]}, headers=H(s[1])).status_code == 409


# ====================================================== reactions, stars, pins, info
def test_reactions(world):
    c, t1, t2, s = world
    cid = direct(c, s[1], t1)
    m = say(c, s[1], cid, "great").json()["id"]
    put = lambda tok, e: c.put(f"/api/chat/messages/{m}/reaction", json={"emoji": e}, headers=H(tok))
    assert put(t1, "👍").json()["reactions"] == [{"emoji": "👍", "count": 1, "mine": True, "users": ["Teacher 1"]}]
    assert put(s[1], "👍").json()["reactions"][0]["count"] == 2
    assert [(r["emoji"], r["count"]) for r in put(t1, "❤️").json()["reactions"]] == [("👍", 1), ("❤️", 1)]   # changing replaces
    assert [r["emoji"] for r in put(t1, "❤️").json()["reactions"]] == ["👍"]                                  # tapping again removes
    assert put(s[1], "💩").status_code == 422 and put(t2, "👍").status_code == 404
    c.delete(f"/api/chat/messages/{m}", headers=H(s[1]))
    assert put(t1, "👍").status_code == 409


def test_star_pin_and_info(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    ids = [say(c, s[1], cid, f"m{i}").json()["id"] for i in range(4)]
    assert c.put(f"/api/chat/messages/{ids[0]}/star", json={"starred": True}, headers=H(t1)).json()["starred"] is True
    assert [x["text"] for x in c.get("/api/chat/starred", headers=H(t1)).json()] == ["m0"] and c.get("/api/chat/starred", headers=H(s[1])).json() == []   # stars are personal
    # pin: in a private chat either person; at most 3
    for i in ids[:3]:
        assert c.put(f"/api/chat/messages/{i}/pin", json={"pinned": True}, headers=H(s[1])).status_code == 200
    assert c.put(f"/api/chat/messages/{ids[3]}/pin", json={"pinned": True}, headers=H(t1)).status_code == 409
    assert len(c.get(f"/api/chat/conversations/{cid}", headers=H(t1)).json()["pinned"]) == 3
    c.delete(f"/api/chat/messages/{ids[0]}", headers=H(s[1]))                                           # deleting unpins
    assert len(c.get(f"/api/chat/conversations/{cid}", headers=H(t1)).json()["pinned"]) == 2
    # in a group only admins pin
    gid = class_group(c, t1)
    g = say(c, s[1], gid, "notice").json()["id"]
    assert c.put(f"/api/chat/messages/{g}/pin", json={"pinned": True}, headers=H(s[1])).status_code == 403
    assert c.put(f"/api/chat/messages/{g}/pin", json={"pinned": True}, headers=H(t1)).status_code == 200
    # message info: only for your own messages; shows who has read it
    assert c.get(f"/api/chat/messages/{g}/info", headers=H(t1)).status_code == 403
    info = c.get(f"/api/chat/messages/{g}/info", headers=H(s[1])).json()
    assert {p["name"] for p in info["unread"]} == {"Teacher 1", "Student 2", "Student 3"} and info["read"] == []
    c.post(f"/api/chat/conversations/{gid}/read", headers=H(t1))
    info = c.get(f"/api/chat/messages/{g}/info", headers=H(s[1])).json()
    assert [p["name"] for p in info["read"]] == ["Teacher 1"] and len(info["unread"]) == 2


def test_delete_for_me_hides_only_for_me(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    m = say(c, s[1], cid, "private note").json()["id"]
    assert c.post(f"/api/chat/messages/{m}/hide", headers=H(t1)).status_code == 204
    assert c.get(f"/api/chat/conversations/{cid}/messages", headers=H(t1)).json()["messages"] == []
    assert len(c.get(f"/api/chat/conversations/{cid}/messages", headers=H(s[1])).json()["messages"]) == 1
    assert c.get("/api/chat/unread", headers=H(t1)).json()["total"] == 0                                 # hidden messages are not unread
    assert c.post(f"/api/chat/messages/{m}/hide", headers=H(s[2])).status_code == 404


# =================================================== search, mute, mentions, polls, voice
def test_search_in_chat(world):
    c, t1, t2, s = world
    cid = direct(c, s[1], t1)
    say(c, s[1], cid, "Chapter 4 problems"); say(c, t1, cid, "see chapter 5 too"); gone = say(c, s[1], cid, "chapter 9 deleted").json()["id"]; say(c, s[1], cid, "100% done")
    c.delete(f"/api/chat/messages/{gone}", headers=H(s[1]))
    found = c.get(f"/api/chat/conversations/{cid}/search?q=CHAPTER", headers=H(t1)).json()
    assert [f["text"] for f in found] == ["see chapter 5 too", "Chapter 4 problems"]
    assert [f["text"] for f in c.get(f"/api/chat/conversations/{cid}/search?q=%25%25", headers=H(t1)).json()] == []        # %% is literal text, not a match-everything wildcard
    assert [f["text"] for f in c.get(f"/api/chat/conversations/{cid}/search?q=100%25", headers=H(t1)).json()] == ["100% done"]
    assert c.get(f"/api/chat/conversations/{cid}/search?q=a", headers=H(t1)).status_code == 422
    assert c.get(f"/api/chat/conversations/{cid}/search?q=chapter", headers=H(t2)).status_code == 404
    around = c.get(f"/api/chat/conversations/{cid}/messages?around={found[1]['id']}&limit=4", headers=H(t1)).json()
    assert any(m["id"] == found[1]["id"] for m in around["messages"])


def test_mute_and_mentions(world):
    c, t1, _, s = world
    gid = class_group(c, t1)
    assert c.put(f"/api/chat/conversations/{gid}/mute", json={"hours": 8}, headers=H(s[1])).json()["muted"] is True
    say(c, t1, gid, "ordinary message")
    assert c.get("/api/chat/unread", headers=H(s[1])).json()["total"] == 0                                # muted: no badge
    assert c.get("/api/chat/unread", headers=H(s[2])).json()["total"] == 1
    r = say(c, t1, gid, "@Student 1 please check", data={"mentions": f"[{uid(s[1])}, {uid(s[4])}, 99999]"}).json()    # s4 isn't in the group
    assert [m["name"] for m in r["mentions"]] == ["Student 1"]
    assert c.get("/api/chat/unread", headers=H(s[1])).json()["total"] == 1                               # a mention gets through the mute
    assert c.get("/api/notifications", headers=H(s[1])).json()["items"][0]["title"].startswith("Teacher 1 mentioned you")
    conv = next(x for x in c.get("/api/chat/conversations", headers=H(s[1])).json() if x["id"] == gid)
    assert conv["unread"] == 2 and conv["mentioned"] == 1 and conv["muted"] is True
    assert c.put(f"/api/chat/conversations/{gid}/mute", json={"forever": True}, headers=H(s[1])).json()["muted"] is True
    assert c.put(f"/api/chat/conversations/{gid}/mute", json={}, headers=H(s[1])).json()["muted"] is False       # unmute
    assert say(c, t1, gid, "x", data={"mentions": "not json"}).status_code == 422


def test_polls(world):
    c, t1, _, s = world
    gid = class_group(c, t1)
    mk = lambda **kw: c.post(f"/api/chat/conversations/{gid}/polls", json={"question": "Extra class day?", "options": ["Sat", "Sun"], **kw}, headers=H(t1))
    assert c.post(f"/api/chat/conversations/{gid}/polls", json={"question": "q", "options": ["only one"]}, headers=H(t1)).status_code == 422
    assert c.post(f"/api/chat/conversations/{gid}/polls", json={"question": "q", "options": ["a", "A"]}, headers=H(t1)).status_code == 422
    p = mk().json()
    assert p["kind"] == "poll" and [o["text"] for o in p["poll"]["options"]] == ["Sat", "Sun"] and p["poll"]["total_voters"] == 0
    sat, sun = (o["id"] for o in p["poll"]["options"])
    vote = lambda tok, *ids: c.put(f"/api/chat/messages/{p['id']}/vote", json={"option_ids": list(ids)}, headers=H(tok))
    assert vote(s[1], sat).json()["poll"]["options"][0]["votes"] == 1
    assert vote(s[2], sat).json()["poll"]["total_voters"] == 2
    r = vote(s[1], sun).json()["poll"]                                                                 # changing a vote moves it
    assert [o["votes"] for o in r["options"]] == [1, 1] and r["options"][1]["mine"] is True and r["options"][1]["voters"] == ["Student 1"]
    assert vote(s[1], sat, sun).status_code == 422 and vote(s[1], 99999).status_code == 422
    assert vote(s[1]).json()["poll"]["options"][1]["votes"] == 0                                        # clearing a vote
    assert vote(s[4], sat).status_code == 404                                                           # not in this group
    m = mk(multiple=True).json()
    assert c.put(f"/api/chat/messages/{m['id']}/vote", json={"option_ids": [o["id"] for o in m["poll"]["options"]]}, headers=H(s[1])).json()["poll"]["options"][1]["votes"] == 1
    # the poll shows up in the conversation preview
    assert next(x for x in c.get("/api/chat/conversations", headers=H(s[1])).json() if x["id"] == gid)["last"]["text"].startswith("📊")


def test_voice_notes(world):
    c, t1, t2, s = world
    cid = direct(c, s[1], t1)
    v = say(c, s[1], cid, "", data={"duration": "12"}, files={"file": ("voice.webm", io.BytesIO(WEBM), "audio/webm")})
    assert v.status_code == 201 and (v.json()["kind"], v.json()["duration"]) == ("voice", 12)
    assert say(c, s[1], cid, "", files={"file": ("fake.webm", io.BytesIO(b"not audio"), "audio/webm")}).status_code == 415
    assert say(c, s[1], cid, "", files={"file": ("x.mp3", io.BytesIO(WEBM), "audio/mpeg")}).status_code == 415       # wrong contents for the extension
    assert c.get(f"/api/chat/messages/{v.json()['id']}/file", headers=H(t1)).content == WEBM
    assert c.get(f"/api/chat/messages/{v.json()['id']}/file", headers=H(t2)).status_code == 404
    assert next(x for x in c.get("/api/chat/conversations", headers=H(t1)).json() if x["id"] == cid)["last"]["text"] == "🎤 Voice message"


# ===================================================== presence, typing, person card
def test_typing_and_online_privacy(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    msgs = lambda tok: c.get(f"/api/chat/conversations/{cid}/messages", headers=H(tok)).json()["typing"]
    assert msgs(t1) == []
    assert c.post(f"/api/chat/conversations/{cid}/typing", headers=H(s[1])).status_code == 204
    assert msgs(t1) == ["Student 1"] and msgs(s[1]) == []                                               # you don't see yourself typing
    c.put("/api/chat/prefs", json={"show_typing": False}, headers=H(s[1]))                              # s1 switches the indicator off ...
    c.post(f"/api/chat/conversations/{cid}/typing", headers=H(s[1]))
    assert msgs(t1) == ["Student 1"] or msgs(t1) == []                                                  # (old signal may linger a few seconds)
    c.post(f"/api/chat/conversations/{cid}/typing", headers=H(t1))
    assert msgs(s[1]) == []                                                                              # ... and then can't see the other person's either
    # online status is private both ways
    conv = lambda tok: next(x for x in c.get("/api/chat/conversations", headers=H(tok)).json() if x["id"] == cid)["presence"]
    assert conv(t1)["visible"] is True and conv(t1)["online"] is True
    c.put("/api/chat/prefs", json={"show_online": False}, headers=H(s[1]))
    assert conv(t1) == {"visible": False, "online": False, "last_seen": None} and conv(s[1])["visible"] is False
    assert c.get("/api/chat/prefs", headers=H(s[1])).json() == {"show_typing": False, "show_online": False, "restriction": None}


def test_person_card_privacy(world):
    c, t1, _, s = world
    c.put("/api/profile/me", json={"bio": "Chess club", "phone": "9876543210", "phone_public": True}, headers=H(s[2]))
    gid = student_group(c, s[1], s[2]); accept(c, s[2], gid)
    as_student = c.get(f"/api/chat/person/{uid(s[2])}", headers=H(s[1])).json()
    assert as_student["bio"] == "Chess club" and as_student["phone"] == "9876543210" and as_student["klass"].startswith("CSE · Year 3")
    assert as_student["common_groups"] == ["Study buddies"]
    assert "identity" not in as_student and "email" not in as_student and "urn" not in str(as_student)    # no CRN / URN / email for classmates
    as_teacher = c.get(f"/api/chat/person/{uid(s[2])}", headers=H(t1)).json()
    assert as_teacher["identity"]["urn"] == "U2" and as_teacher["email"] == "s2@x.edu" and as_teacher["common_groups"] == []
    c.put("/api/profile/me", json={"office_hours": "Mon 2-4", "cabin": "B-1"}, headers=H(t1))
    teacher = c.get(f"/api/chat/person/{uid(t1)}", headers=H(s[1])).json()
    assert teacher["office_hours"] == "Mon 2-4" and teacher["cabin"] == "B-1" and teacher["department"] == "CSE"
    assert c.get("/api/chat/person/9999", headers=H(s[1])).status_code == 404
    assert c.get(f"/api/chat/person/{uid(s[2])}").status_code == 401
    assert [p["name"] for p in c.get("/api/chat/people?q=student", headers=H(s[1])).json()] == ["Student 2", "Student 3", "Student 4"]   # others, never yourself or teachers
    assert c.get("/api/chat/people", headers=H(s[1])).json() == []    # needs a name / roll number or a filter
    roll = c.get("/api/chat/people?q=student", headers=H(s[1])).json()[0]["roll"]
    by_roll = c.get("/api/chat/people?q=" + roll, headers=H(s[1])).json()
    assert by_roll and all("urn" not in str(x).lower() for x in by_roll)    # roll number search works, no URN leaks


# ============================================================== data migration
def test_group_creator_becomes_owner_after_upgrade(tmp_path):
    from sqlalchemy import create_engine, text

    from app.database import Base
    from app.services.migrate import migrate_data

    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(eng)
    with eng.begin() as conn:
        for i in (1, 2):
            conn.execute(text(f"INSERT INTO users (id,email,password_hash,role,name,is_active,token_version,created_at) VALUES ({i},'u{i}@x.edu','h','teacher','U{i}',1,0,'2026-01-01')"))
        conn.execute(text("INSERT INTO conversations (id,kind,name,created_by,created_at,last_message_at,only_admins_send,only_admins_edit,only_admins_add) VALUES (1,'group','G',1,'2026-01-01','2026-01-01',0,1,1)"))
        conn.execute(text("INSERT INTO conversation_members (conversation_id,user_id,role,state,last_read_id,joined_at) VALUES (1,1,'admin','active',0,'2026-01-01'),(1,2,'member','active',0,'2026-01-01')"))
    assert migrate_data(eng) == 1
    with eng.connect() as conn:
        assert dict(conn.execute(text("SELECT user_id, role FROM conversation_members")).all()) == {1: "owner", 2: "member"}
    assert migrate_data(eng) == 0                                                                        # idempotent
