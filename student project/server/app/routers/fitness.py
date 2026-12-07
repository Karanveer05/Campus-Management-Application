"""Gym Planner: the questionnaire, the workout and diet plan, the gym and meal times found in the student's free time, ticks, weight and lifts."""
import json
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_student
from ..models import FitnessLog, FitnessProfile, FitnessSlot, User
from ..services import fitness as fit
from ..services import studyplan
from ..services.common import now_utc
from ..services.fitness_data import EXERCISES, FOOD

router = APIRouter(prefix="/api/fitness", tags=["gym planner"])
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
ISO = r"^\d{4}-\d{2}-\d{2}$"
ORDER = ["breakfast", "lunch", "snack", "pre", "post", "dinner"]


class ProfileIn(BaseModel):
    goal: Literal["lose_fat", "build_muscle", "maintain", "strength", "recomp"]
    sex: Literal["male", "female"]
    age: int = Field(ge=14, le=70)
    height_cm: float = Field(ge=120, le=230)
    weight_kg: float = Field(ge=30, le=250)
    target_weight_kg: float | None = Field(default=None, ge=30, le=250)
    activity: Literal["sedentary", "light", "moderate", "very"] = "light"
    experience: Literal["beginner", "intermediate", "advanced"] = "beginner"
    equipment: Literal["gym", "dumbbells", "home"] = "gym"
    days_per_week: int = Field(default=3, ge=2, le=6)
    session_minutes: int = Field(default=60, ge=30, le=120)
    time_pref: Literal["morning", "afternoon", "evening", "any"] = "evening"
    fixed_days: list[int] = Field(default=[], max_length=6)
    diet: Literal["veg", "egg", "nonveg", "vegan"] = "veg"
    allergies: list[Literal["dairy", "nuts", "gluten", "soy", "eggs", "seafood"]] = []
    budget: Literal["low", "medium", "high"] = "medium"
    injuries: list[Literal["knee", "lower_back", "shoulder", "wrist"]] = []
    wake: str = Field(default="06:30", pattern=HHMM)
    sleep: str = Field(default="23:00", pattern=HHMM)
    reminders: bool = True
    dislikes: list[str] = Field(default=[], max_length=80)


def _row(db: Session, user: User) -> FitnessProfile | None:
    return db.get(FitnessProfile, user.id)


def _need(db: Session, user: User) -> tuple[FitnessProfile, dict]:
    row = _row(db, user)
    if not row:
        raise HTTPException(409, "Answer the Gym Planner questions first.")
    return row, fit.profile_of(row)


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _day(day: str) -> date:
    try:
        return date.fromisoformat(day)
    except ValueError:
        raise HTTPException(422, "That is not a real date.")


# ---------------------------------------------------------------------------------- the questionnaire
@router.get("/profile")
def get_profile(user: User = Depends(require_student), db: Session = Depends(get_db)):
    row = _row(db, user)
    return {"profile": fit.profile_of(row), "defaults": fit.DEFAULTS, "goals": fit.GOALS,
            "foods": [{"id": f["id"], "name": f["name"], "role": f["role"]} for f in sorted(FOOD.values(), key=lambda f: (f["role"], f["name"]))]}


@router.put("/profile")
def put_profile(body: ProfileIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    data = body.model_dump()
    days = sorted({d for d in data["fixed_days"] if 0 <= d <= 6})
    if days and len(days) < 2:
        raise HTTPException(422, "Choose at least two workout days, or leave the days to the app.")
    data["fixed_days"] = days
    data["dislikes"] = sorted({d for d in data["dislikes"] if d in FOOD})
    if days:
        data["days_per_week"] = len(days)
    if data["goal"] == "lose_fat" and data["target_weight_kg"] and data["target_weight_kg"] >= data["weight_kg"]:
        raise HTTPException(422, "Your goal weight must be below your current weight to lose fat.")
    if data["goal"] in ("build_muscle", "strength") and data["target_weight_kg"] and data["target_weight_kg"] <= data["weight_kg"]:
        raise HTTPException(422, "Your goal weight must be above your current weight to build muscle.")
    if fit.mins(data["sleep"]) - fit.mins(data["wake"]) < 600:
        raise HTTPException(422, "Wake-up and sleep times must be at least ten hours apart.")
    row = _row(db, user)
    if not row:
        row = FitnessProfile(user_id=user.id)
        db.add(row)
    row.data_json, row.updated_at = json.dumps(data), now_utc()
    db.execute(delete(FitnessSlot).where(FitnessSlot.user_id == user.id, FitnessSlot.day >= date.today().isoformat()))     # the times are found again for the new answers
    db.commit()
    p = fit.profile_of(row)
    return {"profile": p, "targets": fit.targets(p, row.calorie_adjust)}


# ---------------------------------------------------------------------------------- the whole plan
@router.get("/overview")
def overview(user: User = Depends(require_student), db: Session = Depends(get_db)):
    row, p = _need(db, user)
    review = fit.auto_review(db, user.id, row, p)
    tg = fit.targets(p, row.calorie_adjust)
    split = [fit.build_workout(p, k) for k in range(len(fit.split_for(p)))]
    for w in split:
        for e in w["exercises"]:
            e.pop("alternatives", None)
    return {"profile": p, "goal_label": fit.GOALS[p["goal"]], "targets": tg, "workouts": split, "review": review,
            "adherence": fit.adherence(db, user.id, date.today())}


# ---------------------------------------------------------------------------------- week and day
def _slot_out(r: FitnessSlot, done: set[str]) -> dict:
    return {"key": r.key, "start": r.start, "end": r.end, "note": r.note, "done": ("gym" if r.key == "gym" else "meal:" + r.key) in done}


@router.get("/week")
def week(start: str | None = None, user: User = Depends(require_student), db: Session = Depends(get_db)):
    row, p = _need(db, user)
    monday = _monday(_day(start) if start else date.today())
    rows = fit.ensure_week(db, user.id, p, monday)
    done = {(r.day, r.key) for r in db.scalars(select(FitnessLog).where(FitnessLog.user_id == user.id, FitnessLog.kind == "done", FitnessLog.value > 0, FitnessLog.day >= monday.isoformat(), FitnessLog.day <= (monday + timedelta(days=6)).isoformat()))}
    days = []
    for i in range(7):
        d = monday + timedelta(days=i)
        iso = d.isoformat()
        k = fit.workout_index(rows, iso)
        gym = next((r for r in rows[iso] if r.key == "gym"), None)
        w = fit.build_workout(p, k) if k is not None else None
        days.append({"day": iso, "weekday": fit.DAY_NAMES[i], "workout": {"name": w["name"], "focus": w["focus"], "minutes": w["minutes"]} if w else None, "gym_note": gym.note if gym and not gym.start else "",
                     "slots": [_slot_out(r, {k2 for (d2, k2) in done if d2 == iso}) for r in sorted(rows[iso], key=lambda r: (r.start or "99:99", r.id))]})
    return {"start": monday.isoformat(), "end": (monday + timedelta(days=6)).isoformat(), "days": days}


def _last_lift(db: Session, user_id: int, ex: str, before: str) -> dict | None:
    r = db.scalar(select(FitnessLog).where(FitnessLog.user_id == user_id, FitnessLog.kind == "lift", FitnessLog.key == ex, FitnessLog.day < before).order_by(FitnessLog.day.desc()))
    return {"day": r.day, **json.loads(r.extra_json or "{}")} if r else None


@router.get("/day/{day}")
def day_view(day: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    row, p = _need(db, user)
    d = _day(day)
    rows = fit.ensure_week(db, user.id, p, _monday(d))
    tg = fit.targets(p, row.calorie_adjust)
    logs = {(r.kind, r.key): r for r in db.scalars(select(FitnessLog).where(FitnessLog.user_id == user.id, FitnessLog.day == day))}
    swaps = {k[1]: json.loads(v.extra_json)["to"] for k, v in logs.items() if k[0] == "swap"}
    slots = {r.key: r for r in rows[day]}
    gym = slots.get("gym")
    k = fit.workout_index(rows, day)
    workout = None
    if k is not None:
        workout = fit.build_workout(p, k, swaps)
        for e in workout["exercises"]:
            e["last"] = _last_lift(db, user.id, e["id"], day)
            e["next"] = fit.suggest_next(e["last"], e["top"], e["muscle"] in ("chest", "back", "shoulders", "biceps", "triceps"))
            today_log = logs.get(("lift", e["id"]))
            e["logged"] = json.loads(today_log.extra_json).get("sets") if today_log else None
    keys = sorted((x for x in ORDER if x in slots), key=lambda k: (slots[k].start or "99:99", ORDER.index(k))) or fit.meal_keys(False, False)       # in the order they are eaten
    rerolls = {k[1]: int(v.value) for k, v in logs.items() if k[0] == "reroll"}
    diet = fit.build_meals(p, tg, f"{user.id}-{row.diet_seed}-{day}", keys, rerolls)
    meals, eaten_k, eaten_p = [], 0, 0.0
    for m in diet["meals"]:
        s = slots.get(m["key"])
        done = bool(logs.get(("done", "meal:" + m["key"])) and logs[("done", "meal:" + m["key"])].value)
        act = logs.get(("actual", m["key"]))
        actual = {"kcal": int(act.value), **json.loads(act.extra_json or "{}")} if act else None
        if actual:
            eaten_k, eaten_p = eaten_k + actual["kcal"], eaten_p + actual.get("protein", 0)
        elif done:
            eaten_k, eaten_p = eaten_k + m["kcal"], eaten_p + m["protein"]
        meals.append({**m, "start": s.start if s else None, "end": s.end if s else None, "note": s.note if s else "", "done": done or bool(actual), "actual": actual, "shuffles": rerolls.get(m["key"], 0)})
    water = logs.get(("water", ""))
    diet_notes = []
    if diet["total"]["protein"] < 0.9 * tg["protein_g"]:
        diet_notes.append(f"With your diet and budget this menu reaches {round(diet['total']['protein'])} g of your {tg['protein_g']} g protein target."
                          + (" A higher food budget (whey, hung curd, plant protein) or one extra protein shake closes the gap." if p["budget"] != "high" else " One extra protein shake or a bigger portion of dal, soya or paneer closes the gap."))
    timeline = [{"start": b["start"], "end": b["end"], "kind": b["kind"], "title": b["title"], "sub": b["sub"]} for b in studyplan.busy_intervals(db, user.id, d)]
    return {"day": day, "weekday": fit.DAY_NAMES[d.weekday()], "gym": {**_slot_out(gym, set()), "done": bool(logs.get(("done", "gym")) and logs[("done", "gym")].value)} if gym else None,
            "workout": workout, "meals": meals, "total": diet["total"], "eaten": {"kcal": eaten_k, "protein": round(eaten_p, 1)}, "diet_notes": diet_notes, "targets": tg, "timeline": timeline,
            "water": {"glasses": int(water.value) if water else 0, "goal": tg["glasses_gym"] if workout else tg["glasses"]},
            "weight": next(({"kg": v.value} for kk, v in logs.items() if kk[0] == "weight"), None)}


class CheckIn(BaseModel):
    key: str = Field(max_length=24)
    done: bool = True


@router.post("/day/{day}/check")
def check(day: str, body: CheckIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    _need(db, user)
    d = _day(day)
    if d > date.today():
        raise HTTPException(409, "You can tick things off on the day itself.")
    name = body.key[5:] if body.key.startswith("meal:") else body.key
    if body.key != "gym" and not body.key.startswith("meal:") or not db.scalar(select(FitnessSlot.id).where(FitnessSlot.user_id == user.id, FitnessSlot.day == day, FitnessSlot.key == name)):
        raise HTTPException(404, "That is not on the plan for this day.")
    fit.log_put(db, user.id, day, "done", body.key, 1 if body.done else 0)
    return {"ok": True}


def _meal_key(db: Session, user: User, day: str, key: str) -> None:
    _need(db, user)
    _day(day)
    if key not in ORDER:
        raise HTTPException(404, "That is not a meal.")


@router.post("/day/{day}/meal/{key}/shuffle")
def shuffle_meal(day: str, key: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Another meal in place of this one on this day (the rest of the day is worked out again so the totals still add up)."""
    _meal_key(db, user, day, key)
    cur = fit.log_get(db, user.id, day, "reroll", key)
    fit.log_put(db, user.id, day, "reroll", key, (cur.value if cur else 0) + 1)
    db.execute(delete(FitnessLog).where(FitnessLog.user_id == user.id, FitnessLog.day == day, FitnessLog.kind == "actual", FitnessLog.key == key))   # a new meal: what was logged for the old one no longer applies
    db.commit()
    return {"ok": True}


class ActualIn(BaseModel):
    kcal: int = Field(ge=0, le=4000)
    protein: float = Field(default=0, ge=0, le=300)
    note: str = Field(default="", max_length=200)


@router.post("/day/{day}/meal/{key}/actual")
def meal_actual(day: str, key: str, body: ActualIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """The student ate something else: what they really had (calories, protein, a note) replaces the plan's numbers for this meal in the day's total."""
    _meal_key(db, user, day, key)
    if _day(day) > date.today():
        raise HTTPException(409, "You can log a meal on the day itself.")
    fit.log_put(db, user.id, day, "actual", key, body.kcal, {"protein": body.protein, "note": body.note.strip()})
    fit.log_put(db, user.id, day, "done", "meal:" + key, 1)
    return {"ok": True}


@router.delete("/day/{day}/meal/{key}/actual", status_code=204)
def clear_actual(day: str, key: str, user: User = Depends(require_student), db: Session = Depends(get_db)):
    _meal_key(db, user, day, key)
    db.execute(delete(FitnessLog).where(FitnessLog.user_id == user.id, FitnessLog.day == day, FitnessLog.kind == "actual", FitnessLog.key == key))
    db.commit()


class WaterIn(BaseModel):
    glasses: int = Field(ge=0, le=30)


@router.post("/day/{day}/water")
def water(day: str, body: WaterIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    _need(db, user)
    if _day(day) > date.today():
        raise HTTPException(409, "You can log water on the day itself.")
    fit.log_put(db, user.id, day, "water", "", body.glasses)
    return {"glasses": body.glasses}


class SwapIn(BaseModel):
    frm: str
    to: str


@router.put("/day/{day}/swap")
def swap(day: str, body: SwapIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Use another exercise for the same muscle today (one that suits the student's equipment and injuries)."""
    _, p = _need(db, user)
    _day(day)
    if body.frm not in EXERCISES or body.to not in fit.candidates(p, EXERCISES[body.frm]["muscle"]):
        raise HTTPException(422, "That exercise does not replace this one for your equipment and injuries.")
    if body.to != body.frm:
        fit.log_put(db, user.id, day, "swap", body.frm, 0, {"to": body.to})
    else:
        db.execute(delete(FitnessLog).where(FitnessLog.user_id == user.id, FitnessLog.day == day, FitnessLog.kind == "swap", FitnessLog.key == body.frm))
        db.commit()
    return {"ok": True}


class SetIn(BaseModel):
    kg: float = Field(default=0, ge=0, le=500)
    reps: int = Field(ge=0, le=500)


class LiftIn(BaseModel):
    day: str = Field(pattern=ISO)
    exercise: str
    sets: list[SetIn] = Field(max_length=12)


@router.post("/lift")
def lift(body: LiftIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    _need(db, user)
    if body.exercise not in EXERCISES:
        raise HTTPException(422, "Unknown exercise.")
    if _day(body.day) > date.today():
        raise HTTPException(409, "You can log a workout on the day itself.")
    sets = [s.model_dump() for s in body.sets if s.reps > 0]
    if not sets:
        db.execute(delete(FitnessLog).where(FitnessLog.user_id == user.id, FitnessLog.day == body.day, FitnessLog.kind == "lift", FitnessLog.key == body.exercise))
        db.commit()
        return {"sets": []}
    fit.log_put(db, user.id, body.day, "lift", body.exercise, max(s["kg"] for s in sets), {"sets": sets})
    return {"sets": sets}


class WeightIn(BaseModel):
    day: str = Field(pattern=ISO)
    kg: float = Field(ge=25, le=300)
    waist_cm: float | None = Field(default=None, ge=40, le=200)


@router.post("/weight")
def weight(body: WeightIn, user: User = Depends(require_student), db: Session = Depends(get_db)):
    row, p = _need(db, user)
    if _day(body.day) > date.today():
        raise HTTPException(409, "You cannot weigh in for a future day.")
    fit.log_put(db, user.id, body.day, "weight", "", body.kg)
    if body.waist_cm:
        fit.log_put(db, user.id, body.day, "waist", "", body.waist_cm)
    latest = db.scalar(select(FitnessLog).where(FitnessLog.user_id == user.id, FitnessLog.kind == "weight").order_by(FitnessLog.day.desc()))
    if latest:                                                              # the calorie targets follow the real weight
        data = json.loads(row.data_json)
        data["weight_kg"] = latest.value
        row.data_json = json.dumps(data)
        db.commit()
    return {"ok": True, "weight_kg": latest.value if latest else body.kg}


@router.post("/shuffle")
def shuffle(user: User = Depends(require_student), db: Session = Depends(get_db)):
    """Another set of meals with the same calories and protein."""
    row, _ = _need(db, user)
    row.diet_seed += 1
    db.commit()
    return {"seed": row.diet_seed}


# ---------------------------------------------------------------------------------- progress
@router.get("/progress")
def progress(user: User = Depends(require_student), db: Session = Depends(get_db)):
    row, p = _need(db, user)
    today = date.today()
    review = fit.auto_review(db, user.id, row, p)
    logs = db.scalars(select(FitnessLog).where(FitnessLog.user_id == user.id).order_by(FitnessLog.day)).all()
    waist = {r.day: r.value for r in logs if r.kind == "waist"}
    weights = [{"day": r.day, "kg": r.value, "waist": waist.get(r.day)} for r in logs if r.kind == "weight"]
    gym_done = sorted(r.day for r in logs if r.kind == "done" and r.key == "gym" and r.value > 0)
    weeks = []
    for i in range(7, -1, -1):
        mon = _monday(today) - timedelta(weeks=i)
        lo, hi = mon.isoformat(), (mon + timedelta(days=6)).isoformat()
        planned = db.scalars(select(FitnessSlot).where(FitnessSlot.user_id == user.id, FitnessSlot.key == "gym", FitnessSlot.start.is_not(None), FitnessSlot.day >= lo, FitnessSlot.day <= hi)).all()
        weeks.append({"start": lo, "done": sum(1 for d in gym_done if lo <= d <= hi), "planned": len(planned) or p["days_per_week"]})
    past = [r for r in db.scalars(select(FitnessSlot).where(FitnessSlot.user_id == user.id, FitnessSlot.key == "gym", FitnessSlot.start.is_not(None), FitnessSlot.day <= today.isoformat()).order_by(FitnessSlot.day.desc()))]
    streak = 0
    for r in past:                                                          # planned sessions in a row, newest first, that were done
        if r.day in gym_done:
            streak += 1
        elif r.day < today.isoformat():
            break
    best: dict[str, dict] = {}
    for r in logs:
        if r.kind != "lift":
            continue
        for s in json.loads(r.extra_json or "{}").get("sets", []):
            cur = best.get(r.key)
            if not cur or (s["kg"], s["reps"]) > (cur["kg"], cur["reps"]):
                best[r.key] = {"id": r.key, "name": EXERCISES[r.key]["name"], "kg": s["kg"], "reps": s["reps"], "day": r.day}
    adjusts = [{"day": r.day, "change": int(r.value), "message": json.loads(r.extra_json or "{}").get("message", "")} for r in logs if r.kind == "adjust"]
    tg = fit.targets(p, row.calorie_adjust)
    return {"weights": weights, "start_kg": weights[0]["kg"] if weights else None, "now_kg": weights[-1]["kg"] if weights else p["weight_kg"], "target_kg": p.get("target_weight_kg"),
            "weeks": weeks, "total_sessions": len(gym_done), "streak": streak, "records": sorted(best.values(), key=lambda b: -b["kg"])[:8], "adjustments": adjusts[-6:],
            "review": review, "adherence": fit.adherence(db, user.id, today), "adherence_month": fit.adherence(db, user.id, today, 28), "targets": tg}
