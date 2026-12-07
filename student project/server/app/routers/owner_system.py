"""The owner's system pages: policies (the college's rules), backups, the mail server and college-wide reports."""
import io
import json
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user, require_owner
from ..models import AppSetting, Department, User
from ..services import backup, formexport, mailer, org, policy, reports
from ..services.common import now_utc

router = APIRouter(prefix="/api/owner", tags=["owner: system"])
public_router = APIRouter(prefix="/api/policy", tags=["policy"])


# ---------------------------------------------------------------------------------- policies
@public_router.get("")
def public_policy(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The rules everyone may read (for example the attendance minimum a student is measured against)."""
    p = policy.get_policy(db)
    return {k: p[k] for k in policy.PUBLIC}


@router.get("/policy")
def get_policy(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    cur = policy.get_policy(db)
    return {"values": cur, "settings": [{"key": k, "default": v[0], "min": v[1], "max": v[2], "text": v[3], "value": cur[k]} for k, v in policy.SPEC.items()]}


class PolicyIn(BaseModel):
    values: dict[str, int | str]


@router.put("/policy")
def put_policy(body: PolicyIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    try:
        cur, changed = policy.set_policy(db, body.values)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if changed:
        org.audit(db, owner, "policy.update", ", ".join(changed), changes=changed)
    db.commit()
    return {"values": cur, "changed": list(changed)}


# ---------------------------------------------------------------------------------- backups
def _backup_state(db: Session) -> dict:
    p = policy.get_policy(db)
    items = backup.list_backups()
    try:
        backup.db_path()
        supported = True
    except RuntimeError:
        supported = False
    return {"supported": supported, "items": items, "free_bytes": backup.free_space(), "folder": str(backup._dir()), "auto": bool(p["backup_auto"]), "hour": p["backup_hour"], "keep": p["backup_keep"],
            "last_auto": next((b["created"] for b in items if b["kind"] == "auto"), None), "last_any": items[0]["created"] if items else None}


@router.get("/backups")
def backups(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    return _backup_state(db)


class BackupIn(BaseModel):
    include_files: bool = False


@router.post("/backups", status_code=201)
def make_backup(body: BackupIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """A backup now. With the uploaded files it is one zip (the database and everything students and teachers uploaded)."""
    try:
        b = backup.make_backup("manual", body.include_files)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    org.audit(db, owner, "backup.manual", b["name"], size=b["size"], full=b["full"])
    db.commit()
    return b


@router.get("/backups/{name}")
def download_backup(name: str, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    try:
        p = backup.backup_path(name)
    except FileNotFoundError:
        raise HTTPException(404, "That backup does not exist.")
    org.audit(db, owner, "backup.download", name)
    db.commit()
    return FileResponse(p, filename=name)


@router.delete("/backups/{name}", status_code=204)
def delete_backup(name: str, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    try:
        p = backup.backup_path(name)
    except FileNotFoundError:
        raise HTTPException(404, "That backup does not exist.")
    p.unlink()
    org.audit(db, owner, "backup.delete", name)
    db.commit()


def run_auto_backup(db: Session, now=None) -> dict | None:
    """The nightly backup: made once a day at the chosen hour, then the oldest automatic ones beyond the number to keep are removed."""
    p = policy.get_policy(db)
    if not backup.auto_due(p, now):
        return None
    b = backup.make_backup("auto", False, now)
    gone = backup.prune(p["backup_keep"])
    org.audit(db, None, "backup.auto", b["name"], size=b["size"], removed=len(gone))
    db.commit()
    return b


# ---------------------------------------------------------------------------------- the mail server
def _mail_view() -> dict:
    cfg = mailer.effective()
    return {"source": cfg["source"], "provider": cfg["provider"], "host": cfg.get("host", ""), "port": cfg.get("port", 587), "user": cfg.get("user", ""), "sender": cfg.get("sender", ""),
            "security": cfg.get("security", "starttls"), "has_password": bool(cfg.get("password"))}


@router.get("/email")
def get_email(owner: User = Depends(require_owner)):
    return _mail_view()


class MailIn(BaseModel):
    host: str = Field(min_length=3, max_length=200)
    port: int = Field(ge=1, le=65535)
    user: str = Field(default="", max_length=200)
    password: str = Field(default="", max_length=300)                      # empty: keep the saved one
    sender: str = Field(min_length=5, max_length=200)
    security: str = Field(default="starttls", pattern="^(starttls|ssl|none)$")


@router.put("/email")
def put_email(body: MailIn, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    if not org.EMAIL_RE.match(body.sender.strip()):
        raise HTTPException(422, "The “from” address is not a valid email.")
    row = db.get(AppSetting, "mail")
    old = json.loads(row.value) if row and row.value else {}
    enc = old.get("password_enc", "")
    if body.password:
        enc = org._fernet().encrypt(body.password.encode()).decode()
    cfg = {"provider": "smtp", "host": body.host.strip(), "port": body.port, "user": body.user.strip(), "sender": body.sender.strip(), "security": body.security, "password_enc": enc}
    if not row:
        row = AppSetting(key="mail")
        db.add(row)
    row.value, row.updated_at = json.dumps(cfg), now_utc()
    org.audit(db, owner, "email.update", f"{cfg['host']}:{cfg['port']}", user=cfg["user"], security=cfg["security"], password_changed=bool(body.password))
    db.commit()
    return _mail_view()


@router.delete("/email", status_code=204)
def clear_email(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Forget the saved mail server: the app goes back to the environment settings, or to the development outbox."""
    row = db.get(AppSetting, "mail")
    if row:
        db.delete(row)
        org.audit(db, owner, "email.clear", "mail server settings removed")
        db.commit()


class TestIn(BaseModel):
    to: str = Field(min_length=5, max_length=200)


@router.post("/email/test")
def test_email(body: TestIn, owner: User = Depends(require_owner)):
    """Send a test email with the settings in use, and say plainly what happened."""
    if not org.EMAIL_RE.match(body.to.strip()):
        raise HTTPException(422, "That is not a valid email address.")
    view = _mail_view()
    try:
        mailer.send_mail(body.to.strip(), "Campus test email", "If you can read this, Campus can send email. You can ignore this message.")
    except mailer.MailError as e:
        raise HTTPException(502, f"The email could not be sent. {e.reason}")
    if view["provider"] != "smtp":
        return {"sent": False, "message": "No mail server is set up yet, so the test email was only written to the development outbox (server/email_outbox.log). Nothing was sent."}
    return {"sent": True, "message": f"A test email was sent to {body.to.strip()} through {view['host']}. Check that inbox (and its spam folder)."}


# ---------------------------------------------------------------------------------- reports
@router.get("/reports")
def get_reports(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    p = policy.get_policy(db)
    r = reports.build(db, p)
    return {**r, "alerts": reports.alerts(db, p, r)}


@router.get("/reports/department/{code}")
def department_report(code: str, owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    if not db.scalar(select(Department.id).where(Department.code == code.upper())):
        raise HTTPException(404, "Department not found")
    return reports.classes(db, code.upper(), policy.get_policy(db))


@router.get("/reports/export.xlsx")
def export_report(owner: User = Depends(require_owner), db: Session = Depends(get_db)):
    """The report as Excel: departments, every class, and the students below the attendance minimum."""
    from openpyxl import Workbook
    p = policy.get_policy(db)
    r = reports.build(db, p)
    wb = Workbook()
    ws = wb.active
    ws.title = "Departments"
    head = ["Code", "Department", "Students", "Average attendance %", f"Students below {p['attendance_min_percent']}%", "Results counted", "Pass %", "Average marks %", "Leaves pending", "Leaves approved", "Leaves declined",
            "Leaves waiting too long", "Assignment submissions", "Assignments given", "Submission rate %", "Teachers", "HOD", "Mentors", "Mentees", "Students without a mentor"]
    formexport._header(ws, 1, head)
    formexport._body(ws, 2, [[d["code"], d["name"], d["students"], d["attendance"]["avg"], d["attendance"]["below"], d["results"]["count"], d["results"]["pass_pct"], d["results"]["avg_pct"], d["leaves"]["pending"],
                              d["leaves"]["approved"], d["leaves"]["declined"], d["leaves"]["overdue"], d["assignments"]["submitted"], d["assignments"]["expected"], d["assignments"]["rate"], d["staff"]["teachers"],
                              d["staff"]["hod"] or "No HOD", d["mentors"]["mentors"], d["mentors"]["mentees"], d["mentors"]["without"]] for d in r["departments"]])
    ws.freeze_panes = "C2"
    formexport._widths(ws)
    wc = wb.create_sheet("Classes")
    formexport._header(wc, 1, ["Department", "Year", "Section", "Students", "Students with attendance", "Average attendance %", "Below the minimum", "Results counted", "Pass %"])
    rows, low = [], []
    for d in r["departments"]:
        c = reports.classes(db, d["code"], p)
        rows += [[d["code"], x["year"], x["section"], x["students"], x["with_data"], x["attendance_avg"], x["below"], x["results"], x["pass_pct"]] for x in c["classes"]]
        low += [[d["code"], x["year"], x["section"], x["name"], x["roll"], x["percent"], x["classes"]] for x in c["lowest"]]
    formexport._body(wc, 2, rows)
    wc.freeze_panes = "A2"
    formexport._widths(wc)
    wl = wb.create_sheet("Low attendance")
    formexport._header(wl, 1, ["Department", "Year", "Section", "Student", "Roll no", "Attendance %", "Classes held"])
    formexport._body(wl, 2, sorted(low, key=lambda x: x[5]))
    formexport._widths(wl)
    formexport.harden(wb)
    buf = io.BytesIO()
    wb.save(buf)
    org.audit(db, owner, "report.export", "college report")
    db.commit()
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename=\"report.xlsx\"; filename*=UTF-8''{quote('College report.xlsx')}"})
