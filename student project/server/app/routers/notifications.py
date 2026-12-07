from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user
from ..models import Notification, User
from ..services.common import iso

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.id.desc()).limit(50)).all()
    unread = db.scalar(select(func.count()).select_from(Notification)
                       .where(Notification.user_id == user.id, Notification.is_read.is_(False)))
    return {"unread": unread, "items": [
        {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
         "is_read": n.is_read, "created_at": iso(n.created_at)} for n in rows]}


@router.get("/latest")
def latest(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A cheap check the open screens make every few seconds: the newest notification and the unread count. The full list is fetched only when these change."""
    newest = db.scalar(select(func.max(Notification.id)).where(Notification.user_id == user.id)) or 0
    unread = db.scalar(select(func.count()).select_from(Notification)
                       .where(Notification.user_id == user.id, Notification.is_read.is_(False)))
    return {"latest": newest, "unread": unread}


@router.delete("", status_code=204)
def clear_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Clear all: the person's own notifications are deleted (only theirs; nothing else changes)."""
    db.execute(delete(Notification).where(Notification.user_id == user.id))
    db.commit()


@router.post("/read-all", status_code=204)
def read_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id).values(is_read=True))
    db.commit()


@router.post("/{nid}/read", status_code=204)
def read_one(nid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.is_read = True
    db.commit()
