"""Train the link finder on labelled college-site links.

    python -m scripts.train_finder            # train on app/data/finder_training.jsonl and save app/data/finder_model.joblib
    python -m scripts.train_finder --eval     # leave-one-department-out test first (does it work on a department it never saw?)

Each training row: {"dept", "text", "url", "context", "label"}, label in finder.LABELS.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.pipeline import FeatureUnion, Pipeline

from app.services import finder

DATA = Path(__file__).resolve().parent.parent / "app" / "data" / "finder_training.jsonl"


def load(path: Path = DATA) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build() -> Pipeline:
    return Pipeline([
        ("features", FeatureUnion([
            ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, lowercase=True, min_df=2)),
            ("words", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, lowercase=True, token_pattern=r"[A-Za-z][A-Za-z0-9]+")),
        ])),
        ("clf", LogisticRegression(C=20, class_weight="balanced", max_iter=2000)),
    ])


def evaluate(rows: list[dict]) -> None:
    depts = sorted({r["dept"] for r in rows})
    for held in depts:
        train = [r for r in rows if r["dept"] != held]
        test = [r for r in rows if r["dept"] == held]
        if len({r["label"] for r in train}) < 3 or not any(r["label"] != "other" for r in test):
            continue
        model = build().fit([finder.link_text(r) for r in train], [r["label"] for r in train])
        pred = model.predict([finder.link_text(r) for r in test])
        truth = [r["label"] for r in test]
        wanted = [c for c in finder.LABELS if c != "other"]
        hits = sum(1 for t, p in zip(truth, pred) if t == p and t != "other")
        total = sum(1 for t in truth if t != "other")
        false = sum(1 for t, p in zip(truth, pred) if p != "other" and t == "other")
        print(f"held-out {held:13s} found {hits}/{total} wanted links, {false} wrong picks among {len(test)} links")


def main() -> None:
    rows = load()
    print("training rows:", len(rows), dict(Counter(r["label"] for r in rows)), "departments:", sorted({r["dept"] for r in rows}))
    if "--eval" in sys.argv:
        evaluate(rows)
    model = build().fit([finder.link_text(r) for r in rows], [r["label"] for r in rows])
    print(classification_report([r["label"] for r in rows], model.predict([finder.link_text(r) for r in rows]), zero_division=0))
    finder.MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, finder.MODEL_PATH)
    print("saved", finder.MODEL_PATH)


if __name__ == "__main__":
    main()
