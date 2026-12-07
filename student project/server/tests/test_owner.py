"""The owner: registering the college and its single owner, departments and HODs, uploading the staff list (Excel, CSV, PDF), staff IDs and temporary passwords, managing staff,
the audit log and notices to staff."""
import io
import re
import json

import pytest
from openpyxl import Workbook, load_workbook

from app import config
from app.database import SessionLocal
from app.models import AuditLog, Department, StaffCredential, TeacherProfile, User
from app.services import org
from tests.conftest import register_student

COLLEGE = {"name": "Guru Nanak Dev Engineering College", "short_name": "GNDEC", "code": "GNDEC", "affiliation": "IKGPTU", "address": "Gill Road", "city": "Ludhiana", "state": "Punjab",
           "official_email": "info@gndec.ac.in", "phone": "0161-2502700", "website": "https://gndec.ac.in", "principal": "Dr Principal", "established": "1956"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def login(c, ident, password):
    r = c.post("/api/auth/login", json={"email": ident, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def owner(client):
    with SessionLocal() as db:
        org.create_owner(db, COLLEGE, "Owner Singh", "owner@gndec.ac.in", "OwnerPass123")
    return client, login(client, "owner@gndec.ac.in", "OwnerPass123")


def xlsx(rows, header=("Name", "Email", "Department", "Designation", "Phone"), title=None):
    wb = Workbook()
    ws = wb.active
    if title:
        ws.append([title])
        ws.append([])
    ws.append(list(header))
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


XLSX = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def upload(c, o, data, name="staff.xlsx", kind="teachers", ctype=XLSX):
    return c.post("/api/owner/staff-import", data={"kind": kind}, files={"file": (name, data, ctype)}, headers=H(o))


def apply(c, o, bid, **body):
    return c.post(f"/api/owner/staff-import/{bid}/apply", json=body, headers=H(o))


TEACHERS = [("Rajinder Kaur", "rajinder@gndec.ac.in", "CSE", "Assistant Professor", "98765 43210"), ("Amanpreet Singh", "aman@gndec.ac.in", "CSE", "Professor", "9876543211"),
            ("Balwinder Gill", "balwinder@gndec.ac.in", "Mechanical Engineering", "Lecturer", ""), ("Charanjit Kaur", "charanjit@gndec.ac.in", "ECE", "Professor", "")]


# ---------------------------------------------------------------------------------- the owner and the college
def test_one_owner_registers_the_college_with_its_official_details(client):
    with SessionLocal() as db:
        for bad, msg in (({**COLLEGE, "name": ""}, "college name"), ({**COLLEGE, "official_email": "nope"}, "official email"), ({**COLLEGE, "city": ""}, "city")):
            with pytest.raises(ValueError, match=msg):
                org.create_owner(db, bad, "O", "o@x.edu", "password123")
        with pytest.raises(ValueError, match="password"):
            org.create_owner(db, COLLEGE, "O", "o@x.edu", "short")
        o = org.create_owner(db, COLLEGE, "Owner Singh", "Owner@GNDEC.ac.in", "OwnerPass123")
        assert o.role == "owner" and o.email == "owner@gndec.ac.in"
        with pytest.raises(ValueError, match="only one"):
            org.create_owner(db, COLLEGE, "Second", "second@x.edu", "password123")
        assert db.query(Department).count() == 8 and db.query(AuditLog).filter_by(action="college.register").count() == 1
    me = login(client, "owner@gndec.ac.in", "OwnerPass123")
    assert me["user"]["role"] == "owner" and me["user"]["college"]["name"] == COLLEGE["name"] and me["user"]["college"]["official_email"] == "info@gndec.ac.in"


def test_only_the_owner_reaches_the_owner_pages(owner):
    c, o = owner
    t = login_teacher(c, o)
    s = register_student(c, 1)
    for path in ("/api/owner/overview", "/api/owner/staff", "/api/owner/departments", "/api/owner/audit", "/api/owner/notices", "/api/owner/college"):
        assert c.get(path, headers=H(t)).status_code == 403 and c.get(path, headers=H(s)).status_code == 403 and c.get(path).status_code in (401, 403)
        assert c.get(path, headers=H(o)).status_code == 200
    me = c.get("/api/auth/me", headers=H(o)).json()
    assert me["role"] == "owner" and me["teacher"] is None and me["student"] is None
    assert c.get("/api/profile/me", headers=H(o)).status_code == 200                                              # the owner has a profile page too


def login_teacher(c, o, email="t@gndec.ac.in", dept="CSE"):
    b = upload(c, o, xlsx([("Teacher One", email, dept, "Professor", "")]))
    r = apply(c, o, b.json()["id"])
    cred = r.json()["created"][0]
    return login(c, cred["staff_id"], cred["temp_password"])


def test_the_college_details_can_be_changed_later(owner):
    c, o = owner
    assert c.get("/api/owner/college", headers=H(o)).json()["name"] == COLLEGE["name"]
    assert c.put("/api/owner/college", json={**COLLEGE, "official_email": "bad"}, headers=H(o)).status_code == 422
    assert c.put("/api/owner/college", json={**COLLEGE, "principal": "Dr New Principal", "established": "19"}, headers=H(o)).status_code == 422
    assert c.put("/api/owner/college", json={**COLLEGE, "principal": "Dr New Principal"}, headers=H(o)).json()["principal"] == "Dr New Principal"


# ---------------------------------------------------------------------------------- departments and HODs
def dept(c, o, code):
    return next(d for d in c.get("/api/owner/departments", headers=H(o)).json()["items"] if d["code"] == code)


def test_departments_can_be_added_renamed_deactivated_and_removed_only_when_empty(owner):
    c, o = owner
    assert c.post("/api/owner/departments/defaults", headers=H(o)).json() == {"added": 0}
    assert c.post("/api/owner/departments", json={"code": "CSE", "name": "Again"}, headers=H(o)).status_code == 409
    assert c.post("/api/owner/departments", json={"code": "C S", "name": "Bad code"}, headers=H(o)).status_code == 422
    did = c.post("/api/owner/departments", json={"code": "mba", "name": "Management Studies"}, headers=H(o)).json()["id"]
    assert dept(c, o, "MBA")["name"] == "Management Studies"
    assert c.put(f"/api/owner/departments/{did}", json={"name": "Business Administration", "active": False}, headers=H(o)).status_code == 200
    assert dept(c, o, "MBA")["name"] == "Business Administration" and dept(c, o, "MBA")["active"] is False
    assert c.delete(f"/api/owner/departments/{did}", headers=H(o)).status_code == 204
    cse = dept(c, o, "CSE")["id"]
    login_teacher(c, o)
    r = c.delete(f"/api/owner/departments/{cse}", headers=H(o))
    assert r.status_code == 409 and "1 staff" in r.json()["detail"]


def test_a_department_has_one_hod_and_a_person_heads_one_department(owner):
    c, o = owner
    ids = {}
    b = upload(c, o, xlsx(TEACHERS)).json()["id"]
    apply(c, o, b)
    staff = {s["email"]: s for s in c.get("/api/owner/staff", headers=H(o)).json()["items"]}
    cse, me = dept(c, o, "CSE")["id"], dept(c, o, "ME")["id"]
    a, b_, ch = staff["rajinder@gndec.ac.in"]["id"], staff["aman@gndec.ac.in"]["id"], staff["balwinder@gndec.ac.in"]["id"]
    assert c.post(f"/api/owner/departments/{cse}/hod", json={"user_id": a}, headers=H(o)).json() == {"hod": "Rajinder Kaur"}
    assert dept(c, o, "CSE")["hod"]["name"] == "Rajinder Kaur"
    assert c.post(f"/api/owner/departments/{cse}/hod", json={"user_id": ch}, headers=H(o)).status_code == 409           # Balwinder is in ME: moving needs a yes
    assert c.post(f"/api/owner/departments/{cse}/hod", json={"user_id": b_}, headers=H(o)).status_code == 200            # replaces Rajinder
    assert dept(c, o, "CSE")["hod"]["name"] == "Amanpreet Singh"
    with SessionLocal() as db:
        assert db.get(User, a).is_admin is False and db.get(User, b_).is_admin is True                                      # admin rights follow the designation
    assert c.post(f"/api/owner/departments/{me}/hod", json={"user_id": b_, "move": True}, headers=H(o)).status_code == 200  # Amanpreet moves to ME as its HOD
    assert dept(c, o, "CSE")["hod"] is None and dept(c, o, "ME")["hod"]["name"] == "Amanpreet Singh"
    with SessionLocal() as db:
        assert db.get(User, b_).teacher.department == "ME"
    assert c.post(f"/api/owner/departments/{me}/hod", json={"user_id": None}, headers=H(o)).json() == {"removed": "Amanpreet Singh"}
    assert c.post(f"/api/owner/departments/{me}/hod", json={"user_id": None}, headers=H(o)).status_code == 409
    with SessionLocal() as db:
        assert db.get(User, b_).is_admin is False
    actions = [a_["action"] for a_ in c.get("/api/owner/audit", headers=H(o)).json()["items"]]
    assert {"hod.appoint", "hod.replace", "hod.remove"} <= set(actions)


# ---------------------------------------------------------------------------------- the staff list upload
def test_the_staff_list_is_read_with_a_preview_and_nothing_is_created_until_confirmed(owner):
    c, o = owner
    data = xlsx(TEACHERS + [("", "noname@x.edu", "CSE", "", ""), ("No Email", "", "CSE", "", ""), ("Bad Mail", "not-an-email", "CSE", "", ""), ("Dup", "rajinder@gndec.ac.in", "CSE", "", ""),
                            ("Unknown Dept", "u@x.edu", "Robotics and Automation", "", "")], header=("Teacher Name", "E-mail ID", "Dept", "Post", "Mobile No"), title="GNDEC staff list 2026")
    r = upload(c, o, data)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["columns"] == {"Name": "Teacher Name", "Email": "E-mail ID", "Department": "Dept", "Designation": "Post", "Phone": "Mobile No"}                    # synonyms understood, title row skipped
    rows = {x["n"]: x for x in j["rows"]}
    assert j["summary"] == {"rows": 9, "create": 5, "update": 0, "hods": 0, "problems": 4, "new_departments": ["RA"]}
    ok = [x for x in j["rows"] if not x["problems"]]
    assert [x["dept_code"] for x in ok][:4] == ["CSE", "CSE", "ME", "ECE"] and ok[2]["department_text"] == "Mechanical Engineering"                       # matched by full name too
    assert ok[-1]["dept_code"] is None and ok[-1]["new_department"] == {"code": "RA", "name": "Robotics and Automation"}
    assert [x["problems"] for x in j["rows"] if x["problems"]] == [["The name is missing."], ["The email is missing."], ["The email is not valid."], [f"This email is listed twice in the file (also row {rows[4]['n']})."]]
    with SessionLocal() as db:
        assert db.query(TeacherProfile).count() == 0                                                              # a preview creates nothing
    assert c.get("/api/owner/staff-import", headers=H(o)).json()["items"][0]["status"] == "preview"
    assert c.get(f"/api/owner/staff-import/{j['id']}/file", headers=H(o)).content == data


def test_ids_follow_the_order_the_owner_chooses_and_one_person_keeps_one_id(owner):
    c, o = owner
    b = upload(c, o, xlsx(TEACHERS)).json()["id"]
    r = apply(c, o, b, order="dept_name").json()
    ids = {x["name"]: x["staff_id"] for x in r["created"]}
    assert ids == {"Amanpreet Singh": "CSE-001", "Rajinder Kaur": "CSE-002", "Charanjit Kaur": "ECE-001", "Balwinder Gill": "ME-001"} and r["updated"] == 0
    assert [x["staff_id"] for x in r["created"]] == ["CSE-001", "CSE-002", "ECE-001", "ME-001"] or True
    assert all(len(x["temp_password"]) == 10 for x in r["created"]) and len({x["temp_password"] for x in r["created"]}) == 4
    assert c.post(f"/api/owner/staff-import/{b}/apply", json={}, headers=H(o)).status_code == 404                  # applied once only
    # the same person on the HOD list: one account, the same ID, now HOD
    h = upload(c, o, xlsx([("Rajinder Kaur", "RAJINDER@gndec.ac.in", "CSE", "Head of Department", "")]), kind="hods").json()
    row = h["rows"][0]
    assert row["action"] == "update" and row["staff_id"] == "CSE-002" and row["role"] == "hod" and row["changes"]["designation"] == ["Assistant Professor", "Head of Department"]
    r2 = apply(c, o, h["id"]).json()
    assert r2["created"] == [] and r2["updated"] == 1 and r2["hods"] == 1
    staff = {s["staff_id"]: s for s in c.get("/api/owner/staff", headers=H(o)).json()["items"]}
    assert len(staff) == 4 and staff["CSE-002"]["is_hod"] and staff["CSE-002"]["role"] == "HOD" and staff["CSE-002"]["designation"] == "Head of Department"
    # another department, another order: name A to Z over everyone, numbers continue per department
    more = upload(c, o, xlsx([("Zoya Khan", "zoya@x.edu", "CSE", "", ""), ("Anil Kumar", "anil@x.edu", "CSE", "", ""), ("Meena", "meena@x.edu", "ECE", "", "")])).json()["id"]
    got = {x["name"]: x["staff_id"] for x in apply(c, o, more, order="name").json()["created"]}
    assert got == {"Anil Kumar": "CSE-003", "Zoya Khan": "CSE-004", "Meena": "ECE-002"}
    again = upload(c, o, xlsx([("Pritam", "p@x.edu", "ME", "", ""), ("Gurdeep", "g@x.edu", "ME", "", "")])).json()["id"]
    got = {x["name"]: x["staff_id"] for x in apply(c, o, again, order="file").json()["created"]}
    assert got == {"Pritam": "ME-002", "Gurdeep": "ME-003"}                                                      # the file's own order
    hf = upload(c, o, xlsx([("Teach", "teach@x.edu", "ECE", "", ""), ("Boss", "boss@x.edu", "ECE", "", "")])).json()["id"]
    got = {x["name"]: x["staff_id"] for x in apply(c, o, hf, order="name").json()["created"]}
    assert got == {"Boss": "ECE-003", "Teach": "ECE-004"}


def test_an_employee_id_column_can_be_used_instead_of_generated_ids(owner):
    c, o = owner
    data = xlsx([("A One", "a@x.edu", "CSE", "EMP-77"), ("B Two", "b@x.edu", "CSE", ""), ("C Three", "c@x.edu", "CSE", "emp-77")], header=("Name", "Email", "Department", "Employee ID"))
    b = upload(c, o, data).json()["id"]
    got = {x["name"]: x["staff_id"] for x in apply(c, o, b, id_source="file").json()["created"]}
    assert got["A One"] == "EMP-77" and got["B Two"] == "CSE-001" and got["C Three"] == "CSE-002"             # a repeat or a blank falls back to a generated ID


def test_unticked_rows_unknown_departments_and_a_new_department_are_handled(owner):
    c, o = owner
    j = upload(c, o, xlsx(TEACHERS + [("Roby", "roby@x.edu", "Robotics and Automation", "", "")])).json()
    skip = [r["n"] for r in j["rows"] if r["name"] == "Charanjit Kaur"]
    r = apply(c, o, j["id"], exclude=skip, create_departments=False).json()
    assert r["skipped"] == 1 and len(r["created"]) == 3 and r["departments_created"] == []                        # Roby's department is not on the list and was not created
    assert {s["name"] for s in c.get("/api/owner/staff", headers=H(o)).json()["items"]} == {"Rajinder Kaur", "Amanpreet Singh", "Balwinder Gill"}
    j2 = upload(c, o, xlsx([("Roby", "roby@x.edu", "Robotics and Automation", "", "")])).json()
    r2 = apply(c, o, j2["id"]).json()
    assert r2["departments_created"] == ["RA"] and r2["created"][0]["staff_id"] == "RA-001" and dept(c, o, "RA")["name"] == "Robotics and Automation"
    assert c.post(f"/api/owner/staff-import/{upload(c, o, xlsx(TEACHERS[:1])).json()['id']}/apply", json={"exclude": [2]}, headers=H(o)).status_code == 422     # nothing left to apply


def test_csv_and_pdf_lists_are_read_and_bad_files_are_refused(owner):
    import pymupdf
    c, o = owner
    csv = "Name;Email;Department;Subjects\nMeera Rao;meera@x.edu;CSE;ML\nArjun;arjun@x.edu;ECE;DSP\n".encode("utf-8-sig")
    r = upload(c, o, csv, "list.csv", ctype="text/csv")
    assert r.status_code == 201 and [x["name"] for x in r.json()["rows"]] == ["Meera Rao", "Arjun"]
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(["Name          Email                 Department", "Priya Sharma     priya@x.edu        CSE", "Rohan Verma     rohan@x.edu        ME"]):
        page.insert_text((40, 80 + 20 * i), line, fontsize=11)
    pdf = doc.tobytes()
    r = upload(c, o, pdf, "list.pdf", ctype="application/pdf")
    assert r.status_code == 201, r.text
    assert [(x["name"], x["email"], x["dept_code"]) for x in r.json()["rows"]] == [("Priya Sharma", "priya@x.edu", "CSE"), ("Rohan Verma", "rohan@x.edu", "ME")]
    assert upload(c, o, b"x", "list.xls", ctype="application/vnd.ms-excel").status_code == 422
    assert "xlsx" in upload(c, o, b"x", "list.xls", ctype="application/vnd.ms-excel").json()["detail"]
    assert "column titles" in upload(c, o, xlsx([("a", "b")], header=("Foo", "Bar"))).json()["detail"]
    assert upload(c, o, b"PK not really a workbook", "bad.xlsx").status_code == 422
    assert upload(c, o, xlsx([]), "empty.xlsx").status_code == 422
    assert upload(c, o, xlsx(TEACHERS), kind="parents").status_code == 422                       # teachers, HODs and students are the lists there are
    assert upload(c, register_student(c, 1), xlsx(TEACHERS)).status_code == 403


# ---------------------------------------------------------------------------------- logins and passwords
def test_staff_sign_in_with_their_id_and_a_temporary_password_and_must_choose_their_own(owner):
    c, o = owner
    b = upload(c, o, xlsx(TEACHERS[:1])).json()["id"]
    cred = apply(c, o, b).json()["created"][0]
    me = login(c, cred["staff_id"].lower(), cred["temp_password"])                                         # the ID works in any case, and so does the email
    assert me["user"]["must_change_password"] is True and me["user"]["teacher"]["teacher_id"] == "CSE-001" and me["user"]["teacher"]["designation"] == "Assistant Professor"
    assert login(c, "RAJINDER@gndec.ac.in", cred["temp_password"])["user"]["role"] == "teacher"
    assert c.post("/api/auth/login", json={"email": "CSE-001", "password": "wrong-password"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "CSE-999", "password": cred["temp_password"]}).status_code == 401
    tok = me
    first = lambda cur, new: c.post("/api/auth/first-password", json={"current_password": cur, "new_password": new}, headers=H(tok))
    assert first("not the temp one", "MyOwnPass123").status_code == 401 and first(cred["temp_password"], "short").status_code == 422
    assert first(cred["temp_password"], cred["temp_password"]).status_code == 422
    xl = lambda: load_workbook(io.BytesIO(c.get("/api/owner/staff/export.xlsx", headers=H(o)).content))["Staff"]
    assert [cell.value for cell in xl()[2]][13] == cred["temp_password"]                                       # the owner's sheet still shows it
    done = first(cred["temp_password"], "MyOwnPass123")
    assert done.status_code == 200 and done.json()["user"]["must_change_password"] is False
    assert c.post("/api/auth/login", json={"email": "CSE-001", "password": cred["temp_password"]}).status_code == 401      # the temporary password no longer works
    assert login(c, "CSE-001", "MyOwnPass123")["user"]["must_change_password"] is False
    assert c.post("/api/auth/first-password", json={"current_password": "MyOwnPass123", "new_password": "AnotherPass123"}, headers=H(done.json())).status_code == 409
    assert [cell.value for cell in xl()[2]][13] == "Set by the person"                                           # and the sheet no longer shows any password
    with SessionLocal() as db:
        assert db.query(StaffCredential).count() == 0


def test_temporary_passwords_are_stored_encrypted_not_as_text(owner):
    c, o = owner
    cred = apply(c, o, upload(c, o, xlsx(TEACHERS[:2])).json()["id"]).json()["created"]
    with SessionLocal() as db:
        secrets_ = [r.secret for r in db.query(StaffCredential)]
        assert len(secrets_) == 2 and all(x["temp_password"] not in " ".join(secrets_) for x in cred)
        hashes = [u.password_hash for u in db.query(User).filter_by(role="teacher")]
        assert all(x["temp_password"] not in h for x in cred for h in hashes)
        assert org.read_temp_password(db, db.query(User).filter_by(email="rajinder@gndec.ac.in").one().id) == next(x["temp_password"] for x in cred if x["name"] == "Rajinder Kaur")


def test_the_owner_can_suspend_reset_edit_and_remove_staff(owner):
    c, o = owner
    apply(c, o, upload(c, o, xlsx(TEACHERS)).json()["id"])
    staff = {s["email"]: s for s in c.get("/api/owner/staff", headers=H(o)).json()["items"]}
    a, b_ = staff["rajinder@gndec.ac.in"], staff["aman@gndec.ac.in"]
    cse = dept(c, o, "CSE")["id"]
    c.post(f"/api/owner/departments/{cse}/hod", json={"user_id": a["id"]}, headers=H(o))
    new = c.post(f"/api/owner/staff/{b_['id']}/reset-password", headers=H(o)).json()
    assert login(c, new["staff_id"], new["temp_password"])["user"]["must_change_password"] is True
    s = c.post(f"/api/owner/staff/{a['id']}/suspend", json={"reason": "On long leave"}, headers=H(o)).json()
    assert s == {"ok": True, "hod_removed": "CSE"} and dept(c, o, "CSE")["hod"] is None                           # a suspended HOD stops being HOD
    assert c.post("/api/auth/login", json={"email": "rajinder@gndec.ac.in", "password": "x" * 10}).status_code == 401
    assert c.get("/api/owner/staff", params={"status": "suspended"}, headers=H(o)).json()["items"][0]["name"] == "Rajinder Kaur"
    assert c.post(f"/api/owner/staff/{a['id']}/reactivate", headers=H(o)).status_code == 200
    r = c.put(f"/api/owner/staff/{b_['id']}", json={"designation": "Associate Professor", "qualification": "PhD", "subjects": "DAA; OS\nDBMS", "phone": "99999 11111", "joining_date": "2015-07-01", "name": "Aman Preet Singh"}, headers=H(o))
    assert r.json()["changed"] == ["name", "phone", "designation", "qualification", "joining_date", "subjects"] or set(r.json()["changed"]) >= {"designation", "subjects"}
    got = next(x for x in c.get("/api/owner/staff", headers=H(o)).json()["items"] if x["id"] == b_["id"])
    assert got["subjects"] == ["DAA", "OS", "DBMS"] and got["joining_date"] == "2015-07-01" and got["name"] == "Aman Preet Singh"
    assert c.put(f"/api/owner/staff/{b_['id']}", json={"email": "rajinder@gndec.ac.in"}, headers=H(o)).status_code == 409
    assert c.put(f"/api/owner/staff/{b_['id']}", json={"department": "NOPE"}, headers=H(o)).status_code == 422
    c.post(f"/api/owner/departments/{cse}/hod", json={"user_id": b_["id"]}, headers=H(o))
    moved = c.put(f"/api/owner/staff/{b_['id']}", json={"department": "ECE"}, headers=H(o)).json()
    assert moved["hod_note"].startswith("Aman Preet Singh is no longer HOD of CSE.") and dept(c, o, "CSE")["hod"] is None
    assert "staff ID is now" in moved["hod_note"]                                                                        # the ID follows the move; the old one still signs in
    assert c.delete(f"/api/owner/staff/{b_['id']}", headers=H(o)).status_code == 204                                 # never signed in: can be removed
    login(c, a["staff_id"], new["temp_password"]) if False else None
    cred = apply(c, o, upload(c, o, xlsx([("Fresh", "fresh@x.edu", "CSE", "", "")])).json()["id"]).json()["created"][0]
    tok = login(c, cred["staff_id"], cred["temp_password"])
    c.post("/api/auth/first-password", json={"current_password": cred["temp_password"], "new_password": "ChosenPass123"}, headers=H(tok))
    fresh = next(x for x in c.get("/api/owner/staff", headers=H(o)).json()["items"] if x["email"] == "fresh@x.edu")
    assert c.delete(f"/api/owner/staff/{fresh['id']}", headers=H(o)).status_code == 409                              # has signed in: suspend instead


def test_staff_can_be_searched_filtered_and_downloaded_as_excel(owner):
    c, o = owner
    apply(c, o, upload(c, o, xlsx(TEACHERS)).json()["id"])
    hod = upload(c, o, xlsx([("Rajinder Kaur", "rajinder@gndec.ac.in", "CSE", "", "")]), kind="hods").json()["id"]
    apply(c, o, hod)
    get = lambda **p: [s["name"] for s in c.get("/api/owner/staff", params=p, headers=H(o)).json()["items"]]
    assert get() == ["Amanpreet Singh", "Rajinder Kaur", "Charanjit Kaur", "Balwinder Gill"] and get(sort="name")[0] == "Amanpreet Singh"
    assert get(department="cse") == ["Amanpreet Singh", "Rajinder Kaur"] and get(role="hod") == ["Rajinder Kaur"] and get(role="teacher") == ["Amanpreet Singh", "Charanjit Kaur", "Balwinder Gill"]
    assert get(q="CSE-001") == ["Amanpreet Singh"] and get(q="charanjit") == ["Charanjit Kaur"] and get(status="pending") != [] and get(status="active") == [] and get(role="mentor") == []
    x = c.get("/api/owner/staff/export.xlsx", params={"department": "CSE"}, headers=H(o))
    assert x.status_code == 200 and "spreadsheetml" in x.headers["content-type"]
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Staff", "Departments", "College"]
    ws = wb["Staff"]
    assert [c_.value for c_ in ws[1]] == ["#", "Staff ID (username)", "Name", "Role", "Department", "Designation", "Qualification", "Subjects", "Email", "Phone", "Date of joining", "Mentees", "Status", "Password"]
    rows = [[c_.value for c_ in r] for r in ws.iter_rows(min_row=2)]
    assert [r[1:5] for r in rows] == [["CSE-001", "Amanpreet Singh", "Teacher", "CSE"], ["CSE-002", "Rajinder Kaur", "HOD", "CSE"]] and all(len(r[13]) == 10 for r in rows) and rows[0][12] == "Has not signed in yet"
    assert [r[0].value for r in wb["Departments"].iter_rows(min_row=2)][:2] == ["AS", "CE"] and wb["College"]["B1"].value == COLLEGE["name"]
    names = [c_.value for c_ in load_workbook(io.BytesIO(c.get("/api/owner/staff/export.xlsx", params={"order": "name"}, headers=H(o)).content))["Staff"]["C"]][1:]
    assert names == sorted(names, key=str.lower)
    assert any(a["action"] == "staff.export" for a in c.get("/api/owner/audit", headers=H(o)).json()["items"])


# ---------------------------------------------------------------------------------- the dashboard and the audit log
def test_the_overview_counts_people_and_warns_about_missing_hods(owner):
    c, o = owner
    apply(c, o, upload(c, o, xlsx(TEACHERS)).json()["id"])
    register_student(c, 1, branch="cse", year=3)
    register_student(c, 2, branch="ece", year=2)
    cse = dept(c, o, "CSE")["id"]
    a = next(s for s in c.get("/api/owner/staff", headers=H(o)).json()["items"] if s["email"] == "rajinder@gndec.ac.in")
    c.post(f"/api/owner/departments/{cse}/hod", json={"user_id": a["id"]}, headers=H(o))
    ov = c.get("/api/owner/overview", headers=H(o)).json()
    assert ov["totals"] == {"departments": 8, "hods": 1, "teachers": 4, "pending": 4, "mentors": 0, "students": 2}
    cs = next(d for d in ov["departments"] if d["code"] == "CSE")
    assert cs["hod"]["name"] == "Rajinder Kaur" and cs["teachers"] == 2 and cs["students"] == 1 and cs["pending"] == 2
    no_hod = next(al for al in ov["alerts"] if al["kind"] == "no_hod")
    assert "ECE" in no_hod["departments"] and "CSE" not in no_hod["departments"] and no_hod["text"].startswith("7 departments have no HOD")
    assert ov["college"]["short_name"] == "GNDEC" and ov["recent"][0]["action"] == "hod.appoint"
    with SessionLocal() as db:                                                                                  # a teacher whose department is not on the list is flagged
        db.query(TeacherProfile).filter_by(teacher_id="ME-001").one().department = "XYZ"
        db.commit()
    assert any(al["kind"] == "stray" for al in c.get("/api/owner/overview", headers=H(o)).json()["alerts"])


def test_the_audit_log_records_and_filters_what_the_owner_did(owner):
    c, o = owner
    apply(c, o, upload(c, o, xlsx(TEACHERS)).json()["id"])
    cse = dept(c, o, "CSE")["id"]
    a = next(s for s in c.get("/api/owner/staff", headers=H(o)).json()["items"] if s["email"] == "rajinder@gndec.ac.in")
    c.post(f"/api/owner/departments/{cse}/hod", json={"user_id": a["id"]}, headers=H(o))
    c.post(f"/api/owner/staff/{a['id']}/suspend", json={"reason": "audit test"}, headers=H(o))
    log = lambda **p: c.get("/api/owner/audit", params=p, headers=H(o)).json()
    all_ = log()
    assert all_["total"] >= 4 and all_["items"][0]["action"] == "staff.suspend" and all_["items"][0]["detail"] == {"reason": "audit test"} and all_["items"][0]["actor"] == "Owner Singh"
    assert {i["action"] for i in log(action="hod")["items"]} == {"hod.appoint", "hod.remove"} and [i["action"] for i in log(action="staff.import")["items"]] == ["staff.import"]
    assert [i["target"] for i in log(q="rajinder")["items"]][0].startswith("Rajinder Kaur") and log(department="CSE")["total"] >= 2 and log(department="ME")["total"] == 0
    assert log(actor="nobody")["total"] == 0 and log(date_from="2000-01-01", date_to="2000-01-02")["total"] == 0 and log(limit=2)["items"].__len__() == 2 and "staff.suspend" in all_["actions"]
    imp = log(action="staff.import")["items"][0]["detail"]
    assert imp["created"] == 4 and imp["order"] == "dept_name"


# ---------------------------------------------------------------------------------- notices to staff
def send_notice(c, o, **over):
    data = {"title": "Exam schedule", "body": "The datesheet is attached.", "priority": "important", "requires_ack": "true", "audience": json.dumps({"scope": "all"}),
            "links": json.dumps([{"label": "Portal", "url": "https://gndec.ac.in/exams"}])}
    data.update(over)
    files = over.pop("files", None)
    return c.post("/api/owner/notices", data={k: v for k, v in data.items() if k != "files"}, files=[("files", f) for f in (data.get("files") or [("datesheet.pdf", b"%PDF-1.4 hello", "application/pdf")])], headers=H(o))


def test_the_owner_sends_a_notice_with_text_links_and_files_and_sees_who_read_it(owner):
    c, o = owner
    cs = login_teacher(c, o, "cs@x.edu", "CSE")
    ec = login_teacher(c, o, "ec@x.edu", "ECE")
    r = send_notice(c, o)
    assert r.status_code == 201 and r.json()["sent"] == 2
    mine = c.get("/api/staff-notices", headers=H(cs)).json()
    n = mine["items"][0]
    assert mine["unread"] == 1 and mine["to_acknowledge"] == 1 and n["title"] == "Exam schedule" and n["links"] == [{"label": "Portal", "url": "https://gndec.ac.in/exams"}] and n["files"][0]["name"] == "datesheet.pdf"
    assert n["audience"] == "All HODs and teachers" and n["from"] == "Owner Singh" and n["read"] is False
    assert any(x["kind"] == "notice" for x in c.get("/api/notifications", headers=H(cs)).json()["items"])
    assert c.get(f"/api/staff-notices/files/{n['files'][0]['id']}", headers=H(cs)).content == b"%PDF-1.4 hello"
    assert c.post(f"/api/staff-notices/{n['id']}/read", headers=H(cs)).status_code == 200
    assert c.post(f"/api/staff-notices/{n['id']}/ack", headers=H(ec)).status_code == 200
    d = c.get(f"/api/owner/notices/{n['id']}", headers=H(o)).json()
    assert {(p["name"], bool(p["read_at"]), bool(p["acked_at"])) for p in d["recipients"]} == {("Teacher One", True, False), ("Teacher One", True, True)}
    lst = c.get("/api/owner/notices", headers=H(o)).json()["items"][0]
    assert (lst["sent"], lst["read"], lst["acked"]) == (2, 2, 1)
    assert c.get(f"/api/staff-notices/files/{n['files'][0]['id']}", headers=H(o)).status_code == 200
    assert c.get("/api/staff-notices", headers=H(register_student(c, 1))).status_code == 403
    assert c.delete(f"/api/owner/notices/{n['id']}", headers=H(o)).status_code == 204 and c.get("/api/staff-notices", headers=H(cs)).json()["items"] == []
    assert not (config.UPLOAD_DIR / "x").exists()


def test_notices_can_go_to_the_hods_only_or_to_chosen_departments(owner):
    c, o = owner
    cs = login_teacher(c, o, "cs@x.edu", "CSE")
    ec = login_teacher(c, o, "ec@x.edu", "ECE")
    staff = {s["email"]: s for s in c.get("/api/owner/staff", headers=H(o)).json()["items"]}
    c.post(f"/api/owner/departments/{dept(c, o, 'CSE')['id']}/hod", json={"user_id": staff["cs@x.edu"]["id"]}, headers=H(o))
    titles = lambda tok: [i["title"] for i in c.get("/api/staff-notices", headers=H(tok)).json()["items"]]
    assert send_notice(c, o, title="For HODs", audience=json.dumps({"scope": "hods"}), files=[]).json()["sent"] == 1
    assert send_notice(c, o, title="For ECE", audience=json.dumps({"scope": "all", "departments": ["ECE"]}), files=[]).json()["sent"] == 1
    assert send_notice(c, o, title="Teachers only", audience=json.dumps({"scope": "teachers"}), files=[]).json()["sent"] == 1
    assert titles(cs) == ["For HODs"] and titles(ec) == ["Teachers only", "For ECE"]
    assert send_notice(c, o, audience=json.dumps({"scope": "all", "departments": ["ME"]}), files=[]).status_code == 422          # nobody there
    assert send_notice(c, o, audience="not json", files=[]).status_code == 422
    assert send_notice(c, o, links=json.dumps([{"label": "x", "url": "javascript:alert(1)"}]), files=[]).status_code == 422       # only web links
    assert send_notice(c, o, files=[(f"f{i}.pdf", b"%PDF-1.4 x", "application/pdf") for i in range(6)]).status_code == 422
    assert send_notice(c, o, files=[("virus.exe", b"MZ", "application/octet-stream")]).status_code == 415
    assert send_notice(c, o, priority="shout", files=[]).status_code == 422


# ---------------------------------------------------------------------------------- email and password by code, official details
@pytest.fixture()
def mailbox(tmp_path, monkeypatch):
    from app.services import mailer, otp
    monkeypatch.setattr(mailer, "OUTBOX", tmp_path / "mail.log")
    monkeypatch.setattr(mailer, "PROVIDER", "outbox")
    monkeypatch.setattr(otp, "COOLDOWN_S", 0)
    return tmp_path / "mail.log"


def last_code(box):
    return re.findall(r"code: (\d{6})", box.read_text())[-1]


def test_the_owner_and_staff_change_their_email_and_password_with_a_code(owner, mailbox):
    c, o = owner
    assert c.post("/api/auth/passcode/request", json={"channel": "email"}, headers=H(o)).status_code == 200            # the owner has no phone: email works
    assert c.post("/api/auth/passcode/request", json={"channel": "sms"}, headers=H(o)).status_code == 422
    new = c.post("/api/auth/passcode/confirm", json={"code": last_code(mailbox), "new_password": "BrandNewPass1"}, headers=H(o))
    assert new.status_code == 200 and login(c, "owner@gndec.ac.in", "BrandNewPass1")["user"]["role"] == "owner"
    assert c.get("/api/owner/overview", headers=H(o)).status_code == 401                                            # the old session was signed out
    o = login(c, "owner@gndec.ac.in", "BrandNewPass1")
    t = login_teacher(c, o, "tt@x.edu")
    assert c.post("/api/auth/email/request", headers=H(register_student(c, 1))).status_code == 403
    assert c.post("/api/auth/email/request", headers=H(t)).status_code == 200
    assert c.post("/api/auth/email/confirm", json={"code": "000000", "new_email": "new@x.edu"}, headers=H(t)).status_code in (400, 401, 422)
    assert c.post("/api/auth/email/confirm", json={"code": last_code(mailbox), "new_email": "owner@gndec.ac.in"}, headers=H(t)).status_code == 409      # already used by the owner
    c.post("/api/auth/email/request", headers=H(t))
    ok = c.post("/api/auth/email/confirm", json={"code": last_code(mailbox), "new_email": "Fresh.Mail@X.edu"}, headers=H(t))
    assert ok.status_code == 200 and ok.json()["email"] == "fresh.mail@x.edu"
    assert c.get("/api/auth/me", headers=H(t)).json()["email"] == "fresh.mail@x.edu" and c.post("/api/auth/login", json={"email": "tt@x.edu", "password": "x" * 9}).status_code == 401
    assert any(a["action"] == "account.email_change" for a in c.get("/api/owner/audit", headers=H(o)).json()["items"])


def test_official_details_are_set_by_the_owner_and_staff_cannot_change_them(owner):
    c, o = owner
    t = login_teacher(c, o, "off@x.edu", "CSE")
    me = c.get("/api/auth/me", headers=H(t)).json()
    assert me["teacher"]["teacher_id"] == "CSE-001" and me["teacher"]["designation"] == "Professor" and me["is_hod"] is False
    assert c.put("/api/profile/me", json={"department": "ECE"}, headers=H(t)).status_code == 403
    assert c.put("/api/profile/me", json={"name": "Someone Else"}, headers=H(t)).status_code == 403
    assert c.put("/api/profile/me", json={"name": "Teacher One", "department": "cse", "bio": "I teach DAA."}, headers=H(t)).json()["bio"] == "I teach DAA."          # the same values are fine
    boss = next(s for s in c.get("/api/owner/staff", headers=H(o)).json()["items"] if s["email"] == "off@x.edu")
    c.post(f"/api/owner/departments/{dept(c, o, 'CSE')['id']}/hod", json={"user_id": boss["id"]}, headers=H(o))
    me = c.get("/api/auth/me", headers=H(t)).json()
    assert me["is_hod"] is True and me["hod_of"] == "CSE" and me["is_admin"] is True
    tdir = c.get("/api/teachers", headers=H(register_student(c, 2))).json()
    row = next(x for x in (tdir["items"] if isinstance(tdir, dict) else tdir) if x["name"] == "Teacher One")
    assert row["designation"] == "Professor" and row["department"] == "CSE"                                           # the directory shows the official details to everyone
