"""The HOD's mentor list upload (Excel / CSV): rows are matched to the department's students and teachers, shown as a preview, and applied only when confirmed."""
import io

from openpyxl import Workbook

from tests.test_hod import dept  # noqa: F401  (the fixture)
from tests.test_owner import H


def xlsx(rows):
    wb = Workbook()
    for r in rows:
        wb.active.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_a_mentor_list_is_previewed_then_applied(dept):  # noqa: F811
    c, h = dept["c"], H(dept["hod"])
    s1, s2, s3, s4 = (s["user"]["id"] for s in dept["studs"])
    csv = ("Roll No,CRN,Student Name,Year,Section,Mentor\n"
           ",C1,,,,T2\n"                     # by CRN, mentor by staff ID
           "2,,,3,A,t2@x.edu\n"              # by roll + year + section, mentor by email
           ",,Student 3,,,Teacher 2\n"       # by name, mentor by name
           ",C4,,,,Nobody Here\n"            # an unknown mentor
           ",C9,,,,T2\n"                     # the ECE student: not this department
           ",C1,,,,T1\n").encode()           # the same student twice
    r = c.post("/api/hod/mentor-list/preview", files={"file": ("mentors.csv", csv, "text/csv")}, headers=h)
    assert r.status_code == 200, r.text
    p = r.json()
    rows = p["rows"]
    assert p["summary"] == {"rows": 6, "add": 3, "move": 0, "same": 0, "problems": 3}
    assert [x["student"]["id"] for x in rows[:3]] == [s1, s2, s3] and all(x["mentor"]["staff_id"] == "T2" for x in rows[:3])
    assert "not an active teacher" in rows[3]["problems"][0]
    assert rows[4]["student"] is None and "No student of your department" in rows[4]["problems"][0]
    assert "already in row" in rows[5]["problems"][0]
    assert c.get("/api/hod/students", headers=h).json()["students"][0]["mentor"] is None                       # nothing changed yet

    pairs = [{"student_id": x["student"]["id"], "mentor_id": x["mentor"]["id"]} for x in rows[:3]]
    r = c.post("/api/hod/mentor-list/apply", json={"pairs": pairs}, headers=h)
    assert r.json() == {"added": 3, "moved": 0, "unchanged": 0, "mentors": 1}
    assert len(c.get("/api/mentor/students", headers=H(dept["mentor"])).json()) == 3
    assert c.get("/api/auth/me", headers=H(dept["mentor"])).json()["is_mentor"]

    # an Excel that moves one student to the HOD; one already right; the ECE student cannot be forced in
    book = xlsx([["CRN", "Mentor"], ["C1", "T1"], ["C2", "T2"]])
    p = c.post("/api/hod/mentor-list/preview", files={"file": ("m.xlsx", book, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=h).json()
    assert [x["action"] for x in p["rows"]] == ["move", "same"] and p["rows"][0]["now"]["name"] == "Teacher 2"
    assert c.post("/api/hod/mentor-list/apply", json={"pairs": [{"student_id": s1, "mentor_id": dept["hod"]["user"]["id"]}]}, headers=h).json()["moved"] == 1
    other = dept["other"]["user"]["id"]
    assert c.post("/api/hod/mentor-list/apply", json={"pairs": [{"student_id": other, "mentor_id": dept["mentor"]["user"]["id"]}]}, headers=h).status_code == 404
    assert c.post("/api/hod/mentor-list/apply", json={"pairs": [{"student_id": s4, "mentor_id": dept["ece"]["user"]["id"]}]}, headers=h).status_code == 404


def test_the_downloaded_template_reads_back(dept):  # noqa: F811
    """The CSV from "Download a ready list" (BOM, quoted cells, its own Mentor header) uploads as it is."""
    c, h = dept["c"], H(dept["hod"])
    csv = '﻿"Roll No","CRN","URN","Student Name","Year","Section","Mentor (staff ID, email or name)"\r\n"1","C1","U1","Student 1","3","A","T2"\r\n'.encode("utf-8")
    p = c.post("/api/hod/mentor-list/preview", files={"file": ("Mentor list CSE.csv", csv, "text/csv")}, headers=h).json()
    assert p["rows"][0]["action"] == "add" and p["rows"][0]["mentor"]["staff_id"] == "T2"


def test_a_bad_mentor_list_says_what_is_wrong(dept):  # noqa: F811
    c, h = dept["c"], H(dept["hod"])
    no_mentor_col = c.post("/api/hod/mentor-list/preview", files={"file": ("m.csv", b"Roll No,Name\n1,Student 1\n", "text/csv")}, headers=h)
    assert no_mentor_col.status_code == 422 and "Mentor column" in no_mentor_col.json()["detail"]
    assert c.post("/api/hod/mentor-list/preview", files={"file": ("m.pdf", b"%PDF-1.4", "application/pdf")}, headers=h).status_code == 415
    assert c.post("/api/hod/mentor-list/preview", files={"file": ("m.csv", b"CRN,Mentor\n", "text/csv")}, headers=h).status_code == 422
    assert c.post("/api/hod/mentor-list/preview", files={"file": ("m.csv", b"CRN,Mentor\nC1,T2\n", "text/csv")}, headers=H(dept["mentor"])).status_code == 403   # HOD only
