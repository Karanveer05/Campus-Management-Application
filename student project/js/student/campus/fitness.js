/* ====== STUDENT PANEL: Gym Planner (questionnaire, workouts, diet, gym and meal times in free time, progress) ====== */

const GP = { tab: 'today', day: null, weekStart: null, step: 0, form: null, profile: null };
const gpIso = d => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
const gpToday = () => gpIso(new Date());
const gpShift = (iso, n) => { const d = new Date(iso + 'T00:00:00'); d.setDate(d.getDate() + n); return gpIso(d); };
const gpMonday = iso => { const d = new Date(iso + 'T00:00:00'); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return gpIso(d); };
const gpNice = iso => new Date(iso + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'short' });
const gpRange = x => x.start ? `${to12h(x.start)} – ${to12h(x.end)}` : 'No time found';
const gpRest = s => s >= 90 ? `${s / 60} min` : `${s} sec`;
const GP_GOALS = [['lose_fat', '🔥', 'Lose fat', 'Eat a little less, train to keep your muscle'], ['build_muscle', '💪', 'Build muscle', 'Eat a little more, lift to grow'], ['strength', '🏋️', 'Get stronger', 'Heavier lifts, lower reps'],
  ['recomp', '⚖️', 'Tone up', 'Lose fat and build muscle slowly'], ['maintain', '🙂', 'Stay fit', 'Keep your weight and energy up']];
const GP_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const GP_MEAL_ICON = { breakfast: '🍳', lunch: '🍛', snack: '🍎', pre: '🍌', post: '🥤', dinner: '🍽️' };

ServerPages.gym = async function () {
  const el = document.getElementById('page-gym');
  GP.day = GP.day || gpToday();
  el.innerHTML = pageHead('Gym Planner', ['Dashboard', 'Personal', 'Gym Planner']) + '<div class="page-body"><div id="gp-body"></div></div>';
  const host = document.getElementById('gp-body'); loading(host);
  let r;
  try { r = await Api.get('/api/fitness/profile'); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;
  GP.profile = r.profile;
  if (r.profile && GP.tab !== 'settings') { GP.form = null; GP.step = 0; }
  if (!r.profile) { GP.form = GP.form || { ...r.defaults }; return gpWizard(host, r, false); }
  const tabs = [['today', 'Today'], ['week', 'Week'], ['workout', 'Workouts'], ['diet', 'Diet'], ['progress', 'Progress'], ['settings', 'My answers']];
  host.innerHTML = `<div class="ss-tabs" role="tablist">${tabs.map(([id, label]) => `<button class="ss-tab ${GP.tab === id ? 'active' : ''}" role="tab" data-gptab="${id}">${label}</button>`).join('')}</div><div id="gp-tab" class="mt"></div>`;
  host.querySelectorAll('[data-gptab]').forEach(b => b.onclick = () => { GP.tab = b.dataset.gptab; ServerPages.gym(); });
  const tab = document.getElementById('gp-tab'); loading(tab);
  try { await ({ today: gpTodayTab, week: gpWeekTab, workout: gpWorkoutTab, diet: gpDietTab, progress: gpProgressTab, settings: () => gpWizard(tab, r, true) })[GP.tab](tab, r); }
  catch (e) { if (tab.isConnected) tab.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
};

const gpReload = () => ServerPages.gym();
const gpPost = (path, body, ok) => Api.post(path, body).then(r => { if (ok) showToast(ok, 'success', 2200); return r; }).catch(e => { showToast(e.message, 'error', 5000); throw e; });

/* ---------------------------------------------------------------- the questions */
function gpWizard(host, r, editing) {
  const f = GP.form = GP.form || { ...r.profile };
  if (editing) GP.form = f;
  const steps = ['Your goal', 'Your body', 'Your training', 'Your food', 'Your day'];
  const chips = (name, opts, multi) => `<div class="gp-chips">${opts.map(([v, label]) => { const on = multi ? (f[name] || []).includes(v) : f[name] === v;
    return `<button type="button" class="ss-daychip ${on ? 'on' : ''}" data-chip="${name}" data-v="${esc(v)}" data-multi="${multi ? 1 : 0}">${esc(label)}</button>`; }).join('')}</div>`;
  const num = (name, label, min, max, step = 1, unit = '') => `<label class="gp-field"><span>${label}</span><span class="gp-unit"><input type="number" data-num="${name}" value="${f[name] ?? ''}" min="${min}" max="${max}" step="${step}" />${unit}</span></label>`;
  const body = [
    `<h3>What do you want from training?</h3><p class="muted small">The plan, calories and exercises are built around this.</p>
      <div class="gp-goals">${GP_GOALS.map(([v, ico, t, sub]) => `<button type="button" class="gp-goal ${f.goal === v ? 'on' : ''}" data-chip="goal" data-v="${v}" data-multi="0"><span>${ico}</span><b>${t}</b><small>${sub}</small></button>`).join('')}</div>`,
    `<h3>About your body</h3><p class="muted small">Used only to work out how much you should eat. Nobody else sees it.</p>
      <div class="gp-form">${chips('sex', [['male', 'Male'], ['female', 'Female']])}${num('age', 'Age', 14, 70, 1, 'years')}${num('height_cm', 'Height', 120, 230, 1, 'cm')}${num('weight_kg', 'Weight now', 30, 250, 0.1, 'kg')}${num('target_weight_kg', 'Goal weight (optional)', 30, 250, 0.1, 'kg')}</div>
      <label class="gp-field"><span>How active are you outside the gym?</span><select data-sel="activity">${[['sedentary', 'Mostly sitting (classes, studying)'], ['light', 'Light: I walk around campus'], ['moderate', 'Moderate: on my feet a lot / sports'], ['very', 'Very active']].map(([v, l]) => `<option value="${v}" ${f.activity === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>`,
    `<h3>How do you train?</h3>
      <label class="gp-field"><span>Experience</span></label>${chips('experience', [['beginner', 'Beginner (under 6 months)'], ['intermediate', 'Intermediate (6 months to 2 years)'], ['advanced', 'Advanced (2+ years)']])}
      <label class="gp-field"><span>Where do you train?</span></label>${chips('equipment', [['gym', 'Gym with machines'], ['dumbbells', 'Dumbbells at home / hostel'], ['home', 'No equipment']])}
      <label class="gp-field"><span>Days a week</span></label>${chips('days_per_week', [2, 3, 4, 5, 6].map(n => [n, n + ' days']))}
      <label class="gp-field"><span>Session length</span><select data-sel="session_minutes">${[30, 45, 60, 75, 90].map(n => `<option value="${n}" ${+f.session_minutes === n ? 'selected' : ''}>${n} minutes</option>`).join('')}</select></label>
      <label class="gp-field"><span>Best time of day</span></label>${chips('time_pref', [['morning', 'Morning'], ['afternoon', 'Afternoon'], ['evening', 'Evening'], ['any', 'Whenever I am free']])}
      <label class="gp-field"><span>Any pain or injury? (those exercises are left out)</span></label>${chips('injuries', [['knee', 'Knee'], ['lower_back', 'Lower back'], ['shoulder', 'Shoulder'], ['wrist', 'Wrist']], true)}`,
    `<h3>What do you eat?</h3>
      <label class="gp-field"><span>Diet</span></label>${chips('diet', [['veg', 'Vegetarian'], ['egg', 'Eggetarian'], ['nonveg', 'Non-vegetarian'], ['vegan', 'Vegan']])}
      <label class="gp-field"><span>Allergies or foods you avoid</span></label>${chips('allergies', [['dairy', 'Milk and curd'], ['nuts', 'Nuts and peanuts'], ['gluten', 'Wheat (gluten)'], ['soy', 'Soy'], ['eggs', 'Eggs'], ['seafood', 'Fish']], true)}
      <label class="gp-field"><span>Food budget</span></label>${chips('budget', [['low', 'Tight (dal, eggs, soya)'], ['medium', 'Normal'], ['high', 'No limit (whey, paneer, fish)']])}
      <label class="gp-field"><span>Foods you do not like (they are left out of your meals)</span></label>${chips('dislikes', (r.foods || []).map(x => [x.id, x.name.replace(/\s*\(.*\)/, '')]), true)}`,
    `<h3>Fit it into your day</h3><p class="muted small">Gym and meal times are placed in the free gaps of your Time Table, around classes, events and self study.</p>
      <div class="gp-form"><label class="gp-field"><span>I wake up at</span><input type="time" data-time="wake" value="${f.wake}" /></label><label class="gp-field"><span>I go to sleep at</span><input type="time" data-time="sleep" value="${f.sleep}" /></label></div>
      <label class="gp-field"><span>Pick exact gym days (optional: leave empty and the app chooses the best days)</span></label>
      <div class="gp-chips">${GP_DAYS.map((n, i) => `<button type="button" class="ss-daychip ${(f.fixed_days || []).includes(i) ? 'on' : ''}" data-fixed="${i}">${n}</button>`).join('')}</div>
      <label class="check-row" style="margin-top:12px"><input type="checkbox" data-check="reminders" ${f.reminders ? 'checked' : ''} /> Remind me 15 minutes before the gym and meals</label>
      <p class="muted small mt">This is general fitness guidance, not medical advice. If you have a health condition, ask a doctor before changing your diet or training.</p>`];
  const last = GP.step === steps.length - 1;
  host.innerHTML = `<div class="card ss-card gp-wizard">
      ${editing ? '' : `<div class="gp-welcome"><h2>Let’s build your plan</h2><p class="muted">Five quick questions. Then you get a workout plan, a diet with meal times, and reminders that fit around your classes.</p></div>`}
      <div class="gp-steps">${steps.map((s, i) => `<button type="button" class="gp-step ${i === GP.step ? 'on' : i < GP.step ? 'done' : ''}" data-step="${i}"><i>${i + 1}</i><span>${s}</span></button>`).join('')}</div>
      <div class="gp-stepbody">${body[GP.step]}</div>
      <div class="portal-error" id="gp-err" role="alert"></div>
      <div class="modal-actions">${GP.step ? '<button class="btn btn-secondary" id="gp-back">Back</button>' : ''}${last ? `<button class="btn btn-primary" id="gp-save">${editing ? 'Save and rebuild my plan' : 'Build my plan'}</button>` : '<button class="btn btn-primary" id="gp-next">Next</button>'}</div></div>`;
  const redraw = () => gpWizard(host, r, editing);
  host.querySelectorAll('[data-chip]').forEach(b => b.onclick = () => {
    const n = b.dataset.chip, raw = b.dataset.v, v = /^\d+$/.test(raw) && n === 'days_per_week' ? +raw : raw;
    if (b.dataset.multi === '1') { const a = new Set(f[n] || []); a.has(v) ? a.delete(v) : a.add(v); f[n] = [...a]; } else f[n] = v;
    if (n === 'days_per_week') f.fixed_days = [];
    redraw();
  });
  host.querySelectorAll('[data-fixed]').forEach(b => b.onclick = () => { const i = +b.dataset.fixed, a = new Set(f.fixed_days || []); a.has(i) ? a.delete(i) : a.add(i); f.fixed_days = [...a].sort(); if (f.fixed_days.length >= 2) f.days_per_week = f.fixed_days.length; redraw(); });
  host.querySelectorAll('[data-num]').forEach(i => i.onchange = () => { f[i.dataset.num] = i.value === '' ? null : +i.value; });
  host.querySelectorAll('[data-sel]').forEach(i => i.onchange = () => { f[i.dataset.sel] = /^\d+$/.test(i.value) ? +i.value : i.value; });
  host.querySelectorAll('[data-time]').forEach(i => i.onchange = () => { f[i.dataset.time] = i.value; });
  host.querySelectorAll('[data-check]').forEach(i => i.onchange = () => { f[i.dataset.check] = i.checked; });
  host.querySelectorAll('[data-step]').forEach(b => b.onclick = () => { GP.step = +b.dataset.step; redraw(); });
  const err = document.getElementById('gp-err');
  const valid = () => {
    if (GP.step === 1 && !(f.age >= 14 && f.height_cm >= 120 && f.weight_kg >= 30)) return 'Fill in your age, height and weight.';
    return '';
  };
  document.getElementById('gp-back')?.addEventListener('click', () => { GP.step--; redraw(); });
  document.getElementById('gp-next')?.addEventListener('click', () => { const m = valid(); if (m) { err.textContent = m; return; } GP.step++; redraw(); });
  document.getElementById('gp-save')?.addEventListener('click', ev => act(ev.target, async () => {
    const body = { ...f, target_weight_kg: f.target_weight_kg || null };
    const res = await Api.put('/api/fitness/profile', body);
    GP.form = null; GP.step = 0; GP.tab = 'today';
    showToast('Plan ready: ' + res.targets.kcal + ' kcal and ' + res.targets.protein_g + ' g protein a day.', 'success', 4000);
    gpReload();
  }, err));
}

/* ---------------------------------------------------------------- today */
function gpDayNav(day, id) {
  return `<div class="gp-nav"><button class="btn btn-secondary btn-sm" data-go="-1" aria-label="Previous day">‹</button><b>${esc(gpNice(day))}${day === gpToday() ? ' · Today' : ''}</b><button class="btn btn-secondary btn-sm" data-go="1" aria-label="Next day">›</button>${day !== gpToday() ? '<button class="btn btn-secondary btn-sm" data-go="0">Today</button>' : ''}</div>`;
}
function gpBindNav(host, reload) { host.querySelectorAll('[data-go]').forEach(b => b.onclick = () => { GP.day = b.dataset.go === '0' ? gpToday() : gpShift(GP.day, +b.dataset.go); reload(); }); }
const gpBar = (label, got, goal, unit) => { const p = Math.min(100, Math.round(100 * got / Math.max(goal, 1))); return `<div class="gp-bar"><div class="gp-bartop"><span>${label}</span><b>${Math.round(got)} / ${goal} ${unit}</b></div><div class="gp-track"><i class="${got > goal * 1.12 ? 'over' : ''}" style="width:${p}%"></i></div></div>`; };

async function gpTodayTab(host) {
  const d = await Api.get('/api/fitness/day/' + GP.day);
  if (!host.isConnected) return;
  const canTick = GP.day <= gpToday(), tg = d.targets;
  const tl = d.timeline.filter(x => x.kind === 'gym' || x.kind === 'meal' || x.kind === 'class' || x.kind === 'event' || x.kind === 'exam' || x.kind === 'study' || x.kind === 'meeting');
  const kindName = { gym: '🏋️ Gym', meal: '🍽️ Meal', class: '📚 Class', event: '🎉 Event', exam: '📝 Exam', study: '📖 Self study', meeting: '🎥 Meeting' };
  const unplaced = d.meals.filter(m => !m.start).concat(d.gym && !d.gym.start ? [{ label: 'Gym session', note: d.gym.note }] : []);
  host.innerHTML = `${gpDayNav(d.day)}
    <div class="portal-cards kpis">
      ${kpiCard({ icon: '🔥', tone: 'rose', title: 'Calories planned', value: d.total.kcal, sub: `target ${tg.kcal}${tg.adjust ? ` (${tg.adjust > 0 ? '+' : ''}${tg.adjust} from your weekly review)` : ''}` })}
      ${kpiCard({ icon: '🥚', tone: 'blue', title: 'Protein', value: Math.round(d.total.protein) + ' g', sub: `target ${tg.protein_g} g` })}
      ${kpiCard({ icon: '💧', tone: 'cyan', title: 'Water', value: `${d.water.glasses} / ${d.water.goal}`, sub: 'glasses of 250 ml' })}
      ${kpiCard({ icon: d.workout ? '🏋️' : '😴', tone: 'green', title: 'Training', value: d.workout ? esc(d.workout.name) : 'Rest day', sub: d.gym?.start ? gpRange(d.gym) : (d.workout ? '' : `Walk ${tg.steps.toLocaleString()} steps`), text: true })}
    </div>
    ${tg.notes.length ? tg.notes.map(n => `<div class="gp-note warn">⚠️ ${esc(n)}</div>`).join('') : ''}
    ${unplaced.length ? `<div class="gp-note">🕒 ${unplaced.map(u => `<b>${esc(u.label)}</b>: ${esc(u.note)}`).join('<br>')}</div>` : ''}
    <div class="ss-grid"><div>
      <div class="card ss-card"><h3>Your day, hour by hour</h3><p class="muted small">Gym and meals are placed in your free time. They move by themselves when your Time Table changes.</p>
        ${tl.length ? tl.map(x => `<div class="gp-tl ${x.kind}"><span class="gp-time">${to12h(x.start)} – ${to12h(x.end)}</span><span>${kindName[x.kind] || x.kind}</span><b>${esc(x.title)}</b>${x.kind === 'gym' || x.kind === 'meal' ? gpTick(d, x, canTick) : ''}</div>`).join('') : '<p class="muted">Nothing is planned for this day.</p>'}</div>
      ${d.workout ? gpWorkoutCard(d, canTick) : `<div class="card ss-card"><h3>😴 Rest day</h3><p>Muscles grow while you rest. Walk ${tg.steps.toLocaleString()} steps, stretch for ten minutes, drink water and sleep well.</p></div>`}
    </div><div class="ss-side">
      <div class="card ss-card"><h3>Meals today</h3>${d.meals.map(m => gpMealRow(m, canTick)).join('')}
        <div class="gp-sum">${gpBar('Calories planned', d.total.kcal, tg.kcal, 'kcal')}${gpBar('Protein planned', d.total.protein, tg.protein_g, 'g')}${gpBar('Carbs', d.total.carbs, tg.carbs_g, 'g')}${gpBar('Fat', d.total.fat, tg.fat_g, 'g')}
          ${canTick ? `<h4>Eaten so far</h4>${gpBar('Calories eaten', d.eaten.kcal, tg.kcal, 'kcal')}${gpBar('Protein eaten', d.eaten.protein, tg.protein_g, 'g')}` : ''}</div>${d.diet_notes.map(n => `<p class="gp-note warn">${esc(n)}</p>`).join('')}</div>
      <div class="card ss-card"><h3>💧 Water</h3><div class="gp-glasses">${Array.from({ length: Math.max(d.water.goal, d.water.glasses) }, (_, i) => `<button type="button" class="gp-glass ${i < d.water.glasses ? 'on' : ''}" data-glass="${i + 1}" ${canTick ? '' : 'disabled'} aria-label="${i + 1} glasses">🥛</button>`).join('')}</div>
        <p class="muted small">Tap a glass when you drink. Goal ${(d.workout ? tg.water_gym_l : tg.water_l)} litres today.</p></div>
    </div></div>`;
  gpBindNav(host, gpReload);
  host.querySelectorAll('[data-tick]').forEach(c => c.onchange = () => gpPost(`/api/fitness/day/${d.day}/check`, { key: c.dataset.tick, done: c.checked }).then(gpReload).catch(() => { c.checked = !c.checked; }));
  host.querySelectorAll('[data-glass]').forEach(b => b.onclick = () => { const n = +b.dataset.glass; gpPost(`/api/fitness/day/${d.day}/water`, { glasses: n === d.water.glasses ? n - 1 : n }).then(gpReload); });
  gpBindWorkout(host, d);
  gpBindMeals(host, d);
}
const gpTickKey = x => x.kind === 'gym' ? 'gym' : 'meal:' + ({ Breakfast: 'breakfast', Lunch: 'lunch', 'Evening snack': 'snack', Dinner: 'dinner', 'Pre-workout snack': 'pre', 'Post-workout meal': 'post' }[x.title] || '');
function gpTick(d, x, can) {
  const key = gpTickKey(x), done = key === 'gym' ? d.gym?.done : d.meals.find(m => 'meal:' + m.key === key)?.done;
  return `<label class="gp-tick"><input type="checkbox" data-tick="${esc(key)}" ${done ? 'checked' : ''} ${can ? '' : 'disabled'} /> done</label>`;
}
function gpMealRow(m, can) {
  return `<details class="gp-meal"><summary><span class="gp-mi">${GP_MEAL_ICON[m.key] || '🍽️'}</span><span class="gp-mt"><b>${esc(m.label)}</b><small>${m.start ? to12h(m.start) : 'no time found'} · ${m.kcal} kcal · ${Math.round(m.protein)} g protein</small></span>
    ${can ? `<input type="checkbox" data-tick="meal:${m.key}" ${m.done ? 'checked' : ''} aria-label="${esc(m.label)} eaten" />` : ''}</summary>
    <ul class="gp-foods">${m.items.map(i => `<li><span>${esc(i.name)}</span><b>${esc(i.qty)}</b><small>${i.kcal} kcal</small></li>`).join('')}</ul>${m.note ? `<p class="muted small">${esc(m.note)}</p>` : ''}${gpMealActions(m, can)}</details>`;
}
/** Under a meal: what was really eaten (when it differs from the plan) and a button for another meal. */
function gpMealActions(m, can) {
  return `${m.actual ? `<p class="small gp-done">✔ You logged ${m.actual.kcal} kcal${m.actual.protein ? ' · ' + m.actual.protein + ' g protein' : ''}${m.actual.note ? ': ' + esc(m.actual.note) : ''} <button type="button" class="ex-link" data-mclr="${m.key}">Remove</button></p>` : ''}
    <div class="gp-mact"><button type="button" class="btn btn-secondary btn-sm" data-mshuf="${m.key}">🔀 Another meal</button>${can ? `<button type="button" class="btn btn-secondary btn-sm" data-mact="${m.key}">🍽️ I ate something else</button>` : ''}</div>`;
}
function gpBindMeals(host, d) {
  const fail = e => showToast(e.message, 'error', 4000);
  host.querySelectorAll('[data-mshuf]').forEach(b => b.onclick = ev => { ev.preventDefault(); Api.post(`/api/fitness/day/${d.day}/meal/${b.dataset.mshuf}/shuffle`).then(gpReload).catch(fail); });
  host.querySelectorAll('[data-mclr]').forEach(b => b.onclick = ev => { ev.preventDefault(); Api.del(`/api/fitness/day/${d.day}/meal/${b.dataset.mclr}/actual`).then(gpReload).catch(fail); });
  host.querySelectorAll('[data-mact]').forEach(b => b.onclick = ev => {
    ev.preventDefault();
    const m = d.meals.find(x => x.key === b.dataset.mact), a = m.actual || {};
    openModal(`<h3>${esc(m.label)}: what did you eat?</h3><p class="muted small">Planned: ${m.kcal} kcal and ${Math.round(m.protein)} g protein. Enter what you really had; the day’s totals use your numbers.</p>
      <div class="portal-grid"><div class="portal-field"><label for="ma-k">Calories (kcal)</label><input id="ma-k" type="number" min="0" max="4000" value="${a.kcal ?? m.kcal}" /></div><div class="portal-field"><label for="ma-p">Protein (g)</label><input id="ma-p" type="number" min="0" max="300" step="0.5" value="${a.protein ?? Math.round(m.protein)}" /></div></div>
      <div class="portal-field"><label for="ma-n">What was it? (optional)</label><input id="ma-n" maxlength="200" placeholder="Two samosas and chai" value="${esc(a.note || '')}" /></div>
      <div class="portal-error" id="ma-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ma-ok">Save</button></div>`);
    document.getElementById('ma-ok').onclick = ev2 => act(ev2.target, async () => {
      await Api.post(`/api/fitness/day/${d.day}/meal/${m.key}/actual`, { kcal: +document.getElementById('ma-k').value || 0, protein: +document.getElementById('ma-p').value || 0, note: document.getElementById('ma-n').value });
      closeModal(); gpReload();
    }, document.getElementById('ma-err'));
  });
}

function gpWorkoutCard(d, can) {
  const w = d.workout;
  return `<div class="card ss-card"><div class="ss-head"><h3>🏋️ ${esc(w.name)} <small class="muted">· ${esc(w.focus)} · about ${w.minutes} min</small></h3></div>
    ${w.notes.map(n => `<p class="gp-note">${esc(n)}</p>`).join('')}
    <p class="small"><b>Warm-up.</b> ${esc(w.warmup)}</p>
    ${w.exercises.map((e, i) => `<div class="gp-ex ${e.logged ? 'logged' : ''}"><div class="gp-exhead"><span class="gp-exn">${i + 1}</span><div class="gp-exname"><b>${esc(e.name)}</b>
        <small>${e.sets} sets × ${esc(e.reps)} · rest ${gpRest(e.rest_s)}${e.main ? ' · main lift' : ''}</small></div>
        ${can ? `<button class="btn btn-secondary btn-sm" data-log="${esc(e.id)}">${e.logged ? 'Edit log' : 'Log sets'}</button>` : ''}</div>
      <p class="small muted">${esc(e.tip)}</p>
      <details class="gp-how"><summary>How to do it</summary><ol>${e.steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol><a href="${esc(e.video)}" target="_blank" rel="noopener noreferrer">▶ Watch a demo on YouTube</a></details>
      ${e.next ? `<p class="small gp-next">📈 ${esc(e.next.text)}${e.last ? ` <span class="muted">(last time ${esc(gpNice(e.last.day).split(',')[0])}: ${e.last.sets.map(s => (s.kg ? s.kg + '×' : '') + s.reps).join(', ')})</span>` : ''}</p>` : ''}
      ${e.logged ? `<p class="small gp-done">✔ Logged: ${e.logged.map(s => (s.kg ? s.kg + ' kg × ' : '') + s.reps).join(' · ')}</p>` : ''}
      ${e.alternatives.length ? `<label class="small muted">Swap: <select data-swap="${esc(e.id)}"><option value="">Another exercise…</option>${e.alternatives.map(a => `<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('')}</select></label>` : ''}</div>`).join('')}
    ${w.finisher ? `<p class="small"><b>Finisher.</b> ${esc(w.finisher)}</p>` : ''}<p class="small"><b>Cool-down.</b> ${esc(w.cooldown)}</p></div>`;
}
function gpBindWorkout(host, d) {
  host.querySelectorAll('[data-swap]').forEach(s => s.onchange = () => { if (s.value) Api.put(`/api/fitness/day/${d.day}/swap`, { frm: s.dataset.swap, to: s.value }).then(gpReload).catch(e => showToast(e.message, 'error', 4000)); });
  host.querySelectorAll('[data-log]').forEach(b => b.onclick = () => {
    const e = d.workout.exercises.find(x => x.id === b.dataset.log), rows = e.logged || Array.from({ length: e.sets }, () => ({ kg: e.next?.kg || '', reps: '' }));
    openModal(`<h3>${esc(e.name)}</h3><p class="muted small">${e.sets} sets × ${esc(e.reps)}. ${e.next ? esc(e.next.text) : 'Write the weight you used and the reps you managed.'}</p>
      <div class="gp-sets">${rows.map((s, i) => `<div class="gp-set"><b>Set ${i + 1}</b>${e.bodyweight ? '' : `<input type="number" step="0.5" min="0" data-kg value="${s.kg ?? ''}" placeholder="kg" aria-label="Weight in kg" />`}<input type="number" min="0" data-reps value="${s.reps ?? ''}" placeholder="${e.timed ? 'seconds' : 'reps'}" aria-label="${e.timed ? 'Seconds' : 'Reps'}" /></div>`).join('')}</div>
      <div class="portal-error" id="gp-lerr" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="gp-lsave">Save</button></div>`);
    document.getElementById('gp-lsave').onclick = ev => act(ev.target, async () => {
      const sets = [...document.querySelectorAll('.gp-set')].map(r => ({ kg: +(r.querySelector('[data-kg]')?.value || 0), reps: +(r.querySelector('[data-reps]').value || 0) }));
      await Api.post('/api/fitness/lift', { day: d.day, exercise: e.id, sets }); closeModal(); showToast('Saved', 'success', 1800); gpReload();
    }, document.getElementById('gp-lerr'));
  });
}

/* ---------------------------------------------------------------- week */
async function gpWeekTab(host) {
  GP.weekStart = GP.weekStart || gpMonday(gpToday());
  const w = await Api.get('/api/fitness/week?start=' + GP.weekStart);
  if (!host.isConnected) return;
  host.innerHTML = `<div class="gp-nav"><button class="btn btn-secondary btn-sm" data-wk="-7" aria-label="Previous week">‹</button><b>${esc(gpNice(w.start))} – ${esc(gpNice(w.end))}</b><button class="btn btn-secondary btn-sm" data-wk="7" aria-label="Next week">›</button></div>
    <p class="muted small">Workout days were chosen from the days where your Time Table has a long enough gap. Click a day to see its workout and meals.</p>
    <div class="gp-week">${w.days.map(d => `<div class="gp-wday ${d.day === gpToday() ? 'today' : ''}" data-open="${d.day}" tabindex="0" role="button"><div class="gp-wh"><b>${d.weekday.slice(0, 3)}</b><span class="muted small">${esc(gpNice(d.day).split(', ')[1] || '')}</span></div>
      ${d.workout ? `<div class="gp-wk">🏋️ ${esc(d.workout.name)}</div>` : d.day < gpToday() && !d.slots.length ? '<div class="gp-wk rest">—</div>' : '<div class="gp-wk rest">😴 Rest</div>'}${d.gym_note ? `<p class="small muted">${esc(d.gym_note)}</p>` : ''}
      ${d.slots.map(s => `<div class="gp-ws ${s.key === 'gym' ? 'gym' : ''} ${s.done ? 'done' : ''}"><span>${s.start ? to12h(s.start) : '—'}</span> ${s.key === 'gym' ? 'Gym' : ({ breakfast: 'Breakfast', lunch: 'Lunch', snack: 'Snack', dinner: 'Dinner', pre: 'Pre-workout', post: 'Post-workout' }[s.key] || s.key)}</div>`).join('')}</div>`).join('')}</div>`;
  host.querySelectorAll('[data-wk]').forEach(b => b.onclick = () => { GP.weekStart = gpShift(GP.weekStart, +b.dataset.wk); gpReload(); });
  host.querySelectorAll('[data-open]').forEach(c => { const go = () => { GP.day = c.dataset.open; GP.tab = 'today'; gpReload(); }; c.onclick = go; c.onkeydown = e => e.key === 'Enter' && go(); });
}

/* ---------------------------------------------------------------- the workout plan */
async function gpWorkoutTab(host) {
  const o = await Api.get('/api/fitness/overview');
  if (!host.isConnected) return;
  const p = o.profile, tg = o.targets;
  host.innerHTML = `<div class="card ss-card"><h3>Your plan: ${esc(o.goal_label)}</h3>
      <p>${p.days_per_week} days a week · ${p.session_minutes} minutes · ${esc({ gym: 'gym', dumbbells: 'dumbbells', home: 'no equipment' }[p.equipment])} · ${esc(p.experience)}${p.injuries.length ? ' · avoiding ' + esc(p.injuries.join(', ').replace('_', ' ')) : ''}</p>
      <p class="muted small">Start each lift with a weight you could lift for 2–3 more reps than the plan asks. When you hit the top of the rep range on every set, the app tells you to add weight (progressive overload). Log your sets in Today.</p></div>
    <div class="gp-wgrid">${o.workouts.map(w => `<div class="card ss-card"><h3>${esc(w.name)}</h3><p class="muted small">${esc(w.focus)} · about ${w.minutes} min</p>
      <ol class="gp-exlist">${w.exercises.map(e => `<li><b>${esc(e.name)}</b><span>${e.sets} × ${esc(e.reps)}</span></li>`).join('')}</ol>
      ${w.finisher ? `<p class="small">➕ ${esc(w.finisher)}</p>` : ''}${w.notes.map(n => `<p class="small muted">${esc(n)}</p>`).join('')}</div>`).join('')}</div>
    <div class="card ss-card"><h3>Rules that make it work</h3><ul class="ss-booklist"><li>Warm up 5–8 minutes before every session and stretch for 5 minutes after.</li><li>Rest 48 hours before training the same muscle again. Sleep 7–9 hours.</li><li>Stop an exercise that causes sharp pain, and swap it in Today.</li><li>Walk about ${tg.steps.toLocaleString()} steps a day, and drink ${tg.water_l}–${tg.water_gym_l} litres of water.</li></ul></div>`;
}

/* ---------------------------------------------------------------- diet */
async function gpDietTab(host) {
  const d = await Api.get('/api/fitness/day/' + GP.day);
  if (!host.isConnected) return;
  const tg = d.targets, o = GP.profile;
  host.innerHTML = `${gpDayNav(d.day)}
    <div class="ss-grid"><div>
      ${d.meals.map(m => `<div class="card ss-card"><div class="ss-head"><h3>${GP_MEAL_ICON[m.key] || ''} ${esc(m.label)} <small class="muted">${m.start ? '· ' + gpRange(m) : '· no time found'}</small></h3><span class="muted small">${m.kcal} kcal · P ${Math.round(m.protein)} · C ${Math.round(m.carbs)} · F ${Math.round(m.fat)}</span></div>
        <ul class="gp-foods">${m.items.map(i => `<li><span>${esc(i.name)}</span><b>${esc(i.qty)}</b><small>${i.kcal} kcal</small></li>`).join('')}</ul>${m.note ? `<p class="muted small">${esc(m.note)}</p>` : ''}${gpMealActions(m, d.day <= gpToday())}</div>`).join('')}
      <div class="ss-more"><button class="btn btn-secondary" id="gp-shuffle">🔀 Shuffle the whole day</button></div>
    </div><div class="ss-side">
      <div class="card ss-card"><h3>Your daily targets</h3>${gpBar('Calories', d.total.kcal, tg.kcal, 'kcal')}${gpBar('Protein', d.total.protein, tg.protein_g, 'g')}${gpBar('Carbs', d.total.carbs, tg.carbs_g, 'g')}${gpBar('Fat', d.total.fat, tg.fat_g, 'g')}
        <p class="muted small">Maintenance is about ${tg.tdee} kcal. BMI ${tg.bmi} (${esc(tg.bmi_label)}).${tg.weeks_to_goal ? ` At the expected pace of ${Math.abs(tg.weekly_kg)} kg a week, your goal weight takes about ${tg.weeks_to_goal} weeks.` : ''}</p>${tg.notes.map(n => `<p class="gp-note warn">${esc(n)}</p>`).join('')}${d.diet_notes.map(n => `<p class="gp-note warn">${esc(n)}</p>`).join('')}
        ${d.day <= gpToday() ? `<h4>Eaten so far</h4>${gpBar('Calories eaten', d.eaten.kcal, tg.kcal, 'kcal')}${gpBar('Protein eaten', d.eaten.protein, tg.protein_g, 'g')}` : ''}</div>
      <div class="card ss-card"><h3>Eating well on a student budget</h3><ul class="ss-booklist"><li>Eat protein at every meal: dal, curd, eggs, paneer, soya, chana.</li><li>Eat within an hour after training.</li><li>Choose whole foods first; supplements are optional.</li><li>Portions are estimates: weigh once or twice to learn what 100 g looks like.</li></ul></div>
    </div></div>`;
  gpBindNav(host, gpReload);
  gpBindMeals(host, d);
  document.getElementById('gp-shuffle').onclick = ev => act(ev.target, async () => { await Api.post('/api/fitness/shuffle'); gpReload(); });
}

/* ---------------------------------------------------------------- progress */
function gpWeightChart(rows) {
  if (rows.length < 2) return '<p class="muted">Log your weight two or more times to see the trend.</p>';
  const W = 640, H = 220, L = 44, R = 14, T = 14, B = 28, vals = rows.map(r => r.kg), lo = Math.floor(Math.min(...vals) - 1), hi = Math.ceil(Math.max(...vals) + 1);
  const t0 = new Date(rows[0].day).getTime(), t1 = new Date(rows[rows.length - 1].day).getTime() || t0 + 1;
  const x = r => L + ((new Date(r.day).getTime() - t0) / Math.max(1, t1 - t0)) * (W - L - R), y = v => T + ((hi - v) / (hi - lo)) * (H - T - B);
  const grid = [lo, (lo + hi) / 2, hi].map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--border-light)" stroke-dasharray="3 4"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" class="ac-t">${v.toFixed(0)}</text>`).join('');
  const path = rows.map((r, i) => `${i ? 'L' : 'M'}${x(r)},${y(r.kg)}`).join(' ');
  return `<svg viewBox="0 0 ${W} ${H}" class="gp-chart" role="img" aria-label="Weight over time">${grid}<path d="${path}" fill="none" stroke="var(--primary)" stroke-width="2.4" stroke-linecap="round"/>
    ${rows.map(r => `<circle cx="${x(r)}" cy="${y(r.kg)}" r="3.6" fill="var(--bg-card)" stroke="var(--primary)" stroke-width="2"><title>${esc(gpNice(r.day))}: ${r.kg} kg</title></circle>`).join('')}
    <text x="${L}" y="${H - 8}" class="ac-t">${esc(gpNice(rows[0].day).split(',')[1] || '')}</text><text x="${W - R}" y="${H - 8}" text-anchor="end" class="ac-t">${esc(gpNice(rows[rows.length - 1].day).split(',')[1] || '')}</text></svg>`;
}
async function gpProgressTab(host) {
  const p = await Api.get('/api/fitness/progress');
  if (!host.isConnected) return;
  const ad = p.adherence, rv = p.review, change = p.start_kg != null ? Math.round((p.now_kg - p.start_kg) * 10) / 10 : null, maxw = Math.max(1, ...p.weeks.map(w => Math.max(w.done, w.planned)));
  host.innerHTML = `<div class="portal-cards kpis">
      ${kpiCard({ icon: '⚖️', tone: 'blue', title: 'Weight now', value: p.now_kg + ' kg', sub: change == null ? 'log your first weigh-in' : `${change > 0 ? '+' : ''}${change} kg since you started${p.target_kg ? ` · goal ${p.target_kg} kg` : ''}` })}
      ${kpiCard({ icon: '🔥', tone: 'rose', title: 'Workout streak', value: p.streak, sub: 'planned sessions in a row' })}
      ${kpiCard({ icon: '✅', tone: 'green', title: 'Sessions done', value: p.total_sessions, sub: ad.gym_planned ? `${ad.gym_done} of ${ad.gym_planned} this week` : '' })}
      ${kpiCard({ icon: '🍽️', tone: 'cyan', title: 'Plan followed', value: ad.ratio == null ? '—' : Math.round(ad.ratio * 100) + '%', sub: 'meals and workouts this week' })}</div>
    <div class="card ss-card"><h3>🔁 Weekly review</h3><p class="${rv.status === 'adjust' ? 'gp-note warn' : 'gp-note'}">${esc(rv.message)}</p>
      <p class="muted small">Every week the plan compares your real weight trend with your goal. If you are off track and followed the plan, it changes your calories by itself.</p>
      ${p.adjustments.length ? `<ul class="ss-booklist">${p.adjustments.map(a => `<li><b>${esc(gpNice(a.day))}</b>: ${a.change > 0 ? '+' : ''}${a.change} kcal. ${esc(a.message)}</li>`).join('')}</ul>` : ''}</div>
    <div class="ss-grid"><div class="card ss-card"><h3>Weight</h3>${gpWeightChart(p.weights)}
        <div class="ss-form"><label>Date<input type="date" id="gp-wday" value="${gpToday()}" max="${gpToday()}" /></label><label>Weight (kg)<input type="number" id="gp-wkg" step="0.1" min="25" max="300" placeholder="${p.now_kg}" /></label><label>Waist (cm, optional)<input type="number" id="gp-wwaist" step="0.5" min="40" max="200" /></label><button class="btn btn-primary" id="gp-wsave">Log weight</button></div>
        <p class="muted small">Weigh yourself at the same time, ideally every morning, and log it two or three times a week.</p></div>
      <div class="card ss-card"><h3>Gym sessions per week</h3><div class="ss-spark tilt">${p.weeks.map(w => `<div class="ss-bar-col" title="${w.done} of ${w.planned} sessions"><div class="gp-pbar" style="height:${Math.round(100 * w.planned / maxw)}%"><i style="height:${w.planned ? Math.min(100, Math.round(100 * w.done / w.planned)) : 0}%"></i></div><small>${esc(gpNice(w.start).split(', ')[1] || '')}</small></div>`).join('')}</div>
        <h4>Personal records</h4>${p.records.length ? `<ul class="ss-booklist">${p.records.map(r => `<li><b>${esc(r.name)}</b>: ${r.kg ? r.kg + ' kg × ' : ''}${r.reps} <span class="muted">(${esc(gpNice(r.day))})</span></li>`).join('')}</ul>` : '<p class="muted">Log your sets in Today and your best lifts show up here.</p>'}</div></div>`;
  document.getElementById('gp-wsave').onclick = ev => act(ev.target, async () => {
    const kg = +document.getElementById('gp-wkg').value, waist = +document.getElementById('gp-wwaist').value;
    if (!kg) { showToast('Enter your weight.', 'error'); return; }
    await Api.post('/api/fitness/weight', { day: document.getElementById('gp-wday').value, kg, waist_cm: waist || null }); showToast('Weight logged', 'success', 2000); gpReload();
  });
}
