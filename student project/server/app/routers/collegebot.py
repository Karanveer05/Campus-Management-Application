"""The college assistant (search bar): ask a question, and the admin's college documents."""
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..deps import current_user, require_admin
from ..models import CollegeDoc, CollegeDocPassage, TeacherProfile, User
from ..services import collegebot
from ..services.gndec import DEPARTMENTS
from ..services.uploads import save_upload
from .college import _dept_of

router = APIRouter(prefix="/api/college-ai", tags=["college assistant"])
MAX_BYTES = 30 * 1024 * 1024


class AskIn(BaseModel):
    q: str = Field(min_length=2, max_length=300)


@router.post("/ask")
def ask(body: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """An answer made only of quotes from the college documents, notices and events, plus the person's own data when the question is about them."""
    return collegebot.ask(db, user, _dept_of(user), body.q)


def _doc_out(d: CollegeDoc) -> dict:
    return {"id": d.id, "title": d.title, "category": d.category, "category_name": collegebot.CATEGORIES.get(d.category, "Other"), "dept": d.dept or "All departments", "filename": d.filename, "size": d.size,
            "status": d.status, "note": d.note, "pages": d.pages, "date": d.created_at.strftime("%d %b %Y")}


@router.get("/sources")
def sources(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What the assistant can answer from, so the person knows what to ask."""
    docs = collegebot.visible_docs(db, _dept_of(user))
    return {"documents": [{"id": d.id, "title": d.title, "category_name": collegebot.CATEGORIES.get(d.category, "Other")} for d in docs], "categories": collegebot.CATEGORIES,
            "can_manage": user.role == "teacher" and bool(user.is_admin)}


@router.get("/docs/{did}/file")
def doc_file(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = db.get(CollegeDoc, did)
    if not d or d.dept not in ("", _dept_of(user)):
        raise HTTPException(404, "Document not found")
    path = config.UPLOAD_DIR / d.stored_name
    if not path.is_file():
        raise HTTPException(404, "The file is no longer available")
    return FileResponse(path, filename=d.filename or d.title)


# ---------------------------------------------------------------------------------- admins only
@router.get("/docs")
def list_docs(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"docs": [_doc_out(d) for d in db.scalars(select(CollegeDoc).order_by(CollegeDoc.created_at.desc()))], "categories": collegebot.CATEGORIES, "departments": sorted(DEPARTMENTS)}


@router.post("/docs", status_code=201)
async def add_doc(background: BackgroundTasks, title: str = Form(..., min_length=2, max_length=200), category: str = Form("other"), dept: str = Form(""), file: UploadFile = File(...),
                  user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if category not in collegebot.CATEGORIES:
        raise HTTPException(422, "Choose a category for the document.")
    if dept and dept not in DEPARTMENTS:
        raise HTTPException(422, "That department is not set up.")
    stored = await save_upload(file, "studyfile", MAX_BYTES)
    d = CollegeDoc(title=title.strip(), category=category, dept=dept, filename=stored.original_name, stored_name=stored.stored_name, size=stored.size, uploaded_by=user.id)
    db.add(d)
    db.commit()
    background.add_task(collegebot.ingest_doc, d.id, stored.path.read_bytes(), stored.original_name)
    return _doc_out(d)


@router.delete("/docs/{did}", status_code=204)
def delete_doc(did: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(CollegeDoc, did)
    if not d:
        raise HTTPException(404, "Document not found")
    db.execute(delete(CollegeDocPassage).where(CollegeDocPassage.doc_id == did))
    (config.UPLOAD_DIR / d.stored_name).unlink(missing_ok=True)
    db.delete(d)
    db.commit()
    collegebot.clear_cache()


@router.get("/admins")
def list_admins(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(User, TeacherProfile).join(TeacherProfile, TeacherProfile.user_id == User.id).where(User.role == "teacher").order_by(User.name)).all()
    return [{"id": u.id, "name": u.name, "email": u.email, "department": t.department, "admin": bool(u.is_admin), "me": u.id == user.id} for u, t in rows]


class AdminIn(BaseModel):
    admin: bool


@router.put("/admins/{uid}")
def set_admin(uid: int, body: AdminIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.role != "teacher":
        raise HTTPException(404, "Teacher not found")
    if not body.admin and u.is_admin and db.scalar(select(User.id).where(User.role == "teacher", User.is_admin.is_(True), User.id != uid)) is None:
        raise HTTPException(409, "There must be at least one admin.")
    u.is_admin = body.admin
    db.commit()
    return {"id": u.id, "admin": bool(u.is_admin)}
