"""Books for self study: read a PDF into passages (kept with page numbers), and search them offline.

Nothing here writes text of its own: answers are quotes from the books with the book name and page.
"""
import io
import logging
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import Book, BookPassage
from . import studytext

log = logging.getLogger("campus365.books")
MAX_BYTES = 60 * 1024 * 1024
MAX_PAGES = 1500
PASSAGE_CHARS = 850


def subject_key(title: str) -> str:
    """'Design and Analysis of Algorithms' and 'design & analysis of algorithm' are the same subject."""
    t = re.sub(r"[^a-z ]+", " ", (title or "").lower().replace("&", " and "))
    return re.sub(r"s\b", "", t).replace(" ", "")[:160]


# ---------------------------------------------------------------------------------- reading a PDF
def _chunks(text: str, size: int = 2500) -> list[str]:
    out, cur = [], ""
    for line in text.splitlines():
        if cur and len(cur) + len(line) > size:
            out.append(cur)
            cur = ""
        cur += line + "\n"
    return out + [cur] if cur.strip() else out


def extract_other(filename: str, data: bytes) -> tuple[list[str], str]:
    """Pages of a Word file, a PowerPoint (one page per slide), a text file or a photo."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "pptx":
        from .syllabus_upload import slides_of
        return slides_of(data), ""
    if ext == "docx":
        import docx
        doc = docx.Document(io.BytesIO(data))
        return _chunks("\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])), ""
    if ext == "txt":
        return _chunks(data.decode("utf-8", errors="replace")), ""
    if ext in ("png", "jpg", "jpeg"):
        from .timetable_reader import _ocr
        boxes = sorted(_ocr(data), key=lambda b: (round(b.y / 14), b.x))
        return ["\n".join(b.text for b in boxes)], "This is a picture, so its text was read with text recognition and may have mistakes."
    raise ValueError("This kind of file cannot be read.")


def extract_pages(data: bytes, ocr_pages: int = 40, filename: str = "") -> tuple[list[str], str]:
    """The text of each page. A scanned book (no text) has its first pages read with text recognition and says so."""
    if filename and not filename.lower().endswith(".pdf"):
        return extract_other(filename, data)
    import pymupdf
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.page_count > MAX_PAGES:
            raise ValueError(f"This book has {doc.page_count} pages; the most is {MAX_PAGES}.")
        pages = [p.get_text("text") for p in doc]
        empty = sum(1 for t in pages if len(t.strip()) < 60)
        note = ""
        if pages and empty / len(pages) > 0.8:                         # a scan: pictures of pages
            from .timetable_reader import _ocr
            note = f"This book is a scan, so only its first {min(ocr_pages, len(pages))} pages were read (text recognition)."
            for i in range(min(ocr_pages, len(pages))):
                boxes = sorted(_ocr(doc[i].get_pixmap(dpi=150).tobytes("png")), key=lambda b: (round(b.y / 14), b.x))
                pages[i] = "\n".join(b.text for b in boxes)
        elif empty > len(pages) * 0.3:
            note = f"{empty} of {len(pages)} pages had no readable text (pictures, blank pages or scans)."
    return pages, note


def passages_of(page_text: str, page: int) -> list[tuple[int, str]]:
    """Whole sentences packed into passages of about 850 characters."""
    sentences = studytext.split_sentences(studytext.clean(page_text))
    out, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) + 1 > PASSAGE_CHARS:
            out.append((page, cur))
            cur = ""
        cur = f"{cur} {s}".strip()
    if cur:
        if out and len(cur) < 150:
            out[-1] = (page, out[-1][1] + " " + cur)                     # a short tail joins the passage before it
        else:
            out.append((page, cur))
    return [(p, t) for p, t in out if len(t) >= 60]


def ingest(book_id: int, data: bytes, filename: str = "") -> None:
    """Read the PDF into passages (runs in the background after the upload)."""
    with SessionLocal() as db:
        book = db.get(Book, book_id)
        if not book:
            return
        try:
            pages, note = extract_pages(data, filename=filename)
            rows = [BookPassage(book_id=book_id, page=p, text=t) for i, text in enumerate(pages, 1) for p, t in passages_of(text, i)]
            if not rows:
                raise ValueError("No readable text was found in this file.")
            db.execute(delete(BookPassage).where(BookPassage.book_id == book_id))
            db.add_all(rows)
            book.pages, book.passages, book.status, book.note = len(pages), len(rows), "ready", note
        except Exception as e:
            log.warning("Reading book %s failed: %s", book_id, e)
            book.status, book.note = "failed", str(e)[:280] if isinstance(e, ValueError) else f"The file could not be read ({e.__class__.__name__})."
        db.commit()


# ---------------------------------------------------------------------------------- which books a person may use
def visible_books(db: Session, user_id: int, dept: str, key: str) -> list[Book]:
    """Books of a subject: those a teacher of the department added (shared), plus the person's own."""
    rows = db.scalars(select(Book).where(Book.subject_key == key, Book.status == "ready")).all()
    return [b for b in rows if (b.private and b.uploaded_by == user_id) or (not b.private and b.dept == dept)]


# ---------------------------------------------------------------------------------- searching
class Index:
    def __init__(self, items: list[dict]):
        self.items = items
        self.vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True, min_df=1, token_pattern=r"[A-Za-z][A-Za-z0-9\-]+")
        self.matrix = self.vec.fit_transform([it["text"] for it in items]) if items else None

    def search(self, query: str, k: int = 5, min_score: float = 0.05) -> list[dict]:
        if not self.items or not query.strip():
            return []
        scores = (self.matrix @ self.vec.transform([query]).T).toarray().ravel()
        order = scores.argsort()[::-1][:k]
        return [{**self.items[i], "score": float(scores[i])} for i in order if scores[i] >= min_score]

    def idf(self) -> dict[str, float]:
        return {w: float(self.vec.idf_[i]) for w, i in self.vec.vocabulary_.items() if " " not in w}


_CACHE: dict[tuple, Index] = {}


def passages_for(db: Session, books: list[Book]) -> list[dict]:
    if not books:
        return []
    titles = {b.id: b.title for b in books}
    rows = db.execute(select(BookPassage.id, BookPassage.book_id, BookPassage.page, BookPassage.text).where(BookPassage.book_id.in_(list(titles))).order_by(BookPassage.id)).all()
    return [{"id": r.id, "book_id": r.book_id, "book": titles[r.book_id], "page": r.page, "text": r.text} for r in rows]


def index_for(db: Session, books: list[Book]) -> Index:
    key = tuple(sorted((b.id, b.passages) for b in books))
    if key not in _CACHE:
        if len(_CACHE) > 12:
            _CACHE.clear()
        _CACHE[key] = Index(passages_for(db, books))
    return _CACHE[key]


def _highlight(text: str, query: str) -> list[dict]:
    """The passage as sentences, the ones that carry the query's words marked as key."""
    q = set(studytext.words(query))
    sents = studytext.split_sentences(text)
    hits = [len(q & set(studytext.words(s))) for s in sents]
    best = sorted(range(len(sents)), key=lambda i: -hits[i])[:2]
    keys = {i for i in best if hits[i] > 0}
    return [{"t": s, "key": i in keys} for i, s in enumerate(sents)]


_ASK = re.compile(r"^\s*(?:what\s+(?:is|are|was|were)|define|explain|describe|meaning of|what do you mean by|tell me about)\s+(?:an?\s+|the\s+)?(?P<term>.+?)\s*\??\s*$", re.I)


def answer(db: Session, user_id: int, dept: str, subject: str, query: str, k: int = 4) -> dict:
    """Quotes from the person's books for a question or topic: a definition first when the question asks for one."""
    books = visible_books(db, user_id, dept, subject_key(subject))
    if not books:
        return {"books": 0, "definition": None, "passages": []}
    idx = index_for(db, books)
    hits = idx.search(query, k=max(k, 12))
    term = (_ASK.match(query).group("term") if _ASK.match(query) else query).strip(" ?.")
    definition = None
    if term and len(term) <= 60:
        rx = re.compile(rf"\b{re.escape(term)}s?\b[^.!?]{{0,60}}?\b(?:is|are|refers to|means|is defined as|are defined as|can be defined as|is called|is known as)\b", re.I)
        for h in idx.search(term, k=15, min_score=0.02):
            for s in studytext.split_sentences(h["text"]):
                if rx.search(s) and studytext.good_sentence(s):
                    definition = {"term": term, "sentence": s, "book": h["book"], "page": h["page"]}
                    break
            if definition:
                break
    out = [{"book": h["book"], "page": h["page"], "score": round(h["score"], 3), "sentences": _highlight(h["text"], query)} for h in hits[:k]]
    return {"books": len(books), "definition": definition, "passages": out}


_ODD = re.compile("[\u019f\u01a9\u03a3\u0163\u0288\u01aa\u01ab\u021b\u014c\uac00-\ud7af\u3400-\u9fff\ue000-\uf8ff\u2022\ufb00-\ufb06]")


def repair_stored() -> int:
    """Books read before the letter repair was added still hold odd symbols ("applicaƟons"): mend them in place. Safe to run on every start."""
    n = 0
    with SessionLocal() as db:
        for row in db.scalars(select(BookPassage)):
            if _ODD.search(row.text):
                fixed = studytext.fix_glyphs(row.text).strip()
                if fixed != row.text:
                    row.text, n = fixed, n + 1
        db.commit()
    if n:
        _CACHE.clear()
    return n
