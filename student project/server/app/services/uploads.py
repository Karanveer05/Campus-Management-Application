"""Reusable, validating upload pipeline.

Checks extension, declared MIME type, size and the file's real signature ("magic bytes").
Files are stored under a random name inside UPLOAD_DIR and are never executed or served directly.
"""
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile

from .. import config

# extension -> (allowed MIME types, signature check)
_ZIP = b"PK\x03\x04"
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

_RULES: dict[str, tuple[set[str], callable]] = {
    ".jpg":  ({"image/jpeg"}, lambda h: h.startswith(b"\xff\xd8\xff")),
    ".jpeg": ({"image/jpeg"}, lambda h: h.startswith(b"\xff\xd8\xff")),
    ".png":  ({"image/png"}, lambda h: h.startswith(b"\x89PNG\r\n\x1a\n")),
    ".pdf":  ({"application/pdf"}, lambda h: h.startswith(b"%PDF-")),
    ".docx": ({"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}, lambda h: h.startswith(_ZIP)),
    ".doc":  ({"application/msword"}, lambda h: h.startswith(_OLE)),
    ".xlsx": ({"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}, lambda h: h.startswith(_ZIP)),
    ".xls":  ({"application/vnd.ms-excel"}, lambda h: h.startswith(_OLE)),
    ".webm": ({"audio/webm", "video/webm"}, lambda h: h.startswith(bytes([0x1A, 0x45, 0xDF, 0xA3]))),
    ".ogg":  ({"audio/ogg", "application/ogg"}, lambda h: h.startswith(b"OggS")),
    ".mp3":  ({"audio/mpeg", "audio/mp3"}, lambda h: h.startswith(b"ID3") or (h[0:1] == b"\xff" and h[1:2] in (b"\xfb", b"\xf3", b"\xf2"))),
    ".m4a":  ({"audio/mp4", "audio/x-m4a", "audio/m4a"}, lambda h: h[4:8] == b"ftyp"),
    ".wav":  ({"audio/wav", "audio/x-wav", "audio/wave"}, lambda h: h.startswith(b"RIFF")),
    ".pptx": ({"application/vnd.openxmlformats-officedocument.presentationml.presentation"}, lambda h: h.startswith(_ZIP)),
    ".txt":  ({"text/plain"}, lambda h: b"\x00" not in h),
    ".csv":  ({"text/csv", "application/csv", "application/vnd.ms-excel", "text/plain"},
              lambda h: b"\x00" not in h),
}

CATEGORIES = {
    "image": {".jpg", ".jpeg", ".png"},
    "document": {".pdf", ".doc", ".docx"},
    "spreadsheet": {".xls", ".xlsx", ".csv"},
    "timetable": {".jpg", ".jpeg", ".png", ".pdf"},
    "receipt": {".jpg", ".jpeg", ".png", ".pdf"},
    "staffnotice": {".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".txt", ".pptx"},
    "stafflist": {".xlsx", ".csv", ".pdf"},
    "formfile": {".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".txt", ".pptx"},
    "attendance": {".xls", ".xlsx", ".csv", ".pdf"},
    "leave": {".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx"},
    "assignment": {".jpg", ".jpeg", ".png", ".pdf", ".doc", ".docx"},
    "studyfile": {".pdf", ".docx", ".pptx", ".txt", ".jpg", ".jpeg", ".png"},
    "voice": {".webm", ".ogg", ".mp3", ".m4a", ".wav"},
    "chat": {".jpg", ".jpeg", ".png", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".csv"},
    "any": set(_RULES),
}


@dataclass
class StoredFile:
    stored_name: str
    original_name: str
    extension: str
    content_type: str
    size: int

    @property
    def path(self) -> Path:
        return config.UPLOAD_DIR / self.stored_name


async def save_upload(file: UploadFile, category: str = "any", max_bytes: int | None = None) -> StoredFile:
    """Validate and persist an upload. Raises HTTPException with a user-readable message."""
    allowed = CATEGORIES[category]
    limit = max_bytes or config.MAX_UPLOAD_BYTES
    original = Path(file.filename or "").name  # strips any client-supplied directory parts
    ext = Path(original).suffix.lower()

    if not original or ext not in allowed:
        raise HTTPException(415, f"Unsupported file type '{ext or 'unknown'}'. Allowed: {', '.join(sorted(allowed))}")
    mimes, sig_ok = _RULES[ext]
    ctype = (file.content_type or "").split(";")[0].strip().lower()
    if ctype not in mimes and ctype != "application/octet-stream":
        raise HTTPException(415, f"File content type '{ctype}' does not match '{ext}'")

    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is too large (limit {limit // (1024 * 1024)} MB)")
    if not data:
        raise HTTPException(400, "The uploaded file is empty")
    if not sig_ok(data[:16]):
        raise HTTPException(415, f"File contents do not look like a valid '{ext}' file")

    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex}{ext}"
    try:
        (config.UPLOAD_DIR / stored).write_bytes(data)
    except OSError as e:
        raise HTTPException(500, f"Could not store the file: {e.strerror or 'disk error'}")
    return StoredFile(stored, original, ext, ctype, len(data))
