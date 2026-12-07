"""The finder: link reading, dates, version picking, and finding the timetable and syllabus on a site it was never told about.

The pretend site below mimics two real department layouts (different menu wording, different version blocks), so these tests check that the
finder does not depend on CSE's exact addresses. No network is used.
"""
from datetime import date
from pathlib import Path

import pytest

from app.services import finder, gndec

FIX = Path(__file__).parent / "fixtures"
FET = (FIX / "gndec_groups_sample.html").read_text(encoding="utf-8")


def pdf_with_courses(n: int = 4) -> bytes:
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    text = "\n".join(f"Course Code: CCS10{i}\nCourse Title: Subject {i}\nCourse Outcomes\nDetailed Contents\nUnit-1 Basics 5(L) hrs\nSome topics, more topics." for i in range(n))
    page.insert_textbox(pymupdf.Rect(30, 30, 560, 800), text, fontsize=7)
    return doc.tobytes()


class Site:
    """A pretend department website, served to the finder through the same get/get_bytes calls the polite client has."""
    def __init__(self, pages: dict[str, str], files: dict[str, bytes] | None = None):
        self.pages, self.files, self.asked = pages, files or {}, []

    def get(self, url: str) -> str:
        self.asked.append(url)
        if url not in self.pages:
            raise gndec.FetchError(f"The college website answered 404 for {url}")
        return self.pages[url]

    def get_bytes(self, url: str) -> bytes:
        self.asked.append(url)
        if url not in self.files:
            raise gndec.FetchError(f"The college website answered 404 for {url}")
        return self.files[url]


BASE = "https://ee.example.ac.in"


def department_site() -> Site:
    home = f"""<html><body><ul>
      <li><a href="/?q=node/9">About us</a></li><li><a href="/?q=academics">Academics</a></li>
      <li><a href="/?q=node/5">Time Tables</a></li><li><a href="/?q=news">News</a></li>
      <li><a href="/sites/default/files/datesheet.pdf">Datesheet Mid Semester Examination-I</a></li></ul></body></html>"""
    timetable = f"""<html><body><div id="content"><h1>Time Tables</h1>
      <p><b> Session Aug-Dec 2026 </b><br/><b> Time Table w.e.f. 17,Aug 2026</b><br/>
         <a href="{BASE}/sites/default/files/old_years_days_horizontal.html"> Class Time Table </a><br/>
         <a href="{BASE}/sites/default/files/old_teachers_days_horizontal.html"> Teacher Time Table </a><br/>
         <a href="{BASE}/sites/default/files/old_rooms_days_horizontal.html"> Room Time Table </a></p>
      <p><b> Session Aug-Dec 2026 </b><br/><b> Time Table w.e.f. 31,Aug 2026</b><br/>
         <a href="{BASE}/sites/default/files/new_years_days_horizontal.html"> Class Time Table </a><br/>
         <a href="{BASE}/sites/default/files/new_teachers_days_horizontal.html"> Teacher Time Table </a><br/>
         <a href="{BASE}/sites/default/files/new_rooms_days_horizontal.html"> Room Time Table </a></p></div></body></html>"""
    academics = f"""<html><body><h1>Academics</h1><ul>
      <li><a href="/?q=syllabus">Syllabus</a></li><li><a href="/?q=node/30">Faculty</a></li></ul></body></html>"""
    syllabus = f"""<html><body><h1>Syllabus</h1><ul>
      <li><a href="/sites/default/files/Syllabus_2018.pdf">B.Tech. Syllabus of 3rd to 8th Semester (Batch 2018 Onwards)</a></li>
      <li><a href="/sites/default/files/Syllabus_2024.pdf">B.Tech. Syllabus of 3rd and 4th Semester (Batch 2024 Onwards)</a></li>
      <li><a href="/sites/default/files/MTech_syllabus.pdf">M.Tech. syllabus of 1st and 2nd Semester</a></li>
      <li><a href="/sites/default/files/notice.pdf">Notice regarding Open Elective</a></li></ul></body></html>"""
    pages = {BASE + "/": home, BASE + "/?q=node/5": timetable, BASE + "/?q=academics": academics, BASE + "/?q=syllabus": syllabus}
    files = {BASE + "/sites/default/files/Syllabus_2018.pdf": pdf_with_courses(4), BASE + "/sites/default/files/Syllabus_2024.pdf": pdf_with_courses(5),
             BASE + "/sites/default/files/MTech_syllabus.pdf": pdf_with_courses(4)}
    pages[BASE + "/sites/default/files/new_years_days_horizontal.html"] = FET
    pages[BASE + "/sites/default/files/old_years_days_horizontal.html"] = FET
    return Site(pages, files)


# ---------------------------------------------------------------------------------- reading links and dates
def test_links_carry_their_text_address_and_context():
    html = '<ul><li>Newest: <a href="/files/TT_years.html" title="x"> Class Time Table </a> w.e.f. 31,Aug 2026</li><li><a href="mailto:a@b.c">mail</a></li><li><a href="#top">up</a></li></ul>'
    links = finder.extract_links(html, "https://x.ac.in/?q=node/5")
    assert len(links) == 1 and links[0]["url"] == "https://x.ac.in/files/TT_years.html" and links[0]["text"] == "Class Time Table" and "31,Aug 2026" in links[0]["context"]


@pytest.mark.parametrize("text,expected", [("Time Table for Session July-Dec 2026 (W.e.f. 19/08/2026)", date(2026, 8, 19)), ("Time Table w.e.f. 31,Aug 2026", date(2026, 8, 31)),
                                           ("effective 5 September 2026 onwards", date(2026, 9, 5)), ("from Aug 7, 2026", date(2026, 8, 7)), ("Session Aug-Dec 2026", None),
                                           ("w.e.f. 31-08-2026", date(2026, 8, 31))])
def test_dates_in_the_forms_the_department_pages_use(text, expected):
    assert finder.find_date(text) == expected


# ---------------------------------------------------------------------------------- the content checks decide what is accepted
def test_content_checks():
    assert finder.looks_like_fet_timetable(FET) and not finder.looks_like_fet_timetable("<html><table><tr><td>Datesheet</td></tr></table></html>")
    import pymupdf
    assert finder.looks_like_syllabus(pymupdf.open(stream=pdf_with_courses(4), filetype="pdf")[0].get_text())
    assert not finder.looks_like_syllabus("Notice regarding the open elective, Course Code: X")


def test_without_a_model_the_keyword_rules_still_find_the_obvious_links(monkeypatch):
    monkeypatch.setattr(finder, "load_model", lambda: None)
    links = finder.score_links([{"text": "Time Tables", "url": BASE + "/?q=node/5", "context": ""}, {"text": "Class Time Table", "url": BASE + "/files/x_years_days_horizontal.html", "context": ""},
                                {"text": "Syllabus for 5th semester", "url": BASE + "/files/s.pdf", "context": ""}, {"text": "News", "url": BASE + "/?q=news", "context": ""}])
    assert [x["kind"] for x in links] == ["timetable_page", "timetable_file", "syllabus_file", "other"]


# ---------------------------------------------------------------------------------- finding things on a site the finder was not told about
needs_model = pytest.mark.skipif(not finder.MODEL_PATH.exists(), reason="the finder model has not been trained yet")


@needs_model
def test_picks_the_newest_timetable_by_its_own_date_and_confirms_it_by_content():
    site = department_site()
    r = finder.discover(BASE + "/", site, syllabus=False)
    tt = r["timetable"]
    assert tt and tt["url"].endswith("new_years_days_horizontal.html") and tt["wef"] == date(2026, 8, 31) and tt["session"] == "Aug-Dec 2026"
    assert tt["html"] == FET and tt["page"] == BASE + "/?q=node/5"
    assert not any("teachers" in u or "rooms" in u for u in site.asked)              # only the students file is opened


@needs_model
def test_finds_undergraduate_syllabus_pdfs_newest_scheme_first_and_skips_other_files():
    site = department_site()
    r = finder.discover(BASE + "/", site)
    files = r["syllabus"]["files"]
    assert [f["url"].rsplit("/", 1)[1] for f in files] == ["Syllabus_2024.pdf", "Syllabus_2018.pdf"] and all(f["confirmed"] for f in files)
    assert not any("MTech" in u or "notice" in u or "datesheet" in u for u in site.asked)
    assert r["syllabus"]["page"] == BASE + "/?q=syllabus"


@needs_model
def test_a_file_that_is_not_what_it_claims_is_not_accepted():
    site = department_site()
    site.pages[BASE + "/sites/default/files/new_years_days_horizontal.html"] = "<html><body>Page not found</body></html>"
    r = finder.discover(BASE + "/", site, syllabus=False)
    assert r["timetable"]["url"].endswith("old_years_days_horizontal.html")           # falls back to the next newest that really is a timetable
    site.pages[BASE + "/sites/default/files/old_years_days_horizontal.html"] = "<html>nothing</html>"
    assert finder.discover(BASE + "/", site, syllabus=False)["timetable"] is None


@needs_model
def test_a_site_with_nothing_findable_returns_empty_not_an_error():
    r = finder.discover(BASE + "/", Site({BASE + "/": "<html><a href='/a'>About</a><a href='/b'>Contact</a></html>"}))
    assert r["timetable"] is None and r["syllabus"]["files"] == [] and r["notes"]


def test_wording_the_model_never_saw_falls_back_to_every_html_file_and_the_content_decides(monkeypatch):
    monkeypatch.setattr(finder, "load_model", lambda: None)                              # no model: only the plain keyword rules, which these links do not match
    staff = BASE + "/sites/default/files/staff_view.html"
    plan = BASE + "/sites/default/files/sem5_view_a.html"
    teachers_like = ('<html><body>generated with FET 7.6.4<table><caption><span class="name">Dr. A</span></caption><thead><tr><th colspan="2">Dr. A</th></tr></thead></table>'
                     '<table><caption><span class="name">Dr. B</span></caption><thead><tr><th colspan="2">Dr. B</th></tr></thead></table></body></html>')
    site = Site({BASE + "/": '<a href="/?q=node/5">Time Table</a>',
                 BASE + "/?q=node/5": f'<p><b>Session Aug-Dec 2026</b> w.e.f. 31 Aug 2026 <a href="{staff}">Staff view</a> <a href="{plan}">Weekly plan</a></p>',
                 staff: teachers_like, plan: FET})
    tt = finder.discover(BASE + "/", site, syllabus=False)["timetable"]
    assert tt and tt["url"] == plan and tt["wef"] == date(2026, 8, 31)                   # the staff file was opened first and refused because its tables are not classes
    assert site.asked.index(staff) < site.asked.index(plan)
