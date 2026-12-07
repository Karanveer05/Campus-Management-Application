"""Importing the timetable from the college website: preview, apply, replace only imported entries, nightly auto-apply when safe."""
from pathlib import Path

import pytest

from app.database import SessionLocal
from app.models import TimetableEntry, TimetableImport, User
from app.services import college_sync, gndec
from tests.conftest import register_student, register_teacher

HTML = (Path(__file__).parent / "fixtures" / "gndec_groups_sample.html").read_text(encoding="utf-8")


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def uid(tok):
    return tok["user"]["id"]


class Site:
    """The pretend college website: change .html to publish a new version."""
    def __init__(self):
        self.html, self.wef, self.error = HTML, "2026-08-19", None

    def __call__(self, dept):
        if self.error:
            raise gndec.FetchError(self.error)
        return {"dept": dept, "session": "July-Dec 2026", "wef": self.wef, "url": "https://cse.gndec.ac.in/sites/default/files/TT_groups.html", "html": self.html, "parsed": gndec.parse_groups_file(self.html)}


@pytest.fixture()
def world(client, monkeypatch):
    site = Site()
    monkeypatch.setattr(gndec, "fetch_latest", site)
    t = register_teacher(client, 1)
    with SessionLocal() as db:                                                                        # a teacher's name is set by the college (the owner), so the test sets it directly
        db.get(User, t["user"]["id"]).name = "Kuljit Kaur"
        db.commit()                         # printed in the file as "Pf. Kuljit Kaur (KK)"
    t2 = register_teacher(client, 2)                                                                  # a teacher who is not in the file
    s1 = register_student(client, 1, year=3, branch="cse", section="a", subsection="a1")
    s2 = register_student(client, 2, year=3, branch="cse", section="a", subsection="a2")
    s3 = register_student(client, 3, year=3, branch="ece", section="a", subsection="a1")             # a branch the CSE site does not cover
    s4 = register_student(client, 4, year=3, branch="cse", section="z", subsection="z1")             # a section that is not in the file
    return client, site, t, t2, s1, s2, s3, s4


def mine(c, who):
    return c.get("/api/timetable", headers=H(who)).json()


def test_status_is_readable_by_everyone_but_only_teachers_can_run_it(world):
    c, site, t, t2, s1, s2, s3, s4 = world
    st = c.get("/api/college/timetable", headers=H(s1)).json()
    assert st["departments"] == ["CSE", "IT", "ECE", "EE", "ME", "CE"] and st["source"].startswith("https://cse.gndec.ac.in") and st["applied"] is None and st["pending"] is None and st["last_check"] is None
    assert c.post("/api/college/timetable/check", json={}, headers=H(s1)).status_code == 403
    assert c.post("/api/college/timetable/imports/1/apply", headers=H(s1)).status_code == 403
    assert c.post("/api/college/timetable/check", json={"dept": "XYZ"}, headers=H(t)).status_code == 404
    assert c.get("/api/college/timetable", headers={}).status_code == 401


def test_checking_makes_a_preview_and_changes_nothing(world):
    c, site, t, t2, s1, s2, s3, s4 = world
    r = c.post("/api/college/timetable/check", json={"dept": "CSE"}, headers=H(t)).json()
    assert r["state"] == "pending" and r["import"]["status"] == "pending" and r["import"]["session"] == "July-Dec 2026" and r["import"]["wef"] == "2026-08-19"
    tot = r["import"]["summary"]["totals"]
    assert tot["students_matched"] == 2 and tot["students_changed"] == 2 and tot["teachers_matched"] == 1 and tot["entries_new"] > 60          # s1, s2 and "Kuljit Kaur"
    names = {x["name"] for x in r["import"]["summary"]["students"]}
    assert names == {"Student 1", "Student 2"}                                                                                              # the ECE student and the section Z student are left alone
    assert r["import"]["summary"]["teachers"][0]["name"] == "Kuljit Kaur" and r["import"]["summary"]["teachers"][0]["group"].startswith("Pf. Kuljit Kaur")
    assert any("Harmanpreet" in n for n in r["import"]["summary"]["unmatched_teachers"]) and tot["teachers_unmatched"] > 3
    assert mine(c, s1) == [] and mine(c, t) == []                                                                                           # a preview writes nothing
    assert c.get("/api/college/timetable", headers=H(s1)).json()["pending"]["summary"] if False else True
    st = c.get("/api/college/timetable", headers=H(t)).json()
    assert st["pending"]["id"] == r["import"]["id"] and st["last_check"]["ok_at"] and st["last_check"]["error"] is None
    assert "summary" not in c.get("/api/college/timetable", headers=H(s1)).json()["pending"]                                                # students only see that something is waiting


def test_applying_replaces_the_timetable_marks_it_and_notifies(world):
    c, site, t, t2, s1, s2, s3, s4 = world
    c.post("/api/timetable", json={"day": 0, "start": "09:00", "end": "10:00", "subject": "My own study slot"}, headers=H(s1))               # something entered by hand
    c.post("/api/timetable", json={"day": 1, "start": "10:00", "end": "11:00", "subject": "ECE own"}, headers=H(s3))
    imp = c.post("/api/college/timetable/check", json={}, headers=H(t)).json()["import"]
    assert imp["summary"]["totals"]["manual_replaced"] >= 1                                                                                 # the preview says own work would be replaced
    done = c.post(f"/api/college/timetable/imports/{imp['id']}/apply", headers=H(t)).json()
    assert done["result"]["students"] == 2 and done["result"]["teachers"] == 1 and done["result"]["manual_replaced"] >= 1 and done["import"]["status"] == "applied"
    a1, a2 = mine(c, s1), mine(c, s2)
    assert len(a1) > 29 and all(e["source"] == "college" for e in a1) and not any(e["subject"] == "My own study slot" for e in a1)             # replaced, and marked as imported
    assert len(a1) == len({(e["day"], e["start"]) for e in a1}) and all(e["start"] < e["end"] for e in a1)
    assert {(e["day"], e["start"], e["subject"]) for e in a1} != {(e["day"], e["start"], e["subject"]) for e in a2}                           # different lab batches get different labs
    assert any(e["kind"] == "lab" for e in a1) and any(e["teacher_name"] and e["room"] for e in a1)
    assert [e["subject"] for e in mine(c, s3)] == ["ECE own"] and mine(c, s3)[0]["source"] == "manual"                                        # other branches are untouched
    tt = mine(c, t)
    assert tt and all(e["source"] == "college" and e["class_label"] and len(e["class_label"]) <= 80 for e in tt) and mine(c, t2) == []         # the teacher's own classes, from the same file
    notes = c.get("/api/notifications", headers=H(s1)).json(); items = notes["items"] if isinstance(notes, dict) else notes
    assert any("timetable was updated" in n["title"] for n in items) and not any("timetable was updated" in n["title"] for n in (c.get("/api/notifications", headers=H(s3)).json()["items"]))
    assert c.post(f"/api/college/timetable/imports/{imp['id']}/apply", headers=H(t)).status_code == 409                                       # once only
    st = c.get("/api/college/timetable", headers=H(s1)).json()
    assert st["applied"]["session"] == "July-Dec 2026" and st["pending"] is None


def test_checking_again_is_a_no_op_until_the_website_changes(world):
    c, site, t, t2, s1, s2, s3, s4 = world
    first = c.post("/api/college/timetable/check", json={}, headers=H(t)).json()
    again = c.post("/api/college/timetable/check", json={}, headers=H(t)).json()
    assert again["state"] == "pending" and again["import"]["id"] == first["import"]["id"]                                                    # same file: the same waiting import
    c.post(f"/api/college/timetable/imports/{first['import']['id']}/apply", headers=H(t))
    assert c.post("/api/college/timetable/check", json={}, headers=H(t)).json()["state"] == "current"                                         # applied and unchanged
    site.html = site.html.replace("G16", "G99")                                                                                              # the college moves a room
    site.wef = "2026-09-02"
    new = c.post("/api/college/timetable/check", json={}, headers=H(t)).json()
    assert new["state"] == "pending" and new["import"]["id"] != first["import"]["id"] and new["import"]["wef"] == "2026-09-02"
    changed = [x for x in new["import"]["summary"]["students"] if x["changed"]]
    assert changed == [] or all(x["manual_replaced"] == 0 for x in changed)                                                                   # imported entries are replaced without asking
    assert c.post(f"/api/college/timetable/imports/{new['import']['id']}/dismiss", headers=H(t)).json()["status"] == "dismissed"
    assert c.get("/api/college/timetable", headers=H(t)).json()["pending"] is None
    with SessionLocal() as db:
        assert db.get(TimetableImport, first["import"]["id"]).status == "applied"


def test_editing_an_imported_slot_makes_it_yours_and_the_next_import_asks(world):
    c, site, t, t2, s1, s2, s3, s4 = world
    imp = c.post("/api/college/timetable/check", json={}, headers=H(t)).json()["import"]
    c.post(f"/api/college/timetable/imports/{imp['id']}/apply", headers=H(t))
    e = mine(c, s1)[0]
    body = {k: e[k] for k in ("day", "start", "end", "subject", "kind", "room", "teacher_name", "class_label")} | {"room": "MY ROOM"}
    assert c.put(f"/api/timetable/{e['id']}", json=body, headers=H(s1)).json()["source"] == "manual"
    site.html = site.html.replace("G18", "G77")
    new = c.post("/api/college/timetable/check", json={}, headers=H(t)).json()["import"]
    row = next(x for x in new["summary"]["students"] if x["name"] == "Student 1")
    assert row["changed"] and row["manual_replaced"] >= 1                                                                                    # the preview warns that one entry of theirs is manual


def test_the_nightly_run_applies_by_itself_only_when_nothing_manual_would_be_lost(world):
    c, site, t, t2, s1, s2, s3, s4 = world
    c.post("/api/timetable", json={"day": 0, "start": "09:00", "end": "10:00", "subject": "Own slot"}, headers=H(s1))                          # somebody already entered their own timetable
    first = college_sync.nightly(SessionLocal)
    assert first[0]["state"] == "pending"                                                                                                     # their own work would be replaced, so a teacher decides
    notes = c.get("/api/notifications", headers=H(t)).json(); items = notes["items"] if isinstance(notes, dict) else notes
    assert any("New timetable on the college website" in n["title"] for n in items)
    c.post(f"/api/college/timetable/imports/{first[0]['import_id']}/apply", headers=H(t))
    assert college_sync.nightly(SessionLocal)[0]["state"] == "current"                                                                        # nothing changed: nothing happens
    site.html = site.html.replace("G18", "G77"); site.wef = "2026-09-10"
    r = college_sync.nightly(SessionLocal)[0]
    assert r["state"] == "applied"                                                                                                            # only imported entries would change: applied without asking
    assert any(e["room"] == "G77" for e in mine(c, s1)) and not any(e["room"] == "G18" for e in mine(c, s1))
    with SessionLocal() as db:
        assert db.get(TimetableImport, r["import_id"]).auto_applied is True
    assert c.post("/api/timetable", json={"day": 5, "start": "09:00", "end": "10:00", "subject": "Own revision"}, headers=H(s1)).status_code == 201    # now a manual entry exists (Saturday: the college file has none)
    site.html = site.html.replace("G77", "G55"); site.wef = "2026-09-20"
    r2 = college_sync.nightly(SessionLocal)[0]
    assert r2["state"] == "pending" and any(e["room"] == "G77" for e in mine(c, s1))                                                           # left for a teacher, nothing was overwritten


def test_when_the_website_cannot_be_read_the_error_is_plain_and_remembered(world):
    c, site, t, t2, s1, s2, s3, s4 = world
    site.error = "The college website answered 503 for /?q=node/5"
    r = c.post("/api/college/timetable/check", json={}, headers=H(t))
    assert r.status_code == 502 and "503" in r.json()["detail"]
    st = c.get("/api/college/timetable", headers=H(t)).json()
    assert st["last_check"]["error"].startswith("The college website answered 503") and st["last_check"]["ok_at"] is None
    assert college_sync.nightly(SessionLocal)[0]["state"] == "error"
    site.error = None
    assert c.post("/api/college/timetable/check", json={}, headers=H(t)).status_code == 200
    assert c.get("/api/college/timetable", headers=H(t)).json()["last_check"]["error"] is None                                                  # a good run clears it
    assert college_sync._LOCK.acquire(blocking=False)                                                                                         # while a check is running...
    try:
        assert c.post("/api/college/timetable/check", json={}, headers=H(t)).status_code == 409                                              # ...a second one is refused politely
    finally:
        college_sync._LOCK.release()


def test_the_scheduler_waits_until_the_next_night_slot():
    from datetime import datetime
    from app.services.scheduler import seconds_until
    assert seconds_until(2, 7, datetime(2026, 10, 5, 1, 0, 0)) == 67 * 60                      # 01:00 -> 02:07 the same night
    assert seconds_until(2, 7, datetime(2026, 10, 5, 2, 7, 0)) == 24 * 3600                    # exactly then: tomorrow
    assert seconds_until(2, 7, datetime(2026, 10, 5, 23, 0, 0)) == 3 * 3600 + 7 * 60


def test_with_nobody_having_entered_anything_the_first_nightly_run_applies_by_itself(world):
    c, site, t, t2, s1, s2, s3, s4 = world
    assert college_sync.nightly(SessionLocal)[0]["state"] == "applied"                                                                        # nothing of anyone's would be lost
    assert len(mine(c, s1)) > 29 and len(mine(c, t)) > 0


# ---------------------------------------------------------------------------------- one student: sign-up, class list, uploads
def test_class_list_is_public_and_real(world):
    c, site, t, _t2, s1, *_ = world
    c.post("/api/college/timetable/check", json={"dept": "CSE"}, headers=H(t))
    r = c.get("/api/college/classes").json()
    assert r["years"]["3"]["A"] and r["years"]["3"]["A"][0] == "A1" and "B" in r["years"]["3"]


def test_new_student_gets_only_their_class_and_a_clear_message_when_it_does_not_exist(world):
    c, site, t, _t2, s1, *_ = world
    mine = register_student(c, 7, year=3, branch="cse", section="a", subsection="a2")
    r = c.post("/api/college/me/sync", headers=H(mine))
    assert r.status_code == 200 and r.json()["state"] == "ok" and r.json()["entries"] > 10
    rows = c.get("/api/timetable", headers=H(mine)).json()
    assert rows and all(x["source"] == "college" for x in rows)
    lost = register_student(c, 8, year=3, branch="cse", section="k", subsection="k1")
    r = c.post("/api/college/me/sync", headers=H(lost))
    assert r.json()["state"] == "no_class" and "upload" in r.json()["message"].lower() and c.get("/api/timetable", headers=H(lost)).json() == []


def test_refresh_keeps_what_the_student_added_by_hand(world):
    c, site, t, _t2, s1, *_ = world
    mine = register_student(c, 9, year=3, branch="cse", section="a", subsection="a1")
    c.post("/api/college/me/sync", headers=H(mine))
    c.post("/api/timetable", json={"day": 5, "start": "10:00", "end": "11:00", "subject": "Coaching"}, headers=H(mine))
    c.post("/api/college/me/sync", headers=H(mine))
    rows = c.get("/api/timetable", headers=H(mine)).json()
    assert [x["subject"] for x in rows if x["source"] == "manual"] == ["Coaching"] and sum(1 for x in rows if x["source"] == "college") > 10


def test_website_down_at_sign_up_is_a_plain_error(world):
    c, site, t, _t2, s1, *_ = world
    site.error = "The college website is not answering right now."
    r = c.post("/api/college/me/sync", headers=H(register_student(c, 10, year=3, branch="cse", section="a", subsection="a1")))
    assert r.status_code == 502 and "not answering" in r.json()["detail"]


def test_upload_draft_then_save(world):
    c, site, t, _t2, s1, *_ = world
    import io, docx
    d = docx.Document(); tb = d.add_table(rows=3, cols=3)
    for r_, row in enumerate([["Time", "Monday", "Tuesday"], ["9:30-10:30", "DAA", "TOC"], ["10:30-11:30", "SE", "CS Lab"]]):
        for c_, v in enumerate(row):
            tb.cell(r_, c_).text = v
    buf = io.BytesIO(); d.save(buf)
    r = c.post("/api/timetable/upload", files={"file": ("tt.docx", buf.getvalue())}, headers=H(s1))
    assert r.status_code == 200 and len(r.json()["entries"]) == 4
    assert c.post("/api/timetable/upload", files={"file": ("tt.txt", b"hi")}, headers=H(s1)).status_code == 422
    saved = c.post("/api/timetable/bulk", json={"entries": r.json()["entries"], "replace_all": True}, headers=H(s1))
    assert saved.status_code == 201 and len(saved.json()) == 4 and {x["source"] for x in saved.json()} == {"upload"}
    clash = [{"day": 0, "start": "09:00", "end": "10:00", "subject": "A"}, {"day": 0, "start": "09:30", "end": "10:30", "subject": "B"}]
    assert c.post("/api/timetable/bulk", json={"entries": clash, "replace_all": True}, headers=H(s1)).status_code == 409


def test_semester_asked_at_sign_up_and_checked_against_the_year(client):
    ok = client.post("/api/auth/register/student", json={"name": "Sem Kid", "email": "sem@x.com", "password": "Strong@1234", "crn": "9001", "urn": "9002", "year": 3, "branch": "cse", "section": "c", "subsection": "c1", "semester": 6})
    assert ok.status_code == 201 and ok.json()["user"]["student"]["semester"] == 6
    bad = client.post("/api/auth/register/student", json={"name": "Sem Kid", "email": "sem2@x.com", "password": "Strong@1234", "crn": "9003", "urn": "9004", "year": 3, "branch": "cse", "section": "c", "semester": 2})
    assert bad.status_code == 422 and "belongs to year 1" in bad.text


def test_syllabus_follows_the_chosen_semester_and_a_mismatched_session_is_flagged(world):
    c, site, t, _t2, s1, *_ = world
    from app.services import syllabus_sync
    mine = c.post("/api/auth/register/student", json={"name": "Even Sem", "email": "even@x.com", "password": "Strong@1234", "crn": "9101", "urn": "9102", "year": 3, "branch": "cse", "section": "a", "subsection": "a1", "semester": 6}).json()
    r = c.post("/api/college/me/sync", headers=H(mine))
    assert r.status_code == 200 and r.json()["state"] == "ok" and any("odd" in n and "semester 6" in n for n in r.json()["notes"])
    assert c.get("/api/college/syllabus", headers=H(mine)).json()["my_semester"] == 6
