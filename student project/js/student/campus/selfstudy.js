/* ====== STUDENT PANEL: Self Study (plan, free time slots, daily quiz, ask about a topic, books) ====== */

const SS = { tab: 'today', data: null, quizKey: null, askKey: null };
const ssToday = () => { const d = new Date(); return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; };
const ssNiceDay = iso => new Date(iso + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' });
const ssHours = h => (h === Math.floor(h) ? h : h.toFixed(1)) + ' h';
const ssRange = (a, b) => `${to12h(a)} – ${to12h(b)}`;

async function ssLoad() { SS.data = await Api.get('/api/selfstudy/exams'); return SS.data; }
function ssSubjectSelect(id, key) {
  const subs = SS.data.subjects;
  return subs.length ? `<select id="${id}" aria-label="Subject">${subs.map(s => `<option value="${esc(s.key)}" ${s.key === key ? 'selected' : ''}>${esc(s.title)}</option>`).join('')}</select>` : '';
}

ServerPages.selfstudy = async function () {
  const el = document.getElementById('page-selfstudy');
  el.innerHTML = pageHead('Self Study', ['Dashboard', 'Academic', 'Self Study']) + `<div class="page-body"><div class="ss-tabs" id="ss-tabs" role="tablist">
      ${[['today', 'Today'], ['plan', 'My plan'], ['week', 'Week timetable'], ['quiz', 'Daily quiz'], ['pyq', 'Previous papers'], ['ask', 'Ask about a topic'], ['books', 'Books']].map(([id, label]) => `<button class="ss-tab ${SS.tab === id ? 'active' : ''}" role="tab" data-tab="${id}">${label}</button>`).join('')}
    </div><div id="ss-body" class="mt"></div></div>`;
  el.querySelectorAll('.ss-tab').forEach(b => b.onclick = () => { SS.tab = b.dataset.tab; ServerPages.selfstudy(); });
  const host = document.getElementById('ss-body'); loading(host);
  try { await ssLoad(); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;                                   // a newer tab was opened while this one was loading
  if (!SS.data.subjects.length && SS.tab !== 'books') { host.innerHTML = empty('📚', 'No subjects with a syllabus yet', 'Self Study works on the subjects of your Time Table that have a syllabus. Open Syllabus to see what was found for your class. If you deleted a subject there, it is gone from here too: remove the deletion in Syllabus.'); return; }
  ({ today: ssTodayTab, plan: ssPlanTab, week: ssWeekTab, quiz: ssQuizTab, pyq: ssPyqTab, ask: ssAskTab, books: ssBooksTab })[SS.tab](host);
};

/* ---------------------------------------------------------------- Today */
async function ssTodayTab(host) {
  const day = ssToday();
  let d, plan;
  try { [d, plan] = await Promise.all([Api.get('/api/selfstudy/day/' + day), Api.get('/api/selfstudy/plan?frm=' + day + '&to=' + day)]); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;                                   // the person already moved to another tab
  const open = d.blocks.filter(b => b.status === 'planned'), done = d.blocks.filter(b => b.status === 'done');
  host.innerHTML = `
    <div class="ss-grid">
      <div class="card ss-card"><div class="ss-head"><h3>Today · ${esc(ssNiceDay(day))}</h3><span class="muted small">${d.blocks.length ? `${ssHours(d.blocks.reduce((a, b) => a + b.hours, 0))} planned · ${done.length} of ${d.blocks.length} done` : ''}</span></div>
        <p class="muted small">Your study window today: ${esc(ssRange(d.window[0], d.window[1]))}. ${d.free.length ? 'Free: ' + d.free.map(f => esc(ssRange(f.start, f.end))).join(', ') : 'Nothing is free in your window today.'}</p>
        ${d.blocks.length ? d.blocks.map(ssBlockRow).join('') : plan.has_plan ? '<p class="muted">Nothing is planned for today. Enjoy the rest, or take the quiz.</p>' : `<div class="ss-empty"><p>You have no plan yet.</p><button class="btn btn-primary btn-sm" id="ss-goplan">Make my plan</button></div>`}
        ${d.busy.length ? `<details class="ss-busy"><summary>What already takes your time today (${d.busy.length})</summary>${d.busy.map(b => `<div class="small"><b>${esc(ssRange(b.start, b.end))}</b> ${esc(b.why)}</div>`).join('')}</details>` : ''}
      </div>
      <div class="ss-side">
        <div class="card ss-card"><h3>Daily quiz</h3><p class="muted small">10 to 20 questions on what you have covered till today, as many quizzes as you like. Marked at the end with the answers and why.</p>${ssSubjectSelect('ss-qsub', SS.quizKey)}<button class="btn btn-primary btn-sm" id="ss-goquiz" style="margin-top:8px">Take today's quiz</button></div>
        <div class="card ss-card"><h3>Ask about a topic</h3><p class="muted small">Quotes from your books, with the page.</p><div class="ss-askrow"><input id="ss-q" placeholder="e.g. what is dynamic programming" /><button class="btn btn-secondary btn-sm" id="ss-goask">Ask</button></div></div>
      </div></div>`;
  host.querySelector('#ss-goplan')?.addEventListener('click', () => { SS.tab = 'plan'; ServerPages.selfstudy(); });
  host.querySelector('#ss-goquiz').onclick = () => { SS.quizKey = document.getElementById('ss-qsub').value; SS.tab = 'quiz'; ServerPages.selfstudy(); };
  const ask = () => { const q = document.getElementById('ss-q').value.trim(); if (q) { SS.pendingAsk = q; SS.tab = 'ask'; ServerPages.selfstudy(); } };
  host.querySelector('#ss-goask').onclick = ask; host.querySelector('#ss-q').onkeydown = e => { if (e.key === 'Enter') ask(); };
  ssWireBlocks(host, d, () => ssTodayTab(host));
}

function ssBlockRow(b) {
  return `<div class="ss-block ${b.status}" data-id="${b.id}">
    <div class="ss-bmain"><div class="ss-btitle">${b.revision ? '<span class="chip chip-warning">Revision</span> ' : ''}${esc(b.topic)}</div>
      <div class="muted small">${esc(b.subject)} · ${b.exam ? esc(b.exam) + ' on ' + esc(ssNiceDay(b.exam_date)) + ' · ' : ''}${ssHours(b.hours)}</div></div>
    <div class="ss-bact">${b.status === 'planned' ? (b.start ? `<button class="btn btn-secondary btn-sm" data-pick="${b.id}">🕘 ${esc(ssRange(b.start, b.end))}</button>` : `<button class="btn btn-primary btn-sm" data-pick="${b.id}">Pick a time</button>`) : ''}
      ${b.status === 'planned' ? `<button class="btn btn-secondary btn-sm" data-done="${b.id}">Done</button><button class="icon-btn" data-skip="${b.id}" title="Skip this one" aria-label="Skip">⏭</button>` : `<span class="chip ${b.status === 'done' ? 'chip-success' : ''}">${b.status === 'done' ? 'Done ✓' : 'Skipped'}</span><button class="icon-btn" data-undo="${b.id}" title="Put back" aria-label="Put back">↩</button>`}</div></div>`;
}

function ssWireBlocks(root, dayData, reload) {
  const put = (id, body) => Api.put('/api/selfstudy/blocks/' + id, body).then(reload).catch(e => showToast(e.message, 'error', 6000));
  root.querySelectorAll('[data-done]').forEach(b => b.onclick = () => put(b.dataset.done, { status: 'done' }));
  root.querySelectorAll('[data-skip]').forEach(b => b.onclick = () => put(b.dataset.skip, { status: 'skipped' }));
  root.querySelectorAll('[data-undo]').forEach(b => b.onclick = () => put(b.dataset.undo, { status: 'planned' }));
  root.querySelectorAll('[data-pick]').forEach(b => b.onclick = async () => {
    let info = dayData;
    if (!info || !info.blocks.some(x => x.id === +b.dataset.pick)) {                   // a block from another day: load that day
      const day = b.closest('[data-day]')?.dataset.day; if (!day) return;
      try { info = await Api.get('/api/selfstudy/day/' + day); } catch (e) { return showToast(e.message, 'error'); }
    }
    ssSlotModal(info.blocks.find(x => x.id === +b.dataset.pick), info, reload);
  });
}

/** Choose a clock time for a session from the free slots. A time that clashes with a class or anything else is refused with the reason. */
function ssSlotModal(b, info, reload) {
  const opts = b.options || [];
  openModal(`<h3>Pick a time</h3><p><b>${esc(b.topic)}</b><br><span class="muted small">${esc(b.subject)} · ${ssHours(b.hours)} · ${esc(ssNiceDay(b.day))}</span></p>
    ${opts.length ? `<p class="small muted">Free slots in your study window (${esc(ssRange(info.window[0], info.window[1]))}). Tap one:</p><div class="ss-opts">${opts.slice(0, 40).map(o => `<button class="btn ${o.start === b.start ? 'btn-primary' : 'btn-secondary'} btn-sm" data-start="${o.start}">${esc(ssRange(o.start, o.end))}</button>`).join('')}</div>`
      : `<div class="chat-notice warn">There is no free ${ssHours(b.hours)} stretch in your study window on this day. Choose another day, or set your own time below.</div>`}
    ${info.busy.length ? `<p class="small muted" style="margin-top:10px">Not available: ${info.busy.map(x => `${esc(ssRange(x.start, x.end))} ${esc(x.why)}`).join(' · ')}</p>` : ''}
    <div class="ss-own"><label class="small muted" for="ss-start">Or type your own start time</label><input id="ss-start" type="time" value="${b.start || ''}" /><button class="btn btn-secondary btn-sm" id="ss-use">Use this time</button></div>
    <div class="ss-own"><label class="small muted" for="ss-day">Move this session to another day</label><input id="ss-day" type="date" min="${ssToday()}" ${b.exam_date ? `max="${b.exam_date}"` : ''} value="${b.day}" /><button class="btn btn-secondary btn-sm" id="ss-move">Move</button></div>
    <div class="portal-error" id="ss-err" role="alert"></div>
    <div class="modal-actions">${b.start ? '<button class="btn btn-secondary" id="ss-clear">Clear the time</button>' : ''}<button class="btn btn-secondary" id="ss-close">Close</button></div>`);
  const send = body => Api.put('/api/selfstudy/blocks/' + b.id, body).then(() => { closeModal(); showToast('Saved.', 'success', 2500); reload(); }).catch(e => { document.getElementById('ss-err').textContent = e.message; });
  document.querySelectorAll('[data-start]').forEach(x => x.onclick = () => send({ start: x.dataset.start }));
  document.getElementById('ss-use').onclick = () => { const v = document.getElementById('ss-start').value; v ? send({ start: v }) : (document.getElementById('ss-err').textContent = 'Type a start time first.'); };
  document.getElementById('ss-move').onclick = () => { const v = document.getElementById('ss-day').value; v && v !== b.day ? send({ day: v }) : (document.getElementById('ss-err').textContent = 'Choose a different day.'); };
  document.getElementById('ss-clear')?.addEventListener('click', () => send({ clear: true }));
  document.getElementById('ss-close').onclick = closeModal;
}

/* ---------------------------------------------------------------- Plan */
const SS_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

/** One subject: tick the weekdays, the start time and how long. Saved as soon as it changes; the answer says which days clash and where they would move to. */
function ssRoutineRow(s) {
  const r = s.routine || { days: [], start: '17:00', hours: 1 };
  const lens = [0.5, 1, 1.5, 2, 2.5, 3, 4];
  if (!lens.includes(r.hours)) lens.push(r.hours);
  return `<tr data-rkey="${esc(s.key)}"><td><b>${esc(s.title)}</b><div class="small muted">${s.units.length} units${s.exams.mst1.date ? ' · exam dates set' : ''}</div></td>
    <td><div class="ss-days" role="group" aria-label="Days you study ${esc(s.title)}">${SS_DAYS.map((n, i) => `<button type="button" class="ss-daychip ${r.days.includes(i) ? 'on' : ''}" data-wd="${i}" aria-pressed="${r.days.includes(i)}">${n}</button>`).join('')}</div></td>
    <td><input type="time" class="rt-start" value="${r.start}" aria-label="Start time for ${esc(s.title)}" /></td>
    <td><select class="rt-hours" aria-label="How long for ${esc(s.title)}">${lens.sort((a, b) => a - b).map(h => `<option value="${h}" ${h === r.hours ? 'selected' : ''}>${h} h</option>`).join('')}</select></td>
    <td class="rt-check small">${r.days.length ? `<span class="muted">${ssHours(r.days.length * r.hours)} a week</span>` : '<span class="muted">Not studied on fixed days</span>'}</td></tr>`;
}

function ssRoutineChecks(checks, r) {
  if (!r) return '<span class="muted">Not studied on fixed days</span>';
  return `<span class="muted">${ssHours(r.days.length * r.hours)} a week</span> ` + checks.map(c => c.ok ? `<span class="chip chip-success">${esc(c.name.slice(0, 3))} ✓ free</span>`
    : c.moved_to ? `<span class="chip chip-warning" title="${esc(c.why)}">${esc(c.name.slice(0, 3))}: ${esc(c.why)}. Moves to ${esc(to12h(c.moved_to))}</span>`
      : `<span class="chip chip-danger">${esc(c.name.slice(0, 3))}: ${esc(c.why)}</span>`).join(' ');
}

async function ssPlanTab(host, from) {
  const start = from || ssToday();
  const end = new Date(start + 'T00:00:00'); end.setDate(end.getDate() + 13);
  const endIso = `${end.getFullYear()}-${pad2(end.getMonth() + 1)}-${pad2(end.getDate())}`;
  let plan; try { plan = await Api.get(`/api/selfstudy/plan?frm=${start}&to=${endIso}`); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;                                   // the person already moved to another tab
  const st = SS.data.settings, kinds = SS.data.kinds;
  host.innerHTML = `
    <div class="card ss-card"><h3>1. When do you want to study each subject?</h3>
      <p class="muted small">For every subject, tick the days of the week, choose the time and how long you want to study. The plan then puts the topics of the syllabus into those days, and if a time clashes with a class or anything else on your calendar it is moved to the nearest free time.</p>
      <div class="table-wrap"><table class="ss-table ss-routines"><thead><tr><th>Subject</th><th>Days</th><th>Starts at</th><th>How long</th><th>Does it fit?</th></tr></thead><tbody>${SS.data.subjects.map(ssRoutineRow).join('')}</tbody></table></div></div>
    <details class="card ss-card"><summary><b>2. Your free-time window</b> <span class="muted small">(used when a time has to move, and to suggest times)</span></summary>
      <div class="ss-form"><label>Class days: from<input id="st-ws" type="time" value="${st.window_start}" /></label><label>to<input id="st-we" type="time" value="${st.window_end}" /></label>
        <label>Weekends: from<input id="st-ss" type="time" value="${st.weekend_start}" /></label><label>to<input id="st-se" type="time" value="${st.weekend_end}" /></label>
        <label>Hours a day (only for subjects without fixed days)<input id="st-h" type="number" min="0.5" max="12" step="0.5" value="${st.hours_per_day}" /></label>
        <button class="btn btn-secondary btn-sm" id="st-save">Save</button></div>
      <p class="muted small">Study times are only offered inside these windows, and never over your classes, events, meetings, exams or timed to-dos.</p></details>
    <details class="card ss-card"><summary><b>3. Exam dates</b> <span class="muted small">(optional: the plan then finishes each exam's units before it and adds revision)</span></summary>
      <p class="muted small">MST 1 covers Part A, MST 2 covers Part B and the final covers everything. Change the units of any exam with “Units”. Without a date, the plan simply goes through the syllabus unit by unit.</p>
      <div class="table-wrap"><table class="ss-table"><thead><tr><th>Subject</th>${Object.values(kinds).map(k => `<th>${esc(k)}</th>`).join('')}</tr></thead><tbody>
      ${SS.data.subjects.map(s => `<tr><td><b>${esc(s.title)}</b></td>${Object.keys(kinds).map(k => { const ex = s.exams[k]; return `<td><input type="date" data-exam="${esc(s.key)}|${k}" value="${ex.date || ''}" min="${ssToday()}" aria-label="${esc(s.title)} ${esc(kinds[k])} date" />
        <button class="btn btn-secondary btn-sm" data-units="${esc(s.key)}|${k}" ${ex.date ? '' : 'disabled'}>Units (${ex.units.length})</button>${s.suggest[k] && s.suggest[k] !== ex.date ? `<div class="small"><a href="#" data-suggest="${esc(s.key)}|${k}|${s.suggest[k]}">Use ${esc(ssNiceDay(s.suggest[k]))} from Examinations</a></div>` : ''}</td>`; }).join('')}</tr>`).join('')}
      </tbody></table></div></details>
    <div class="card ss-card"><div class="ss-head"><h3>4. Your plan</h3><div class="ss-bar"><button class="btn btn-primary btn-sm" id="ss-build">${plan.has_plan ? 'Rebuild my plan' : 'Make my plan'}</button>${plan.has_plan ? '<button class="btn btn-secondary btn-sm" id="ss-week">See my week</button>' : ''}</div></div>
      <div id="ss-warn"></div>
      ${plan.has_plan ? `<p class="muted small">${ssHours(plan.upcoming_hours)} still to study · ${ssHours(plan.done_hours)} done. Rebuilding keeps what you finished but remakes the sessions still to come.</p>` : '<p class="muted">Choose days and a time for your subjects above, then press “Make my plan”.</p>'}
      <div id="ss-days">${plan.days.length ? plan.days.map(dy => `<div class="ss-day" data-day="${dy.day}"><div class="ss-dayhead"><b>${esc(ssNiceDay(dy.day))}</b><span class="muted small">${ssHours(dy.hours)}</span></div>${dy.blocks.map(ssBlockRow).join('')}</div>`).join('') : ''}</div>
      ${plan.has_plan ? `<div class="ss-more"><button class="btn btn-secondary btn-sm" id="ss-next">Show the next 14 days</button></div>` : ''}</div>`;
  const num = id => document.getElementById(id).value;
  // the weekly routine of each subject
  host.querySelectorAll('tr[data-rkey]').forEach(tr => {
    const key = tr.dataset.rkey, s = SS.data.subjects.find(x => x.key === key);
    const save = async () => {
      const days = [...tr.querySelectorAll('.ss-daychip.on')].map(b => +b.dataset.wd), cell = tr.querySelector('.rt-check');
      try {
        const r = await Api.put('/api/selfstudy/routines/' + encodeURIComponent(key), { days, start: tr.querySelector('.rt-start').value || '17:00', hours: +tr.querySelector('.rt-hours').value });
        s.routine = r.routine; cell.innerHTML = ssRoutineChecks(r.checks, r.routine);
      } catch (e) { cell.innerHTML = `<span class="ss-no">${esc(e.message)}</span>`; }
    };
    tr.querySelectorAll('.ss-daychip').forEach(b => b.onclick = () => { b.classList.toggle('on'); b.setAttribute('aria-pressed', b.classList.contains('on')); save(); });
    tr.querySelector('.rt-start').onchange = save; tr.querySelector('.rt-hours').onchange = save;
  });
  document.getElementById('st-save').onclick = ev => act(ev.target, async () => {
    SS.data.settings = await Api.put('/api/selfstudy/settings', { hours_per_day: +num('st-h'), window_start: num('st-ws'), window_end: num('st-we'), weekend_start: num('st-ss'), weekend_end: num('st-se') });
    showToast('Saved. Press “Rebuild my plan” to use it.', 'success', 4000);
  });
  const saveExam = (key, kind, dateVal, units) => Api.put('/api/selfstudy/exams/' + encodeURIComponent(key), { kind, date: dateVal || null, units }).then(() => ssLoad()).then(() => ssPlanTab(host, from)).catch(e => showToast(e.message, 'error', 6000));
  host.querySelectorAll('[data-exam]').forEach(i => i.onchange = () => { const [key, kind] = i.dataset.exam.split('|'); const s = SS.data.subjects.find(x => x.key === key); saveExam(key, kind, i.value, s.exams[kind].units); });
  host.querySelectorAll('[data-suggest]').forEach(a => a.onclick = ev => { ev.preventDefault(); const [key, kind, dt] = a.dataset.suggest.split('|'); const s = SS.data.subjects.find(x => x.key === key); saveExam(key, kind, dt, s.exams[kind].units); });
  host.querySelectorAll('[data-units]').forEach(b => b.onclick = () => {
    const [key, kind] = b.dataset.units.split('|'), s = SS.data.subjects.find(x => x.key === key), ex = s.exams[kind];
    openModal(`<h3>${esc(s.title)}: ${esc(kinds[kind])}</h3><p class="muted small">Tick the units this exam covers.</p><div class="ss-units">${s.units.map(u => `<label class="check-row"><input type="checkbox" value="${u.no}" ${ex.units.includes(u.no) ? 'checked' : ''} /> Unit ${u.no}: ${esc(u.title)} <span class="muted small">(Part ${u.part}${u.hours ? ', ' + u.hours + ' h' : ''})</span></label>`).join('')}</div>
      <div class="modal-actions"><button class="btn btn-secondary" id="un-no">Cancel</button><button class="btn btn-primary" id="un-ok">Save</button></div>`);
    document.getElementById('un-no').onclick = closeModal;
    document.getElementById('un-ok').onclick = () => { const picked = [...document.querySelectorAll('.ss-units input:checked')].map(i => +i.value); if (!picked.length) return showToast('Tick at least one unit.', 'error'); closeModal(); saveExam(key, kind, ex.date, picked); };
  });
  document.getElementById('ss-build').onclick = ev => act(ev.target, async () => {
    const r = await Api.post('/api/selfstudy/plan/build'); showToast(`Plan ready: ${r.blocks} study sessions.`, 'success', 4000);
    await ssPlanTab(host, from);
    const w = document.getElementById('ss-warn');
    if (w) w.innerHTML = (r.moved.length ? `<div class="chat-notice">${r.moved.length} session${r.moved.length === 1 ? ' was' : 's were'} moved to a free time because of a clash: ${esc(r.moved.slice(0, 3).join('; '))}${r.moved.length > 3 ? '…' : ''}</div>` : '') + r.warnings.map(x => `<div class="chat-notice warn">${esc(x)}</div>`).join('');
  });
  document.getElementById('ss-week')?.addEventListener('click', () => { SS.tab = 'week'; ServerPages.selfstudy(); });
  document.getElementById('ss-next')?.addEventListener('click', () => { const n = new Date(start + 'T00:00:00'); n.setDate(n.getDate() + 14); ssPlanTab(host, `${n.getFullYear()}-${pad2(n.getMonth() + 1)}-${pad2(n.getDate())}`); });
  ssWireBlocks(host, null, () => ssPlanTab(host, from));
}

/* ---------------------------------------------------------------- Week timetable: college classes and self study together */
const SS_CAT = { class: ['Class', '#2b6cb0'], study: ['Self study', '#2f855a'], event: ['Event', '#805ad5'], exam: ['Exam', '#c53030'], meeting: ['Meeting', '#dd6b20'], todo: ['To-do', '#718096'], break: ['Break', '#a0aec0'], gym: ['Gym', '#d53f8c'], meal: ['Meal', '#d69e2e'] };
const ssIso = d => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;

async function ssWeekTab(host, start) {
  SS.weekHide = SS.weekHide || new Set(['break']);
  let w; try { w = await Api.get('/api/selfstudy/week' + (start ? '?start=' + start : '')); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;                                   // the person already moved to another tab
  const today = ssToday(), shift = n => { const d = new Date(w.start + 'T00:00:00'); d.setDate(d.getDate() + n); return ssIso(d); };
  const nice = iso => new Date(iso + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
  const label = it => it.kind === 'study' ? it.sub : it.title;
  const sub = it => it.kind === 'study' ? it.title : it.kind === 'class' ? (it.sub ? it.sub[0].toUpperCase() + it.sub.slice(1) : 'Class') : SS_CAT[it.kind][0];
  const hours = w.days.reduce((a, d) => a + d.study_hours, 0);
  host.innerHTML = `<div class="card ss-card"><div class="ss-head"><h3>${esc(nice(w.start))} – ${esc(nice(w.end))}</h3>
      <div class="ss-bar"><button class="btn btn-secondary btn-sm" id="wk-prev">‹ Earlier</button><button class="btn btn-secondary btn-sm" id="wk-now">This week</button><button class="btn btn-secondary btn-sm" id="wk-next">Later ›</button></div></div>
      <p class="muted small">Your college timetable and your self study together, day by day. ${hours ? ssHours(hours) + ' of self study this week.' : 'No self study is planned this week yet. Make your plan in “My plan”.'}</p>
      <div class="ss-legend">${Object.entries(SS_CAT).filter(([k]) => w.totals[k] || k === 'study').map(([k, [name, c]]) => `<button type="button" class="ss-lg ${SS.weekHide.has(k) ? 'off' : ''}" data-cat="${k}" style="--c:${c}" aria-pressed="${!SS.weekHide.has(k)}">${esc(name)} <span>${w.totals[k] || 0}</span></button>`).join('')}</div></div>
    <div class="ss-week">${w.days.map(d => { const items = d.items.filter(i => !SS.weekHide.has(i.kind)); return `<div class="ss-wday ${d.day === today ? 'today' : ''}"><div class="ss-wdayhead"><b>${esc(d.weekday)}</b><span class="muted small">${esc(nice(d.day))}</span></div>
      ${d.study_hours ? `<div class="small ss-wsum">📚 ${ssHours(d.study_hours)} self study</div>` : ''}
      ${items.length ? items.map(it => `<div class="ss-wi" style="--c:${SS_CAT[it.kind][1]}"><div class="ss-wt">${esc(ssRange(it.start, it.end))}</div><div class="ss-wn">${esc(label(it))}</div><div class="small muted">${esc(sub(it))}</div></div>`).join('') : '<div class="small muted ss-wfree">Nothing here</div>'}
      ${d.untimed.map(u => `<div class="ss-wi untimed" style="--c:${SS_CAT.study[1]}"><div class="ss-wn">${esc(u.subject)}</div><div class="small muted">${esc(u.topic)} · needs a time</div></div>`).join('')}</div>`; }).join('')}</div>`;
  const go = s => ssWeekTab(host, s);
  dayPicker(host.querySelector('.ss-week'), [...host.querySelectorAll('.ss-week > .ss-wday')].map((col, k) => ({ col, name: w.days[k].weekday.slice(0, 3), sub: nice(w.days[k].day), today: w.days[k].day === today })), 'selfstudy-week');
  document.getElementById('wk-prev').onclick = () => go(shift(-7)); document.getElementById('wk-next').onclick = () => go(shift(7)); document.getElementById('wk-now').onclick = () => go();
  host.querySelectorAll('.ss-lg').forEach(b => b.onclick = () => { SS.weekHide.has(b.dataset.cat) ? SS.weekHide.delete(b.dataset.cat) : SS.weekHide.add(b.dataset.cat); go(w.start); });
}

/* ---------------------------------------------------------------- Daily quiz */
async function ssQuizTab(host) {
  SS.quizKey = SS.quizKey || SS.data.subjects[0].key;
  host.innerHTML = `<div class="ss-bar">${ssSubjectSelect('ss-qk', SS.quizKey)}<span class="muted small">Questions come from the part of the syllabus you have covered till today.</span></div><div id="ss-quiz" class="mt"></div><div id="ss-hist" class="mt"></div>`;
  document.getElementById('ss-qk').onchange = e => { SS.quizKey = e.target.value; ssQuizTab(host); };
  const box = document.getElementById('ss-quiz'); loading(box);
  let q; try { q = await Api.get('/api/selfstudy/quiz/today?key=' + encodeURIComponent(SS.quizKey)); } catch (e) { if (!host.isConnected) return; box.innerHTML = `<div class="chat-notice warn">${esc(e.message)}</div>`; ssHistory(SS.quizKey); return; }
  if (!host.isConnected) return;
  if (q.finished) ssQuizDone(box, q); else ssQuizForm(box, q);
  ssHistory(SS.quizKey);
}

/** What the questions are about: the units studied up to today, or the whole syllabus when there is no plan to tell what was studied. */
function ssCovered(c) {
  if (!c || !c.units) return '';
  return c.scope === 'plan'
    ? `<div class="ss-covered">📚 Covered till today: ${c.units.map(u => `Unit ${u.no}: ${esc(u.title)}`).join(' · ')}</div>`
    : `<div class="ss-covered">📚 You have no study plan yet, so this quiz is about the whole syllabus. Make your plan (My plan) and quizzes will follow what you have covered.</div>`;
}

function ssQuizForm(box, q) {
  const answers = new Array(q.questions.length).fill(null);
  box.innerHTML = `<div class="card ss-card"><div class="ss-head"><h3>Quiz ${q.attempt > 1 ? '#' + q.attempt + ' ' : ''}· ${esc(q.subject)}</h3><span class="muted small"><span id="ss-answered">0</span> of ${q.questions.length} answered</span></div>
    ${ssCovered(q.covered)}
    ${q.questions.map((x, i) => `<div class="ss-q" data-i="${i}"><div class="ss-qtext"><b>${i + 1}.</b> ${esc(x.q)}</div>
      ${x.type === 'mcq' ? `<div class="ss-choices">${x.options.map((o, j) => `<label class="ss-choice"><input type="radio" name="q${i}" value="${j}" /> <span>${esc(o)}</span></label>`).join('')}</div>`
        : x.type === 'tf' ? `<div class="ss-choices"><label class="ss-choice"><input type="radio" name="q${i}" value="true" /> <span>True</span></label><label class="ss-choice"><input type="radio" name="q${i}" value="false" /> <span>False</span></label></div>`
        : `<input class="ss-fill" name="q${i}" placeholder="Type the missing word" autocomplete="off" />`}</div>`).join('')}
    <div class="modal-actions"><button class="btn btn-primary" id="ss-submit">Finish and see my score</button></div><div class="portal-error" id="ss-qerr" role="alert"></div></div>`;
  const count = () => { document.getElementById('ss-answered').textContent = answers.filter(a => a !== null && a !== '').length; };
  box.querySelectorAll('.ss-q').forEach(div => {
    const i = +div.dataset.i, type = q.questions[i].type;
    div.querySelectorAll('input[type=radio]').forEach(r => r.onchange = () => { answers[i] = type === 'mcq' ? +r.value : r.value === 'true'; count(); });
    div.querySelector('.ss-fill')?.addEventListener('input', e => { answers[i] = e.target.value.trim(); count(); });
  });
  document.getElementById('ss-submit').onclick = async ev => {
    const left = answers.filter(a => a === null || a === '').length;
    if (left && !(await uiConfirm(`${left} question${left === 1 ? ' is' : 's are'} not answered and will count as wrong. Finish anyway?`, { ok: 'Finish', cancel: 'Keep answering', danger: false }))) return;
    act(ev.target, async () => { const r = await Api.post(`/api/selfstudy/quiz/${q.id}/submit`, { answers }); ssQuizDone(box, r); ssHistory(SS.quizKey); box.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, document.getElementById('ss-qerr'));
  };
}

/** The quiz is closed: the score, and a choice between looking at the answers and taking another quiz. */
function ssQuizDone(box, q) {
  const r = q.result, pct = r.total ? Math.round(100 * r.score / r.total) : 0;
  box.innerHTML = `<div class="card ss-card ss-done"><div class="ss-score ${pct >= 70 ? 'good' : pct >= 40 ? 'mid' : 'low'}"><div class="ss-big">${r.score} / ${r.total}</div><div>${pct}% · ${esc(q.subject)} · quiz ${q.attempt || 1} of ${esc(ssNiceDay(q.day))}</div></div>
    <p class="center muted">${pct >= 70 ? 'Well done.' : pct >= 40 ? 'Not bad. Check the answers to see what to revise.' : 'Check the answers and revise those topics, then try another quiz.'}</p>
    ${ssCovered(q.covered)}
    <div class="ss-doneact"><button class="btn btn-secondary" id="ss-check">Check the quiz</button><button class="btn btn-primary" id="ss-another">Attempt another quiz</button></div><div class="portal-error" id="ss-nerr" role="alert"></div></div>`;
  document.getElementById('ss-check').onclick = () => ssQuizResult(box, q);
  document.getElementById('ss-another').onclick = ev => ssAnother(box, ev.target, document.getElementById('ss-nerr'));
}

function ssAnother(box, btn, errBox) {
  return act(btn, async () => { const n = await Api.post('/api/selfstudy/quiz/new?key=' + encodeURIComponent(SS.quizKey)); ssQuizForm(box, n); box.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, errBox);
}

/** Every question with the right answer and the reason (shown only when the student asks to check the quiz). */
function ssQuizResult(box, q) {
  const r = q.result, pct = r.total ? Math.round(100 * r.score / r.total) : 0;
  box.innerHTML = `<div class="card ss-card"><div class="ss-head"><h3>Check the quiz · ${esc(q.subject)}</h3><div class="ss-bar"><button class="btn btn-secondary btn-sm" id="ss-close">Close</button><button class="btn btn-primary btn-sm" id="ss-another">Attempt another quiz</button></div></div>
    <div class="ss-score ${pct >= 70 ? 'good' : pct >= 40 ? 'mid' : 'low'}"><div class="ss-big">${r.score} / ${r.total}</div><div>${pct}% · quiz ${q.attempt || 1} of ${esc(ssNiceDay(q.day))}</div></div>
    ${ssCovered(q.covered)}
    <p class="muted small">Every answer below comes with the reason. Questions made from a book quote the book's own sentence and its page.</p>
    ${r.results.map((x, i) => `<div class="ss-res ${x.ok ? 'ok' : 'bad'}"><div class="ss-qtext"><b>${i + 1}.</b> ${esc(x.q)}</div>
      ${x.options ? `<div class="ss-ropts">${x.options.map(o => `<span class="${o === x.correct ? 'right' : o === x.given ? 'wrong' : ''}">${esc(o)}${o === x.correct ? ' ✓' : o === x.given ? ' ✗' : ''}</span>`).join('')}</div>` : ''}
      <div class="small">${x.ok ? '<span class="ss-ok">✓ Correct</span>' : `<span class="ss-no">✗ Your answer: ${esc(x.given == null || x.given === '' ? 'no answer' : x.given)}</span> · <b>Correct answer: ${esc(x.correct)}</b>`}</div>
      <div class="ss-explain">${esc(x.explain)}</div></div>`).join('')}
    <div class="modal-actions"><button class="btn btn-secondary" id="ss-close2">Close</button><button class="btn btn-primary" id="ss-another2">Attempt another quiz</button></div><div class="portal-error" id="ss-nerr" role="alert"></div></div>`;
  const close = () => { SS.quizKey === q.key || (SS.quizKey = q.key); ssQuizTab(document.getElementById('ss-body')); };
  document.getElementById('ss-close').onclick = close; document.getElementById('ss-close2').onclick = close;
  document.getElementById('ss-another').onclick = ev => ssAnother(box, ev.target, document.getElementById('ss-nerr'));
  document.getElementById('ss-another2').onclick = ev => ssAnother(box, ev.target, document.getElementById('ss-nerr'));
  box.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

async function ssHistory(key) {
  const host = document.getElementById('ss-hist'); if (!host) return;
  try {
    const h = await Api.get('/api/selfstudy/quiz/history?key=' + encodeURIComponent(key));
    if (!document.getElementById('ss-hist')) return;
    host.innerHTML = h.attempts.length ? `<div class="card ss-card"><div class="ss-head"><h3>Your scores</h3><span class="muted small">Average ${h.average}%</span></div>
      <div class="ss-spark">${h.attempts.slice(0, 14).reverse().map(a => `<div class="ss-bar-col" title="${esc(ssNiceDay(a.day))}: ${a.score}/${a.total}"><div class="ss-bar-fill" style="height:${Math.round(100 * a.score / a.total)}%"></div><small>${new Date(a.day + 'T00:00:00').getDate()}</small></div>`).join('')}</div>
      <table class="ss-table"><thead><tr><th>Day</th><th>Subject</th><th>Score</th><th></th></tr></thead><tbody>${h.attempts.slice(0, 10).map(a => `<tr><td>${esc(ssNiceDay(a.day))}${a.attempt > 1 ? ` <span class="muted small">(quiz ${a.attempt})</span>` : ''}</td><td>${esc(a.subject)}</td><td><b>${a.score} / ${a.total}</b></td><td><button class="btn btn-secondary btn-sm" data-review="${a.id}">Check</button></td></tr>`).join('')}</tbody></table></div>` : '';
    host.querySelectorAll('[data-review]').forEach(b => b.onclick = () => act(b, async () => { const q = await Api.get('/api/selfstudy/quiz/' + b.dataset.review); SS.quizKey = q.key; const box = document.getElementById('ss-quiz'); if (box) ssQuizResult(box, q); }));
  } catch (e) { host.innerHTML = ''; }
}

/* ---------------------------------------------------------------- Ask */
async function ssAskTab(host) {
  SS.askKey = SS.askKey || SS.data.subjects[0].key;
  host.innerHTML = `<div class="card ss-card"><h3>Ask about a topic</h3><p class="muted small">Type a topic or a question. You get the best passages from your books for the subject, with the book name and page. Nothing is made up: every line is quoted.</p>
    <div class="ss-askrow">${ssSubjectSelect('ss-ak', SS.askKey)}<input id="ss-aq" placeholder="e.g. what is a spanning tree" /><button class="btn btn-primary btn-sm" id="ss-ask">Search the books</button></div></div><div id="ss-ans" class="mt"></div>`;
  const run = async () => {
    const q = document.getElementById('ss-aq').value.trim(); if (!q) return;
    SS.askKey = document.getElementById('ss-ak').value;
    const out = document.getElementById('ss-ans'); loading(out);
    try {
      const r = await Api.get(`/api/selfstudy/ask?key=${encodeURIComponent(SS.askKey)}&q=${encodeURIComponent(q)}`);
      if (!r.books) { out.innerHTML = `<div class="card ss-card"><p>There is no book for <b>${esc(r.subject)}</b> yet.</p><p class="muted small">Ask your teacher to add one, or add your own PDF in the Books tab.</p></div>`; return; }
      out.innerHTML = (r.definition ? `<div class="card ss-card ss-def"><div class="small muted">Definition</div><p><b>${esc(r.definition.sentence)}</b></p><div class="small muted">📖 ${esc(r.definition.book)}, page ${r.definition.page}</div></div>` : '')
        + (r.passages.length ? r.passages.map(p => `<div class="card ss-card"><div class="small muted">📖 ${esc(p.book)} · page ${p.page}</div><p class="ss-passage">${p.sentences.map(s => s.key ? `<mark>${esc(s.t)}</mark>` : esc(s.t)).join(' ')}</p></div>`).join('')
          : `<div class="card ss-card"><p>Nothing in the books matches that. Try other words, or a shorter topic.</p></div>`);
    } catch (e) { out.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  };
  document.getElementById('ss-ask').onclick = run; document.getElementById('ss-aq').onkeydown = e => { if (e.key === 'Enter') run(); };
  if (SS.pendingAsk) { document.getElementById('ss-aq').value = SS.pendingAsk; SS.pendingAsk = null; run(); }
}

/* ---------------------------------------------------------------- Books */
async function ssBooksTab(host) {
  let books, cat; try { [books, cat] = await Promise.all([Api.get('/api/selfstudy/books'), Api.get('/api/selfstudy/catalogue')]); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;                                   // the person already moved to another tab
  const titles = SS.data.subjects.map(s => s.title);
  const mine = new Set(titles.map(t => t.toLowerCase()));
  host.innerHTML = `<div class="card ss-card"><h3>Add a book</h3><p class="muted small">Add a PDF of a book for one of your subjects. Only you can see and use it. (Books added by teachers are shared with everyone studying the subject.) Notes and assignments you upload in Notes &amp; Files are added here automatically.</p>
      <div class="ss-form">${titles.length ? `<label>Subject<select id="bk-sub">${titles.map(t => `<option>${esc(t)}</option>`).join('')}</select></label>` : `<label>Subject<select id="bk-sub">${cat.titles.map(t => `<option>${esc(t)}</option>`).join('')}</select></label>`}
        <label>Book name (optional)<input id="bk-title" placeholder="e.g. Introduction to Algorithms" /></label><label>PDF file<input id="bk-file" type="file" accept="application/pdf,.pdf" /></label><button class="btn btn-primary btn-sm" id="bk-add">Add</button></div>
      <div class="portal-error" id="bk-err" role="alert"></div></div>
    <div class="card ss-card"><h3>Books for your subjects</h3>${books.filter(b => mine.has(b.subject.toLowerCase()) || b.mine).length ? `<table class="ss-table"><thead><tr><th>Subject</th><th>Book</th><th>Pages</th><th>Status</th><th></th></tr></thead><tbody>
      ${books.filter(b => mine.has(b.subject.toLowerCase()) || b.mine).map(b => `<tr><td>${esc(b.subject)}</td><td><b>${esc(b.title)}</b> ${b.private ? '<span class="chip">Only you</span>' : '<span class="chip chip-info">Shared</span>'}${b.from_file ? ' <span class="chip" title="Remove it in Notes &amp; Files">From Notes &amp; Files</span>' : ''}</td><td>${b.pages || '–'}</td>
        <td>${b.status === 'ready' ? '<span class="chip chip-success">Ready</span>' : b.status === 'failed' ? `<span class="chip chip-danger" title="${esc(b.note)}">Could not read</span><div class="small muted">${esc(b.note)}</div>` : '<span class="chip chip-warning">Reading…</span>'}${b.status === 'ready' && b.note ? `<div class="small muted">${esc(b.note)}</div>` : ''}</td>
        <td>${b.mine && !b.from_file ? `<button class="icon-btn" data-delbook="${b.id}" aria-label="Remove this book">🗑</button>` : ''}</td></tr>`).join('')}</tbody></table>` : empty('📚', 'No books yet', 'Add a PDF above, or ask your teacher to add the books for your subjects. Quizzes and answers get better with a book.')}</div>`;
  ssSyllabusBooks(host);
  const poll = () => { if (books.some(b => b.status === 'processing')) setTimeout(() => SS.tab === 'books' && ssBooksTab(host), 2500); };
  poll();
  document.getElementById('bk-add').onclick = ev => act(ev.target, async () => {
    const f = document.getElementById('bk-file').files[0]; if (!f) throw new Error('Choose a PDF file first.');
    const fd = new FormData(); fd.append('subject', document.getElementById('bk-sub').value); fd.append('title', document.getElementById('bk-title').value); fd.append('file', f);
    await Api.post('/api/selfstudy/books', fd); showToast('Uploaded. Reading the book can take a minute.', 'success', 5000); ssBooksTab(host);
  }, document.getElementById('bk-err'));
  host.querySelectorAll('[data-delbook]').forEach(b => b.onclick = async () => { if (await uiConfirm('Remove this book?')) act(b, async () => { await Api.del('/api/selfstudy/books/' + b.dataset.delbook); ssBooksTab(host); }); });
}

const ssKindIcon = { pdf: '📄', video: '▶️', course: '🎓', page: '🔗' };
/** The books and online material the syllabus names for one subject, and which are already in the library. */
async function ssSyllabusBooks(host) {
  const box = document.createElement('div'); box.className = 'card ss-card'; host.appendChild(box);
  const draw = async key => {
    box.innerHTML = `<h3>Books named in your syllabus</h3><div class="ss-bar">${ssSubjectSelect('sb-key', key)}</div><div id="sb-list" class="mt"></div>`;
    document.getElementById('sb-key').onchange = e => { SS.booksKey = e.target.value; draw(SS.booksKey); };
    const list = document.getElementById('sb-list'); loading(list);
    try {
      const r = await Api.get('/api/selfstudy/syllabus-books?key=' + encodeURIComponent(key));
      const book = b => `<li>${esc(b.text)} ${b.in_library ? '<span class="chip chip-success">In the library</span>' : '<span class="chip">Not in the library yet</span>'}</li>`;
      list.innerHTML = `${r.textbooks.length ? `<h4>Textbooks</h4><ul class="ss-booklist">${r.textbooks.map(book).join('')}</ul>` : ''}
        ${r.reference.length ? `<h4>Reference books</h4><ul class="ss-booklist">${r.reference.map(book).join('')}</ul>` : ''}
        ${r.online.length ? `<h4>Online material</h4><ul class="ss-booklist">${r.online.map(o => `<li>${ssKindIcon[o.kind] || '🔗'} <a href="${esc(o.url)}" target="_blank" rel="noopener noreferrer">${esc(o.host)}${esc(o.url.replace(/^https?:\/\/[^/]+/, '').slice(0, 60))}</a> ${o.in_library ? '<span class="chip chip-success">Free book added to the library</span>' : ''}</li>`).join('')}</ul>` : ''}
        ${!r.textbooks.length && !r.reference.length && !r.online.length ? '<p class="muted">The syllabus does not name any books for this subject.</p>' : '<p class="muted small">Textbooks are commercial books, so the app lists them but does not download them: ask your teacher to add a licensed copy, or add your own PDF above. Free books the syllabus links to are added automatically.</p>'}`;
    } catch (e) { list.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  };
  draw(SS.booksKey || SS.data.subjects[0]?.key);
}

/** Search the Internet Archive for openly licensed books of a subject and add one to the library (shared when a teacher adds it, private when a student does). */
function ssFindBooks(host, titles, reload, teacher) {
  const box = document.createElement('div'); box.className = 'card ss-card'; box.id = 'ss-find';
  if (host.firstElementChild) host.firstElementChild.after(box); else host.appendChild(box);
  box.innerHTML = `<h3>Find free books online</h3>
    <p class="muted small">Searches books that are openly licensed (Creative Commons or public domain) and adds the one you choose to ${teacher ? 'the library for the whole class' : 'your own books'}. The licence shown is what the uploader wrote on the book's page, and a “public domain” mark is only their word, so open the book page and check it before you add it. Textbooks sold by publishers are not free to copy.</p>
    <div class="ss-form"><label>Subject<select id="fb-sub">${titles.map(t => `<option>${esc(t)}</option>`).join('')}</select></label>
      <label>Search for<input id="fb-q" placeholder="e.g. operating systems" value="${esc(titles[0] || '')}" /></label><button class="btn btn-primary btn-sm" id="fb-go">Search free books</button></div>
    <div id="fb-res"></div>`;
  const sel = box.querySelector('#fb-sub'), q = box.querySelector('#fb-q'), out = box.querySelector('#fb-res');
  sel.onchange = () => { q.value = sel.value; };
  const run = async () => {
    const term = q.value.trim(); if (term.length < 3) { out.innerHTML = '<p class="portal-error">Type at least 3 letters.</p>'; return; }
    loading(out);
    try {
      const r = await Api.get('/api/selfstudy/books/search?q=' + encodeURIComponent(term));
      out.innerHTML = r.results.length ? r.results.map(b => `<div class="ss-fb"><div><b>${esc(b.title)}</b> <span class="chip ${b.licence === 'Public domain' ? 'chip-warning' : 'chip-info'}" title="As written by the uploader">${esc(b.licence === 'Public domain' ? 'Uploader says public domain' : b.licence)}</span>
          <div class="small muted">${esc([b.creator, b.year, b.downloads ? b.downloads.toLocaleString() + ' downloads' : ''].filter(Boolean).join(' · '))} · <a href="${esc(b.url)}" target="_blank" rel="noopener noreferrer">Open the book page</a></div></div>
        ${b.in_library ? '<span class="chip chip-success">In the library</span>' : `<button class="btn btn-secondary btn-sm" data-add="${esc(b.identifier)}" data-title="${esc(b.title)}" data-lic="${esc(b.licence)}">Add to library</button>`}</div>`).join('')
        : `<p class="muted">No free book found for “${esc(term)}”. Try a shorter or more general word.</p>`;
      out.querySelectorAll('[data-add]').forEach(btn => btn.onclick = async () => {
        if (!(await uiConfirm(`Add “${btn.dataset.title}” (${btn.dataset.lic}) for ${sel.value}?\n\nOnly add it if you have checked on its page that it is free to share.`, { ok: 'Add it' }))) return;
        act(btn, async () => { await Api.post('/api/selfstudy/books/add-free', { identifier: btn.dataset.add, subject: sel.value, title: btn.dataset.title }); showToast('Added. Downloading and reading the book can take a few minutes.', 'success', 6000); reload(); });
      });
    } catch (e) { out.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  };
  box.querySelector('#fb-go').onclick = run; q.onkeydown = e => { if (e.key === 'Enter') run(); };
}

/* ---------------------------------------------------------------- Previous year papers */
const SS_EXAMS = { mst1: 'MST 1', mst2: 'MST 2', final: 'Final exam', other: 'Other' };
const SS_TAG = { high: ['High weightage', 'chip-danger'], medium: ['Medium', 'chip-warning'], low: ['Low', 'chip-info'], never: ['Never asked', ''], outside: ['Not in these exams', ''] };

/** The upload form (students and teachers) and the list of papers with their status. */
function ssPyqUpload(box, titles, subjectKey, reload, teacher) {
  box.innerHTML = `<h3>Upload a previous year paper</h3>
    <p class="muted small">Upload the question paper as a PDF, a Word file, a text file or a clear photo. Each question should be numbered (Q1, 2., (a)...). The more years you add, the better the weightage and the repeated questions are found. A PYQ you upload in Notes &amp; Files is added here automatically. ${teacher ? 'A paper you add is shared with every student of the subject.' : 'Only you see a paper unless you choose to share it with your classmates.'}</p>
    <div class="ss-form"><label>Subject<select id="pq-sub">${titles.map(t => `<option ${t === subjectKey ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
      <label>Exam<select id="pq-exam">${Object.entries(SS_EXAMS).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select></label>
      <label>Year<input id="pq-year" type="number" min="1990" max="2100" value="${new Date().getFullYear() - 1}" style="width:90px" /></label>
      <label>File<input id="pq-file" type="file" accept=".pdf,.docx,.txt,image/png,image/jpeg,image/webp" /></label>
      ${teacher ? '' : '<label class="check-row"><input id="pq-share" type="checkbox" /> Share with my classmates</label>'}
      <button class="btn btn-primary btn-sm" id="pq-add">Add the paper</button></div><div class="portal-error" id="pq-err" role="alert"></div>`;
  box.querySelector('#pq-add').onclick = ev => act(ev.target, async () => {
    const f = box.querySelector('#pq-file').files[0]; if (!f) throw new Error('Choose the paper file first.');
    const fd = new FormData(); fd.append('subject', box.querySelector('#pq-sub').value); fd.append('exam', box.querySelector('#pq-exam').value); fd.append('year', box.querySelector('#pq-year').value); fd.append('file', f);
    if (box.querySelector('#pq-share')?.checked) fd.append('share', 'true');
    await Api.post('/api/selfstudy/pyq', fd); showToast('Uploaded. Reading the paper takes a moment.', 'success', 4000); reload();
  }, box.querySelector('#pq-err'));
}

function ssPyqList(papers, reload) {
  return papers.length ? `<div class="table-wrap"><table class="ss-table"><thead><tr><th>Paper</th><th>Exam</th><th>Year</th><th>Questions</th><th>Status</th><th></th></tr></thead><tbody>
    ${papers.map(p => `<tr><td><b>${esc(p.title)}</b> ${p.private ? '<span class="chip">Only you</span>' : '<span class="chip chip-info">Shared</span>'}${p.from_file ? ' <span class="chip" title="Remove it in Notes &amp; Files">From Notes &amp; Files</span>' : ''}<div class="small muted">${esc(p.subject)}</div></td><td>${esc(p.exam_name)}</td><td>${p.year || '–'}</td><td>${p.questions || '–'}</td>
      <td>${p.status === 'ready' ? `<span class="chip chip-success">Read</span><div class="small muted">${esc(p.note)}</div>` : p.status === 'failed' ? `<span class="chip chip-danger">Could not read</span><div class="small muted">${esc(p.note)}</div>` : '<span class="chip chip-warning">Reading…</span>'}</td>
      <td class="ss-bact">${p.status === 'ready' ? `<button class="btn btn-secondary btn-sm" data-view="${p.id}">See questions</button>` : ''}${(p.mine || p.canDelete) && !p.from_file ? `<button class="icon-btn" data-delpq="${p.id}" aria-label="Remove this paper">🗑</button>` : ''}</td></tr>`).join('')}</tbody></table></div>`
    : '<p class="muted">No paper uploaded for this subject yet.</p>';
}

function ssPyqWire(root, reload) {
  root.querySelectorAll('[data-delpq]').forEach(b => b.onclick = async () => { if (await uiConfirm('Remove this paper?')) act(b, async () => { await Api.del('/api/selfstudy/pyq/' + b.dataset.delpq); reload(); }); });
  root.querySelectorAll('[data-view]').forEach(b => b.onclick = () => act(b, async () => {
    const p = await Api.get('/api/selfstudy/pyq/' + b.dataset.view);
    openModal(`<h3>${esc(p.title)}</h3><p class="muted small">This is how the paper was read. If questions are missing or joined together, upload a clearer copy.</p>
      <div class="ss-units">${p.list.map(q => `<div class="ss-q"><b>Q${esc(q.no)}</b> ${q.marks ? `<span class="chip">${q.marks} marks</span>` : ''}${q.section ? ` <span class="muted small">Section ${esc(q.section)}</span>` : ''}<div>${esc(q.text)}</div></div>`).join('')}</div>
      <div class="modal-actions"><button class="btn btn-secondary" id="pq-ok">Close</button></div>`);
    document.getElementById('pq-ok').onclick = closeModal;
  }));
}

async function ssPyqTab(host) {
  SS.pyqKey = SS.pyqKey || SS.data.subjects[0].key; SS.pyqExam = SS.pyqExam || 'all';
  host.innerHTML = `<div class="ss-bar">${ssSubjectSelect('pq-key', SS.pyqKey)}<select id="pq-filter" aria-label="Which exam">${[['all', 'All exams'], ...Object.entries(SS_EXAMS)].map(([k, v]) => `<option value="${k}" ${k === SS.pyqExam ? 'selected' : ''}>${v}</option>`).join('')}</select></div>
    <div class="card ss-card mt" id="pq-up"></div><div class="card ss-card" id="pq-papers"></div><div id="pq-an"></div>`;
  document.getElementById('pq-key').onchange = e => { SS.pyqKey = e.target.value; ssPyqTab(host); };
  document.getElementById('pq-filter').onchange = e => { SS.pyqExam = e.target.value; ssPyqTab(host); };
  const title = SS.data.subjects.find(s => s.key === SS.pyqKey).title;
  ssPyqUpload(document.getElementById('pq-up'), SS.data.subjects.map(s => s.title), title, () => ssPyqTab(host), false);
  let papers; try { papers = await Api.get('/api/selfstudy/pyq?key=' + encodeURIComponent(SS.pyqKey)); } catch (e) { document.getElementById('pq-papers').innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;
  document.getElementById('pq-papers').innerHTML = `<h3>Papers for ${esc(title)}</h3>${ssPyqList(papers, () => ssPyqTab(host))}`;
  ssPyqWire(host, () => ssPyqTab(host));
  if (papers.some(p => p.status === 'processing')) setTimeout(() => SS.tab === 'pyq' && document.getElementById('pq-papers') && ssPyqTab(host), 2500);
  const an = document.getElementById('pq-an');
  if (!papers.some(p => p.status === 'ready')) { an.innerHTML = ''; return; }
  loading(an);
  try {
    const r = await Api.get(`/api/selfstudy/pyq/analysis?key=${encodeURIComponent(SS.pyqKey)}&exam=${SS.pyqExam}`);
    if (!document.getElementById('pq-an')) return;
    ssPyqAnalysis(an, r.analysis, host);
  } catch (e) { an.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}

function ssPyqAnalysis(an, a, host) {
  if (!a) { an.innerHTML = `<div class="card ss-card"><p class="muted">There is no paper of this exam for the subject yet.</p></div>`; return; }
  const max = Math.max(1, ...a.units.map(u => u.share));
  an.innerHTML = `<div class="card ss-card"><h3>Your strategy</h3>
      ${a.strategy.map(s => `<div class="ss-strat ${esc(s.kind)}"><div class="ss-stitle">${esc(s.title)}</div><p>${esc(s.text)}</p>${s.items ? `<ul class="ss-booklist">${s.items.map(i => `<li>${esc(i)}</li>`).join('')}</ul>` : ''}</div>`).join('')}</div>
    <div class="card ss-card"><h3>Which topics carry the marks</h3><p class="muted small">Share of ${a.has_marks ? 'the marks' : 'the questions'} in ${a.papers} paper${a.papers === 1 ? '' : 's'}.</p>
      <div class="table-wrap"><table class="ss-table"><thead><tr><th>Unit</th><th style="min-width:180px">Share</th><th>Asked in</th><th>Weightage</th><th>Topics asked most</th></tr></thead><tbody>
      ${a.units.map(u => `<tr><td><b>Unit ${u.no}</b><div class="small muted">${esc(u.title)}</div></td><td><div class="ss-meter"><div class="ss-meter-fill ${u.tag}" style="width:${Math.round(100 * u.share / max)}%"></div></div><span class="small">${u.share}%</span></td>
        <td>${u.papers} of ${a.papers}</td><td><span class="chip ${SS_TAG[u.tag][1]}">${SS_TAG[u.tag][0]}</span></td><td class="small">${u.topics.length ? u.topics.slice(0, 4).map(t => `${esc(t.topic)} <span class="muted">(${t.share}%)</span>`).join('<br>') : '<span class="muted">–</span>'}</td></tr>`).join('')}</tbody></table></div></div>
    <div class="card ss-card"><h3>Questions that were repeated</h3>${a.repeated.length ? a.repeated.map(r => `<div class="ss-rep"><div><b>${esc(r.text)}</b></div>
        <div class="small muted">Asked ${r.times} times: ${r.seen.map(s => `${esc(s.exam)} ${s.year || ''} (Q${esc(s.no)})`).join(', ')}${r.marks ? ` · up to ${r.marks} marks` : ''}${r.unit ? ` · Unit ${r.unit}${r.topic ? ': ' + esc(r.topic) : ''}` : ''}</div>
        <button class="btn btn-secondary btn-sm" data-findq="${esc(r.text)}">Find it in my books</button></div>`).join('') : '<p class="muted">No question appears in more than one paper yet. Upload more years to find the repeated ones.</p>'}</div>
    ${a.unmatched.length ? `<details class="card ss-card"><summary><b>${a.questions - a.matched} question${a.questions - a.matched === 1 ? '' : 's'} not matched to a topic</b></summary>${a.unmatched.map(q => `<div class="small" style="margin:6px 0"><b>Q${esc(q.no)}</b> <span class="muted">${esc(q.paper)}</span><br>${esc(q.text)}</div>`).join('')}</details>` : ''}`;
  an.querySelectorAll('[data-findq]').forEach(b => b.onclick = () => { SS.pendingAsk = b.dataset.findq; SS.askKey = SS.pyqKey; SS.tab = 'ask'; ServerPages.selfstudy(); });
}
