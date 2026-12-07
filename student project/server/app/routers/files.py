"""Notes & Files: a student's own files by subject. Notes and assignments become study material for Self Study, a PYQ becomes a previous paper there."""
import re

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..deps import require_student
from ..models import Book, PyqPaper, User, UserFile
from ..services import books as bookslib
from ..services import pyq as pyqlib
from ..services.uploads import save_upload
from .college import _dept_of
from .selfstudy import my_subjects

router = APIRouter(prefix="/api/files", tags=["notes and files"])
KINDS = {"notes": "Notes", "pyq": "PYQ", "assignment": "Assignment", "lab": "Lab file", "syllabus": "Syllabus"}
STUDY_KINDS = ("notes", "assignment")                           # become study material; "pyq" becomes a previous paper; the others are only stored
MAX_BYTES = 30 * 1024 * 1024


def _out(f: UserFile, book: Book | None, paper: PyqPaper | None) -> dict:
    use = None
    child = book or paper
    if child is not None:
        use = {"as": "study material" if book else "previous paper", "status": child.status, "note": child.note}
    return {"id": f.id, "title": f.title, "subject": f.subject, "kind": f.kind, "kind_name": KINDS[f.kind], "name": f.original_name, "ext": f.original_name.rsplit(".", 1)[-1].lower(), "size": f.size,
            "shared": f.shared, "date": f.created_at.strftime("%d %b %Y"), "study": use}


def _children(db: Session, ids: list[int]) -> tuple[dict, dict]:
    books = {b.file_id: b for b in db.scalars(select(Book).where(Book.file_id.in_(ids)))} if ids else {}
    papers = {p.file_id: p for p in db.scalars(select(PyqPaper).where(PyqPaper.file_id.in_(ids)))} if ids else {}
    return books, papers


@router.get("")
def list_files(user: User = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.scalars(select(UserFile).where(UserFile.owner_id == user.id).order_by(UserFile.created_at.desc(), UserFile.id.desc())).all()
    books, papers = _children(db, [f.id for f in rows])
    return {"files": [_out(f, books.get(f.id), papers.get(f.id)) for f in rows], "kinds": KINDS, "subjects": [s["title"] for s in my_subjects(db, user)]}


@router.post("", status_code=201)
async def upload(background: BackgroundTasks, subject: str = Form(..., max_length=160), kind: str = Form("notes"), title: str = Form("", max_length=200), exam: str = Form("other"),
                 year: int | None = Form(None, ge=1990, le=2100), share: bool = Form(False), file: UploadFile = File(...), user: User = Depends(require_student), db: Session = Depends(get_db)):
    if kind not in KINDS:
        raise HTTPException(422, "Choose what kind of file this is.")
    if exam not in pyqlib.EXAMS:
        raise HTTPException(422, "The exam must be MST 1, MST 2, the final or other.")
    sub = next((s for s in my_subjects(db, user) if s["title"] == subject), None)
    if subject != "Other" and not sub:
        raise HTTPException(422, "Choose one of the subjects of your Time Table, or Other.")
    stored = await save_upload(file, "studyfile", MAX_BYTES)
    data = stored.path.read_bytes()
    name = re.sub(r"\.[^.]+$", "", stored.original_name)
    f = UserFile(owner_id=user.id, title=(title.strip() or name)[:200], subject=subject, subject_key=bookslib.subject_key(subject) if sub else "", kind=kind, original_name=stored.original_name,
                 stored_name=stored.stored_name, content_type=stored.content_type, size=stored.size, shared=bool(share and sub and kind != "lab"))
    db.add(f)
    db.commit()
    if sub:
        if kind in STUDY_KINDS:
            b = Book(dept=_dept_of(user), subject=sub["title"], subject_key=f.subject_key, title=f.title, filename=stored.original_name, uploaded_by=user.id, private=not f.shared, file_id=f.id)
            db.add(b)
            db.commit()
            background.add_task(bookslib.ingest, b.id, data, stored.original_name)
        elif kind == "pyq":
            guess = year or next((int(y) for y in re.findall(r"(?<!\d)(20\d\d)(?!\d)", f.title + " " + stored.original_name)), None)
            p = PyqPaper(dept=_dept_of(user), subject=sub["title"], subject_key=f.subject_key, title=f.title, exam=exam, year=guess, filename=stored.original_name, uploaded_by=user.id,
                         private=not f.shared, file_id=f.id)
            db.add(p)
            db.commit()
            background.add_task(pyqlib.ingest, p.id, stored.original_name, data)
    books, papers = _children(db, [f.id])
    return _out(f, books.get(f.id), papers.get(f.id))


def _mine(db: Session, user: User, fid: int) -> UserFile:
    f = db.get(UserFile, fid)
    if not f or f.owner_id != user.id:
        raise HTTPException(404, "File not found")
    return f


class FileIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    share: bool | None = None


@router.put("/{fid}")
def update_file(fid: int, body: FileIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    f = _mine(db, user, fid)
    books, papers = _children(db, [f.id])
    child = books.get(f.id) or papers.get(f.id)
    if body.title:
        f.title = body.title.strip()
        if child:
            child.title = f.title
    if body.share is not None:
        if body.share and not child:
            raise HTTPException(409, "Only files that Self Study uses (notes, assignments, PYQs of a subject) can be shared.")
        f.shared = body.share
        if child:
            child.private = not body.share
    db.commit()
    books, papers = _children(db, [f.id])
    return _out(f, books.get(f.id), papers.get(f.id))


@router.get("/{fid}/file")
def download(fid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    f = _mine(db, user, fid)
    path = config.UPLOAD_DIR / f.stored_name
    if not path.is_file():
        raise HTTPException(404, "The file is no longer available")
    return FileResponse(path, filename=f.original_name)


@router.delete("/{fid}", status_code=204)
def delete_file(fid: int, user: User = Depends(require_student), db: Session = Depends(get_db)):
    f = _mine(db, user, fid)
    db.execute(delete(Book).where(Book.file_id == f.id))                 # what Self Study made from it goes with it
    db.execute(delete(PyqPaper).where(PyqPaper.file_id == f.id))
    (config.UPLOAD_DIR / f.stored_name).unlink(missing_ok=True)
    db.delete(f)
    db.commit()
