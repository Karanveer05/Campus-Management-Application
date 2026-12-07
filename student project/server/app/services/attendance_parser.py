"""Parse an attendance sheet (CSV / XLSX) without relying on column positions.

Headers are recognised by synonym; the teacher can override the mapping in the preview step.
"""
import csv
import io
import re

from fastapi import HTTPException

SYNONYMS = {
    "roll": ["roll", "roll no", "roll number", "rollno", "roll_no", "roll no."],
    "name": ["name", "student name", "student", "full name"],
    "crn": ["crn", "class roll", "class roll no"],
    "urn": ["urn", "university roll", "university roll no", "univ roll no"],
    "attended": ["present", "attended", "classes attended", "attended classes", "lectures attended", "no of classes attended"],
    "total": ["total", "total classes", "classes held", "total lectures", "held", "conducted", "total held"],
    "percent": ["percentage", "percent", "attendance", "attendance %", "%", "attendance percentage"],
}
MAX_ROWS = 2000


def _norm(h) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9% ._]", " ", str(h or "").lower())).strip()


def _read_rows(filename: str, data: bytes) -> list[list]:
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext == "csv":
        for enc in ("utf-8-sig", "cp1252"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise HTTPException(422, "Could not read the CSV file encoding")
        try:
            dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return [r for r in csv.reader(io.StringIO(text), dialect)]
    if ext == "xlsx":
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            return [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
        except Exception:
            raise HTTPException(422, "Could not read the Excel file. Re-save it as .xlsx or .csv and try again.")
    raise HTTPException(415, "Only .csv and .xlsx attendance files can be read automatically right now. "
                             "For PDF or .xls, export the sheet to CSV/XLSX first.")


def detect_mapping(header: list) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for i, h in enumerate(header):
        n = _norm(h)
        for field, names in SYNONYMS.items():
            if field not in mapping and n in names:
                mapping[field] = i
    return mapping


def _num(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(str(v).replace("%", "").strip())
    except ValueError:
        return None


def parse_sheet(filename: str, data: bytes, override: dict[str, int] | None = None) -> dict:
    rows = _read_rows(filename, data)
    rows = [r for r in rows if any(str(c or "").strip() for c in r)]
    if not rows:
        raise HTTPException(422, "The file is empty")
    # header = the row among the first 15 that matches the most known columns
    best_i, best = 0, {}
    for i, r in enumerate(rows[:15]):
        m = detect_mapping(r)
        if len(m) > len(best):
            best_i, best = i, m
    header = [str(c or "") for c in rows[best_i]]
    mapping = {k: v for k, v in (override or best).items() if 0 <= v < len(header)}
    if not any(k in mapping for k in ("roll", "name", "crn", "urn")):
        raise HTTPException(422, "Could not find a student column (Roll No / Name / CRN / URN). Choose the columns manually.")
    body = rows[best_i + 1: best_i + 1 + MAX_ROWS]
    out = []
    for n, r in enumerate(body, start=best_i + 2):
        cell = lambda f: (str(r[mapping[f]]).strip() if f in mapping and mapping[f] < len(r) and r[mapping[f]] is not None else "")
        attended, total, pct = _num(cell("attended")), _num(cell("total")), _num(cell("percent"))
        issues = []
        if total is not None and attended is None and pct is not None:
            attended = round(total * pct / 100)
        if total is None and attended is not None and pct:
            total = round(attended * 100 / pct)
        if attended is None or total is None:
            issues.append("Missing attended/total classes")
        else:
            attended, total = int(attended), int(total)
            if attended < 0 or total < 0 or attended > total:
                issues.append("Attended cannot exceed total")
        out.append({"row": n, "roll": cell("roll"), "name": cell("name"), "crn": cell("crn"), "urn": cell("urn"),
                    "attended": attended, "total": total, "issues": issues})
    return {"header": header, "mapping": mapping, "rows": out, "truncated": len(rows) - best_i - 1 > MAX_ROWS}
