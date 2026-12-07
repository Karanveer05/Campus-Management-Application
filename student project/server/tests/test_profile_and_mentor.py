import io

import pytest

from .conftest import auth, register_student, register_teacher, student_payload

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def png(name="me.png"):
    return {"file": (name, io.BytesIO(PNG), "image/png")}


@pytest.fixture()
def world(client):
    t1, t2 = register_teacher(client, 1), register_teacher(client, 2)
    s = {n: register_student(client, n, section="A" if n < 3 else "B", subsection=f"A{n}") for n in (1, 2, 3)}
    return client, t1, t2, s


# ------------------------------------------------------------------ details
def test_edit_own_details_and_locked_identity(world):
    c, _, _, s = world
    r = c.put("/api/profile/me", json={"name": "Asha K", "bio": "ML fan", "phone": "+91 98765 43210", "phone_public": True}, headers=auth(s[1]))
    assert r.status_code == 200 and r.json()["name"] == "Asha K" and r.json()["phone_public"] is True
    # identity fields are rejected, not silently ignored
    for field, val in (("year", 4), ("section", "Z"), ("branch", "ECE"), ("crn", "X"), ("urn", "X"), ("roll_number", "9"), ("email", "a@b.c")):
        assert c.put("/api/profile/me", json={field: val}, headers=auth(s[1])).status_code == 422, field
    me = c.get("/api/profile/me", headers=auth(s[1])).json()
    assert me["student"]["section"] == "A" and me["student"]["year"] == 3
    assert c.put("/api/profile/me", json={"phone": "abc"}, headers=auth(s[1])).status_code == 422
    assert c.put("/api/profile/me", json={"cabin": "B-1"}, headers=auth(s[1])).status_code == 422  # teacher-only field
    # public flag cannot be on without a number
    c.put("/api/profile/me", json={"phone": ""}, headers=auth(s[2]))
    assert c.put("/api/profile/me", json={"phone_public": True}, headers=auth(s[2])).json()["phone_public"] is False


def test_teacher_extras_and_directory_privacy(world):
    c, t1, t2, s = world
    c.put("/api/profile/me", json={"office_hours": "Mon 2-4pm", "cabin": "B-204", "subjects": ["ML", "AI"], "department": "CSE",
                                   "phone": "9876543210", "public_contact": "t1@college.edu"}, headers=auth(t1))
    d = {t["name"]: t for t in c.get("/api/teachers", headers=auth(s[1])).json()}
    assert set(d) == {"Teacher 1", "Teacher 2"}  # any teacher is visible to any student
    t = d["Teacher 1"]
    assert t["office_hours"] == "Mon 2-4pm" and t["cabin"] == "B-204" and t["subjects"] == ["ML", "AI"]
    assert t["phone"] is None and t["public_contact"] == "t1@college.edu"  # phone private by default
    c.put("/api/profile/me", json={"phone_public": True}, headers=auth(t1))
    assert c.get(f"/api/teachers/{t['user_id']}", headers=auth(s[1])).json()["phone"] == "9876543210"
    assert [x["name"] for x in c.get("/api/teachers?q=AI", headers=auth(s[1])).json()] == ["Teacher 1"]
    assert c.get("/api/teachers").status_code == 401
    assert c.get(f"/api/teachers/{s[1]['user']['id']}", headers=auth(s[2])).status_code == 404  # a student id is not a teacher


# -------------------------------------------------------------------- photo
def test_avatar_upload_and_access_rules(world):
    c, t1, t2, s = world
    assert c.post("/api/profile/avatar", files=png(), headers=auth(s[1])).json() == {"has_avatar": True}
    sid = s[1]["user"]["id"]
    assert c.get(f"/api/profile/avatar/{sid}", headers=auth(s[1])).status_code == 200      # self
    assert c.get(f"/api/profile/avatar/{sid}", headers=auth(t1)).status_code == 200        # a teacher
    assert c.get(f"/api/profile/avatar/{sid}", headers=auth(s[2])).status_code == 404      # another student
    assert c.get(f"/api/profile/avatar/{sid}").status_code == 401
    c.post("/api/profile/avatar", files=png(), headers=auth(t1))
    tid = t1["user"]["id"]
    assert c.get(f"/api/profile/avatar/{tid}", headers=auth(s[3])).status_code == 200      # teacher photos are public to users
    assert c.get("/api/auth/me", headers=auth(s[1])).json()["has_avatar"] is True


def test_avatar_validation_and_delete(world):
    c, _, _, s = world
    bad = {"file": ("x.png", io.BytesIO(b"not an image at all"), "image/png")}
    assert c.post("/api/profile/avatar", files=bad, headers=auth(s[1])).status_code == 415
    pdf = {"file": ("x.pdf", io.BytesIO(b"%PDF-1.4 x"), "application/pdf")}
    assert c.post("/api/profile/avatar", files=pdf, headers=auth(s[1])).status_code == 415   # images only
    big = {"file": ("big.png", io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024 + 10)), "image/png")}
    assert c.post("/api/profile/avatar", files=big, headers=auth(s[1])).status_code == 413
    c.post("/api/profile/avatar", files=png(), headers=auth(s[1]))
    assert c.delete("/api/profile/avatar", headers=auth(s[1])).status_code == 204
    assert c.get(f"/api/profile/avatar/{s[1]['user']['id']}", headers=auth(s[1])).status_code == 404


# ----------------------------------------------------------------- password
def test_password_change_signs_out_other_devices(world):
    c, _, _, s = world
    assert c.post("/api/profile/password", json={"current_password": "nope12345", "new_password": "newpass123"}, headers=auth(s[1])).status_code == 403
    assert c.post("/api/profile/password", json={"current_password": "password123", "new_password": "short"}, headers=auth(s[1])).status_code == 422
    assert c.post("/api/profile/password", json={"current_password": "password123", "new_password": "password123"}, headers=auth(s[1])).status_code == 422
    r = c.post("/api/profile/password", json={"current_password": "password123", "new_password": "newpass123"}, headers=auth(s[1]))
    assert r.status_code == 200
    assert c.get("/api/auth/me", headers=auth(s[1])).status_code == 401                       # old token dead
    assert c.get("/api/auth/me", headers={"Authorization": "Bearer " + r.json()["access_token"]}).status_code == 200
    assert c.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "s1@x.edu", "password": "newpass123"}).status_code == 200


def test_logout_others_keeps_this_device(world):
    c, _, _, s = world
    other = c.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json()
    r = c.post("/api/profile/logout-others", headers=auth(s[1]))
    assert c.get("/api/auth/me", headers=auth(other)).status_code == 401
    assert c.get("/api/auth/me", headers={"Authorization": "Bearer " + r.json()["access_token"]}).status_code == 200


# ------------------------------------------------------------------- mentor
def test_mentor_group_rules(world):
    c, t1, t2, s = world
    r = c.post("/api/mentor/groups", json={"label": "CSE 3 A", "audience": {"section": "A"}}, headers=auth(t1))
    assert r.status_code == 201 and r.json()["added"] == 2
    assert c.get("/api/profile/me", headers=auth(s[1])).json()["mentor"]["name"] == "Teacher 1"
    assert c.get("/api/profile/me", headers=auth(s[3])).json()["mentor"] is None
    # t2 overlaps t1's students -> refused, nothing added
    r = c.post("/api/mentor/groups", json={"label": "x", "audience": {"branch": "CSE"}}, headers=auth(t2))
    assert r.status_code == 409 and "another mentor" in r.json()["detail"]
    assert c.get("/api/mentor/students", headers=auth(t2)).json() == []
    assert c.get("/api/mentor/groups", headers=auth(t2)).json() == []
    # t2 can take the free student
    assert c.post("/api/mentor/groups", json={"label": "B", "audience": {"section": "B"}}, headers=auth(t2)).json()["added"] == 1
    assert c.post("/api/mentor/groups", json={"label": "none", "audience": {"section": "Q"}}, headers=auth(t2)).status_code == 422
    assert c.post("/api/mentor/groups", json={"label": "x", "audience": {"section": "A"}}, headers=auth(s[1])).status_code == 403
    # notification to the mentees
    kinds = [n["kind"] for n in c.get("/api/notifications", headers=auth(s[1])).json()["items"]]
    assert "mentor" in kinds


def test_mentor_can_fix_only_own_mentees(world):
    c, t1, t2, s = world
    c.post("/api/mentor/groups", json={"label": "A", "audience": {"section": "A"}}, headers=auth(t1))
    sid = s[1]["user"]["id"]
    fix = {"year": 3, "branch": "cse", "section": "b", "subsection": "b1", "crn": "NEWCRN", "urn": "NEWURN"}
    assert c.put(f"/api/mentor/students/{sid}/identity", json=fix, headers=auth(t2)).status_code == 404   # not their mentee
    assert c.put(f"/api/mentor/students/{sid}/identity", json=fix, headers=auth(s[1])).status_code == 403
    r = c.put(f"/api/mentor/students/{sid}/identity", json=fix, headers=auth(t1))
    assert r.status_code == 200 and r.json()["section"] == "B" and r.json()["crn"] == "NEWCRN"
    assert c.get("/api/profile/me", headers=auth(s[1])).json()["student"]["urn"] == "NEWURN"
    # duplicates are refused with a clear error
    dup = {**fix, "crn": s[2]["user"] and "C2", "urn": "NEWURN"}
    assert c.put(f"/api/mentor/students/{sid}/identity", json=dup, headers=auth(t1)).status_code == 409
    assert c.put(f"/api/mentor/students/{sid}/identity", json={**fix, "year": 9}, headers=auth(t1)).status_code == 422
    assert c.put(f"/api/mentor/students/{sid}/identity", json={**fix, "is_active": False}, headers=auth(t1)).status_code == 422
    assert "academic details" in c.get("/api/notifications", headers=auth(s[1])).json()["items"][0]["title"]
    # a student who moved sections now receives that section's assignments, not the old one's -> targeting uses the new value
    res = c.post("/api/targeting/preview", json={"section": "B"}, headers=auth(t1)).json()
    assert sid in [x["id"] for x in res["students"]]


def test_sync_and_delete_group(world):
    c, t1, t2, s = world
    g = c.post("/api/mentor/groups", json={"label": "A", "audience": {"section": "A"}}, headers=auth(t1)).json()["id"]
    late = register_student(c, 9, section="A", subsection="A9")
    assert c.post(f"/api/mentor/groups/{g}/sync", headers=auth(t2)).status_code == 404
    assert c.post(f"/api/mentor/groups/{g}/sync", headers=auth(t1)).json() == {"added": 1, "skipped_other_mentor": 0}
    assert len(c.get("/api/mentor/students", headers=auth(t1)).json()) == 3
    assert c.delete(f"/api/mentor/groups/{g}", headers=auth(t2)).status_code == 404
    assert c.delete(f"/api/mentor/groups/{g}", headers=auth(t1)).status_code == 204
    assert c.get("/api/mentor/students", headers=auth(t1)).json() == []
    assert c.get("/api/profile/me", headers=auth(late)).json()["mentor"] is None            # freed
    assert c.post("/api/mentor/groups", json={"label": "A", "audience": {"section": "A"}}, headers=auth(t2)).json()["added"] == 3


# ---------------------------------------------------------------- migration
def test_ensure_columns_adds_missing_columns_keeping_data(tmp_path):
    from sqlalchemy import create_engine, text

    from app.database import Base
    from app.services.migrate import ensure_columns

    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(eng)
    with eng.begin() as conn:
        conn.execute(text("INSERT INTO users (id,email,password_hash,role,name,is_active,token_version,created_at) VALUES (1,'t@x.edu','h','teacher','T',1,0,'2026-01-01')"))
        conn.execute(text("INSERT INTO teacher_profiles (user_id,teacher_id,department,subjects,phone_public) VALUES (1,'T1','CSE','ML',0)"))
        for col in ("cabin", "office_hours", "bio", "phone_public"):
            conn.execute(text(f"ALTER TABLE teacher_profiles DROP COLUMN {col}"))
    added = ensure_columns(eng, Base.metadata)
    assert {"teacher_profiles.cabin", "teacher_profiles.phone_public", "teacher_profiles.office_hours"} <= set(added)
    with eng.connect() as conn:
        row = conn.execute(text("SELECT teacher_id, department, phone_public, cabin FROM teacher_profiles")).one()
    assert tuple(row) == ("T1", "CSE", 0, None)
    assert ensure_columns(eng, Base.metadata) == []  # idempotent
