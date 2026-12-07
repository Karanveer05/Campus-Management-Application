"""The rules of forms and quizzes, as plain functions: checking a question a teacher wrote, checking and cleaning a student's answer, and marking it."""
import json
import re
from datetime import date

QTYPES = ("short", "paragraph", "single", "multi", "dropdown", "number", "date", "yesno", "scale", "file")
CHOICE = ("single", "multi", "dropdown", "yesno")
FILE_TYPES = (".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".txt", ".pptx")
MAX_QUESTIONS = 60
LABELS = {"short": "Short answer", "paragraph": "Paragraph", "single": "Multiple choice", "multi": "Tick boxes", "dropdown": "Dropdown", "number": "Number", "date": "Date", "yesno": "Yes / No",
          "scale": "Rating scale", "file": "File upload"}


class FormError(ValueError):
    """A problem a person can fix: the message is shown to them as it is."""


def _num(v, what):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        raise FormError(f"{what} must be a number.")


def clean_question(q: dict, quiz: bool) -> dict:
    """A question as the teacher sent it, checked and reduced to {qtype, text, help, required, marks, config}. Raises FormError with a clear message."""
    qtype = q.get("qtype")
    if qtype not in QTYPES:
        raise FormError("Choose a question type.")
    text = (q.get("text") or "").strip()
    if not text:
        raise FormError("Every question needs its text.")
    if len(text) > 1000:
        raise FormError("A question can be 1000 characters at most.")
    marks = _num(q.get("marks"), "Marks") or 0.0
    if marks < 0 or marks > 1000:
        raise FormError("Marks must be between 0 and 1000.")
    cfg_in, cfg = q.get("config") or {}, {}
    label = f"“{text[:40]}”"
    if qtype in ("single", "multi", "dropdown"):
        opts = [str(o).strip() for o in cfg_in.get("options", []) if str(o).strip()]
        if len(opts) < 2:
            raise FormError(f"{label} needs at least two options.")
        if len(set(o.lower() for o in opts)) != len(opts):
            raise FormError(f"{label} has the same option twice.")
        if len(opts) > 30 or any(len(o) > 200 for o in opts):
            raise FormError(f"{label}: at most 30 options of 200 characters.")
        cfg["options"] = opts
        correct = [str(c).strip() for c in cfg_in.get("correct", [])]
    elif qtype == "yesno":
        cfg["options"] = ["Yes", "No"]
        correct = [str(c).strip() for c in cfg_in.get("correct", [])]
    elif qtype == "short":
        correct = [str(c).strip() for c in cfg_in.get("correct", []) if str(c).strip()]
        cfg["max_len"] = 300
    elif qtype == "paragraph":
        correct, cfg["max_len"] = [], 5000
    elif qtype == "number":
        lo, hi = _num(cfg_in.get("min"), "The smallest number"), _num(cfg_in.get("max"), "The largest number")
        if lo is not None and hi is not None and lo > hi:
            raise FormError(f"{label}: the smallest number is above the largest.")
        cfg.update(min=lo, max=hi, integer=bool(cfg_in.get("integer")), tolerance=max(0.0, _num(cfg_in.get("tolerance"), "The tolerance") or 0.0))
        ans = _num((cfg_in.get("correct") or [None])[0] if isinstance(cfg_in.get("correct"), list) else cfg_in.get("correct"), "The correct number")
        correct = [] if ans is None else [ans]
    elif qtype == "date":
        for k in ("min", "max"):
            v = cfg_in.get(k)
            if v:
                try:
                    date.fromisoformat(v)
                except ValueError:
                    raise FormError(f"{label}: that is not a real date.")
                cfg[k] = v
        correct = []
    elif qtype == "scale":
        lo, hi = int(_num(cfg_in.get("min", 1), "The scale start") or 0), int(_num(cfg_in.get("max", 5), "The scale end") or 5)
        if lo not in (0, 1) or not 2 <= hi <= 10 or hi <= lo:
            raise FormError(f"{label}: a scale runs from 0 or 1 up to at most 10.")
        cfg.update(min=lo, max=hi, low=str(cfg_in.get("low", ""))[:40], high=str(cfg_in.get("high", ""))[:40])
        correct = []
    else:                                                                                   # file
        types = [t.lower() if t.startswith(".") else "." + t.lower() for t in cfg_in.get("types", []) if str(t).strip()] or [".pdf", ".jpg", ".jpeg", ".png"]
        bad = [t for t in types if t not in FILE_TYPES]
        if bad:
            raise FormError(f"{label}: {', '.join(bad)} cannot be uploaded. Allowed: {', '.join(FILE_TYPES)}.")
        cfg.update(types=sorted(set(types)), max_mb=min(10, max(1, int(_num(cfg_in.get("max_mb", 5), "The size limit") or 5))), max_files=min(5, max(1, int(_num(cfg_in.get("max_files", 1), "The number of files") or 1))))
        correct = []
    if correct:
        if qtype in ("single", "dropdown", "yesno") and len(correct) > 1:
            raise FormError(f"{label} can have only one correct answer.")
        if qtype in CHOICE and not set(correct) <= set(cfg["options"]):
            raise FormError(f"{label}: a correct answer is not one of the options.")
        cfg["correct"] = correct
    if quiz and marks > 0 and qtype in CHOICE and not correct:
        raise FormError(f"{label} has marks but no correct answer. Tick the correct answer, or set the marks to 0.")
    return {"qtype": qtype, "text": text, "help": (q.get("help") or "").strip()[:500], "required": bool(q.get("required")), "marks": marks if quiz else 0.0, "config": cfg}


def clean_questions(raw: list[dict], quiz: bool) -> list[dict]:
    if not raw:
        raise FormError("Add at least one question.")
    if len(raw) > MAX_QUESTIONS:
        raise FormError(f"A form can have {MAX_QUESTIONS} questions at most.")
    return [clean_question(q, quiz) for q in raw]


def is_empty(value) -> bool:
    return value is None or value == "" or value == [] or (isinstance(value, str) and not value.strip())


def clean_answer(qtype: str, cfg: dict, required: bool, value, file_count: int = 0):
    """A student's answer, checked against its question and cleaned. Returns None for 'no answer'. Raises FormError with a message for the student."""
    if qtype == "file":
        if required and file_count < 1:
            raise FormError("Upload a file for this question.")
        return None
    if is_empty(value):
        if required:
            raise FormError("This question is required.")
        return None
    if qtype in ("single", "dropdown", "yesno"):
        if not isinstance(value, str) or value not in cfg["options"]:
            raise FormError("Choose one of the options.")
        return value
    if qtype == "multi":
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value) or not set(value) <= set(cfg["options"]):
            raise FormError("Choose from the options.")
        return [o for o in cfg["options"] if o in value]
    if qtype in ("short", "paragraph"):
        if not isinstance(value, str):
            raise FormError("Write your answer as text.")
        value = value.strip()
        if len(value) > cfg["max_len"]:
            raise FormError(f"The answer can be {cfg['max_len']} characters at most.")
        return value
    if qtype == "number":
        try:
            n = float(value)
        except (TypeError, ValueError):
            raise FormError("Enter a number.")
        if n != n or n in (float("inf"), float("-inf")):
            raise FormError("Enter a number.")
        if cfg.get("integer") and n != int(n):
            raise FormError("Enter a whole number.")
        if cfg.get("min") is not None and n < cfg["min"]:
            raise FormError(f"The number cannot be less than {cfg['min']:g}.")
        if cfg.get("max") is not None and n > cfg["max"]:
            raise FormError(f"The number cannot be more than {cfg['max']:g}.")
        return int(n) if n == int(n) else n
    if qtype == "date":
        try:
            d = date.fromisoformat(str(value))
        except ValueError:
            raise FormError("Enter a real date.")
        if cfg.get("min") and d < date.fromisoformat(cfg["min"]):
            raise FormError(f"The date cannot be before {cfg['min']}.")
        if cfg.get("max") and d > date.fromisoformat(cfg["max"]):
            raise FormError(f"The date cannot be after {cfg['max']}.")
        return d.isoformat()
    try:                                                                                    # scale
        n = int(value)
    except (TypeError, ValueError):
        raise FormError("Choose a rating.")
    if not cfg["min"] <= n <= cfg["max"]:
        raise FormError("Choose a rating on the scale.")
    return n


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def grade_answer(qtype: str, cfg: dict, marks: float, answer) -> float | None:
    """Marks for an answer, or None when a teacher has to give them (a text answer with no expected answer, a file, a rating...)."""
    if marks <= 0:
        return 0.0
    correct = cfg.get("correct")
    if not correct:
        return None
    if is_empty(answer):
        return 0.0
    if qtype in ("single", "dropdown", "yesno"):
        return marks if answer == correct[0] else 0.0
    if qtype == "multi":
        return marks if set(answer) == set(correct) else 0.0
    if qtype == "short":
        return marks if _norm(str(answer)) in {_norm(c) for c in correct} else 0.0
    if qtype == "number":
        return marks if abs(float(answer) - float(correct[0])) <= cfg.get("tolerance", 0) + 1e-9 else 0.0
    return None


def score_response(questions: list[dict], answers: dict, manual: dict) -> tuple[float, float, bool, dict]:
    """(score, maximum, waiting for the teacher, marks per question). `questions`: dicts with id, qtype, marks, config. `manual`: marks the teacher gave, by question id."""
    got, total, waiting, per = 0.0, 0.0, False, {}
    for q in questions:
        if q["marks"] <= 0:
            continue
        total += q["marks"]
        key = str(q["id"])
        auto = grade_answer(q["qtype"], q["config"], q["marks"], answers.get(key))
        if key in manual:
            m = min(max(float(manual[key]), 0.0), q["marks"])
        elif auto is not None:
            m = auto
        elif q["qtype"] != "file" and is_empty(answers.get(key)):
            m = 0.0                                                                         # nothing to mark
        else:
            waiting = True
            continue
        per[key] = m
        got += m
    return round(got, 2), round(total, 2), waiting, per


def display(qtype: str, answer) -> str:
    """An answer as one cell of text (for the Excel sheet and the response table)."""
    if is_empty(answer):
        return ""
    if isinstance(answer, list):
        return ", ".join(str(a) for a in answer)
    return str(answer)


def dumps(v) -> str:
    return json.dumps(v, ensure_ascii=False)
