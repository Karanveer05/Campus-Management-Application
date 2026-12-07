import json
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from fastapi import HTTPException

_LOCKS = [threading.RLock() for _ in range(64)]                                  # re-entrant: two keys that share a lock never block their own thread


@contextmanager
def one_at_a_time(key: str):
    """Requests about the same thing (one leave, one student's new leave, one department change) run one after the other, so a double click or two people
    answering at the same moment cannot both pass a "not answered yet" check. Hold it from the first read to the commit, in a plain (not async) endpoint.
    The app runs as one server process, so a lock in memory covers every request."""
    with _LOCKS[hash(key) % len(_LOCKS)]:
        yield


def now_utc() -> datetime:
    """Naive UTC 'now' -- all DateTime columns store naive UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def parse_client_dt(value: str) -> datetime:
    """Parse an ISO string from the browser (with or without offset) into naive UTC."""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        raise HTTPException(422, "Invalid date/time")
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def parse_json_field(raw: str | None, what: str) -> dict:
    try:
        data = json.loads(raw or "{}")
        if not isinstance(data, dict):
            raise ValueError
        return data
    except ValueError:
        raise HTTPException(422, f"'{what}' must be a JSON object")
