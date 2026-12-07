"""Reading the college's public timetable pages (GNDEC departments publish FET timetable files as plain HTML).

Politeness first: we identify ourselves, obey robots.txt (including its Crawl-delay, 10 s on the CSE site), fetch only a few pages,
and only when asked or once a night. Nothing here logs in anywhere.

Layout of what we read (checked against the real CSE site):
  Time Tables page  ->  paragraphs "Time Table for Session July-Dec 2026 (W.e.f. 19/08/2026)" with links Faculty / UG, PG & Ph.D. Students / Class Rooms
  students file     ->  one table per group ("D3 CS A"): days across, hourly slots down; a cell is either
                          plain:    subject <br> teacher <br> room                      (the whole class)
                          detailed: nested table, one column per lab batch: group list / subject / teacher / room
"""
import re
import time
from collections import Counter
import urllib.robotparser
from dataclasses import dataclass
from datetime import date
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

USER_AGENT = "Campus365-Importer/1.0 (student project; reads public timetable pages, a few requests a night)"
DEFAULT_DELAY = 10.0                 # seconds between requests to one site if its robots.txt does not say
MAX_BYTES = 8 * 1024 * 1024

DEPARTMENTS = {                      # department -> site, Time Tables page (None: the finder works it out), group code in the timetable file, names students may use for the branch
    "CSE": {"name": "Computer Science & Engineering", "site": "https://cse.gndec.ac.in", "page": "/?q=node/5", "code": "CS",
            "branches": {"CSE", "CS", "COMPUTER SCIENCE", "COMPUTER SCIENCE AND ENGINEERING", "COMPUTER SCIENCE & ENGINEERING"}},
    "IT": {"name": "Information Technology", "site": "https://it.gndec.ac.in", "page": None, "code": "IT",
           "branches": {"IT", "INFORMATION TECHNOLOGY"}},
    "ECE": {"name": "Electronics & Communication Engineering", "site": "https://ece.gndec.ac.in", "page": None, "code": "EC",
            "branches": {"ECE", "EC", "ELECTRONICS AND COMMUNICATION ENGINEERING", "ELECTRONICS & COMMUNICATION ENGINEERING", "ELECTRONICS AND COMMUNICATION"}},
    "EE": {"name": "Electrical Engineering", "site": "https://ee.gndec.ac.in", "page": None, "code": "EE",
           "branches": {"EE", "EEE", "ELECTRICAL ENGINEERING", "ELECTRICAL"}},
    "ME": {"name": "Mechanical & Production Engineering", "site": "https://me.gndec.ac.in", "page": None, "code": "ME",
           "branches": {"ME", "MPE", "MECHANICAL ENGINEERING", "MECHANICAL", "MECHANICAL & PRODUCTION ENGINEERING", "MECHANICAL AND PRODUCTION ENGINEERING"}},
    "CE": {"name": "Civil Engineering", "site": "https://ce.gndec.ac.in", "page": None, "code": "CE",
           "branches": {"CE", "CIVIL", "CIVIL ENGINEERING"}},
}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


COLLEGE_DOMAIN = "gndec.ac.in"


def is_college_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == COLLEGE_DOMAIN or host.endswith("." + COLLEGE_DOMAIN)


class FetchError(Exception):
    pass


# ====================================================================== polite fetching
class PoliteClient:
    """One request at a time per site, spaced by the site's Crawl-delay, never touching paths robots.txt forbids."""

    def __init__(self, delay: float | None = None, sleep=time.sleep, clock=time.monotonic, http: httpx.Client | None = None, college_only: bool = True, max_bytes: int = MAX_BYTES):
        self._delay_override, self._sleep, self._clock = delay, sleep, clock
        self._max_bytes = max_bytes
        self._college_only = college_only                       # the addresses come from web pages: never follow one that leads outside gndec.ac.in
        self._http = http or httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": USER_AGENT})
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self.requests = 0

    def _host(self, url: str) -> str:
        p = urlparse(url)
        return f"{p.scheme}://{p.netloc}"

    def _wait(self, host: str, delay: float) -> None:
        if host in self._last:
            gap = delay - (self._clock() - self._last[host])
            if gap > 0:
                self._sleep(gap)
        self._last[host] = self._clock()

    def _rules(self, host: str) -> urllib.robotparser.RobotFileParser:
        if host not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                self._wait(host, self._delay_override if self._delay_override is not None else DEFAULT_DELAY)
                r = self._http.get(host + "/robots.txt")
                self.requests += 1
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                else:
                    rp.parse([])                        # no robots.txt: nothing is forbidden
            except httpx.HTTPError:
                rp.parse(["User-agent: *", "Disallow: /"])   # cannot read the rules: be careful and do not fetch
            self._robots[host] = rp
        return self._robots[host]

    def _fetch(self, url: str):
        if self._college_only and not is_college_url(url):
            raise FetchError("Only the college's own website (gndec.ac.in) is read.")
        host = self._host(url)
        rules = self._rules(host)
        if not rules.can_fetch(USER_AGENT, url):
            raise FetchError(f"The site's robots.txt does not allow fetching {urlparse(url).path}")
        delay = self._delay_override if self._delay_override is not None else float(rules.crawl_delay(USER_AGENT) or DEFAULT_DELAY)
        self._wait(host, delay)
        try:
            r = self._http.get(url)
            self.requests += 1
        except httpx.HTTPError as e:
            raise FetchError(f"Could not reach the college website ({e.__class__.__name__})")
        if self._college_only and not is_college_url(str(r.url)):            # a redirect that led away from the college
            raise FetchError("Only the college's own website (gndec.ac.in) is read.")
        if r.status_code != 200:
            raise FetchError(f"The college website answered {r.status_code} for {urlparse(url).path}")
        if len(r.content) > self._max_bytes:
            raise FetchError("The file is unexpectedly large, so it was skipped")
        return r.content, r.encoding

    def get(self, url: str) -> str:
        content, enc = self._fetch(url)
        return content.decode(enc or "utf-8-sig", errors="replace").lstrip("﻿")

    def get_bytes(self, url: str) -> bytes:
        return self._fetch(url)[0]


# ====================================================================== the Time Tables page
_WEF = re.compile(r"Time\s*Table\s+for\s+Session\s+(.+?)\s*\(\s*W\.?\s*e\.?\s*f\.?\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*\)", re.I)


@dataclass
class Version:
    session: str
    wef: date
    groups_url: str
    faculty_url: str | None
    rooms_url: str | None


def parse_versions(html: str, page_url: str) -> list[Version]:
    """Every published timetable version on the page (newest usually first). Special lists (Minor degree, Ph.D. only) are skipped."""
    soup = BeautifulSoup(html, "lxml")
    out = []
    for b in soup.find_all("b"):
        m = _WEF.search(b.get_text(" ", strip=True))
        if not m or re.search(r"minor|ph\.?d\.? only", b.get_text(), re.I):
            continue
        try:
            wef = date(int(m.group(4)), int(m.group(3)), int(m.group(2)))
        except ValueError:
            continue
        links = {}
        for a in (b.parent.find_all("a") if b.parent else []):
            label = a.get_text(" ", strip=True).lower()
            href = urljoin(page_url, a.get("href", ""))
            if "student" in label or "ug" in label:
                links["groups"] = href
            elif "faculty" in label:
                links["faculty"] = href
            elif "room" in label:
                links["rooms"] = href
        if "groups" in links:
            out.append(Version(m.group(1).strip(), wef, links["groups"], links.get("faculty"), links.get("rooms")))
    return out


def newest(versions: list[Version]) -> Version | None:
    return max(versions, key=lambda v: v.wef) if versions else None


# ====================================================================== the students file (FET "groups, days horizontal")
@dataclass
class Slot:
    day: int
    start: str
    end: str
    subject: str                      # as printed, e.g. "CA T", "OS LAB", "TA Lab P"
    teacher: str                      # as printed, e.g. "Pf. Harmanpreet Kaur (HPK)"
    room: str
    groups: list[str]                 # who the slot is for ("D3 CS A1", ...) ; the table's own name for a whole-class slot
    whole: bool                       # True: a plain cell, for everyone in the table's group


_T = r"(\d{1,2})[:.](\d{2})\s*([AaPp][Mm])?"
_TIME_LABEL = re.compile(rf"^\s*{_T}\s*(?:[-–]\s*{_T})?\s*(?:\(.*\))?\s*$")


def _hhmm(s: str) -> tuple[str, str | None] | None:
    """A time label in any of the forms the files use: '08:30-09:30' (both ends), '08:30' (start only), '8.30 AM (1ST)' (12-hour clock with the period name),
    '01:30' (an afternoon time printed without AM/PM). Returns ('08:30', '09:30') or ('08:30', None) when only the start is given."""
    m = _TIME_LABEL.match(s)
    if not m:
        return None

    def at(h: str, mi: str, ap: str | None) -> str:
        n = int(h)
        if ap:
            n = n % 12 + (12 if ap.lower() == "pm" else 0)
        elif 1 <= n <= 7:
            n += 12                                              # classes never start before 8, so 01:30 is the afternoon
        return f"{n:02d}:{mi}"
    start = at(m.group(1), m.group(2), m.group(3))
    return start, (at(m.group(4), m.group(5), m.group(6)) if m.group(4) else None)


def _fill_ends(rows: list[tuple[str, str | None]]) -> list[tuple[str, str]]:
    """A row that has no end time ends where the next one starts; the last one is as long as the one before it (one hour when there is only one)."""
    def minutes(t: str) -> int:
        return int(t[:2]) * 60 + int(t[3:])

    def hhmm(n: int) -> str:
        return f"{n // 60:02d}:{n % 60:02d}"
    out = []
    for i, (start, end) in enumerate(rows):
        if end is None:
            if i + 1 < len(rows):
                end = rows[i + 1][0]
            else:
                step = minutes(rows[i][0]) - minutes(rows[i - 1][0]) if i else 60
                end = hhmm(minutes(start) + (step if step > 0 else 60))
        out.append((start, end))
    return out


_ONE_GROUP = r"D\d(?:[\s_]*[A-Za-z]+?)?[\s_]*[A-Z](?:\d+(?:_\d+)?)?"                    # "D3 CS A1" (FET 6 files), "D2IT_A1" (FET 7 files), "D2A" (no branch code)
_GROUP_LIST = re.compile(rf"^{_ONE_GROUP}(\s*,\s*{_ONE_GROUP})*$")
_TEACHER_LIKE = re.compile(r"^(Dr|Pf|Prof|Mr|Mrs|Ms|Er|Sh|Smt)\b", re.I)
_INITIALS = re.compile(r"^[A-Z]{2,4}$")                                   # a teacher written as initials only ("KSK")
_REPEATED = re.compile(r"^(\S.*?)\s+\1(?:[.\s]+|$)(.*)$")


def _activity(lines: list[str]) -> tuple[str, str, str]:
    """(subject, teacher, room) from the lines of a plain cell. FET sometimes prints the activity twice ('MJP PRJ MJP PRJ. Dr. A, Dr. B') or leaves the teacher out."""
    first, rest = lines[0], lines[1:]
    m = _REPEATED.match(first)
    if m:
        first, extra = m.group(1).strip(), m.group(2).strip()
        rest = ([extra] if extra else []) + rest
    words = first.split()
    if len(words) > 2 and words[-1] == words[0]:
        first = " ".join(words[:-1])                                 # "OE-II (ERP, EVS, EWASTE) OE-II"
    teacher = room = ""
    if len(rest) >= 2:                                           # FET prints subject, teacher, room in that order
        teacher, room = rest[0], rest[1]
    elif rest:                                                   # one extra line: a teacher or a room, by how it looks
        if _TEACHER_LIKE.match(rest[0]) or _INITIALS.match(rest[0]):
            teacher = rest[0]
        else:
            room = rest[0]
    if teacher.count("Dr.") + teacher.count("Pf.") > 2:             # a whole panel (project guides): not one teacher
        teacher = ""
    return first, teacher, room


def _table_name(table) -> str | None:
    """The group a FET table is for: FET 6 writes it in the header's wide cell, FET 7 in the caption."""
    if not table.find("caption") or not table.find("thead"):
        return None
    head = table.find("thead").find("th", attrs={"colspan": True})
    if head:
        return head.get_text(" ", strip=True)
    span = table.find("caption").find("span", class_="name")
    return span.get_text(" ", strip=True) if span else None


def parse_groups_file(html: str) -> dict:
    """{"generated": "...", "groups": {"D3 CS A": [Slot, ...], ...}}"""
    soup = BeautifulSoup(html, "lxml")
    groups: dict[str, list[Slot]] = {}
    for table in soup.find_all("table"):
        name = _table_name(table)
        if not name:
            continue
        slots: list[Slot] = []
        body = table.find("tbody")
        rows = []
        for tr in (body.find_all("tr", recursive=False) if body else []):
            th = tr.find("th", class_="yAxis")
            t = _hhmm(th.get_text(" ", strip=True)) if th else None
            if t:
                rows.append((tr, t))
        ends = _fill_ends([t for _, t in rows])
        for (tr, _), times in zip(rows, ends):
            for day, td in enumerate(tr.find_all("td", recursive=False)):
                inner = td.find("table", class_="detailed")
                if inner:
                    rows = [[c.get_text(" ", strip=True) for c in r.find_all("td")] for r in inner.find_all("tr")]
                    if len(rows) < 4:
                        continue
                    for who, subj, teach, room in zip(*rows[:4]):
                        if subj in ("---", "-x-", ""):
                            continue
                        slots.append(Slot(day, times[0], times[1], subj, teach, room, [g.strip() for g in who.split(",") if g.strip()], False))
                else:
                    lines = [d.get_text(" ", strip=True) for d in td.find_all("div", recursive=False)] or [s.strip() for s in td.stripped_strings]
                    lines = [ln for ln in lines if ln]
                    if not lines or lines[0] in ("---", "-x-"):     # "-x-" is FET's marker for a break / free period
                        continue
                    if _GROUP_LIST.match(lines[0]):                 # a slot shared by several sections starts with the list of them
                        lines = lines[1:]
                        if not lines:
                            continue
                    subj, teacher, room = _activity(lines)
                    slots.append(Slot(day, times[0], times[1], subj, teacher, room, [name], True))
        groups[name] = slots
    gen = re.search(r"generated with FET ([\d.]+) on ([^<]+?)\s*<", html, re.I)
    return {"generated": f"FET {gen.group(1)}, {gen.group(2).strip()}" if gen else "", "groups": groups}


# ====================================================================== turning slots into timetable entries
_TOKEN = re.compile(r"\s+(T|L|P|L\+P|L\+T|T\+P|L\+T\+P|E\(T\)|E\(L\)|E\(P\))$")


def clean_subject(raw: str) -> tuple[str, str]:
    """('CA T') -> ('CA', 'lecture'); ('TA Lab P') -> ('TA Lab', 'lab'); ('DAAA E(T)') -> ('DAAA (Elective)', 'lecture')."""
    s = " ".join(raw.split())
    half = len(s.split()) // 2
    if half and len(s.split()) % 2 == 0 and s.split()[:half] == s.split()[half:]:
        s = " ".join(s.split()[:half])                                 # "MC MC" is just "MC"
    m = _TOKEN.search(s)
    token = m.group(1) if m else ""
    if m:
        s = s[: m.start()].strip()
    if token.startswith("E"):
        s = f"{s} (Elective)"
    lab = token in ("P", "E(P)") or bool(re.search(r"(?<![A-Za-z])lab(?![A-Za-z])", s, re.I))      # "SEMINAR_LAB" and "OS LAB" alike
    return s or raw.strip(), "lab" if lab else "lecture"


_GROUP = re.compile(r"^D(\d)(?:[\s_]*([A-Za-z]+?))?[\s_]*([A-Z])((?:\d+(?:_\d+)?)?)$")


def parse_group(label: str):
    """'D3 CS A1' -> (3, 'CS', 'A', '1');  'D2IT_B' -> (2, 'IT', 'B', '');  'D2A' -> (2, '', 'A', '');  'M1 Automatic Group' -> None."""
    m = _GROUP.match(label.strip())
    return (int(m.group(1)), (m.group(2) or "").upper(), m.group(3), m.group(4)) if m else None


def _file_codes(parsed: dict, fold: bool = True) -> Counter:
    """The branch codes used in a file's group names, with how many tables use each (names with no code are not counted). With fold, a year with
    no sections ('D4IT', read as code 'I' + section 'T') does not count as a code of its own: one that is only the start of a longer code is
    folded into it. (Used to learn the code of a department that has none configured.)"""
    counts = Counter(k[1] for name in parsed["groups"] if (k := parse_group(name)) and k[1])
    if fold:
        for c in [c for c in counts if len(c) == 1 and any(o != c and o.startswith(c) for o in counts)]:
            counts[next(o for o in counts if o != c and o.startswith(c))] += counts.pop(c)
    return counts


def _year_table(parsed: dict, year: int, code: str) -> str | None:
    """A table for a whole year that has no sections ('D4IT'): every section of that year uses it."""
    rx = re.compile(rf"^D{int(year)}[\s_]*{re.escape(code)}$", re.I)
    return next((name for name in parsed["groups"] if rx.match(name.strip())), None)


def class_label(parsed: dict, year: int, branch: str, section: str, dept: str | None = None) -> str | None:
    """The file's name for a whole class ('D3 CS C'), even when the file (first year) only has tables for its lab batches ('D1 CS C1')."""
    codes = _codes_for(parsed, branch, dept)
    if not codes:
        return None
    for name in parsed["groups"]:
        k = parse_group(name)
        if k and k[0] == int(year) and k[1] in codes and k[2] == (section or "").upper():
            return name[: len(name) - len(k[3])] if k[3] else name
    return next((t for c in codes if c and (t := _year_table(parsed, year, c))), None)


def find_group(parsed: dict, year: int, branch: str, section: str, digits: str = "", dept: str | None = None) -> str | None:
    """The name this file uses for a class ('D3 CS C' in one department's file, 'D3IT_C' in another's), or None when the file has no such class."""
    codes = _codes_for(parsed, branch, dept)
    if not codes:
        return None
    for name in parsed["groups"]:
        if (k := parse_group(name)) and k[0] == int(year) and k[1] in codes and k[2] == (section or "").upper() and k[3] == digits:
            return name
    return None if digits else next((t for c in codes if c and (t := _year_table(parsed, year, c))), None)


def dept_for_branch(department_branch: str) -> str | None:
    """'Computer Science and Engineering' / 'cse' -> 'CSE'; a branch the college sites are not set up for -> None."""
    b = " ".join((department_branch or "").upper().split())
    return next((key for key, dep in DEPARTMENTS.items() if b == key or b in dep["branches"]), None)


def _codes_for(parsed: dict, branch: str, dept: str | None = None) -> set[str] | None:
    """The branch codes under which this student's class can appear in the file. The department's configured code when the file uses it.
    When the caller says which department the file belongs to, the file's most used code stands in for an unconfigured department (new
    departments need no setup), and tables that carry no code at all are taken to be the department's own. A student of any other department,
    or a caller who does not say whose file it is (and no configured code in it), gets None."""
    own = dept_for_branch(branch)
    if own is None or (dept is not None and own != dept):
        return None
    want = ((DEPARTMENTS.get(own) or {}).get("code") or "").upper()
    if want and want in _file_codes(parsed, fold=False):               # the configured code is used as it stands ('CE' is not 'CEM', the mandatory-course groups)
        return {want, ""} if dept is not None else {want}
    if dept is None:
        return None
    counts = _file_codes(parsed)
    return {counts.most_common(1)[0][0] if counts else "", ""}


def branch_code(department_branch: str) -> str | None:
    """The configured code of a branch (None for a branch whose code is learned from its file)."""
    return (DEPARTMENTS.get(dept_for_branch(department_branch)) or {}).get("code")


def batch_of(subsection: str | None, section: str) -> str:
    """The lab batch inside a section, as the timetable files write it after the section letter: 'A1' -> '1', 'a2' -> '2', 'A1_2' (a half batch) -> '1_2'."""
    rest = re.sub(r"[\s-]+", "_", (subsection or "").strip().upper())
    if section and rest.startswith(section.upper()):
        rest = rest[len(section):]
    m = re.match(r"^_?(\d+(?:_\d+)?)", rest)
    return m.group(1) if m else ""


def entries_for_student(parsed: dict, year: int, branch: str, section: str, subsection: str | None, dept: str | None = None) -> list[dict]:
    """The weekly timetable of one student: whole-class slots from the section's table + the lab batch columns that list their batch."""
    digits = batch_of(subsection, section)
    sec = find_group(parsed, year, branch, section, dept=dept)
    # a lab batch is named after its section ("D3 CS A" + "1"); from the second year on it only appears inside the cells, not as a table of its own
    sub = (sec + digits if sec else find_group(parsed, year, branch, section, digits, dept=dept)) if digits else None
    if not sec and not sub:
        return []
    mine = {sub} if sub else set()
    if sub and "_" in digits:                                      # a half batch ("A1_2") also belongs to its batch ("A1")
        mine.add(sub[: len(sub) - len(digits)] + digits.split("_")[0])
    got: dict[tuple, dict] = {}
    for table_name in (sec, sub):
        for s in parsed["groups"].get(table_name or "", []):
            if s.whole or any(g in mine for g in s.groups):
                subject, kind = clean_subject(s.subject)
                got.setdefault((s.day, s.start), {"day": s.day, "start": s.start, "end": s.end, "subject": subject, "kind": kind,
                                                  "room": s.room or None, "teacher_name": s.teacher or None, "class_label": None})
    return sorted(got.values(), key=lambda e: (e["day"], e["start"]))


# ====================================================================== teachers
_TITLES = {"dr", "pf", "prof", "professor", "er", "mr", "mrs", "ms", "sh", "smt", "s", "ar"}


def name_tokens(raw: str) -> list[str]:
    s = re.sub(r"\(.*?\)", " ", raw or "")
    toks = [t for t in re.split(r"[^a-zA-Z]+", s.lower()) if t]
    return [t for t in toks if t not in _TITLES]


def match_teacher(raw: str, people: list[tuple[int, str]]) -> int | None:
    """Our teacher whose name matches the printed one ('Pf. Harmanpreet Kaur (HPK)'), by first-and-last-name words. None when unsure or ambiguous."""
    want = set(name_tokens(raw))
    if len(want) < 2:
        return None
    sets = [(uid, set(name_tokens(name))) for uid, name in people]
    exact = [uid for uid, t in sets if t == want]
    if exact:                                                                  # the same words: that is the person
        return exact[0] if len(exact) == 1 else None
    close = [uid for uid, t in sets if len(t) >= 2 and (t <= want or want <= t)]      # one name is the other plus a middle / extra word
    return close[0] if len(close) == 1 else None


def _compress(labels: list[str]) -> str:
    """['D3 CS A1', 'D3 CS B1', 'D3 CS A2'] -> 'D3 CS A1, B1, A2' (shared prefix once), cut to fit the 80 character field."""
    out, prefix = [], None
    for lab in labels:
        g = parse_group(lab)
        pre = f"D{g[0]} {g[1]}" if g else None
        out.append(lab.replace(pre + " ", "") if prefix == pre and pre else lab)
        prefix = pre
    text = ", ".join(out)
    return text if len(text) <= 80 else text[:77] + "..."


def split_teachers(raw: str) -> list[str]:
    """'Pf. Jasmine Kaur (JK), Pf. Kuljit Kaur (KK)' -> two names."""
    return [t.strip() for t in re.split(r",\s*(?=(?:Dr|Pf|Prof|Mr|Mrs|Ms|Er|Sh|Smt)\b)", raw) if t.strip()]


def entries_by_teacher(parsed: dict) -> dict[str, list[dict]]:
    """Invert the groups file: for each printed teacher name, their weekly slots with the classes they teach then."""
    merged: dict[tuple, dict] = {}
    for table_name, slots in parsed["groups"].items():
        for s in slots:
            if not s.teacher or s.teacher == "---":
                continue
            subject, kind = clean_subject(s.subject)
            for who in split_teachers(s.teacher):                       # a slot taught by two people is on both their timetables
                key = (who, s.day, s.start, subject, s.room)
                e = merged.setdefault(key, {"day": s.day, "start": s.start, "end": s.end, "subject": subject, "kind": kind, "room": s.room or None, "teacher_name": None, "labels": []})
                for g in s.groups:
                    if g not in e["labels"]:
                        e["labels"].append(g)
    out: dict[str, list[dict]] = {}
    for (teacher, *_), e in merged.items():
        e["class_label"] = _compress(e.pop("labels"))
        out.setdefault(teacher, []).append(e)
    for v in out.values():
        v.sort(key=lambda e: (e["day"], e["start"]))
    return out


_SHARED: "PoliteClient | None" = None


def shared_client() -> "PoliteClient":
    """One client for the whole app, so the site's crawl delay holds across the timetable page, the timetable file and the syllabus PDF."""
    global _SHARED
    if _SHARED is None:
        _SHARED = PoliteClient()
    return _SHARED


def fetch_latest(dept: str = "CSE", client: PoliteClient | None = None) -> dict:
    """Read the department's Time Tables page and the newest students file. Returns everything an import needs."""
    cfg = DEPARTMENTS[dept]
    client = client or shared_client()
    if cfg.get("page"):                                    # the address we were given and have checked by hand: quickest
        try:
            return _fetch_known(dept, cfg, client)
        except FetchError:
            pass                                           # the page moved or changed: ask the finder instead
    return _fetch_found(dept, cfg, client)


def _fetch_known(dept: str, cfg: dict, client) -> dict:
    page_url = cfg["site"] + cfg["page"]
    version = newest(parse_versions(client.get(page_url), page_url))
    if not version:
        raise FetchError("Could not find any timetable on the department's Time Tables page. The page may have changed.")
    html = client.get(version.groups_url)
    parsed = parse_groups_file(html)
    if not parsed["groups"]:
        raise FetchError("The timetable file was empty or in a layout we do not recognise.")
    return {"dept": dept, "session": version.session, "wef": version.wef.isoformat(), "url": version.groups_url, "html": html, "parsed": parsed}


def _fetch_found(dept: str, cfg: dict, client) -> dict:
    """Find the timetable with the trained finder (no address needed except the department's own site)."""
    from . import finder
    notes: list[str] = []
    tt = finder.find_timetable(cfg["site"] + "/", client, notes=notes)
    if not tt:
        raise FetchError("Could not find the timetable on the department's website. " + (notes[-1] if notes else ""))
    parsed = parse_groups_file(tt["html"])
    if not parsed["groups"]:
        raise FetchError("The timetable file was found but is in a layout we do not recognise.")
    return {"dept": dept, "session": tt["session"] or "Current", "wef": (tt["wef"] or date.today()).isoformat(), "url": tt["url"], "html": tt["html"], "parsed": parsed}
