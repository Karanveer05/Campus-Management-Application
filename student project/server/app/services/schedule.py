"""Current / next class logic, derived purely from timetable rows."""
from ..models import TimetableEntry

CLASS_KINDS = ("lecture", "lab")


def _row(e: TimetableEntry, day_offset: int = 0) -> dict:
    return {"id": e.id, "day": e.day, "start": e.start, "end": e.end, "subject": e.subject, "kind": e.kind,
            "room": e.room, "teacher_name": e.teacher_name, "class_label": e.class_label, "day_offset": day_offset}


def current_and_next(entries: list[TimetableEntry], day: int, hhmm: str) -> dict:
    classes = [e for e in entries if e.kind in CLASS_KINDS]
    today = sorted((e for e in classes if e.day == day), key=lambda e: e.start)
    current = next((e for e in today if e.start <= hhmm < e.end), None)
    upcoming = next((e for e in today if e.start > hhmm), None)
    offset = 0  # 0 = later today
    if upcoming is None:
        for offset in range(1, 8):
            nxt = sorted((e for e in classes if e.day == (day + offset) % 7), key=lambda e: e.start)
            if nxt:
                upcoming = nxt[0]
                break
    return {"current": _row(current) if current else None,
            "next": _row(upcoming, offset) if upcoming else None,
            "today": [_row(e) for e in sorted((e for e in entries if e.day == day), key=lambda e: e.start)]}
