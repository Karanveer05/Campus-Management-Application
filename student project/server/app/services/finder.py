"""Find the timetable and the syllabus on a college department website, without being told the page or file addresses.

How it works
  1. read a page and list its links (text, address, the words around it);
  2. a small text classifier, trained on real college pages (scripts/train_finder.py), scores each link:
        timetable_page | timetable_file | syllabus_file | syllabus_page | other
  3. the best candidates are opened and checked by their CONTENT (a FET timetable whose tables are classes, not teachers or rooms; a syllabus
     with course outcomes and contents, course after course). Only confirmed finds are used.
The classifier only decides what to look at first; the content check decides what is accepted. If the classifier knows nothing about a wording
(a department it never saw), keyword rules and "try every .html file" fallbacks take over, and the content check still decides.
To retrain with more departments see scripts/crawl_gndec.py, label_corpus.py, verify_corpus.py and train_finder.py.
"""
import re
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup

MODEL_PATH = Path(__file__).resolve().parent.parent / "data" / "finder_model.joblib"
LABELS = ["other", "timetable_page", "timetable_file", "syllabus_file", "syllabus_page"]
FILE_EXT = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".jpg", ".jpeg", ".png", ".zip", ".pptx")


def is_file(url: str) -> bool:
    """A downloadable file rather than a page of the site. The timetable files themselves are .html, but live under the uploads folder."""
    path = urlparse(url).path.lower()
    return path.endswith(FILE_EXT) or (path.endswith(".html") and "/files/" in path)


def extract_links(html: str, base: str) -> list[dict]:
    """[{text, url, context}] for every link on the page. `context` is the text of the surrounding list item, row or paragraph."""
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        url = urljoin(base, href)
        text = re.sub(r"\s+", " ", a.get_text(" ", strip=True) or a.get("title", "")).strip()
        parent = a.find_parent(["li", "tr", "p", "td", "div"])
        context = re.sub(r"\s+", " ", parent.get_text(" ", strip=True))[:160] if parent else ""
        key = (url, text)
        if key in seen:
            continue
        seen.add(key)
        out.append({"text": text[:200], "url": url, "context": context})
    return out


def link_text(link: dict) -> str:
    """The words the classifier sees for a link: its text, the file/page name from the address, the extension, and what surrounds it."""
    path = unquote(urlparse(link["url"]).path + ("?" + urlparse(link["url"]).query if urlparse(link["url"]).query else ""))
    name = re.sub(r"[_\-+./%]+", " ", path.rsplit("/", 1)[-1])
    ext = "EXT" + (path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else "html")
    return f"{link['text']} || {name} {ext} || {link.get('context', '')[:100]}"


# ---------------------------------------------------------------------------------- the model
_MODEL = None


def load_model():
    global _MODEL
    if _MODEL is None and MODEL_PATH.exists():
        import joblib
        _MODEL = joblib.load(MODEL_PATH)
    return _MODEL


_NOT_SYLLABUS = re.compile(r"\bMSE\b|day\s*wise|datesheet|date\s*sheet", re.I)


def rule_kind(row: dict) -> str:
    """Keyword rules for what a link is. Used to PROPOSE training candidates (they are then checked by content), and as the fallback when no
    trained model is installed. The trained model is better: it also learns from the address and the surrounding words."""
    url, text, ctx = row["url"], row["text"], row.get("context", "")
    low = url.lower()
    both = f"{text} {ctx}"
    if low.endswith(".html") and re.search(r"horizontal|vertical|timetable|time_table|tt", low) and re.search(r"student|group|year|ug|pg|class", both + low, re.I) and not re.search(r"teacher|faculty|room|venue", text, re.I):
        return "timetable_file"
    if not is_file(url) and re.search(r"time\s*table|schedule", text, re.I) and len(text) < 40:
        return "timetable_page"
    if low.endswith(".pdf") and re.search(r"syllabus", both + low, re.I) and not _NOT_SYLLABUS.search(text):
        return "syllabus_file"
    if not is_file(url) and re.search(r"b\.?\s?tech|m\.?\s?tech|program|academic|syllab", text, re.I) and len(text) < 80:
        return "syllabus_page"
    return "other"


def score_links(links: list[dict]) -> list[dict]:
    """Each link with its predicted kind and a probability for every kind."""
    model = load_model()
    if model is None or not links:
        out = []
        for ln in links:
            k = rule_kind(ln)
            out.append({**ln, "kind": k, "p": {k: 0.6}})                  # no trained model installed: the keyword rules stand in
        return out
    probs = model.predict_proba([link_text(ln) for ln in links])
    classes = list(model.classes_)
    out = []
    for ln, row in zip(links, probs):
        p = {c: float(v) for c, v in zip(classes, row)}
        kind = classes[int(row.argmax())]
        # a "file" kind only makes sense for a downloadable file, a "page" kind only for a page of the site
        if kind.endswith("_file") and not is_file(ln["url"]):
            kind = kind.replace("_file", "_page")
            p[kind] = max(p.get(kind, 0.0), p[kind.replace("_page", "_file")])
        elif kind.endswith("_page") and is_file(ln["url"]):
            kind = "other"
        out.append({**ln, "kind": kind, "p": p})
    return out


# ---------------------------------------------------------------------------------- content checks (what decides what is accepted)
def looks_like_fet_timetable(html: str) -> bool:
    return bool(re.search(r"generated with FET|class=.yAxis|FET [\d.]+", html[:200000])) and html.count("<table") >= 2


def looks_like_students_timetable(html: str) -> bool:
    """A FET file whose tables are for classes ('D3 CS A', 'D2IT_B'), not for teachers or rooms: the file students need."""
    if not looks_like_fet_timetable(html):
        return False
    from . import gndec
    names = [gndec._table_name(t) for t in BeautifulSoup(html, "lxml").find_all("table")]
    return sum(1 for n in names if n and gndec.parse_group(n)) >= 2


def looks_like_syllabus(text: str) -> bool:
    """A syllabus document, whatever its layout: course after course, each with outcomes and contents. (A notice, a datesheet or a list of
    students does not have that.) The layout of the contents is a separate question, answered by the syllabus reader."""
    outcomes = len(re.findall(r"Course\s+Outcomes?", text, re.I))
    contents = len(re.findall(r"Detailed\s+Contents?|Course\s+Contents?|Contents\s*:", text, re.I))
    units = len(re.findall(r"\bUnit[- ]*[\dIVX]+\b", text, re.I))
    return outcomes >= 3 and (contents >= 3 or units >= 6)


def is_scanned(text: str) -> bool:
    """A PDF with no real text (a scan). It cannot be judged from its contents."""
    return len(re.sub(r"\s+", "", text)) < 200


def looks_like_timetable_page(html: str) -> bool:
    """A page that lists timetable versions or links to FET files."""
    return bool(re.search(r"time\s*table\s+for\s+session|\(W\.?e\.?f", html, re.I)) and ".html" in html


# ---------------------------------------------------------------------------------- dates and versions (page layouts differ between departments)
from datetime import date

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_D_NUM = re.compile(r"(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})")
_D_DMY = re.compile(r"(\d{1,2})\s*,?\s*([A-Za-z]{3,9})\.?\s*,?\s*(\d{4})")
_D_MDY = re.compile(r"([A-Za-z]{3,9})\.?\s*(\d{1,2})\s*,?\s*(\d{4})")


def find_date(text: str):
    """The first date in a text, in any of the forms the department pages use: 19/08/2026, 31,Aug 2026, 31 August 2026, Aug 31, 2026."""
    best = None
    for rx, order in ((_D_NUM, "dmy"), (_D_DMY, "dMy"), (_D_MDY, "Mdy")):
        for m in rx.finditer(text):
            try:
                if order == "dmy":
                    d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                elif order == "dMy":
                    d = date(int(m.group(3)), _MONTHS[m.group(2)[:3].lower()], int(m.group(1)))
                else:
                    d = date(int(m.group(3)), _MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
            except (ValueError, KeyError):
                continue
            if best is None or m.start() < best[0]:
                best = (m.start(), d)
    return best[1] if best else None


_SESSION = re.compile(r"Session\s*:?\s*([A-Za-z]{3,9}\s*[-–]\s*[A-Za-z]{3,9}\.?,?\s*\d{4}(?:\s*[-–]\s*\d{2,4})?)", re.I)


def block_text(a, limit: int = 500) -> str:
    """The text of the paragraph/row/list item a link sits in (where its session and date are written)."""
    node = a
    for _ in range(4):
        node = node.parent
        if node is None:
            return ""
        if node.name in ("p", "li", "tr", "td", "div", "ul", "section"):
            text = re.sub(r"\s+", " ", node.get_text(" ", strip=True))
            if find_date(text) or _SESSION.search(text):
                return text[:limit] if len(text) <= limit else text[:limit]
    return ""


_OTHER_PEOPLES = re.compile(r"teacher|faculty|room|venue", re.I)


def timetable_versions(html: str, page_url: str, scored: list[dict], any_html: bool = False) -> list[dict]:
    """Every student-timetable link the model recognised on the page, with the session and the effective date read from its own block.
    Newest first (by date; links with no date keep the page's order, which is newest first on these sites).
    any_html: when the model recognised nothing (wording it never saw), every .html file link on the page is a candidate instead; the content
    check then decides, and links that look like teacher or room files are tried last."""
    soup = BeautifulSoup(html, "lxml")
    wanted = {ln["url"] for ln in scored if ln["kind"] == "timetable_file" and ln["p"].get("timetable_file", 0) >= THRESHOLD}
    if any_html:
        wanted = {ln["url"] for ln in scored if is_file(ln["url"]) and ln["url"].lower().endswith(".html")}
    out, seen = [], set()
    for order, a in enumerate(soup.find_all("a", href=True)):
        url = urljoin(page_url, a["href"].strip())
        if url not in wanted or url in seen:
            continue
        seen.add(url)
        text = block_text(a)
        s = _SESSION.search(text)
        out.append({"url": url, "session": re.sub(r"\s+", " ", s.group(1)).strip() if s else "", "wef": find_date(text), "order": order, "label": a.get_text(" ", strip=True)})
    out.sort(key=lambda v: (bool(_OTHER_PEOPLES.search(v["label"] + " " + unquote(v["url"]))), v["wef"] is None, -(v["wef"].toordinal() if v["wef"] else 0), v["order"]))
    return out


# ---------------------------------------------------------------------------------- the finder
THRESHOLD = 0.5
_UG_PREFERRED = re.compile(r"b\.?\s?tech|undergraduate|\bUG\b", re.I)
_NOT_UG = re.compile(r"m\.?\s?tech|minor|ph\.?\s?d|honou?rs?|diploma|\bMBA\b|\bMCA\b|\bPG\b", re.I)


def _top(scored: list[dict], kind: str, n: int, min_p: float = THRESHOLD) -> list[dict]:
    """The n links most likely to be `kind`. Not only those the model's top choice is `kind`: any link whose probability for it is at least min_p."""
    seen, out = set(), []
    for ln in sorted((l for l in scored if l["p"].get(kind, 0) >= min_p and (l["kind"] == kind or min_p < THRESHOLD)), key=lambda l: -l["p"][kind]):
        if ln["url"] not in seen:
            seen.add(ln["url"])
            out.append(ln)
    return out[:n]


def _year_of(text: str) -> int:
    ys = [int(y) for y in re.findall(r"(20\d\d)", text)]
    return max(ys) if ys else 0


def find_timetable(site: str, client, home_links: list[dict] | None = None, notes: list[str] | None = None) -> dict | None:
    """The newest student timetable file on the site: {url, session, wef, order, label, html, page}. Opens the pages the model ranks highest and
    accepts a file only if its content is a real timetable."""
    from . import gndec
    notes = notes if notes is not None else []
    if home_links is None:
        home_links = score_links(extract_links(client.get(site), site))
    pages = _top(home_links, "timetable_page", 2)
    if not pages:                                                      # the model saw nothing: the menu items that say "Time Table"
        pages = [ln for ln in home_links if rule_kind(ln) == "timetable_page" and _same_site(ln["url"], site)][:2]
    for page in pages:
        try:
            html = client.get(page["url"])
        except gndec.FetchError as e:
            notes.append(f"could not open {page['url']}: {e}")
            continue
        scored = score_links(extract_links(html, page["url"]))
        tried: set[str] = set()
        for any_html in (False, True):                                 # first what the model recognised, then every .html file (the content decides)
            for v in timetable_versions(html, page["url"], scored, any_html)[:4 if any_html else 3]:
                if v["url"] in tried:
                    continue
                tried.add(v["url"])
                try:
                    tt = client.get(v["url"])
                except gndec.FetchError as e:
                    notes.append(f"could not open {v['url']}: {e}")
                    continue
                if looks_like_students_timetable(tt):
                    return {**v, "html": tt, "page": page["url"]}
                notes.append(f"{v['url']} was not a timetable of classes")
    notes.append("no timetable file found")
    return None


def _same_site(url: str, site: str) -> bool:
    return urlparse(url).netloc.lower().removeprefix("www.") == urlparse(site).netloc.lower().removeprefix("www.")


def find_syllabus(site: str, client, home_links: list[dict] | None = None, notes: list[str] | None = None, max_pdfs: int = 4, max_pages: int = 4) -> dict:
    """The syllabus PDFs of the site: {page, files: [{url, text, year, confirmed, data}]}. The pages the model thinks lead to the syllabus are
    opened breadth-first (a few at most, on the site itself), their file links ranked; undergraduate and newest schemes are opened first, and a
    file counts as confirmed only when its text really is a syllabus."""
    from . import gndec, gndec_syllabus
    notes = notes if notes is not None else []
    if home_links is None:
        home_links = score_links(extract_links(client.get(site), site))
    out: dict = {"page": None, "files": []}
    candidates = _top(home_links, "syllabus_file", 12)
    queue = [ln for ln in _top(home_links, "syllabus_page", 3, 0.25) if _same_site(ln["url"], site)]          # likely pages, even when the model is only fairly sure
    opened: set[str] = set()
    rules_used = False
    while len(opened) < max_pages:
        if not queue and not candidates and not rules_used:            # the model found nothing: the menu items whose words say academics / programme / syllabus
            rules_used = True
            queue = [ln for ln in home_links if rule_kind(ln) == "syllabus_page" and _same_site(ln["url"], site) and ln["url"] not in opened][:3]
        if not queue:
            break
        page = queue.pop(0)
        if page["url"] in opened:
            continue
        opened.add(page["url"])
        try:
            html = client.get(page["url"])
        except gndec.FetchError as e:
            notes.append(f"could not open {page['url']}: {e}")
            continue
        scored = score_links(extract_links(html, page["url"]))
        found_here = _top(scored, "syllabus_file", 30)
        if found_here:
            out["page"] = out["page"] or page["url"]
        candidates += found_here
        queue += [ln for ln in _top(scored, "syllabus_page", 3, 0.25) if _same_site(ln["url"], site) and ln["url"] not in opened and all(q["url"] != ln["url"] for q in queue)]
    seen, ranked = set(), []
    for c in candidates:
        if c["url"] in seen:
            continue
        seen.add(c["url"])
        label = f"{c['text']} {unquote(c['url'])}"
        if _NOT_UG.search(c["text"]) and not _UG_PREFERRED.search(c["text"]):
            continue
        ranked.append((-_year_of(label), not _UG_PREFERRED.search(label), -c["p"]["syllabus_file"], c))
    ranked.sort(key=lambda r: r[:3])
    for _, _, _, c in ranked[:max_pdfs]:
        try:
            data = client.get_bytes(c["url"])
            text = gndec_syllabus.pdf_text(data)
        except Exception as e:
            notes.append(f"could not read {c['url'][-50:]}: {e.__class__.__name__}")
            continue
        out["files"].append({"url": c["url"], "text": c["text"], "year": _year_of(f"{c['text']} {c['url']}"), "confirmed": looks_like_syllabus(text), "data": data})
    if not any(f["confirmed"] for f in out["files"]):
        notes.append("no syllabus file was confirmed by its contents")
    return out


def discover(site: str, client, max_pdfs: int = 4, syllabus: bool = True) -> dict:
    """Find the timetable and the syllabus on a department site without being told any address except the site's own. Nothing about the
    site's layout is hardcoded: the model ranks the links, the content decides."""
    notes: list[str] = []
    home_links = score_links(extract_links(client.get(site), site))
    return {"site": site, "timetable": find_timetable(site, client, home_links, notes),
            "syllabus": find_syllabus(site, client, home_links, notes, max_pdfs) if syllabus else None, "notes": notes}
