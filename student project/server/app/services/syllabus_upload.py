"""A syllabus a person uploads themselves (PDF, Word, text or a photo) for a subject the college files did not have.

Returns a DRAFT course in the same shape as the college syllabus; the person checks it before it is saved.
"""
import io
import re

from . import gndec_syllabus, syllabus_sync
from .timetable_reader import MAX_BYTES, ReadError


def slides_of(data: bytes) -> list[str]:
    """The text of each slide of a PowerPoint file (titles, text boxes, tables, speaker notes)."""
    from pptx import Presentation
    out = []
    for slide in Presentation(io.BytesIO(data)).slides:
        parts = []
        for sh in slide.shapes:
            if sh.has_text_frame:
                parts += [p.text for p in sh.text_frame.paragraphs if p.text.strip()]
            if getattr(sh, "has_table", False) and sh.has_table:
                parts += [c.text for r in sh.table.rows for c in r.cells if c.text.strip()]
        if slide.has_notes_slide:
            parts.append(slide.notes_slide.notes_text_frame.text)
        out.append("\n".join(x for x in parts if x.strip()))
    return out


def slides_text(data: bytes) -> str:
    return "\n".join(slides_of(data))


def extract_text(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ReadError("That file is too large (8 MB is the most).")
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    try:
        if ext == "pdf":
            import pymupdf
            with pymupdf.open(stream=data, filetype="pdf") as d:
                text = "\n".join(p.get_text() for p in d)
                if len(text.strip()) < 200 and d.page_count:                    # a scanned PDF: read the first pages like photos
                    from .timetable_reader import _ocr
                    text = "\n".join(" ".join(b.text for b in sorted(_ocr(d[i].get_pixmap(dpi=170).tobytes("png")), key=lambda b: (round(b.y / 12), b.x))) for i in range(min(d.page_count, 6)))
            return text
        if ext == "docx":
            import docx
            doc = docx.Document(io.BytesIO(data))
            return "\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])
        if ext == "pptx":
            return slides_text(data)
        if ext in ("txt", "md"):
            return data.decode("utf-8", errors="replace")
        if ext in ("png", "jpg", "jpeg", "bmp", "webp"):
            from .timetable_reader import _ocr
            boxes = sorted(_ocr(data), key=lambda b: (round(b.y / 12), b.x))
            return "\n".join(b.text for b in boxes)
    except ReadError:
        raise
    except Exception as e:
        raise ReadError(f"That file could not be opened ({e.__class__.__name__}).")
    raise ReadError("Upload a PDF, Word (.docx) or text file, or a picture (PNG or JPG).")


def _generic_units(text: str) -> list[dict]:
    """Units out of free text: 'Unit 1 ...' headings, '[6 hours]' markers, or blank-line separated paragraphs."""
    if re.search(r"^\s*Unit[- ]*\d", text, re.I | re.M):
        u = gndec_syllabus._units("Contents\n" + text)
        if u:
            return u
    u = gndec_syllabus._units_old("Detailed Contents:\n" + text)
    if len(u) >= 2:
        return u
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 30]
    if len(paras) >= 2:
        out = []
        for i, p in enumerate(paras[:30], 1):
            head, _, rest = p.partition(":")
            title, body = (head.strip(), rest.strip()) if rest and len(head) <= 60 else (" ".join(p.split()[:6]), p)
            out.append({"no": i, "title": title, "hours": None, "topics": gndec_syllabus.split_topics(body), "text": body})
        return out
    body = re.sub(r"\s+", " ", text).strip()
    return [{"no": 1, "title": "Course contents", "hours": None, "topics": gndec_syllabus.split_topics(body), "text": body}] if body else []


def draft_course(filename: str, data: bytes, subject: str) -> dict:
    """The syllabus for `subject` read out of the uploaded file."""
    text = extract_text(filename, data)
    if len(text.strip()) < 40:
        raise ReadError("I could not find any text in that file. Try a clearer picture or a PDF with selectable text.")
    found = gndec_syllabus.parse_any(text)
    pick = next((c for c in found if syllabus_sync.matches(subject, c["title"])), None) or (found[0] if len(found) == 1 else None)
    if pick and pick["units"]:
        pick.update(title=pick["title"], source=filename)
        return {k: pick.get(k) for k in ("title", "code", "credits", "units", "outcomes", "experiments", "books", "source")} | {"source": filename}
    units = _generic_units(text)
    if not units:
        raise ReadError("I could not find a list of topics in that file.")
    return {"title": subject, "code": None, "credits": None, "units": units, "outcomes": [], "experiments": [], "books": [], "source": filename}
