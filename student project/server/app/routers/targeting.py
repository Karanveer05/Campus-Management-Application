from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_teacher
from ..models import User
from ..services.targeting import AudienceFilter, resolve_students

router = APIRouter(prefix="/api/targeting", tags=["targeting"])


@router.post("/preview")
def preview_audience(flt: AudienceFilter, db: Session = Depends(get_db), _: User = Depends(require_teacher)):
    """Teacher-only: show who a filter would reach before publishing anything."""
    students = resolve_students(db, flt)
    return {"count": len(students), "students": [
        {"id": u.id, "name": u.name, "roll_number": u.student.roll_number, "year": u.student.year,
         "branch": u.student.branch, "section": u.student.section, "subsection": u.student.subsection}
        for u in students[:200]]}
