"""The college's rules the owner sets once and the rest of the app reads: the attendance minimum, leave limits, mentor load and backup settings."""
import json

from sqlalchemy.orm import Session

from ..models import AppSetting
from .common import now_utc

# key: (default, lowest, highest, what it means)
SPEC = {
    "attendance_min_percent": (75, 30, 100, "Lowest attendance (percent) a student may have before they are flagged as short."),
    "attendance_edit_free_days": (3, 0, 60, "Days after taking attendance during which a teacher may change it freely. After that a HOD must approve."),
    "leave_mentor_max_days": (2, 0, 30, "A mentor may approve a leave alone up to this many days. Longer leaves go to the HOD."),
    "leave_proof_required_days": (3, 1, 60, "A leave this long (or a medical leave of any length) needs a document attached."),
    "leave_escalate_days": (3, 1, 30, "If a mentor has not answered a leave in this many days, it goes to the HOD."),
    "max_mentees_per_mentor": (60, 1, 500, "The most students one mentor should have (a warning shows above this)."),
    "hod_inactive_days": (14, 1, 365, "A HOD who has not signed in for this many days is flagged on the owner's dashboard."),
    "backup_auto": (1, 0, 1, "Make a backup of the database every night (1 = yes, 0 = no)."),
    "backup_hour": (2, 0, 23, "The hour of the night (0 to 23, server time) the automatic backup is made."),
    "backup_keep": (14, 1, 365, "How many automatic backups to keep. Older ones are deleted. Backups you make by hand are never deleted."),
}
PUBLIC = ("attendance_min_percent", "attendance_edit_free_days", "leave_mentor_max_days", "leave_proof_required_days", "leave_escalate_days")      # what students and teachers may read


def defaults() -> dict:
    return {k: v[0] for k, v in SPEC.items()}


def get_policy(db: Session) -> dict:
    row = db.get(AppSetting, "policy")
    saved = json.loads(row.value) if row and row.value else {}
    out = defaults()
    for k, v in saved.items():
        if k in SPEC:
            out[k] = v
    return out


def validate(values: dict) -> dict:
    """The values checked against their allowed range. Raises ValueError with a message the owner can act on."""
    clean = {}
    for k, v in values.items():
        if k not in SPEC:
            raise ValueError(f"“{k}” is not a setting.")
        d, lo, hi, what = SPEC[k]
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise ValueError(f"{what.split('.')[0]}: enter a whole number.")
        if not lo <= n <= hi:
            raise ValueError(f"{what.split('.')[0]}: use a number from {lo} to {hi}.")
        clean[k] = n
    return clean


def set_policy(db: Session, values: dict) -> tuple[dict, dict]:
    """Save changed values. Returns (the new policy, what changed as {key: [old, new]})."""
    clean = validate(values)
    cur = get_policy(db)
    changed = {k: [cur[k], v] for k, v in clean.items() if cur[k] != v}
    cur.update(clean)
    row = db.get(AppSetting, "policy")
    if not row:
        row = AppSetting(key="policy")
        db.add(row)
    row.value, row.updated_at = json.dumps(cur), now_utc()
    return cur, changed
