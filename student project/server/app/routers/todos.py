"""Personal to-do list (both roles). Every query is scoped to the signed-in user."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user
from ..models import StudyBlock, Todo, User
from ..services.validators import check_date, check_time

router = APIRouter(prefix="/api/todos", tags=["todos"])
STATUSES = ("todo", "inprogress", "done")


class TodoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=200)
    due_date: str | None = None
    due_time: str | None = None
    status: str | None = None

    _d = field_validator("due_date")(lambda v: check_date(v))
    _t = field_validator("due_time")(lambda v: check_time(v))

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v is not None and v not in STATUSES:
            raise ValueError("must be todo, inprogress or done")
        return v


def _out(t: Todo) -> dict:
    return {"id": t.id, "title": t.title, "due_date": t.due_date, "due_time": t.due_time, "status": t.status}


@router.get("")
def list_todos(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Todo).where(Todo.user_id == user.id).order_by(Todo.status == "done", Todo.due_date, Todo.due_time, Todo.id)).all()
    return [_out(t) for t in rows]


@router.get("/planner")
def planner(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What the other planners put on today's list: the self study sessions, and the gym workout, meals and water goal. Nothing is stored here: each item is read
    from its planner and ticking it there (or here) is the same tick."""
    if user.role != "student":
        return {"day": date.today().isoformat(), "items": []}
    day = date.today().isoformat()
    items = []
    for b in db.scalars(select(StudyBlock).where(StudyBlock.user_id == user.id, StudyBlock.day == day, StudyBlock.status != "skipped").order_by(StudyBlock.start, StudyBlock.id)):
        items.append({"src": "study", "ref": b.id, "title": f"Study: {b.topic}", "sub": b.subject, "start": b.start, "end": b.end, "done": b.status == "done", "page": "selfstudy"})
    from .fitness import day_view
    try:
        d = day_view(day, user, db)
    except HTTPException:                                                  # the student has not answered the Gym Planner questions
        d = None
    if d:
        if d["gym"] and d["gym"]["start"] and d["workout"]:
            w = d["workout"]
            items.append({"src": "gym", "ref": "gym", "title": f"Gym workout: {w['name']}", "sub": f"{w['focus']} · {len(w['exercises'])} exercises", "start": d["gym"]["start"], "end": d["gym"]["end"], "done": d["gym"]["done"], "page": "gym"})
        for m in d["meals"]:
            if m["start"]:
                items.append({"src": "meal", "ref": "meal:" + m["key"], "title": f"{m['label']}", "sub": f"{m['kcal']} kcal · {round(m['protein'])} g protein", "start": m["start"], "end": m["end"], "done": m["done"], "page": "gym"})
        wt = d["water"]
        items.append({"src": "water", "ref": "water", "title": f"Drink {wt['goal']} glasses of water", "sub": f"{wt['glasses']} of {wt['goal']} so far", "start": None, "end": None, "done": wt["glasses"] >= wt["goal"], "goal": wt["goal"], "page": "gym"})
    from .forms import todo_items
    items.sort(key=lambda i: (i["start"] is None, i["start"] or ""))
    return {"day": day, "items": items + todo_items(db, user)}


@router.post("", status_code=201)
def add(body: TodoIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not body.title:
        raise HTTPException(422, "A to-do needs a title")
    t = Todo(user_id=user.id, title=body.title.strip(), due_date=body.due_date, due_time=body.due_time, status=body.status or "todo")
    db.add(t)
    db.commit()
    return _out(t)


@router.put("/{tid}")
def update(tid: int, body: TodoIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(Todo, tid)
    if not t or t.user_id != user.id:
        raise HTTPException(404, "To-do not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "title" and not v:
            continue
        setattr(t, k, v.strip() if isinstance(v, str) and k == "title" else v)
    db.commit()
    return _out(t)


@router.delete("/{tid}", status_code=204)
def delete(tid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = db.get(Todo, tid)
    if not t or t.user_id != user.id:
        raise HTTPException(404, "To-do not found")
    db.delete(t)
    db.commit()
