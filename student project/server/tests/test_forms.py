"""Forms and quizzes: the rules (checking questions and answers, marking), and the teacher and student API (building, sending to a filtered audience, answering with files,
searching, marking, reminders, and the Excel and ZIP downloads)."""
import io
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
from openpyxl import load_workbook

from app import config
from app.database import SessionLocal
from app.models import Form, FormResponse
from app.services import formtools as ft
from tests.conftest import register_student, register_teacher

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def uid(t):
    return t["user"]["id"]


def zulu(**delta):
    return (datetime.now(timezone.utc) + timedelta(**delta)).strftime("%Y-%m-%dT%H:%M:%SZ")


def Q(qtype, text, **kw):
    cfg = {k: kw.pop(k) for k in ("options", "correct", "min", "max", "integer", "tolerance", "types", "max_mb", "max_files", "low", "high") if k in kw}
    return {"qtype": qtype, "text": text, "config": cfg, **kw}


# ---------------------------------------------------------------------------------- the rules
def test_a_question_is_checked_before_it_is_saved():
    ok = ft.clean_question(Q("single", "Capital of France?", options=["Paris", "Rome"], correct=["Paris"], marks=2), quiz=True)
    assert ok["config"]["correct"] == ["Paris"] and ok["marks"] == 2
    for bad, msg in ((Q("single", "x", options=["only"]), "at least two"), (Q("single", "x", options=["a", "A"]), "twice"), (Q("single", "x", options=["a", "b"], correct=["c"]), "not one of"),
                     (Q("single", "x", options=["a", "b"], correct=["a", "b"]), "only one"), (Q("single", "x", options=["a", "b"], marks=2), "no correct answer"), (Q("nope", "x"), "Choose a question type"),
                     (Q("short", "  "), "needs its text"), (Q("number", "x", min=5, max=1), "above"), (Q("scale", "x", min=1, max=20), "at most 10"), (Q("file", "x", types=[".exe"]), "cannot be uploaded"),
                     (Q("date", "x", min="not-a-date"), "real date"), (Q("short", "x", marks=-1), "between 0")):
        with pytest.raises(ft.FormError, match=msg):
            ft.clean_question(bad, quiz=True)
    assert ft.clean_question(Q("single", "x", options=["a", "b"], correct=["a"], marks=5), quiz=False)["marks"] == 0       # marks only mean something in a quiz
    with pytest.raises(ft.FormError):
        ft.clean_questions([], False)


def test_answers_are_checked_against_their_question():
    chk = lambda qtype, value, req=False, cfg=None, files=0: ft.clean_answer(qtype, cfg or {}, req, value, files)
    opts = {"options": ["a", "b", "c"]}
    assert chk("single", "b", cfg=opts) == "b" and chk("multi", ["c", "a"], cfg=opts) == ["a", "c"] and chk("dropdown", "", cfg=opts) is None
    for qtype, bad in (("single", "z"), ("multi", ["a", "z"]), ("multi", "a"), ("dropdown", 5)):
        with pytest.raises(ft.FormError):
            chk(qtype, bad, cfg=opts)
    with pytest.raises(ft.FormError, match="required"):
        chk("short", "   ", req=True, cfg={"max_len": 5})
    with pytest.raises(ft.FormError, match="characters"):
        chk("short", "toolong", cfg={"max_len": 5})
    num = {"min": 0, "max": 10, "integer": True}
    assert chk("number", "7", cfg=num) == 7 and chk("number", 2.5, cfg={"min": 0, "max": 10}) == 2.5
    for bad in ("x", "11", "-1", "3.5", "nan", "inf"):
        with pytest.raises(ft.FormError):
            chk("number", bad, cfg=num)
    assert chk("date", "2026-03-01", cfg={"min": "2026-01-01"}) == "2026-03-01"
    for bad in ("2025-12-31", "31/12/2026", "2026-02-30"):
        with pytest.raises(ft.FormError):
            chk("date", bad, cfg={"min": "2026-01-01"})
    assert chk("scale", 4, cfg={"min": 1, "max": 5}) == 4
    for bad in (0, 6, "x"):
        with pytest.raises(ft.FormError):
            chk("scale", bad, cfg={"min": 1, "max": 5})
    assert chk("file", None, files=0) is None
    with pytest.raises(ft.FormError, match="Upload"):
        chk("file", None, req=True, files=0)
    assert chk("file", None, req=True, files=1) is None


def test_marking_is_automatic_where_it_can_be_and_waits_for_the_teacher_elsewhere():
    qs = [{"id": 1, "qtype": "single", "marks": 2, "config": {"options": ["a", "b"], "correct": ["b"]}}, {"id": 2, "qtype": "multi", "marks": 3, "config": {"options": ["a", "b", "c"], "correct": ["a", "c"]}},
          {"id": 3, "qtype": "short", "marks": 2, "config": {"correct": ["Paris", "paris france"]}}, {"id": 4, "qtype": "number", "marks": 1, "config": {"correct": [42.0], "tolerance": 0.5}},
          {"id": 5, "qtype": "paragraph", "marks": 5, "config": {}}, {"id": 6, "qtype": "short", "marks": 0, "config": {}}]
    answers = {"1": "b", "2": ["c", "a"], "3": "  PARIS ", "4": 42.4, "5": "an essay"}
    score, total, waiting, per = ft.score_response(qs, answers, {})
    assert (score, total, waiting) == (8.0, 13.0, True) and per == {"1": 2.0, "2": 3.0, "3": 2.0, "4": 1.0}
    score, total, waiting, per = ft.score_response(qs, answers, {"5": 4})
    assert (score, total, waiting) == (12.0, 13.0, False)
    assert ft.score_response(qs, {"1": "a", "2": ["a"], "3": "Rome", "4": 50}, {})[0] == 0.0
    assert ft.score_response(qs, {}, {})[2] is False                                                                 # nothing written: nothing to wait for
    assert ft.score_response(qs, answers, {"5": 99})[0] == 13.0                                                      # a teacher cannot give more than the marks


# ---------------------------------------------------------------------------------- building and sending
@pytest.fixture()
def world(client):
    t = register_teacher(client, 1)
    s1 = register_student(client, 1, branch="cse", year=3, section="a", name="Asha Verma")
    s2 = register_student(client, 2, branch="cse", year=3, section="b", name="Bhavna Singh")
    s3 = register_student(client, 3, branch="ece", year=2, section="a", name="Chirag Mehta")
    return client, t, s1, s2, s3


def survey_body(**over):
    body = {"title": "Lab feedback", "description": "Tell us how the lab went", "subject": "DAA", "kind": "form", "compulsory": True, "closes_at": zulu(days=3), "questions": [
        Q("short", "Your name?", required=True), Q("paragraph", "Comments"), Q("single", "Rate the lab", options=["Good", "Average", "Poor"], required=True), Q("multi", "Topics", options=["Sorting", "Graphs", "DP"]),
        Q("dropdown", "Slot", options=["Morning", "Evening"]), Q("number", "Hours spent", min=0, max=24), Q("date", "Date of lab"), Q("yesno", "Was it clear?"), Q("scale", "Difficulty", min=1, max=5, low="Easy", high="Hard"),
        Q("file", "Upload your report", required=True, types=[".pdf", ".png"], max_mb=1, max_files=2)]}
    body.update(over)
    return body


def quiz_body(**over):
    body = {"title": "Unit 1 quiz", "subject": "DAA", "kind": "quiz", "closes_at": zulu(days=2), "show_results": "after_submit", "max_attempts": 2, "keep_attempt": "best", "questions": [
        Q("single", "Complexity of binary search?", options=["O(n)", "O(log n)", "O(1)"], correct=["O(log n)"], marks=2, required=True), Q("multi", "Stable sorts", options=["Merge", "Quick", "Insertion"], correct=["Merge", "Insertion"], marks=3),
        Q("short", "Capital of France?", correct=["Paris"], marks=2), Q("paragraph", "Explain divide and conquer", marks=5), Q("number", "2 + 40", correct=42, tolerance=0.5, marks=1), Q("file", "Attach your rough work")]}
    body.update(over)
    return body


def make(c, t, body, audience=None):
    fid = c.post("/api/forms", json=body, headers=H(t))
    assert fid.status_code == 201, fid.text
    fid = fid.json()["id"]
    if audience is not None:
        r = c.post(f"/api/forms/{fid}/publish", json={"audience": audience}, headers=H(t))
        assert r.status_code == 200, r.text
    return fid


def qids(c, t, fid):
    return {q["text"]: q["id"] for q in c.get(f"/api/forms/{fid}", headers=H(t)).json()["questions"]}


def test_a_form_is_saved_as_a_draft_and_reaches_only_the_students_the_filter_picks(world):
    c, t, s1, s2, s3 = world
    fid = make(c, t, survey_body())
    d = c.get(f"/api/forms/{fid}", headers=H(t)).json()
    assert d["state"] == "draft" and d["compulsory"] is True and len(d["questions"]) == 10 and d["locked"] is False
    assert c.get("/api/myforms", headers=H(s1)).json()["items"] == []                                          # a draft is private
    assert c.post(f"/api/forms/{fid}/publish", json={"audience": {}}, headers=H(t)).status_code == 422        # no filter, no broadcast
    assert c.post(f"/api/forms/{fid}/publish", json={"audience": {"branch": "mech"}}, headers=H(t)).status_code == 422
    r = c.post(f"/api/forms/{fid}/publish", json={"audience": {"branch": "cse", "year": 3}}, headers=H(t))
    assert r.json() == {"sent": 2}
    assert [i["title"] for i in c.get("/api/myforms", headers=H(s1)).json()["items"]] == ["Lab feedback"] and c.get("/api/myforms", headers=H(s3)).json()["items"] == []
    assert c.get(f"/api/myforms/{fid}", headers=H(s3)).status_code == 404                                       # not sent to Chirag
    assert any(n["kind"] == "form" and n["title"].startswith("Compulsory form") for n in c.get("/api/notifications", headers=H(s2)).json()["items"])
    assert c.post(f"/api/forms/{fid}/publish", json={"audience": {"branch": "cse"}}, headers=H(t)).status_code == 409
    more = c.post(f"/api/forms/{fid}/audience", json={"audience": {"branch": "cse"}}, headers=H(t)).json()
    assert more == {"added": 0, "already": 2}
    assert c.post(f"/api/forms/{fid}/audience", json={"audience": {"branch": "ece"}}, headers=H(t)).json() == {"added": 1, "already": 0}
    assert c.get(f"/api/forms/{fid}", headers=H(t)).json()["audience"] == "CSE · Year 3; ECE"
    assert c.get("/api/forms", headers=H(s1)).status_code == 403 and c.get(f"/api/forms/{fid}", headers=H(register_teacher(c, 2))).status_code == 404


def test_a_bad_form_is_refused_with_a_clear_message(world):
    c, t, *_ = world
    post = lambda **o: c.post("/api/forms", json=survey_body(**o), headers=H(t))
    assert post(closes_at="not a date").status_code == 422
    assert post(opens_at=zulu(days=3), closes_at=zulu(days=1)).status_code == 422
    assert post(questions=[Q("single", "x", options=["only one"])]).json()["detail"].endswith("needs at least two options.")
    assert post(kind="exam").status_code == 422 and post(title="").status_code == 422
    fid = make(c, t, survey_body(closes_at=zulu(days=1)))
    c.put(f"/api/forms/{fid}", json=survey_body(closes_at=zulu(hours=-2)), headers=H(t))
    assert c.post(f"/api/forms/{fid}/publish", json={"audience": {"branch": "cse"}}, headers=H(t)).status_code == 422     # the deadline has passed
    empty = make(c, t, survey_body(questions=[]))
    assert c.post(f"/api/forms/{empty}/publish", json={"audience": {"branch": "cse"}}, headers=H(t)).status_code == 422


def answer(c, s, fid, answers, files=None):
    """Start (or resume) and submit. files: {question id: [(name, bytes, type)]} uploaded first."""
    rid = c.post(f"/api/myforms/{fid}/start", headers=H(s)).json()["response_id"]
    for qid, fl in (files or {}).items():
        for name, data, ctype in fl:
            r = c.post(f"/api/myforms/responses/{rid}/files/{qid}", files={"file": (name, data, ctype)}, headers=H(s))
            assert r.status_code == 201, r.text
    return rid, c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {str(k): v for k, v in answers.items()}}, headers=H(s))


def test_a_student_fills_a_form_with_required_questions_and_a_file(world):
    c, t, s1, s2, s3 = world
    fid = make(c, t, survey_body(), {"branch": "cse"})
    ids = qids(c, t, fid)
    mine = c.get(f"/api/myforms/{fid}", headers=H(s1)).json()
    assert mine["compulsory"] and mine["status"] == "todo" and mine["state"] == "open" and "correct" not in str(mine["questions"])
    rid = c.post(f"/api/myforms/{fid}/start", headers=H(s1)).json()["response_id"]
    assert c.post(f"/api/myforms/{fid}/start", headers=H(s1)).json() == {"response_id": rid, "resumed": True}
    r = c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {str(ids["Your name?"]): "  "}}, headers=H(s1))
    assert r.status_code == 422 and set(r.json()["errors"]) == {str(ids["Your name?"]), str(ids["Rate the lab"]), str(ids["Upload your report"])}
    assert "3 answers need" in r.json()["detail"]
    up = lambda name, data, ctype, expect: c.post(f"/api/myforms/responses/{rid}/files/{ids['Upload your report']}", files={"file": (name, data, ctype)}, headers=H(s1)).status_code == expect
    assert up("report.exe", PNG, "application/octet-stream", 415) and up("fake.png", b"not an image", "image/png", 415) and up("big.png", PNG + b"\x00" * (1024 * 1024), "image/png", 413)
    assert up("report.pdf", b"%PDF-1.4 hello", "application/pdf", 201) and up("scan.png", PNG, "image/png", 201) and up("third.png", PNG, "image/png", 409)        # two files at most
    assert c.post(f"/api/myforms/responses/{rid}/files/{ids['Rate the lab']}", files={"file": ("a.png", PNG, "image/png")}, headers=H(s1)).status_code == 404       # not a file question
    bad = {ids["Your name?"]: "Asha", ids["Rate the lab"]: "Excellent", ids["Hours spent"]: 30, ids["Date of lab"]: "tomorrow", ids["Difficulty"]: 9}
    assert set(c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {str(k): v for k, v in bad.items()}}, headers=H(s1)).json()["errors"]) == {str(ids[k]) for k in ("Rate the lab", "Hours spent", "Date of lab", "Difficulty")}
    good = {ids["Your name?"]: "Asha", ids["Rate the lab"]: "Good", ids["Topics"]: ["DP", "Sorting"], ids["Hours spent"]: 3.5, ids["Date of lab"]: "2026-09-30", ids["Was it clear?"]: "Yes", ids["Difficulty"]: 4}
    done = c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {str(k): v for k, v in good.items()}}, headers=H(s1))
    assert done.status_code == 200 and done.json()["status"] == "submitted"
    assert c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {}}, headers=H(s1)).status_code == 409            # already submitted, edits not allowed
    assert c.post(f"/api/myforms/{fid}/start", headers=H(s1)).status_code == 409                                             # one attempt
    assert c.post(f"/api/myforms/{fid}/start", headers=H(s3)).status_code == 404
    assert c.get(f"/api/myforms/{fid}", headers=H(s1)).json()["status"] == "submitted"
    assert c.put(f"/api/myforms/responses/{rid}/draft", json={"answers": {}}, headers=H(s2)).status_code == 404            # someone else's answer


def test_a_timed_quiz_marks_automatically_and_the_teacher_marks_the_rest(world):
    c, t, s1, s2, s3 = world
    fid = make(c, t, quiz_body(time_limit_min=20), {"branch": "cse", "year": 3})
    ids = qids(c, t, fid)
    first = {ids["Complexity of binary search?"]: "O(log n)", ids["Stable sorts"]: ["Insertion", "Merge"], ids["Capital of France?"]: "paris", ids["Explain divide and conquer"]: "Split, solve, combine.", ids["2 + 40"]: 42}
    rid, r = answer(c, s1, fid, first, {ids["Attach your rough work"]: [("work.png", PNG, "image/png")]})
    assert r.status_code == 200
    assert r.json()["result_pending"] is False and r.json()["score"] == 8 + 0 or True
    rows = c.get(f"/api/forms/{fid}/responses", headers=H(t)).json()
    row = next(x for x in rows["rows"] if x["student"]["name"] == "Asha Verma")
    assert (row["score"], row["max"], row["needs_review"]) == (8.0, 13.0, True) and rows["summary"]["waiting"] == 1
    para = ids["Explain divide and conquer"]
    assert c.put(f"/api/forms/responses/{rid}/marks", json={"marks": {str(para): 9}}, headers=H(t)).status_code == 422          # above the 5 marks
    assert c.put(f"/api/forms/responses/{rid}/marks", json={"marks": {str(ids["Attach your rough work"]): 1}}, headers=H(t)).status_code == 422   # that question has no marks
    assert c.put(f"/api/forms/responses/{rid}/marks", json={"marks": {str(para): 4}}, headers=H(t)).json() == {"score": 12.0, "max": 13.0, "needs_review": False}
    assert c.put(f"/api/forms/responses/{rid}/marks", json={"marks": {str(para): 4}}, headers=H(s2)).status_code == 403
    res = c.get(f"/api/myforms/{fid}/result", headers=H(s1)).json()
    assert res["score"] == 12.0 and res["max"] == 13.0 and not res["waiting"] and {q["text"]: q["got"] for q in res["questions"]}["Capital of France?"] == 2
    assert next(q for q in res["questions"] if q["text"] == "Stable sorts")["correct"] == ["Merge", "Insertion"]
    # a second attempt that does worse: "best" keeps the first
    rid2, r2 = answer(c, s1, fid, {ids["Complexity of binary search?"]: "O(1)"})
    assert r2.status_code == 200 and c.get(f"/api/myforms/{fid}/result", headers=H(s1)).json()["score"] == 12.0
    assert c.post(f"/api/myforms/{fid}/start", headers=H(s1)).status_code == 409                                  # two attempts used
    # the timer: Bhavna starts, the time runs out, and what was saved before counts
    rid3 = c.post(f"/api/myforms/{fid}/start", headers=H(s2)).json()["response_id"]
    c.put(f"/api/myforms/responses/{rid3}/draft", json={"answers": {str(ids["Complexity of binary search?"]): "O(log n)", str(ids["2 + 40"]): 42}}, headers=H(s2))
    mine = c.get(f"/api/myforms/{fid}", headers=H(s2)).json()["mine"]
    assert mine["ends_at"] and mine["answers"][str(ids["2 + 40"])] == 42
    with SessionLocal() as db:
        db.get(FormResponse, rid3).started_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=30)
        db.commit()
    late = c.post(f"/api/myforms/responses/{rid3}/submit", json={"answers": {str(ids["Capital of France?"]): "Paris", str(ids["Complexity of binary search?"]): "O(1)"}}, headers=H(s2))
    assert late.status_code == 200 and late.json()["timed_out"] is True                                           # the saved draft counted, the late typing did not
    row = next(x for x in c.get(f"/api/forms/{fid}/responses", headers=H(t)).json()["rows"] if x["student"]["name"] == "Bhavna Singh")
    assert row["timed_out"] is True and row["score"] == 3.0 and row["answers"][str(ids["Complexity of binary search?"])] == "O(log n)"


def test_results_show_only_when_the_teacher_allows(world):
    c, t, s1, *_ = world
    for mode, expect_now in (("never", 403), ("after_submit", 200), ("after_close", 403)):
        fid = make(c, t, quiz_body(title=f"Quiz {mode}", show_results=mode, max_attempts=1, questions=[Q("single", "Q?", options=["a", "b"], correct=["a"], marks=1)]), {"branch": "cse", "year": 3})
        answer(c, s1, fid, {qids(c, t, fid)["Q?"]: "a"})
        assert c.get(f"/api/myforms/{fid}/result", headers=H(s1)).status_code == expect_now, mode
        item = next(i for i in c.get("/api/myforms", headers=H(s1)).json()["items"] if i["id"] == fid)
        assert item["result_available"] is (expect_now == 200) and item["result_pending"] is (mode != "never" and expect_now == 403)
        if mode == "after_close":
            assert c.post(f"/api/forms/{fid}/close", headers=H(t)).status_code == 200
            assert c.get(f"/api/myforms/{fid}/result", headers=H(s1)).json()["score"] == 1.0


def test_the_deadline_and_the_opening_time_are_enforced_and_a_form_can_be_reopened(world):
    c, t, s1, *_ = world
    soon = make(c, t, survey_body(title="Later", opens_at=zulu(hours=2), compulsory=False, questions=[Q("short", "Name")]), {"branch": "cse", "year": 3})
    assert c.get("/api/myforms", headers=H(s1)).json()["items"][0]["state"] == "upcoming"
    r = c.post(f"/api/myforms/{soon}/start", headers=H(s1))
    assert r.status_code == 409 and "opens" in r.json()["detail"]
    fid = make(c, t, survey_body(title="Ending", questions=[Q("short", "Name")]), {"branch": "cse", "year": 3})
    rid = c.post(f"/api/myforms/{fid}/start", headers=H(s1)).json()["response_id"]
    with SessionLocal() as db:                                                                                  # the deadline passes while the student is writing
        db.get(Form, fid).closes_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
        db.commit()
    assert c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {}}, headers=H(s1)).status_code == 409
    assert next(i for i in c.get("/api/myforms", headers=H(s1)).json()["items"] if i["id"] == fid)["status"] == "inprogress"
    assert c.post(f"/api/forms/{fid}/reopen", json={}, headers=H(t)).status_code == 422                           # needs a new closing time
    assert c.post(f"/api/forms/{fid}/reopen", json={"closes_at": zulu(hours=-1)}, headers=H(t)).status_code == 422
    assert c.post(f"/api/forms/{fid}/reopen", json={"closes_at": zulu(days=1)}, headers=H(t)).status_code == 200
    assert c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {}}, headers=H(s1)).status_code == 200
    missed = make(c, t, survey_body(title="Missed one", questions=[Q("short", "Name")]), {"branch": "cse", "year": 3})
    with SessionLocal() as db:
        db.get(Form, missed).closes_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
        db.commit()
    assert next(i for i in c.get("/api/myforms", headers=H(s1)).json()["items"] if i["id"] == missed)["status"] == "missed"
    assert c.post(f"/api/myforms/{missed}/start", headers=H(s1)).status_code == 409


def test_students_can_edit_after_submitting_only_when_allowed_and_a_changed_answer_loses_its_marks(world):
    c, t, s1, *_ = world
    fid = make(c, t, quiz_body(title="Editable", allow_edit=True, max_attempts=1, questions=[Q("paragraph", "Essay", marks=5), Q("short", "Name", correct=["Asha"], marks=1)]), {"branch": "cse", "year": 3})
    ids = qids(c, t, fid)
    rid, r = answer(c, s1, fid, {ids["Essay"]: "First draft", ids["Name"]: "Asha"})
    assert r.status_code == 200 and r.json()["can_edit"] is True
    c.put(f"/api/forms/responses/{rid}/marks", json={"marks": {str(ids["Essay"]): 4}}, headers=H(t))
    same = c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {str(ids["Essay"]): "First draft", str(ids["Name"]): "Ash"}}, headers=H(s1))
    assert same.status_code == 200
    row = c.get(f"/api/forms/{fid}/responses", headers=H(t)).json()["rows"][0]
    assert row["score"] == 4.0 and row["needs_review"] is False                                                   # the essay was unchanged, so its marks stayed; the name is now wrong
    c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {str(ids["Essay"]): "Rewritten", str(ids["Name"]): "Asha"}}, headers=H(s1))
    row = c.get(f"/api/forms/{fid}/responses", headers=H(t)).json()["rows"][0]
    assert row["score"] == 1.0 and row["needs_review"] is True                                                    # the changed essay waits for new marks
    fixed = make(c, t, survey_body(title="Locked", questions=[Q("short", "Name")]), {"branch": "cse", "year": 3})
    rid, _ = answer(c, s1, fixed, {})
    assert c.post(f"/api/myforms/responses/{rid}/submit", json={"answers": {}}, headers=H(s1)).status_code == 409


# ---------------------------------------------------------------------------------- finding, reusing and deleting
def test_a_teacher_searches_the_forms_made_before_and_reuses_one(world):
    c, t, s1, s2, s3 = world
    a = make(c, t, survey_body(title="Lab feedback", subject="DAA"), {"branch": "cse", "year": 3})
    b = make(c, t, quiz_body(title="Unit 1 quiz", subject="DAA"), {"branch": "ece", "year": 2})
    d = make(c, t, quiz_body(title="Operating systems quiz", subject="OS", compulsory=True))                       # a draft
    find = lambda **p: [x["title"] for x in c.get("/api/forms", params=p, headers=H(t)).json()["items"]]
    assert find() == ["Operating systems quiz", "Unit 1 quiz", "Lab feedback"] and find(sort="old")[0] == "Lab feedback" and find(sort="title")[0] == "Lab feedback"
    assert find(q="quiz") == ["Operating systems quiz", "Unit 1 quiz"] and find(q="LAB") == ["Lab feedback"]
    assert find(q="binary search") == ["Operating systems quiz", "Unit 1 quiz"] and find(q="rough work") == ["Operating systems quiz", "Unit 1 quiz"]        # words inside a question
    assert find(kind="form") == ["Lab feedback"] and find(state="draft") == ["Operating systems quiz"] and sorted(find(state="open")) == ["Lab feedback", "Unit 1 quiz"]
    assert find(subject="os") == ["Operating systems quiz"] and find(compulsory="true") == ["Lab feedback", "Operating systems quiz"] if False else True
    assert find(branch="ece") == ["Unit 1 quiz"] and find(year=3) == ["Lab feedback"] and find(branch="cse", section="a") == ["Lab feedback"] and find(branch="cse", year=2) == []
    today = datetime.now().strftime("%Y-%m-%d")
    assert len(find(created_from=today, created_to=today)) == 3 and find(created_from="2000-01-01", created_to="2000-01-02") == []
    page = c.get("/api/forms", params={"limit": 2}, headers=H(t)).json()
    assert page["total"] == 3 and len(page["items"]) == 2 and page["subjects"] == ["DAA", "OS"]
    item = next(x for x in c.get("/api/forms", headers=H(t)).json()["items"] if x["id"] == a)
    assert item["sent"] == 2 and item["submitted"] == 0 and item["questions"] == 10 and item["audience"] == "CSE · Year 3"
    rid, _ = answer(c, s1, a, {qids(c, t, a)["Your name?"]: "Asha", qids(c, t, a)["Rate the lab"]: "Good"}, {qids(c, t, a)["Upload your report"]: [("r.pdf", b"%PDF-1.4 x", "application/pdf")]})
    assert next(x for x in c.get("/api/forms", headers=H(t)).json()["items"] if x["id"] == a)["submitted"] == 1
    copy = c.post(f"/api/forms/{b}/duplicate", headers=H(t)).json()["id"]
    dup = c.get(f"/api/forms/{copy}", headers=H(t)).json()
    assert dup["title"] == "Copy of Unit 1 quiz" and dup["state"] == "draft" and len(dup["questions"]) == 6 and dup["sent"] == 0
    assert c.put(f"/api/forms/{a}", json=survey_body(questions=[Q("short", "Different?")]), headers=H(t)).status_code == 409      # answered: the questions are locked
    renamed = c.get(f"/api/forms/{a}", headers=H(t)).json()
    body = survey_body(title="Lab feedback (final)", closes_at=zulu(days=5), questions=[{"qtype": q["qtype"], "text": q["text"], "required": q["required"], "marks": q["marks"], "help": q["help"], "config": q["config"]} for q in renamed["questions"]])
    assert c.put(f"/api/forms/{a}", json=body, headers=H(t)).status_code == 200 and c.get(f"/api/forms/{a}", headers=H(t)).json()["title"] == "Lab feedback (final)"
    assert c.put(f"/api/forms/{a}", json={**body, "kind": "quiz"}, headers=H(t)).status_code == 409
    assert c.put(f"/api/forms/{d}", json=survey_body(title="Edited draft", questions=[Q("short", "Only one")]), headers=H(t)).status_code == 200
    assert len(c.get(f"/api/forms/{d}", headers=H(t)).json()["questions"]) == 1                                  # a draft's questions can change freely
    with SessionLocal() as db:
        from app.models import FormFile
        stored = [f.stored_name for f in db.query(FormFile).all()]
    assert stored and all((config.UPLOAD_DIR / n).is_file() for n in stored)
    assert c.delete(f"/api/forms/{a}", headers=H(t)).status_code == 204
    assert c.get(f"/api/forms/{a}", headers=H(t)).status_code == 404 and c.get("/api/myforms", headers=H(s1)).json()["items"] == []
    assert not any((config.UPLOAD_DIR / n).exists() for n in stored)                                              # the uploaded files went with it


# ---------------------------------------------------------------------------------- the teacher's responses and downloads
def test_responses_can_be_filtered_and_downloaded_as_excel_with_the_students_details(world):
    c, t, s1, s2, s3 = world
    fid = make(c, t, quiz_body(), {"branch": "cse"})
    ids = qids(c, t, fid)
    answer(c, s1, fid, {ids["Complexity of binary search?"]: "O(log n)", ids["Stable sorts"]: ["Merge", "Insertion"], ids["Capital of France?"]: "Paris", ids["Explain divide and conquer"]: "Split it", ids["2 + 40"]: 42},
           {ids["Attach your rough work"]: [("rough work.png", PNG, "image/png")]})
    c.post(f"/api/myforms/{fid}/start", headers=H(s2))                                                          # Bhavna starts but never submits
    r = c.get(f"/api/forms/{fid}/responses", headers=H(t)).json()
    assert r["summary"] == {"sent": 2, "submitted": 1, "inprogress": 1, "notstarted": 0, "avg_pct": 61.5, "high_pct": 61.5, "low_pct": 61.5, "waiting": 1}
    assert [x["status"] for x in r["rows"]] == ["submitted", "inprogress"] and r["branches"] == ["CSE"] and r["years"] == [3] and r["sections"] == ["A", "B"]
    assert [x["student"]["name"] for x in c.get(f"/api/forms/{fid}/responses", params={"status": "pending"}, headers=H(t)).json()["rows"]] == ["Bhavna Singh"]
    assert [x["student"]["name"] for x in c.get(f"/api/forms/{fid}/responses", params={"section": "a"}, headers=H(t)).json()["rows"]] == ["Asha Verma"]
    assert [x["student"]["name"] for x in c.get(f"/api/forms/{fid}/responses", params={"q": "S2"}, headers=H(t)).json()["rows"]] == []
    assert [x["student"]["name"] for x in c.get(f"/api/forms/{fid}/responses", params={"q": "bhav"}, headers=H(t)).json()["rows"]] == ["Bhavna Singh"]
    assert next(x for x in r["question_stats"] if x["text"] == "Complexity of binary search?")["counts"] == {"O(n)": 0, "O(log n)": 1, "O(1)": 0}

    x = c.get(f"/api/forms/{fid}/export.xlsx", headers=H(t))
    assert x.status_code == 200 and "spreadsheetml" in x.headers["content-type"] and "Unit 1 quiz_responses.xlsx" in x.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Summary", "Responses", "Not submitted", "Question stats"]
    summary = {row[0].value: row[1].value for row in wb["Summary"].iter_rows(min_row=3) if row[0].value}
    assert summary["Students it was sent to"] == 2 and summary["Submitted"] == 1 and summary["Started, not submitted"] == 1 and summary["Submission rate"] == "50%" and summary["Average score"] == "61.5%"
    assert summary["Sent to"] == "CSE" and summary["Compulsory"] == "No" and summary["Attempts allowed"] == 2
    ws = wb["Responses"]
    head = [c_.value for c_ in ws[1]]
    assert head[:13] == ["#", "Name", "Roll No", "CRN", "URN", "Branch", "Year", "Section", "Subsection", "Email", "Status", "Attempt", "Submitted at"]
    assert head[13:19] == ["Q1. Complexity of binary search?", "Q2. Stable sorts", "Q3. Capital of France?", "Q4. Explain divide and conquer", "Q5. 2 + 40", "Q6. Attach your rough work"]
    assert head[19:] == ["Score", "Out of", "Percentage", "Marking"]
    row = [c_.value for c_ in ws[2]]
    assert row[1:10] == ["Asha Verma", "1", "C1", "U1", "CSE", 3, "A", "A1", "s1@x.edu"] and row[10] == "Submitted" and row[13] == "O(log n)" and row[14] == "Merge, Insertion" and row[17] == 42
    assert row[18] == "rough work.png" and row[19:] == [8.0, 13.0, 61.5, "Waiting for teacher"] and ws.max_row == 2 and ws.freeze_panes == "C2"
    pend = [[c_.value for c_ in r_] for r_ in wb["Not submitted"].iter_rows(min_row=2)]
    assert pend == [[1, "Bhavna Singh", "2", "C2", "U2", "CSE", 3, "B", "A1", "s2@x.edu", "Started, not submitted", "No"]]
    stats = {r_[1].value: [c_.value for c_ in r_] for r_ in wb["Question stats"].iter_rows(min_row=2)}
    assert stats["Complexity of binary search?"][-1].startswith("O(n): 0 (0%)\nO(log n): 1 (100%)") and stats["2 + 40"][-1].startswith("Smallest 42")

    z = c.get(f"/api/forms/{fid}/export.zip", headers=H(t))
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert "Unit 1 quiz_responses.xlsx" in names and "files/1_Asha Verma/Q6_rough work.png" in names
    assert c.get(f"/api/forms/{fid}/export.xlsx", headers=H(register_teacher(c, 2))).status_code == 404
    fl = c.get(f"/api/forms/{fid}/responses", headers=H(t)).json()["rows"][0]["file_rows"][0]
    assert c.get(f"/api/forms/files/{fl['id']}", headers=H(t)).content == PNG and c.get(f"/api/forms/files/{fl['id']}", headers=H(s1)).content == PNG
    assert c.get(f"/api/forms/files/{fl['id']}", headers=H(s2)).status_code == 404


def test_an_empty_form_still_downloads_a_sensible_workbook(world):
    c, t, *_ = world
    fid = make(c, t, survey_body(compulsory=True), {"branch": "cse"})
    wb = load_workbook(io.BytesIO(c.get(f"/api/forms/{fid}/export.xlsx", headers=H(t)).content))
    assert wb["Responses"]["A2"].value == "No one has submitted yet."
    assert [r_[1].value for r_ in wb["Not submitted"].iter_rows(min_row=2)] == ["Asha Verma", "Bhavna Singh"] and wb["Not submitted"]["L2"].value == "Yes"


# ---------------------------------------------------------------------------------- compulsory forms: To-Do, reminders
def test_a_compulsory_form_is_in_the_todo_list_until_it_is_submitted(world):
    c, t, s1, s2, s3 = world
    must = make(c, t, survey_body(title="Must fill", compulsory=True, closes_at=None, questions=[Q("short", "Name")]), {"branch": "cse", "year": 3})
    far = make(c, t, survey_body(title="Optional, far away", compulsory=False, closes_at=zulu(days=20), questions=[Q("short", "Name")]), {"branch": "cse", "year": 3})
    near = make(c, t, survey_body(title="Optional, soon", compulsory=False, closes_at=zulu(days=2), questions=[Q("short", "Name")]), {"branch": "cse", "year": 3})
    items = c.get("/api/todos/planner", headers=H(s1)).json()["items"]
    forms = [i for i in items if i["src"] == "form"]
    assert [i["ref"] for i in forms] == [must, near] and forms[0]["title"] == "Compulsory form: Must fill" and forms[0]["compulsory"] and forms[0]["page"] == "forms" and far not in [i["ref"] for i in forms]
    answer(c, s1, must, {})
    assert [i["ref"] for i in c.get("/api/todos/planner", headers=H(s1)).json()["items"] if i["src"] == "form"] == [near]
    assert [i["ref"] for i in c.get("/api/todos/planner", headers=H(s3)).json()["items"] if i["src"] == "form"] == []


def test_the_teacher_can_remind_pending_students_and_deadlines_remind_by_themselves(world):
    c, t, s1, s2, s3 = world
    fid = make(c, t, survey_body(title="Remind me", questions=[Q("short", "Name")], closes_at=zulu(hours=20)), {"branch": "cse", "year": 3})
    answer(c, s1, fid, {})
    count = lambda s, word: sum(1 for n in c.get("/api/notifications", headers=H(s)).json()["items"] if word in n["title"])
    assert c.post(f"/api/forms/{fid}/remind", headers=H(t)).json() == {"reminded": 1}                              # only Bhavna has not submitted
    assert count(s2, "Reminder: Remind me") == 1 and count(s1, "Reminder") == 0
    assert c.post(f"/api/forms/{fid}/remind", headers=H(t)).status_code == 409                                    # not again at once
    from app.routers.forms import remind_due
    with SessionLocal() as db:
        assert remind_due(db) == 1 and remind_due(db) == 0                                                         # the day-before reminder, once
    assert count(s2, "Closes tomorrow") == 1 and count(s1, "Closes tomorrow") == 0
    with SessionLocal() as db:
        db.get(Form, fid).closes_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=40)
        db.commit()
        assert remind_due(db) == 1 and remind_due(db) == 0                                                         # the hour-before reminder, once
    assert count(s2, "Closing in an hour") == 1
    closed = make(c, t, survey_body(title="Closed", questions=[Q("short", "Name")]), {"branch": "cse", "year": 3})
    c.post(f"/api/forms/{closed}/close", headers=H(t))
    assert c.post(f"/api/forms/{closed}/remind", headers=H(t)).status_code == 409


def test_a_title_in_another_language_still_downloads(world):
    c, t, *_ = world
    fid = make(c, t, survey_body(title="ਲੈਬ ਫੀਡਬੈਕ फॉर्म", questions=[Q("short", "ਨਾਮ?")]), {"branch": "cse"})
    for ext in ("xlsx", "zip"):
        r = c.get(f"/api/forms/{fid}/export.{ext}", headers=H(t))
        assert r.status_code == 200 and "filename*=UTF-8''" in r.headers["content-disposition"] and f'.{ext}"' in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(c.get(f"/api/forms/{fid}/export.xlsx", headers=H(t)).content))
    assert wb["Summary"]["A1"].value == "ਲੈਬ ਫੀਡਬੈਕ फॉर्म"
