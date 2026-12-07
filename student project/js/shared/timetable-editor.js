/* ====== TIMETABLE EDITOR (teacher + student; owner-scoped on the server) ====== */

async function renderTimetableEditor(el, role) {
  loading(el);
  let entries, now;
  try { [entries, now] = await Promise.all([Api.get('/api/timetable'), Api.get('/api/timetable/now?' + nowQuery())]); }
  catch (e) { el.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const cls = c => c ? `<div class="tt-now"><strong>${esc(c.subject)}</strong> · ${to12h(c.start)}–${to12h(c.end)}${c.room ? ' · Room ' + esc(c.room) : ''}${c.class_label ? ' · ' + esc(c.class_label) : ''}${c.teacher_name ? ' · ' + esc(c.teacher_name) : ''}</div>` : '<div class="muted">None</div>';
  const nxtWhen = n => n.day_offset === 0 ? 'today' : n.day_offset === 1 ? 'tomorrow' : DAY_NAMES[n.day];
  el.innerHTML = `
    <div class="portal-cards two">
      <div class="card portal-card"><h3>Current class</h3>${cls(now.current)}</div>
      <div class="card portal-card"><h3>Next class ${now.next ? `<small class="muted">(${nxtWhen(now.next)})</small>` : ''}</h3>${cls(now.next)}</div>
    </div>
    <div id="tt-college"></div>
    <div class="toolbar"><button class="btn btn-primary btn-sm" id="tt-add">+ Add class</button>
      <span class="muted">${role === 'teacher' ? 'Add slots by hand, or import the whole timetable from the college website above.' : 'Slots marked "College" come from the college website. Your own edits are kept as yours.'}</span></div>
    <div class="tt-board">${DAY_NAMES.map((d, i) => {
      const rows = entries.filter(e => e.day === i);
      if (i === 6 && !rows.length) return '';  // Sunday only when used
      return `<div class="tt-col" data-wd="${i}"><h4>${d}</h4>${rows.length ? rows.map(e => `
        <div class="tt-slot tt-row tone-${subjectTone(e.subject)}">
          <div class="tt-slot-time">🕘 ${to12h(e.start)} – ${to12h(e.end)}</div>
          <strong>${esc(e.subject)}</strong> ${e.kind !== 'lecture' ? chip(e.kind) : ''}${e.source === 'college' ? '<span class="chip chip-info" title="From the college website">College</span>' : ''}
          <div class="muted">${[e.room && 'Room ' + esc(e.room), esc(e.class_label || ''), esc(e.teacher_name || '')].filter(Boolean).join(' · ')}</div>
          <div class="tt-slot-act"><button class="icon-btn" data-edit="${e.id}" aria-label="Edit class">✏️</button>
            <button class="icon-btn" data-del="${e.id}" aria-label="Delete class">🗑</button></div></div>`).join('') : '<p class="muted tt-none">No classes</p>'}</div>`;
    }).join('')}</div>`;
  const reload = () => renderTimetableEditor(el, role);
  const todayWd = (new Date().getDay() + 6) % 7;                                   // Monday = 0, like the timetable
  dayPicker(el.querySelector('.tt-board'), [...el.querySelectorAll('.tt-col[data-wd]')].map(col => ({ col, name: DAY_NAMES[+col.dataset.wd].slice(0, 3), today: +col.dataset.wd === todayWd })), 'timetable-' + role);
  drawCollegeCard(el.querySelector('#tt-college'), role, entries, reload);
  el.querySelector('#tt-add').onclick = () => timetableModal(role, null, reload);
  el.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => timetableModal(role, entries.find(e => e.id == b.dataset.edit), reload));
  el.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    if (!(await uiConfirm('Delete this class?'))) return;
    act(b, async () => { await Api.del('/api/timetable/' + b.dataset.del); showToast('Class deleted', 'success'); reload(); });
  });
}
function timetableModal(role, e, done) {
  const v = e || { day: (new Date().getDay() + 6) % 7, start: '09:00', end: '10:00', subject: '', kind: 'lecture', room: '', teacher_name: '', class_label: '' };
  openModal(`<h3>${e ? 'Edit' : 'Add'} class</h3>
    <div class="portal-field"><label for="tm-day">Day</label><select id="tm-day">${DAY_NAMES.map((d, i) => `<option value="${i}" ${i === v.day ? 'selected' : ''}>${d}</option>`).join('')}</select></div>
    <div class="portal-grid"><div class="portal-field"><label for="tm-start">Start</label><input id="tm-start" type="time" value="${v.start}"></div>
      <div class="portal-field"><label for="tm-end">End</label><input id="tm-end" type="time" value="${v.end}"></div></div>
    <div class="portal-field"><label for="tm-subject">Subject</label><input id="tm-subject" value="${esc(v.subject)}" maxlength="120"></div>
    <div class="portal-grid"><div class="portal-field"><label for="tm-kind">Type</label><select id="tm-kind">${['lecture', 'lab', 'break', 'free'].map(k => `<option ${k === v.kind ? 'selected' : ''}>${k}</option>`).join('')}</select></div>
      <div class="portal-field"><label for="tm-room">Room</label><input id="tm-room" value="${esc(v.room || '')}" maxlength="64"></div></div>
    ${role === 'teacher'
      ? `<div class="portal-field"><label for="tm-label">Class (e.g. CSE 3rd Year, Section A)</label><input id="tm-label" value="${esc(v.class_label || '')}" maxlength="80"></div>`
      : `<div class="portal-field"><label for="tm-teacher">Teacher</label><input id="tm-teacher" value="${esc(v.teacher_name || '')}" maxlength="120"></div>`}
    <div class="portal-error" id="tm-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="tm-save">Save</button></div>`);
  document.getElementById('tm-save').onclick = ev => {
    const g = id => document.getElementById(id)?.value.trim() || null;
    const body = { day: +g('tm-day'), start: g('tm-start'), end: g('tm-end'), subject: g('tm-subject'), kind: g('tm-kind'), room: g('tm-room'),
      teacher_name: g('tm-teacher'), class_label: g('tm-label') };
    if (!body.subject) { document.getElementById('tm-err').textContent = 'Subject is required'; return; }
    act(ev.target, async () => {
      await (e ? Api.put('/api/timetable/' + e.id, body) : Api.post('/api/timetable', body));
      closeModal(); showToast('Timetable saved', 'success'); done();
    }, document.getElementById('tm-err'));
  };
}
