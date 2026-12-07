/* ====== DEPARTMENT CHANGE: a student moving to another department (student profile card, HOD page, owner page) ======
   The HOD the student leaves releases them, the HOD they join accepts them with their new class; a no, or a department without a HOD, goes to the owner. */

const DC_STATUS = { open: ['With the HODs', 'warning'], owner: ['With the owner', 'warning'], approved: ['Moved', 'success'], rejected: ['Not approved', 'danger'], cancelled: ['Withdrawn', 'neutral'] };
const DC_WHO = { from_hod: 'HOD of the old department', to_hod: 'HOD of the new department', owner: 'the owner' };
const dcStatus = r => pill(...DC_STATUS[r.status]);

/** The steps of one request, each with who answered and what they wrote. */
function dcSteps(r) {
  const step = (label, a, yes, no, hasHod) => {
    const done = a.answer, ok = done && done !== 'refuse';
    const idle = ['open', 'owner'].includes(r.status) ? (hasHod ? 'waiting' : 'no HOD, so the owner answers for it') : 'not answered';
    return `<li class="${done ? (ok ? 'ok' : 'no') : 'wait'}"><b>${label}</b>: ${done ? (ok ? yes : no) + (a.by ? ` · ${esc(a.by)}` : '') : `<span class="muted">${idle}</span>`}${a.note ? `<div class="muted">“${esc(a.note)}”</div>` : ''}</li>`;
  };
  const pl = r.placement || {};
  const owner = r.status === 'owner' ? '<li class="wait"><b>Owner</b>: <span class="muted">deciding</span></li>'
    : r.closed_by && ['approved', 'rejected'].includes(r.status) && (r.owner_note || r.from.answer === 'refuse' || r.to.answer === 'refuse' || !r.from.answer || !r.to.answer)
      ? `<li class="${r.status === 'approved' ? 'ok' : 'no'}"><b>Owner</b>: ${r.status === 'approved' ? 'approved' : 'refused'} · ${esc(r.closed_by)}${r.owner_note ? `<div class="muted">“${esc(r.owner_note)}”</div>` : ''}</li>` : '';
  return `<ol class="dc-steps">${step(`${esc(r.from_dept.code)} releases`, r.from, 'released', 'said no', r.has_hod.from)}${step(`${esc(r.to_dept.code)} accepts`, r.to, 'accepted', 'said no', r.has_hod.to)}${owner}</ol>
    ${pl.section ? `<small class="muted">New class: Year ${pl.year} · ${esc(pl.section)}${pl.subsection ? ' · ' + esc(pl.subsection) : ''}${pl.semester ? ` · Sem ${pl.semester}` : ''}${pl.roll_number ? ` · Roll ${esc(pl.roll_number)}` : ''}${pl.mentor_name ? ` · Mentor ${esc(pl.mentor_name)}` : ''}</small>` : ''}`;
}

/** The fields for the student's class in the new department, with an optional mentor. */
function dcPlacementFields(s, mentors) {
  const f = (id, label, v, extra = '') => `<div class="portal-field"><label for="dp-${id}">${label}</label><input id="dp-${id}" value="${esc(v ?? '')}" ${extra}></div>`;
  return `<div class="hod-form">${f('year', 'Year', s.year, 'type="number" min="1" max="6"')}${f('semester', 'Semester (optional)', s.semester, 'type="number" min="1" max="8"')}${f('section', 'Section', '', 'maxlength="16" placeholder="e.g. A"')}
    ${f('subsection', 'Group (optional)', '', 'maxlength="16"')}${f('roll', 'Roll number (empty = keep ' + esc(s.roll_number) + ')', '', 'maxlength="32"')}
    <div class="portal-field"><label for="dp-mentor">Mentor (optional)</label><select id="dp-mentor"><option value="">No mentor yet</option>${mentors.map(m => `<option value="${m.id}">${esc(m.name)}</option>`).join('')}</select></div></div>`;
}

function dcPlacementValue() {
  const v = id => document.getElementById('dp-' + id).value.trim();
  if (!v('section')) throw new Error('Give the section in the new department.');
  return { year: +v('year'), section: v('section'), subsection: v('subsection') || null, semester: v('semester') ? +v('semester') : null, roll_number: v('roll') || null, mentor_id: v('mentor') ? +v('mentor') : null };
}

/* ---------- the student's card, under their profile: read only. A student cannot ask to move; their HOD moves them (Students & Classes → Move dept).
   The card shows only when a move concerns them, so they are not surprised by it. ---------- */
async function studentDeptChange(host) {
  let r; try { r = await Api.get('/api/dept-change/mine'); } catch (e) { host.innerHTML = ''; return; }
  const open = r.requests.find(x => ['open', 'owner'].includes(x.status)), past = r.requests.filter(x => x !== open);
  if (!open && !past.length) { host.innerHTML = ''; return; }
  host.innerHTML = `<div class="card ss-card dc-card"><h3>🏛️ Department change</h3>
    ${open ? `<div class="dc-req"><div class="dc-head"><b>${esc(open.from_dept.code)} → ${esc(open.to_dept.code)}</b> ${dcStatus(open)}</div>
        <p class="muted small">${open.started_as === 'student' ? 'Your request' : `Started by ${esc(open.started_by)}`}: ${esc(open.reason)}</p>${dcSteps(open)}
        ${open.started_as === 'student' ? '<button class="btn btn-secondary btn-sm" id="dc-cancel">Withdraw my request</button>' : '<small class="muted">Questions about this move? Ask your HOD.</small>'}</div>`
      : `<p class="muted small">You are in <b>${esc(r.branch)}</b>. A move to another department is made by your HOD.</p>`}
    ${past.length ? `<details class="dc-past" ${past[0].closed_at && Date.now() - new Date(past[0].closed_at) < 14 * 864e5 ? 'open' : ''}><summary>Earlier moves (${past.length})</summary>${past.map(x => `<div class="dc-req"><div class="dc-head"><b>${esc(x.from_dept.code)} → ${esc(x.to_dept.code)}</b> ${dcStatus(x)} <small class="muted">${fmtDT(x.created_at)}</small></div>${dcSteps(x)}</div>`).join('')}</details>` : ''}</div>`;
  const cancel = document.getElementById('dc-cancel');                    // only a request the student made before this change can still be withdrawn by them
  if (cancel) cancel.onclick = async () => { if (await uiConfirm('Withdraw your department change request?')) act(cancel, async () => { await Api.post(`/api/dept-change/${open.id}/cancel`); studentDeptChange(host); }); };
}

/* ---------- the HOD's page ---------- */
async function hodDeptChange(body) {
  const status = TeacherUI.hodDc || 'waiting';
  body.innerHTML = `<div class="hod-head-row"><div class="seg hod-tabs">${[['waiting', 'Waiting for you'], ['open', 'In progress'], ['all', 'All']].map(([k, l]) => `<button data-s="${k}" class="${k === status ? 'on' : ''}">${l}</button>`).join('')}</div>
    <div><button class="btn btn-secondary btn-sm" id="dc-out">Move a student out</button> <button class="btn btn-primary btn-sm" id="dc-in">Bring a student in</button></div></div><div id="dc-body"></div>`;
  body.querySelectorAll('[data-s]').forEach(b => b.onclick = () => { TeacherUI.hodDc = b.dataset.s; hodDeptChange(body); });
  document.getElementById('dc-out').onclick = () => hodMoveOutModal(null, () => hodDeptChange(body));
  document.getElementById('dc-in').onclick = () => hodBringInModal(() => hodDeptChange(body));
  const host = document.getElementById('dc-body'); loading(host);
  let r; try { r = await Api.get('/api/dept-change/hod?status=' + status); } catch (e) { return hodErr(host, e); }
  host.innerHTML = `<p class="muted small">A student moves once both HODs say yes. When either says no, or a department has no HOD, the owner decides. The HOD who accepts a student gives their new class.</p>
    ${r.items.length ? `<div class="dc-list">${r.items.map(x => `<div class="card dc-req"><div class="dc-head"><div class="row-who">${Avatar.html(x.student.id, x.student.name, x.student.has_avatar, 34)}<div><strong>${esc(x.student.name)}</strong>
        <div class="muted">${esc(x.student.roll_number)} · ${esc(x.student.branch)} Y${x.student.year} ${esc(x.student.section)}</div></div></div>
        <div><b>${esc(x.from_dept.code)} → ${esc(x.to_dept.code)}</b> ${pill(x.my_side === 'from' ? 'Leaving you' : 'Joining you', 'primary')} ${dcStatus(x)}</div></div>
      <p class="small">${esc(x.reason)} <span class="muted">· started by ${esc(x.started_by)}, ${fmtDT(x.created_at)}</span></p>${dcSteps(x)}
      <div class="dc-acts">${x.can_answer ? `<button class="btn btn-primary btn-sm" data-yes="${x.id}">${x.my_side === 'from' ? 'Release' : 'Accept'}</button> <button class="btn btn-secondary btn-sm" data-no="${x.id}">Say no</button>` : ''}
        ${x.can_cancel ? `<button class="btn btn-secondary btn-sm" data-cancel="${x.id}">Withdraw</button>` : ''}</div></div>`).join('')}</div>`
      : empty('🏛️', status === 'waiting' ? 'Nothing is waiting for you' : 'No department changes yet', 'Requests to move students in or out of your department show here.')}`;
  Avatar.hydrate(host);
  const find = id => r.items.find(x => x.id === +id);
  host.querySelectorAll('[data-yes]').forEach(b => b.onclick = () => hodAnswerModal(find(b.dataset.yes), true, () => hodDeptChange(body)));
  host.querySelectorAll('[data-no]').forEach(b => b.onclick = () => hodAnswerModal(find(b.dataset.no), false, () => hodDeptChange(body)));
  host.querySelectorAll('[data-cancel]').forEach(b => b.onclick = async () => { if (await uiConfirm('Withdraw this request?')) act(b, async () => { await Api.post(`/api/dept-change/${b.dataset.cancel}/cancel`); hodDeptChange(body); }); });
}

async function hodMentorList() {
  try { return (await Api.get('/api/hod/teachers')).filter(t => t.status !== 'suspended'); } catch (e) { return []; }
}

async function hodAnswerModal(x, yes, done) {
  const accept = yes && x.my_side === 'to';
  const mentors = accept ? await hodMentorList() : [];
  openModal(`<h3>${yes ? (accept ? `Accept ${esc(x.student.name)} into ${esc(x.to_dept.code)}` : `Release ${esc(x.student.name)} to ${esc(x.to_dept.code)}`) : `Say no to moving ${esc(x.student.name)}`}</h3>
    <p class="muted small">${yes ? (accept ? 'Give their class in your department. They move as soon as the other HOD has also said yes.' : 'They move once the HOD of ' + esc(x.to_dept.code) + ' accepts them (or the owner, if it has no HOD).') : 'The request goes to the owner, who decides. Your reason is shown to the owner and the student.'}</p>
    ${accept ? dcPlacementFields(x.student, mentors) : ''}
    <div class="portal-field"><label for="da-note">${yes ? 'Note (optional)' : 'Reason (required)'}</label><input id="da-note" maxlength="300"></div>
    <div class="portal-error" id="da-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="da-go">${yes ? (accept ? 'Accept' : 'Release') : 'Say no'}</button></div>`);
  document.getElementById('da-go').onclick = ev => act(ev.target, async () => {
    const note = document.getElementById('da-note').value.trim();
    if (!yes && note.length < 3) throw new Error('Write why, for the owner.');
    const r = await Api.post(`/api/dept-change/${x.id}/answer`, { yes, note, placement: accept ? dcPlacementValue() : null });
    closeModal(); showToast(r.status === 'approved' ? `${x.student.name} moved to ${x.to_dept.code}` : r.status === 'owner' ? 'Sent to the owner to decide' : 'Answer saved', 'success'); Notifs.badges(); done();
  }, document.getElementById('da-err'));
}

/** Start a move out of the HOD's department (student given, or picked from the department's list). */
async function hodMoveOutModal(student, done) {
  let depts, studs; try { [depts, studs] = await Promise.all([Api.get('/api/dept-change/departments'), student ? null : Api.get('/api/hod/students')]); } catch (e) { return oErr(e); }
  const mine = Portal.user.hod_of, choices = depts.filter(d => d.code !== mine);
  openModal(`<h3>Move a student out of ${esc(mine)}</h3><p class="muted small">You release them now; they move when the other department's HOD accepts them (or the owner, if it has no HOD).</p>
    ${student ? `<p><b>${esc(student.name)}</b> <span class="muted">${esc(student.roll_number)} · Y${student.year} ${esc(student.section)}</span></p>`
      : `<div class="portal-field"><label for="mo-st">Student</label><select id="mo-st"><option value="">Pick a student…</option>${studs.students.map(s => `<option value="${s.id}">${esc(s.name)} · ${esc(s.roll_number)} · Y${s.year} ${esc(s.section)}</option>`).join('')}</select></div>`}
    <div class="portal-field"><label for="mo-to">To department</label><select id="mo-to"><option value="">Pick…</option>${choices.map(d => `<option value="${esc(d.code)}">${esc(d.code)} · ${esc(d.name)}${d.has_hod ? '' : ' (no HOD: the owner decides)'}</option>`).join('')}</select></div>
    <div class="portal-field"><label for="mo-reason">Reason</label><input id="mo-reason" maxlength="500" placeholder="e.g. Branch change approved by the university"></div>
    <div class="portal-error" id="mo-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="mo-go">Release</button></div>`);
  document.getElementById('mo-go').onclick = ev => act(ev.target, async () => {
    const sid = student ? student.id : +document.getElementById('mo-st').value, to = document.getElementById('mo-to').value, reason = document.getElementById('mo-reason').value.trim();
    if (!sid) throw new Error('Pick the student.');
    if (!to) throw new Error('Pick the department.');
    if (reason.length < 10) throw new Error('Write the reason (at least 10 letters).');
    await Api.post('/api/dept-change/hod', { student_id: sid, to_dept: to, reason });
    closeModal(); showToast('Request started', 'success'); done();
  }, document.getElementById('mo-err'));
}

/** Find a student of another department and accept them into the HOD's department, with their class here. */
async function hodBringInModal(done) {
  const mentors = await hodMentorList();
  let picked = null;
  openModal(`<h3>Bring a student into ${esc(Portal.user.hod_of)}</h3><p class="muted small">Find them by roll number, CRN, URN, email or name. They move once their current HOD releases them (or the owner, if that department has no HOD).</p>
    <div class="hod-filters"><input id="bi-q" placeholder="Roll number, CRN, URN, email or name" maxlength="80" aria-label="Find a student"><button class="btn btn-secondary btn-sm" id="bi-find">Find</button></div>
    <div id="bi-list" class="hod-pick"></div><div id="bi-form"></div>
    <div class="portal-error" id="bi-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="bi-go" disabled>Accept</button></div>`);
  const err = document.getElementById('bi-err');
  const search = () => act(document.getElementById('bi-find'), async () => {
    const q = document.getElementById('bi-q').value.trim();
    if (q.length < 2) throw new Error('Type at least 2 letters.');
    const rows = await Api.get('/api/dept-change/hod/find?q=' + encodeURIComponent(q));
    document.getElementById('bi-list').innerHTML = rows.length ? rows.map(s => `<label class="hod-pick-row"><input type="radio" name="bi-s" value="${s.id}" ${s.busy ? 'disabled' : ''}>
      <span><b>${esc(s.name)}</b> <small class="muted">${esc(s.roll_number)} · ${esc(s.branch)} Y${s.year} ${esc(s.section)}</small></span><small class="muted">${s.busy ? 'already has a request' : esc(s.email)}</small></label>`).join('') : '<p class="muted">No student of another department matches.</p>';
    document.querySelectorAll('[name="bi-s"]').forEach(i => i.onchange = () => {
      picked = rows.find(s => s.id === +i.value);
      document.getElementById('bi-form').innerHTML = dcPlacementFields(picked, mentors) + '<div class="portal-field"><label for="bi-reason">Reason</label><input id="bi-reason" maxlength="500" placeholder="e.g. Admitted to this branch by the university"></div>';
      document.getElementById('bi-go').disabled = false;
    });
  }, err);
  document.getElementById('bi-find').onclick = search;
  document.getElementById('bi-q').onkeydown = e => { if (e.key === 'Enter') search(); };
  document.getElementById('bi-go').onclick = ev => act(ev.target, async () => {
    const reason = document.getElementById('bi-reason').value.trim();
    if (reason.length < 10) throw new Error('Write the reason (at least 10 letters).');
    await Api.post('/api/dept-change/hod', { student_id: picked.id, reason, placement: dcPlacementValue() });
    closeModal(); showToast('Accepted; waiting for their current HOD', 'success'); done();
  }, err);
}

/* ---------- the owner's page ---------- */
async function ownerDeptChanges(body) {
  const status = OwnerUI.dcStatus || 'waiting';
  body.innerHTML = `<div class="seg hod-tabs">${[['waiting', 'Waiting for you'], ['open', 'In progress'], ['all', 'All']].map(([k, l]) => `<button data-s="${k}" class="${k === status ? 'on' : ''}">${l}</button>`).join('')}</div><div id="odc-body"></div>`;
  body.querySelectorAll('[data-s]').forEach(b => b.onclick = () => { OwnerUI.dcStatus = b.dataset.s; ownerDeptChanges(body); });
  const host = document.getElementById('odc-body'); loading(host);
  let r; try { r = await Api.get('/api/dept-change/owner?status=' + status); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  host.innerHTML = `<p class="muted small">Requests come to you when a HOD says no, or when a department has no HOD. Your answer is final.</p>
    ${r.items.length ? `<div class="dc-list">${r.items.map(x => `<div class="card dc-req"><div class="dc-head"><div><strong>${esc(x.student.name)}</strong> <span class="muted">${esc(x.student.roll_number)} · ${esc(x.student.branch)} Y${x.student.year} ${esc(x.student.section)}</span></div>
        <div><b>${esc(x.from_dept.code)} → ${esc(x.to_dept.code)}</b> ${dcStatus(x)}</div></div>
      <p class="small">${esc(x.reason)} <span class="muted">· started by ${esc(x.started_by)}, ${fmtDT(x.created_at)}</span></p>${dcSteps(x)}
      ${x.status === 'owner' ? `<div class="dc-acts"><button class="btn btn-primary btn-sm" data-ok="${x.id}">Approve the move</button> <button class="btn btn-secondary btn-sm" data-no="${x.id}">Refuse</button></div>` : ''}</div>`).join('')}</div>`
      : empty('🏛️', status === 'waiting' ? 'Nothing needs your decision' : 'No department changes yet')}`;
  const find = id => r.items.find(x => x.id === +id);
  host.querySelectorAll('[data-ok],[data-no]').forEach(b => b.onclick = () => ownerDecideModal(find(b.dataset.ok || b.dataset.no), !!b.dataset.ok, () => ownerDeptChanges(body)));
}

async function ownerDecideModal(x, approve, done) {
  const needClass = approve && !(x.placement && x.placement.section);
  let mentors = [];
  if (needClass) { try { mentors = await Api.get(`/api/dept-change/owner/${x.id}/mentors`); } catch (e) { return oErr(e); } }
  openModal(`<h3>${approve ? `Move ${esc(x.student.name)} to ${esc(x.to_dept.code)}` : `Refuse moving ${esc(x.student.name)}`}</h3>
    ${approve ? (needClass ? `<p class="muted small">Nobody in ${esc(x.to_dept.code)} has given the student's new class yet. Give it here.</p>${dcPlacementFields(x.student, mentors)}` : `<p class="muted small">They join the class the HOD of ${esc(x.to_dept.code)} gave.</p>`)
      : '<p class="muted small">The student and both HODs see your reason.</p>'}
    <div class="portal-field"><label for="od-note">${approve ? 'Note (optional)' : 'Reason (required)'}</label><input id="od-note" maxlength="300"></div>
    <div class="portal-error" id="od-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="od-go">${approve ? 'Approve' : 'Refuse'}</button></div>`);
  document.getElementById('od-go').onclick = ev => act(ev.target, async () => {
    const note = document.getElementById('od-note').value.trim();
    if (!approve && note.length < 3) throw new Error('Write the reason.');
    await Api.post(`/api/dept-change/${x.id}/decide`, { approve, note, placement: needClass ? dcPlacementValue() : null });
    closeModal(); showToast(approve ? `${x.student.name} moved to ${x.to_dept.code}` : 'Refused', 'success'); done();
  }, document.getElementById('od-err'));
}
