"""Turn the crawled links into labelled training rows.

    python -m scripts.label_corpus CORPUS_DIR

CSE is labelled by rules I checked by hand against the real site (the gold set). For the other departments the same kinds of rule only
PROPOSE candidates (written to candidates.jsonl); scripts.verify_corpus then opens them and keeps only those whose CONTENT confirms them,
so a wrong guess never becomes a training example. Everything else is labelled "other".
"""
import json
import re
import sys
from pathlib import Path

from app.services import finder

OUT = Path(__file__).resolve().parent.parent / "app" / "data" / "finder_training.jsonl"
CANDIDATES = Path(__file__).resolve().parent.parent / "app" / "data" / "finder_candidates.jsonl"
NOT_SYLLABUS = re.compile(r"\bMSE\b|day\s*wise|datesheet|date\s*sheet", re.I)


def gold_label(row: dict) -> str:
    """Rules checked by hand on the CSE site."""
    url, text = row["url"], row["text"]
    low = url.lower()
    if re.search(r"\?q=node/5$", url) and re.search(r"time\s*table", text, re.I):
        return "timetable_page"
    if low.endswith(".html") and "days_horizontal" in low and re.search(r"students?|UG|PG", text, re.I):
        return "timetable_file"
    if re.search(r"\?q=node/(16|2)$", url) and re.search(r"b\.?\s?tech|program", text, re.I):
        return "syllabus_page"
    if low.endswith(".pdf") and re.search(r"syllabus", text + " " + low, re.I) and not NOT_SYLLABUS.search(text):
        return "syllabus_file"
    return "other"


def candidate_label(row: dict) -> str:
    """A guess for other departments (needs verifying)."""
    return finder.rule_kind(row)


def main() -> None:
    corpus = Path(sys.argv[1])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    gold, cands, seen = [], [], set()
    for links in sorted(corpus.glob("*/links.jsonl")):
        for line in links.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            key = (row["dept"], row["url"], row["text"])
            if key in seen:
                continue
            seen.add(key)
            if row["dept"] == "cse":
                gold.append({**row, "label": gold_label(row)})
            else:
                guess = candidate_label(row)
                (cands if guess != "other" else gold).append({**row, "label": guess if guess != "other" else "other", "guess": guess})
    OUT.write_text("\n".join(json.dumps({k: v for k, v in r.items() if k != "guess"}, ensure_ascii=False) for r in gold) + "\n", encoding="utf-8")
    CANDIDATES.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in cands) + "\n", encoding="utf-8")
    from collections import Counter
    print("labelled:", len(gold), dict(Counter(r["label"] for r in gold)))
    print("candidates to verify:", len(cands), dict(Counter(r["guess"] for r in cands)))


if __name__ == "__main__":
    main()
