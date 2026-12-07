/* ====== OWNER PANEL: upload the teacher list or the HOD list (preview, fix, confirm, logins) ====== */

const OI = { view: 'start', kind: 'teachers', preview: null, result: null, opts: { order: 'dept_name', id_source: 'generate', create_departments: true }, off: new Set(), f: { q: '', show: 'all', dept: '' } };
const OI_STATUS = { preview: ['Waiting for you', 'warning'], applying: ['Being applied…', 'info'], applied: ['Applied', 'success'], discarded: ['Discarded', 'neutral'] };
const OI_SHOW = 300;                                                              // rows drawn at once (a list of 50,000 is searched and filtered, not drawn whole)

/** A note above a long table: only the first rows are drawn, the rest are reached by search / filters or the download. */
const oiMore = (list, cols) => list.length > OI_SHOW ? `<tr><td colspan="${cols}" class="muted small">Showing the first ${OI_SHOW} of ${list.length.toLocaleString('en-IN')}. Use the search and filters to find others; the download has all of them.</td></tr>` : '';

/** Apply an upload: small lists answer at once; a big one runs in the background and this shows its progress until it is done. */
async function oiApply(id, payload, btn) {
  const r = await Api.post(`/api/owner/staff-import/${id}/apply`, payload);
  if (!r.background) return r;
  const bar = document.createElement('div'); bar.className = 'o-progress'; bar.setAttribute('role', 'progressbar');
  bar.innerHTML = '<div class="o-progress-text">Creating accounts…</div><div class="ex-prog"><i style="width:0%"></i></div>';
  (btn?.closest('.o-applybar') || document.getElementById('teacher-body') || document.body).after(bar);
  try {
    for (;;) {
      await new Promise(res => setTimeout(res, 1000));
      const p = await Api.get(`/api/owner/staff-import/${id}/progress`);
      const pct = p.total ? Math.round(100 * p.done / p.total) : 0;
      bar.querySelector('i').style.width = pct + '%'; bar.setAttribute('aria-valuenow', pct);
      bar.querySelector('.o-progress-text').textContent = `Creating accounts… ${p.done.toLocaleString('en-IN')} of ${p.total.toLocaleString('en-IN')} (${pct}%). You can keep this page open; it finishes on the server.`;
      if (p.finished) { if (p.error) throw new Error(p.error); return p.result; }
    }
  } finally { bar.remove(); }
}

function ownerImport(body) {
  if (OI.view === 'preview' && OI.preview) return oiPreview(body);
  if (OI.view === 'result' && OI.result) return oiResult(body);
  return oiStart(body);
}

async function oiStart(body) {
  let hist = { items: [] }; try { hist = await Api.get('/api/owner/staff-import'); } catch (e) { /* the upload still works */ }
  const S = OI.kind === 'students';
  body.innerHTML = `<div class="card ss-card"><h3>Upload a teacher, HOD or student list</h3><p class="muted">First choose which list it is, then pick the file: an Excel (.xlsx), CSV or PDF with a row for each person. ${S
      ? 'Useful columns: <b>Name, URN, Branch, Year, Section</b>, and optionally CRN, Roll no., Group, Semester, Email, Phone.'
      : 'Useful columns: <b>Name, Email, Department</b>, and optionally Phone, Designation, Qualification, Subjects, Date of joining, Employee ID.'} You see a preview first and nothing is created until you confirm.</p>
      <div class="gp-chips" role="group" aria-label="Which list"><button type="button" class="ss-daychip ${OI.kind === 'teachers' ? 'on' : ''}" data-kind="teachers">👩‍🏫 Teacher list</button><button type="button" class="ss-daychip ${OI.kind === 'hods' ? 'on' : ''}" data-kind="hods">🎖️ HOD list</button><button type="button" class="ss-daychip ${S ? 'on' : ''}" data-kind="students">🎓 Student list</button></div>
      <p class="muted small" id="oi-hint">${S ? 'Every student gets an account with a temporary password and signs in with their <b>URN</b> (or email), choosing their own password the first time. Students already in the system are updated (year, section, group…), not made twice.'
        : OI.kind === 'hods' ? 'Everyone in this list becomes the HOD of the department named in their row. A person already in the system keeps their staff ID.' : 'A teacher who is also a HOD can be in both lists: they get one account and one staff ID. Add a Role column saying “HOD” to mark them in the same file.'}</p>
      <div class="o-drop" id="oi-drop"><input type="file" id="oi-file" aria-label="Staff list file" accept=".xlsx,.csv,.pdf" /><p class="muted small">PDF lists are read as best as possible, so check the preview carefully. For an old .xls file, open it and save it as .xlsx first.</p></div>
      <div class="portal-error" id="oi-err" role="alert"></div><button class="btn btn-primary" id="oi-go">Read the file and show a preview</button></div>
    <div class="card ss-card"><h3>Earlier uploads</h3>${hist.items.length ? `<div class="table-wrap"><table class="ss-table"><thead><tr><th>File</th><th>List</th><th>Uploaded</th><th>Result</th><th></th></tr></thead><tbody>${hist.items.map(h => { const a = (h.summary || {}).applied;
      return `<tr><td>${esc(h.filename)}</td><td>${h.kind === 'hods' ? 'HODs' : h.kind === 'students' ? 'Students' : 'Teachers'}</td><td>${esc(oWhen(h.created_at))}</td><td>${pill(...OI_STATUS[h.status])} ${a ? `<small class="muted">${a.created} new, ${a.updated} updated${a.hods ? ', ' + a.hods + ' HODs' : ''}</small>` : ''}</td>
        <td class="o-acts">${h.status === 'preview' ? `<button class="btn btn-secondary btn-sm" data-resume="${h.id}">Continue</button>` : ''}${h.status === 'applied' && a && a.created ? `<button class="btn btn-secondary btn-sm" data-logins="${h.id}">🔑 Logins</button>` : ''}<button class="ex-link" data-orig="${h.id}|${esc(h.filename)}">Original file</button></td></tr>`; }).join('')}</tbody></table></div>` : '<p class="muted">No uploads yet.</p>'}</div>`;
  body.querySelectorAll('[data-logins]').forEach(b => b.onclick = () => act(b, async () => oiLoginsModal(await Api.get(`/api/owner/staff-import/${b.dataset.logins}/logins`))));
  body.querySelectorAll('[data-kind]').forEach(b => b.onclick = () => { OI.kind = b.dataset.kind; oiStart(body); });
  body.querySelectorAll('[data-orig]').forEach(b => b.onclick = () => { const [id, name] = b.dataset.orig.split('|'); openFile(`/api/owner/staff-import/${id}/file`, name); });
  body.querySelectorAll('[data-resume]').forEach(b => b.onclick = async () => { try { const d = await Api.get('/api/owner/staff-import/' + b.dataset.resume); OI.preview = { ...d, columns: {}, warnings: [] }; OI.off = new Set(d.rows.filter(r => r.problems.length).map(r => r.n)); OI.view = 'preview'; ownerImport(body); } catch (e) { oErr(e); } });
  document.getElementById('oi-go').onclick = ev => act(ev.target, async () => {
    const file = document.getElementById('oi-file').files[0]; if (!file) throw new Error('Choose a file first.');
    const fd = new FormData(); fd.append('file', file); fd.append('kind', OI.kind);
    OI.preview = await Api.post('/api/owner/staff-import', fd); OI.off = new Set(OI.preview.rows.filter(r => r.problems.length).map(r => r.n)); OI.f = { q: '', show: 'all', dept: '' }; OI.view = 'preview'; ownerImport(body);
  }, document.getElementById('oi-err'));
}

function oiPreview(body) {
  if (OI.preview.kind === 'students') return oiStudentPreview(body);
  const p = OI.preview, rows = p.rows, ok = r => !r.problems.length;
  const picked = () => rows.filter(r => !OI.off.has(r.n) && ok(r));
  const count = () => { const x = picked(); return { n: x.length, create: x.filter(r => r.action === 'create').length, update: x.filter(r => r.action === 'update').length, hods: x.filter(r => r.role !== 'teacher').length }; };
  const newDepts = [...new Set(picked().filter(r => r.new_department).map(r => r.new_department.code))];
  body.innerHTML = `<div class="tf-head"><button class="btn btn-secondary btn-sm" id="oi-back">‹ Start again</button><h2>${esc(p.filename)}</h2>${pill(p.kind === 'hods' ? 'HOD list' : 'Teacher list', 'info')}</div>
    ${p.warnings.map(w => `<p class="gp-note warn">${esc(w)}</p>`).join('')}
    ${Object.keys(p.columns || {}).length ? `<p class="muted small">Columns I understood: ${Object.entries(p.columns).map(([k, v]) => `<b>${esc(k)}</b> ← “${esc(v)}”`).join(' · ')}</p>` : ''}
    <div class="card ss-card"><h3>How should the staff IDs be given?</h3>
      <p class="muted small">Each new person gets an ID like <b>CSE-001</b> (department code and a running number). Someone already in the system, or on both lists, keeps their ID.</p>
      <div class="o-form"><label class="grow">Number the new people in this order<select id="oa-order">${Object.entries(p.id_orders).map(([k, v]) => `<option value="${k}" ${OI.opts.order === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></label>
        <label class="grow">IDs<select id="oa-src"><option value="generate" ${OI.opts.id_source === 'generate' ? 'selected' : ''}>Make every ID for me</option><option value="file" ${OI.opts.id_source === 'file' ? 'selected' : ''}>Use the Employee ID column where there is one</option></select></label></div>
      <label class="check-row"><input type="checkbox" id="oa-newdept" ${OI.opts.create_departments ? 'checked' : ''} /> Create departments the file names that are not on my list yet${newDepts.length ? ` (<b>${esc(newDepts.join(', '))}</b>)` : ''}</label></div>
    <div class="card ss-card"><div class="tf-filters"><input id="oq" type="search" placeholder="Search the rows" value="${esc(OI.f.q)}" />
      <select id="oshow">${[['all', 'All rows'], ['problems', 'Only rows with problems'], ['create', 'New people'], ['update', 'People already in the system'], ['hod', 'HODs']].map(([v, l]) => `<option value="${v}" ${OI.f.show === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
      <select id="odept"><option value="">All departments</option>${[...new Set(rows.map(r => r.dept_code || (r.new_department && r.new_department.code) || r.department_text).filter(Boolean))].sort().map(d => `<option ${OI.f.dept === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}</select></div>
      <div class="table-wrap"><table class="ss-table o-prev"><thead><tr><th><input type="checkbox" id="oall" aria-label="Select all" /></th><th>Row</th><th>Name</th><th>Email</th><th>Department</th><th>Role</th><th>What happens</th></tr></thead><tbody id="obody"></tbody></table></div></div>
    <div class="o-applybar"><span id="osum"></span><button class="btn btn-secondary" id="oi-discard">Discard</button><button class="btn btn-primary" id="oi-apply">Create the accounts</button></div><div class="portal-error" id="oi-err" role="alert"></div>`;
  const draw = () => {
    const f = OI.f, q = f.q.toLowerCase();
    const vis = rows.filter(r => (!q || `${r.name} ${r.email} ${r.department_text} ${r.designation}`.toLowerCase().includes(q)) && (f.show === 'all' || (f.show === 'problems' ? !ok(r) : f.show === 'hod' ? r.role !== 'teacher' : r.action === f.show)) &&
      (!f.dept || [r.dept_code, r.new_department && r.new_department.code, r.department_text].includes(f.dept)));
    document.getElementById('obody').innerHTML = oiMore(vis, 7) + vis.slice(0, OI_SHOW).map(r => `<tr class="${ok(r) ? '' : 'o-bad'}"><td><input type="checkbox" data-row="${r.n}" ${ok(r) ? '' : 'disabled'} ${OI.off.has(r.n) || !ok(r) ? '' : 'checked'} /></td><td>${r.n}</td><td><b>${esc(r.name || '—')}</b><br><small class="muted">${esc(r.designation || '')}</small></td><td>${esc(r.email || '—')}</td>
      <td>${r.dept_code ? esc(r.dept_code) : r.new_department ? `<span class="chip chip-warning">new: ${esc(r.new_department.code)}</span> <small class="muted">${esc(r.department_text)}</small>` : '<span class="o-nohod">missing</span>'}</td>
      <td>${r.role === 'hod' ? '<span class="chip chip-info">HOD</span>' : r.role === 'both' ? '<span class="chip chip-info">HOD</span> + teacher' : 'Teacher'}</td>
      <td>${r.problems.length ? r.problems.map(x => `<span class="o-prob">⚠ ${esc(x)}</span>`).join('<br>') : r.action === 'create' ? '<span class="chip chip-success">New account</span>' : `<span class="chip chip-neutral">Already ${esc(r.staff_id)}</span>${Object.keys(r.changes).length ? '<br><small class="muted">' + Object.entries(r.changes).map(([k, [a, b]]) => `${esc(k)}: ${esc(a || '—')} → ${esc(b)}`).join('<br>') + '</small>' : '<br><small class="muted">no changes</small>'}`}</td></tr>`).join('') || '<tr><td colspan="7" class="muted">No rows match.</td></tr>';
    document.querySelectorAll('[data-row]').forEach(c => c.onchange = () => { c.checked ? OI.off.delete(+c.dataset.row) : OI.off.add(+c.dataset.row); sum(); });
    sum();
  };
  const sum = () => { const c = count(); document.getElementById('osum').innerHTML = `<b>${c.n}</b> of ${rows.length} rows will be applied: ${c.create} new, ${c.update} updated${c.hods ? `, ${c.hods} HODs` : ''}. ${rows.filter(r => !ok(r)).length ? `${rows.filter(r => !ok(r)).length} rows have problems and are skipped.` : ''}`; document.getElementById('oi-apply').disabled = !c.n; };
  draw();
  document.getElementById('oall').onchange = e => { rows.filter(ok).forEach(r => e.target.checked ? OI.off.delete(r.n) : OI.off.add(r.n)); draw(); };
  document.getElementById('oq').oninput = e => { OI.f.q = e.target.value; draw(); };
  document.getElementById('oshow').onchange = e => { OI.f.show = e.target.value; draw(); };
  document.getElementById('odept').onchange = e => { OI.f.dept = e.target.value; draw(); };
  document.getElementById('oa-newdept').onchange = e => { OI.opts.create_departments = e.target.checked; };
  document.getElementById('oa-order').onchange = e => { OI.opts.order = e.target.value; };
  document.getElementById('oa-src').onchange = e => { OI.opts.id_source = e.target.value; };
  document.getElementById('oi-back').onclick = () => { OI.view = 'start'; OI.preview = null; ownerImport(body); };
  document.getElementById('oi-discard').onclick = async () => { if (await uiConfirm('Discard this upload? Nothing has been created.')) Api.post(`/api/owner/staff-import/${p.id}/discard`).then(() => { OI.view = 'start'; OI.preview = null; ownerImport(body); }).catch(oErr); };
  document.getElementById('oi-apply').onclick = ev => act(ev.target, async () => {
    const c = count(); if (!(await uiConfirm(`Create ${c.create} accounts and update ${c.update}? Each new person gets a staff ID and a temporary password.`, { ok: 'Create accounts' }))) return;
    OI.result = await oiApply(p.id, { ...OI.opts, exclude: rows.filter(r => OI.off.has(r.n)).map(r => r.n) }, ev.target); OI.result.kind = p.kind; OI.view = 'result'; ownerImport(body);
  }, document.getElementById('oi-err'));
}

/* ---------- a student list: preview, then the logins to hand out ---------- */
function oiStudentPreview(body) {
  const p = OI.preview, rows = p.rows, ok = r => !r.problems.length;
  const picked = () => rows.filter(r => !OI.off.has(r.n) && ok(r));
  const cls = r => [r.branch || r.branch_text || '?', r.year ? 'Y' + r.year : '', r.section, r.subsection].filter(Boolean).join(' · ');
  body.innerHTML = `<div class="tf-head"><button class="btn btn-secondary btn-sm" id="oi-back">‹ Start again</button><h2>${esc(p.filename)}</h2>${pill('Student list', 'info')}</div>
    ${p.warnings.map(w => `<p class="gp-note warn">${esc(w)}</p>`).join('')}
    ${Object.keys(p.columns || {}).length ? `<p class="muted small">Columns I understood: ${Object.entries(p.columns).map(([k, v]) => `<b>${esc(k)}</b> ← “${esc(v)}”`).join(' · ')}</p>` : ''}
    <div class="card ss-card"><div class="tf-filters"><input id="oq" type="search" placeholder="Search name, URN, CRN or email" value="${esc(OI.f.q)}" />
      <select id="oshow">${[['all', 'All rows'], ['problems', 'Only rows with problems'], ['create', 'New students'], ['update', 'Students already in the system']].map(([v, l]) => `<option value="${v}" ${OI.f.show === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
      <select id="odept"><option value="">All branches</option>${[...new Set(rows.map(r => r.branch).filter(Boolean))].sort().map(d => `<option ${OI.f.dept === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}</select></div>
      <div class="table-wrap"><table class="ss-table o-prev"><thead><tr><th><input type="checkbox" id="oall" aria-label="Select all" /></th><th>Row</th><th>Name</th><th>URN / CRN</th><th>Class</th><th>Email</th><th>What happens</th></tr></thead><tbody id="obody"></tbody></table></div></div>
    <div class="o-applybar"><span id="osum"></span><button class="btn btn-secondary" id="oi-discard">Discard</button><button class="btn btn-primary" id="oi-apply">Create the accounts</button></div><div class="portal-error" id="oi-err" role="alert"></div>`;
  const sum = () => { const x = picked(), bad = rows.filter(r => !ok(r)).length; document.getElementById('osum').innerHTML = `<b>${x.length}</b> of ${rows.length} rows will be applied: ${x.filter(r => r.action === 'create').length} new, ${x.filter(r => r.action === 'update').length} updated. ${bad ? `${bad} rows have problems and are skipped.` : ''}`; document.getElementById('oi-apply').disabled = !x.length; };
  const draw = () => {
    const f = OI.f, q = f.q.toLowerCase();
    const vis = rows.filter(r => (!q || `${r.name} ${r.urn} ${r.crn} ${r.email}`.toLowerCase().includes(q)) && (f.show === 'all' || (f.show === 'problems' ? !ok(r) : r.action === f.show)) && (!f.dept || r.branch === f.dept));
    document.getElementById('obody').innerHTML = oiMore(vis, 7) + vis.slice(0, OI_SHOW).map(r => `<tr class="${ok(r) ? '' : 'o-bad'}"><td><input type="checkbox" data-row="${r.n}" ${ok(r) ? '' : 'disabled'} ${OI.off.has(r.n) || !ok(r) ? '' : 'checked'} /></td><td>${r.n}</td>
      <td><b>${esc(r.name || '—')}</b>${r.roll ? `<br><small class="muted">Roll ${esc(r.roll)}</small>` : ''}</td><td>${esc(r.urn || '—')}${r.crn ? `<br><small class="muted">CRN ${esc(r.crn)}</small>` : ''}</td>
      <td>${esc(cls(r))}${r.semester ? `<br><small class="muted">Sem ${r.semester}</small>` : ''}</td><td>${esc(r.email || '—')}</td>
      <td>${r.problems.length ? r.problems.map(x => `<span class="o-prob">⚠ ${esc(x)}</span>`).join('<br>') : r.action === 'create' ? '<span class="chip chip-success">New account</span>'
        : `<span class="chip chip-neutral">Already a student</span>${Object.keys(r.changes).length ? '<br><small class="muted">' + Object.entries(r.changes).map(([k, [a, b]]) => `${esc(k)}: ${esc(a ?? '—')} → ${esc(b)}`).join('<br>') + '</small>' : '<br><small class="muted">no changes</small>'}`}</td></tr>`).join('') || '<tr><td colspan="7" class="muted">No rows match.</td></tr>';
    document.querySelectorAll('[data-row]').forEach(c => c.onchange = () => { c.checked ? OI.off.delete(+c.dataset.row) : OI.off.add(+c.dataset.row); sum(); });
    sum();
  };
  draw();
  document.getElementById('oall').onchange = e => { rows.filter(ok).forEach(r => e.target.checked ? OI.off.delete(r.n) : OI.off.add(r.n)); draw(); };
  document.getElementById('oq').oninput = e => { OI.f.q = e.target.value; draw(); };
  document.getElementById('oshow').onchange = e => { OI.f.show = e.target.value; draw(); };
  document.getElementById('odept').onchange = e => { OI.f.dept = e.target.value; draw(); };
  document.getElementById('oi-back').onclick = () => { OI.view = 'start'; OI.preview = null; ownerImport(body); };
  document.getElementById('oi-discard').onclick = async () => { if (await uiConfirm('Discard this upload? Nothing has been created.')) Api.post(`/api/owner/staff-import/${p.id}/discard`).then(() => { OI.view = 'start'; OI.preview = null; ownerImport(body); }).catch(oErr); };
  document.getElementById('oi-apply').onclick = ev => act(ev.target, async () => {
    const x = picked(); if (!(await uiConfirm(`Create ${x.filter(r => r.action === 'create').length} student accounts and update ${x.filter(r => r.action === 'update').length}? Each new student gets a temporary password.`, { ok: 'Create accounts' }))) return;
    OI.result = await oiApply(p.id, { exclude: rows.filter(r => OI.off.has(r.n)).map(r => r.n) }, ev.target); OI.result.kind = 'students'; OI.view = 'result'; ownerImport(body);
  }, document.getElementById('oi-err'));
}

function oiStudentResult(body) {
  const r = OI.result;
  body.innerHTML = `<div class="card o-done"><h2>✅ Done</h2><p>${r.created.length} new student accounts, ${r.updated} updated${r.skipped ? `, ${r.skipped} skipped` : ''}.</p>
      ${(r.skipped_rows || []).length ? `<ul class="o-skipped">${r.skipped_rows.map(s => `<li>Row ${s.n}, ${esc(s.name)}: ${esc(s.why)}</li>`).join('')}</ul>` : ''}</div>
    ${r.created.length ? `<div class="card ss-card"><div class="ss-head"><h3>Logins for the new students</h3><div class="o-acts"><button class="btn btn-primary" id="or-csv">⬇ Logins as a spreadsheet (CSV)</button><button class="btn btn-secondary" id="or-print">🖨 Print</button></div></div>
      <p class="muted small">Students sign in on the <b>Student</b> tab with their <b>URN</b> (or email) and this temporary password, and must choose their own the first time. Keep this list safe: it is shown only now.</p>
      <div class="table-wrap" id="or-table"><table class="ss-table"><thead><tr><th>Sign in with</th><th>Name</th><th>Class</th><th>Temporary password</th></tr></thead><tbody>
      ${oiMore(r.created, 4)}${r.created.slice(0, OI_SHOW).map(c => `<tr><td><b>${esc(c.login)}</b></td><td>${esc(c.name)}</td><td>${esc(c.class)}</td><td><b class="o-pw">${esc(c.temp_password)}</b></td></tr>`).join('')}</tbody></table></div></div>` : ''}
    <div class="tf-actions"><button class="btn btn-secondary" id="or-again">Upload another list</button></div>`;
  document.getElementById('or-csv')?.addEventListener('click', () => {
    const cell = v => { const s = String(v ?? ''); return '"' + (/^[=+\-@\t\r]/.test(s) ? "'" + s : s).replace(/"/g, '""') + '"'; };
    const lines = [['Sign in with', 'Name', 'URN', 'CRN', 'Class', 'Email', 'Temporary password'].map(cell).join(',')].concat(r.created.map(c => [c.login, c.name, c.urn, c.crn, c.class, c.email, c.temp_password].map(cell).join(',')));
    saveBlob(new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv' }), 'Student logins.csv');
  });
  document.getElementById('or-print')?.addEventListener('click', () => { const w = window.open('', '_blank'); w.document.write(`<title>Student logins</title><style>body{font-family:sans-serif}table{border-collapse:collapse;width:100%}td,th{border:1px solid #999;padding:6px;text-align:left}</style><h2>Student logins</h2>${document.getElementById('or-table').innerHTML}`); w.document.close(); w.print(); });
  document.getElementById('or-again').onclick = () => { OI.view = 'start'; OI.preview = OI.result = null; ownerImport(body); };
}

/** The logins an earlier upload made: each person's sign-in ID and temporary password, until they choose their own ("Set by the person"). */
function oiLoginsModal(d) {
  const S = d.kind === 'students', who = S ? 'students' : 'staff';
  const state = x => x.state === 'waiting' ? `<b class="o-pw">${esc(x.temp_password)}</b>` : x.state === 'set' ? '<span class="muted">Set by the person</span>' : x.state === 'removed' ? '<span class="muted">Account removed</span>' : '<span class="muted">Not available</span>';
  openModal(`<h3>🔑 Logins from ${esc(d.filename)}</h3>
    <p class="muted small">${d.items.length} accounts; <b>${d.waiting}</b> still have their temporary password (they have not signed in and chosen their own yet). ${S ? 'Students sign in with the URN' : 'Staff sign in with the staff ID'} (or email). Keep this list safe; opening it is recorded in the audit log.</p>
    <div class="table-wrap" id="ol-table" style="max-height:55vh"><table class="ss-table"><thead><tr><th>Sign in with</th><th>Name</th><th>${S ? 'Class' : 'Department'}</th><th>Temporary password</th></tr></thead><tbody>
      ${oiMore(d.items, 4)}${d.items.slice(0, OI_SHOW).map(x => `<tr><td><b>${esc(x.login || '—')}</b></td><td>${esc(x.name)}${x.active === false ? ' <span class="chip chip-danger">suspended</span>' : ''}</td><td>${esc(x.where || '')}</td><td>${state(x)}</td></tr>`).join('')}</tbody></table></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button><button class="btn btn-secondary" id="ol-print">🖨 Print</button><button class="btn btn-primary" id="ol-csv">⬇ Download (CSV)</button></div>`);
  document.getElementById('ol-csv').onclick = () => {
    const cell = v => { const s = String(v ?? ''); return '"' + (/^[=+\-@\t\r]/.test(s) ? "'" + s : s).replace(/"/g, '""') + '"'; };
    const lines = [['Sign in with', 'Name', S ? 'Class' : 'Department', 'Email', 'Temporary password'].map(cell).join(',')]
      .concat(d.items.map(x => [x.login, x.name, x.where, x.email, x.state === 'waiting' ? x.temp_password : x.state === 'set' ? 'Set by the person' : ''].map(cell).join(',')));
    saveBlob(new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv' }), `${S ? 'Student' : 'Staff'} logins - ${d.filename.replace(/\.[^.]+$/, '')}.csv`);
  };
  document.getElementById('ol-print').onclick = () => { const w = window.open('', '_blank'); w.document.write(`<title>Logins</title><style>body{font-family:sans-serif}table{border-collapse:collapse;width:100%}td,th{border:1px solid #999;padding:6px;text-align:left}</style><h2>Logins: ${esc(d.filename)}</h2>${document.getElementById('ol-table').innerHTML}`); w.document.close(); w.print(); };
}

function oiResult(body) {
  if (OI.result.kind === 'students') return oiStudentResult(body);
  const r = OI.result;
  body.innerHTML = `<div class="card o-done"><h2>✅ Done</h2><p>${r.created.length} new accounts, ${r.updated} updated${r.hods ? `, ${r.hods} HODs appointed` : ''}${r.departments_created.length ? `, departments added: ${esc(r.departments_created.join(', '))}` : ''}${r.skipped ? `, ${r.skipped} skipped` : ''}.</p></div>
    ${r.created.length ? `<div class="card ss-card"><div class="ss-head"><h3>Logins for the new people</h3><div class="o-acts"><button class="btn btn-primary" id="or-xlsx">⬇ Excel with all details and logins</button><button class="btn btn-secondary" id="or-print">🖨 Print</button></div></div>
      <p class="muted small">Staff sign in with their <b>Staff ID</b> (or email) and the temporary password, and must choose their own at the first sign-in. These passwords are also in the Excel until each person sets their own, and then the Excel says “Set by the person”.</p>
      <div class="table-wrap" id="or-table"><table class="ss-table"><thead><tr><th>Staff ID (username)</th><th>Name</th><th>Department</th><th>Role</th><th>Email</th><th>Temporary password</th></tr></thead><tbody>
      ${oiMore(r.created, 6)}${r.created.slice(0, OI_SHOW).map(c => `<tr><td><b>${esc(c.staff_id)}</b></td><td>${esc(c.name)}</td><td>${esc(c.department)}</td><td>${esc(c.role)}</td><td>${esc(c.email)}</td><td><b class="o-pw">${esc(c.temp_password)}</b></td></tr>`).join('')}</tbody></table></div></div>` : ''}
    <div class="tf-actions"><button class="btn btn-secondary" id="or-again">Upload another list</button><button class="btn btn-primary" id="or-staff">See all staff</button></div>`;
  document.getElementById('or-xlsx')?.addEventListener('click', () => tfDownload('/api/owner/staff/export.xlsx?status=pending', 'Staff logins.xlsx'));
  document.getElementById('or-print')?.addEventListener('click', () => { const w = window.open('', '_blank'); w.document.write(`<title>Staff logins</title><style>body{font-family:sans-serif}table{border-collapse:collapse;width:100%}td,th{border:1px solid #999;padding:6px;text-align:left}</style><h2>Staff logins</h2>${document.getElementById('or-table').innerHTML}`); w.document.close(); w.print(); });
  document.getElementById('or-again').onclick = () => { OI.view = 'start'; OI.preview = OI.result = null; ownerImport(body); };
  document.getElementById('or-staff').onclick = () => { OI.view = 'start'; OI.preview = OI.result = null; OwnerUI.staffFilter = {}; ownerGo('staff'); };
}
