"""Gym Planner: calories and protein, workouts for the equipment and injuries, meals for the diet and allergies, the times found in free time, the weekly review."""
import itertools
from datetime import date, timedelta

import pytest

from app.database import SessionLocal
from app.models import FitnessSlot, TimetableEntry
from app.services import fitness as fit
from app.services import studyplan
from app.services.fitness_data import EXERCISES, FOOD
from tests.conftest import register_student


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def prof(**over):
    return {**fit.DEFAULTS, **over}


ANSWERS = {"goal": "lose_fat", "sex": "male", "age": 20, "height_cm": 175, "weight_kg": 80, "activity": "light", "experience": "beginner", "equipment": "gym", "days_per_week": 3,
           "session_minutes": 60, "time_pref": "evening", "diet": "veg", "budget": "medium"}


@pytest.fixture()
def kid(client):
    s = register_student(client, 1)
    with SessionLocal() as db:
        for wd in range(5):                                           # classes 09:00-13:00 and 14:00-16:00 on weekdays
            db.add(TimetableEntry(owner_id=s["user"]["id"], day=wd, start="09:00", end="13:00", subject="DAA", kind="lecture"))
            db.add(TimetableEntry(owner_id=s["user"]["id"], day=wd, start="14:00", end="16:00", subject="OS", kind="lecture"))
        db.commit()
    return client, s


# ---------------------------------------------------------------------------------- the numbers
def test_calories_follow_the_goal_and_never_drop_below_a_safe_minimum():
    cut, bulk, keep = (fit.targets(prof(weight_kg=80, goal=g)) for g in ("lose_fat", "build_muscle", "maintain"))
    assert cut["kcal"] < keep["kcal"] < bulk["kcal"] and keep["kcal"] == pytest.approx(keep["tdee"], abs=10)
    assert cut["protein_g"] >= 1.9 * 75 or cut["protein_g"] >= 150
    tiny = fit.targets(prof(sex="female", weight_kg=45, height_cm=155, age=20, goal="lose_fat"), adjust=-500)
    assert tiny["kcal"] >= 1200


def test_an_underweight_student_who_wants_to_lose_fat_is_kept_at_maintenance():
    t = fit.targets(prof(weight_kg=48, height_cm=175, goal="lose_fat"))
    assert t["kcal"] == pytest.approx(t["tdee"], abs=10) and any("underweight" in n for n in t["notes"])
    teen = fit.targets(prof(age=16, weight_kg=90, goal="lose_fat"))
    assert teen["kcal"] >= teen["tdee"] * 0.9 - 10 and any("under 18" in n for n in teen["notes"])


def test_the_macros_add_up_to_the_calories():
    t = fit.targets(prof())
    assert 4 * t["protein_g"] + 4 * t["carbs_g"] + 9 * t["fat_g"] == pytest.approx(t["kcal"], rel=0.06)


# ---------------------------------------------------------------------------------- workouts
@pytest.mark.parametrize("equipment,days,exp", list(itertools.product(["home", "dumbbells", "gym"], [2, 3, 4, 5, 6], ["beginner", "advanced"])))
def test_every_workout_day_uses_only_the_equipment_the_student_has(equipment, days, exp):
    p = prof(equipment=equipment, days_per_week=days, experience=exp)
    assert len(fit.split_for(p)) == days
    have = {"home": {"bw"}, "dumbbells": {"bw", "db"}, "gym": {"bw", "db", "gym"}}[equipment]
    for k in range(days):
        w = fit.build_workout(p, k)
        assert 4 <= len(w["exercises"]) <= 7
        assert all(EXERCISES[e["id"]]["eq"] in have for e in w["exercises"])
        assert len({e["id"] for e in w["exercises"]}) == len(w["exercises"])                    # no exercise twice in a day
        if exp == "beginner":
            assert all(EXERCISES[e["id"]]["level"] == 1 for e in w["exercises"])


@pytest.mark.parametrize("injury", ["knee", "lower_back", "shoulder", "wrist"])
def test_an_injury_removes_the_exercises_that_load_it(injury):
    p = prof(equipment="gym", experience="advanced", days_per_week=6, injuries=[injury])
    for k in range(6):
        for e in fit.build_workout(p, k)["exercises"]:
            assert injury not in EXERCISES[e["id"]]["avoid"]
            assert all(injury not in EXERCISES[a["id"]]["avoid"] for a in e["alternatives"])


def test_the_reps_follow_the_goal_and_fat_loss_gets_a_cardio_finisher():
    strong = fit.build_workout(prof(goal="strength"), 0)["exercises"][0]
    fat = fit.build_workout(prof(goal="lose_fat"), 0)
    assert strong["reps"] == "4–6" and fat["finisher"] and "knee" not in fat["finisher"]
    assert fit.build_workout(prof(goal="build_muscle"), 0)["finisher"] is None
    assert "cycling" in fit.build_workout(prof(goal="lose_fat", injuries=["knee"]), 0)["finisher"]


def test_progressive_overload_suggests_weight_only_when_the_top_of_the_range_was_hit():
    assert fit.suggest_next({"sets": [{"kg": 40, "reps": 12}] * 3}, 12, True)["kg"] == 42.5
    again = fit.suggest_next({"sets": [{"kg": 40, "reps": 12}, {"kg": 40, "reps": 9}]}, 12, True)
    assert again["kg"] == 40 and "10 reps" in again["text"]
    assert fit.suggest_next(None, 12, True) is None


# ---------------------------------------------------------------------------------- meals
DIETS = ["vegan", "veg", "egg", "nonveg"]


@pytest.mark.parametrize("diet,goal,budget", list(itertools.product(DIETS, ["lose_fat", "build_muscle"], ["low", "high"])))
def test_the_day_of_meals_lands_near_the_calorie_and_protein_target(diet, goal, budget):
    p = prof(diet=diet, goal=goal, budget=budget, weight_kg=70, sex="male")
    tg = fit.targets(p)
    for gym in (False, True):
        for day in range(4):
            d = fit.build_meals(p, tg, f"7-0-{day}", fit.meal_keys(gym, gym and day % 2 == 0))
            assert abs(d["total"]["kcal"] - tg["kcal"]) <= 0.16 * tg["kcal"], (diet, goal, budget, gym, d["total"], tg["kcal"])
            assert d["total"]["protein"] >= 0.75 * tg["protein_g"], (diet, goal, budget, gym, d["total"], tg["protein_g"])
            assert all(m["items"] for m in d["meals"])


@pytest.mark.parametrize("diet,allergies", [("vegan", ["soy", "nuts", "gluten"]), ("veg", ["dairy"]), ("egg", ["eggs", "nuts"]), ("nonveg", ["seafood", "dairy", "eggs"])])
def test_meals_never_contain_a_food_the_diet_or_an_allergy_forbids(diet, allergies):
    p = prof(diet=diet, allergies=allergies, budget="high")
    tg = fit.targets(p)
    rank = {"vegan": 0, "veg": 1, "egg": 2, "nonveg": 3}[diet]
    for day in range(7):
        for m in fit.build_meals(p, tg, f"1-0-{day}", fit.meal_keys(day % 2 == 0, day % 4 == 0))["meals"]:
            for it in m["items"]:
                if it["id"] == "oil":
                    continue
                f = FOOD[it["id"]]
                assert {"vegan": 0, "veg": 1, "egg": 2, "nonveg": 3}[f["diet"]] <= rank and not set(allergies) & set(f["allergens"]), (diet, it["name"])


def test_shuffling_changes_the_meals_but_not_the_targets():
    p = prof(budget="high")
    tg = fit.targets(p)
    names = lambda seed: [i["id"] for m in fit.build_meals(p, tg, seed, fit.meal_keys(False, False))["meals"] for i in m["items"]]
    assert names("1-0-2026-10-05") == names("1-0-2026-10-05") and names("1-0-2026-10-05") != names("1-1-2026-10-05")


# ---------------------------------------------------------------------------------- the questionnaire and the plan through the API
def test_the_plan_needs_the_questionnaire_first_and_checks_the_answers(kid):
    c, s = kid
    assert c.get("/api/fitness/profile", headers=H(s)).json()["profile"] is None
    assert c.get("/api/fitness/overview", headers=H(s)).status_code == 409
    assert c.put("/api/fitness/profile", json={**ANSWERS, "target_weight_kg": 90}, headers=H(s)).status_code == 422          # lose fat but goal above current
    assert c.put("/api/fitness/profile", json={**ANSWERS, "weight_kg": 10}, headers=H(s)).status_code == 422
    assert c.put("/api/fitness/profile", json={**ANSWERS, "fixed_days": [2]}, headers=H(s)).status_code == 422
    assert c.put("/api/fitness/profile", json={**ANSWERS, "wake": "08:00", "sleep": "12:00"}, headers=H(s)).status_code == 422
    r = c.put("/api/fitness/profile", json={**ANSWERS, "target_weight_kg": 72}, headers=H(s))
    assert r.status_code == 200 and r.json()["targets"]["kcal"] > 1500 and r.json()["targets"]["weeks_to_goal"]
    o = c.get("/api/fitness/overview", headers=H(s)).json()
    assert len(o["workouts"]) == 3 and o["goal_label"] == "Lose fat"


def test_gym_and_meal_times_sit_in_free_time_and_never_on_a_class(kid):
    c, s = kid
    c.put("/api/fitness/profile", json=ANSWERS, headers=H(s))
    mon = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)                # the next Monday: the whole week is in the future
    w = c.get("/api/fitness/week", params={"start": mon.isoformat()}, headers=H(s)).json()
    gym_days = [d for d in w["days"] if any(x["key"] == "gym" and x["start"] for x in d["slots"])]
    assert [d["weekday"] for d in gym_days] == ["Monday", "Wednesday", "Friday"] and all(d["workout"] for d in gym_days)
    for d in w["days"]:
        for x in d["slots"]:
            assert x["start"], (d["weekday"], x)
            if date.fromisoformat(d["day"]).weekday() < 5:
                assert x["end"] <= "09:00" or x["start"] >= "13:00" and (x["end"] <= "14:00" or x["start"] >= "16:00"), (d["weekday"], x)
        keys = [x["key"] for x in d["slots"]]
        assert {"breakfast", "lunch", "dinner"} <= set(keys)
        times = sorted((x["start"], x["end"]) for x in d["slots"])
        assert all(a[1] <= b[0] for a, b in zip(times, times[1:])), (d["weekday"], times)                        # nothing overlaps
    mon_gym = next(x for x in gym_days[0]["slots"] if x["key"] == "gym")
    assert mon_gym["start"] >= "16:30"                                                                         # the evening window
    with SessionLocal() as db:                                                                                  # the study planner sees them as busy
        busy = studyplan.busy_intervals(db, s["user"]["id"], mon)
        assert any(b["kind"] == "gym" for b in busy) and any(b["kind"] == "meal" for b in busy)
        assert not any(b["kind"] == "gym" for b in studyplan.busy_intervals(db, s["user"]["id"], mon, skip_fitness=True))


def test_a_new_class_over_a_gym_session_moves_it(kid):
    c, s = kid
    c.put("/api/fitness/profile", json=ANSWERS, headers=H(s))
    mon = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
    before = next(x for d in c.get("/api/fitness/week", params={"start": mon.isoformat()}, headers=H(s)).json()["days"] for x in d["slots"] if x["key"] == "gym" and d["weekday"] == "Monday")
    with SessionLocal() as db:
        db.add(TimetableEntry(owner_id=s["user"]["id"], day=0, start=before["start"], end=before["end"], subject="Extra lab", kind="lab"))
        db.commit()
    after = next(x for d in c.get("/api/fitness/week", params={"start": mon.isoformat()}, headers=H(s)).json()["days"] for x in d["slots"] if x["key"] == "gym" and d["weekday"] == "Monday")
    assert (after["start"], after["end"]) != (before["start"], before["end"]) and (after["end"] <= before["start"] or after["start"] >= before["end"])


def test_a_day_with_no_free_time_moves_the_session_to_a_nearby_day_or_says_so(kid):
    c, s = kid
    with SessionLocal() as db:
        db.add(TimetableEntry(owner_id=s["user"]["id"], day=0, start="05:00", end="23:30", subject="Exam camp", kind="lecture"))
        db.commit()
    c.put("/api/fitness/profile", json=ANSWERS, headers=H(s))
    mon = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
    w = c.get("/api/fitness/week", params={"start": mon.isoformat()}, headers=H(s)).json()
    days = {d["weekday"]: d for d in w["days"]}
    assert not any(x["key"] == "gym" for x in days["Monday"]["slots"])                                          # moved away from the full Monday
    assert sum(1 for d in w["days"] if any(x["key"] == "gym" and x["start"] for x in d["slots"])) == 3
    assert any(x["start"] is None and x["note"] for x in days["Monday"]["slots"])                              # meals that cannot be placed say what to do
    c.put("/api/fitness/profile", json={**ANSWERS, "fixed_days": [0, 2, 4]}, headers=H(s))
    w = c.get("/api/fitness/week", params={"start": mon.isoformat()}, headers=H(s)).json()
    mon_gym = next(x for x in {d["weekday"]: d for d in w["days"]}["Monday"]["slots"] if x["key"] == "gym")
    assert mon_gym["start"] is None and "free" in mon_gym["note"]


def test_the_day_view_has_the_workout_the_meals_and_what_was_ticked(kid):
    c, s = kid
    c.put("/api/fitness/profile", json=ANSWERS, headers=H(s))
    mon = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
    day = c.get(f"/api/fitness/day/{mon.isoformat()}", headers=H(s)).json()
    assert day["workout"]["exercises"] and day["gym"]["start"] and [m["key"] for m in day["meals"]][:2] == ["breakfast", "lunch"]
    assert day["total"]["kcal"] > 0 and day["water"]["goal"] == day["targets"]["glasses_gym"]
    assert c.post(f"/api/fitness/day/{mon.isoformat()}/check", json={"key": "gym"}, headers=H(s)).status_code == 409          # a future day cannot be ticked
    rest = mon + timedelta(days=1)
    assert c.get(f"/api/fitness/day/{rest.isoformat()}", headers=H(s)).json()["workout"] is None


def test_ticks_water_swaps_and_lifts_today(kid):
    c, s = kid
    c.put("/api/fitness/profile", json={**ANSWERS, "fixed_days": [d for d in range(7)][:3]}, headers=H(s))
    today = date.today().isoformat()
    with SessionLocal() as db:                                                                                  # make today a gym day with known slots
        db.query(FitnessSlot).filter_by(user_id=s["user"]["id"], day=today).delete()
        db.add(FitnessSlot(user_id=s["user"]["id"], day=today, key="gym", start="18:00", end="19:20"))
        db.add(FitnessSlot(user_id=s["user"]["id"], day=today, key="breakfast", start="08:00", end="08:20"))
        db.commit()
    mon = date.today() - timedelta(days=date.today().weekday())
    with SessionLocal() as db:                                                                                  # the rest of the week stays as planned
        assert db.query(FitnessSlot).filter_by(user_id=s["user"]["id"], day=today).count() == 2
    day = c.get(f"/api/fitness/day/{today}", headers=H(s)).json()
    assert day["workout"] is not None
    ex = day["workout"]["exercises"][0]
    assert c.post(f"/api/fitness/day/{today}/check", json={"key": "gym"}, headers=H(s)).status_code == 200
    assert c.post(f"/api/fitness/day/{today}/check", json={"key": "meal:lunch"}, headers=H(s)).status_code in (200, 404)
    assert c.post(f"/api/fitness/day/{today}/check", json={"key": "nonsense"}, headers=H(s)).status_code == 404
    assert c.post(f"/api/fitness/day/{today}/water", json={"glasses": 5}, headers=H(s)).status_code == 200
    again = c.get(f"/api/fitness/day/{today}", headers=H(s)).json()
    assert again["gym"]["done"] is True and again["water"]["glasses"] == 5
    if ex["alternatives"]:
        alt = ex["alternatives"][0]["id"]
        assert c.put(f"/api/fitness/day/{today}/swap", json={"frm": ex["id"], "to": alt}, headers=H(s)).status_code == 200
        assert c.get(f"/api/fitness/day/{today}", headers=H(s)).json()["workout"]["exercises"][0]["id"] == alt
    assert c.put(f"/api/fitness/day/{today}/swap", json={"frm": ex["id"], "to": "deadlift"}, headers=H(s)).status_code in (200, 422)
    sets = [{"kg": 40, "reps": 12}] * 3
    assert c.post("/api/fitness/lift", json={"day": today, "exercise": ex["id"], "sets": sets}, headers=H(s)).status_code == 200
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    prog = c.get("/api/fitness/progress", headers=H(s)).json()
    assert prog["total_sessions"] == 1 and prog["records"][0]["kg"] == 40 and prog["streak"] >= 1
    assert c.post("/api/fitness/lift", json={"day": tomorrow, "exercise": ex["id"], "sets": sets}, headers=H(s)).status_code == 409


# ---------------------------------------------------------------------------------- the weekly review
def weigh(c, s, days_ago, kg):
    return c.post("/api/fitness/weight", json={"day": (date.today() - timedelta(days=days_ago)).isoformat(), "kg": kg}, headers=H(s))


def tick_all(user_id, back=7):
    """Mark every planned gym session and meal of the last days as done (the review holds back for someone who did not follow the plan)."""
    from app.models import FitnessLog
    with SessionLocal() as db:
        for i in range(back):
            day = (date.today() - timedelta(days=i)).isoformat()
            db.add(FitnessSlot(user_id=user_id, day=day, key="gym", start="18:00", end="19:20"))
            db.add(FitnessLog(user_id=user_id, day=day, kind="done", key="gym", value=1))
        db.commit()


def test_a_stalled_fat_loss_cuts_150_calories_once_a_week(kid):
    c, s = kid
    c.put("/api/fitness/profile", json=ANSWERS, headers=H(s))
    assert c.get("/api/fitness/overview", headers=H(s)).json()["review"]["status"] == "need_data"
    for ago, kg in ((13, 80.0), (9, 80.1), (5, 79.9), (1, 80.0)):
        weigh(c, s, ago, kg)
    tick_all(s["user"]["id"])
    base = fit.targets({**fit.DEFAULTS, **ANSWERS, "weight_kg": 80.0})["kcal"]
    o = c.get("/api/fitness/overview", headers=H(s)).json()
    assert o["review"]["status"] == "adjust" and o["review"]["change"] == -150 and o["review"]["applied"] is True
    assert o["targets"]["kcal"] <= base - 140 and o["targets"]["adjust"] == -150
    again = c.get("/api/fitness/overview", headers=H(s)).json()
    assert again["targets"]["adjust"] == -150                                                                     # not applied a second time the same week
    assert c.get("/api/fitness/progress", headers=H(s)).json()["adjustments"][0]["change"] == -150
    assert any(n["kind"] == "fitness" for n in c.get("/api/notifications", headers=H(s)).json()["items"])


def test_a_student_who_did_not_follow_the_plan_is_told_to_stick_to_it_first(kid):
    c, s = kid
    c.put("/api/fitness/profile", json=ANSWERS, headers=H(s))
    for ago, kg in ((13, 80.0), (9, 80.1), (5, 79.9), (1, 80.0)):
        weigh(c, s, ago, kg)
    with SessionLocal() as db:
        for i in range(7):
            db.add(FitnessSlot(user_id=s["user"]["id"], day=(date.today() - timedelta(days=i)).isoformat(), key="gym", start="18:00", end="19:20"))
        db.commit()
    r = c.get("/api/fitness/overview", headers=H(s)).json()
    assert r["review"]["status"] == "hold" and r["targets"]["adjust"] == 0


def test_weight_that_falls_at_a_healthy_pace_changes_nothing_and_the_targets_follow_the_real_weight(kid):
    c, s = kid
    c.put("/api/fitness/profile", json=ANSWERS, headers=H(s))
    for ago, kg in ((13, 80.0), (6, 79.5), (0, 79.0)):
        weigh(c, s, ago, kg)
    tick_all(s["user"]["id"])
    o = c.get("/api/fitness/overview", headers=H(s)).json()
    assert o["review"]["status"] == "ontrack" and o["profile"]["weight_kg"] == 79.0


def test_reminders_go_out_once_for_a_session_about_to_start(kid):
    from datetime import datetime
    c, s = kid
    c.put("/api/fitness/profile", json=ANSWERS, headers=H(s))
    today = date.today().isoformat()
    with SessionLocal() as db:
        db.query(FitnessSlot).filter_by(user_id=s["user"]["id"], day=today).delete()
        db.add(FitnessSlot(user_id=s["user"]["id"], day=today, key="gym", start="18:10", end="19:30"))
        db.add(FitnessSlot(user_id=s["user"]["id"], day=today, key="dinner", start="21:00", end="21:30"))
        db.commit()
        now = datetime.combine(date.today(), datetime.strptime("18:00", "%H:%M").time())
        assert fit.remind_due(db, now) == 1 and fit.remind_due(db, now) == 0
    assert any("Gym" in n["title"] for n in c.get("/api/notifications", headers=H(s)).json()["items"])


# ---------------------------------------------------------------------------------- the To-Do list
def test_the_todo_list_gets_todays_study_sessions_and_gym_items_and_ticks_go_both_ways(kid):
    from app.models import StudyBlock
    c, s = kid
    uid, today = s["user"]["id"], date.today().isoformat()
    assert c.get("/api/todos/planner", headers=H(s)).json()["items"] == []                                           # nothing yet: no plan, no Gym Planner answers
    with SessionLocal() as db:
        b = StudyBlock(user_id=uid, subject="DAA", subject_key="daa", exam_kind="", exam_date="", unit_no=1, topic="Unit 1: Sorting", hours=1.0, day=today, start="17:00", end="18:00", status="planned")
        db.add(b)
        db.commit()
        bid = b.id
    items = c.get("/api/todos/planner", headers=H(s)).json()["items"]
    assert [i["src"] for i in items] == ["study"] and items[0]["title"] == "Study: Unit 1: Sorting"
    c.put("/api/fitness/profile", json={**ANSWERS, "fixed_days": [d for d in range(7) if d != (date.today().weekday() + 1) % 7]}, headers=H(s))     # six days: today is a gym day
    items = c.get("/api/todos/planner", headers=H(s)).json()["items"]
    kinds = [i["src"] for i in items]
    assert kinds.count("study") == 1 and kinds.count("gym") == 1 and kinds.count("meal") >= 3 and kinds.count("water") == 1
    assert [i["start"] for i in items if i["start"]] == sorted(i["start"] for i in items if i["start"])               # in time order, the untimed water goal last
    assert items[-1]["src"] == "water" and not any(i["done"] for i in items)
    # a tick in the To-Do list is a tick in the planner, and the other way round
    assert c.put(f"/api/selfstudy/blocks/{bid}", json={"status": "done"}, headers=H(s)).status_code == 200
    assert c.post(f"/api/fitness/day/{today}/check", json={"key": "gym"}, headers=H(s)).status_code == 200
    got = {i["ref"]: i for i in c.get("/api/todos/planner", headers=H(s)).json()["items"]}
    assert got[bid]["done"] and got["gym"]["done"]
    glasses = got["water"]["goal"]
    assert c.post(f"/api/fitness/day/{today}/water", json={"glasses": glasses}, headers=H(s)).status_code == 200
    assert {i["ref"]: i for i in c.get("/api/todos/planner", headers=H(s)).json()["items"]}["water"]["done"] is True


def test_a_teacher_has_no_planner_items(client):
    from tests.conftest import register_teacher
    t = register_teacher(client, 1)
    assert client.get("/api/todos/planner", headers=H(t)).json()["items"] == []


# ---------------------------------------------------------------------------------- how-to steps, disliked foods, another meal, what was really eaten
def test_every_exercise_has_three_steps_and_a_demo_link():
    from app.services.fitness_steps import STEPS
    assert set(STEPS) == set(EXERCISES) and all(len(v.split("|")) == 3 for v in STEPS.values())
    w = fit.build_workout(prof(), 0)
    assert all(len(e["steps"]) == 3 and e["video"].startswith("https://www.youtube.com/results?search_query=") for e in w["exercises"])


def test_foods_the_student_dislikes_never_appear_in_the_meals():
    skip = ["paneer", "egg", "chicken", "oats", "dal", "roti", "rice", "banana"]
    p = prof(diet="nonveg", budget="high", dislikes=skip)
    tg = fit.targets(p)
    for day in range(10):
        for m in fit.build_meals(p, tg, f"1-0-{day}", fit.meal_keys(day % 2 == 0, day % 4 == 0))["meals"]:
            assert not {i["id"] for i in m["items"]} & set(skip)
            assert m["items"]


def test_the_new_foods_respect_diet_and_allergies():
    p = prof(diet="vegan", allergies=["gluten", "nuts", "soy"], budget="high")
    tg = fit.targets(p)
    seen = set()
    for day in range(14):
        for m in fit.build_meals(p, tg, f"2-0-{day}", fit.meal_keys(False, False))["meals"]:
            seen |= {i["id"] for i in m["items"]}
    assert not seen & {"paneer", "egg", "chicken", "keema", "dhokla", "lassi", "hung_curd", "protein_bar", "paratha", "upma", "chikki", "almonds", "soya", "tofu"}
    assert seen & {"khichdi", "millet_roti", "dosa", "sattu", "plant_protein", "corn"}


def test_dislikes_are_saved_and_unknown_food_ids_are_dropped(kid):
    c, s = kid
    r = c.put("/api/fitness/profile", json={**ANSWERS, "dislikes": ["paneer", "no_such_food", "egg"]}, headers=H(s))
    assert r.json()["profile"]["dislikes"] == ["egg", "paneer"]
    assert any(f["id"] == "sattu" for f in c.get("/api/fitness/profile", headers=H(s)).json()["foods"])


def test_another_meal_and_logging_what_was_really_eaten(kid):
    c, s = kid
    c.put("/api/fitness/profile", json={**ANSWERS, "budget": "high"}, headers=H(s))
    today = date.today().isoformat()
    get = lambda: c.get(f"/api/fitness/day/{today}", headers=H(s)).json()
    before = {m["key"]: m for m in get()["meals"]}
    assert c.post(f"/api/fitness/day/{today}/meal/nonsense/shuffle", headers=H(s)).status_code == 404
    changed = 0
    for _ in range(3):                                                                                           # a shuffle can land on the same foods by chance, so try a few
        assert c.post(f"/api/fitness/day/{today}/meal/lunch/shuffle", headers=H(s)).status_code == 200
        after = {m["key"]: m for m in get()["meals"]}
        changed += [i["id"] for i in after["lunch"]["items"]] != [i["id"] for i in before["lunch"]["items"]]
    ids = lambda m: [i["id"] for i in m["items"]]                                                               # same foods; portions may be rebalanced so the day still adds up
    assert changed >= 1 and get()["meals"][1]["shuffles"] == 3 and ids(after["breakfast"]) == ids(before["breakfast"])
    d = get()
    assert d["eaten"] == {"kcal": 0, "protein": 0}
    assert c.post(f"/api/fitness/day/{today}/meal/lunch/actual", json={"kcal": 700, "protein": 20, "note": "Two samosas and chai"}, headers=H(s)).status_code == 200
    d = get()
    lunch = next(m for m in d["meals"] if m["key"] == "lunch")
    assert lunch["actual"] == {"kcal": 700, "protein": 20, "note": "Two samosas and chai"} and lunch["done"] is True
    assert d["eaten"] == {"kcal": 700, "protein": 20.0}                                                         # the real numbers, not the plan's
    c.post(f"/api/fitness/day/{today}/check", json={"key": "meal:breakfast"}, headers=H(s))
    bf = next(m for m in get()["meals"] if m["key"] == "breakfast")
    assert get()["eaten"]["kcal"] == 700 + bf["kcal"]                                                           # a ticked meal counts as planned
    assert c.post(f"/api/fitness/day/{(date.today() + timedelta(days=1)).isoformat()}/meal/lunch/actual", json={"kcal": 1}, headers=H(s)).status_code == 409
    assert c.delete(f"/api/fitness/day/{today}/meal/lunch/actual", headers=H(s)).status_code == 204
    assert next(m for m in get()["meals"] if m["key"] == "lunch")["actual"] is None
    assert c.post(f"/api/fitness/day/{today}/meal/lunch/actual", json={"kcal": 5000}, headers=H(s)).status_code == 422


def test_a_menu_that_cannot_reach_the_protein_target_says_so(kid):
    c, s = kid
    c.put("/api/fitness/profile", json={**ANSWERS, "diet": "vegan", "budget": "low", "weight_kg": 95, "height_cm": 180, "allergies": ["soy", "nuts"], "dislikes": ["dal", "chana", "rajma", "sattu"]}, headers=H(s))
    notes = [c.get(f"/api/fitness/day/{(date.today() + timedelta(days=i)).isoformat()}", headers=H(s)).json()["diet_notes"] for i in range(4)]
    assert any(n and "protein" in n[0] and "budget" in n[0] for n in notes)


def test_a_morning_workout_before_an_early_class_still_gets_every_meal_a_time(kid):
    c, s = kid
    with SessionLocal() as db:
        for wd in range(5):                                                                                     # a class at 08:30 right after a 07:00 workout
            db.add(TimetableEntry(owner_id=s["user"]["id"], day=wd, start="08:30", end="09:00", subject="Seminar", kind="lecture"))
        db.commit()
    c.put("/api/fitness/profile", json={**ANSWERS, "time_pref": "morning"}, headers=H(s))
    mon = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
    w = c.get("/api/fitness/week", params={"start": mon.isoformat()}, headers=H(s)).json()
    gym_days = [d for d in w["days"] if any(x["key"] == "gym" and x["start"] for x in d["slots"])]
    assert gym_days
    for d in gym_days:
        slots = {x["key"]: x for x in d["slots"]}
        assert set(slots) == {"pre", "gym", "breakfast", "lunch", "snack", "dinner"}                            # breakfast is the post-workout meal: no separate one
        assert all(x["start"] for x in slots.values()), (d["weekday"], slots)
        assert slots["pre"]["end"] <= slots["gym"]["start"] and slots["breakfast"]["start"] >= slots["gym"]["end"]
        assert slots["breakfast"]["end"] <= "08:30" and "eat quickly" in slots["breakfast"]["note"]               # the ten minutes between gym and class
    day = c.get(f"/api/fitness/day/{gym_days[0]['day']}", headers=H(s)).json()
    assert [m["key"] for m in day["meals"]] == ["pre", "breakfast", "lunch", "snack", "dinner"]
    assert abs(day["total"]["kcal"] - day["targets"]["kcal"]) <= 0.12 * day["targets"]["kcal"]
