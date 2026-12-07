"""Tiny additive migration: adds columns that exist in the models but not yet in the database.

Only adds columns (never drops or alters), so an existing SQLite file keeps its data.
Replace with Alembic before the schema starts changing in more complex ways.
"""
from sqlalchemy import inspect, text


def ensure_columns(engine, metadata) -> list[str]:
    added = []
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}'
                if col.server_default is not None:
                    ddl += f" DEFAULT {col.server_default.arg.text}"
                    if not col.nullable:
                        ddl += " NOT NULL"
                conn.execute(text(ddl))
                added.append(f"{table.name}.{col.name}")
    return added


def quiz_table_before(engine) -> bool:
    """The first version of study_quizzes allowed one quiz per subject per day (a UNIQUE rule SQLite cannot drop): move that table aside so the new one can be made."""
    insp = inspect(engine)
    if not insp.has_table("study_quizzes"):
        return False
    with engine.begin() as conn:
        sql = conn.execute(text("SELECT sql FROM sqlite_master WHERE type='table' AND name='study_quizzes'")).scalar() if engine.dialect.name == "sqlite" else ""
        if "uq_study_quiz_day" not in (sql or ""):
            return False
        for (name,) in conn.execute(text("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='study_quizzes' AND sql IS NOT NULL")).all():
            conn.execute(text(f'DROP INDEX "{name}"'))
        conn.execute(text("ALTER TABLE study_quizzes RENAME TO study_quizzes_old"))
    return True


def quiz_table_after(engine) -> int:
    """Copy the quizzes of the moved-aside table into the new one."""
    if not inspect(engine).has_table("study_quizzes_old"):
        return 0
    with engine.begin() as conn:
        res = conn.execute(text("INSERT INTO study_quizzes (id, user_id, subject, subject_key, day, attempt, scope_json, questions_json, answers_json, score, total, finished_at, created_at) "
                                "SELECT id, user_id, subject, subject_key, day, 1, '{}', questions_json, answers_json, score, total, finished_at, created_at FROM study_quizzes_old"))
        conn.execute(text("DROP TABLE study_quizzes_old"))
    return res.rowcount or 0


def mark_admins(engine, emails) -> int:
    """Teachers whose e-mail is in ADMIN_EMAILS become admins. Safe to run on every start."""
    if not emails or not inspect(engine).has_table("users"):
        return 0
    with engine.begin() as conn:
        n = 0
        for e in emails:
            n += conn.execute(text("UPDATE users SET is_admin = 1 WHERE lower(email) = :e AND role = 'teacher' AND is_admin = 0"), {"e": e}).rowcount or 0
        return n


def migrate_data(engine) -> int:
    """One-off data fixes after the schema upgrade. Safe to run on every start.

    * The creator of a group (previously role 'admin') becomes the group 'owner'.
    """
    with engine.begin() as conn:
        if not inspect(engine).has_table("conversation_members"):
            return 0
        res = conn.execute(text(
            "UPDATE conversation_members SET role = 'owner' WHERE role = 'admin' AND conversation_id IN "
            "(SELECT c.id FROM conversations c WHERE c.kind = 'group' AND c.created_by = conversation_members.user_id)"))
        return res.rowcount or 0


def match_staff_ids() -> int:
    """Teachers who moved department before IDs followed them (CSE-002 working in ECE): give them an ID of their department; the old one still signs in.
    Safe to run on every start: it only touches IDs that do not match."""
    import re
    from sqlalchemy import select
    from ..database import SessionLocal
    from ..models import Department, TeacherProfile, User
    from . import org
    with SessionLocal() as db:
        codes = set(db.scalars(select(Department.code)))
        moved = 0
        for t in list(db.scalars(select(TeacherProfile))):
            m = re.match(r"^([A-Z]+)-\d+$", t.teacher_id or "")
            if m and m.group(1) != t.department and t.department in codes:
                if org.move_teacher(db, db.get(User, t.user_id), t.department, None):
                    moved += 1
        db.commit()
        return moved
