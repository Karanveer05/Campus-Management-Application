"""Regressions for what the full QA pass found: crashes on the owner's (profile-less) account, whitespace-only text saved as names and titles,
phone numbers not checked on the profile page, and no limit on guessing a password."""
from tests.conftest import register_student, register_teacher, student_payload
from tests.test_hod import dept  # noqa: F401  (the fixture)
from tests.test_owner import H, login


def test_the_owner_account_does_not_crash_profile_or_chat(dept):  # noqa: F811
    c = dept["c"]
    owner = login(c, "owner@gndec.ac.in", "OwnerPass123")
    oid = c.get("/api/auth/me", headers=H(owner)).json()["id"]
    assert c.get(f"/api/chat/person/{oid}", headers=H(dept["studs"][0])).status_code == 404
    assert c.put("/api/profile/me", json={"name": "College Owner"}, headers=H(owner)).status_code == 200
    assert c.put("/api/profile/me", json={"bio": "hi"}, headers=H(owner)).status_code == 422
    assert c.post("/api/profile/avatar", files={"file": ("a.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 64, "image/png")}, headers=H(owner)).status_code == 422


def test_whitespace_is_not_a_name_or_a_title(client):
    assert client.post("/api/auth/register/student", json=student_payload(1, name="   ")).status_code == 422
    s = register_student(client, 2)
    assert client.put("/api/profile/me", json={"name": "    "}, headers=H(s)).status_code == 422
    assert client.put("/api/profile/me", json={"phone": "<b>not a phone</b>"}, headers=H(s)).status_code == 422
    assert client.post("/api/expenses/groups", json={"name": "   "}, headers=H(s)).status_code == 422
    t = register_teacher(client, 1)
    assert client.post("/api/announcements", json={"title": "   ", "body": "x", "audience": {"branch": "cse"}}, headers=H(t)).status_code == 422
    assert client.post("/api/announcements", json={"title": "Real title", "body": "  ", "audience": {"branch": "cse"}}, headers=H(t)).status_code == 422


def test_guessing_a_password_is_stopped(client):
    register_student(client, 1)
    bad = {"email": "s1@x.edu", "password": "wrong-password"}
    for _ in range(5):
        assert client.post("/api/auth/login", json=bad).status_code == 401
    r = client.post("/api/auth/login", json=bad)
    assert r.status_code == 429 and "Too many" in r.json()["detail"]
    assert client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).status_code == 429   # paused even with the right one
    assert client.post("/api/auth/login", json={"email": "other@x.edu", "password": "x" * 9}).status_code == 401       # other accounts are not affected
