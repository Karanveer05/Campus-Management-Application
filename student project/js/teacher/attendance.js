/* ====== TEACHER PANEL: attendance (mark / import / low list) ====== */

const AM_STATES = [['present', 'Present'], ['absent', 'Absent'], ['late', 'Late'], ['halfday', 'Half day']];

function teacherAttendance(body) {
  body.innerHTML = `<div class="tabs" id="at-tabs">
      <button class="tab-btn active" data-m="mark">Take attendance</button>
      <button class="tab-btn" data-m="import">Import file</button>
      <button class="tab-btn" data-m="low">Low attendance</button></div><div id="at-body"></div>`;
  const go = m => {
    document.querySelectorAll('#at-tabs .tab-btn').forEach(b => b.classList.toggle('active', b.dataset.m === m));
    ({ mark: attendanceMark, import: attendanceImport, low: attendanceLow })[m](document.getElementById('at-body'));
  };
  document.querySelectorAll('#at-tabs .tab-btn').forEach(b => b.onclick = () => go(b.dataset.m));
  go('mark');
}

function attendanceMark(el) {
  const today = new Date().toISOString().slice(0, 10);
  el.innerHTML = `<div class="card form-card"><h3>Take attendance for a class</h3>
    <div class="portal-grid"><div class="portal-field"><label for="am-subject">Subject *</label><input id="am-subject" list="as-subjects2" maxlength="120"></div>
    <div class="portal-field"><label for="am-date">Date</label><input id="am-date" type="date" value="${today}" max="${today}"></div></div>
    <datalist id="as-subjects2">${(Portal.user.teacher.subjects || []).map(s => `<option value="${esc(s)}">`).join('')}</datalist>
    ${audienceHtml('am')}
    <button class="btn btn-secondary" id="am-load">Load class list</button>
    <div id="am-roster"></div></div>`;
  bindAudiencePreview('am');
  document.getElementById('am-load').onclick = ev => act(ev.target, async () => {
    const aud = readAudience('am');
    if (!Object.keys(aud).length) throw new ApiError(0, 'Choose a class first (year / branch / section)');
    const roster = await Api.post('/api/attendance/mark/roster', aud);
    const box = document.getElementById('am-roster');
    if (!roster.length) { box.innerHTML = empty('🙈', 'No students match'); return; }
    box.innerHTML = `<div class="toolbar"><strong>${roster.length} students</strong>
      <button class="btn btn-secondary btn-sm" id="am-all">All present</button><button class="btn btn-secondary btn-sm" id="am-none">All absent</button>
      <span class="muted" id="am-count"></span></div>
      <div class="roster">${roster.map(s => `<div class="roster-row"><span>${esc(s.name)}</span><span class="muted">${esc(s.urn || s.roll_number)}</span>
        <div class="am-st att-pick" data-id="${s.id}" role="radiogroup" aria-label="Status for ${esc(s.name)}">${AM_STATES.map(([v, label], i) =>
          `<label class="ap-${v}"><input type="radio" name="am-${s.id}" value="${v}" ${i === 0 ? 'checked' : ''}><span>${label}</span></label>`).join('')}</div></div>`).join('')}</div>
      <div class="portal-error" id="am-err" role="alert"></div><button class="btn btn-primary" id="am-save">Save attendance</button>`;
    // each student: one of four buttons (radio buttons underneath, so the keyboard and screen readers treat them as one choice)
    const sel = () => [...box.querySelectorAll('.am-st')].map(g => ({ dataset: g.dataset, get value() { return g.querySelector('input:checked')?.value; }, set value(v) { const r = g.querySelector(`input[value="${v}"]`); if (r) r.checked = true; } }));
    const count = () => {
      const n = k => sel().filter(x => x.value === k).length;
      document.getElementById('am-count').textContent = `${n('present')} present · ${n('absent')} absent · ${n('late')} late · ${n('halfday')} half day`;
    };
    box.addEventListener('change', count); count();
    document.getElementById('am-all').onclick = () => { sel().forEach(x => x.value = 'present'); count(); };
    document.getElementById('am-none').onclick = () => { sel().forEach(x => x.value = 'absent'); count(); };
    document.getElementById('am-save').onclick = e2 => {
      const subject = document.getElementById('am-subject').value.trim();
      if (!subject) return void (document.getElementById('am-err').textContent = 'Enter the subject');
      const ids = k => sel().filter(x => x.value === k).map(x => +x.dataset.id);
      act(e2.target, async () => {
        const r = await Api.post('/api/attendance/mark', { subject, on_date: document.getElementById('am-date').value, audience: aud,
          present_student_ids: ids('present'), late_student_ids: ids('late'), halfday_student_ids: ids('halfday') });
        showToast(`Saved: ${r.present} present, ${r.absent} absent` + (r.late ? `, ${r.late} late` : '') + (r.halfday ? `, ${r.halfday} half day` : ''), 'success'); box.innerHTML = '';
      }, document.getElementById('am-err'));
    };
  });
}

const IMPORT_FIELDS = { roll: 'Roll No', name: 'Name', crn: 'CRN', urn: 'URN', attended: 'Attended', total: 'Total', percent: 'Percentage' };

function attendanceImport(el) {
  el.innerHTML = `<div class="card form-card"><h3>Import an attendance sheet</h3>
    <p class="muted">CSV or Excel (.xlsx). Columns are recognised by their headings, and you can correct them before anything is saved.</p>
    <div class="portal-grid"><div class="portal-field"><label for="ai-subject">Subject *</label><input id="ai-subject" maxlength="120"></div>
    <div class="portal-field"><label for="ai-file">File *</label><input id="ai-file" type="file" accept=".csv,.xlsx"></div></div>
    <details><summary>Only match students in a class (optional, avoids duplicate roll numbers)</summary>${audienceHtml('ai')}</details>
    <div class="portal-error" id="ai-err" role="alert"></div>
    <button class="btn btn-primary" id="ai-go">Read file</button><div id="ai-result"></div></div>`;
  bindAudiencePreview('ai');
  let mapping = null;
  const run = ev => act(ev?.target, async () => {
    const f = document.getElementById('ai-file').files[0];
    if (!f) throw new ApiError(0, 'Choose a file first');
    const fd = new FormData(); fd.append('file', f);
    if (mapping) fd.append('mapping', JSON.stringify(mapping));
    const aud = readAudience('ai'); if (Object.keys(aud).length) fd.append('audience', JSON.stringify(aud));
    renderImportPreview(await Api.post('/api/attendance/import/preview', fd), m => { mapping = m; run(); });
  }, document.getElementById('ai-err'));
  document.getElementById('ai-go').onclick = run;
}

function renderImportPreview(p, remap) {
  const box = document.getElementById('ai-result');
  const opts = sel => `<option value="">— ignore —</option>${p.header.map((h, i) => `<option value="${i}" ${sel === i ? 'selected' : ''}>${esc(h || 'Column ' + (i + 1))}</option>`).join('')}`;
  box.innerHTML = `
    <h4>Column mapping <small class="muted">(check these are right)</small></h4>
    <div class="portal-grid map-grid">${Object.entries(IMPORT_FIELDS).map(([k, l]) => `<div class="portal-field"><label>${l}</label><select data-map="${k}">${opts(p.mapping[k])}</select></div>`).join('')}</div>
    <button class="btn btn-secondary btn-sm" id="ai-remap">Apply mapping</button>
    <p class="summary"><strong>${p.summary.ok}</strong> ready · <strong class="${p.summary.problems ? 'text-danger' : ''}">${p.summary.problems}</strong> need attention${p.truncated ? ' · only the first 2000 rows were read' : ''}</p>
    <div class="table-wrap"><table class="data"><thead><tr><th>Use</th><th>Row</th><th>Student</th><th>Attended</th><th>Total</th><th>Notes</th></tr></thead><tbody>
    ${p.rows.map((r, i) => `<tr class="${r.ok ? '' : 'bad'}"><td><input type="checkbox" data-use="${i}" ${r.ok ? 'checked' : 'disabled'}></td><td>${r.row}</td>
      <td>${r.student ? `<strong>${esc(r.student.name)}</strong><div class="muted">${esc(r.student.branch)} ${r.student.year} ${esc(r.student.section)}</div>` : `<span class="muted">${esc(r.name || r.urn || r.roll || r.crn || '(blank)')}</span>`}</td>
      <td><input type="number" class="num" min="0" data-att="${i}" value="${r.attended ?? ''}" ${r.student ? '' : 'disabled'}></td>
      <td><input type="number" class="num" min="0" data-tot="${i}" value="${r.total ?? ''}" ${r.student ? '' : 'disabled'}></td>
      <td class="text-danger">${esc(r.issues.join('; '))}</td></tr>`).join('')}</tbody></table></div>
    <div class="portal-error" id="ai-err2" role="alert"></div>
    <button class="btn btn-primary" id="ai-save">Save selected rows</button>`;
  document.getElementById('ai-remap').onclick = () => {
    const m = {}; box.querySelectorAll('[data-map]').forEach(s => { if (s.value !== '') m[s.dataset.map] = +s.value; }); remap(m);
  };
  // a row with a matched student but bad numbers can be fixed by hand, then ticked
  box.querySelectorAll('[data-att],[data-tot]').forEach(inp => inp.addEventListener('input', () => {
    const i = inp.dataset.att ?? inp.dataset.tot, a = box.querySelector(`[data-att="${i}"]`).value, t = box.querySelector(`[data-tot="${i}"]`).value;
    const chk = box.querySelector(`[data-use="${i}"]`);
    chk.disabled = !(a !== '' && t !== '' && +a <= +t); if (chk.disabled) chk.checked = false;
  }));
  document.getElementById('ai-save').onclick = ev => {
    const rows = [];
    box.querySelectorAll('[data-use]:checked').forEach(c => { const i = +c.dataset.use;
      rows.push({ student_id: p.rows[i].student.id, attended: +box.querySelector(`[data-att="${i}"]`).value, total: +box.querySelector(`[data-tot="${i}"]`).value }); });
    const subject = document.getElementById('ai-subject').value.trim(), err = document.getElementById('ai-err2');
    if (!subject) return void (err.textContent = 'Enter the subject at the top of the form');
    if (!rows.length) return void (err.textContent = 'No rows are selected');
    act(ev.target, async () => {
      const r = await Api.post('/api/attendance/import/commit', { subject, rows });
      showToast(`Attendance saved for ${r.saved} students`, 'success'); box.innerHTML = empty('✅', `Saved ${r.saved} records`);
    }, err);
  };
}

async function attendanceLow(el) {
  el.innerHTML = `<div class="toolbar"><label>Below <input id="al-th" type="number" min="1" max="100" value="75" class="num">%</label>
    <button class="btn btn-secondary btn-sm" id="al-go">Refresh</button></div><div id="al-list"></div>`;
  const load = async () => {
    const box = document.getElementById('al-list'); loading(box);
    try {
      const rows = await Api.get('/api/attendance/low?threshold=' + (+document.getElementById('al-th').value || 75));
      dataTable(box, { title: 'Students below the threshold', rows, searchText: r => `${r.name} ${r.urn} ${r.subject}`,
        columns: [{ label: 'Student', cell: r => `<strong>${esc(r.name)}</strong><div class="muted">URN ${esc(r.urn || '-')}</div>` },
          { label: 'Class', cell: r => `${esc(r.branch)} ${r.year} ${esc(r.section)}` }, { label: 'Subject', cell: r => esc(r.subject) },
          { label: 'Attended', cell: r => `${r.attended}/${r.total}` }, { label: 'Attendance', cell: r => pill(r.percent + '%', 'danger') }],
        empty: { icon: '🎉', title: 'No students below the threshold' } });
    } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  };
  document.getElementById('al-go').onclick = load; load();
}
