"""Gym Planner: the numbers (calories, protein, water), the workout split with its exercises, the meals, the clock slots found in the student's free time,
and the weekly review that adjusts calories from logged weight. All rules, no AI and no network. General fitness guidance, not medical advice."""
import json
import math
import random
from urllib.parse import quote_plus
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import FitnessLog, FitnessProfile, FitnessSlot
from . import studyplan
from .fitness_data import (BOOSTERS, COOLDOWN, DIET_RANK, EQUIPMENT_HAS, EXERCISES, FINISHERS, FOOD, FOODS, OIL, ORDER, WARMUP)
from .fitness_steps import STEPS
from .studyplan import hhmm, mins

GOALS = {"lose_fat": "Lose fat", "build_muscle": "Build muscle", "maintain": "Stay fit and maintain", "strength": "Get stronger", "recomp": "Tone up (lose fat, keep muscle)"}
DEFAULTS = dict(goal="lose_fat", sex="male", age=19, height_cm=170, weight_kg=65.0, target_weight_kg=None, activity="light", experience="beginner", equipment="gym",
                days_per_week=3, session_minutes=60, time_pref="evening", fixed_days=[], diet="veg", allergies=[], budget="medium", injuries=[], wake="06:30", sleep="23:00",
                reminders=True, dislikes=[])
LEVEL = {"beginner": 1, "intermediate": 2, "advanced": 3}
DAY_NAMES = studyplan.DAY_NAMES
DEFAULT_PATTERN = {2: [0, 3], 3: [0, 2, 4], 4: [0, 1, 3, 4], 5: [0, 1, 2, 4, 5], 6: [0, 1, 2, 3, 4, 5]}


def profile_of(row: FitnessProfile | None) -> dict | None:
    """The saved answers merged over the defaults, or None when the student has not answered yet."""
    if not row:
        return None
    return {**DEFAULTS, **json.loads(row.data_json or "{}")}


# ---------------------------------------------------------------------------------- the numbers
def targets(p: dict, adjust: int = 0) -> dict:
    w, h, age = p["weight_kg"], p["height_cm"], p["age"]
    bmr = 10 * w + 6.25 * h - 5 * age + (5 if p["sex"] == "male" else -161)
    base = {"sedentary": 1.2, "light": 1.3, "moderate": 1.42, "very": 1.55}[p["activity"]]
    train = p["days_per_week"] * p["session_minutes"] * 5.5 / 7
    tdee = bmr * base + train
    bmi = w / (h / 100) ** 2
    notes: list[str] = []
    goal = p["goal"]
    mult = {"lose_fat": 0.80 if bmi >= 27 else 0.85 if bmi >= 23 else 0.90, "build_muscle": 1.10, "maintain": 1.0, "strength": 1.05, "recomp": 0.95}[goal]
    if age < 18 and mult < 1:
        mult = max(mult, 0.90)
        notes.append("You are under 18, so the calorie deficit is kept small. Growing bodies need fuel: focus on training and food quality.")
    if goal == "lose_fat" and bmi < 18.5:
        mult = 1.0
        notes.append("Your BMI is in the underweight range, so this plan keeps your calories at maintenance instead of cutting them. Please talk to a doctor before trying to lose weight.")
    elif goal == "lose_fat" and bmi < 20.5:
        notes.append("You are already quite lean, so the cut is gentle. Consider 'Tone up' or 'Build muscle' as a goal.")
    if goal == "build_muscle" and bmi >= 30:
        mult = 1.0
        notes.append("With your BMI a calorie surplus is not needed: you can build muscle at maintenance calories while fat comes off.")
    kcal = tdee * mult + adjust
    floor = min(tdee, 1500 if p["sex"] == "male" else 1200)
    if kcal < floor:
        kcal = floor
        notes.append("Calories are held at a safe minimum. Burn more through walking rather than eating less.")
    kcal = int(round(kcal / 10) * 10)
    ref = min(w, 25 * (h / 100) ** 2) if bmi < 30 else (25 * (h / 100) ** 2 + w) / 2        # protein is counted on a lean weight for a high BMI
    protein = round(ref * {"lose_fat": 2.0, "build_muscle": 1.8, "maintain": 1.5, "strength": 1.8, "recomp": 2.0}[goal])
    protein = max(protein, round(w * 1.2))
    fat = max(round(max(0.7 * ref, 0.25 * kcal / 9)), 35)
    carbs = max(round((kcal - 4 * protein - 9 * fat) / 4), 100)
    water = round(0.035 * w, 1)
    pct = {"lose_fat": -0.5, "build_muscle": 0.2, "strength": 0.15, "maintain": 0.0, "recomp": -0.1}[goal]
    rate = round(pct * w / 100, 2)
    weeks = None
    tw = p.get("target_weight_kg")
    if tw and rate and (tw - w) * rate > 0:
        weeks = math.ceil(abs(tw - w) / abs(rate))
    bmi_label = "underweight" if bmi < 18.5 else "healthy" if bmi < 25 else "overweight" if bmi < 30 else "obese range"
    return {"bmr": round(bmr), "tdee": round(tdee), "kcal": kcal, "protein_g": protein, "carbs_g": carbs, "fat_g": fat, "water_l": water, "water_gym_l": round(water + 0.5, 1),
            "glasses": math.ceil(water / 0.25), "glasses_gym": math.ceil((water + 0.5) / 0.25), "steps": 9000 if goal in ("lose_fat", "recomp") else 7500, "bmi": round(bmi, 1),
            "bmi_label": bmi_label, "weekly_kg": rate, "weeks_to_goal": weeks, "notes": notes, "adjust": adjust}


# ---------------------------------------------------------------------------------- workouts
_FULL = [("quads", 0), ("chest", 0), ("back", 0), ("hams", 0), ("shoulders", 0), ("core", 0), ("calves", 0)]
_PUSH = [("chest", 0), ("shoulders", 0), ("chest", 1), ("side_delt", 0), ("triceps", 0), ("triceps", 1), ("core", 0)]
_PULL = [("back", 0), ("back", 1), ("rear_delt", 0), ("biceps", 0), ("biceps", 1), ("back", 2), ("core", 1)]
_LEGS = [("quads", 0), ("hams", 0), ("quads", 1), ("hams", 1), ("calves", 0), ("core", 0), ("quads", 2)]
_UPPER = [("chest", 0), ("back", 0), ("shoulders", 0), ("back", 1), ("biceps", 0), ("triceps", 0), ("chest", 1)]
_LOWER = [("quads", 0), ("hams", 0), ("quads", 1), ("hams", 1), ("calves", 0), ("core", 0), ("quads", 2)]


def _day(name, focus, slots, shift=0):
    return {"name": name, "focus": focus, "slots": slots, "shift": shift}


def split_for(p: dict) -> list[dict]:
    """The workout days of one week: a full-body split for few days, upper/lower for four, push-pull-legs for five or six."""
    n, lvl = p["days_per_week"], LEVEL[p["experience"]]
    if n == 2:
        return [_day("Full body A", "whole body", _FULL), _day("Full body B", "whole body", _FULL, 1)]
    if n == 3:
        if lvl == 3:
            return [_day("Push", "chest, shoulders, triceps", _PUSH), _day("Pull", "back, biceps", _PULL), _day("Legs", "quads, hamstrings, calves", _LEGS)]
        return [_day("Full body A", "whole body", _FULL), _day("Full body B", "whole body", _FULL, 1), _day("Full body C", "whole body", _FULL, 2)]
    if n == 4:
        return [_day("Upper A", "chest, back, shoulders, arms", _UPPER), _day("Lower A", "legs and core", _LOWER), _day("Upper B", "chest, back, shoulders, arms", _UPPER, 1), _day("Lower B", "legs and core", _LOWER, 1)]
    ppl = [_day("Push", "chest, shoulders, triceps", _PUSH), _day("Pull", "back, biceps", _PULL), _day("Legs", "quads, hamstrings, calves", _LEGS)]
    if n == 5:
        return ppl + [_day("Upper", "chest, back, shoulders, arms", _UPPER, 1), _day("Lower", "legs and core", _LOWER, 1)]
    return ppl + [{**d, "name": d["name"] + " 2", "shift": 1} for d in ppl]


def _allowed(p: dict, ex: dict) -> bool:
    return ex["eq"] in EQUIPMENT_HAS[p["equipment"]] and ex["level"] <= LEVEL[p["experience"]] and not set(ex["avoid"]) & set(p["injuries"])


def candidates(p: dict, muscle: str) -> list[str]:
    return [i for i in ORDER.get(muscle, []) if _allowed(p, EXERCISES[i])]


def _reps(p: dict, main: bool, timed: bool) -> tuple[str, int, int]:
    """(rep range, rest seconds, the top of the range)."""
    if timed:
        return ("30–45 sec", 45, 45) if LEVEL[p["experience"]] == 1 else ("45–60 sec", 45, 60)
    g = p["goal"]
    if g == "strength":
        return ("4–6", 150, 6) if main else ("8–10", 90, 10)
    if g == "build_muscle":
        return ("6–10", 90, 10) if main else ("10–15", 60, 15)
    return ("8–12", 60, 12) if main else ("12–15", 45, 15)


def build_workout(p: dict, k: int, swaps: dict[str, str] | None = None) -> dict:
    """The k-th workout day of the week (0 based): exercises chosen for the student's equipment, level and injuries, each with sets, reps, rest and a tip."""
    days = split_for(p)
    day = days[k % len(days)]
    n = max(4, min(7, (p["session_minutes"] - 10) // 8))
    used: set[str] = set()
    out, skipped = [], []
    lvl = LEVEL[p["experience"]]
    for idx, (muscle, variant) in enumerate(day["slots"][:n]):
        cands = candidates(p, muscle)
        if not cands:
            skipped.append(muscle)
            continue
        start = (variant + day["shift"]) % len(cands)
        pick = next((cands[(start + j) % len(cands)] for j in range(len(cands)) if cands[(start + j) % len(cands)] not in used), None)
        if pick is None:
            continue
        chosen = (swaps or {}).get(pick)
        if chosen in cands and chosen not in used:
            pick = chosen
        used.add(pick)
        ex = EXERCISES[pick]
        main = idx < 3 and not ex["timed"]
        reps, rest, top = _reps(p, main, ex["timed"])
        sets = 3 if ex["timed"] else {1: (3, 2), 2: (4, 3), 3: (4, 4)}[lvl][0 if main else 1]
        out.append({"id": pick, "name": ex["name"], "muscle": ex["muscle"], "sets": sets, "reps": reps, "rest_s": rest, "top": top, "tip": ex["tip"], "timed": ex["timed"], "main": main,
                    "bodyweight": ex["eq"] == "bw", "steps": STEPS[pick].split("|"), "video": "https://www.youtube.com/results?search_query=" + quote_plus(ex["name"] + " proper form"), "alternatives": [{"id": c, "name": EXERCISES[c]["name"]} for c in cands if c not in used and c != pick][:4]})
    fin = None
    if p["goal"] in ("lose_fat", "recomp"):
        fin = FINISHERS[p["equipment"]][1 if "knee" in p["injuries"] else 0]
    work = sum(e["sets"] * (45 + e["rest_s"]) for e in out) / 60
    minutes = round(8 + work + (12 if fin else 0) + 5)
    notes = []
    if p["injuries"]:
        notes.append("Exercises that load " + ", ".join(i.replace("_", " ") for i in p["injuries"]) + " were left out or swapped. Stop any exercise that causes sharp pain.")
    if skipped:
        notes.append("A few exercises were left out because they need equipment you do not have or do not suit your injuries.")
    return {"index": k, "name": day["name"], "focus": day["focus"], "warmup": WARMUP, "exercises": out, "finisher": fin, "cooldown": COOLDOWN, "minutes": minutes, "notes": notes}


def suggest_next(last: dict | None, top: int, upper: bool) -> dict | None:
    """Progressive overload from the last logged sets: all sets at the top of the rep range means add a little weight, otherwise add a rep."""
    if not last or not last.get("sets"):
        return None
    sets = last["sets"]
    kg = max(s.get("kg") or 0 for s in sets)
    reps = [s.get("reps") or 0 for s in sets if (s.get("kg") or 0) == kg] or [0]
    if min(reps) >= top:
        return {"kg": round(kg + (2.5 if upper else 5), 1) if kg else 0, "text": f"Add weight: {round(kg + (2.5 if upper else 5), 1)} kg" if kg else "Add 2–3 reps or make it harder (slower reps, a pause)"}
    return {"kg": kg, "text": f"Same weight ({kg:g} kg): aim for {min(reps) + 1} reps on every set" if kg else f"Aim for {min(reps) + 1} reps on every set"}


# ---------------------------------------------------------------------------------- meals
def _pool(p: dict) -> list[dict]:
    rank, cost = DIET_RANK[p["diet"]], {"low": 1, "medium": 2, "high": 3}[p["budget"]]
    bad, skip = set(p["allergies"]), set(p.get("dislikes") or [])
    return [f for f in FOODS if DIET_RANK[f["diet"]] <= rank and f["cost"] <= cost and not bad & set(f["allergens"]) and f["id"] not in skip]


def _amount(f: dict, grams: float) -> tuple[float, str]:
    lo, hi = f["lo"], f["hi"]
    if f["unit"]:
        n = max(1, min(round(hi / f["unit"]), max(round(lo / f["unit"]), round(grams / f["unit"]))))
        return n * f["unit"], f"{n} {f['unit_name']}{'' if n == 1 else 's'}"
    g = max(lo, min(hi, round(grams / 10) * 10))
    return g, f"{int(g)} g"


def _item(f: dict, g: float, text: str) -> dict:
    k, pr, c, fa = (x * g / 100 for x in f["per"])
    return {"id": f["id"], "name": f["name"], "qty": text, "g": g, "kcal": round(k), "protein": round(pr, 1), "carbs": round(c, 1), "fat": round(fa, 1)}


def _totals(items: list[dict]) -> dict:
    return {"kcal": sum(i["kcal"] for i in items), "protein": round(sum(i["protein"] for i in items), 1), "carbs": round(sum(i["carbs"] for i in items), 1), "fat": round(sum(i["fat"] for i in items), 1)}


def make_meal(key: str, kcal: float, protein: float, pool: list[dict], rng: random.Random, lean: bool = False) -> list[dict]:
    """One meal: a protein food, a carbohydrate food and a side, sized to the calories and protein this meal has to carry (a booster is added when protein falls short).
    `lean` (a fat-loss goal) prefers protein foods with little fat and no nut butter."""
    main = key in ("breakfast", "lunch", "dinner")
    prots = [f for f in pool if f["role"] == "protein" and key in f["meals"]]
    if lean:
        prots = [f for f in prots if f["per"][1] / f["per"][0] >= (0.06 if main else 0.05)] or prots
    prots = prots or [f for f in pool if f["role"] == "protein"]
    carbs = [f for f in pool if f["role"] == "carb" and key in f["meals"]]
    sides = [f for f in pool if f["role"] == "side" and key in f["meals"] and not (lean and f["id"] == "peanut_butter")] if main else []
    items: list[dict] = []
    side = rng.choice(sides) if sides else None
    if side:
        g, t = _amount(side, side["lo"])
        items.append(_item(side, g, t))
    if key in ("lunch", "dinner"):
        items.append({"id": OIL["id"], "name": OIL["name"], "qty": OIL["qty"], "kcal": 45, "protein": 0.0, "carbs": 0.0, "fat": 5.0})
    pf = rng.choice(prots) if prots else None
    if pf:
        need = max(protein - sum(i["protein"] for i in items), 6)
        grams = min(need * 0.8 / (pf["per"][1] / 100), 0.5 * kcal / (pf["per"][0] / 100))                # one food never takes more than half the meal's calories
        g, t = _amount(pf, grams)
        items.append(_item(pf, g, t))
    cf = rng.choice(carbs) if carbs else None
    if cf:
        left = kcal - sum(i["kcal"] for i in items)
        if left >= 0.5 * cf["lo"] * cf["per"][0] / 100:                                                      # a carb food that would be mostly over the meal's calories is left out
            g, t = _amount(cf, left / (cf["per"][0] / 100))
            items.append(_item(cf, g, t))
    taken = {pf["id"]} if pf else set()
    for _ in range(2):                                                                                     # a booster (or two) when the meal is still short of protein
        short = protein - sum(i["protein"] for i in items)
        extra = [f for f in pool if f["id"] in BOOSTERS and key in f["meals"] and f["id"] not in taken and f["per"][1] >= 7.5 and (not lean or f["per"][1] / f["per"][0] >= 0.05)]
        if not pf or short < 8 or not extra:
            break
        b = rng.choice(extra)
        taken.add(b["id"])
        g, t = _amount(b, short / (b["per"][1] / 100))
        items.append(_item(b, g, t))
    return items


def rebalance(meals: list[dict], target: float, protein: float) -> None:
    """Nudge portions (one roti, one idli, 10 g at a time) until the day is within 5% of the calorie target, where the foods allow it: carbohydrate foods first,
    then, when the day is over, the least protein-dense protein foods as long as the day keeps 92% of its protein."""
    for _ in range(80):
        total = sum(m["kcal"] for m in meals)
        err = (total - target) / target
        if abs(err) <= 0.05:
            return
        step_dir = -1 if err > 0 else 1
        got_p = sum(m["protein"] for m in meals)
        best = None
        for roles in (("carb",), ("protein", "booster") if step_dir < 0 else ()):
            for m in meals:
                for idx, i in enumerate(m["items"]):
                    f = FOOD.get(i["id"])
                    if not f or f["role"] not in roles:
                        continue
                    g = i["g"] + step_dir * (f["unit"] or 10)
                    if g < f["lo"] or g > f["hi"]:
                        continue
                    if "carb" not in roles and got_p - (i["g"] - g) * f["per"][1] / 100 < 0.92 * protein:
                        continue
                    key = i["kcal"] if "carb" in roles else -f["per"][1] / f["per"][0]
                    if best is None or (key > best[0] if step_dir < 0 else key < best[0]):
                        best = (key, m, idx, f, g)
            if best:
                break
        if not best:
            return
        _, m, idx, f, g = best
        m["items"][idx] = _item(f, *_amount(f, g))
        m.update(_totals(m["items"]))


def meal_keys(gym_day: bool, post: bool, morning: bool = False) -> list[str]:
    """The meals of a day. After a morning workout breakfast is the post-workout meal, so there is a light snack before it and a normal evening snack."""
    if not gym_day:
        return ["breakfast", "lunch", "snack", "dinner"]
    if morning:
        return ["pre", "breakfast", "lunch", "snack", "dinner"]
    return ["breakfast", "lunch", "pre", "post", "dinner"] if post else ["breakfast", "lunch", "pre", "dinner"]


SHARES = {False: {"breakfast": .25, "lunch": .33, "snack": .12, "dinner": .30},
          True: {"breakfast": .22, "lunch": .30, "pre": .09, "post": .11, "dinner": .28}}
SHARES_MORNING = {"pre": .08, "breakfast": .27, "lunch": .30, "snack": .10, "dinner": .25}
SHARES_NOPOST = {"breakfast": .24, "lunch": .32, "pre": .10, "dinner": .34}
LABELS = {"breakfast": "Breakfast", "lunch": "Lunch", "snack": "Evening snack", "dinner": "Dinner", "pre": "Pre-workout snack", "post": "Post-workout meal"}


def build_meals(p: dict, tg: dict, seed: str, keys: list[str], rerolls: dict[str, int] | None = None) -> dict:
    """The meals of one day, each with foods and amounts. The calories and protein left after each meal carry over to the next, so the day lands near the target."""
    pool = _pool(p)
    shares = SHARES_MORNING if "snack" in keys and "pre" in keys else SHARES[False] if "snack" in keys else (SHARES[True] if "post" in keys else SHARES_NOPOST)
    rem_k, rem_p, rem_share = tg["kcal"], tg["protein_g"], sum(shares[k] for k in keys)
    meals = []
    for key in keys:
        s = shares[key]
        k, pr = rem_k * s / rem_share, rem_p * s / rem_share
        items = make_meal(key, k, pr, pool, random.Random(f"{seed}-{key}" + (f"-r{rerolls[key]}" if (rerolls or {}).get(key) else "")), lean=p["goal"] in ("lose_fat", "recomp"))
        tot = _totals(items)
        meals.append({"key": key, "label": LABELS[key], "items": items, **tot})
        rem_k, rem_p, rem_share = rem_k - tot["kcal"], rem_p - tot["protein"], rem_share - s
    rebalance(meals, tg["kcal"], tg["protein_g"])
    day = {"kcal": sum(m["kcal"] for m in meals), "protein": round(sum(m["protein"] for m in meals), 1), "carbs": round(sum(m["carbs"] for m in meals), 1), "fat": round(sum(m["fat"] for m in meals), 1)}
    return {"meals": meals, "total": day}


# ---------------------------------------------------------------------------------- slots in the free time
MEAL_RULES = {"breakfast": ("08:00", "06:30", "10:30", 20), "lunch": ("13:00", "11:30", "15:00", 30), "snack": ("17:00", "15:30", "18:30", 15), "dinner": ("20:30", "19:00", "22:30", 30)}
GYM_WINDOWS = {"morning": ("07:00", "05:30", "10:00"), "afternoon": ("15:30", "12:00", "17:00"), "evening": ("18:00", "16:30", "21:30"), "any": ("17:30", "06:00", "21:30")}
HARD = {"class", "event", "exam", "meeting"}
GYM_EXTRA = 20                       # minutes to change, travel and freshen up, on top of the workout


def _busy(db: Session, user_id: int, day: date) -> list[dict]:
    """What is on that day, without the gym and meal slots themselves, and without free periods and breaks (they are time the student can use)."""
    return [b for b in studyplan.busy_intervals(db, user_id, day, skip_fitness=True) if b["kind"] != "break" and not (b["kind"] == "class" and b["sub"] == "free")]


def find_slot(busy: list[dict], lo: str, hi: str, length: int, pref: str, step: int = 15) -> tuple[str, str] | None:
    a, b = mins(lo), mins(hi)
    best = None
    first = a if a % step == 0 else a + step - a % step
    for s in range(first, b - length + 1, step):
        if studyplan.clash(busy, hhmm(s), hhmm(s + length)):
            continue
        if best is None or abs(s - mins(pref)) < abs(best - mins(pref)):
            best = s
    return (hhmm(best), hhmm(best + length)) if best is not None else None


def _window(p: dict, lo: str, hi: str) -> tuple[str, str]:
    return hhmm(max(mins(lo), mins(p["wake"]))), hhmm(min(mins(hi), mins(p["sleep"])))


def plan_week(db: Session, user_id: int, p: dict, monday: date, today: date | None = None) -> None:
    """Choose the gym days and the clock time of the gym session and every meal for one week, from today on, and save them."""
    today = today or date.today()
    days = [monday + timedelta(days=i) for i in range(7)]
    live = [d for d in days if d >= today]
    if not live:
        return
    db.execute(delete(FitnessSlot).where(FitnessSlot.user_id == user_id, FitnessSlot.day.in_([d.isoformat() for d in live])))
    busy = {d: _busy(db, user_id, d) for d in live}
    center, lo, hi = GYM_WINDOWS[p["time_pref"]]
    glo, ghi = _window(p, lo, hi)
    length = p["session_minutes"] + GYM_EXTRA
    pattern = [d for d in (p["fixed_days"] or DEFAULT_PATTERN[p["days_per_week"]])]
    plan: dict[int, tuple[str, str] | None] = {}
    for wd in pattern:                                                      # the week's workout days: moved to a nearby day when the chosen one has no free time
        d = days[wd]
        if d < today:
            continue
        got = find_slot(busy[d], glo, ghi, length, center)
        if not got and not p["fixed_days"]:
            for alt in sorted((i for i in range(7) if i not in pattern and days[i] >= today and i not in plan), key=lambda i: (abs(i - wd), i)):
                got = find_slot(busy[days[alt]], glo, ghi, length, center)
                if got:
                    wd = alt
                    break
        plan[wd] = got
    rows = []
    for d in live:
        wd = d.weekday()
        gym = plan.get(wd)
        day_busy = list(busy[d])
        if wd in plan:
            if gym:
                rows.append(FitnessSlot(user_id=user_id, day=d.isoformat(), key="gym", start=gym[0], end=gym[1], note="Includes time to change and freshen up."))
                day_busy.append({"start": hhmm(max(0, mins(gym[0]) - 45)), "end": gym[1], "why": "Gym", "kind": "gym", "title": "Gym", "sub": ""})
            else:
                rows.append(FitnessSlot(user_id=user_id, day=d.isoformat(), key="gym", start=None, end=None, note="No free stretch long enough for a workout today. Try a shorter session or another time of day."))
        morning = bool(gym) and mins(gym[0]) < mins("11:00")               # breakfast after a morning workout is the post-workout meal
        post = bool(gym) and not morning and mins(gym[1]) < mins("19:00")  # dinner (about 20:30) is over 90 minutes after the workout: a small post-workout meal is added
        for key in meal_keys(bool(gym), post, morning):
            slot = _place_meal(p, key, d, day_busy, gym)
            slot.user_id = user_id
            rows.append(slot)
            if slot.start:
                day_busy.append({"start": slot.start, "end": slot.end, "why": LABELS[key], "kind": "meal", "title": LABELS[key], "sub": ""})
    db.add_all(rows)
    db.commit()


def _place_meal(p: dict, key: str, d: date, busy: list[dict], gym: tuple[str, str] | None) -> FitnessSlot:
    iso = d.isoformat()
    if key == "pre" and gym:                                                # 20 to 60 minutes before the workout
        g0 = mins(gym[0])
        got = find_slot([b for b in busy if b["kind"] != "gym"], hhmm(max(mins(p["wake"]), g0 - 60)), hhmm(g0 - 10), 15, hhmm(g0 - 35), 5)        # the 45 minutes kept free before the gym are for this
        return FitnessSlot(user_id=0, day=iso, key=key, start=got[0], end=got[1], note="30–45 minutes before you train.") if got else _loose(iso, key, "No gap before the gym: eat a banana on the way.")
    if key == "post" and gym:
        g1 = mins(gym[1])
        got = find_slot(busy, hhmm(g1), hhmm(min(23 * 60, g1 + 40)), 20, hhmm(g1), 5)
        return FitnessSlot(user_id=0, day=iso, key=key, start=got[0], end=got[1], note="Within an hour after training.") if got else _loose(iso, key, "Eat as soon as you get a few minutes.")
    pref, lo, hi, length = MEAL_RULES[key]
    lo, hi = _window(p, lo, hi)
    soft = [b for b in busy if b["kind"] in HARD or b["kind"] == "gym"]
    for n in (length, max(10, length // 2)):                               # a full-length slot, else a short one in a tight gap
        note = "" if n == length else "A short gap: eat quickly."
        step = 15 if n == length else 5                                    # a short meal may need an odd gap, like the ten minutes between gym and class
        got = find_slot(busy, lo, hi, n, pref, step)
        if not got:
            got = find_slot(soft, lo, hi, n, pref, step)                   # only self-study is in the way: the meal wins
            note = "Overlaps your self-study: move that session." if got else ""
        if got:
            return FitnessSlot(user_id=0, day=iso, key=key, start=got[0], end=got[1], note=note)
    return _loose(iso, key, "Classes fill this time. Carry food and eat in the nearest break.")


def _loose(iso: str, key: str, note: str) -> FitnessSlot:
    return FitnessSlot(user_id=0, day=iso, key=key, start=None, end=None, note=note)


def week_rows(db: Session, user_id: int, monday: date) -> dict[str, list[FitnessSlot]]:
    days = [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    out: dict[str, list[FitnessSlot]] = {d: [] for d in days}
    for r in db.scalars(select(FitnessSlot).where(FitnessSlot.user_id == user_id, FitnessSlot.day.in_(days)).order_by(FitnessSlot.id)):
        out[r.day].append(r)
    return out


def ensure_week(db: Session, user_id: int, p: dict, monday: date, force: bool = False) -> dict[str, list[FitnessSlot]]:
    """The saved slots of a week, made when there are none or when a class or event was added over one of them."""
    today = date.today()
    rows = week_rows(db, user_id, monday)
    live = [d for d in rows if date.fromisoformat(d) >= today]
    stale = force or (live and not any(rows[d] for d in live))
    if not stale:
        for d in live:
            hard = [b for b in _busy(db, user_id, date.fromisoformat(d)) if b["kind"] in HARD]
            if any(r.start and studyplan.clash(hard, r.start, r.end) for r in rows[d]):
                stale = True
                break
    if stale and live:
        plan_week(db, user_id, p, monday)
        rows = week_rows(db, user_id, monday)
    return rows


def workout_index(rows: dict[str, list[FitnessSlot]], day: str) -> int | None:
    """Which workout of the week this day is (0 first), or None for a rest day."""
    gym = sorted(d for d, rs in rows.items() if any(r.key == "gym" and r.start for r in rs))
    return gym.index(day) if day in gym else None


# ---------------------------------------------------------------------------------- logs and the weekly review
def log_get(db: Session, user_id: int, day: str, kind: str, key: str = "") -> FitnessLog | None:
    return db.scalar(select(FitnessLog).where(FitnessLog.user_id == user_id, FitnessLog.day == day, FitnessLog.kind == kind, FitnessLog.key == key))


def log_put(db: Session, user_id: int, day: str, kind: str, key: str, value: float, extra: dict | None = None) -> FitnessLog:
    row = log_get(db, user_id, day, kind, key)
    if not row:
        row = FitnessLog(user_id=user_id, day=day, kind=kind, key=key)
        db.add(row)
    row.value = value
    if extra is not None:
        row.extra_json = json.dumps(extra)
    db.commit()
    return row


def slope_per_week(points: list[tuple[date, float]]) -> float:
    """Straight-line change in kg a week through the weigh-ins."""
    x0 = points[0][0]
    xs = [(d - x0).days for d, _ in points]
    ys = [v for _, v in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return 7 * sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0


def adherence(db: Session, user_id: int, today: date, days: int = 7) -> dict:
    """Of the gym sessions and meals planned in the last days, the share the student ticked."""
    since = (today - timedelta(days=days - 1)).isoformat()
    planned = [r for r in db.scalars(select(FitnessSlot).where(FitnessSlot.user_id == user_id, FitnessSlot.day >= since, FitnessSlot.day <= today.isoformat())) if r.start]
    done = {(r.day, r.key) for r in db.scalars(select(FitnessLog).where(FitnessLog.user_id == user_id, FitnessLog.kind == "done", FitnessLog.day >= since, FitnessLog.day <= today.isoformat(), FitnessLog.value > 0))}
    gym = [r for r in planned if r.key == "gym"]
    meals = [r for r in planned if r.key != "gym"]
    g = sum(1 for r in gym if (r.day, "gym") in done)
    m = sum(1 for r in meals if (r.day, "meal:" + r.key) in done)
    total = len(gym) + len(meals)
    return {"gym_done": g, "gym_planned": len(gym), "meals_done": m, "meals_planned": len(meals), "ratio": round((g + m) / total, 2) if total else None}


def review(db: Session, user_id: int, row: FitnessProfile, p: dict, today: date) -> dict:
    """Compare the real weight trend with what the goal expects, and say how many calories to add or take off."""
    since = date.fromisoformat(row.last_review) if row.last_review else today - timedelta(days=21)
    pts = [(date.fromisoformat(r.day), r.value) for r in db.scalars(select(FitnessLog).where(FitnessLog.user_id == user_id, FitnessLog.kind == "weight", FitnessLog.day >= since.isoformat()).order_by(FitnessLog.day))]
    if len(pts) < 2 or (pts[-1][0] - pts[0][0]).days < 5:
        return {"status": "need_data", "message": "Log your weight at least twice, five or more days apart, and the plan will check itself against your real progress.", "change": 0}
    perweek = slope_per_week(pts)
    pct = perweek / (sum(v for _, v in pts) / len(pts)) * 100
    ad = adherence(db, user_id, today)
    out = {"rate_kg_week": round(perweek, 2), "pct_week": round(pct, 2), "adherence": ad["ratio"], "change": 0}
    if ad["ratio"] is not None and ad["ratio"] < 0.6:
        return {**out, "status": "hold", "message": f"You followed {round(ad['ratio'] * 100)}% of the plan this week. Stick to it for a full week before changing the numbers."}
    goal, change, why = p["goal"], 0, ""
    if goal == "lose_fat":
        if pct > -0.15:
            change, why = -150, "You are not losing weight fast enough"
        elif pct < -1.0:
            change, why = 150, "You are losing weight too fast, which costs muscle"
    elif goal in ("build_muscle", "strength"):
        if pct < 0.05:
            change, why = 150, "You are not gaining weight"
        elif pct > 0.5:
            change, why = -150, "You are gaining faster than muscle can grow, so some of it is fat"
    elif goal == "maintain":
        if pct > 0.3:
            change, why = -150, "Your weight is creeping up"
        elif pct < -0.3:
            change, why = 150, "Your weight is dropping"
    elif goal == "recomp":
        if pct > 0.2:
            change, why = -100, "Your weight is rising"
        elif pct < -0.4:
            change, why = 100, "You are losing faster than a recomposition needs"
    if not change:
        return {**out, "status": "ontrack", "message": f"On track: your weight is changing by {perweek:+.2f} kg a week, which suits your goal."}
    return {**out, "status": "adjust", "change": change, "message": f"{why} ({perweek:+.2f} kg a week). Calories {'up' if change > 0 else 'down'} by {abs(change)} a day."}


def auto_review(db: Session, user_id: int, row: FitnessProfile, p: dict, today: date | None = None) -> dict:
    """Run the review at most once a week and apply the change it asks for."""
    today = today or date.today()
    res = review(db, user_id, row, p, today)
    if res["status"] == "adjust" and (not row.last_review or (today - date.fromisoformat(row.last_review)).days >= 7):
        new = max(-500, min(500, row.calorie_adjust + res["change"]))
        res["change"] = new - row.calorie_adjust
        if res["change"]:
            row.calorie_adjust, row.last_review = new, today.isoformat()
            db.add(FitnessLog(user_id=user_id, day=today.isoformat(), kind="adjust", key=today.isoformat(), value=res["change"], extra_json=json.dumps({"message": res["message"]})))
            from .notify import notify
            notify(db, [user_id], "fitness", "Your calories were adjusted", res["message"], "gym")
            db.commit()
            res["applied"] = True
    return res


# ---------------------------------------------------------------------------------- reminders
def remind_due(db: Session, now: datetime | None = None, lead: int = 15) -> int:
    """Notify the students whose gym session or meal starts in the next `lead` minutes (once per slot). Returns how many were sent."""
    from .notify import notify
    now = now or datetime.now()
    day, lo, hi = now.date().isoformat(), hhmm(now.hour * 60 + now.minute), hhmm(min(23 * 60 + 59, now.hour * 60 + now.minute + lead))
    sent = 0
    for slot in db.scalars(select(FitnessSlot).where(FitnessSlot.day == day, FitnessSlot.reminded.is_(False), FitnessSlot.start.is_not(None), FitnessSlot.start >= lo, FitnessSlot.start <= hi)):
        row = db.get(FitnessProfile, slot.user_id)
        slot.reminded = True
        if not row or not json.loads(row.data_json or "{}").get("reminders", True):
            continue
        if slot.key == "gym":
            notify(db, [slot.user_id], "fitness", "Gym in 15 minutes", f"Your workout is at {slot.start}. Pack your bag and drink some water.", "gym")
        else:
            notify(db, [slot.user_id], "fitness", f"{LABELS.get(slot.key, 'Meal')} at {slot.start}", "Open the Gym Planner to see what to eat.", "gym")
        sent += 1
    db.commit()
    return sent
