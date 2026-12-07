"""Self study planning: which units each exam covers, how many hours each topic gets, which day it is on, and which clock times are free.

How the plan is made
  * MST 1 covers Part A of the syllabus, MST 2 Part B, the final exam everything; the student can change the units of any exam.
  * each unit gets study hours in proportion to the lecture hours the syllabus gives it; the final exam gives units already studied for an MST a shorter revision.
  * the hours are scaled to the days and hours a day the student has, then spread over the days, the nearest exam first, with revision just before each exam.
"""
import json
import math
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

KINDS = {"mst1": "MST 1", "mst2": "MST 2", "final": "Final exam"}
STUDY_PER_LECTURE_HOUR = 0.75          # self-study hours per lecture hour of a unit
REVISION_DAYS = 3
MAX_BLOCK = 2.0
MIN_BLOCK = 0.5


def mins(t: str) -> int:
    return int(t[:2]) * 60 + int(t[3:5])


def hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


# ---------------------------------------------------------------------------------- what each exam covers
def unit_parts(units: list[dict]) -> dict[int, str]:
    """Part A / Part B of each unit: as the syllabus marks it when it does, otherwise the first half of the units is Part A."""
    nos = [u["no"] for u in units]
    half = math.ceil(len(nos) / 2)
    return {u["no"]: (u.get("part") or ("A" if i < half else "B")) for i, u in enumerate(units)}


def default_scope(units: list[dict]) -> dict[str, list[int]]:
    parts = unit_parts(units)
    return {"mst1": [n for n, p in parts.items() if p == "A"], "mst2": [n for n, p in parts.items() if p == "B"], "final": [u["no"] for u in units]}


# ---------------------------------------------------------------------------------- the plan
def _groups(topics: list[str], blocks: int) -> list[list[str]]:
    """The topics of a unit in order, cut into `blocks` consecutive study sessions."""
    blocks = max(1, min(blocks, len(topics)))
    size = math.ceil(len(topics) / blocks)
    return [topics[i:i + size] for i in range(0, len(topics), size)]


def _label(group: list[str]) -> str:
    short = [t if len(t) <= 70 else t[:67].rsplit(" ", 1)[0] + "…" for t in group]
    return "; ".join(short[:2]) + (f" (+{len(group) - 2} more)" if len(group) > 2 else "")


def build_tasks(subject: str, key: str, units: list[dict], exams: dict[str, dict], today: date, weights: dict[int, float] | None = None) -> tuple[list[dict], list[str]]:
    """Every study task of one subject: unit sessions before each exam and revision just before it. `exams`: kind -> {date, units}."""
    tasks: list[dict] = []
    notes: list[str] = []
    by_no = {u["no"]: u for u in units}
    done_units: set[int] = set()
    prev_date = today
    for order, kind in enumerate(k for k in ("mst1", "mst2", "final") if k in exams):
        ex = exams[kind]
        exam_day = date.fromisoformat(ex["date"])
        if exam_day < today:
            notes.append(f"{subject}: the {KINDS[kind]} date has already passed, so it is left out.")
            continue
        scope = [by_no[n] for n in ex["units"] if n in by_no]
        start = max(today, prev_date if kind != "mst1" else today)
        last_study = exam_day - timedelta(days=1)
        for u in scope:
            topics = u.get("topics") or [u["title"]]
            hours = max(1.0, min(8.0, (u.get("hours") or max(2, len(topics))) * STUDY_PER_LECTURE_HOUR * (weights or {}).get(u["no"], 1.0)))
            first_time = u["no"] not in done_units
            need = hours if first_time else hours * 0.4                                    # a unit studied for an earlier exam is only revised
            sessions = max(1, round(need / 1.25))
            for g in _groups(topics, sessions):
                tasks.append({"subject": subject, "subject_key": key, "kind": kind, "exam_date": ex["date"], "unit_no": u["no"], "topic": _label(g) if first_time else f"Revise: {_label(g)}",
                              "revision": not first_time, "hours": need / sessions, "earliest": start, "deadline": last_study, "order": order * 100 + u["no"]})
            if first_time:
                done_units.add(u["no"])
        # revision just before the exam: one short session per unit in scope
        for u in scope:
            tasks.append({"subject": subject, "subject_key": key, "kind": kind, "exam_date": ex["date"], "unit_no": u["no"], "topic": f"Revision: Unit {u['no']} {u['title']}",
                          "revision": True, "hours": 0.5, "earliest": max(start, exam_day - timedelta(days=max(REVISION_DAYS, math.ceil(len(scope) / 2)))), "deadline": last_study, "order": order * 100 + 50 + u["no"]})
        prev_date = exam_day + timedelta(days=1)
    return tasks, notes


def _parts(hours: float) -> list[float]:
    """A task's hours as sessions of at most 2 hours, as equal as half-hours allow (2.5 -> 1.5 + 1.0)."""
    total = max(MIN_BLOCK, round(hours * 2) / 2)
    n = math.ceil(total / MAX_BLOCK)
    out, left = [], total
    for i in range(n):
        h = math.ceil(left / (n - i) * 2) / 2
        out.append(min(h, left))
        left -= out[-1]
    return [h for h in out if h > 0]


def _place(parts_of: list[dict], days: list[date], cap_per_day: float) -> list[dict]:
    """Earliest deadline first: each day is filled with the sessions whose exam is nearest, up to cap_per_day hours."""
    blocks: list[dict] = []
    left = [dict(p) for p in parts_of]
    for d in days:
        cap = cap_per_day
        for p in left:
            if p.get("placed") or p["earliest"] > d or p["deadline"] < d or cap < MIN_BLOCK:
                continue
            piece = p["hours"] if p["hours"] <= cap + 1e-9 else math.floor(cap * 2) / 2          # a session that does not fit whole is cut: the rest waits for the next day
            if piece < p["hours"] and p["hours"] - piece < MIN_BLOCK:
                piece = p["hours"] - MIN_BLOCK
            if piece < MIN_BLOCK:
                continue
            blocks.append({"subject": p["subject"], "subject_key": p["subject_key"], "exam_kind": p["kind"], "exam_date": p["exam_date"], "unit_no": p["unit_no"], "topic": p["topic"],
                           "revision": p["revision"], "day": d.isoformat(), "hours": piece})
            p["hours"] -= piece
            p["placed"] = p["hours"] < 0.01
            if not p["placed"] and "(continued)" not in p["topic"]:
                p["topic"] += " (continued)"
            cap -= piece
    return blocks, [p for p in left if not p.get("placed")]


def schedule(tasks: list[dict], today: date, hours_per_day: float) -> tuple[list[dict], dict]:
    """Spread the tasks over the days, the nearest exam first, in sessions of at most 2 hours. The hours are first scaled to the time there is (never below
    40% or above 160% of the syllabus' own measure). With time to spare the work is spread evenly instead of piled into the first days."""
    if not tasks:
        return [], {"needed": 0, "available": 0, "scale": 1.0, "unscheduled": 0}
    last = max(t["deadline"] for t in tasks)
    days = [today + timedelta(days=i) for i in range(max(0, (last - today).days) + 1)]
    scale = 1.6
    for d in sorted({t["deadline"] for t in tasks}):
        need = sum(t["hours"] for t in tasks if t["deadline"] <= d)
        have = hours_per_day * (max(0, (d - today).days) + 1)
        scale = min(scale, have / need if need else 1.6)
    scale = max(0.4, min(1.6, scale))
    parts_of = []
    for t in sorted(tasks, key=lambda t: (t["deadline"], t["order"])):
        hs = _parts(t["hours"] * (min(scale, 1.0) if t["revision"] else scale))
        for i, h in enumerate(hs, 1):
            parts_of.append(dict(t, hours=h, topic=t["topic"] if len(hs) == 1 else f"{t['topic']} (part {i} of {len(hs)})"))
    total = sum(p["hours"] for p in parts_of)
    relaxed = max(1.0, min(hours_per_day, math.ceil(total / len(days) * 1.5 * 2) / 2))              # an even pace when there is room
    blocks, rest = _place(parts_of, days, relaxed)
    if rest and relaxed < hours_per_day:
        blocks, rest = _place(parts_of, days, hours_per_day)
    info = {"needed": round(sum(t["hours"] for t in tasks), 1), "available": round(hours_per_day * len(days), 1), "scale": round(scale, 2), "unscheduled": len(rest), "left_out": [f"{p['subject']}: {p['topic']}" for p in rest][:8], "per_day": relaxed if not rest or relaxed >= hours_per_day else hours_per_day}
    return blocks, info


# ---------------------------------------------------------------------------------- free clock times
def busy_intervals(db: Session, user_id: int, day: date, skip_block_id: int | None = None, skip_fitness: bool = False) -> list[dict]:
    """Everything on that day that takes the student's time, with a reason: classes, timed events, meetings, exams, timed to-dos, other study blocks."""
    from ..models import Event, EventRecipient, Exam, ExamRecipient, MeetingMember, Meeting, StudyBlock, TimetableEntry, Todo
    iso = day.isoformat()
    out: list[dict] = []

    def add(s: str | None, e: str | None, why: str, kind: str, title: str, sub: str = ""):
        if s and e and mins(s) < mins(e):
            out.append({"start": s, "end": e, "why": why, "kind": kind, "title": title, "sub": sub})
    for t in db.scalars(select(TimetableEntry).where(TimetableEntry.owner_id == user_id, TimetableEntry.day == day.weekday())):
        add(t.start, t.end, f"Class: {t.subject}", "break" if t.kind == "break" else "class", t.subject, t.kind or "")
    for ev in db.scalars(select(Event).join(EventRecipient, EventRecipient.event_id == Event.id).where(EventRecipient.student_id == user_id, Event.start_date <= iso, Event.end_date >= iso)):
        if ev.kind != "holiday":
            add(ev.start_time, ev.end_time, f"Event: {ev.title}", "event", ev.title)
    for ex in db.scalars(select(Exam).join(ExamRecipient, ExamRecipient.exam_id == Exam.id).where(ExamRecipient.student_id == user_id, Exam.exam_date == iso)):
        add(ex.start, ex.end, f"Exam: {ex.name}", "exam", ex.name)
    lo, hi = datetime.combine(day, datetime.min.time()), datetime.combine(day, datetime.max.time())
    for m in db.scalars(select(Meeting).join(MeetingMember, MeetingMember.meeting_id == Meeting.id).where(MeetingMember.user_id == user_id, Meeting.scheduled_at >= lo, Meeting.scheduled_at <= hi)):
        start = m.scheduled_at.strftime("%H:%M")
        add(start, hhmm(min(23 * 60 + 59, mins(start) + 60)), f"Meeting: {m.title}", "meeting", m.title)
    for td in db.scalars(select(Todo).where(Todo.user_id == user_id, Todo.due_date == iso, Todo.due_time.is_not(None), Todo.status != "done")):
        add(hhmm(max(0, mins(td.due_time) - 60)), td.due_time, f"To-do: {td.title}", "todo", td.title)
    for b in db.scalars(select(StudyBlock).where(StudyBlock.user_id == user_id, StudyBlock.day == iso, StudyBlock.start.is_not(None), StudyBlock.status != "skipped")):
        if b.id != skip_block_id:
            add(b.start, b.end, f"Self study: {b.topic[:40]}", "study", b.topic, b.subject)
    if not skip_fitness:                                           # the gym session and the meals the Gym Planner placed
        from ..models import FitnessSlot
        names = {"gym": "Gym", "breakfast": "Breakfast", "lunch": "Lunch", "snack": "Evening snack", "dinner": "Dinner", "pre": "Pre-workout snack", "post": "Post-workout meal"}
        for f in db.scalars(select(FitnessSlot).where(FitnessSlot.user_id == user_id, FitnessSlot.day == iso, FitnessSlot.start.is_not(None))):
            add(f.start, f.end, ("Gym" if f.key == "gym" else f"Meal: {names.get(f.key, f.key)}"), "gym" if f.key == "gym" else "meal", names.get(f.key, f.key))
    return sorted(out, key=lambda x: mins(x["start"]))


def free_intervals(busy: list[dict], window: tuple[str, str], min_minutes: int = 30) -> list[dict]:
    ws, we = mins(window[0]), mins(window[1])
    cur, free = ws, []
    for b in sorted(busy, key=lambda x: mins(x["start"])):
        bs, be = mins(b["start"]), mins(b["end"])
        if bs > cur:
            free.append((cur, min(bs, we)))
        cur = max(cur, be)
        if cur >= we:
            break
    if cur < we:
        free.append((cur, we))
    return [{"start": hhmm(a), "end": hhmm(b), "minutes": b - a} for a, b in free if b - a >= min_minutes]


def slot_options(free: list[dict], hours: float, step: int = 30) -> list[dict]:
    """Start times (every 30 minutes) at which `hours` of study fits inside a free interval."""
    need = round(hours * 60)
    out = []
    for f in free:
        s, e = mins(f["start"]), mins(f["end"])
        first = s if s % step == 0 else s + (step - s % step)
        for st in range(first, e - need + 1, step):
            out.append({"start": hhmm(st), "end": hhmm(st + need)})
    return out


def clash(busy: list[dict], start: str, end: str) -> list[dict]:
    a, b = mins(start), mins(end)
    return [x for x in busy if mins(x["start"]) < b and a < mins(x["end"])]


# ---------------------------------------------------------------------------------- the weekly routine: chosen days and time for each subject
HORIZON_DAYS = 84                      # with no exam date the plan covers the next 12 weeks
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def to_clock(t: str) -> str:
    h, m = divmod(mins(t), 60)
    return f"{(h % 12) or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


def general_tasks(subject: str, key: str, units: list[dict], today: date, weights: dict[int, float] | None = None) -> list[dict]:
    """The topics of every unit in syllabus order, for a subject with no exam date: there is no deadline but the horizon."""
    tasks = []
    for u in units:
        topics = u.get("topics") or [u["title"]]
        need = max(1.0, min(8.0, (u.get("hours") or max(2, len(topics))) * STUDY_PER_LECTURE_HOUR * (weights or {}).get(u["no"], 1.0)))
        groups = _groups(topics, max(1, round(need / 1.25)))
        for g in groups:
            tasks.append({"subject": subject, "subject_key": key, "kind": "study", "exam_date": "", "unit_no": u["no"], "topic": f"Unit {u['no']}: {_label(g)}", "revision": False,
                          "hours": need / len(groups), "earliest": today, "deadline": today + timedelta(days=HORIZON_DAYS), "order": u["no"]})
    return tasks


def time_for(db: Session, user_id: int, day: date, start: str, hours: float, window: tuple[str, str], extra: list[dict]) -> tuple[str, float, str] | None:
    """The clock time for a routine session on one day: the time the student chose when nothing is on then, else the nearest free time in their study window
    (shorter if need be). Returns (start, hours, why it moved) or None when the day has no free stretch."""
    busy = busy_intervals(db, user_id, day) + extra
    want = round(hours * 60)
    first = mins(start)
    if first + want <= 23 * 60 + 59 and not clash(busy, start, hhmm(first + want)):
        return start, hours, ""
    hit = clash(busy, start, hhmm(min(23 * 60 + 59, first + want)))
    free = free_intervals(busy, window)
    h = hours
    while h >= MIN_BLOCK:
        opts = slot_options(free, h)
        if opts:
            best = min(opts, key=lambda o: abs(mins(o["start"]) - first))
            return best["start"], h, hit[0]["why"] if hit else "outside your free time"
        h -= 0.5
    return None


def routine_plan(db: Session, user_id: int, today: date, now_min: int, subjects: list[dict], routines: dict[str, dict], exams: dict[str, dict], window_of) -> tuple[list[dict], dict]:
    """Put each subject's topics into the weekly sessions the student chose. A session that clashes with a class or anything else moves to the nearest free time
    that day, or is dropped when the day has none. subjects: [{title,key,units}]; routines: key -> {days, start, hours}; exams: key -> {kind: {date, units}}."""
    blocks: list[dict] = []
    taken: dict[str, list[dict]] = defaultdict(list)           # what this build has already put on each day
    info = {"subjects": [], "moved": [], "dropped": [], "notes": []}
    for sub in subjects:
        rt = routines.get(sub["key"])
        if not rt:
            continue
        ex = exams.get(sub["key"])
        if ex:
            tasks, notes = build_tasks(sub["title"], sub["key"], sub["units"], ex, today, sub.get("weights"))
            info["notes"] += notes
        else:
            tasks = general_tasks(sub["title"], sub["key"], sub["units"], today, sub.get("weights"))
        if not tasks:
            continue
        last = max(t["deadline"] for t in tasks)
        parts = []
        for t in sorted(tasks, key=lambda t: (t["deadline"], t["order"])):
            hs = _parts(t["hours"])
            for i, h in enumerate(hs, 1):
                parts.append(dict(t, hours=h, topic=t["topic"] if len(hs) == 1 else f"{t['topic']} (part {i} of {len(hs)})"))
        needed = round(sum(p["hours"] for p in parts), 1)
        placed_h, sessions = 0.0, 0
        d = today
        while d <= last and any(not p.get("placed") for p in parts):
            if d.weekday() in rt["days"] and not (d == today and mins(rt["start"]) < now_min):
                got = time_for(db, user_id, d, rt["start"], rt["hours"], window_of(d), taken[d.isoformat()])
                if got is None:
                    info["dropped"].append(f"{sub['title']} on {d.strftime('%a %d %b')}: nothing free")
                else:
                    start, cap, why = got
                    if why:
                        info["moved"].append(f"{sub['title']} on {d.strftime('%a %d %b')} moved to {to_clock(start)} ({why})")
                    cursor, left = mins(start), cap
                    for p in parts:
                        if p.get("placed") or p["earliest"] > d or p["deadline"] < d or left < MIN_BLOCK:
                            continue
                        piece = p["hours"] if p["hours"] <= left + 1e-9 else math.floor(left * 2) / 2
                        if piece < p["hours"] and p["hours"] - piece < MIN_BLOCK:
                            piece = p["hours"] - MIN_BLOCK
                        if piece < MIN_BLOCK:
                            continue
                        a, b = cursor, cursor + round(piece * 60)
                        blocks.append({"subject": p["subject"], "subject_key": p["subject_key"], "exam_kind": p["kind"], "exam_date": p["exam_date"], "unit_no": p["unit_no"], "topic": p["topic"],
                                       "revision": p["revision"], "day": d.isoformat(), "hours": piece, "start": hhmm(a), "end": hhmm(b)})
                        taken[d.isoformat()].append({"start": hhmm(a), "end": hhmm(b), "why": "Self study", "kind": "study", "title": "", "sub": ""})
                        p["hours"] -= piece
                        p["placed"] = p["hours"] < 0.01
                        if not p["placed"] and "(continued)" not in p["topic"]:
                            p["topic"] += " (continued)"
                        cursor, left = b, left - piece
                        placed_h += piece
                        sessions += 1
            d += timedelta(days=1)
        rest = [p for p in parts if not p.get("placed")]
        info["subjects"].append({"subject": sub["title"], "needed": needed, "placed": round(placed_h, 1), "sessions": sessions, "left": len(rest), "per_week": rt["hours"] * len(rt["days"]),
                                 "left_out": [p["topic"] for p in rest][:4], "until": last.isoformat()})
    return blocks, info
