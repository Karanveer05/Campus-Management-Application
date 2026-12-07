"""The owner's student list: students no longer sign up; the owner uploads them, each gets a temporary password and signs in with their URN (or email)."""
from sqlalchemy import select

from app.database import SessionLocal
from app.models import StaffCredential, User
from tests.test_hod import dept  # noqa: F401  (a fixture: a college with an owner, CSE / ECE ...)
from tests.test_owner import H, login

CSV = ("Name,URN,CRN,Roll No,Branch,Year,Section,Group,Semester,Email,Phone\n"
       "Asha Rani,2302101,CR101,101,CSE,3rd,A,A1,5,asha@x.edu,98140 00001\n"          # 1 a good row with an email
       "Bhavna Gill,2302102,CR102,102,Computer Science and Engineering,III,A,,,,\n"    # 2 no email: signs in with the URN; branch by its full name; year in Roman figures
       "Chetan Sood,,,103,CSE,3,A,,,,\n"                                               # 3 neither URN nor email
       "Deep Kaur,2302104,,104,Mechanical Wizardry,3,A,,,,\n"                          # 4 a department that does not exist
       "Esha Bedi,2302101,,105,CSE,3,A,,,,\n"                                           # 5 URN listed twice
       "Farhan Ali,2302106,,106,CSE,9,A,,,,\n"                                          # 6 year out of range
       "Gurpreet Singh,2302107,,107,ECE,1,B,,6,,\n"                                     # 7 semester 6 is not in year 1
       "Teacher Two,,,,CSE,2,A,,,t2@x.edu,\n")                                          # 8 that email is a teacher's


def upload(c, owner, text=CSV, name="students.csv"):
    r = c.post("/api/owner/staff-import", data={"kind": "students"}, files={"file": (name, text.encode(), "text/csv")}, headers=H(owner))
    assert r.status_code == 201, r.text
    return r.json()


def test_the_owner_uploads_students_who_then_sign_in_with_their_urn(dept):  # noqa: F811
    c = dept["c"]
    owner = login(c, "owner@gndec.ac.in", "OwnerPass123")
    p = upload(c, owner)
    rows = {r["n"] - 1: r for r in p["rows"]}                                        # numbered by file line; the titles are line 1
    assert p["kind"] == "students" and {"Name", "URN", "Branch", "Year", "Section"} <= set(p["columns"])
    assert not rows[2]["problems"] and rows[2]["branch"] == "CSE" and rows[2]["year"] == 3 and rows[1]["subsection"] == "A1" and rows[1]["semester"] == 5
    assert "URN or an email" in " ".join(rows[3]["problems"]) and "no department" in " ".join(rows[4]["problems"]).lower()
    assert "listed twice" in " ".join(rows[5]["problems"]) and "year" in " ".join(rows[6]["problems"]).lower() and "Semester 6 is not in year 1" in " ".join(rows[7]["problems"])
    assert "teacher account" in " ".join(rows[8]["problems"])
    assert p["summary"]["create"] == 2 and p["summary"]["problems"] == 6

    r = c.post(f"/api/owner/staff-import/{p['id']}/apply", json={}, headers=H(owner))
    assert r.status_code == 200, r.text
    made = {x["name"]: x for x in r.json()["created"]}
    assert set(made) == {"Asha Rani", "Bhavna Gill"} and made["Bhavna Gill"]["login"] == "2302102" and len(made["Bhavna Gill"]["temp_password"]) == 10

    # Bhavna has no email: she signs in with her URN and must choose her own password
    tok = c.post("/api/auth/login", json={"email": "2302102", "password": made["Bhavna Gill"]["temp_password"]})
    assert tok.status_code == 200, tok.text
    me = c.get("/api/auth/me", headers=H(tok.json())).json()
    assert me["role"] == "student" and me["must_change_password"] is True and me["student"]["branch"] == "CSE" and me["student"]["section"] == "A"
    assert c.post("/api/auth/first-password", json={"current_password": made["Bhavna Gill"]["temp_password"], "new_password": "MyOwnPass99"}, headers=H(tok.json())).status_code == 200
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.name == "Bhavna Gill"))
        assert u.must_change_password is False and db.get(StaffCredential, u.id) is None                  # the temporary password is forgotten
        assert u.email.endswith("@students.invalid")
    assert c.post("/api/auth/login", json={"email": "2302102", "password": "MyOwnPass99"}).status_code == 200
    assert c.post("/api/auth/login", json={"email": "asha@x.edu", "password": made["Asha Rani"]["temp_password"]}).status_code == 200   # the email works too

    # the same list again: nobody is made twice; a change of section is an update
    again = upload(c, owner, CSV.replace("2302102,CR102,102,Computer Science and Engineering,III,A", "2302102,CR102,102,Computer Science and Engineering,III,B"))
    r2 = {r["n"] - 1: r for r in again["rows"]}
    assert r2[2]["action"] == "update" and r2[2]["changes"]["section"] == ["A", "B"] and again["summary"]["create"] == 0
    c.post(f"/api/owner/staff-import/{again['id']}/apply", json={}, headers=H(owner))
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.name == "Bhavna Gill")).student.section == "B"
        assert len(list(db.scalars(select(User).where(User.name == "Bhavna Gill")))) == 1


def test_the_owner_can_see_an_earlier_uploads_temporary_passwords_until_they_are_changed(dept):  # noqa: F811
    c = dept["c"]
    owner = login(c, "owner@gndec.ac.in", "OwnerPass123")
    p = upload(c, owner, "Name,URN,Branch,Year,Section\nAsha Rani,2308001,CSE,2,A\nBhavna Gill,2308002,CSE,2,A\n")
    assert c.get(f"/api/owner/staff-import/{p['id']}/logins", headers=H(owner)).status_code == 404          # not applied yet: no accounts
    made = {x["name"]: x for x in c.post(f"/api/owner/staff-import/{p['id']}/apply", json={}, headers=H(owner)).json()["created"]}
    d = c.get(f"/api/owner/staff-import/{p['id']}/logins", headers=H(owner)).json()
    seen = {x["name"]: x for x in d["items"]}
    assert d["waiting"] == 2 and seen["Asha Rani"]["temp_password"] == made["Asha Rani"]["temp_password"] and seen["Asha Rani"]["login"] == "2308001"
    tok = c.post("/api/auth/login", json={"email": "2308001", "password": made["Asha Rani"]["temp_password"]}).json()
    c.post("/api/auth/first-password", json={"current_password": made["Asha Rani"]["temp_password"], "new_password": "MyOwnPass99"}, headers=H(tok))
    seen = {x["name"]: x for x in c.get(f"/api/owner/staff-import/{p['id']}/logins", headers=H(owner)).json()["items"]}
    assert seen["Asha Rani"]["state"] == "set" and seen["Asha Rani"]["temp_password"] is None                 # her own password is never shown
    assert seen["Bhavna Gill"]["state"] == "waiting"
    assert c.get(f"/api/owner/staff-import/{p['id']}/logins", headers=H(dept["hod"])).status_code == 403       # only the owner
    from app.models import AuditLog
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "logins.view")) is not None


def test_a_roll_number_already_taken_in_the_class_skips_only_that_student(dept):  # noqa: F811
    c = dept["c"]
    owner = login(c, "owner@gndec.ac.in", "OwnerPass123")
    taken = c.get("/api/auth/me", headers=H(dept["studs"][0])).json()["student"]                       # a student already in CSE year 3 section A
    text = ("Name,URN,Roll No,Branch,Year,Section\n"
            f"Clash Kumar,2309001,{taken['roll_number']},CSE,{taken['year']},{taken['section']}\n"
            "Fine Kumar,2309002,909,CSE,3,A\n")
    p = upload(c, owner, text + "Twice Kumar,2309003,909,CSE,3,A\n")
    probs = {x["name"]: " ".join(x["problems"]) for x in p["rows"]}
    assert "already taken" in probs["Clash Kumar"] and "listed twice" in probs["Twice Kumar"] and not probs["Fine Kumar"]   # caught at the preview, before anything is made
    r = c.post(f"/api/owner/staff-import/{p['id']}/apply", json={}, headers=H(owner)).json()
    assert [x["name"] for x in r["created"]] == ["Fine Kumar"]


def test_only_the_owner_uploads_students_and_a_bad_file_is_refused(dept):  # noqa: F811
    c = dept["c"]
    r = c.post("/api/owner/staff-import", data={"kind": "students"}, files={"file": ("s.csv", CSV.encode(), "text/csv")}, headers=H(dept["hod"]))
    assert r.status_code == 403
    owner = login(c, "owner@gndec.ac.in", "OwnerPass123")
    r = c.post("/api/owner/staff-import", data={"kind": "students"}, files={"file": ("s.csv", b"just,some,words\n1,2,3\n", "text/csv")}, headers=H(owner))
    assert r.status_code == 422 and "column titles" in r.json()["detail"]
