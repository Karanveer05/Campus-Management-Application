"""Small shared validators for date/time strings coming from the browser."""
import re
from datetime import date

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def check_date(v: str | None, what: str = "date") -> str | None:
    if v is None or v == "":
        return None
    try:
        date.fromisoformat(v)
    except ValueError:
        raise ValueError(f"{what} must be YYYY-MM-DD")
    return v


def check_time(v: str | None, what: str = "time") -> str | None:
    if v is None or v == "":
        return None
    if not _HHMM.match(v):
        raise ValueError(f"{what} must be HH:MM (24-hour)")
    return v
