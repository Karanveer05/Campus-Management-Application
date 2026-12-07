"""The Excel workbook and the ZIP a teacher downloads: one well-structured file per form, with the students' details beside their answers."""
import io
import re
import zipfile
from collections import Counter
from copy import copy
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import formtools

HEAD_FILL = PatternFill("solid", fgColor="1F3A8A")
HEAD_FONT = Font(bold=True, color="FFFFFF")
BAND_FILL = PatternFill("solid", fgColor="EEF2FF")
GOOD, BAD, WARN = PatternFill("solid", fgColor="DCFCE7"), PatternFill("solid", fgColor="FEE2E2"), PatternFill("solid", fgColor="FEF9C3")
THIN = Side(style="thin", color="D1D5DB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
STATUS = {"submitted": "Submitted", "inprogress": "Started, not submitted", "notstarted": "Not started"}
DETAIL_COLS = ["Name", "Roll No", "CRN", "URN", "Branch", "Year", "Section", "Subsection", "Email"]


RISKY_START = ("=", "+", "-", "@", "\t", "\r")


def harden(wb) -> None:
    """Formula injection: a name or an answer typed as =HYPERLINK(...) is saved by openpyxl as a FORMULA, which Excel would run. Every text cell that starts with
    = + - @ is forced to be saved as plain text instead (it still shows exactly what was typed). Run on every workbook just before it is saved."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value[:1] in RISKY_START:
                    c.data_type = "s"


def csv_safe(v):
    """The same rule for a CSV: Excel runs a CSV cell that starts with = + - @, so such text gets a leading apostrophe. Numbers and empty cells are left alone."""
    return ("'" + v) if isinstance(v, str) and v[:1] in RISKY_START else v


def local(dt: datetime | None, offset_min: int) -> str:
    return (dt + timedelta(minutes=offset_min)).strftime("%d %b %Y %H:%M") if dt else ""


def _detail(s: dict) -> list:
    return [s["name"], s["roll"], s["crn"] or "", s["urn"] or "", s["branch"], s["year"], s["section"], s["subsection"] or "", s["email"]]


def _header(ws, row: int, titles: list[str]) -> None:
    for i, t in enumerate(titles, 1):
        c = ws.cell(row=row, column=i, value=t)
        c.fill, c.font, c.border = HEAD_FILL, HEAD_FONT, BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 32


def _widths(ws, minimum=8, maximum=48) -> None:
    for col in ws.columns:
        longest = max((len(str(c.value).split("\n")[0]) if c.value is not None else 0) for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = max(minimum, min(maximum, longest + 2))


def _body(ws, start: int, rows: list[list]) -> None:
    styles = {}  # plain and banded: styled once, then copied (setting styles per cell is slow on big sheets)
    for r, vals in enumerate(rows, start):
        band = (r - start) % 2
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=r, column=c, value=v)
            if band in styles:
                cell._style = copy(styles[band])
                continue
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if band:
                cell.fill = BAND_FILL
            styles[band] = copy(cell._style)


def build_workbook(form: dict, questions: list[dict], rows: list[dict], offset_min: int = 330) -> bytes:
    """form: title, kind, subject, teacher, created_at, opens_at, closes_at, compulsory, time_limit_min, max_attempts, audience (text), generated_at.
    questions: id, qtype, text, required, marks, config. rows: one per student the form was sent to (see the router)."""
    quiz = form["kind"] == "quiz"
    wb = Workbook()
    submitted = [r for r in rows if r["status"] == "submitted"]
    pending = [r for r in rows if r["status"] != "submitted"]
    scored = [r for r in submitted if r["score"] is not None and r["max"]]
    pct = [100 * r["score"] / r["max"] for r in scored]

    # ---- Summary
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = form["title"]
    ws["A1"].font = Font(bold=True, size=16, color="1F3A8A")
    ws.merge_cells("A1:B1")
    info = [("Type", {"quiz": "Quiz (graded)", "feedback": "Feedback" + (" (anonymous: answers have no names)" if form.get("anonymous") else ""), "submission": "Submission",
                      "survey": "Survey / poll"}.get(form["kind"], "Form")), ("Subject", form["subject"] or "—"), ("Created by", form["teacher"]), ("Created on", local(form["created_at"], offset_min)),
            ("Opens", local(form["opens_at"], offset_min) or "Immediately"), ("Closes", local(form["closes_at"], offset_min) or "No deadline"), ("Compulsory", "Yes: every student must fill it" if form["compulsory"] else "No"),
            ("Time limit", f"{form['time_limit_min']} minutes" if form["time_limit_min"] else "None"), ("Attempts allowed", form["max_attempts"]), ("Sent to", form["audience"] or "—"),
            ("", ""), ("Students it was sent to", len(rows)), ("Submitted", len(submitted)), ("Started, not submitted", sum(1 for r in pending if r["status"] == "inprogress")),
            ("Not started", sum(1 for r in pending if r["status"] == "notstarted")), ("Submission rate", f"{round(100 * len(submitted) / len(rows))}%" if rows else "—")]
    if quiz:
        info += [("", ""), ("Average score", f"{round(sum(pct) / len(pct), 1)}%" if pct else "—"), ("Highest score", f"{round(max(pct), 1)}%" if pct else "—"), ("Lowest score", f"{round(min(pct), 1)}%" if pct else "—"),
                 ("Waiting for the teacher's marks", sum(1 for r in submitted if r["needs_review"]))]
    info += [("", ""), ("Report made on", local(form["generated_at"], offset_min))]
    for i, (k, v) in enumerate(info, 3):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws.cell(row=i, column=2, value=v).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 34, 60

    # ---- Responses
    ws = wb.create_sheet("Responses")
    qcols = [f"Q{i}. {q['text']}" for i, q in enumerate(questions, 1)]
    tail = ["Score", "Out of", "Percentage", "Marking"] if quiz else []
    titles = ["#"] + DETAIL_COLS + ["Status", "Attempt", "Submitted at"] + qcols + tail
    _header(ws, 1, titles)
    anon = bool(form.get("anonymous"))
    order = sorted(submitted, key=lambda r: (r["student"]["year"], r["student"]["branch"], r["student"]["section"], r["student"]["roll"]))
    if anon:                                                                                # anonymous feedback: no names, and an order that does not follow the class list
        order = sorted(submitted, key=lambda r: hash((r["response_id"], "c365")))
    body = []
    for n, r in enumerate(order, 1):
        cells = []
        for q in questions:
            v = r["answers"].get(q["id"])
            if q["qtype"] == "file":
                cells.append("\n".join(r["files"].get(q["id"], [])))
            elif q["qtype"] in ("number", "scale") and not formtools.is_empty(v):                    # real numbers and dates, so the teacher can sort, filter and add them up
                cells.append(v)
            elif q["qtype"] == "date" and not formtools.is_empty(v):
                cells.append(date.fromisoformat(v))
            else:
                cells.append(formtools.display(q["qtype"], v))
        extra = []
        if quiz:
            extra = [r["score"], r["max"], round(100 * r["score"] / r["max"], 1) if r["score"] is not None and r["max"] else "", "Waiting for teacher" if r["needs_review"] else "Marked"]
        who = ["Anonymous"] + [""] * (len(DETAIL_COLS) - 1) if anon else _detail(r["student"])
        body.append([n] + who + [STATUS[r["status"]] + (" (timer ran out)" if r["timed_out"] else ""), r["attempt"], "" if anon else local(r["submitted_at"], offset_min)] + cells + extra)
    _body(ws, 2, body)
    ws.freeze_panes = ws.cell(row=2, column=3)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(titles))}{max(2, len(body) + 1)}"
    _widths(ws)
    for i in range(len(DETAIL_COLS) + 5, len(titles) - len(tail) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 30
    if quiz:                                                                                # colour the percentage: green from 60, red below
        pcol = len(titles) - 1
        for r in range(2, len(body) + 2):
            v = ws.cell(row=r, column=pcol).value
            if isinstance(v, (int, float)):
                ws.cell(row=r, column=pcol).fill = GOOD if v >= 60 else BAD if v < 40 else WARN
    if not body:
        ws.cell(row=2, column=1, value="No one has submitted yet.")

    # ---- Not submitted
    ws = wb.create_sheet("Not submitted")
    titles = ["#"] + DETAIL_COLS + ["Status", "Compulsory?"]
    _header(ws, 1, titles)
    body = [[n] + _detail(r["student"]) + [STATUS[r["status"]], "Yes" if form["compulsory"] else "No"]
            for n, r in enumerate(sorted(pending, key=lambda r: (r["student"]["year"], r["student"]["branch"], r["student"]["section"], r["student"]["roll"])), 1)]
    _body(ws, 2, body)
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(titles))}{max(2, len(body) + 1)}"
    _widths(ws)
    if not body:
        ws.cell(row=2, column=1, value="Everyone has submitted.")

    # ---- Question stats
    ws = wb.create_sheet("Question stats")
    titles = ["#", "Question", "Type", "Required", "Answered", "Skipped"] + (["Marks", "Answered correctly"] if quiz else []) + ["Answers"]
    _header(ws, 1, titles)
    body = []
    for i, q in enumerate(questions, 1):
        vals = [r["answers"].get(q["id"]) for r in submitted] if q["qtype"] != "file" else [r["files"].get(q["id"]) for r in submitted]
        answered = [v for v in vals if not formtools.is_empty(v)]
        detail = ""
        if q["qtype"] in formtools.CHOICE or q["qtype"] == "scale":
            counts = Counter()
            for v in answered:
                for item in (v if isinstance(v, list) else [v]):
                    counts[str(item)] += 1
            labels = q["config"].get("options") or [str(n) for n in range(q["config"].get("min", 1), q["config"].get("max", 5) + 1)]
            detail = "\n".join(f"{o}: {counts.get(o, 0)} ({round(100 * counts.get(o, 0) / len(answered))}%)" if answered else f"{o}: 0" for o in labels)
        elif q["qtype"] == "number" and answered:
            nums = [float(v) for v in answered]
            detail = f"Smallest {min(nums):g} · Average {sum(nums) / len(nums):.2f} · Largest {max(nums):g}"
        elif q["qtype"] == "file":
            detail = f"{sum(len(v) for v in answered)} files from {len(answered)} students"
        elif answered:
            detail = f"{len(answered)} written answers"
        row = [i, q["text"], formtools.LABELS[q["qtype"]], "Yes" if q["required"] else "No", len(answered), len(submitted) - len(answered)]
        if quiz:
            graded = [r for r in submitted if str(q["id"]) in r["marks"]] if q["marks"] else []
            row += [q["marks"] or "", f"{sum(1 for r in graded if r['marks'][str(q['id'])] >= q['marks'])} of {len(graded)}" if graded else ""]
        body.append(row + [detail])
    _body(ws, 2, body)
    ws.freeze_panes = "C2"
    _widths(ws, maximum=60)
    ws.column_dimensions[get_column_letter(len(titles))].width = 60

    harden(wb)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def safe(name: str) -> str:
    return re.sub(r"[^\w.\- ]+", "_", name).strip(" .")[:60] or "file"


def build_zip(xlsx_name: str, xlsx: bytes, files: list[tuple[str, Path]]) -> bytes:
    """The workbook and the uploaded files in one ZIP. `files`: (name inside the ZIP, where it is on disk)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(xlsx_name, xlsx)
        seen: set[str] = set()
        for arc, path in files:
            if not path.is_file():
                continue
            name, n = arc, 1
            while name in seen:
                stem, dot, ext = arc.rpartition(".")
                name = f"{stem}_{n}.{ext}" if dot else f"{arc}_{n}"
                n += 1
            seen.add(name)
            z.write(path, "files/" + name)
    return buf.getvalue()
