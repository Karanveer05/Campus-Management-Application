/* ====== DASHBOARD WIDGETS (both panels): page header, hero card, donut, week strip, calendar, quick links ====== */

/** Page header: bold title, breadcrumb underneath, optional right-aligned actions (trusted HTML). */
function pageHead(title, crumbs = [], actions = '') {
  const trail = (crumbs.length ? crumbs : ['Dashboard', title]).map((c, i, a) => i === a.length - 1 ? `<span>${esc(c)}</span>` : `<span>${esc(c)}</span><i>/</i>`).join('');
  return `<div class="page-head"><div><h1>${esc(title)}</h1><div class="crumbs">${trail}</div></div>${actions ? `<div class="page-actions">${actions}</div>` : ''}</div>`;
}

/** Status pill with a leading dot (Active / Present / Pending ...). */
function pill(text, tone = 'success') { return `<span class="chip pill chip-${tone}">${esc(text)}</span>`; }

/** Dark profile card used at the top of both dashboards. */
function heroCard({ avatar, tag, name, lines = [], action = '' }) {
  return `<div class="card hero-card"><div class="hero-main">${avatar}
    <div class="hero-text"><span class="hero-tag">${esc(tag)}</span><h2>${esc(name)}</h2>
      ${lines.map(l => `<div class="hero-line">${l}</div>`).join('')}</div></div>${action}</div>`;
}

/** SVG donut. segments = [{value, color}]; centre shows `label` over `sub`. */
function donut(segments, label, sub = '', size = 168) {
  const r = 52, c = 2 * Math.PI * r, total = segments.reduce((n, s) => n + s.value, 0) || 1;
  let off = 0;
  const arcs = segments.filter(s => s.value > 0).map(s => {
    const len = (s.value / total) * c, el = `<circle cx="70" cy="70" r="${r}" fill="none" stroke="${s.color}" stroke-width="16" stroke-linecap="butt"
      stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-off}" transform="rotate(-90 70 70)"/>`;
    off += len; return el;
  }).join('');
  return `<div class="donut" style="width:${size}px;height:${size}px"><svg viewBox="0 0 140 140" role="img" aria-label="${esc(label)} ${esc(sub)}">
    <circle cx="70" cy="70" r="${r}" fill="none" stroke="var(--bg-card2)" stroke-width="16"/>${arcs}</svg>
    <div class="donut-mid"><strong>${esc(label)}</strong><span>${esc(sub)}</span></div></div>`;
}

/** Last 7 days strip (M T W ...) coloured from attendance history: [{date:'YYYY-MM-DD', present:bool}] */
function weekStrip(history) {
  const days = [];
  for (let i = 6; i >= 0; i--) { const d = new Date(); d.setDate(d.getDate() - i); days.push(d); }
  const key = d => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
  return `<div class="week-strip">${days.map(d => {
    const rows = history.filter(h => h.date === key(d));
    const tone = !rows.length ? 'none' : rows.every(r => r.present) ? 'ok' : 'bad';
    return `<span class="wk wk-${tone}" title="${key(d)}${rows.length ? (tone === 'ok' ? ' · present' : ' · absent in some class') : ' · no class recorded'}">${'SMTWTFS'[d.getDay()]}</span>`;
  }).join('')}</div>`;
}

/** Month calendar with marked days. marks: Map('YYYY-MM-DD' -> tooltip text). */
const Calendar = {
  mount(el, marks = new Map()) {
    let view = new Date(); view.setDate(1);
    const draw = () => {
      const y = view.getFullYear(), m = view.getMonth(), first = (new Date(y, m, 1).getDay() + 6) % 7, days = new Date(y, m + 1, 0).getDate();
      const today = new Date(), isT = d => d === today.getDate() && m === today.getMonth() && y === today.getFullYear();
      const cells = [];
      for (let i = 0; i < first; i++) cells.push('<span></span>');
      for (let d = 1; d <= days; d++) {
        const k = `${y}-${pad2(m + 1)}-${pad2(d)}`;
        cells.push(`<span class="cal-d${isT(d) ? ' today' : ''}${marks.has(k) ? ' mark' : ''}" ${marks.has(k) ? `title="${esc(marks.get(k))}"` : ''}>${d}</span>`);
      }
      el.innerHTML = `<div class="cal-head"><strong>${view.toLocaleString('en-IN', { month: 'long', year: 'numeric' })}</strong>
        <span><button class="cal-nav" data-n="-1" aria-label="Previous month">‹</button><button class="cal-nav" data-n="1" aria-label="Next month">›</button></span></div>
        <div class="cal-grid">${'MTWTFSS'.split('').map(x => `<b>${x}</b>`).join('')}${cells.join('')}</div>
        <div class="cal-legend"><i class="today"></i> Today <i class="mark"></i> Due / exam / event</div>`;
      el.querySelectorAll('.cal-nav').forEach(b => b.onclick = () => { view.setMonth(view.getMonth() + +b.dataset.n); draw(); });
    };
    draw();
  },
};

/** Row of coloured shortcut tiles. items: [{icon, label, tone, go}] where go is a JS expression string. */
function quickLinks(items) {
  return `<div class="quick-links">${items.map(i => `<button class="quick tone-${i.tone}" onclick="${i.go}"><span>${i.icon}</span>${esc(i.label)}</button>`).join('')}</div>`;
}

/** Card with a header band (title left, optional action right). `body` is trusted HTML. */
function panel(title, body, { action = '', cls = '', id = '' } = {}) {
  return `<section class="card panel ${cls}"${id ? ` id="${id}"` : ''}><header><h3>${title}</h3>${action ? `<div class="panel-act">${action}</div>` : ''}</header><div class="panel-body">${body}</div></section>`;
}

const SUBJECT_TONES = ['blue', 'teal', 'amber', 'rose', 'green'];
const subjectTone = s => SUBJECT_TONES[[...String(s)].reduce((n, c) => n + c.charCodeAt(0), 0) % SUBJECT_TONES.length];
const localKey = iso => { const d = new Date(iso); return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; };

function greeting() { const h = new Date().getHours(); return h < 12 ? 'Good Morning' : h < 17 ? 'Good Afternoon' : 'Good Evening'; }
function classStatus(e, hhmm) { return e.end <= hhmm ? ['Completed', 'success'] : e.start <= hhmm ? ['In progress', 'warning'] : ['Upcoming', 'info']; }
function hhmmNow() { const d = new Date(); return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`; }

/* ---------- Preskool-style cards shared by both dashboards ---------- */
const fmtD = iso => new Date((iso.length === 10 ? iso + 'T00:00:00' : iso)).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
const fmtDShort = iso => new Date(iso + 'T00:00:00').toLocaleDateString('en-IN', { day: '2-digit', month: 'short' });
const daysFrom = iso => Math.round((new Date(iso + 'T00:00:00') - new Date(new Date().toDateString())) / 864e5);
const BAR_COLORS = ['#3D5EE1', '#05C3FB', '#EAB300', '#1ABE17', '#E82646', '#FF8A3D'];

/** "Attendance" card: working days, 4 count boxes, donut and the last-7-days strip. `a` and `last7` come from /api/dashboard/*. */
function attendanceCard(a, last7, title = 'Attendance') {
  const total = a.present + a.absent + a.late + a.halfday, attended = a.present + a.late + a.halfday;
  const pct = total ? Math.round(attended * 100 / total) : null;
  const box = (n, label, tone) => `<div class="att-box"><b>${String(n).padStart(2, '0')}</b><span class="${tone}">${label}</span></div>`;
  const body = total ? `
    <div class="att-days"><span>🗓 Working days</span><b>${a.working_days} Days</b></div>
    <div class="att-boxes">${box(a.present, 'Present', 'text-success')}${box(a.absent, 'Absent', 'text-danger')}${box(a.late, 'Late', 'text-info')}${box(a.halfday, 'Half day', 'text-muted')}</div>
    <div class="att-donut">${donut([{ value: a.present, color: ChartColors.green }, { value: a.absent, color: ChartColors.red }, { value: a.late, color: ChartColors.cyan }, { value: a.halfday, color: '#C9D0DE' }],
      pct + '%', 'Attendance', 190)}</div>
    <div class="att-legend wide"><span><i style="background:${ChartColors.green}"></i>Present</span><span><i style="background:${ChartColors.red}"></i>Absent</span>
      <span><i style="background:${ChartColors.cyan}"></i>Late</span><span><i style="background:#C9D0DE"></i>Half Day</span></div>`
    : a.overall && a.overall.held ? `<div class="att-days"><span>📚 All subjects so far</span><b>${a.overall.attended} of ${a.overall.held} classes</b></div>
      <div class="att-donut">${donut([{ value: a.overall.attended, color: ChartColors.green }, { value: a.overall.held - a.overall.attended, color: ChartColors.red }], Math.round(a.overall.percent) + '%', 'Overall', 190)}</div>
      <div class="att-legend wide"><span><i style="background:${ChartColors.green}"></i>Attended</span><span><i style="background:${ChartColors.red}"></i>Missed</span></div>
      <p class="muted small">No class was marked in the last 30 days; this is the total your teachers have recorded.</p>`
    : empty('📊', 'No attendance yet', 'It appears here once classes are marked.');
  const r = `${fmtDShort(last7[0].date)} - ${fmtDShort(last7[6].date)}`;
  const strip = `<div class="att-last"><div class="att-last-h"><b>Last 7 Days</b><span class="muted">${r}</span></div><div class="week-strip">${last7.map(d =>
    `<span class="wk wk-${{ present: 'ok', absent: 'bad', late: 'late', halfday: 'half' }[d.status] || 'none'}" title="${d.date}${d.status ? ' · ' + d.status : ' · no class recorded'}">${d.label}</span>`).join('')}</div></div>`;
  return panel(title, body + strip, { action: `<span class="pill-select">${esc(a.window || 'Last 30 days')}</span>`, cls: 'att-card2' });
}

/** To-do list panel (both roles). Call TodoPanel.bind(root, reload) after inserting. */
const TODO_PILL = { done: ['Completed', 'success'], inprogress: ['In progress', 'warning'], todo: ['Yet to start', 'info'] };
const TodoPanel = {
  html(todos, { add = true } = {}) {
    return `<div class="todo-list">${todos.length ? todos.map(t => `<div class="todo-row ${t.status === 'done' ? 'done' : ''}">
      <input type="checkbox" data-tk="${t.id}" ${t.status === 'done' ? 'checked' : ''} aria-label="Mark done: ${esc(t.title)}">
      <div class="todo-main"><strong>${esc(t.title)}</strong><span class="muted">${t.due_date ? fmtDShort(t.due_date) : ''}${t.due_time ? ' · ' + to12h(t.due_time) : ''}</span></div>
      ${pill(...TODO_PILL[t.status])}</div>`).join('') : empty('✅', 'Nothing to do')}</div>${add ? '<button class="btn btn-secondary btn-sm todo-add">+ Add task</button>' : ''}`;
  },
  /** A tick changes only its own row (struck through, its pill), not the whole page: redrawing everything threw the reader back to the top. */
  mark(c, status) {
    const row = c.closest('.todo-row'); if (!row) return;
    row.classList.toggle('done', status === 'done');
    const p = row.querySelector(':scope > .pill, :scope > .chip'); if (p) p.outerHTML = pill(...TODO_PILL[status]);
  },
  bind(root, reload) {
    root.querySelectorAll('[data-tk]').forEach(c => c.onchange = () => act(c, async () => {
      const status = c.checked ? 'done' : 'todo';
      try { await Api.put('/api/todos/' + c.dataset.tk, { status }); } catch (e) { c.checked = !c.checked; throw e; }   // not saved: the tick goes back
      TodoPanel.mark(c, status);
    }));
    root.querySelector('.todo-add')?.addEventListener('click', () => {
      openModal(`<h3>New task</h3>
        <div class="portal-field"><label for="td-title">Task</label><input id="td-title" maxlength="200"></div>
        <div class="portal-grid"><div class="portal-field"><label for="td-date">Date</label><input id="td-date" type="date"></div>
          <div class="portal-field"><label for="td-time">Time</label><input id="td-time" type="time"></div></div>
        <div class="portal-error" id="td-err" role="alert"></div>
        <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="td-save">Add</button></div>`);
      document.getElementById('td-save').onclick = ev => {
        const g = id => document.getElementById(id).value.trim() || null;
        if (!g('td-title')) return void (document.getElementById('td-err').textContent = 'Write the task first');
        act(ev.target, async () => { await Api.post('/api/todos', { title: g('td-title'), due_date: g('td-date'), due_time: g('td-time') }); closeModal(); reload(); }, document.getElementById('td-err'));
      };
    });
  },
};

/** One list row with a tinted icon tile (notices, events, leaves ...). */
function iconRow({ icon, tone, title, sub = '', right = '', attrs = '' }) {
  return `<div class="notice" ${attrs}><span class="kpi-ico tone-${tone}">${icon}</span><div><strong>${title}</strong><div class="muted">${sub}</div></div>${right}</div>`;
}
const EVENT_ICON = { event: ['🎉', 'blue'], meeting: ['👥', 'amber'], holiday: ['🌴', 'green'] };
const LEAVE_PILL = { pending: ['Pending', 'info'], verified: ['Verified · with HOD', 'warning'], approved: ['Approved', 'success'], declined: ['Declined', 'danger'] };
