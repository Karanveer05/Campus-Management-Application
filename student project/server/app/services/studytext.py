"""Small text helpers shared by the books, the quiz and the topic search: cleaning, sentences, key terms."""
import re
import unicodedata

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

STOP = set(ENGLISH_STOP_WORDS) | {"also", "may", "shall", "using", "used", "use", "one", "two", "given", "called", "called", "following", "etc"}
_DOT = "․"                                                      # a stand-in for dots that do not end a sentence (e.g., 3.5, Fig.)
_ABBR = re.compile(r"\b(e\.g|i\.e|etc|fig|figs|eq|eqs|vs|cf|al|sec|ch|no|dr|mr|mrs|prof|approx)\.", re.I)
_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'\[])")


_BULLET = re.compile(r"\s*[\ue000-\uf8ff\u2022\u25aa\u25e6\u25cf\u25a0\u2023\u2043\ufffd]\s*")
_LOWER = "a-z"


def fix_glyphs(text: str) -> str:
    """Repair letters that some PDF fonts (Word's Calibri and others) store as one odd symbol: "applicaƟons" -> "applications", "briΣle" -> "brittle",
    "Goţried" -> "Gottfried"; the ligatures fi, fl, ff are split into letters, and a bullet symbol becomes the start of a new sentence."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u019f", "ti").replace("\u01a9", "ti")                      # Ɵ  (Ʃ is the same ligature in some fonts)
    text = re.sub(rf"(?<=[{_LOWER}])[\u03a3\u2211](?=[{_LOWER}])", "tt", text)         # Σ between small letters is "tt", not a sum
    text = re.sub(rf"(?<=[{_LOWER}])[\u0163\u0288\u01aa\u01ab\u021b](?=[{_LOWER}])", "ttf", text)   # ţ ʈ ƫ ț between small letters: the "ttf" of "Gottfried"
    text = re.sub(rf"(?<=[{_LOWER}])[\u014c\u014d](?=[{_LOWER}])", "ft", text)                  # Ō in "SoŌware", "oŌen"
    text = re.sub(r"\s*[\uac00-\ud7af\u3400-\u4dbf\u4e00-\u9fff]+(?:\s+[\uac00-\ud7af\u3400-\u4dbf\u4e00-\u9fff]+)*\s*", " ", text)   # icon fonts that show up as Korean or Chinese letters
    text = _BULLET.sub(lambda m: " \u2022 ", text)
    text = re.sub(r"(?<=[^.!?:;\u2022\s])\s\u2022\s", ". ", text)                       # a bullet after unfinished text ends that sentence
    text = text.replace("\u2022", " ")
    text = re.sub(r"(?<=[.!?:]\s)o\s+(?=[A-Z])", "", text)                          # the "o" of a second-level bullet
    return re.sub(r"[ \t]{2,}", " ", text)


def clean(text: str) -> str:
    """Page text as one tidy string: broken letters mended, broken words joined, line breaks and page numbers gone."""
    text = fix_glyphs(text.replace("\u00ad", ""))
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)                      # "algo-\nrithm" -> "algorithm"
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = re.sub(r"(?m)^\s*(page\s*)?\d{1,4}\s*$", " ", text, flags=re.I)  # a line that is only a page number
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def split_sentences(text: str) -> list[str]:
    t = _ABBR.sub(lambda m: m.group(0).replace(".", _DOT), text)
    t = re.sub(r"(\d)\.(\d)", rf"\1{_DOT}\2", t)
    return [s.replace(_DOT, ".").strip() for s in _SPLIT.split(t) if s.strip()]


def good_sentence(s: str) -> bool:
    """A sentence worth asking about: a real statement, not a heading, a formula or a list of numbers."""
    if not 45 <= len(s) <= 260 or not s[0].isalpha() or s[-1] not in ".!?":
        return False
    letters = sum(c.isalpha() or c == " " for c in s)
    if letters / len(s) < 0.82 or re.search(r"https?://|www\.|@|\bet al\b", s):
        return False
    words = s.split()
    return len(words) >= 8 and sum(1 for w in words if w[:1].isupper()) <= max(4, len(words) // 3)


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9\-]+", text.lower()) if w not in STOP and len(w) > 2]


_DEF = [re.compile(r"^(?P<term>[A-Z][A-Za-z0-9\- ]{2,50}?)\s+(?:is|are)\s+(?:defined as|called|known as|termed|a|an|the)\b"),
        re.compile(r"\b(?:called|known as|termed|named|referred to as)\s+(?:the\s+)?(?P<term>[A-Za-z][A-Za-z0-9\- ]{2,40}?)(?=[,.;)]|\s+(?:and|or|which|that)\b|$)", re.I)]


def definition_term(sentence: str) -> str | None:
    """'A stack is a linear data structure ...' -> 'stack' (the thing being defined), when the sentence is a definition."""
    for rx in _DEF:
        m = rx.search(sentence)
        if m:
            term = m.group("term").strip(" ,;:")
            term = re.sub(r"^(?:the|a|an)\s+", "", term, flags=re.I)
            if term.split()[0].lower() in {"this", "that", "these", "those", "it", "they", "there", "here", "which", "what", "such", "each", "every", "some", "any", "all"}:
                continue                                                  # "This ordering is called ..." defines nothing by itself
            if 2 <= len(term) <= 40 and term.lower() not in STOP and len(term.split()) <= 4:
                return term
    return None


def key_terms(sentence: str, idf: dict[str, float] | None = None) -> list[str]:
    """Words or phrases in a sentence that make good blanks, best first."""
    out: list[str] = []
    d = definition_term(sentence)
    if d:
        out.append(d)
    out += [m.group(0) for m in re.finditer(r"(?<![A-Za-z])[A-Z]{2,6}(?![A-Za-z])", sentence)]                              # acronyms: BFS, DFS, CPU
    out += [m.group(0) for m in re.finditer(r"(?<=[a-z,] )[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+", sentence)]                       # Title Case phrases inside a sentence
    toks = re.findall(r"[A-Za-z][A-Za-z\-]{5,}", sentence)
    if idf:
        ranked = sorted({t for t in toks if t.lower() not in STOP and t.lower() in idf}, key=lambda t: -idf[t.lower()])
    else:
        ranked = sorted({t for t in toks if t.lower() not in STOP}, key=lambda t: -len(t))
    out += ranked[:4]
    seen, res = set(), []
    for t in out:
        k = t.lower()
        if k not in seen and k not in STOP:
            seen.add(k)
            res.append(t)
    return res
