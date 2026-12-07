"""Self study quiz: only the syllabus covered till today, as many quizzes a day as the student wants, a finished quiz can be checked again."""
from datetime import date, timedelta

from sqlalchemy import create_engine, text

from app.database import Base, SessionLocal
from app.models import StudyBlock
from app.services import migrate
from tests.test_selfstudy import H, units, world  # noqa: F401  (world is a fixture)


def key_of(c, s):
    return c.get("/api/selfstudy/exams", headers=H(s)).json()["subjects"][0]["key"]


def block(uid, key, unit, day, status="planned"):
    with SessionLocal() as db:
        db.add(StudyBlock(user_id=uid, subject="Design and Analysis of Algorithms", subject_key=key, exam_kind="study", exam_date="", unit_no=unit, topic=f"Unit {unit}", revision=False,
                          day=day.isoformat(), hours=1.0, status=status))
        db.commit()


def test_the_quiz_asks_only_about_the_units_covered_till_today(world):
    c, t, s, _ = world
    key, uid = key_of(c, s), s["user"]["id"]
    today = date.today()
    block(uid, key, 1, today - timedelta(days=3))                       # planned for a day that has passed: covered
    block(uid, key, 2, today, "done")                                   # done: covered
    block(uid, key, 7, today + timedelta(days=5))                       # still to come: not covered
    block(uid, key, 8, today - timedelta(days=1), "skipped")            # skipped: not covered
    q = c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()
    assert q["covered"]["scope"] == "plan" and [u["no"] for u in q["covered"]["units"]] == [1, 2] and q["covered"]["till"] == today.isoformat()
    later = {t for u in units() if u["no"] >= 3 for t in u["topics"]}
    assert 10 <= len(q["questions"]) <= 20
    assert not any(topic in x["q"] for x in q["questions"] for topic in later)             # nothing about Graph Traversal, Greedy... which are not covered yet


def test_with_no_plan_the_whole_syllabus_counts(world):
    c, t, s, _ = world
    q = c.get("/api/selfstudy/quiz/today", params={"key": key_of(c, s)}, headers=H(s)).json()
    assert q["covered"]["scope"] == "all" and len(q["covered"]["units"]) == 8


def test_another_quiz_can_be_taken_and_a_finished_one_checked_again(world):
    c, t, s, _ = world
    key = key_of(c, s)
    first = c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()
    assert first["attempt"] == 1 and "result" not in first
    c.post(f"/api/selfstudy/quiz/{first['id']}/submit", json={"answers": [0] * len(first["questions"])}, headers=H(s))
    done = c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()
    assert done["finished"] is True and done["id"] == first["id"]                         # the quiz of the day is closed

    second = c.post("/api/selfstudy/quiz/new", params={"key": key}, headers=H(s)).json()
    assert second["id"] != first["id"] and second["attempt"] == 2 and second["finished"] is False and "result" not in second
    assert "answer" not in second["questions"][0]                                         # answers stay secret until it is submitted
    assert c.post("/api/selfstudy/quiz/new", params={"key": key}, headers=H(s)).json()["id"] == second["id"]    # an open quiz is not duplicated
    assert c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()["id"] == second["id"]
    assert not {x["q"] for x in first["questions"]} >= {x["q"] for x in second["questions"]}   # not the same questions again
    c.post(f"/api/selfstudy/quiz/{second['id']}/submit", json={"answers": []}, headers=H(s))

    again = c.get(f"/api/selfstudy/quiz/{first['id']}", headers=H(s)).json()               # check the first one again
    assert again["finished"] and len(again["result"]["results"]) == len(first["questions"]) and again["result"]["results"][0]["explain"]
    hist = c.get("/api/selfstudy/quiz/history", params={"key": key}, headers=H(s)).json()["attempts"]
    assert [a["attempt"] for a in hist] == [2, 1]

    other = c.post("/api/auth/login", json={"email": "kid2@x.com", "password": "Strong@1234"}).json()
    assert c.get(f"/api/selfstudy/quiz/{first['id']}", headers=H(other)).status_code == 404   # nobody else's quiz
    assert c.get("/api/selfstudy/quiz/99999", headers=H(s)).status_code == 404


def test_an_open_quiz_fetched_by_id_does_not_show_its_answers(world):
    c, t, s, _ = world
    key = key_of(c, s)
    q = c.get("/api/selfstudy/quiz/today", params={"key": key}, headers=H(s)).json()
    one = c.get(f"/api/selfstudy/quiz/{q['id']}", headers=H(s)).json()
    assert "result" not in one and all("answer" not in x and "explain" not in x for x in one["questions"])


def test_the_old_one_quiz_a_day_table_is_upgraded_without_losing_quizzes(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO users (id) VALUES (1)"))
        conn.execute(text("CREATE TABLE study_quizzes (id INTEGER PRIMARY KEY, user_id INTEGER, subject VARCHAR(160), subject_key VARCHAR(160), day VARCHAR(10), questions_json TEXT, "
                          "answers_json TEXT, score INTEGER, total INTEGER, finished_at DATETIME, created_at DATETIME, CONSTRAINT uq_study_quiz_day UNIQUE (user_id, subject_key, day))"))
        conn.execute(text("CREATE INDEX ix_study_quizzes_user_id ON study_quizzes (user_id)"))
        conn.execute(text("INSERT INTO study_quizzes VALUES (7, 1, 'DAA', 'daa', '2026-10-01', '[]', '[]', 3, 10, NULL, '2026-10-01 10:00:00')"))
    assert migrate.quiz_table_before(eng) is True
    Base.metadata.create_all(eng)
    assert migrate.quiz_table_after(eng) == 1
    with eng.begin() as conn:
        assert conn.execute(text("SELECT id, score, attempt FROM study_quizzes")).all() == [(7, 3, 1)]
        conn.execute(text("INSERT INTO study_quizzes (user_id, subject, subject_key, day, attempt, scope_json, questions_json, answers_json, total, created_at) "
                          "VALUES (1, 'DAA', 'daa', '2026-10-01', 2, '{}', '[]', '[]', 0, '2026-10-01 11:00:00')"))             # a second quiz the same day is now allowed
    assert migrate.quiz_table_before(eng) is False and migrate.quiz_table_after(eng) == 0
