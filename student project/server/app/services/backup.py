"""Backups of the database (and, if asked, the uploaded files). SQLite is copied with its own online backup, so it is safe while the app is running."""
import re
import shutil
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .. import config

NAME_RE = re.compile(r"^campus-(\d{8}-\d{6})-(auto|manual)(-full)?\.(db|zip)$")


def db_path() -> Path:
    url = config.DATABASE_URL
    if not url.startswith("sqlite:///"):
        raise RuntimeError("Backups here work for the built-in SQLite database only. Back up your database server with its own tools.")
    return Path(url[len("sqlite:///"):])


def _dir() -> Path:
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    return config.BACKUP_DIR


def integrity_ok(path: Path) -> bool:
    try:
        with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as c:           # closed for real: on Windows an open connection locks the file
            return c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    except sqlite3.Error:
        return False


def make_backup(kind: str = "manual", include_files: bool = False, now: datetime | None = None) -> dict:
    """Copy the database into the backups folder (as .db) or, with the uploaded files, as one .zip. The copy is checked before it is kept."""
    now = now or datetime.now()
    stamp = now.strftime("%Y%m%d-%H%M%S")
    folder = _dir()
    tmp = folder / f".tmp-{stamp}.db"
    src = sqlite3.connect(db_path())
    try:
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    if not integrity_ok(tmp):
        tmp.unlink(missing_ok=True)
        raise RuntimeError("The backup was not saved because the copy did not pass its check. Nothing was changed.")
    if include_files:
        out = folder / f"campus-{stamp}-{kind}-full.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(tmp, "campus.db")
            up = Path(config.UPLOAD_DIR)
            for f in up.rglob("*") if up.exists() else []:
                if f.is_file():
                    z.write(f, "uploads/" + f.relative_to(up).as_posix())
        tmp.unlink(missing_ok=True)
    else:
        out = folder / f"campus-{stamp}-{kind}.db"
        tmp.replace(out)
    return describe(out)


def describe(p: Path) -> dict:
    m = NAME_RE.match(p.name)
    st = p.stat()
    return {"name": p.name, "kind": m.group(2) if m else "manual", "full": bool(m and m.group(3)), "size": st.st_size,
            "created": datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").isoformat() if m else datetime.fromtimestamp(st.st_mtime).isoformat()}


def list_backups() -> list[dict]:
    folder = config.BACKUP_DIR
    if not folder.exists():
        return []
    return sorted((describe(p) for p in folder.iterdir() if NAME_RE.match(p.name)), key=lambda b: b["created"], reverse=True)


def backup_path(name: str) -> Path:
    """The file for a backup name from a request. Only names this module made are accepted, so nothing outside the folder can be reached."""
    if not NAME_RE.match(name):
        raise FileNotFoundError(name)
    p = config.BACKUP_DIR / name
    if not p.is_file():
        raise FileNotFoundError(name)
    return p


def prune(keep: int) -> list[str]:
    """Delete the oldest automatic backups beyond `keep`. Backups made by hand stay."""
    autos = [b for b in list_backups() if b["kind"] == "auto"]
    gone = []
    for b in autos[keep:]:
        (config.BACKUP_DIR / b["name"]).unlink(missing_ok=True)
        gone.append(b["name"])
    return gone


def auto_due(policy: dict, now: datetime | None = None) -> bool:
    """True when the automatic backup is switched on, it is the chosen hour or later, and none was made today yet."""
    now = now or datetime.now()
    if not policy.get("backup_auto") or now.hour < policy.get("backup_hour", 2):
        return False
    return not any(b["kind"] == "auto" and b["created"].startswith(now.strftime("%Y-%m-%d")) for b in list_backups())


def free_space() -> int:
    try:
        return shutil.disk_usage(_dir()).free
    except OSError:
        return 0


def restore(backup: Path, target: Path) -> Path:
    """Put a backup in place of the database (used by scripts.restore_backup while the app is stopped). The old database is kept beside it, renamed."""
    if backup.suffix == ".zip":
        with zipfile.ZipFile(backup) as z:
            tmp = target.with_suffix(".restoring")
            tmp.write_bytes(z.read("campus.db"))
        src = tmp
    else:
        src = backup
    if not integrity_ok(src):
        raise RuntimeError("That backup file is damaged. Nothing was changed.")
    kept = target.with_name(f"{target.stem}.before-restore-{datetime.now():%Y%m%d-%H%M%S}{target.suffix}")
    if target.exists():
        target.replace(kept)
    shutil.copy2(src, target)
    if src is not backup:
        src.unlink(missing_ok=True)
    return kept
