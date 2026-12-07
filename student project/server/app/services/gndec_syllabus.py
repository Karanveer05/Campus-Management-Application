"""Course syllabus from the college's published scheme-and-syllabus PDF (GNDEC, B.Tech. CSE).

The PDF has one block per course: "Course Code: / Course Title: / L: T: P: / Credits: / Semester:", then a list of course outcomes,
"Unit-N Title  NN(L) hrs" followed by the topics, a list of experiments, books and online material.
"""
import hashlib
import re

from . import gndec

SOURCES = {"CSE": ["https://cse.gndec.ac.in/sites/default/files/Syllabus_2024.pdf",
                   "https://cse.gndec.ac.in/sites/default/files/%5B4%5D%20%20Syllabus%20B.Tech_.%20%282018%20batch%20onwards%29%20kk%20Updated%20COs%20-.pdf"]}

_HEADER = re.compile(r"Guru Nanak Dev Engineering College, Ludhiana\s*\nAn Autonomous College under UGC Act 1956\s*\nB\.Tech\. \([A-Za-z ]+\), Scheme\s*-\s*\d{4}\s*\nPage \d+ of \d+\s*\n")
_UNIT = re.compile(r"^[ \t]*Unit[- ]*(\d+)[ \t]*(.*?)[ \t]*(?:(\d+)[ \t]*\(?[LTP]?\)?[ \t]*hrs?\.?)?[ \t]*$", re.I | re.M)
_END = re.compile(r"^\s*(Laboratory Work|Text Books?|Reference Books?|Online Learning Materials|Supplementary SWAYAM|Part-[AB]\b)", re.I | re.M)


def pdf_text(data: bytes) -> str:
    import pymupdf
    with pymupdf.open(stream=data, filetype="pdf") as d:
        return "\n".join(p.get_text() for p in d)


def split_topics(text: str) -> list[str]:
    """'Bisection Method, Newton Raphson (a, b), Simpson' -> separate topics (commas inside brackets stay)."""
    text = re.sub(r"\s+", " ", text.replace("-\n", "-")).strip().rstrip(".")
    out, depth, cur = [], 0, ""
    for ch in text:
        depth += ch in "([" ; depth -= ch in ")]"
        if ch in ",;" and depth <= 0:
            if cur.strip():
                out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return [t for t in out if len(t) > 1]


def _field(rx: str, block: str):
    m = re.search(rx, block)
    return m.group(1).strip() if m else None


def _units(block: str) -> list[dict]:
    start = re.search(r"^\s*Contents\s*$", block, re.M)
    body = block[start.end():] if start else block
    stop = re.search(r"^\s*Laboratory Work|^\s*Text Books?\b", body, re.M | re.I)
    body = body[:stop.start()] if stop else body
    marks = list(re.finditer(r"^[ \t]*Unit[- ]*(\d+)[ \t]*(.*)$", body, re.M | re.I))
    units = []
    for i, m in enumerate(marks):
        chunk = body[m.end():marks[i + 1].start()] if i + 1 < len(marks) else body[m.end():]
        head = m.group(2)
        hours = re.search(r"(\d+)\s*\(?[LTP]?\)?\s*hrs", head + "\n" + chunk[:400], re.I)
        title = re.sub(r"\s*\d+\s*\(?[LTP]?\)?\s*hrs\.?\s*$", "", head).strip()
        if not title:                                              # title on its own line
            nxt = chunk.strip().splitlines()[0] if chunk.strip() else ""
            title = nxt.strip()
        chunk = re.sub(r"^.*?\d+\s*\(?[LTP]?\)?\s*hrs\.?[ \t]*\n", "", chunk, count=1, flags=re.S | re.I) if hours and not re.search(r"\d\s*\(?[LTP]?\)?\s*hrs", head, re.I) else chunk
        chunk = re.sub(r"^\s*Part-[AB]\s*$", "", chunk, flags=re.M | re.I)
        topics = split_topics(chunk)
        units.append({"no": int(m.group(1)), "title": re.sub(r"\s+", " ", title), "hours": int(hours.group(1)) if hours else None, "topics": topics, "text": re.sub(r"\s+", " ", chunk).strip()})
    return units


def _numbered(block: str, head: str, stops: str) -> list[str]:
    m = re.search(head, block, re.M | re.I)
    if not m:
        return []
    rest = block[m.end():]
    e = re.search(stops, rest, re.M | re.I)
    rest = rest[:e.start()] if e else rest
    items = re.split(r"^\s*(\d{1,2})\s*$", rest, flags=re.M)
    return [re.sub(r"\s+", " ", items[i + 1]).strip() for i in range(1, len(items) - 1, 2) if items[i + 1].strip()]


def _items(block: str, head: str, stop: str, limit: int = 10) -> list[str]:
    """The numbered entries under a heading ("Text Books", "Reference Books") up to the next heading."""
    m = re.search(head, block, re.M | re.I)
    if not m:
        return []
    rest = block[m.end():]
    e = re.search(stop, rest, re.M | re.I)
    rest = rest[:e.start()] if e else rest
    return [re.sub(r"\s+", " ", b).strip() for b in re.split(r"^\s*\d{1,2}\.\s+", rest, flags=re.M) if b.strip()][:limit]


def _books(block: str) -> list[str]:
    return _items(block, r"^\s*Text Books?\s*$", r"^\s*(Reference Books?|E-?Books|Online Learning|Supplementary)", 8)


def _reference(block: str) -> list[str]:
    return _items(block, r"^\s*Reference Books?\s*$", r"^\s*(E-?Books|Online Learning|Supplementary)", 8)


def _online(block: str) -> list[str]:
    """The web addresses under "Online Learning Materials" (or "E-Books and Online learning material"), with addresses that were broken over two lines joined."""
    m = re.search(r"^\s*(Online Learning Materials?|E-?Books and Online learning material)\s*$", block, re.M | re.I)
    if not m:
        return []
    rest = block[m.end():]
    e = re.search(r"^\s*Supplementary", rest, re.M | re.I)
    lines = [ln.strip() for ln in (rest[:e.start()] if e else rest).splitlines()]
    urls, i = [], 0
    while i < len(lines):
        found = re.search(r"https?://\S+", lines[i])
        if found:
            url = found.group(0)
            while i + 1 < len(lines) and lines[i + 1] and not re.match(r"(Accessed|\d{1,2}\.\s|https?://|Supplementary)", lines[i + 1]) and " " not in lines[i + 1].split("Accessed")[0].strip():
                i += 1
                url += lines[i].split("Accessed")[0].strip()
            urls.append(re.sub(r"[\u2016\u2020\u2021\s]+$", "", url).rstrip(".,;)"))
        i += 1
    return list(dict.fromkeys(urls))[:15]


def parse_syllabus(text: str) -> list[dict]:
    """Every course in the document: code, title, semester, credits, L-T-P, units with topics, experiments, outcomes, books."""
    text = _HEADER.sub("", text)
    scheme = _field(r"Scheme\s*-\s*(\d{4})", text) or ""
    out = []
    for block in re.split(r"(?=^Course Code:)", text, flags=re.M)[1:]:
        code, title = _field(r"Course Code:\s*(\S+)", block), _field(r"Course Title:\s*(.+)", block)
        sem = _field(r"Semester:\s*(\d)", block)
        if not (code and title and sem):
            continue
        ltp = re.search(r"L:\s*(\d)\s*T:\s*(\d)\s*P:\s*(\d)", block)
        kind = _field(r"Theory\s*/\s*Practical\s*/?\s*(?:Integrated)?\s*:\s*(\w+)", block) or _field(r"Integrated\s*:\s*(\w+)", block)
        books = _books(block)
        out.append({"code": code, "title": re.sub(r"\s+", " ", title), "semester": int(sem), "credits": _field(r"Credits:\s*([\d.]+)", block),
                    "l": int(ltp.group(1)) if ltp else 0, "t": int(ltp.group(2)) if ltp else 0, "p": int(ltp.group(3)) if ltp else 0,
                    "kind": (kind or ("Practical" if ltp and ltp.group(1) == "0" else "Theory")).title(),
                    "course_type": _field(r"Course Type:\s*(.+)", block), "scheme": scheme,
                    "outcomes": _numbered(block, r"^\s*Course Outcomes\s*$", r"^\s*Contents\s*$"),
                    "units": _units(block),
                    "experiments": _numbered(block, r"^\s*Experiment Title\s*$", r"^\s*(Text Books?|Reference Books?|Online Learning)"),
                    "books": books, "reference": _reference(block), "online": _online(block)})
    return out


# ---------------------------------------------------------------------------------- the older layout (Scheme 2018 and onwards)
_PAGE = re.compile(r"^\s*(Scheme and Syllabus of B\.Tech\..*|Department of Computer Science and Engineering|\d{1,3})\s*$", re.M)


def _field2(label: str, block: str):
    m = re.search(label + r"\s*:[ \t]*\n?\s*(.+)", block)
    return m.group(1).strip() if m else None


def _units_old(block: str) -> list[dict]:
    m = re.search(r"Detailed Contents\s*:?", block, re.I)
    body = block[m.end():] if m else ""
    stop = re.search(r"^\s*(Text Books?|Reference Books?|E-Books|Online learning|List of (?:Experiments|Practicals))", body, re.M | re.I)
    body = _PAGE.sub("", body[:stop.start()] if stop else body)
    body = re.sub(r"^\s*Part[- ]?[AB]\s*$", "", body, flags=re.M | re.I)
    parts = re.split(r"\[\s*(\d+)\s*hours?\s*\]", body, flags=re.I)             # text, hours, text, hours, ..., trailing text
    units = []
    for i in range(0, len(parts) - 1, 2):
        text = re.sub(r"\s+", " ", parts[i]).strip()
        if not text:
            continue
        head, _, rest = text.partition(":")
        title, topic_text = (head.strip(), rest.strip()) if rest and len(head) <= 70 else (" ".join(text.split()[:6]), text)
        units.append({"no": len(units) + 1, "title": title, "hours": int(parts[i + 1]), "topics": split_topics(topic_text), "text": topic_text})
    if not units:
        text = re.sub(r"\s+", " ", body).strip()
        if len(text) > 40:
            units = [{"no": 1, "title": "Course contents", "hours": None, "topics": split_topics(text), "text": text}]
    return units


def parse_old_layout(text: str) -> list[dict]:
    out = []
    for block in re.split(r"(?=^[ \t-]*Subject Code\s*:)", text, flags=re.M)[1:]:
        code, title, sem = _field2(r"Subject Code", block), _field2(r"Subject Name", block), _field(r"Semester:\s*(\d)", block)
        if not (code and title and sem):
            continue
        code = re.sub(r"[\s-]+", "", code.lstrip("- ")) if " " in code.strip("- ") else code.strip("- ")
        ltp = re.search(r"L:\s*(\d)\s*T:\s*(\d)\s*P:\s*(\d)", block)
        kind = _field(r"Theory\s*/\s*Practical\s*:\s*(\w+)", block)
        out.append({"code": code, "title": re.sub(r"\s+", " ", title), "semester": int(sem), "credits": _field(r"Credits:\s*([\d.]+)", block),
                    "l": int(ltp.group(1)) if ltp else 0, "t": int(ltp.group(2)) if ltp else 0, "p": int(ltp.group(3)) if ltp else 0,
                    "kind": (kind or "Theory").title(), "course_type": _field(r"(?:Elective|Course) Status\s*:\s*(\w+)", block), "scheme": "2018",
                    "outcomes": [re.sub(r"\s+", " ", o).strip() for o in re.findall(r"^CO\d\s+(.+?)(?=^CO\d|\n[ \t]*\n|Detailed Contents)", block, re.M | re.S)][:10],
                    "units": _units_old(block), "experiments": [], "books": _books(block), "reference": _reference(block), "online": _online(block)})
    return out


def parse_any(text: str) -> list[dict]:
    """Courses from either layout of the college's syllabus files."""
    return parse_syllabus(text) + parse_old_layout(text)


# ---------------------------------------------------------------------------------- finding the files on the college website
_SKIP = re.compile(r"mandatory|mse|day\s*wise|minor|mentoring|diploma|ph\.?d|honou?r", re.I)
BTECH_PAGE = {"CSE": "https://cse.gndec.ac.in/?q=node/16"}


def discover_sources(dept: str, client: "gndec.PoliteClient | None" = None) -> list[str]:
    """The syllabus PDFs listed on the department's B.Tech page, newest scheme first. Falls back to the known list when the page cannot be read."""
    page = BTECH_PAGE.get(dept)
    if not page:
        return list(SOURCES.get(dept, []))
    try:
        from bs4 import BeautifulSoup
        from urllib.parse import urljoin
        html = (client or gndec.shared_client()).get(page)
        found = []
        for a in BeautifulSoup(html, "lxml").find_all("a", href=True):
            label = a.get_text(" ", strip=True)
            if a["href"].lower().endswith(".pdf") and re.search(r"syllabus", label, re.I) and not _SKIP.search(label + a["href"]) and "scheme" in label.lower():
                year = re.search(r"Scheme\s*(\d{4})", label, re.I)
                found.append((-(int(year.group(1)) if year else 0), urljoin(page, a["href"])))
        urls = [u for _, u in sorted(dict.fromkeys(found))]
        return urls or list(SOURCES.get(dept, []))
    except gndec.FetchError:
        raise
    except Exception:
        return list(SOURCES.get(dept, []))


def fetch_syllabus(dept: str, client: "gndec.PoliteClient | None" = None) -> dict:
    """Download the department's syllabus PDFs (politely) and read the courses. A course that appears in a newer scheme wins.
    The addresses come from the pages we were given and checked by hand (CSE); for any other department, or if those pages stop working,
    from the trained finder."""
    client = client or gndec.shared_client()
    blobs: list[tuple[str, bytes]] = []
    if dept in BTECH_PAGE:
        try:
            for url in discover_sources(dept, client):
                blobs.append((url, client.get_bytes(url)))
        except gndec.FetchError:
            blobs = []
    if not blobs:
        from . import finder
        found = finder.find_syllabus(gndec.DEPARTMENTS[dept]["site"] + "/", client)
        blobs = [(f["url"], f["data"]) for f in found["files"] if f["confirmed"]]
        if not blobs:
            raise gndec.FetchError("No syllabus file could be found on the department's website.")
    courses, digest, urls, seen = [], hashlib.sha256(), [], set()
    for url, data in blobs:
        digest.update(data)
        urls.append(url)
        try:
            text = pdf_text(data)
            found_courses = parse_any(text) if len(text) > 2000 else []      # a scanned file has no text: skipped
        except Exception as e:                                              # a damaged or changed PDF must not crash the app
            raise gndec.FetchError(f"The syllabus file could not be read ({e.__class__.__name__})")
        for c in found_courses:
            if c["code"] not in seen:
                seen.add(c["code"])
                courses.append(c)
    if not courses:
        raise gndec.FetchError(f"Found {len(urls)} syllabus file{'s' if len(urls) != 1 else ''} on the department's website, but their layout is not one the reader understands yet.")
    return {"dept": dept, "url": urls[0], "urls": urls, "hash": digest.hexdigest(), "courses": courses}
