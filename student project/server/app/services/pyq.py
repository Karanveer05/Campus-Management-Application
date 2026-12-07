"""Previous year question papers: read an uploaded paper into questions, match each question to the syllabus, and say which topics carry the marks, which
questions come back, and what to do about it.

How it works (all offline, no AI service)
  * the paper's text is split at its question numbers ("Q1.", "2)", "(a)") and each question's marks are read from "[5]", "(5 marks)" or "2 marks each";
  * each question is matched to the syllabus topic whose words it shares most (TF-IDF); a question that matches no topic well but one unit is given that unit;
  * a topic's weight is the share of all the marks (or of the questions, when a paper shows no marks) that matched it;
  * two questions from different papers that are nearly the same wording are the same question coming back.
"""
import logging
import re
from collections import defaultdict
from statistics import median

from sqlalchemy import delete, select

from ..database import SessionLocal
from ..models import PyqPaper, PyqQuestion
from . import studytext

log = logging.getLogger("campus365.pyq")
EXAMS = {"mst1": "MST 1", "mst2": "MST 2", "final": "Final exam", "other": "Other"}
TOPIC_MIN = 0.14                  # similarity needed to name a topic
UNIT_MIN = 0.09                   # similarity needed to name only the unit
REPEAT_MIN = 0.58                 # similarity at which two questions are the same question

_QSTART = re.compile(r"^\s*(?:(?:Q(?:uestion)?)\s*\.?\s*(\d{1,2})|(\d{1,2}))\s*[.):\-]?\s*(?=\S)", re.I)
_SECTION = re.compile(r"^\s*(?:section|part)\s*[-:]?\s*([A-F])\b", re.I)
_SUB = re.compile(r"(?m)^\s*\(?([a-h])\s*[.)]\s+(?=\S)")
_MARKS_EACH = re.compile(r"(\d{1,2})\s*marks?\s*each", re.I)
_MARKS = re.compile(r"\[\s*(\d{1,2})\s*(?:marks?)?\s*\]|\(\s*(\d{1,2})\s*(?:marks?|m)\s*\)|\b(\d{1,2})\s*marks?\b", re.I)
_NOISE = re.compile(r"^\s*(or|and|\*+|-+|_+)\s*$", re.I)


def split_questions(text: str) -> list[dict]:
    """The questions of a paper: [{no, section, text, marks}]. Numbers must run 1, 2, 3... (or restart at 1 in a new section), so a numbered list inside a question stays in it."""
    text = studytext.fix_glyphs(text or "")
    lines = [ln.rstrip() for ln in text.replace("\r", "").split("\n")]
    blocks: list[dict] = []
    section, last = None, 0
    for ln in lines:
        if not ln.strip() or _NOISE.match(ln):
            continue
        sec = _SECTION.match(ln)
        if sec and len(ln) < 60:
            section = sec.group(1).upper()
            continue
        m = _QSTART.match(ln)
        if m:
            n = int(m.group(1) or m.group(2))
            strong = bool(m.group(1))
            if strong or n == last + 1 or (n == 1 and blocks):
                blocks.append({"n": n, "section": section, "lines": [ln[m.end():]]})
                last = n
                continue
        if blocks:
            blocks[-1]["lines"].append(ln.strip())
    out: list[dict] = []
    for b in blocks:
        body = "\n".join(b["lines"])
        each = _MARKS_EACH.search(body)
        inherit = int(each.group(1)) if each else None
        parts = list(_SUB.finditer(body))
        if len(parts) >= 2:
            stem = body[:parts[0].start()].strip()
            for i, pm in enumerate(parts):
                chunk = body[pm.end():(parts[i + 1].start() if i + 1 < len(parts) else len(body))]
                full = (stem + " " + chunk) if 0 < len(stem) < 110 and not each else chunk
                out.append(_make(f"{b['n']}({pm.group(1).lower()})", b["section"], full, inherit))
        else:
            out.append(_make(str(b["n"]), b["section"], body, inherit))
    seen, final = set(), []
    for q in out:
        if q and q["text"].lower() not in seen:
            seen.add(q["text"].lower())
            final.append(q)
    return final


def _make(no: str, section, body: str, inherit: int | None) -> dict | None:
    marks = None
    found = list(_MARKS.finditer(body))
    if found:
        g = found[-1]
        marks = int(next(x for x in g.groups() if x))
    body = _MARKS.sub(" ", body)
    text = re.sub(r"\s+", " ", body).strip(" .:;-")
    if len(text) < 15 or not re.search(r"[A-Za-z]{3,}", text):
        return None
    return {"no": no, "section": section or "", "text": text[:600], "marks": marks if marks is not None else inherit}


# ---------------------------------------------------------------------------------- matching to the syllabus
def _stem(w: str) -> str:
    for suf in ("ations", "ation", "ings", "ing", "ies", "es", "ed", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def _tokens(text: str) -> list[str]:
    ws = [_stem(w) for w in re.findall(r"[a-z][a-z0-9]+", text.lower()) if w not in studytext.STOP and w not in _FILLER]
    return ws + [f"{a}_{b}" for a, b in zip(ws, ws[1:])]


_FILLER = {"explain", "define", "write", "discuss", "describe", "what", "list", "state", "short", "note", "notes", "example", "examples", "briefly", "differentiate", "between",
           "compare", "find", "give", "marks", "question", "attempt", "any", "following", "diagram", "neat", "draw", "derive", "prove", "solve", "using", "with", "following"}


def _vectors(docs: list[str]):
    from sklearn.feature_extraction.text import TfidfVectorizer
    vec = TfidfVectorizer(analyzer=_tokens, sublinear_tf=True)
    return vec, vec.fit_transform(docs)


def match(questions: list[dict], units: list[dict]) -> list[dict]:
    """Each question with the syllabus `unit` (number) and `topic` it belongs to, or None when it matches nothing."""
    topics = [(u["no"], t) for u in units for t in (u.get("topics") or []) if t.strip()]
    unit_docs = [(u["no"], u["title"] + " " + " ".join(u.get("topics") or [])) for u in units]
    out = [dict(q, unit=None, topic=None) for q in questions]
    if not questions or not topics:
        return out
    from sklearn.metrics.pairwise import cosine_similarity
    vec, mat = _vectors([t for _, t in topics] + [d for _, d in unit_docs] + [q["text"] for q in questions])
    nt, nu = len(topics), len(unit_docs)
    for i, q in enumerate(out):
        v = mat[nt + nu + i]
        ts = cosine_similarity(v, mat[:nt]).ravel()
        us = cosine_similarity(v, mat[nt:nt + nu]).ravel()
        j, k = int(ts.argmax()), int(us.argmax())
        if ts[j] >= TOPIC_MIN:
            q["unit"], q["topic"] = topics[j][0], topics[j][1]
        elif us[k] >= UNIT_MIN:
            q["unit"] = unit_docs[k][0]
    return out


# ---------------------------------------------------------------------------------- repeated questions
def repeated(qs: list[dict]) -> list[dict]:
    """Groups of questions from different papers that are nearly the same. Each: {text, times, unit, topic, marks, seen: [{paper, exam, year, no}]}"""
    if len(qs) < 2:
        return []
    from sklearn.metrics.pairwise import cosine_similarity
    _, mat = _vectors([q["text"] for q in qs])
    sim = cosine_similarity(mat)
    parent = list(range(len(qs)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i in range(len(qs)):
        for j in range(i + 1, len(qs)):
            if qs[i]["paper_id"] != qs[j]["paper_id"] and sim[i, j] >= REPEAT_MIN:
                parent[find(i)] = find(j)
    groups = defaultdict(list)
    for i in range(len(qs)):
        groups[find(i)].append(qs[i])
    out = []
    for g in groups.values():
        papers = {q["paper_id"] for q in g}
        if len(papers) < 2:
            continue
        g.sort(key=lambda q: (-(q["year"] or 0), -len(q["text"])))
        rep = g[0]
        out.append({"text": rep["text"], "times": len(papers), "unit": rep.get("unit"), "topic": rep.get("topic"), "marks": max((q["marks"] or 0) for q in g) or None,
                    "seen": [{"paper": q["paper"], "exam": q["exam"], "year": q["year"], "no": q["no"]} for q in g]})
    out.sort(key=lambda r: (-r["times"], -(r["marks"] or 0)))
    return out


# ---------------------------------------------------------------------------------- weightage and strategy
def analyse(qs: list[dict], units: list[dict], papers: int) -> dict:
    """qs: questions with paper_id, paper, exam, year, no, text, marks, unit, topic. Returns the weightage per unit and topic, the repeated questions, and the strategy."""
    pmarks = defaultdict(list)
    for q in qs:
        if q["marks"]:
            pmarks[q["paper_id"]].append(q["marks"])
    have_marks = any(pmarks.values())
    for q in qs:
        q["weight"] = float(q["marks"] or (median(pmarks[q["paper_id"]]) if pmarks.get(q["paper_id"]) else 1)) if have_marks else 1.0
    total = sum(q["weight"] for q in qs) or 1.0
    matched = [q for q in qs if q["unit"]]
    by_unit: dict[int, dict] = {u["no"]: {"no": u["no"], "title": u["title"], "hours": u.get("hours"), "questions": 0, "marks": 0.0, "papers": set(), "topics": defaultdict(lambda: {"questions": 0, "marks": 0.0, "papers": set()})} for u in units}
    for q in matched:
        r = by_unit[q["unit"]]
        r["questions"] += 1
        r["marks"] += q["weight"]
        r["papers"].add(q["paper_id"])
        if q["topic"]:
            t = r["topics"][q["topic"]]
            t["questions"] += 1
            t["marks"] += q["weight"]
            t["papers"].add(q["paper_id"])
    kinds = {q["kind"] for q in qs}
    in_scope = {u["no"] for u in units}
    if kinds and not kinds & {"final", "other"}:                       # only MST papers: they ask only the units their exam covers, so the others are not "never asked"
        from .studyplan import default_scope
        sc = default_scope(units)
        in_scope = {n for k in kinds for n in sc.get(k, [])} or in_scope
    n_units = max(1, len(in_scope))
    avg = 1 / n_units
    rows = []
    for r in by_unit.values():
        share = r["marks"] / total
        tag = "outside" if r["no"] not in in_scope else "never" if r["questions"] == 0 else "high" if share >= 1.4 * avg else "low" if share <= 0.6 * avg else "medium"
        topics = sorted(({"topic": k, "questions": v["questions"], "share": round(100 * v["marks"] / total, 1), "papers": len(v["papers"])} for k, v in r["topics"].items()), key=lambda t: -t["share"])
        rows.append({"no": r["no"], "title": r["title"], "hours": r["hours"], "questions": r["questions"], "share": round(100 * share, 1), "papers": len(r["papers"]), "tag": tag, "topics": topics[:8]})
    reps = repeated(qs)
    unmatched = [q for q in qs if not q["unit"]]
    a = {"scope": sorted(in_scope), "papers": papers, "questions": len(qs), "matched": len(matched), "unmatched": [{"paper": q["paper"], "no": q["no"], "text": q["text"]} for q in unmatched[:30]], "has_marks": have_marks,
         "units": rows, "repeated": reps[:25], "years": sorted({q["year"] for q in qs if q["year"]})}
    a["strategy"] = strategy(a, units)
    return a


def _trim(t: str, n: int = 110) -> str:
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


def strategy(a: dict, units: list[dict]) -> list[dict]:
    """What to do, in order, as plain sentences. Each: {kind, title, text, items?}"""
    out: list[dict] = []
    if not a["questions"]:
        return [{"kind": "info", "title": "No questions yet", "text": "Upload at least one previous year paper of this subject and the analysis appears here."}]
    ys = a["years"]
    out.append({"kind": "info", "title": "What this is based on",
                "text": f"{a['papers']} paper{'s' if a['papers'] != 1 else ''}{(' (' + ', '.join(map(str, ys)) + ')') if ys else ''} with {a['questions']} questions; {a['matched']} of them could be matched to your syllabus."
                        + (" Marks were read from the papers, so weightage counts marks." if a["has_marks"] else " No marks could be read, so weightage counts questions.")
                        + (" With only one paper the pattern is weak: add more years for a reliable one." if a["papers"] < 2 else "")})
    rows = sorted([r for r in a["units"] if r["questions"]], key=lambda r: -r["share"])
    high = [r for r in rows if r["tag"] == "high"] or rows[:2]
    if high:
        out.append({"kind": "focus", "title": "Give these units the most time", "text": "These carry the most marks in the papers. Finish them first and revise them last.",
                    "items": [f"Unit {r['no']} {r['title']}: {r['share']}% of the marks, asked in {r['papers']} of {a['papers']} papers" + (f". Key topics: {', '.join(t['topic'] for t in r['topics'][:3])}" if r["topics"] else "") for r in high[:4]]})
    if a["repeated"]:
        top = a["repeated"][:6]
        out.append({"kind": "repeat", "title": f"{len(a['repeated'])} question{'s' if len(a['repeated']) != 1 else ''} came back in more than one paper",
                    "text": "Questions that were repeated are the most likely to be asked again. Write a full model answer for each, learn it, and practise it under time. Start with the ones asked most often.",
                    "items": [f"{_trim(r['text'])}  (asked {r['times']} times: " + ", ".join(f"{s['exam']} {s['year'] or ''}".strip() for s in r["seen"][:4]) + ")" for r in top]})
    hours_total = sum(u.get("hours") or 0 for u in units) or 0
    if hours_total:
        best = sorted([r for r in rows if r["hours"]], key=lambda r: -(r["share"] / max(1.0, 100 * r["hours"] / hours_total)))[:2]
        best = [r for r in best if r["share"] / max(1.0, 100 * r["hours"] / hours_total) > 1.2]
        if best:
            out.append({"kind": "return", "title": "Best marks for the time", "text": "These units are a small part of the syllabus but give a large part of the marks: do them properly even if time is short.",
                        "items": [f"Unit {r['no']} {r['title']}: {r['share']}% of the marks from {round(100 * r['hours'] / hours_total)}% of the lecture hours" for r in best]})
    outside = [r for r in a["units"] if r["tag"] == "outside"]
    if outside:
        out.append({"kind": "info", "title": "Units these papers could not ask about", "text": "The papers you uploaded are only for part of the syllabus, so Units " + ", ".join(str(r["no"]) for r in outside)
                    + " are not judged here. Upload the paper of the exam that covers them (MST 2 or the final) to see their weightage."})
    never = [r for r in a["units"] if r["tag"] == "never"]
    low = [r for r in a["units"] if r["tag"] == "low"]
    if never or low:
        out.append({"kind": "low", "title": "Lower priority", "text": "Cover these after the units above, for the basics only. " + ("No question from the units marked 'never asked' appeared in these papers, but a new paper can still ask one." if never else ""),
                    "items": [f"Unit {r['no']} {r['title']}: " + ("never asked" if r["tag"] == "never" else f"only {r['share']}% of the marks") for r in (never + low)[:5]]})
    if a["unmatched"]:
        n = a["questions"] - a["matched"]
        out.append({"kind": "info", "title": f"{n} question{'s' if n != 1 else ''} could not be matched",
                    "text": "Their wording shares too little with the syllabus topics. They are listed below the table; read them yourself, they may belong to a high-weight unit."})
    out.append({"kind": "do", "title": "How to use this", "text": "1) Study the high-weight units first, 2) practise every repeated question, 3) take the daily quiz, which follows what you have covered, 4) in the last days before the exam solve the questions of the latest paper under time."})
    return out


def unit_factors(a: dict) -> dict[int, float]:
    """Study-time factor per unit for the plan: units that carry more marks get more hours (0.7 to 1.5 times), units never asked get fewer."""
    n = max(1, len(a.get("scope") or a["units"]))
    out = {}
    for r in a["units"]:
        if r["tag"] == "outside":
            continue                                                      # nothing is known about it: its hours stay as they were
        rel = (r["share"] / 100) * n
        out[r["no"]] = round(max(0.7, min(1.5, 0.7 + 0.3 * rel)), 2)
    return out


# ---------------------------------------------------------------------------------- reading an uploaded paper
def ingest(paper_id: int, filename: str, data: bytes) -> None:
    """Read the file, split it into questions and store them (runs in the background after the upload)."""
    from .syllabus_upload import extract_text
    with SessionLocal() as db:
        paper = db.get(PyqPaper, paper_id)
        if not paper:
            return
        try:
            qs = split_questions(extract_text(filename, data))
            if len(qs) < 3:
                raise ValueError("Fewer than 3 questions could be found in this file. Check that it is a question paper with numbered questions, or upload a clearer copy.")
            db.execute(delete(PyqQuestion).where(PyqQuestion.paper_id == paper_id))
            db.add_all(PyqQuestion(paper_id=paper_id, no=q["no"], section=q["section"], text=q["text"], marks=q["marks"]) for q in qs)
            paper.questions, paper.status, paper.note = len(qs), "ready", (f"{sum(1 for q in qs if q['marks'])} of {len(qs)} questions show marks." if any(q["marks"] for q in qs) else "No marks were found in this paper.")
        except Exception as e:
            log.warning("Reading paper %s failed: %s", paper_id, e)
            paper.status, paper.note = "failed", str(e)[:280] if isinstance(e, ValueError) or e.__class__.__name__ == "ReadError" else f"The file could not be read ({e.__class__.__name__})."
        db.commit()


def questions_of(db, papers: list) -> list[dict]:
    """All questions of the papers with the paper facts attached."""
    by_id = {p.id: p for p in papers}
    rows = db.scalars(select(PyqQuestion).where(PyqQuestion.paper_id.in_(list(by_id))).order_by(PyqQuestion.paper_id, PyqQuestion.id)).all() if by_id else []
    return [{"id": r.id, "paper_id": r.paper_id, "paper": by_id[r.paper_id].title, "kind": by_id[r.paper_id].exam, "exam": EXAMS.get(by_id[r.paper_id].exam, by_id[r.paper_id].exam), "year": by_id[r.paper_id].year,
             "no": r.no, "section": r.section, "text": r.text, "marks": r.marks} for r in rows]
