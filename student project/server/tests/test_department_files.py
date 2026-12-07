"""The timetable files of the other departments, as they really are (a few tables cut out of each file I downloaded from the college sites).
Each department names its classes differently; the reader has to cope with all of them and must never give a student another department's slots."""
from pathlib import Path

import pytest

from app.services import gndec

FIX = Path(__file__).parent / "fixtures"


def read(dept: str) -> dict:
    return gndec.parse_groups_file((FIX / f"gndec_groups_{dept}.html").read_text(encoding="utf-8"))


def test_ece_classes_are_named_like_d4eca1_and_other_branches_first_years_in_the_file_are_not_theirs():
    p = read("ece")
    assert set(p["groups"]) == {"D4ECA1", "D2ECA", "D1CSA"} and gndec._codes_for(p, "ECE", "ECE") == {"EC", ""}
    assert gndec.class_label(p, 4, "ECE", "A", "ECE") == "D4ECA" and gndec.class_label(p, 2, "ECE", "A", "ECE") == "D2ECA"
    es = gndec.entries_for_student(p, 2, "Electronics & Communication Engineering", "A", "A1", "ECE")
    assert len(es) > 10 and any(e["kind"] == "lab" for e in es) and all(e["start"] < e["end"] for e in es)
    assert gndec.class_label(p, 1, "ECE", "A", "ECE") is None                                          # the only first-year table here belongs to CS
    assert gndec.entries_for_student(p, 1, "CSE", "A", None, "ECE") == []                              # and a CSE student gets nothing from an ECE file


def test_me_classes_come_with_and_without_spaces_and_the_other_branches_first_years_are_ignored():
    p = read("me")
    assert [gndec.class_label(p, y, "ME", "A", "ME") for y in (2, 3, 4)] == ["D2MEA", "D3ME A", "D4 ME A"]
    assert gndec.class_label(p, 1, "ME", "A", "ME") is None                                           # the only first-year table here is another branch's
    for year in (2, 3):
        es = gndec.entries_for_student(p, year, "Mechanical Engineering", "A", None, "ME")
        assert es and all(e["start"] < e["end"] and 0 <= e["day"] <= 5 for e in es)
    assert gndec.entries_for_student(p, 4, "ME", "A", None, "ME") == []                               # fourth year is published per batch: without a batch there is nothing to give
    assert gndec.entries_for_student(p, 4, "ME", "A", "A1", "ME")
    assert gndec.entries_for_student(p, 1, "ME", "A", "A1", "ME") == []


def test_ee_later_years_have_no_branch_code_at_all():
    p = read("ee")
    assert gndec._codes_for(p, "EE", "EE") == {"EE", ""}
    es = gndec.entries_for_student(p, 2, "EE", "A", None, "EE")
    assert es and {e["subject"] for e in es} >= {"TDCM", "AE"} and any(e["teacher_name"] == "KSK" for e in es)          # teachers are initials only in this file
    assert gndec.entries_for_student(p, 1, "Electrical Engineering", "A", "A1", "EE")                   # the first year is named D1EEA and published per batch
    assert gndec.entries_for_student(p, 1, "CSE", "A", None, "EE") == [] and gndec.entries_for_student(p, 1, "IT", "A", None, "EE") == []


def test_ce_mandatory_course_groups_are_not_classes():
    p = read("ce")
    assert gndec.class_label(p, 2, "Civil Engineering", "A", "CE") == "D2 CE A"
    assert gndec.class_label(p, 2, "CE", "C", "CE") is None                                           # "D2CEMC1" is a mandatory-course group, read as code CEM
    es = gndec.entries_for_student(p, 2, "CE", "A", "A1", "CE")
    assert len(es) > 20 and {"BEE", "BM&Test"} <= {e["subject"] for e in es} and all(e["start"] < e["end"] for e in es)
    assert {e["start"] for e in es} >= {"08:30", "09:30"} and all(e["teacher_name"] for e in es if e["subject"] == "BEE")      # "8.30 AM (1ST)" read as 08:30, teachers as initials
    assert gndec.entries_for_student(p, 3, "CSE", "A", None, "CE") == []


@pytest.mark.parametrize("name,expected", [("D2 CE A", (2, "CE", "A", "")), ("D2CEMC1", (2, "CEM", "C", "1")), ("D4ECA1", (4, "EC", "A", "1")), ("D2MEA", (2, "ME", "A", "")),
                                           ("D3ME A", (3, "ME", "A", "")), ("D4 ME A1", (4, "ME", "A", "1")), ("D2A", (2, "", "A", "")), ("D1EEB2", (1, "EE", "B", "2")),
                                           ("D3IT_A1_2", (3, "IT", "A", "1_2")), ("D3 CS A1", (3, "CS", "A", "1")), ("M.TECH STR", None), ("First Year", None), ("PhD", None)])
def test_group_names_as_the_departments_write_them(name, expected):
    assert gndec.parse_group(name) == expected


@pytest.mark.parametrize("label,expected", [("08:30-09:30", ("08:30", "09:30")), ("08:30", ("08:30", None)), ("8.30 AM (1ST)", ("08:30", None)), ("1.30 PM (6TH)", ("13:30", None)),
                                            ("01:30", ("13:30", None)), ("12:30", ("12:30", None)), ("11.30 AM (4TH)", ("11:30", None)), ("Monday", None), ("", None)])
def test_time_labels_in_every_form(label, expected):
    assert gndec._hhmm(label) == expected
