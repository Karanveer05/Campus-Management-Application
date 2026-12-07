"""Books named in the syllabus: list them per subject, and fetch the ones that are free to copy.

What is and is not fetched
  * Textbooks and reference books named in a syllabus (Cormen, Horowitz...) are commercial books. They are LISTED, never downloaded: a teacher adds a licensed
    copy, or a student adds their own.
  * "Online learning material" links are used only when the link is a PDF on a source that is open by nature (MIT OpenCourseWare, NPTEL, open textbook
    publishers, arXiv, the college's own site). Videos, course pages and PDFs on other sites stay links the student opens at the source.
The list of open sources is OPEN_HOSTS; add a host there (or in the OPEN_BOOK_HOSTS setting, comma separated) only when its material is free to copy.
"""
import logging
import os
import re
from urllib.parse import quote, unquote, urlparse

import httpx

from sqlalchemy import select

from ..database import SessionLocal
from ..models import Book, CurriculumSubject
from . import books as bookslib
from . import gndec

log = logging.getLogger("campus365.books")
OPEN_HOSTS = ("ocw.mit.edu", "nptel.ac.in", "openmathbooks.org", "openstax.org", "arxiv.org", "gndec.ac.in", "libretexts.org", "opentextbc.ca", "cnx.org", "oercommons.org")
OPEN_HOSTS = OPEN_HOSTS + tuple(h.strip().lower() for h in os.getenv("OPEN_BOOK_HOSTS", "").split(",") if h.strip())
_COURSE = re.compile(r"coursera|classcentral|swayam|nptel\.ac\.in/courses|onlinecourses|edx\.org|udemy|udacity|khanacademy|ocw\.mit\.edu/courses|tutorialspoint|geeksforgeeks|w3schools", re.I)


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def kind_of(url: str) -> str:
    h, path = host_of(url), urlparse(url).path.lower()
    if h in ("youtube.com", "youtu.be", "m.youtube.com"):
        return "video"
    if path.endswith(".pdf"):
        return "pdf"
    return "course" if _COURSE.search(url) else "page"


def is_open(url: str) -> bool:
    """A PDF on a source that is open by nature."""
    h = host_of(url)
    return kind_of(url) == "pdf" and any(h == o or h.endswith("." + o) for o in OPEN_HOSTS)


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", s.lower()) if w not in {"the", "and", "for", "with", "edition", "publications", "press", "university", "pearson", "education"}}


def listed_title(entry: str) -> str:
    """'T. H. Cormen, ... “Introduction to Algorithms”, PHI, 3rd Edition, 2009.' -> 'Introduction to Algorithms'."""
    m = re.search(r"[“\"]([^”\"]{4,160})[”\"]", entry)
    return m.group(1).strip() if m else " ".join(entry.split()[:8])


def in_library(entry: str, titles: list[str]) -> bool:
    want = _words(listed_title(entry))
    return bool(want) and any(len(want & _words(t)) / len(want) >= 0.6 for t in titles)


def summary_for(course: dict, library: list[Book]) -> dict:
    """What the syllabus names for one subject and which of it is already in the library."""
    titles = [b.title for b in library]
    sources = {b.source_url for b in library if b.source_url}
    return {"textbooks": [{"text": t, "title": listed_title(t), "in_library": in_library(t, titles)} for t in course.get("books") or []],
            "reference": [{"text": t, "title": listed_title(t), "in_library": in_library(t, titles)} for t in course.get("reference") or []],
            "online": [{"url": u, "kind": kind_of(u), "host": host_of(u), "open": is_open(u), "in_library": u in sources} for u in course.get("online") or []]}


def fetch_open_books(dept: str, client=None, only_title: str | None = None) -> dict:
    """Download the open PDFs the syllabus links to, add each as a shared book of its subject, read it. Everything else is only counted."""
    import json
    client = client or gndec.PoliteClient(college_only=False, max_bytes=bookslib.MAX_BYTES)
    out = {"links": 0, "open_pdfs": 0, "added": 0, "already": 0, "failed": [], "links_only": 0}
    with SessionLocal() as db:
        have = {b.source_url for b in db.scalars(select(Book).where(Book.dept == dept, Book.source_url != ""))}
        todo: list[tuple[str, str]] = []
        for c in db.scalars(select(CurriculumSubject).where(CurriculumSubject.dept == dept)):
            if only_title and bookslib.subject_key(c.title) != bookslib.subject_key(only_title):
                continue
            for u in json.loads(c.data_json or "{}").get("online") or []:
                out["links"] += 1
                if not is_open(u):
                    out["links_only"] += 1
                elif (c.title, u) not in todo:
                    todo.append((c.title, u))
        out["open_pdfs"] = len(todo)
        for title, url in todo:
            if url in have:
                out["already"] += 1
                continue
            try:
                data = client.get_bytes(url)
                if not data.startswith(b"%PDF"):
                    raise gndec.FetchError("it is not a PDF")
                name = re.sub(r"[_\-+%]+", " ", unquote(urlparse(url).path.rsplit("/", 1)[-1])).replace(".pdf", "").strip().title()[:120] or "Open book"
                b = Book(dept=dept, subject=title, subject_key=bookslib.subject_key(title), title=name, filename=url.rsplit("/", 1)[-1][:200], uploaded_by=None, private=False, source_url=url[:600])
                db.add(b)
                db.commit()
                bookslib.ingest(b.id, data)
                have.add(url)
                out["added"] += 1
            except Exception as e:                                   # one bad link must not stop the rest
                out["failed"].append(f"{host_of(url)}: {e}"[:160])
                log.warning("Open book %s not fetched: %s", url, e)
    return out


# ---------------------------------------------------------------------------------- searching for free books
ARCHIVE = "https://archive.org"
FREE_LICENCE = re.compile(r"creativecommons\.org/(licenses|publicdomain)/|publicdomain", re.I)
ID_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,119}$")


def licence_name(url: str) -> str:
    """'CC BY-NC 4.0' from a Creative Commons address, 'Public domain' for a public-domain mark."""
    m = re.search(r"creativecommons\.org/licenses/([a-z\-]+)/([\d.]+)", url or "", re.I)
    if m:
        return f"CC {m.group(1).upper()} {m.group(2)}"
    return "Public domain" if re.search(r"publicdomain", url or "", re.I) else ""


def search_free(query: str, limit: int = 12, http: httpx.Client | None = None) -> list[dict]:
    """Books on the Internet Archive whose own record says they are openly licensed (Creative Commons or public domain), most downloaded first."""
    words = " ".join(re.findall(r"[A-Za-z0-9]+", query))[:120]
    if len(words) < 3:
        return []
    lic = "mediatype:texts AND (licenseurl:*creativecommons.org* OR licenseurl:*publicdomain*)"
    client = http or httpx.Client(timeout=25, headers={"User-Agent": gndec.USER_AGENT})

    def ask(field: str, rows: int) -> list[dict]:
        params = {"q": f"{lic} AND {field}:({words})", "fl[]": ["identifier", "title", "creator", "licenseurl", "downloads", "year"], "rows": rows, "sort[]": "downloads desc", "output": "json"}
        r = client.get(ARCHIVE + "/advancedsearch.php", params=params)
        r.raise_for_status()
        return r.json()["response"]["docs"]
    try:
        docs = ask("title", limit)
        if len(docs) < limit // 2:                                   # few books with these words in the title: add the ones filed under the subject
            docs += [d for d in ask("subject", limit) if d.get("identifier") not in {x.get("identifier") for x in docs}][:limit - len(docs)]
    finally:
        if http is None:
            client.close()
    out = []
    for d in docs:
        lic = d.get("licenseurl") or ""
        if isinstance(lic, list):
            lic = lic[0] if lic else ""
        if not FREE_LICENCE.search(lic) or not ID_OK.match(d.get("identifier") or ""):
            continue
        creator = d.get("creator") or ""
        out.append({"identifier": d["identifier"], "title": str(d.get("title") or d["identifier"])[:200], "creator": (", ".join(creator) if isinstance(creator, list) else str(creator))[:120],
                    "licence": licence_name(lic), "licence_url": lic, "downloads": d.get("downloads") or 0, "year": d.get("year") or "", "url": f"{ARCHIVE}/details/{d['identifier']}"})
    out.sort(key=lambda r: r['licence'] == 'Public domain')          # Creative Commons first: a 'public domain' mark is only the uploader's word
    return out


def pick_pdf(files: list[dict], max_bytes: int) -> str | None:
    """The name of the PDF to read: the one with a text layer when there is one, never above the size limit."""
    pdfs = [f for f in files if str(f.get("name", "")).lower().endswith(".pdf") and int(f.get("size") or 0) <= max_bytes and not f.get("private")]
    pdfs.sort(key=lambda f: (0 if "text pdf" in str(f.get("format", "")).lower() else 1, -int(f.get("size") or 0)))
    return pdfs[0]["name"] if pdfs else None


def download_free(identifier: str, client=None, http: httpx.Client | None = None) -> tuple[bytes, dict]:
    """Download one openly licensed book from the Internet Archive after checking its record again. Returns (pdf bytes, its metadata)."""
    if not ID_OK.match(identifier):
        raise gndec.FetchError("that is not a book address")
    http = http or httpx.Client(timeout=30, headers={"User-Agent": gndec.USER_AGENT})
    meta = http.get(f"{ARCHIVE}/metadata/{identifier}").json()
    lic = (meta.get("metadata") or {}).get("licenseurl") or ""
    if isinstance(lic, list):
        lic = lic[0] if lic else ""
    if not FREE_LICENCE.search(lic):
        raise gndec.FetchError("its record does not say it is openly licensed")
    name = pick_pdf(meta.get("files") or [], bookslib.MAX_BYTES)
    if not name:
        raise gndec.FetchError("it has no PDF small enough (60 MB is the most)")
    client = client or gndec.PoliteClient(college_only=False, max_bytes=bookslib.MAX_BYTES)
    data = client.get_bytes(f"{ARCHIVE}/download/{identifier}/{quote(name)}")
    if not data.startswith(b"%PDF"):
        raise gndec.FetchError("the file is not a PDF")
    return data, {"licence": licence_name(lic), "name": name, "title": (meta.get("metadata") or {}).get("title") or identifier}


def add_free_book(book_id: int, identifier: str, client=None, http=None) -> None:
    """Background job: download the book the Book row stands for and read it. A failure is written on the row so the person can see why."""
    try:
        data, meta = download_free(identifier, client, http)
    except Exception as e:
        log.warning("Free book %s not fetched: %s", identifier, e)
        with SessionLocal() as db:
            b = db.get(Book, book_id)
            if b:
                b.status, b.note = "failed", f"Could not download it: {e}"[:280]
                db.commit()
        return
    with SessionLocal() as db:
        b = db.get(Book, book_id)
        if b:
            b.filename, b.note = meta["name"][:200], meta["licence"]
            db.commit()
    bookslib.ingest(book_id, data)
    with SessionLocal() as db:                                      # ingest overwrites the note: put the licence back
        b = db.get(Book, book_id)
        if b and b.status == "ready" and meta["licence"] and meta["licence"] not in (b.note or ""):
            b.note = f"{meta['licence']}. {b.note}".strip(". ")[:280]
            db.commit()
