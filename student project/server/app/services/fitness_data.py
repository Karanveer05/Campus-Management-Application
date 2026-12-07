"""The exercise and food tables the Gym Planner builds its plans from. Plain data: nothing here calls the network or an AI.

Food values are per 100 g as eaten (cooked where it is cooked): (kcal, protein g, carbs g, fat g). They are typical values, so plans are an estimate."""

# ---------------------------------------------------------------------------------- exercises
# id: (name, muscle, equipment needed: bw | db | gym, lowest level 1-3, injuries to avoid, tip, timed)
_EX = [
    # chest
    ("pushup", "Push-up", "chest", "bw", 1, (), "Body in one line, elbows about 45 degrees from your ribs, chest to just above the floor.", False),
    ("incline_pushup", "Incline push-up (hands on a bench)", "chest", "bw", 1, (), "Easier than the floor version: the higher the hands, the easier it is.", False),
    ("machine_chest_press", "Machine chest press", "chest", "gym", 1, ("shoulder",), "Shoulder blades back and down; do not let the handles pull your shoulders forward.", False),
    ("db_bench", "Dumbbell bench press", "chest", "db", 1, ("shoulder",), "Lower until your elbows are just below the bench, press up without banging the weights.", False),
    ("db_incline", "Incline dumbbell press", "chest", "db", 2, ("shoulder",), "Bench at about 30 degrees. Control the way down for two seconds.", False),
    ("bb_bench", "Barbell bench press", "chest", "gym", 2, ("shoulder",), "Feet planted, bar to the middle of the chest. Use a spotter for heavy sets.", False),
    ("pec_deck", "Pec deck / cable fly", "chest", "gym", 2, ("shoulder",), "A soft bend in the elbows; squeeze for a second in the middle.", False),
    ("dips", "Chest dips", "chest", "bw", 3, ("shoulder", "wrist"), "Lean forward a little. Stop if the front of the shoulder hurts.", False),
    # back
    ("inverted_row", "Inverted row (under a sturdy table or bar)", "back", "bw", 1, (), "Body straight, pull your chest to the edge, squeeze the shoulder blades.", False),
    ("lat_pulldown", "Lat pulldown", "back", "gym", 1, (), "Pull the bar to the upper chest, elbows down toward your pockets. Do not swing.", False),
    ("seated_row", "Seated cable row", "back", "gym", 1, (), "Chest tall, pull the handle to your belly, pause, then return slowly.", False),
    ("db_row", "One-arm dumbbell row (hand on a bench)", "back", "db", 1, ("lower_back",), "Keep the back flat, pull the elbow toward your hip, not your shoulder.", False),
    ("chest_row", "Chest-supported dumbbell row", "back", "db", 1, (), "Lie chest-down on an incline bench so your lower back does no work.", False),
    ("assisted_pullup", "Assisted pull-up machine", "back", "gym", 2, (), "Start with a weight that lets you do 8 clean reps.", False),
    ("pullup", "Pull-up", "back", "bw", 3, ("shoulder",), "Start from a full hang, chin over the bar. Use a band or negatives if you cannot yet.", False),
    ("bb_row", "Barbell row", "back", "gym", 3, ("lower_back",), "Hinge at the hips with a flat back, pull the bar to the belly.", False),
    ("superman", "Superman hold", "back", "bw", 1, ("lower_back",), "Lift arms and legs a little, squeeze the glutes, hold and breathe.", True),
    # shoulders
    ("db_press", "Seated dumbbell shoulder press", "shoulders", "db", 1, ("shoulder",), "Press straight up, do not arch your back.", False),
    ("machine_press", "Machine shoulder press", "shoulders", "gym", 1, ("shoulder",), "Seat height so the handles start at ear level.", False),
    ("pike_pushup", "Pike push-up", "shoulders", "bw", 2, ("shoulder", "wrist"), "Hips high in an upside-down V, lower the top of your head toward the floor.", False),
    ("lateral_raise", "Dumbbell lateral raise", "shoulders", "db", 1, ("shoulder",), "Light weight. Lift to shoulder height with a slight bend in the elbow.", False),
    ("face_pull", "Face pull (cable)", "shoulders", "gym", 1, (), "Pull toward your face with elbows high; great for posture.", False),
    ("rear_fly", "Rear-delt fly (dumbbells, bent over)", "shoulders", "db", 1, ("lower_back",), "Light weights; open your arms like wings and squeeze the upper back.", False),
    ("wall_slide", "Wall slide", "shoulders", "bw", 1, (), "Back and arms against the wall, slide the arms up and down slowly.", False),
    # biceps
    ("db_curl", "Dumbbell curl", "biceps", "db", 1, (), "Elbows fixed at your sides. No swinging.", False),
    ("hammer_curl", "Hammer curl", "biceps", "db", 1, (), "Palms facing each other; good for the forearms too.", False),
    ("cable_curl", "Cable curl", "biceps", "gym", 1, (), "Keep the tension on the muscle all the way down.", False),
    ("bb_curl", "Barbell curl", "biceps", "gym", 1, ("wrist",), "Use an EZ bar if straight bars hurt your wrists.", False),
    ("bag_curl", "Backpack curl (a heavy bag)", "biceps", "bw", 1, (), "Load a bag with books and curl it; slow on the way down.", False),
    # triceps
    ("pushdown", "Triceps pushdown (cable)", "triceps", "gym", 1, (), "Elbows pinned to your sides; fully straighten the arms.", False),
    ("overhead_ext", "Overhead dumbbell triceps extension", "triceps", "db", 1, ("shoulder",), "Keep the elbows pointing forward, lower behind your head.", False),
    ("diamond_pushup", "Diamond push-up", "triceps", "bw", 2, ("wrist",), "Hands close under your chest; do them on your knees if needed.", False),
    ("bench_dip", "Bench dips", "triceps", "bw", 1, ("shoulder", "wrist"), "Do not sink too low. Stop if the front of the shoulder hurts.", False),
    ("db_kickback", "Dumbbell triceps kickback", "triceps", "db", 1, (), "Upper arm fixed, straighten the elbow, squeeze.", False),
    # quads
    ("bw_squat", "Bodyweight squat", "quads", "bw", 1, (), "Feet shoulder-width, sit back and down, knees over the toes, chest up.", False),
    ("goblet_squat", "Goblet squat (one dumbbell)", "quads", "db", 1, ("knee",), "Hold the weight at your chest and sit between your heels.", False),
    ("leg_press", "Leg press", "quads", "gym", 1, (), "Feet shoulder-width; stop before your hips curl off the seat. Use a pain-free range.", False),
    ("bb_squat", "Barbell back squat", "quads", "gym", 2, ("knee", "lower_back"), "Brace your core, go as deep as you can keep a flat back.", False),
    ("leg_ext", "Leg extension", "quads", "gym", 1, ("knee",), "Slow and controlled; no swinging at the top.", False),
    ("split_squat", "Split squat / reverse lunge", "quads", "bw", 2, ("knee",), "Long step, back knee toward the floor, front heel down.", False),
    ("wall_sit", "Wall sit", "quads", "bw", 1, (), "Thighs parallel to the floor, back flat on the wall. Easy on the knee joint.", True),
    ("step_up", "Dumbbell step-up", "quads", "db", 2, ("knee",), "Drive through the heel of the leg on the step.", False),
    # hamstrings and glutes
    ("glute_bridge", "Glute bridge", "hams", "bw", 1, (), "Feet flat, push through the heels, squeeze the glutes at the top.", False),
    ("single_bridge", "Single-leg glute bridge", "hams", "bw", 2, (), "Keep your hips level; one leg at a time.", False),
    ("db_rdl", "Dumbbell Romanian deadlift", "hams", "db", 1, ("lower_back",), "Push your hips back with soft knees; feel the stretch behind your thighs.", False),
    ("leg_curl", "Lying or seated leg curl", "hams", "gym", 1, (), "Do not lift your hips; squeeze at the top.", False),
    ("hip_thrust", "Hip thrust (bench, barbell or dumbbell)", "hams", "gym", 2, (), "Chin tucked, ribs down, lock out with the glutes.", False),
    ("deadlift", "Barbell deadlift", "hams", "gym", 3, ("lower_back",), "Bar over mid-foot, flat back, push the floor away. Learn it with a coach first.", False),
    ("good_morning", "Bodyweight good morning", "hams", "bw", 1, ("lower_back",), "Hands behind head, hinge at the hips with a flat back.", False),
    # calves
    ("calf_raise", "Standing calf raise", "calves", "bw", 1, (), "Pause at the top, lower slowly. Hold a wall for balance.", False),
    ("db_calf", "Dumbbell calf raise (on a step)", "calves", "db", 1, (), "Full stretch at the bottom, high on the toes at the top.", False),
    ("machine_calf", "Calf raise machine", "calves", "gym", 1, (), "Slow reps with a pause at the top.", False),
    # core
    ("plank", "Plank", "core", "bw", 1, (), "Forearms down, body in one line, belly tight. Do not let the hips sag.", True),
    ("dead_bug", "Dead bug", "core", "bw", 1, (), "Lower back pressed into the floor while opposite arm and leg lower.", False),
    ("bicycle", "Bicycle crunch", "core", "bw", 1, (), "Slow turns, elbow toward the opposite knee.", False),
    ("side_plank", "Side plank", "core", "bw", 1, (), "Stack your feet, lift the hips, hold each side.", True),
    ("bird_dog", "Bird dog", "core", "bw", 1, (), "Reach the opposite arm and leg out, keep the hips square.", False),
    ("knee_raise", "Hanging knee raise", "core", "gym", 2, ("shoulder",), "No swinging; lift the knees with your abs.", False),
    ("cable_crunch", "Cable crunch", "core", "gym", 2, (), "Curl your ribs toward your hips, do not pull with the arms.", False),
    ("leg_raise", "Lying leg raise", "core", "bw", 2, ("lower_back",), "Keep your lower back on the floor; bend the knees if it lifts.", False),
]

EXERCISES = {e[0]: dict(id=e[0], name=e[1], muscle=e[2], eq=e[3], level=e[4], avoid=tuple(e[5]), tip=e[6], timed=e[7]) for e in _EX}
ORDER = {}                                                  # muscle -> exercise ids in the order they are preferred
for _e in _EX:
    ORDER.setdefault(_e[2], []).append(_e[0])
# the best choices first (compound before isolation), where the table order above is not already so
ORDER["quads"] = ["bb_squat", "leg_press", "goblet_squat", "split_squat", "step_up", "bw_squat", "leg_ext", "wall_sit"]
ORDER["hams"] = ["db_rdl", "deadlift", "hip_thrust", "leg_curl", "glute_bridge", "single_bridge", "good_morning"]
ORDER["chest"] = ["bb_bench", "db_bench", "machine_chest_press", "db_incline", "pushup", "incline_pushup", "pec_deck", "dips"]
ORDER["back"] = ["pullup", "lat_pulldown", "assisted_pullup", "bb_row", "seated_row", "chest_row", "db_row", "inverted_row", "superman"]
ORDER["shoulders"] = ["db_press", "machine_press", "pike_pushup", "lateral_raise", "face_pull", "rear_fly", "wall_slide"]
ORDER["rear_delt"] = ["face_pull", "rear_fly", "wall_slide"]
ORDER["side_delt"] = ["lateral_raise", "face_pull", "wall_slide"]
EQUIPMENT_HAS = {"home": {"bw"}, "dumbbells": {"bw", "db"}, "gym": {"bw", "db", "gym"}}

WARMUP = "5–8 minutes: easy walk or jumping jacks, arm circles, hip circles, then one very light set of your first exercise."
COOLDOWN = "5 minutes: slow walk, then stretch the muscles you trained, 30 seconds each, breathing slowly."

FINISHERS = {   # cardio finisher for fat loss, by equipment and whether the knees are fine
    "gym": ("10–15 min incline treadmill walk (10–12% incline, 5–5.5 km/h)", "10–15 min easy cycling"),
    "dumbbells": ("10–15 min brisk walk or light jog outside", "10–15 min brisk walk"),
    "home": ("10 min jump rope or skipping in place (30 s on, 30 s rest)", "10–15 min brisk walk"),
}

# ---------------------------------------------------------------------------------- foods
DIET_RANK = {"vegan": 0, "veg": 1, "egg": 2, "nonveg": 3}   # a food is allowed when the student's diet rank is at least the food's
_ALL = ("breakfast", "lunch", "dinner", "snack", "pre", "post")


def _f(fid, name, per100, diet, role, meals, cost=1, unit=None, unit_name="", lo=0, hi=0, allergens=()):
    return dict(id=fid, name=name, per=per100, diet=diet, role=role, meals=tuple(meals), cost=cost, unit=unit, unit_name=unit_name, lo=lo, hi=hi, allergens=tuple(allergens))


# role: protein | carb | side | booster. lo/hi: smallest and largest amount in grams (or pieces x unit) the plan will use.
FOODS = [
    # protein foods
    _f("egg", "Boiled or scrambled eggs", (143, 12.6, 0.7, 9.5), "egg", "protein", ("breakfast", "lunch", "dinner", "snack", "post"), 1, 50, "egg", 100, 200, ("eggs",)),
    _f("egg_white", "Egg whites", (52, 11, 0.7, 0.2), "egg", "protein", ("breakfast", "snack", "post"), 1, 33, "egg white", 99, 231, ("eggs",)),
    _f("paneer", "Paneer (bhurji or tikka)", (265, 18, 1.2, 20), "veg", "protein", ("breakfast", "lunch", "dinner", "snack"), 2, None, "", 50, 150, ("dairy",)),
    _f("tofu", "Tofu (scramble or stir-fry)", (76, 8, 1.9, 4.8), "vegan", "protein", ("breakfast", "lunch", "dinner", "snack"), 2, None, "", 100, 250, ("soy",)),
    _f("soya", "Soya chunks (dry weight)", (345, 52, 33, 0.5), "vegan", "protein", ("lunch", "dinner", "snack"), 1, None, "", 25, 80, ("soy",)),
    _f("chicken", "Grilled or curry chicken breast", (165, 31, 0, 3.6), "nonveg", "protein", ("lunch", "dinner"), 2, None, "", 100, 220),
    _f("fish", "Fish (rohu or similar), cooked", (140, 22, 0, 5), "nonveg", "protein", ("lunch", "dinner"), 3, None, "", 100, 200, ("seafood",)),
    _f("dal", "Dal (arhar, moong or masoor), cooked", (105, 7, 18, 0.5), "vegan", "protein", ("lunch", "dinner"), 1, None, "", 150, 300),
    _f("rajma", "Rajma or chole, cooked", (127, 8.7, 23, 0.5), "vegan", "protein", ("lunch", "dinner"), 1, None, "", 120, 250),
    _f("chana", "Boiled chana or sprouts salad", (130, 8, 21, 2), "vegan", "protein", ("breakfast", "snack", "lunch", "pre", "post"), 1, None, "", 100, 200),
    _f("besan_chilla", "Besan or moong dal chilla", (180, 10, 20, 6), "vegan", "protein", ("breakfast",), 1, 60, "chilla", 120, 240),
    _f("curd", "Curd (dahi)", (60, 3.5, 4.7, 3.3), "veg", "protein", ("breakfast", "lunch", "dinner", "snack", "post"), 1, None, "", 150, 300, ("dairy",)),
    _f("milk", "Toned milk", (58, 3.1, 4.7, 3), "veg", "protein", ("breakfast", "snack", "post"), 1, None, "", 200, 400, ("dairy",)),
    _f("soy_milk", "Soy milk", (54, 3.3, 6, 1.8), "vegan", "protein", ("breakfast", "snack", "post"), 2, None, "", 200, 400, ("soy",)),
    _f("whey", "Whey protein shake (1 scoop, 30 g)", (400, 80, 8, 6), "veg", "protein", ("snack", "pre", "post"), 3, 30, "scoop", 30, 30, ("dairy",)),
    _f("chaas", "Buttermilk (chaas)", (40, 3, 5, 1), "veg", "booster", ("lunch", "dinner", "snack"), 1, None, "", 200, 300, ("dairy",)),
    _f("roasted_chana", "Roasted chana", (364, 20, 60, 6), "vegan", "protein", ("snack", "pre"), 1, None, "", 30, 60),
    _f("peanuts", "Roasted peanuts", (585, 26, 16, 50), "vegan", "protein", ("snack",), 1, None, "", 20, 40, ("nuts",)),
    # carbohydrate foods
    _f("roti", "Whole wheat roti", (297, 11, 52, 4), "vegan", "carb", ("lunch", "dinner"), 1, 40, "roti", 40, 200, ("gluten",)),
    _f("rice", "Cooked white rice", (130, 2.7, 28, 0.3), "vegan", "carb", ("lunch", "dinner"), 1, None, "", 100, 300),
    _f("brown_rice", "Cooked brown rice or millet", (123, 2.7, 26, 1), "vegan", "carb", ("lunch", "dinner"), 2, None, "", 100, 300),
    _f("sweet_potato", "Boiled sweet potato", (86, 1.6, 20, 0.1), "vegan", "carb", ("dinner", "snack", "pre"), 1, None, "", 100, 300),
    _f("oats", "Oats porridge (dry weight)", (389, 17, 66, 7), "vegan", "carb", ("breakfast",), 2, None, "", 30, 80, ("gluten",)),
    _f("poha", "Vegetable poha", (130, 2.5, 26, 2), "vegan", "carb", ("breakfast",), 1, None, "", 150, 350),
    _f("idli", "Idli (with sambar)", (135, 4, 28, 0.4), "vegan", "carb", ("breakfast",), 1, 40, "idli", 120, 320),
    _f("dalia", "Vegetable dalia", (90, 3, 18, 1), "vegan", "carb", ("breakfast",), 1, None, "", 200, 400, ("gluten",)),
    _f("bread", "Brown bread", (250, 9, 45, 3), "vegan", "carb", ("breakfast", "snack", "pre", "post"), 1, 30, "slice", 60, 150, ("gluten",)),
    _f("banana", "Banana", (89, 1.1, 23, 0.3), "vegan", "carb", ("breakfast", "snack", "pre", "post"), 1, 120, "banana", 120, 240),
    _f("dates", "Dates", (282, 2.5, 75, 0.4), "vegan", "carb", ("snack", "pre"), 2, 8, "date", 24, 64),
    _f("makhana", "Roasted makhana", (347, 10, 77, 0.5), "vegan", "carb", ("snack", "pre"), 2, None, "", 25, 50),
    # more everyday Indian foods, some packaged
    _f("khichdi", "Moong dal khichdi", (110, 4.5, 19, 2), "vegan", "carb", ("lunch", "dinner", "breakfast"), 1, None, "", 150, 400),
    _f("upma", "Vegetable upma", (150, 3.5, 25, 4), "vegan", "carb", ("breakfast",), 1, None, "", 150, 350, ("gluten",)),
    _f("paratha", "Plain or aloo paratha", (260, 6, 36, 10), "vegan", "carb", ("breakfast",), 1, 80, "paratha", 80, 240, ("gluten",)),
    _f("dosa", "Plain dosa", (168, 3.9, 29, 3.7), "vegan", "carb", ("breakfast",), 1, 80, "dosa", 80, 320),
    _f("millet_roti", "Bajra or jowar roti", (350, 11, 66, 4), "vegan", "carb", ("lunch", "dinner"), 1, 40, "roti", 40, 200),
    _f("corn", "Boiled sweet corn", (96, 3.4, 21, 1.5), "vegan", "carb", ("snack", "pre"), 1, None, "", 100, 200),
    _f("chikki", "Peanut chikki", (500, 14, 55, 25), "vegan", "carb", ("snack", "pre"), 1, 25, "piece", 25, 75, ("nuts",)),
    _f("dhokla", "Dhokla", (160, 6, 22, 5), "veg", "carb", ("breakfast", "snack"), 1, 40, "piece", 80, 240, ("dairy",)),
    _f("sattu", "Sattu drink (dry sattu in water)", (410, 20, 65, 6), "vegan", "protein", ("breakfast", "snack", "pre", "post"), 1, None, "", 25, 60),
    _f("hung_curd", "Hung curd (thick dahi)", (100, 10, 4, 4.5), "veg", "protein", ("breakfast", "snack", "post", "lunch", "dinner"), 2, None, "", 100, 250, ("dairy",)),
    _f("lassi", "Lassi (sweet or salted)", (70, 3, 9, 2.5), "veg", "protein", ("snack", "post"), 1, None, "", 200, 300, ("dairy",)),
    _f("keema", "Chicken keema", (190, 22, 2, 10), "nonveg", "protein", ("lunch", "dinner"), 2, None, "", 100, 200),
    _f("protein_bar", "Protein bar (1 bar, about 50 g)", (400, 30, 38, 12), "veg", "protein", ("snack", "pre", "post"), 3, 50, "bar", 50, 50, ("dairy", "nuts", "soy")),
    _f("plant_protein", "Plant protein shake (pea or soy, 1 scoop)", (380, 75, 8, 6), "vegan", "protein", ("snack", "pre", "post"), 3, 30, "scoop", 30, 30),
    _f("almonds", "Almonds (about 10 a serving)", (579, 21, 22, 50), "vegan", "protein", ("snack",), 2, 12, "serving", 12, 24, ("nuts",)),
    # sides: vegetables and fruit
    _f("salad", "Salad (cucumber, tomato, carrot)", (25, 1, 5, 0.2), "vegan", "side", ("lunch", "dinner"), 1, None, "", 150, 150),
    _f("sabzi", "Mixed vegetable sabzi", (60, 2, 8, 2.5), "vegan", "side", ("lunch", "dinner"), 1, None, "", 150, 150),
    _f("palak", "Palak or other green leafy sabzi", (45, 3, 5, 2), "vegan", "side", ("lunch", "dinner"), 1, None, "", 150, 150),
    _f("apple", "Apple", (52, 0.3, 14, 0.2), "vegan", "side", ("breakfast", "snack"), 1, 180, "apple", 180, 180),
    _f("papaya", "Papaya", (43, 0.5, 11, 0.3), "vegan", "side", ("breakfast", "snack"), 1, None, "", 150, 150),
    _f("peanut_butter", "Peanut butter on toast (1 tbsp)", (590, 25, 20, 50), "vegan", "side", ("breakfast",), 1, 16, "tbsp", 16, 16, ("nuts",)),
]
FOOD = {f["id"]: f for f in FOODS}
BOOSTERS = ("whey", "plant_protein", "hung_curd", "sattu", "curd", "soy_milk", "milk", "chaas", "tofu", "egg_white", "soya", "chana", "egg")      # added when a meal falls short of its protein
OIL = dict(id="oil", name="Cooking oil or ghee (1 tsp)", per=(900, 0, 0, 100), qty="1 tsp", grams=5)
