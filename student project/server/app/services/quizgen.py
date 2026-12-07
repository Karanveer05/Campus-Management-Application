"""The daily quiz: questions made offline from sentences of the student's books (or, with no book, from the syllabus units and topics).

Types: mcq (four options), tf (true or false), fill (type the missing word). Every question carries its answer and an explanation:
for a book question the explanation is the book's own sentence with the book name and page, so nothing is invented.
"""
import random
import re

from . import studytext

TYPES = ["mcq"] * 11 + ["tf"] * 5 + ["fill"] * 4                           # about 55% / 25% / 20%
BLANK = "_____"


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", s.lower()).strip()).strip()


def _kind(term: str) -> str:
    return "acronym" if term.isupper() and len(term) <= 6 else "phrase" if " " in term else "word"


def _blank(sentence: str, term: str) -> str:
    return re.sub(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])", BLANK, sentence, flags=re.I)


def _distractors(term: str, pool: list[str], sentence: str, rng: random.Random, k: int = 3) -> list[str]:
    low = sentence.lower()
    same = [t for t in pool if _kind(t) == _kind(term) and _norm(t) != _norm(term) and t.lower() not in low and _norm(t) not in _norm(term) and _norm(term) not in _norm(t)]
    if len(same) < k:
        return []
    near = sorted(same, key=lambda t: (abs(len(t) - len(term)), rng.random()))[:max(12, k * 3)]
    rng.shuffle(near)
    out: list[str] = []
    for t in near:
        if _norm(t) not in {_norm(x) for x in out}:
            out.append(t.lower() if term.islower() else t[:1].upper() + t[1:] if term[:1].isupper() and not term.isupper() else t)
        if len(out) == k:
            return out
    return []


def _cite(s: dict) -> str:
    return f'{s["book"]}, page {s["page"]}: "{s["sentence"]}"'


def _from_sentence(s: dict, pool: list[str], rng: random.Random, kind: str) -> dict | None:
    sentence = s["sentence"]
    terms = [t for t in s["terms"] if t in sentence or t.lower() in sentence.lower()]
    for term in terms:
        if kind == "fill" and (len(term.split()) > 3 or len(term) < 4):
            continue
        if kind == "tf":
            wrong = _distractors(term, pool, sentence, rng, 1)
            if not wrong:
                continue
            make_false = rng.random() < 0.5
            text = re.sub(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])", wrong[0], sentence, count=1, flags=re.I) if make_false else sentence
            return {"type": "tf", "q": f"True or false: {text}", "answer": not make_false,
                    "explain": ("This is false. " if make_false else "This is true. ") + "The book says: " + _cite(s) + (f" ('{wrong[0]}' was put in place of '{term}'.)" if make_false else "")}
        if kind == "fill":
            return {"type": "fill", "q": f"Fill in the blank: {_blank(sentence, term)}", "answer": term, "accept": [_norm(term)],
                    "explain": f"The missing word is '{term}'. " + _cite(s)}
        wrong = _distractors(term, pool, sentence, rng)
        if not wrong:
            continue
        options = wrong + [term]
        rng.shuffle(options)
        return {"type": "mcq", "q": f"Choose the word that completes the sentence: {_blank(sentence, term)}", "options": options, "answer": options.index(term),
                "explain": f"The answer is '{term}'. " + _cite(s)}
    return None


def book_questions(passages: list[dict], n: int, rng: random.Random, idf: dict[str, float] | None = None) -> list[dict]:
    """Up to n questions from the sentences of the passages (the earlier passages are preferred: they are the most relevant to today's topic)."""
    sents: list[dict] = []
    seen: set[str] = set()
    for p in passages:
        for s in studytext.split_sentences(p["text"]):
            if studytext.good_sentence(s) and _norm(s) not in seen:
                seen.add(_norm(s))
                sents.append({"sentence": s, "book": p["book"], "page": p["page"], "terms": studytext.key_terms(s, idf)[:3]})
    pool = sorted({t for s in sents for t in s["terms"][:2]})
    window = sents[: max(n * 3, 30)]
    rng.shuffle(window)
    out: list[dict] = []
    for s in window:
        q = _from_sentence(s, pool, rng, rng.choice(TYPES)) or _from_sentence(s, pool, rng, "fill") or _from_sentence(s, pool, rng, "tf")
        if q:
            out.append(q)
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------------------------- questions from the syllabus structure (no book)
def _short(t: str, n: int = 80) -> str:
    t = re.sub(r"\s+", " ", t).strip(" .;,")
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


def syllabus_questions(units: list[dict], n: int, rng: random.Random, focus: set[int] | None = None) -> list[dict]:
    """Which unit covers a topic, which topic is not in a unit, how many hours a unit has, true/false about it."""
    units = [u for u in units if u.get("topics")]
    out: list[dict] = []
    if len(units) < 2:
        return out
    pairs = [(u, t) for u in units for t in u["topics"] if 12 <= len(t) <= 160 and (focus is None or u["no"] in focus)]      # asked about the focus; the other units are the wrong answers
    rng.shuffle(pairs)

    def covers(u):
        return f"Unit {u['no']} ({_short(u['title'], 50)}) covers: " + "; ".join(_short(t, 50) for t in u["topics"][:5]) + ("…" if len(u["topics"]) > 5 else "")
    for u, t in pairs * 12:                                           # several passes: each asks a different kind of question about the same topics. With only a
                                                                      # unit or two covered, repeats are dropped, so it keeps going until it has n different ones
        if len({o["q"] for o in out}) >= n:
            break
        kind = rng.choice(["unit", "unit", "tf", "not_in", "hours"])
        others = [x for x in units if x is not u]
        if kind == "unit" and len(units) >= 3:
            wrong = rng.sample(others, min(3, len(others)))
            options = [x["title"] for x in wrong] + [u["title"]]
            if len(set(options)) != len(options):
                continue
            rng.shuffle(options)
            out.append({"type": "mcq", "q": f"Which unit of the syllabus covers: \"{_short(t)}\"?", "options": [_short(o, 70) for o in options], "answer": options.index(u["title"]), "explain": covers(u)})
        elif kind == "tf":
            claim_true = rng.random() < 0.5
            shown = u if claim_true else rng.choice(others)
            out.append({"type": "tf", "q": f"True or false: \"{_short(t)}\" is covered in Unit {shown['no']} ({_short(shown['title'], 50)}).", "answer": claim_true, "explain": ("True. " if claim_true else "False. ") + covers(u)})
        elif kind == "not_in" and len(u["topics"]) >= 3 and others:
            foreign = rng.choice([x for x in rng.choice(others)["topics"] if x not in u["topics"]] or [None])
            if not foreign:
                continue
            inside = rng.sample(u["topics"], 3)
            options = [_short(x, 70) for x in inside] + [_short(foreign, 70)]
            rng.shuffle(options)
            out.append({"type": "mcq", "q": f"Which of these topics is NOT part of Unit {u['no']} ({_short(u['title'], 50)})?", "options": options, "answer": options.index(_short(foreign, 70)), "explain": covers(u)})
        elif kind == "hours" and u.get("hours"):
            right = int(u["hours"])
            wrong = {max(1, right + d) for d in (-3, -2, -1, 1, 2, 3, 4)} - {right}
            options = rng.sample(sorted(wrong), 3) + [right]
            rng.shuffle(options)
            out.append({"type": "mcq", "q": f"How many lecture hours does the syllabus give to Unit {u['no']} ({_short(u['title'], 50)})?", "options": [f"{o} hours" for o in options], "answer": options.index(right), "explain": f"The syllabus lists {right} hours for Unit {u['no']}. " + covers(u)})
    return list({o["q"]: o for o in out}.values())[:n]


def make_quiz(passages: list[dict], units: list[dict], n: int, seed: str, idf: dict[str, float] | None = None, focus: set[int] | None = None) -> list[dict]:
    """n questions (book questions first, the syllabus fills the rest), numbered. Same seed, same quiz."""
    rng = random.Random(seed)
    qs = book_questions(passages, n, rng, idf) if passages else []
    if len(qs) < n:
        qs += syllabus_questions(units, n - len(qs), rng, focus)
    rng.shuffle(qs)
    for i, q in enumerate(qs[:n]):
        q["id"] = i
    return qs[:n]


# ---------------------------------------------------------------------------------- marking
def check(q: dict, given) -> bool:
    if given is None or given == "":
        return False
    if q["type"] == "mcq":
        return given == q["answer"]
    if q["type"] == "tf":
        return (given is True or given == "true") if q["answer"] else (given is False or given == "false")
    g = _norm(str(given))
    return bool(g) and (g in q.get("accept", []) or g.rstrip("s") in [a.rstrip("s") for a in q.get("accept", [])])


def public(q: dict) -> dict:
    """What the student may see before submitting: no answer, no explanation."""
    return {k: v for k, v in q.items() if k in ("id", "type", "q", "options")}


def grade(questions: list[dict], answers: list) -> dict:
    results, score = [], 0
    for q in questions:
        given = answers[q["id"]] if q["id"] < len(answers) else None
        ok = check(q, given)
        score += ok
        correct = q["options"][q["answer"]] if q["type"] == "mcq" else ("True" if q["answer"] else "False") if q["type"] == "tf" else q["answer"]
        shown = (q["options"][given] if q["type"] == "mcq" and isinstance(given, int) and 0 <= given < len(q["options"]) else
                 ("True" if given in (True, "true") else "False" if given in (False, "false") else None) if q["type"] == "tf" else given)
        results.append({"id": q["id"], "q": q["q"], "type": q["type"], "options": q.get("options"), "given": shown, "correct": correct, "ok": ok, "explain": q["explain"]})
    return {"score": score, "total": len(questions), "results": results}
