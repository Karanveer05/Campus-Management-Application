/* ====== TEACHER PANEL: the HOD's department (dashboard tab, teachers & mentors, students & classes, leave approvals, notices & documents) ======
   Only shown to a teacher who is the HOD of a department; the server checks it again on every call. */

const HOD_ACTIONS = { 'mentor.assign': 'Assigned mentees', 'mentor.list': 'Uploaded a mentor list', 'mentor.remove': 'Removed a mentee', 'student.correct': 'Corrected student details', 'leave.decide': 'Answered a leave',
  'hod.notice': 'Sent a notice to teachers', 'hod.notice_retract': 'Withdrew a notice', 'document.add': 'Added a document', 'document.delete': 'Removed a document',
  'student.dept_change': 'Student moved department', 'dept_change.start': 'Department change asked', 'dept_change.release': 'Released a student', 'dept_change.accept': 'Accepted a student', 'dept_change.refuse': 'Said no to a department change' };
const hodAction = a => HOD_ACTIONS[a] || (typeof oAction === 'function' ? oAction(a) : a);
const hodErr = (body, e) => { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; };
const classLabel = c => `Y${c.year} · ${c.section}`;

/* ---------- the Department tab of the dashboard (the tabs themselves are in mentor.js) ---------- */
async function hodDepartment(body) {
  loading(body);
  let o; try { o = await Api.get('/api/hod/overview'); } catch (e) { return hodErr(body, e); }
  const t = o.totals, waiting = t.to_approve + t.escalated;
  const cls = o.classes, months = o.leave_months;
  body.innerHTML = `<div class="card o-hero"><div><small>HOD dashboard</small><h2>${esc(o.department.name)} (${esc(o.department.code)})</h2>
      <p>${t.students} students · ${t.teachers} teachers · ${t.mentors} mentors</p></div>
      <div class="o-quick"><button class="btn btn-secondary btn-sm" data-go="hodleaves">🌴 Leave approvals</button><button class="btn btn-secondary btn-sm" data-go="hodstudents">🎓 Students</button><button class="btn btn-secondary btn-sm" data-go="hodnotices">📣 Send a notice</button></div></div>
    <div class="portal-cards kpis">
      ${kpiCard({ icon: '🎓', tone: 'blue', title: 'Students', value: t.students, sub: t.without_mentor ? `${t.without_mentor} without a mentor` : 'all have a mentor' })}
      ${kpiCard({ icon: '👩‍🏫', tone: 'green', title: 'Teachers', value: t.teachers, sub: `${t.mentors} are mentors` })}
      ${kpiCard({ icon: '📊', tone: 'cyan', title: 'Average attendance', value: t.attendance_avg == null ? '—' : t.attendance_avg + '%', sub: t.attendance_avg == null ? 'none recorded yet' : t.below ? `${t.below} below ${o.min_percent}%` : 'nobody is short', danger: t.attendance_avg != null && t.attendance_avg < o.min_percent })}
      ${kpiCard({ icon: '🏆', tone: 'amber', title: 'Pass rate', value: t.pass_pct == null ? '—' : t.pass_pct + '%', sub: `${t.results} exam result${t.results === 1 ? '' : 's'}` })}
      ${kpiCard({ icon: '⏳', tone: 'rose', title: 'Waiting for you', value: waiting, sub: [`${t.to_approve} verified by mentors`, t.escalated ? `${t.escalated} overdue with mentors` : ''].filter(Boolean).join(' · '), danger: waiting > 0, onclick: "teacherGo('hodleaves')" })}</div>
    <div class="hod-charts">
      ${panel('Attendance and results by class', cls.length ? groupBarChart(cls.map(classLabel), [{ name: 'Average attendance', color: ChartColors.blue, values: cls.map(c => c.attendance_avg) },
        { name: 'Pass rate', color: ChartColors.cyan, values: cls.map(c => c.pass_pct) }], { max: 100, unit: '%' })
        + `<details class="hod-table"><summary>Show as a table</summary><table class="data"><thead><tr><th>Class</th><th>Students</th><th>Attendance</th><th>Below ${o.min_percent}%</th><th>Pass rate</th></tr></thead><tbody>
          ${cls.map(c => `<tr><td>${classLabel(c)}</td><td>${c.students}</td><td>${c.attendance_avg ?? '—'}${c.attendance_avg == null ? '' : '%'}</td><td>${c.below}</td><td>${c.pass_pct ?? '—'}${c.pass_pct == null ? '' : '%'}</td></tr>`).join('')}</tbody></table></details>`
        : empty('🏫', 'No students in this department yet'))}
      ${panel('Leave requests, last 6 months', months.some(m => m.approved + m.declined + m.waiting) ? groupBarChart(months.map(m => m.month), [
        { name: 'Approved', color: ChartColors.green, values: months.map(m => m.approved) }, { name: 'Declined', color: ChartColors.red, values: months.map(m => m.declined) },
        { name: 'Waiting', color: ChartColors.yellow, values: months.map(m => m.waiting) }])
        : empty('🌴', 'No leave requests yet'), { action: `<a class="link" href="javascript:teacherGo('hodleaves')">View all</a>` })}
    </div>
    <div class="ss-grid">
      <div>${panel('Needs your attention', o.actions.length ? o.actions.map(a => `<div class="o-alert"><span>${esc(a.text)}</span><button class="btn btn-secondary btn-sm" data-go="${a.go}">Open</button></div>`).join('')
        : empty('✅', 'Nothing needs you right now'))}
        ${o.lowest.length ? panel(`Lowest attendance (below ${o.min_percent}%)`, `<div class="bp-list">${o.lowest.map(s => `<div class="bp-row"><span>${esc(s.name)} <small class="muted">Y${s.year} ${esc(s.section)}</small></span>
          <div class="bar"><div class="bar-fill" style="width:${s.percent}%;background:${ChartColors.red}"></div></div><b>${s.percent}%</b></div>`).join('')}</div>`) : ''}</div>
      ${panel('Recent activity in the department', o.recent.length ? o.recent.map(a => `<div class="o-act"><div><b>${esc(hodAction(a.action))}</b><br><small class="muted">${esc(a.target)} · ${esc(a.actor)}</small></div><small class="muted">${esc(oWhen(a.at))}</small></div>`).join('')
        : empty('🗒️', 'Nothing yet', 'What you and the owner change in this department shows here.'))}
    </div>`;
  body.querySelectorAll('[data-go]').forEach(b => b.onclick = () => teacherGo(b.dataset.go));
}

/* ---------- teachers & mentors ---------- */
async function hodTeachers(body) {
  loading(body);
  let staff; try { staff = await Api.get('/api/hod/teachers'); } catch (e) { return hodErr(body, e); }
  const ST = { active: ['Active', 'success'], pending: ['Not signed in yet', 'warning'], suspended: ['Suspended', 'danger'] };
  body.innerHTML = `<div class="card ss-card hod-ml"><div><b>Give many students their mentors at once</b><div class="muted small">Upload an Excel or CSV with each student and their mentor. You see a preview first.</div></div>
    <div class="o-acts"><button class="btn btn-secondary btn-sm" id="hod-mlt">⬇ Download a ready list</button><button class="btn btn-primary btn-sm" id="hod-ml">⬆ Upload mentor list</button></div></div><div id="hod-t"></div>`;
  document.getElementById('hod-ml').onclick = () => hodMentorListModal(() => hodTeachers(body));
  document.getElementById('hod-mlt').onclick = ev => act(ev.target, () => hodMentorTemplate(staff));
  dataTable(document.getElementById('hod-t'), { title: `Teachers of ${esc(Portal.user.hod_of)}`, rows: staff, searchText: r => `${r.name} ${r.staff_id} ${r.designation} ${r.subjects.join(' ')}`,
    columns: [{ label: 'Teacher', cell: r => `<div class="row-who">${Avatar.html(r.id, r.name, r.has_avatar, 34)}<div><strong>${esc(r.name)}</strong>${r.is_me ? ' <span class="chip chip-primary">You (HOD)</span>' : ''}<div class="muted">${esc(r.staff_id)}${r.designation ? ' · ' + esc(r.designation) : ''}</div></div></div>` },
      { label: 'Subjects', cell: r => esc(r.subjects.join(', ') || '—') }, { label: 'Mentees', cell: r => `<b>${r.mentees}</b>` },
      { label: 'Status', cell: r => pill(...ST[r.status]) }, { label: 'Last sign-in', cell: r => r.last_login ? esc(oWhen(r.last_login)) : '<span class="muted">Never</span>' },
      { label: 'Action', cell: r => r.status === 'suspended' ? '' : `<button class="btn btn-secondary btn-sm" data-assign="${r.id}">Assign mentees</button>` }],
    empty: { icon: '👩‍🏫', title: 'No teachers in this department yet', hint: 'The owner adds teachers from the staff list.' },
    onRender: root => { Avatar.hydrate(root); root.querySelectorAll('[data-assign]').forEach(b => b.onclick = () => hodAssignModal(staff.find(s => s.id === +b.dataset.assign), () => hodTeachers(body))); } });
}

/** A CSV of every student of the department with their current mentor's staff ID, to fill in or change in Excel and upload back. */
async function hodMentorTemplate(staff) {
  const r = await Api.get('/api/hod/students');
  const ids = Object.fromEntries(staff.map(t => [t.id, t.staff_id]));
  const cell = v => { let t = String(v ?? ''); if (/^[=+\-@\t\r]/.test(t)) t = "'" + t; return `"${t.replace(/"/g, '""')}"`; };      // Excel runs a CSV cell that starts with = + - @ as a formula
  const lines = [['Roll No', 'CRN', 'URN', 'Student Name', 'Year', 'Section', 'Mentor (staff ID, email or name)'].map(cell).join(',')]
    .concat(r.students.map(s => [s.roll_number, s.crn, s.urn, s.name, s.year, s.section, s.mentor ? ids[s.mentor.id] || s.mentor.name : ''].map(cell).join(',')));
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv' })), download: `Mentor list ${Portal.user.hod_of}.csv` });
  document.body.appendChild(a); a.click(); a.remove();
  showToast('Fill in the Mentor column (staff ID is safest), save, and upload it back.', 'info', 6000);
}

/** Upload an Excel / CSV mentor list: preview every row (who, which mentor, what changes, problems), untick rows, then apply. */
function hodMentorListModal(done) {
  openModal(`<h3>Upload a mentor list</h3><p class="muted small">An Excel (.xlsx) or CSV with one row per student. Columns: the student (<b>Roll No</b>, <b>CRN</b>, <b>URN</b>, <b>Email</b> or <b>Student Name</b>; add Year and Section if roll numbers repeat) and the <b>Mentor</b> (staff ID, email or name). Only your department's students and teachers are matched.</p>
    <div class="portal-field"><label for="ml-file">File</label><input type="file" id="ml-file" accept=".xlsx,.csv"></div>
    <div id="ml-prev"></div><div class="portal-error" id="ml-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ml-go">Show the preview</button></div>`);
  let prev = null; const off = new Set();
  const err = document.getElementById('ml-err'), go = document.getElementById('ml-go');
  const WHAT = { add: ['New mentor', 'success'], move: ['Moves to a new mentor', 'warning'], same: ['Already their mentor', 'neutral'] };
  const chosen = () => prev.rows.filter(r => !r.problems.length && r.action !== 'same' && !off.has(r.n));
  const draw = () => {
    const s = prev.summary;
    document.getElementById('ml-prev').innerHTML = `<p class="small"><b>${s.rows}</b> rows: ${s.add} new, ${s.move} moving, ${s.same} unchanged${s.problems ? `, <span class="ex-neg">${s.problems} with problems (skipped)</span>` : ''}.</p>
      <div class="hod-pick"><table class="ss-table"><thead><tr><th></th><th>Row</th><th>Student</th><th>Mentor</th><th>What happens</th></tr></thead><tbody>${prev.rows.map(r => `<tr class="${r.problems.length ? 'o-bad' : ''}">
        <td>${!r.problems.length && r.action !== 'same' ? `<input type="checkbox" data-ml="${r.n}" ${off.has(r.n) ? '' : 'checked'} aria-label="Apply row ${r.n}">` : ''}</td><td>${r.n}</td>
        <td>${r.student ? `<b>${esc(r.student.name)}</b><br><small class="muted">${esc(r.student.roll_number)} · Y${r.student.year} ${esc(r.student.section)}</small>` : `<small class="muted">${esc(Object.values(r.given).join(' · ') || '—')}</small>`}</td>
        <td>${r.mentor ? `${esc(r.mentor.name)}<br><small class="muted">${esc(r.mentor.staff_id)}</small>` : esc(r.given.mentor || '—')}</td>
        <td>${r.problems.length ? r.problems.map(p => `<span class="o-prob">⚠ ${esc(p)}</span>`).join('<br>') : pill(...WHAT[r.action]) + (r.action === 'move' ? `<br><small class="muted">now: ${esc(r.now.name)}</small>` : '')}</td></tr>`).join('')}</tbody></table></div>`;
    document.querySelectorAll('[data-ml]').forEach(c => c.onchange = () => { c.checked ? off.delete(+c.dataset.ml) : off.add(+c.dataset.ml); label(); });
    label();
  };
  const label = () => { const n = chosen().length; go.textContent = n ? `Give ${n} student${n === 1 ? '' : 's'} their mentor` : 'Nothing to change'; go.disabled = !n; };
  go.onclick = ev => act(ev.target, async () => {
    if (!prev) {
      const f = document.getElementById('ml-file').files[0]; if (!f) throw new Error('Choose the file first.');
      const fd = new FormData(); fd.append('file', f);
      prev = await Api.post('/api/hod/mentor-list/preview', fd); document.getElementById('ml-file').disabled = true; draw(); return;
    }
    const r = await Api.post('/api/hod/mentor-list/apply', { pairs: chosen().map(x => ({ student_id: x.student.id, mentor_id: x.mentor.id })) });
    closeModal(); showToast(`${r.added} given a mentor, ${r.moved} moved, across ${r.mentors} mentor${r.mentors === 1 ? '' : 's'}`, 'success', 5000); Notifs.badges(); done();
  }, err);
}

/** Pick students of the department and give them to one mentor. */
async function hodAssignModal(mentor, done, preselect = []) {
  let r; try { r = await Api.get('/api/hod/students'); } catch (e) { return oErr(e); }
  const picked = new Set(preselect);
  const st = { cls: '', only: 'none', q: '' };
  const classes = [...new Set(r.students.map(s => `${s.year}|${s.section}`))].sort();
  openModal(`<h3>Assign mentees to ${esc(mentor.name)}</h3><p class="muted small">Students who already have a mentor move to ${esc(mentor.name)}, with their unanswered leave requests.</p>
    <div class="hod-filters"><input id="am-q" type="search" placeholder="Search name, roll no, CRN or email" aria-label="Search students" style="flex:1 1 220px"><select id="am-cls" aria-label="Class"><option value="">All classes</option>${classes.map(c => { const [y, s] = c.split('|'); return `<option value="${c}">Year ${y} · ${esc(s)}</option>`; }).join('')}</select>
      <select id="am-only" aria-label="Which students"><option value="none">Without a mentor</option><option value="all">Everyone</option></select><button class="btn btn-secondary btn-sm" id="am-all">Select all shown</button></div>
    <div class="hod-pick" id="am-list"></div><div class="portal-error" id="am-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="am-go">Assign</button></div>`);
  const hay = s => `${s.name} ${s.roll_number} ${s.crn || ''} ${s.urn || ''} ${s.email}`.toLowerCase();
  const shown = () => r.students.filter(s => (!st.cls || `${s.year}|${s.section}` === st.cls) && (st.only === 'all' || !s.mentor || picked.has(s.id)) && (!st.q || hay(s).includes(st.q)));
  const draw = () => {
    const list = shown();
    document.getElementById('am-list').innerHTML = list.length ? list.map(s => `<label class="hod-pick-row"><input type="checkbox" value="${s.id}" ${picked.has(s.id) ? 'checked' : ''}>
      <span><b>${esc(s.name)}</b> <small class="muted">${esc(s.roll_number)} · Y${s.year} ${esc(s.section)}</small></span><small class="muted">${s.mentor ? (s.mentor.id === mentor.id ? 'already theirs' : 'now: ' + esc(s.mentor.name)) : 'no mentor'}</small></label>`).join('')
      : '<p class="muted">No students match.</p>';
    document.querySelectorAll('#am-list input').forEach(i => i.onchange = () => { i.checked ? picked.add(+i.value) : picked.delete(+i.value); count(); });
    count();
  };
  const count = () => { document.getElementById('am-go').textContent = `Assign ${picked.size || ''} student${picked.size === 1 ? '' : 's'}`.replace('  ', ' '); };
  document.getElementById('am-cls').onchange = e => { st.cls = e.target.value; draw(); };
  document.getElementById('am-q').oninput = e => { st.q = e.target.value.trim().toLowerCase(); draw(); };
  document.getElementById('am-only').onchange = e => { st.only = e.target.value; draw(); };
  document.getElementById('am-all').onclick = () => { shown().forEach(s => picked.add(s.id)); draw(); };
  document.getElementById('am-go').onclick = ev => act(ev.target, async () => {
    if (!picked.size) throw new Error('Pick at least one student.');
    const res = await Api.post('/api/hod/mentees', { mentor_id: mentor.id, student_ids: [...picked] });
    closeModal(); showToast(`${res.added} added, ${res.moved} moved to ${mentor.name}`, 'success'); done();
  }, document.getElementById('am-err'));
  draw();
}

/* ---------- students & classes ---------- */
async function hodStudents(body) {
  loading(body);
  let r, staff; try { [r, staff] = await Promise.all([Api.get('/api/hod/students'), Api.get('/api/hod/teachers')]); } catch (e) { return hodErr(body, e); }
  const all = r.students, low = r.min_percent, mentors = staff.filter(s => s.status !== 'suspended');
  const st = TeacherUI.hodStu || (TeacherUI.hodStu = { cls: '', mentor: '' });
  const groups = {};
  all.forEach(s => { const k = `${s.year}|${s.section}`; (groups[k] = groups[k] || []).push(s); });
  const avg = list => { const v = list.map(s => s.attendance).filter(x => x != null); return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length * 10) / 10 : null; };
  body.innerHTML = `<div class="hod-classes">${Object.keys(groups).sort().map(k => { const g = groups[k], [y, sec] = k.split('|'), a = avg(g), no = g.filter(s => !s.mentor).length;
      return `<button class="card hod-class ${st.cls === k ? 'on' : ''}" data-cls="${k}"><b>Year ${y} · ${esc(sec)}</b><span>${g.length} students</span>
        <span class="${a != null && a < low ? 'ex-neg' : ''}">${a == null ? 'No attendance yet' : a + '% attendance'}</span>${no ? `<small class="muted">${no} without a mentor</small>` : '<small class="muted">all have a mentor</small>'}</button>`; }).join('') || empty('🎓', 'No students in this department yet')}</div>
    <div class="hod-filters"><select id="hs-mentor" aria-label="Mentor"><option value="">Any mentor</option><option value="none" ${st.mentor === 'none' ? 'selected' : ''}>Without a mentor</option>
      ${mentors.map(m => `<option value="${m.id}" ${st.mentor === String(m.id) ? 'selected' : ''}>Mentor: ${esc(m.name)}</option>`).join('')}</select>
      ${st.cls ? '<button class="btn btn-secondary btn-sm" id="hs-allcls">Show all classes</button>' : ''}<span class="muted small">Pick a class card to see only that class.</span></div><div id="hs-table"></div>`;
  const rows = all.filter(s => (!st.cls || `${s.year}|${s.section}` === st.cls) && (!st.mentor || (st.mentor === 'none' ? !s.mentor : s.mentor && String(s.mentor.id) === st.mentor)));
  body.querySelectorAll('[data-cls]').forEach(b => b.onclick = () => { st.cls = st.cls === b.dataset.cls ? '' : b.dataset.cls; hodStudents(body); });
  document.getElementById('hs-mentor').onchange = e => { st.mentor = e.target.value; hodStudents(body); };
  const allBtn = document.getElementById('hs-allcls'); if (allBtn) allBtn.onclick = () => { st.cls = ''; hodStudents(body); };
  const pickMentor = () => mentors.length ? `<select id="hs-to" aria-label="Mentor to assign"><option value="">Give the selected to…</option>${mentors.map(m => `<option value="${m.id}">${esc(m.name)} (${m.mentees})</option>`).join('')}</select>` : '';
  const sel = new Set();
  dataTable(document.getElementById('hs-table'), { title: `Students${st.cls ? ' · Year ' + st.cls.replace('|', ' · ') : ''}`, rows, pageSize: 25, toolbar: pickMentor(),
    searchText: s => `${s.name} ${s.roll_number} ${s.crn} ${s.urn} ${s.email} ${s.mentor ? s.mentor.name : ''}`,
    columns: [{ label: '<input type="checkbox" id="hs-allbox" aria-label="Select all on this page">', cell: s => `<input type="checkbox" data-sel="${s.id}" aria-label="Select ${esc(s.name)}" ${sel.has(s.id) ? 'checked' : ''}>` },
      { label: 'Student', cell: s => `<div class="row-who">${Avatar.html(s.id, s.name, s.has_avatar, 32)}<div><strong>${esc(s.name)}</strong><div class="muted">${esc(s.email)}</div></div></div>` },
      { label: 'Roll / CRN / URN', cell: s => `${esc(s.roll_number)}<div class="muted">${esc(s.crn || '—')} · ${esc(s.urn || '—')}</div>` },
      { label: 'Class', cell: s => `Y${s.year} · ${esc(s.section)}${s.subsection ? ' · ' + esc(s.subsection) : ''}${s.semester ? `<div class="muted">Sem ${s.semester}</div>` : ''}` },
      { label: 'Attendance', cell: s => s.attendance == null ? '<span class="muted">—</span>' : `<span class="pct-badge pb-${s.attendance >= low ? 'success' : s.attendance >= low - 15 ? 'warning' : 'danger'}">${s.attendance}%</span>` },
      { label: 'Mentor', cell: s => s.mentor ? esc(s.mentor.name) : pill('No mentor', 'warning') },
      { label: 'Action', cell: s => `<button class="btn btn-secondary btn-sm" data-edit="${s.id}">Correct</button> <button class="btn btn-secondary btn-sm" data-move="${s.id}">Move dept</button>${s.mentor ? ` <button class="btn btn-secondary btn-sm" data-unmentor="${s.id}">Remove mentor</button>` : ''}` }],
    empty: { icon: '🎓', title: 'No students match' },
    onRender: root => {
      Avatar.hydrate(root);
      root.querySelectorAll('[data-sel]').forEach(c => c.onchange = () => c.checked ? sel.add(+c.dataset.sel) : sel.delete(+c.dataset.sel));
      const allbox = root.querySelector('#hs-allbox');
      if (allbox) allbox.onchange = () => root.querySelectorAll('[data-sel]').forEach(c => { c.checked = allbox.checked; c.onchange(); });
      const to = root.querySelector('#hs-to');
      if (to) to.onchange = () => { const m = mentors.find(x => x.id === +to.value); to.value = ''; if (!m) return;
        if (!sel.size) { showToast('Tick the students first, then pick the mentor.', 'warning'); return; }
        hodAssignModal(m, () => hodStudents(body), [...sel]); };
      root.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => hodCorrectModal(all.find(s => s.id === +b.dataset.edit), () => hodStudents(body)));
      root.querySelectorAll('[data-move]').forEach(b => b.onclick = () => hodMoveOutModal(all.find(s => s.id === +b.dataset.move), () => teacherGo('hoddeptchange')));
      root.querySelectorAll('[data-unmentor]').forEach(b => b.onclick = async () => {
        const s = all.find(x => x.id === +b.dataset.unmentor);
        if (!(await uiConfirm(`Remove ${s.name} from ${s.mentor.name}'s mentees?`))) return;
        act(b, async () => { await Api.del('/api/hod/mentees/' + s.id); showToast('Mentor removed', 'success'); hodStudents(body); });
      });
    } });
}

function hodCorrectModal(s, done) {
  const f = (id, label, v, extra = '') => `<div class="portal-field"><label for="hc-${id}">${label}</label><input id="hc-${id}" value="${esc(v ?? '')}" ${extra}></div>`;
  openModal(`<h3>Correct ${esc(s.name)}'s details</h3><p class="muted small">The change is saved in the department's activity log with your reason, and the student and their mentor are told.</p>
    <div class="hod-form">${f('year', 'Year', s.year, 'type="number" min="1" max="6"')}${f('semester', 'Semester', s.semester, 'type="number" min="1" max="8"')}${f('section', 'Section', s.section, 'maxlength="16"')}
      ${f('subsection', 'Group (subsection)', s.subsection, 'maxlength="16"')}${f('roll', 'Roll number', s.roll_number, 'maxlength="32"')}${f('crn', 'CRN', s.crn, 'maxlength="32"')}${f('urn', 'URN', s.urn, 'maxlength="32"')}</div>
    <div class="portal-field"><label for="hc-reason">Reason for the change (required)</label><input id="hc-reason" maxlength="300" placeholder="e.g. Section list from the office"></div>
    <div class="portal-error" id="hc-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="hc-go">Save</button></div>`);
  const v = id => document.getElementById('hc-' + id).value.trim();
  document.getElementById('hc-go').onclick = ev => act(ev.target, async () => {
    if (v('reason').length < 3) throw new Error('Write why the details are being changed.');
    const r = await Api.put('/api/hod/students/' + s.id, { year: +v('year'), semester: v('semester') ? +v('semester') : null, section: v('section'), subsection: v('subsection') || null,
      roll_number: v('roll') || null, crn: v('crn') || null, urn: v('urn') || null, reason: v('reason') });
    closeModal(); showToast(r.changed ? 'Details corrected' : 'Nothing was changed', r.changed ? 'success' : 'info'); done();
  }, document.getElementById('hc-err'));
}

/* ---------- leave approvals ---------- */
async function hodLeaves(body) {
  const status = TeacherUI.hodLeave || 'waiting';
  body.innerHTML = `<div class="seg hod-tabs">${[['waiting', 'Waiting for you'], ['all', 'All'], ['approved', 'Approved'], ['declined', 'Declined']].map(([k, l]) => `<button data-s="${k}" class="${k === status ? 'on' : ''}">${l}</button>`).join('')}</div><div id="hl-body"></div>`;
  body.querySelectorAll('[data-s]').forEach(b => b.onclick = () => { TeacherUI.hodLeave = b.dataset.s; hodLeaves(body); });
  const host = document.getElementById('hl-body'); loading(host);
  let r; try { r = await Api.get('/api/hod/leaves?status=' + status); } catch (e) { return hodErr(host, e); }
  host.innerHTML = `<p class="muted small">Mentors approve leaves of up to ${r.mentor_max_days} day${r.mentor_max_days === 1 ? '' : 's'} themselves. Longer leaves come here once the mentor has verified them, and so do leaves a mentor has not answered in ${r.escalate_days} days.</p><div id="hl-table"></div>`;
  dataTable(document.getElementById('hl-table'), { title: 'Leave requests in the department', rows: r.items, searchText: l => `${l.student.name} ${l.kind} ${l.status} ${l.mentor}`,
    columns: [{ label: 'Student', cell: l => `<div class="row-who">${Avatar.html(l.student.id, l.student.name, l.student.has_avatar, 34)}<div><strong>${esc(l.student.name)}</strong><div class="muted">Y${l.student.year} · ${esc(l.student.section)}</div></div></div>` },
      { label: 'Type', cell: l => esc(l.kind) }, { label: 'Dates', cell: l => `${fmtDShort(l.from_date)}${l.to_date !== l.from_date ? ' – ' + fmtDShort(l.to_date) : ''}<div class="muted">${l.days} day${l.days === 1 ? '' : 's'}</div>` },
      { label: 'Reason', cell: l => esc(l.reason || '—') }, { label: 'Documents', cell: l => leaveFilesHtml(l) },
      { label: 'Mentor', cell: l => `${esc(l.mentor || '—')}${l.mentor_note ? `<div class="muted">“${esc(l.mentor_note)}”</div>` : ''}` },
      { label: 'Status', cell: l => l.escalated ? pill('Mentor has not answered', 'danger') : pill(...LEAVE_PILL[l.status]) },
      { label: 'Action', cell: l => l.can_decide ? `<button class="icon-btn ok" data-ok="${l.id}" aria-label="Approve leave for ${esc(l.student.name)}">✓</button> <button class="icon-btn no" data-no="${l.id}" aria-label="Decline leave for ${esc(l.student.name)}">✕</button>` : esc(l.decision_note || '') }],
    empty: status === 'waiting' ? { icon: '✅', title: 'Nothing is waiting for you', hint: 'Leaves verified by mentors show up here.' } : { icon: '🌴', title: 'No leave requests' },
    onRender: root => { Avatar.hydrate(root); bindLeaveFiles(root); root.querySelectorAll('[data-ok],[data-no]').forEach(b => b.onclick = () => {
      const approve = !!b.dataset.ok, id = b.dataset.ok || b.dataset.no;
      openModal(`<h3>${approve ? 'Approve' : 'Decline'} leave</h3><div class="portal-field"><label for="hl-note">Note for the student (optional)</label><input id="hl-note" maxlength="300"></div>
        ${leaveFileField('hl-files', 'Attach a document to your answer (optional), e.g. a signed approval')}
        <div class="portal-error" id="hl-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="hl-go">${approve ? 'Approve' : 'Decline'}</button></div>`);
      document.getElementById('hl-go').onclick = ev => act(ev.target, async () => { await Api.post(`/api/hod/leaves/${id}/decide`, { approve, note: document.getElementById('hl-note').value });
        await uploadLeaveFiles(id, document.getElementById('hl-files')).catch(e => showToast('Answer saved, but the document was not added: ' + e.message, 'warning', 8000));
        closeModal(); showToast(approve ? 'Leave approved' : 'Leave declined', 'success'); Notifs.badges(); hodLeaves(body); }, document.getElementById('hl-err'));
    }); } });
}

/* ---------- notices & documents ---------- */
async function hodNotices(body) {
  const tab = TeacherUI.hodNote === 'docs' ? 'docs' : 'notice';
  body.innerHTML = `<div class="seg hod-tabs">${[['notice', '📣 Send a notice'], ['docs', '📁 Documents']].map(([k, l]) => `<button data-n="${k}" class="${k === tab ? 'on' : ''}">${l}</button>`).join('')}</div><div id="hn-body"></div>`;
  body.querySelectorAll('[data-n]').forEach(b => b.onclick = () => { TeacherUI.hodNote = b.dataset.n; hodNotices(body); });
  const host = document.getElementById('hn-body');
  if (tab === 'docs') return deptDocs(host);
  loading(host);
  let sent; try { sent = await Api.get('/api/hod/notices'); } catch (e) { return hodErr(host, e); }
  const dept = esc(Portal.user.hod_of);
  host.innerHTML = `<div class="ss-grid"><div class="card ss-card"><h3>Send a notice</h3>
      <div class="portal-field"><label for="hn-to">Send to</label><div class="hn-to"><select id="hn-to"><option value="teachers">Teachers of ${dept}</option><option value="students">Students of ${dept}</option><option value="both">Teachers and students of ${dept}</option></select>
        <span id="hn-stud" hidden><select id="hn-year" aria-label="Year"><option value="">All years</option>${[1, 2, 3, 4].map(y => `<option value="${y}">Year ${y}</option>`).join('')}</select>
        <input id="hn-sec" placeholder="Section (optional)" maxlength="16" aria-label="Section" style="width:150px"></span></div></div>
      <div class="portal-field"><label for="hn-title">Title</label><input id="hn-title" maxlength="200"></div>
      <div class="portal-field"><label for="hn-text">Message</label><textarea id="hn-text" rows="5" maxlength="20000"></textarea></div>
      <div class="hod-filters"><select id="hn-pri" aria-label="Priority"><option value="normal">Normal</option><option value="important">Important</option><option value="urgent">Urgent</option></select>
        <label class="small" id="hn-ackrow"><input type="checkbox" id="hn-ack"> Ask teachers to confirm they read it</label></div>
      <div class="portal-field"><label for="hn-files">Files (up to 5: PDF, Word, Excel, images)</label><input type="file" id="hn-files" multiple accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.pptx,.jpg,.jpeg,.png"></div>
      <p class="muted small">Teachers find it under Staff Notices, students on their Notice Board. Both get a notification, and you can see who has opened it.</p>
      <div class="portal-error" id="hn-err" role="alert"></div><button class="btn btn-primary" id="hn-go">Send</button></div>
    <div class="card ss-card"><h3>Sent</h3>${sent.length ? sent.map(n => `<div class="o-act"><div><b>${esc(n.title)}</b> ${n.priority !== 'normal' ? `<span class="chip chip-${n.priority === 'urgent' ? 'danger' : 'warning'}">${n.priority}</span>` : ''}
        <span class="chip chip-${n.kind === 'students' ? 'primary' : 'neutral'}">${esc(n.to)}</span><br>
        <small class="muted">${n.read} of ${n.sent} seen${n.requires_ack ? ` · ${n.acked} confirmed` : ''}${n.files.length ? ` · 📎 ${n.files.length}` : ''}</small>
        <div class="seen-bar" style="margin-top:4px"><i style="width:${n.sent ? Math.round(100 * n.read / n.sent) : 0}%"></i></div></div>
        <div><small class="muted">${esc(oWhen(n.created_at))}</small><br><button class="ex-link" data-seen="${n.kind}|${n.id}">Who has seen it</button> · <button class="ex-link" data-del="${n.kind}|${n.id}">Withdraw</button></div></div>`).join('')
      : '<p class="muted">Nothing sent yet.</p>'}</div></div>`;
  const to = document.getElementById('hn-to'), sync = () => { document.getElementById('hn-stud').hidden = to.value === 'teachers'; document.getElementById('hn-ackrow').hidden = to.value === 'students'; };
  to.onchange = sync; sync();
  document.getElementById('hn-go').onclick = ev => act(ev.target, async () => {
    const fd = new FormData(), title = document.getElementById('hn-title').value.trim(), text = document.getElementById('hn-text').value;
    if (!title) throw new Error('Give the notice a title.');
    if (to.value !== 'teachers' && !text.trim()) throw new Error('Write a message for the students.');
    fd.append('title', title); fd.append('body', text); fd.append('priority', document.getElementById('hn-pri').value); fd.append('to', to.value);
    fd.append('requires_ack', document.getElementById('hn-ack').checked);
    const y = document.getElementById('hn-year').value, sec = document.getElementById('hn-sec').value.trim();
    if (to.value !== 'teachers') { if (y) fd.append('year', y); if (sec) fd.append('section', sec); }
    [...document.getElementById('hn-files').files].forEach(f => fd.append('files', f));
    const r = await Api.post('/api/hod/notices', fd);
    showToast(`Sent to ${[r.teachers ? `${r.teachers} teacher${r.teachers === 1 ? '' : 's'}` : '', r.students ? `${r.students} student${r.students === 1 ? '' : 's'}` : ''].filter(Boolean).join(' and ')}`, 'success'); hodNotices(body);
  }, document.getElementById('hn-err'));
  host.querySelectorAll('[data-seen]').forEach(b => b.onclick = () => act(b, async () => {
    const [kind, id] = b.dataset.seen.split('|');
    seenModal(await Api.get(kind === 'students' ? `/api/announcements/${id}/recipients` : `/api/hod/notices/${id}/recipients`));
  }));
  host.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { const [kind, id] = b.dataset.del.split('|');
    if (await uiConfirm('Withdraw this notice? Nobody will see it any more.')) act(b, async () => { await Api.del(`/api/hod/notices/${id}?kind=${kind}`); hodNotices(body); }); });
}

/** The department's document library: every teacher of the department can open it; the HOD adds and removes files. */
async function deptDocs(body) {
  loading(body);
  let r; try { r = await Api.get('/api/dept-docs'); } catch (e) { return hodErr(body, e); }
  const icon = n => /\.pdf$/i.test(n) ? '📕' : /\.(xlsx?|csv)$/i.test(n) ? '📗' : /\.(docx?)$/i.test(n) ? '📘' : /\.(png|jpe?g)$/i.test(n) ? '🖼️' : '📄';
  body.innerHTML = `${r.can_manage ? `<div class="card ss-card"><h3>Add a document</h3><div class="hod-filters"><input id="dd-title" placeholder="Title" maxlength="200" aria-label="Title">
      <select id="dd-cat" aria-label="Category">${r.categories.map(c => `<option>${c}</option>`).join('')}</select><input type="file" id="dd-file" aria-label="File"><button class="btn btn-primary btn-sm" id="dd-go">Upload</button></div>
      <div class="portal-error" id="dd-err" role="alert"></div></div>` : ''}<div id="dd-table"></div>`;
  dataTable(document.getElementById('dd-table'), { title: `${esc(r.department)} documents`, rows: r.items, searchText: d => `${d.title} ${d.category} ${d.name}`,
    columns: [{ label: 'Document', cell: d => `<button class="ex-link" data-open="${d.id}">${icon(d.name)} <b>${esc(d.title)}</b></button><div class="muted">${esc(d.name)} · ${fmtSize(d.size)}</div>` },
      { label: 'Category', cell: d => pill(d.category, 'primary') }, { label: 'Added', cell: d => `${esc(oWhen(d.created_at))}<div class="muted">${esc(d.by)}</div>` },
      { label: '', cell: d => r.can_manage ? `<button class="btn btn-secondary btn-sm" data-rm="${d.id}">Remove</button>` : '' }],
    empty: { icon: '📁', title: 'No documents yet', hint: r.can_manage ? 'Upload circulars, syllabi, forms and minutes for your teachers.' : 'Your HOD shares department documents here.' },
    onRender: root => {
      root.querySelectorAll('[data-open]').forEach(b => b.onclick = () => { const d = r.items.find(x => x.id === +b.dataset.open); openFile(`/api/dept-docs/${d.id}/file`, d.name); });
      root.querySelectorAll('[data-rm]').forEach(b => b.onclick = async () => { if (await uiConfirm('Remove this document for everyone?')) act(b, async () => { await Api.del('/api/hod/documents/' + b.dataset.rm); deptDocs(body); }); });
    } });
  const go = document.getElementById('dd-go');
  if (go) go.onclick = ev => act(ev.target, async () => {
    const f = document.getElementById('dd-file').files[0], title = document.getElementById('dd-title').value.trim() || (f && f.name.replace(/\.[^.]+$/, ''));
    if (!f) throw new Error('Choose a file.');
    const fd = new FormData(); fd.append('title', title); fd.append('category', document.getElementById('dd-cat').value); fd.append('file', f);
    await Api.post('/api/hod/documents', fd); showToast('Document added', 'success'); deptDocs(body);
  }, document.getElementById('dd-err'));
}
