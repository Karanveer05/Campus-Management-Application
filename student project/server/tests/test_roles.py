"""Roles follow the owner's and HOD's changes at once: a replaced HOD loses the HOD pages and powers, the new HOD gets them, and a teacher is a mentor
only while they have mentees (or a group they made themselves)."""
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Department, Notification
from tests.test_hod import dept  # noqa: F401  (the fixture)
from tests.test_owner import H, login


def me(c, tok):
    return c.get("/api/auth/me", headers=H(tok)).json()


def test_replacing_the_hod_moves_the_powers(dept):  # noqa: F811
    c, old, new = dept["c"], dept["hod"], dept["mentor"]
    owner = login(c, "owner@gndec.ac.in", "OwnerPass123")
    with SessionLocal() as db:
        did = db.scalar(select(Department.id).where(Department.code == "CSE"))
    assert me(c, old)["is_hod"] and not me(c, new)["is_hod"]
    r = c.post(f"/api/owner/departments/{did}/hod", json={"user_id": new["user"]["id"]}, headers=H(owner))
    assert r.status_code == 200, r.text
    a, b = me(c, old), me(c, new)
    assert not a["is_hod"] and not a["is_admin"] and b["is_hod"] and b["hod_of"] == "CSE" and b["is_admin"]
    assert c.get("/api/hod/overview", headers=H(old)).status_code == 403               # the old token keeps working, the HOD powers do not
    assert c.get("/api/hod/overview", headers=H(new)).status_code == 200
    assert c.get("/api/dept-change/hod", headers=H(old)).status_code == 403
    with SessionLocal() as db:
        titles = {(n.user_id, n.title) for n in db.scalars(select(Notification))}
    assert (old["user"]["id"], "You are no longer the HOD of CSE") in titles and (new["user"]["id"], "You are now the HOD of CSE") in titles
    assert c.post(f"/api/owner/departments/{did}/hod", json={"user_id": None}, headers=H(owner)).status_code == 200
    assert not me(c, new)["is_hod"]


def test_mentor_only_while_they_have_mentees(dept):  # noqa: F811
    c, hod, t = dept["c"], dept["hod"], dept["mentor"]
    sid = dept["studs"][0]["user"]["id"]
    assert not me(c, t)["is_mentor"]
    assert c.post("/api/hod/mentees", json={"mentor_id": t["user"]["id"], "student_ids": [sid]}, headers=H(hod)).status_code == 200
    assert me(c, t)["is_mentor"]
    assert c.delete(f"/api/hod/mentees/{sid}", headers=H(hod)).status_code == 204
    assert not me(c, t)["is_mentor"]                                                     # the emptied HOD list does not keep them a mentor
