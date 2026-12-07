"""Search the GNDEC e-library (Knimbus) for the books named in a syllabus. The catalogue search is public; opening a book may ask for the college login."""
import re
import time

import httpx

BASE = "https://gndec.knimbus.com"
TYPES = {"12": "E-book", "11": "Article", "14": "Course", "13": "Thesis"}
_cache: dict[str, tuple[float, list[dict]]] = {}


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2}


def _norm(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9+]+", s.lower()))


def book_title(entry: str) -> str:
    """'Author, “Title”, 3rd edition, Publisher, 2019.' -> 'Title'"""
    m = re.search(r"[“\"']([^”\"']{4,})[”\"']", entry)
    return (m.group(1) if m else entry).strip()


def _first(attrs: dict, key: str) -> str:
    v = attrs.get(key) or [""]
    return (v[0] if isinstance(v, list) else v) or ""


def search(entry: str, limit: int = 6) -> list[dict]:
    """Matches for one syllabus book entry, best first (e-books before articles)."""
    title = book_title(entry)
    hit = _cache.get(title)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    body = {"searchTermFilter": title, "searchField": "doc_title", "searchedFrom": "searchBar", "category": "none", "filter": ["{}"], "offset": 0, "limit": 10, "facetLimit": 1}
    r = httpx.post(BASE + "/ws/search/getDataFromSearchOrAdvSearch", json=body, timeout=20)
    r.raise_for_status()
    want, nq, out = _words(title), _norm(title), []
    by = _words(entry.replace(title, " ").split(",")[0])          # the author named in the syllabus
    for tab in r.json():
        for d in (tab.get("documentList") or {}).get("doclist") or []:
            a = d.get("docAttrs") or {}
            t = _first(a, "doc_title")
            if not t:
                continue
            nt = _norm(t)
            kind = TYPES.get(_first(a, "source_type_code"), "Resource")
            if kind not in ("E-book", "Course") and nt != nq:             # papers and articles only when the title is exactly the book's
                continue
            overlap = len(want & _words(t)) / max(1, len(want))
            author = "; ".join(a.get("author") or [])[:120]
            same_author = bool(by & _words(author))
            exact = nt == nq or (nt.startswith(nq) and len(nt) - len(nq) <= (25 if same_author else 8))
            if not exact and not (overlap >= 0.6 and same_author):
                continue
            link = _first(a, "fulltext_url") or _first(a, "abstract_url")
            out.append({"title": t, "author": author, "publisher": _first(a, "publisher_source") or _first(a, "publication_name"), "kind": kind, "link": link,
                        "pdf": link.lower().split("?")[0].endswith(".pdf"), "match": "same" if exact or same_author and overlap >= 0.75 else "similar",
                        "score": overlap + (1 if exact else 0) + (0.5 if same_author else 0) + (0.2 if kind == "E-book" else 0)})
    out.sort(key=lambda x: -x.pop("score"))
    out = out[:limit]
    _cache[title] = (time.time(), out)
    return out
