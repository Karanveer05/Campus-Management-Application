from .conftest import auth, register_student, register_teacher


def test_student_register_login_me(client):
    tok = register_student(client, 1)
    assert tok["user"]["student"]["branch"] == "CSE"  # normalised
    r = client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"})
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers=auth(r.json())).json()
    assert me["role"] == "student" and me["student"]["roll_number"] == "1"


def test_bad_password_and_unknown_user_same_error(client):
    register_student(client, 1)
    a = client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "wrongwrong"})
    b = client.post("/api/auth/login", json={"email": "nobody@x.edu", "password": "wrongwrong"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_duplicate_email_and_crn_rejected(client):
    register_student(client, 1)
    assert client.post("/api/auth/register/student", json={
        "name": "Dup", "email": "s1@x.edu", "password": "password123", "roll_number": "9", "year": 1,
        "branch": "CSE", "section": "A"}).status_code == 409
    assert client.post("/api/auth/register/student", json={
        "name": "Dup", "email": "new@x.edu", "password": "password123", "roll_number": "9", "crn": "C1",
        "year": 1, "branch": "CSE", "section": "A"}).status_code == 409


def test_teacher_registration_needs_invite(client):
    r = client.post("/api/auth/register/teacher", json={
        "name": "Mallory", "email": "m@x.edu", "password": "password123", "teacher_id": "T9",
        "department": "CSE", "invite_code": "guess"})
    assert r.status_code == 403


def test_role_separation(client):
    s, t = register_student(client, 1), register_teacher(client)
    assert client.get("/api/dashboard/teacher", headers=auth(s)).status_code == 403
    assert client.get("/api/dashboard/student", headers=auth(t)).status_code == 403
    assert client.get("/api/dashboard/student", headers=auth(s)).status_code == 200
    assert client.get("/api/dashboard/teacher", headers=auth(t)).status_code == 200
    assert client.get("/api/dashboard/teacher").status_code == 401


def test_logout_revokes_token(client):
    s = register_student(client, 1)
    assert client.post("/api/auth/logout", headers=auth(s)).status_code == 204
    assert client.get("/api/auth/me", headers=auth(s)).status_code == 401


def test_logout_ends_only_this_tab(client):
    """Two tabs signed in as the same person: Logout in one leaves the other signed in."""
    register_student(client, 1)
    login = lambda: client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json()
    tab1, tab2 = login(), login()
    assert client.post("/api/auth/logout", headers=auth(tab1)).status_code == 204
    assert client.get("/api/auth/me", headers=auth(tab1)).status_code == 401
    assert client.get("/api/auth/me", headers=auth(tab2)).status_code == 200


def test_source_and_db_not_served(client):
    for p in ("/server/app/config.py", "/.git/config", "/campus.db", "/server/campus.db"):
        assert client.get(p).status_code == 404


def test_demo_login_is_off_outside_the_demo(client, monkeypatch):
    """The demo's one-click sign-in does not exist on a real server, and on the demo it only works for demo accounts."""
    register_student(client, 1)
    assert client.post("/api/demo/login", json={"id": "s1@x.edu"}).status_code == 404
    from app import config
    monkeypatch.setattr(config, "DEMO_MODE", True)
    assert client.post("/api/demo/login", json={"id": "s1@x.edu"}).status_code == 404          # a real account, not a demo one
