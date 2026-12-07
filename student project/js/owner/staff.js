/* ====== OWNER PANEL: departments with their HODs, and all teachers and HODs ====== */

/* ---------------------------------------------------------------- departments and HODs */
async function ownerDepartments(body) {
  const load = async () => {
    let r; try { r = await Api.get('/api/owner/departments'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    body.innerHTML = `<div class="card ss-card"><h3>Add a department</h3><div class="o-form"><label>Code<input id="dp-code" maxlength="16" placeholder="CSE" size="8" /></label><label class="grow">Name<input id="dp-name" maxlength="120" placeholder="Computer Science and Engineering" /></label>
        <button class="btn btn-primary" id="dp-add">Add</button><button class="btn btn-secondary" id="dp-defaults">Add the usual departments</button></div><div class="portal-error" id="dp-err" role="alert"></div></div>
      <div class="card ss-card"><h3>Departments and their HODs</h3><p class="muted small">One HOD per department, and a person can head only one department. The HOD is also a teacher.</p>
      <div class="table-wrap"><table class="ss-table"><thead><tr><th>Code</th><th>Department</th><th>HOD</th><th>Teachers</th><th>Students</th><th></th></tr></thead><tbody>
      ${r.items.map(d => `<tr class="${d.active ? '' : 'o-off'}"><td><b>${esc(d.code)}</b></td><td>${esc(d.name)}${d.active ? '' : ' <span class="chip chip-neutral">Inactive</span>'}</td>
        <td>${d.hod ? `🎖️ <b>${esc(d.hod.name)}</b><br><small class="muted">${esc(d.hod.staff_id)} · ${esc(d.hod.email)}</small>` : '<span class="o-nohod">No HOD</span>'}</td><td>${d.teachers}${d.pending ? ` <small class="muted">(${d.pending} new)</small>` : ''}</td><td>${d.students}</td>
        <td class="o-acts"><button class="btn btn-primary btn-sm" data-hod="${d.id}|${esc(d.code)}">${d.hod ? 'Change HOD' : 'Appoint HOD'}</button>${d.hod ? `<button class="btn btn-secondary btn-sm" data-unhod="${d.id}|${esc(d.hod.name)}|${esc(d.code)}">Remove HOD</button>` : ''}
          <button class="btn btn-secondary btn-sm" data-dview="${esc(d.code)}">Staff</button><button class="btn btn-secondary btn-sm" data-dedit="${d.id}|${esc(d.name)}|${d.active ? 1 : 0}">Edit</button></td></tr>`).join('')}</tbody></table></div></div>`;
    document.getElementById('dp-add').onclick = ev => act(ev.target, async () => { await Api.post('/api/owner/departments', { code: oVal('dp-code'), name: oVal('dp-name') }); showToast('Department added', 'success', 2000); load(); }, document.getElementById('dp-err'));
    document.getElementById('dp-defaults').onclick = ev => act(ev.target, async () => { const x = await Api.post('/api/owner/departments/defaults'); showToast(x.added ? `${x.added} departments added` : 'They are all there already', 'success', 2500); load(); }, document.getElementById('dp-err'));
    body.querySelectorAll('[data-hod]').forEach(b => b.onclick = () => { const [id, code] = b.dataset.hod.split('|'); ownerHodModal(+id, code, load); });
    body.querySelectorAll('[data-unhod]').forEach(b => b.onclick = async () => { const [id, name, code] = b.dataset.unhod.split('|'); if (await uiConfirm(`Remove ${name} as HOD of ${code}? They stay on as a teacher. ${code} will have no HOD until you appoint one.`)) Api.post(`/api/owner/departments/${id}/hod`, { user_id: null }).then(() => { showToast('HOD removed', 'success', 2000); load(); }).catch(oErr); });
    body.querySelectorAll('[data-dview]').forEach(b => b.onclick = () => { OwnerUI.staffFilter = { department: b.dataset.dview }; ownerGo('staff'); });
    body.querySelectorAll('[data-dedit]').forEach(b => b.onclick = () => ownerDeptEdit(...b.dataset.dedit.split('|'), load));
    if (OwnerUI.hodFor) { const d = r.items.find(x => x.code === OwnerUI.hodFor); OwnerUI.hodFor = null; if (d) ownerHodModal(d.id, d.code, load); }
  };
  load();
}

function ownerDeptEdit(id, name, active, reload) {
  openModal(`<h3>Edit department</h3><div class="portal-field"><label for="de-name">Name</label><input id="de-name" maxlength="120" value="${esc(name)}" /></div>
    <label class="check-row"><input type="checkbox" id="de-active" ${active === '1' ? 'checked' : ''} /> Active (an inactive department stays on record but is greyed out)</label>
    <p class="muted small">The code cannot be changed, because students and teachers are linked to it.</p><div class="portal-error" id="de-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary danger" id="de-del">Delete…</button><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="de-ok">Save</button></div>`);
  document.getElementById('de-ok').onclick = ev => act(ev.target, async () => { await Api.put('/api/owner/departments/' + id, { name: oVal('de-name'), active: document.getElementById('de-active').checked }); closeModal(); reload(); }, document.getElementById('de-err'));
  document.getElementById('de-del').onclick = ev => act(ev.target, async () => { if (!(await uiConfirm('Delete this department? This only works when it has no staff and no students.'))) return; await Api.del('/api/owner/departments/' + id); closeModal(); showToast('Department removed', 'success', 2000); reload(); }, document.getElementById('de-err'));
}

/** Pick a teacher to head a department (search by name, ID or email). A teacher from another department is moved with a clear confirmation. */
async function ownerHodModal(did, code, reload) {
  let list; try { list = (await Api.get('/api/owner/staff?limit=200&sort=name')).items.filter(s => s.status !== 'suspended'); } catch (e) { return oErr(e); }
  let pick = null;
  openModal(`<h3>HOD of ${esc(code)}</h3><p class="muted small">Choose the teacher. The HOD heads their own department, so someone from another department will be moved here.</p>
    <input id="hm-q" type="search" placeholder="Search name, staff ID or email" class="o-search" /><div class="o-pick" id="hm-list"></div><div id="hm-note" class="gp-note warn hidden"></div>
    <div class="portal-error" id="hm-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="hm-ok" disabled>Appoint</button></div>`);
  const draw = () => {
    const q = oVal('hm-q').toLowerCase(), rows = list.filter(s => !q || `${s.name} ${s.staff_id} ${s.email}`.toLowerCase().includes(q)).slice(0, 40);
    document.getElementById('hm-list').innerHTML = rows.length ? rows.map(s => `<label class="o-pickrow ${pick === s.id ? 'on' : ''}"><input type="radio" name="hmp" value="${s.id}" ${pick === s.id ? 'checked' : ''} /><span><b>${esc(s.name)}</b> <small class="muted">${esc(s.staff_id)} · ${esc(s.department)}${s.is_hod ? ' · HOD of ' + esc(s.hod_of) : ''}</small></span></label>`).join('') : '<p class="muted small">Nobody matches.</p>';
    document.querySelectorAll('#hm-list input').forEach(i => i.onchange = () => { pick = +i.value; const s = list.find(x => x.id === pick), n = document.getElementById('hm-note');
      document.getElementById('hm-ok').disabled = false; n.classList.toggle('hidden', !(s.department !== code || (s.is_hod && s.hod_of !== code)));
      n.textContent = `${s.name} belongs to ${s.department}${s.is_hod ? ` and is HOD of ${s.hod_of}` : ''}. Appointing them will move them to ${code}${s.is_hod && s.hod_of !== code ? ` and leave ${s.hod_of} without a HOD` : ''}.`; draw2(); });
  };
  const draw2 = () => document.querySelectorAll('.o-pickrow').forEach(l => l.classList.toggle('on', l.querySelector('input').checked));
  draw(); document.getElementById('hm-q').oninput = draw;
  document.getElementById('hm-ok').onclick = ev => act(ev.target, async () => { const r = await Api.post(`/api/owner/departments/${did}/hod`, { user_id: pick, move: true }); closeModal(); showToast(`${r.hod} is now HOD of ${code}`, 'success', 3000); reload(); }, document.getElementById('hm-err'));
}

/* ---------------------------------------------------------------- all teachers and HODs */
async function ownerStaff(body) {
  const f = OwnerUI.staffFilter = { q: '', department: '', role: '', status: '', sort: 'dept', ...OwnerUI.staffFilter };
  let depts = []; try { depts = (await Api.get('/api/owner/departments')).items; } catch (e) { /* the list still works */ }
  body.innerHTML = `<div class="card ss-card tf-bar"><div class="tf-bar1"><input id="os-q" type="search" placeholder="🔍 Search name, staff ID, email, subject or designation" value="${esc(f.q)}" />
      <button class="btn btn-primary" id="os-xlsx">⬇ Excel with logins</button><button class="btn btn-secondary" id="os-import">⬆ Upload staff list</button></div>
    <div class="tf-filters"><select id="os-dept" aria-label="Department"><option value="">All departments</option>${depts.map(d => `<option value="${esc(d.code)}" ${f.department === d.code ? 'selected' : ''}>${esc(d.code)} · ${esc(d.name)}</option>`).join('')}</select>
      <select id="os-role" aria-label="Role">${[['', 'Everyone'], ['hod', 'HODs'], ['teacher', 'Teachers (not HODs)'], ['mentor', 'Mentors']].map(([v, l]) => `<option value="${v}" ${f.role === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
      <select id="os-status" aria-label="Status">${[['', 'Any status'], ['active', 'Active'], ['pending', 'Not signed in yet'], ['suspended', 'Suspended']].map(([v, l]) => `<option value="${v}" ${f.status === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
      <select id="os-sort" aria-label="Sort">${[['dept', 'By department, then name'], ['name', 'Name A to Z'], ['id', 'Staff ID'], ['new', 'Newest first']].map(([v, l]) => `<option value="${v}" ${f.sort === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
      <button class="btn btn-secondary btn-sm" id="os-clear">Clear</button></div></div><div id="os-results" class="mt"></div>`;
  const read = () => Object.assign(OwnerUI.staffFilter, { q: oVal('os-q'), department: oVal('os-dept'), role: oVal('os-role'), status: oVal('os-status'), sort: oVal('os-sort') });
  const load = async () => {
    const box = document.getElementById('os-results'); if (!box) return;
    const qs = new URLSearchParams({ limit: 200 }); Object.entries(OwnerUI.staffFilter).forEach(([k, v]) => v && qs.set(k, v));
    let r; try { r = await Api.get('/api/owner/staff?' + qs); } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    box.innerHTML = r.items.length ? `<p class="muted small">${r.total} ${r.total === 1 ? 'person' : 'people'}</p><div class="table-wrap"><table class="ss-table"><thead><tr><th>Staff ID</th><th>Name</th><th>Department</th><th>Role</th><th>Contact</th><th>Status</th><th></th></tr></thead><tbody>
      ${r.items.map(s => `<tr><td><b>${esc(s.staff_id)}</b></td><td><b>${esc(s.name)}</b><br><small class="muted">${esc(s.designation || '—')}${s.mentees ? ' · mentor of ' + s.mentees : ''}</small></td><td>${esc(s.department)}</td>
        <td>${s.is_hod ? '<span class="chip chip-info">HOD</span>' : 'Teacher'}</td><td>${esc(s.email)}<br><small class="muted">${esc(s.phone || '')}</small></td>
        <td>${s.status === 'active' ? '<span class="chip chip-success">Active</span>' : s.status === 'pending' ? '<span class="chip chip-warning">Not signed in yet</span>' : '<span class="chip chip-danger">Suspended</span>'}</td>
        <td class="o-acts"><button class="btn btn-secondary btn-sm" data-edit="${s.id}">Edit</button><button class="btn btn-secondary btn-sm" data-more="${s.id}">More ▾</button></td></tr>`).join('')}</tbody></table></div>`
      : empty('👩‍🏫', 'No staff found', 'Upload a staff list to create accounts, or change the filters.');
    box.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => ownerStaffEdit(r.items.find(x => x.id === +b.dataset.edit), depts, load));
    box.querySelectorAll('[data-more]').forEach(b => b.onclick = () => ownerStaffMore(r.items.find(x => x.id === +b.dataset.more), load));
  };
  ['os-dept', 'os-role', 'os-status', 'os-sort'].forEach(id => document.getElementById(id).onchange = () => { read(); load(); });
  let t; document.getElementById('os-q').oninput = () => { clearTimeout(t); t = setTimeout(() => { read(); load(); }, 300); };
  document.getElementById('os-clear').onclick = () => { OwnerUI.staffFilter = {}; ownerStaff(body); };
  document.getElementById('os-import').onclick = () => ownerGo('import');
  document.getElementById('os-xlsx').onclick = () => { read(); const qs = new URLSearchParams(); const x = OwnerUI.staffFilter; ['q', 'department', 'role', 'status'].forEach(k => x[k] && qs.set(k, x[k])); tfDownload('/api/owner/staff/export.xlsx?' + qs, 'Staff details.xlsx'); };
  load();
}

function ownerStaffEdit(s, depts, reload) {
  const inp = (id, label, val, extra = '') => `<div class="portal-field"><label for="${id}">${label}</label><input id="${id}" value="${esc(val ?? '')}" ${extra} /></div>`;
  openModal(`<h3>${esc(s.name)} <small class="muted">${esc(s.staff_id)}</small></h3><div class="o-edit">
    <div class="portal-grid">${inp('se-name', 'Full name', s.name, 'maxlength="120"')}${inp('se-email', 'Email (used to sign in)', s.email, 'type="email"')}</div>
    <div class="portal-grid"><div class="portal-field"><label for="se-dept">Department</label><select id="se-dept">${depts.map(d => `<option value="${esc(d.code)}" ${d.code === s.department ? 'selected' : ''}>${esc(d.code)} · ${esc(d.name)}</option>`).join('')}</select></div>${inp('se-phone', 'Phone', s.phone, 'maxlength="20"')}</div>
    <div class="portal-grid">${inp('se-desig', 'Designation', s.designation, 'maxlength="80"')}${inp('se-qual', 'Qualification', s.qualification, 'maxlength="200"')}</div>
    <div class="portal-grid">${inp('se-subj', 'Subjects (comma separated)', s.subjects.join(', '))}${inp('se-join', 'Date of joining', s.joining_date, 'type="date"')}</div>
    ${s.is_hod ? `<p class="gp-note warn">${esc(s.name)} is HOD of ${esc(s.hod_of)}. Moving them to another department ends that.</p>` : ''}</div>
    <div class="portal-error" id="se-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="se-ok">Save</button></div>`);
  document.getElementById('se-ok').onclick = ev => act(ev.target, async () => {
    const r = await Api.put('/api/owner/staff/' + s.id, { name: oVal('se-name'), email: oVal('se-email'), department: oVal('se-dept'), phone: oVal('se-phone'), designation: oVal('se-desig'), qualification: oVal('se-qual'), subjects: oVal('se-subj'), joining_date: oVal('se-join') });
    closeModal(); showToast(r.hod_note || (r.changed.length ? 'Saved' : 'Nothing was changed'), 'success', 3500); reload();
  }, document.getElementById('se-err'));
}

function ownerStaffMore(s, reload) {
  const call = (path, msg, method = 'post', body) => Api[method === 'del' ? 'del' : 'post'](path, body).then(r => { closeModal(); showToast(msg, 'success', 2500); reload(); return r; }).catch(oErr);
  openModal(`<h3>${esc(s.name)} <small class="muted">${esc(s.staff_id)}</small></h3><div class="o-more">
    ${s.is_hod ? '' : `<button class="btn btn-secondary" id="sm-hod">🎖️ Make HOD of ${esc(s.department)}</button>`}
    <button class="btn btn-secondary" id="sm-reset">🔑 New temporary password</button>
    ${s.status === 'suspended' ? '<button class="btn btn-secondary" id="sm-react">✅ Reactivate</button>' : '<button class="btn btn-secondary danger" id="sm-susp">⏸ Suspend (cannot sign in)</button>'}
    ${s.status === 'pending' ? '<button class="btn btn-secondary danger" id="sm-del">🗑 Remove this account</button>' : ''}</div><div class="modal-actions"><button class="btn btn-primary" onclick="closeModal()">Close</button></div>`);
  document.getElementById('sm-hod')?.addEventListener('click', async () => { const depts = (await Api.get('/api/owner/departments')).items, d = depts.find(x => x.code === s.department); closeModal(); if (d) ownerHodModal(d.id, d.code, reload); });
  document.getElementById('sm-reset').onclick = async () => { if (await uiConfirm(`Make a new temporary password for ${s.name}? Their old password stops working and they are signed out.`)) Api.post(`/api/owner/staff/${s.id}/reset-password`).then(r => { closeModal(); ownerShowLogin({ ...r, name: s.name }); reload(); }).catch(oErr); };
  document.getElementById('sm-susp')?.addEventListener('click', async () => { const reason = await uiPrompt(`They are signed out and cannot sign in until you reactivate them.${s.is_hod ? ' They will stop being HOD.' : ''}\n\nReason (optional):`, { title: `Suspend ${s.name}?`, ok: 'Suspend', maxlength: 300 }); if (reason !== null) call(`/api/owner/staff/${s.id}/suspend`, 'Suspended', 'post', { reason }); });
  document.getElementById('sm-react')?.addEventListener('click', () => call(`/api/owner/staff/${s.id}/reactivate`, 'Reactivated'));
  document.getElementById('sm-del')?.addEventListener('click', async () => { if (await uiConfirm(`Remove ${s.name}'s account? It was never used.`)) call('/api/owner/staff/' + s.id, 'Account removed', 'del'); });
}
