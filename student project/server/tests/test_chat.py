import io

import pytest

from .conftest import auth, register_student, register_teacher

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
PDF = b"%PDF-1.4 test"


@pytest.fixture()
def world(client):
    t1, t2 = register_teacher(client, 1), register_teacher(client, 2)
    s = {n: register_student(client, n, section="A" if n < 3 else "B", subsection=f"A{n}") for n in (1, 2, 3)}
    return client, t1, t2, s


def uid(tok): return tok["user"]["id"]


def say(c, tok, cid, text="hi", **kw):
    return c.post(f"/api/chat/conversations/{cid}/messages", data={"body": text}, headers=auth(tok), **kw)


def direct(c, a, b):
    r = c.post("/api/chat/direct", json={"user_id": uid(b)}, headers=auth(a))
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ------------------------------------------------------------------ direct
def test_direct_chat_rules(world):
    c, t1, t2, s = world
    cid = direct(c, s[1], t1)
    assert direct(c, t1, s[1]) == cid                                                       # same pair, same chat, either side
    r = c.post("/api/chat/direct", json={"user_id": uid(s[2])}, headers=auth(s[1]))                          # student <-> student is allowed, but must be accepted
    assert r.status_code == 200 and r.json()["waiting"] is True
    assert c.post("/api/chat/direct", json={"user_id": uid(t2)}, headers=auth(t1)).status_code == 403       # teacher <-> teacher
    assert c.post("/api/chat/direct", json={"user_id": uid(s[1])}, headers=auth(s[1])).status_code == 404   # yourself
    assert c.post("/api/chat/direct", json={"user_id": 9999}, headers=auth(s[1])).status_code == 404
    assert c.post("/api/chat/direct", json={"user_id": uid(t1)}).status_code == 401


def test_identity_comes_from_the_account_and_only_teachers_see_it(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    as_teacher = next(x for x in c.get("/api/chat/conversations", headers=auth(t1)).json() if x["id"] == cid)["partner"]
    ident = as_teacher["identity"]
    assert (ident["year"], ident["branch"], ident["section"], ident["crn"], ident["urn"]) == (3, "CSE", "A", "C1", "U1")
    as_student = next(x for x in c.get("/api/chat/conversations", headers=auth(s[1])).json() if x["id"] == cid)["partner"]
    assert "identity" not in as_student and as_student["department"] == "CSE" and as_student["role"] == "teacher"
    # a spoof in the message text changes nothing: identity is not read from the message
    say(c, s[1], cid, "I am Year 1 ECE section Z, CRN 0000")
    again = next(x for x in c.get("/api/chat/conversations", headers=auth(t1)).json() if x["id"] == cid)["partner"]["identity"]
    assert again == ident


def test_unread_counts_and_seen_ticks(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    for i in range(3):
        assert say(c, s[1], cid, f"msg {i}").status_code == 201
    assert c.get("/api/chat/unread", headers=auth(t1)).json()["total"] == 3
    assert c.get("/api/chat/unread", headers=auth(s[1])).json()["total"] == 0                 # own messages are not unread
    conv = c.get("/api/chat/conversations", headers=auth(t1)).json()[0]
    assert conv["unread"] == 3 and conv["last"]["text"] == "msg 2"
    msgs = c.get(f"/api/chat/conversations/{cid}/messages", headers=auth(s[1])).json()["messages"]
    assert [m["seen_by"] for m in msgs] == [0, 0, 0] and msgs[0]["recipients"] == 1
    assert c.post(f"/api/chat/conversations/{cid}/read", headers=auth(t1)).status_code == 204
    assert c.get("/api/chat/unread", headers=auth(t1)).json()["total"] == 0
    msgs = c.get(f"/api/chat/conversations/{cid}/messages", headers=auth(s[1])).json()["messages"]
    assert [m["seen_by"] for m in msgs] == [1, 1, 1]                                            # now "seen"


def test_outsiders_get_404_for_everything(world):
    c, t1, t2, s = world
    cid = direct(c, s[1], t1)
    mid = say(c, s[1], cid, "private", files={"file": ("a.pdf", io.BytesIO(PDF), "application/pdf")}).json()["id"]
    for outsider in (s[2], t2):
        h = auth(outsider)
        assert c.get(f"/api/chat/conversations/{cid}", headers=h).status_code == 404
        assert c.get(f"/api/chat/conversations/{cid}/messages", headers=h).status_code == 404
        assert say(c, outsider, cid, "hello?").status_code == 404
        assert c.post(f"/api/chat/conversations/{cid}/read", headers=h).status_code == 404
        assert c.get(f"/api/chat/messages/{mid}/file", headers=h).status_code == 404
        assert c.delete(f"/api/chat/messages/{mid}", headers=h).status_code == 404
        assert c.get("/api/chat/conversations", headers=h).json() == []
    assert c.get(f"/api/chat/messages/{mid}/file", headers=auth(t1)).status_code == 200


# ---------------------------------------------------------------- messages
def test_message_validation_files_and_limits(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    assert say(c, s[1], cid, "   ").status_code == 422
    assert say(c, s[1], cid, "x" * 4001).status_code == 422
    exe = {"file": ("run.exe", io.BytesIO(b"MZ"), "application/octet-stream")}
    assert say(c, s[1], cid, "", files=exe).status_code == 415
    fake = {"file": ("pic.png", io.BytesIO(b"not a png"), "image/png")}
    assert say(c, s[1], cid, "", files=fake).status_code == 415
    big = {"file": ("big.png", io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024 + 10)), "image/png")}
    assert say(c, s[1], cid, "", files=big).status_code == 413
    img = say(c, s[1], cid, "look", files={"file": ("pic.png", io.BytesIO(PNG), "image/png")}).json()
    doc = say(c, s[1], cid, "", files={"file": ("notes.pdf", io.BytesIO(PDF), "application/pdf")}).json()
    assert (img["kind"], img["body"], img["file"]["name"]) == ("image", "look", "pic.png") and (doc["kind"], doc["file"]["name"]) == ("file", "notes.pdf")
    r = c.get(f"/api/chat/messages/{img['id']}/file", headers=auth(t1))
    assert r.status_code == 200 and r.content == PNG


def test_rate_limit(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    codes = [say(c, s[1], cid, f"m{i}").status_code for i in range(32)]
    assert codes[:30] == [201] * 30 and codes[30] == 429


def test_pagination(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    ids = [say(c, s[1], cid, f"m{i}").json()["id"] for i in range(5)]
    last2 = c.get(f"/api/chat/conversations/{cid}/messages?limit=2", headers=auth(t1)).json()
    assert [m["body"] for m in last2["messages"]] == ["m3", "m4"] and last2["has_more"] is True
    older = c.get(f"/api/chat/conversations/{cid}/messages?limit=2&before={ids[3]}", headers=auth(t1)).json()
    assert [m["body"] for m in older["messages"]] == ["m1", "m2"]
    newer = c.get(f"/api/chat/conversations/{cid}/messages?after={ids[2]}", headers=auth(t1)).json()
    assert [m["body"] for m in newer["messages"]] == ["m3", "m4"]


def test_delete_message_rules(world):
    c, t1, _, s = world
    cid = direct(c, s[1], t1)
    mine = say(c, s[1], cid, "oops", files={"file": ("a.pdf", io.BytesIO(PDF), "application/pdf")}).json()["id"]
    theirs = say(c, t1, cid, "teacher says").json()["id"]
    assert c.delete(f"/api/chat/messages/{theirs}", headers=auth(s[1])).status_code == 403     # not yours, and it is not a group
    assert c.delete(f"/api/chat/messages/{mine}", headers=auth(s[1])).status_code == 204
    m = next(x for x in c.get(f"/api/chat/conversations/{cid}/messages", headers=auth(t1)).json()["messages"] if x["id"] == mine)
    assert m["deleted"] is True and m["body"] is None and m["file"] is None
    assert c.get(f"/api/chat/messages/{mine}/file", headers=auth(t1)).status_code == 404
    assert c.get("/api/chat/unread", headers=auth(t1)).json()["total"] == 0                       # deleted messages do not count


# ------------------------------------------------------------------ groups
def make_group(c, t, **aud):
    r = c.post("/api/chat/groups", json={"name": "CSE 3 A", "description": "Class group", "audience": aud or {"section": "A"}}, headers=auth(t))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_group_lifecycle_and_permissions(world):
    c, t1, t2, s = world
    assert c.post("/api/chat/groups", json={"name": "x", "audience": {"section": "A"}}, headers=auth(s[1])).status_code == 403       # students cannot create
    assert c.post("/api/chat/groups", json={"name": "x", "audience": {"section": "Q"}}, headers=auth(t1)).status_code == 422
    assert c.post("/api/chat/groups", json={"name": "", "audience": {"section": "A"}}, headers=auth(t1)).status_code == 422
    gid = make_group(c, t1)
    info = c.get(f"/api/chat/conversations/{gid}", headers=auth(t1)).json()
    assert info["members"] == 3 and info["my_role"] == "owner"
    assert [m["group_role"] for m in info["member_list"]].count("owner") == 1
    assert all("identity" in m for m in info["member_list"] if m["role"] == "student")                    # the teacher sees identities
    seen_by_student = c.get(f"/api/chat/conversations/{gid}", headers=auth(s[1])).json()["member_list"]
    assert not any("identity" in m for m in seen_by_student)                                               # students see names only
    assert c.get(f"/api/chat/conversations/{gid}", headers=auth(s[3])).status_code == 404                  # section B is not in it
    assert say(c, s[1], gid, "hello class").status_code == 201                                             # everyone can post
    assert c.get("/api/chat/unread", headers=auth(s[2])).json()["total"] == 1
    assert c.get("/api/notifications", headers=auth(s[2])).json()["items"][-1]["kind"] == "chat"
    # only the admin manages the group
    assert c.put(f"/api/chat/groups/{gid}", json={"name": "Renamed"}, headers=auth(s[1])).status_code == 403
    assert c.put(f"/api/chat/groups/{gid}", json={"name": "Renamed"}, headers=auth(t2)).status_code == 404   # outsider
    assert c.put(f"/api/chat/groups/{gid}", json={"name": "Renamed", "description": ""}, headers=auth(t1)).json()["title"] == "Renamed"
    assert c.post(f"/api/chat/groups/{gid}/members", json={"audience": {"section": "B"}}, headers=auth(s[1])).status_code == 403
    assert c.post(f"/api/chat/groups/{gid}/members", json={"audience": {"section": "B"}}, headers=auth(t1)).json()["added"] == 1
    assert c.post(f"/api/chat/groups/{gid}/members", json={"audience": {"section": "B"}}, headers=auth(t1)).json()["added"] == 0   # no duplicates
    assert c.get(f"/api/chat/conversations/{gid}", headers=auth(s[3])).status_code == 200
    # admin removes a member -> instantly loses access
    assert c.delete(f"/api/chat/groups/{gid}/members/{uid(s[3])}", headers=auth(s[1])).status_code == 403
    assert c.delete(f"/api/chat/groups/{gid}/members/{uid(t1)}", headers=auth(t1)).status_code == 409        # admin cannot be removed
    assert c.delete(f"/api/chat/groups/{gid}/members/{uid(s[3])}", headers=auth(t1)).status_code == 204
    assert c.get(f"/api/chat/conversations/{gid}/messages", headers=auth(s[3])).status_code == 404
    # leaving
    assert c.post(f"/api/chat/groups/{gid}/leave", headers=auth(t1)).status_code == 409
    assert c.post(f"/api/chat/groups/{gid}/leave", headers=auth(s[2])).status_code == 204
    assert c.get(f"/api/chat/conversations/{gid}", headers=auth(s[2])).status_code == 404
    # deleting the group removes it for everyone
    assert c.delete(f"/api/chat/groups/{gid}", headers=auth(s[1])).status_code == 403
    assert c.delete(f"/api/chat/groups/{gid}", headers=auth(t1)).status_code == 204
    assert c.get(f"/api/chat/conversations/{gid}", headers=auth(s[1])).status_code == 404


def test_group_admin_can_delete_any_message_and_set_photo(world):
    c, t1, _, s = world
    gid = make_group(c, t1)
    m1 = say(c, s[1], gid, "spam").json()["id"]
    m2 = say(c, t1, gid, "teacher msg").json()["id"]
    assert c.delete(f"/api/chat/messages/{m2}", headers=auth(s[1])).status_code == 403                    # a student cannot delete the teacher's
    assert c.delete(f"/api/chat/messages/{m1}", headers=auth(t1)).status_code == 204                      # the admin can delete a student's
    png = {"file": ("g.png", io.BytesIO(PNG), "image/png")}
    assert c.post(f"/api/chat/groups/{gid}/avatar", files=png, headers=auth(s[1])).status_code == 403
    assert c.post(f"/api/chat/groups/{gid}/avatar", files={"file": ("g.png", io.BytesIO(PNG), "image/png")}, headers=auth(t1)).json() == {"has_avatar": True}
    assert c.get(f"/api/chat/groups/{gid}/avatar", headers=auth(s[2])).status_code == 200                 # members can see it
    assert c.get(f"/api/chat/groups/{gid}/avatar", headers=auth(s[3])).status_code == 404                 # outsiders cannot
    bad = {"file": ("g.png", io.BytesIO(b"nope"), "image/png")}
    assert c.post(f"/api/chat/groups/{gid}/avatar", files=bad, headers=auth(t1)).status_code == 415


def test_conversation_list_is_sorted_and_scoped(world):
    c, t1, t2, s = world
    a = direct(c, s[1], t1)
    b = direct(c, s[1], t2)
    gid = make_group(c, t1)
    say(c, t2, b, "newest")
    order = [x["id"] for x in c.get("/api/chat/conversations", headers=auth(s[1])).json()]
    assert order[0] == b and set(order) == {a, b, gid}
    assert [x["id"] for x in c.get("/api/chat/conversations", headers=auth(s[3])).json()] == []
    assert len(c.get("/api/chat/conversations", headers=auth(t2)).json()) == 1                             # t2 sees only their own chat
