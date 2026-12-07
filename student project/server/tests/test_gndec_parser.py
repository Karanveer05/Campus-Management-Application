"""Reading the college timetable files. Uses small samples cut from the real CSE pages; no network."""
from datetime import date
from pathlib import Path

import httpx
import pytest

from app.services import gndec

FIX = Path(__file__).parent / "fixtures"
PAGE = (FIX / "gndec_timetable_page_sample.html").read_text(encoding="utf-8")
GROUPS = (FIX / "gndec_groups_sample.html").read_text(encoding="utf-8")


def test_the_page_lists_versions_and_we_pick_the_newest():
    vs = gndec.parse_versions(PAGE, "https://cse.gndec.ac.in/?q=node/5")
    assert [(v.session, v.wef) for v in vs][:2] == [("July-Dec 2026", date(2026, 8, 19)), ("July-Dec 2026", date(2026, 8, 5))] and len(vs) == 4
    top = gndec.newest(vs)
    assert top.wef == date(2026, 8, 19) and "groups_days_horizontal" in top.groups_url and top.groups_url.startswith("https://cse.gndec.ac.in/sites/default/files/")
    assert "teachers" in top.faculty_url and "rooms" in top.rooms_url
    assert gndec.newest([]) is None


def test_the_groups_file_is_read_into_slots():
    p = gndec.parse_groups_file(GROUPS)
    assert set(p["groups"]) == {"D2 CS A", "D3 CS A", "D3 CS B", "D1 CS A1"} and p["generated"].startswith("FET 6.13")
    d2 = p["groups"]["D2 CS A"]
    mon8 = next(s for s in d2 if s.day == 0 and s.start == "08:30")                                     # a detailed cell: two lab/tutorial batches in one hour
    assert mon8.end == "09:30" and mon8.groups == ["D2 CS A1"] and mon8.subject == "CA T" and mon8.teacher == "Pf. Harmanpreet Kaur (HPK)" and mon8.room == "G16"
    assert any(s.whole and s.subject == "Ind. Con. L" and s.teacher.startswith("Pf. Aastik") and s.room == "G18" for s in d2)     # a plain cell: the whole class
    assert all(0 <= s.day <= 4 and s.start < s.end for g in p["groups"].values() for s in g)
    assert not any(s.subject in ("---", "") for g in p["groups"].values() for s in g)                       # empty periods are not slots
    d3 = p["groups"]["D3 CS A"]
    wide = [s for s in d3 if len(s.groups) > 1]
    assert wide and all(g.startswith("D3 CS") for s in wide for g in s.groups)                              # one lab shared by several batches lists them all


@pytest.mark.parametrize("raw,expect", [
    ("CA T", ("CA", "lecture")), ("Ind. Con. L", ("Ind. Con.", "lecture")), ("TA Lab P", ("TA Lab", "lab")), ("OS LAB", ("OS LAB", "lab")),
    ("DAAA E(T)", ("DAAA (Elective)", "lecture")), ("CS Lab P", ("CS Lab", "lab")), ("APP. MATH T", ("APP. MATH", "lecture")), ("Mentoring", ("Mentoring", "lecture"))])
def test_subjects_are_cleaned_and_labs_recognised(raw, expect):
    assert gndec.clean_subject(raw) == expect


def test_a_student_gets_the_class_slots_and_only_their_own_batch():
    p = gndec.parse_groups_file(GROUPS)
    a1 = gndec.entries_for_student(p, 3, "CSE", "A", "A1")
    a2 = gndec.entries_for_student(p, 3, "CSE", "A", "A2")
    none = gndec.entries_for_student(p, 3, "CSE", "A", None)
    assert a1 and a2 and none
    whole = {(e["day"], e["start"]) for e in none}
    assert whole <= {(e["day"], e["start"]) for e in a1} and whole <= {(e["day"], e["start"]) for e in a2}                      # everybody shares the class slots
    assert len(a1) > len(none) and any(e["kind"] == "lab" for e in a1)                                                         # batch labs are added for a batch
    assert all(e["start"] < e["end"] and e["subject"] and 0 <= e["day"] <= 4 for e in a1) and len({(e["day"], e["start"]) for e in a1}) == len(a1)    # no two classes at the same time
    assert gndec.entries_for_student(p, 3, "ECE", "A", "A1") == [] and gndec.entries_for_student(p, 3, "CSE", "Z", None) == []   # unknown branch / section: nothing is invented
    assert gndec.entries_for_student(p, 1, "CSE", "A", "A1")                                                                    # first year tables are named by batch (D1 CS A1)


def test_teacher_timetables_are_built_by_inverting_the_file():
    p = gndec.parse_groups_file(GROUPS)
    t = gndec.entries_by_teacher(p)
    hpk = t["Pf. Harmanpreet Kaur (HPK)"]
    mon = next(e for e in hpk if e["day"] == 0 and e["start"] == "08:30")
    assert mon["subject"] == "CA" and mon["room"] == "G16" and mon["class_label"].startswith("D2 CS A1") and len(mon["class_label"]) <= 80
    keys = [(e["day"], e["start"]) for e in hpk]
    assert len(keys) == len(set(keys))                                                                  # a teacher is in one place per hour
    assert all(len(e["class_label"]) <= 80 for v in t.values() for e in v)


def test_printed_teacher_names_match_our_teachers_only_when_sure():
    ours = [(1, "Harmanpreet Kaur"), (2, "Dr Satinderpal Singh"), (3, "Kuljit Kaur"), (4, "Rajesh Kumar"), (5, "Rajesh Sharma")]
    assert gndec.match_teacher("Pf. Harmanpreet Kaur (HPK)", ours) == 1
    assert gndec.match_teacher("Dr. Satinderpal Singh (SPS)", ours) == 2
    assert gndec.match_teacher("Pf. Kuljit Kaur (KK)", ours) == 3
    assert gndec.match_teacher("Pf. Rajesh (RK)", ours) is None                                    # one word is not enough
    assert gndec.match_teacher("Pf. Someone Else (SE)", ours) is None
    assert gndec.match_teacher("Pf. Pragya (App. Sci.)", ours) is None
    assert gndec.match_teacher("Dr. Satinderpal Singh Gill (SG)", [(2, "Dr Satinderpal Singh"), (9, "Satinderpal Singh Gill")]) == 9          # the exact full name wins over a shorter partial match
    assert gndec.branch_code("CSE") == "CS" and gndec.branch_code(" computer science ") == "CS" and gndec.branch_code("ECE") == "EC" and gndec.branch_code("Mining") is None
    assert gndec.parse_group("D3 CS A1") == (3, "CS", "A", "1") and gndec.parse_group("D2 CS A") == (2, "CS", "A", "") and gndec.parse_group("M1 Automatic Group") is None


# ----------------------------------------------------------------------------- politeness
class FakeHttp:
    def __init__(self, files):
        self.files, self.calls = files, []

    def get(self, url):
        self.calls.append(url)
        for suffix, (status, body) in self.files.items():
            if url.endswith(suffix):
                return httpx.Response(status, content=body.encode(), request=httpx.Request("GET", url))
        return httpx.Response(404, content=b"", request=httpx.Request("GET", url))


def test_the_client_obeys_robots_txt_and_the_crawl_delay():
    waits = []
    clock = {"t": 100.0}
    http = FakeHttp({"/robots.txt": (200, "User-agent: *\nCrawl-delay: 10\nDisallow: /search/\nDisallow: /pdf"), "/a.html": (200, "A"), "/b.html": (200, "B"), "/pdf/x": (200, "no")})
    c = gndec.PoliteClient(sleep=lambda s: (waits.append(round(s, 1)), clock.__setitem__("t", clock["t"] + s)), clock=lambda: clock["t"], http=http, college_only=False)
    assert c.get("https://x.test/a.html") == "A" and c.get("https://x.test/b.html") == "B"
    assert waits and all(9.0 <= w <= 10.0 for w in waits) and len(waits) == 2                     # robots.txt, then each page, spaced by the Crawl-delay
    with pytest.raises(gndec.FetchError, match="robots.txt"):
        c.get("https://x.test/pdf/x")
    assert "https://x.test/pdf/x" not in http.calls                                               # a forbidden path is never even requested
    assert http.calls.count("https://x.test/robots.txt") == 1                                      # the rules are read once per site


def test_an_unreadable_robots_file_means_do_not_fetch_and_errors_are_plain():
    class Down:
        def get(self, url):
            raise httpx.ConnectError("down")
    with pytest.raises(gndec.FetchError):
        gndec.PoliteClient(delay=0, sleep=lambda s: None, http=Down(), college_only=False).get("https://x.test/a")
    http = FakeHttp({"/robots.txt": (404, ""), "/gone": (500, "")})
    c = gndec.PoliteClient(delay=0, sleep=lambda s: None, http=http, college_only=False)
    with pytest.raises(gndec.FetchError, match="500"):
        c.get("https://x.test/gone")


def test_fetch_latest_reads_the_page_then_the_newest_file():
    http = FakeHttp({"/robots.txt": (200, "User-agent: *\nCrawl-delay: 10"), "node/5": (200, PAGE), "%283%29.html": (200, GROUPS)})
    out = gndec.fetch_latest("CSE", gndec.PoliteClient(delay=0, sleep=lambda s: None, http=http, college_only=False))
    assert out["session"] == "July-Dec 2026" and out["wef"] == "2026-08-19" and "D3 CS A" in out["parsed"]["groups"] and out["url"].endswith("%283%29.html")
    assert len([c for c in http.calls if c.endswith(".html") or "node/5" in c]) == 2             # only two pages were requested


# ---------------------------------------------------------------------------------- the second FET layout (the IT department's files)
FET7 = (FIX / "gndec_groups_fet7_sample.html").read_text(encoding="utf-8")


def test_second_layout_group_names_and_start_only_time_labels():
    p = gndec.parse_groups_file(FET7)
    assert list(p["groups"]) == ["D2IT_A", "D3IT_B"] and p["generated"].startswith("FET 7.6.4")
    monday = [s for s in p["groups"]["D2IT_A"] if s.day == 0]
    assert (monday[0].start, monday[0].end, monday[0].subject) == ("08:30", "09:30", "DL L")             # the end of a row is where the next one starts
    assert ("13:30", "14:30") in {(s.start, s.end) for s in p["groups"]["D2IT_A"]}                       # the file prints 01:30 for the afternoon


def test_a_student_of_that_department_gets_their_class_and_nobody_else_does():
    p = gndec.parse_groups_file(FET7)
    es = gndec.entries_for_student(p, 2, "IT", "A", "A2", "IT")
    assert es and any(e["kind"] == "lab" for e in es) and all(e["start"] < e["end"] for e in es)
    assert any(e["subject"] == "DS" and e["day"] == 3 for e in es)                                       # the A2 tutorial from a lab-batch cell
    assert gndec.entries_for_student(p, 2, "CSE", "A", "A2", "IT") == []                                 # another department's student gets nothing from this file
    assert gndec.entries_for_student(p, 2, "Information Technology", "A", None, "IT") and gndec.entries_for_student(p, 2, "ECE", "A", None, "IT") == []
    assert gndec.class_label(p, 3, "Information Technology", "B", "IT") == "D3IT_B" and gndec.class_label(p, 3, "IT", "Q", "IT") is None


def test_a_year_without_sections_serves_every_section_and_a_new_department_needs_no_configured_code():
    slot = gndec.Slot(0, "08:30", "09:30", "ACC L", "Dr. A", "G1", ["D4IT"], True)
    parsed = {"generated": "", "groups": {"D4IT": [slot], "D3IT_A": [gndec.Slot(1, "08:30", "09:30", "X L", "", "", ["D3IT_A"], True)]}}
    assert gndec.class_label(parsed, 4, "IT", "A", "IT") == "D4IT" and [e["subject"] for e in gndec.entries_for_student(parsed, 4, "IT", "B", None, "IT")] == ["ACC"]
    civil = {"generated": "", "groups": {"D3CV_A": [gndec.Slot(0, "08:30", "09:30", "SOM L", "", "", ["D3CV_A"], True)]}}          # Civil has no configured code
    assert [e["subject"] for e in gndec.entries_for_student(civil, 3, "Civil", "A", None, "CE")] == ["SOM"]
    assert gndec.entries_for_student(civil, 3, "Civil", "A", None) == []                                  # without saying whose file it is, nothing is guessed


def test_every_department_is_reachable_by_its_branch_names():
    assert [gndec.dept_for_branch(b) for b in ("cse", "Computer Science", "IT", "information technology", "ECE", "Electronics & Communication Engineering", "Civil", "Mining")] == \
           ["CSE", "CSE", "IT", "IT", "ECE", "ECE", "CE", None]


def test_half_batches_belong_to_their_batch_too():
    p = gndec.parse_groups_file(FET7)
    batch, half1, half2 = (gndec.entries_for_student(p, 3, "IT", "B", sub, "IT") for sub in ("B1", "B1_1", "B1_2"))
    assert len(half1) > len(batch) and len(half2) > len(batch)                                           # the batch's own slots plus the half's labs
    assert {(e["day"], e["start"]) for e in batch} <= {(e["day"], e["start"]) for e in half1}
    assert [gndec.batch_of(x, "B") for x in ("B1", "b2", "B1_2", "B 1-2", "1", None, "B")] == ["1", "2", "1_2", "1_2", "1", "", ""]
    assert gndec.parse_group("D3IT_B1_1") == (3, "IT", "B", "1_1") and gndec.parse_group("D3 CS A1") == (3, "CS", "A", "1")


def test_a_file_whose_later_years_carry_no_branch_code_and_mixed_spacing_and_other_branches_first_years():
    """The shapes seen in the real electrical and mechanical files: 'D2A' (no code) next to 'D1EEA', 'D2MEA' next to 'D3ME A' next to 'D4 ME A1',
    and other branches' first-year tables ('D1CSA') inside the same file."""
    def t(name, subject):
        return [gndec.Slot(0, "08:30", "09:30", subject, "", "", [name], True)]
    ee = {"generated": "", "groups": {"D2A": t("D2A", "TDCM L"), "D2MC": t("D2MC", "MC L"), "D1EEA": t("D1EEA", "BEE L"), "D1CSA": t("D1CSA", "PPS L"), "D1CSB": t("D1CSB", "PPS L"), "D1CSC": t("D1CSC", "PPS L")}}
    assert [e["subject"] for e in gndec.entries_for_student(ee, 2, "EE", "A", None, "EE")] == ["TDCM"]           # a code-less table is the department's own
    assert [e["subject"] for e in gndec.entries_for_student(ee, 1, "Electrical Engineering", "A", None, "EE")] == ["BEE"]
    assert gndec.entries_for_student(ee, 1, "CSE", "A", None, "EE") == []                                       # the CS first years in that file are not this department's students
    me = {"generated": "", "groups": {"D2MEA": t("D2MEA", "MOM L"), "D3ME A": t("D3ME A", "FM L"), "D4 ME A1": t("D4 ME A1", "CAD L"), "D4 ME THERMAL": t("D4 ME THERMAL", "HT L")}}
    assert [gndec.class_label(me, y, "ME", "A", "ME") for y in (2, 3, 4)] == ["D2MEA", "D3ME A", "D4 ME A"]
    assert gndec._file_codes(me) == {"ME": 3} or dict(gndec._file_codes(me)) == {"ME": 3}
    assert gndec.parse_group("D2A") == (2, "", "A", "") and gndec.parse_group("D1EEA1") == (1, "EE", "A", "1") and gndec.parse_group("D4ECA1") == (4, "EC", "A", "1")
    assert gndec.parse_group("D1ECAM1 Automatic Group") is None and gndec.parse_group("M1EC Automatic Group") is None


def test_initials_alone_are_the_teacher_not_the_room():
    assert gndec._activity(["TDCM L", "KSK"]) == ("TDCM L", "KSK", "") and gndec._activity(["DAA L", "Dr. A (AA)", "G15"]) == ("DAA L", "Dr. A (AA)", "G15")
    assert gndec._activity(["PPS P", "SL-IV LAB"]) == ("PPS P", "", "SL-IV LAB")


def test_only_the_colleges_own_website_is_ever_read():
    """The addresses it follows come from web pages, so one that points elsewhere (or redirects elsewhere) must never be fetched."""
    class Never:
        def get(self, url):
            raise AssertionError("must not be fetched: " + url)
    c = gndec.PoliteClient(delay=0, sleep=lambda s: None, http=Never())
    for bad in ("https://example.com/a.pdf", "http://evil.test/gndec.ac.in", "https://gndec.ac.in.evil.test/x", "https://notgndec.ac.in/x"):
        with pytest.raises(gndec.FetchError, match="Only the college"):
            c.get(bad)
    assert [gndec.is_college_url(u) for u in ("https://cse.gndec.ac.in/", "https://gndec.ac.in/x", "http://ca.gndec.ac.in/y.pdf", "https://x.test/")] == [True, True, True, False]
