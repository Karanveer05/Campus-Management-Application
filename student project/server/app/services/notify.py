from sqlalchemy.orm import Session

from ..models import Notification


def notify(db: Session, user_ids, kind: str, title: str, body: str = "", link: str | None = None) -> None:
    """Queue a notification for each user id (caller commits)."""
    db.add_all(Notification(user_id=uid, kind=kind, title=title[:200], body=body[:400], link=link) for uid in set(user_ids))
