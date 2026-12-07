/* ====== COLLEGE WEBSITE IMPORT (timetable): status card, check now, review and apply ====== */

const wefText = w => w ? `${w.slice(8, 10)}/${w.slice(5, 7)}/${w.slice(0, 4)}` : '';
const collegeWhen = iso => iso ? new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '';

/** Shown above the timetable. Teachers get the import controls; students see where their timetable came from. */
async function drawCollegeCard(box, role, entries, reload) {
  if (!box) return;
  let st; try { st = await Api.get('/api/college/timetable'); } catch (e) { box.innerHTML = ''; return; }
  if (role !== 'teacher') {
    const fromCollege = entries.some(e => e.source === 'college');
    box.innerHTML = fromCollege && st.applied ? `<div class="college-note">🎓 This timetable comes from the college website (${esc(st.dept)}, ${esc(st.applied.session)}, from ${wefText(st.applied.wef)}). Last updated ${collegeWhen(st.applied.applied_at)}.</div>` : '';
    timetableSourceTools(box, 'student', reload);
    return;
  }
  const chk = st.last_check, pend = st.pending;
  box.innerHTML = `<div class="card college-card"><div class="cc-head"><div><h3>🏫 College website timetable <small class="muted">(${esc(st.dept_name || st.dept)})</small></h3>
      <p class="muted small">Source: <a href="${esc(st.source)}" target="_blank" rel="noopener noreferrer">${esc(st.source.replace('https://', ''))}</a>. Read from the public page; we wait 10 seconds between pages, as the site asks.</p></div>
      <button class="btn btn-secondary btn-sm" id="cc-check">Check the college website now</button></div>
    <div class="cc-lines"><div>${st.applied ? `✅ In use: <b>${esc(st.applied.session)}</b>, from ${wefText(st.applied.wef)}${st.applied.auto_applied ? ' (applied automatically)' : ''}, ${collegeWhen(st.applied.applied_at)}` : '⚪ Nothing imported from the website yet.'}</div>
      <div class="muted">${chk ? (chk.error ? `<span class="bad">Last check failed: ${esc(chk.error)}</span>` : `Last checked ${collegeWhen(chk.ok_at)}`) : 'Not checked yet.'}${st.nightly ? ` · checked automatically every night around ${String(st.nightly_hour).padStart(2, '0')}:07` : ' · automatic nightly check is off'}</div></div>
    ${pend ? `<div class="cc-new"><span>🆕 New version on the website: <b>${esc(pend.session)}</b>, from ${wefText(pend.wef)}</span><button class="btn btn-primary btn-sm" id="cc-review">Review and apply</button></div>` : ''}
    <div class="portal-error" id="cc-err" role="alert"></div></div>`;
  timetableSourceTools(box.firstElementChild, 'teacher', reload);
  box.querySelector('#cc-review')?.addEventListener('click', () => reviewImport(pend, reload));
  box.querySelector('#cc-check').onclick = ev => {
    const btn = ev.target, old = btn.textContent; btn.textContent = 'Checking… up to two minutes'; btn.disabled = true; box.querySelector('#cc-err').textContent = '';
    Api.post('/api/college/timetable/check', { dept: st.dept }).then(r => {
      if (r.state === 'current') { showToast('Already up to date with the college website.', 'success', 5000); return drawCollegeCard(box, role, entries, reload); }
      drawCollegeCard(box, role, entries, reload).then(() => reviewImport(r.import, reload));
    }).catch(e => { btn.textContent = old; btn.disabled = false; box.querySelector('#cc-err').textContent = e.message; });
  };
}

function reviewImport(imp, done) {
  const s = imp.summary, t = s.totals, changed = s.students.filter(x => x.changed), tch = s.teachers.filter(x => x.changed);
  openModal(`<h3>Review: ${esc(imp.session)}, from ${wefText(imp.wef)}</h3>
    <p class="muted small">Read from the college website. Nothing changes until you press Apply.</p>
    <div class="at-sum"><div><b>${t.students_changed}</b><small>Students updated</small></div><div><b>${t.teachers_changed}</b><small>Teachers updated</small></div><div><b>${t.entries_new}</b><small>Class slots written</small></div><div><b class="${t.manual_replaced ? 'bad' : 'ok'}">${t.manual_replaced}</b><small>Added by hand, replaced</small></div></div>
    ${t.manual_replaced ? `<div class="chat-notice warn">⚠ ${t.manual_replaced} slot${t.manual_replaced === 1 ? '' : 's'} that people entered themselves will be replaced by the college timetable.</div>` : '<p class="muted small">✔ Nothing entered by hand will be lost.</p>'}
    <h4 class="gi-h">Students (${t.students_matched} found, ${t.students_changed} change)</h4>
    <div class="lib-body cc-list">${changed.length ? changed.slice(0, 12).map(x => `<div class="lib-row"><b>${esc(x.name)}</b><small class="muted">${esc(x.group || '')} · ${x.old} slot${x.old === 1 ? '' : 's'} now, ${x.new} after${x.manual_replaced ? ` · ${x.manual_replaced} entered by hand` : ''}</small></div>`).join('') + (changed.length > 12 ? `<p class="muted small">…and ${changed.length - 12} more.</p>` : '') : '<p class="muted small">No student timetable would change.</p>'}</div>
    <h4 class="gi-h">Teachers (${t.teachers_matched} matched by name)</h4>
    <div class="lib-body cc-list">${tch.length ? tch.slice(0, 8).map(x => `<div class="lib-row"><b>${esc(x.name)}</b><small class="muted">${esc(x.group || '')} · ${x.new} slot${x.new === 1 ? '' : 's'}${x.manual_replaced ? ` · ${x.manual_replaced} entered by hand` : ''}</small></div>`).join('') : '<p class="muted small">None of your teachers match a name in the file, so only student timetables are updated.</p>'}</div>
    ${t.teachers_unmatched ? `<details class="cc-details"><summary>${t.teachers_unmatched} teacher${t.teachers_unmatched === 1 ? '' : 's'} in the college file ${t.teachers_unmatched === 1 ? 'has' : 'have'} no matching account here</summary><p class="muted small">They are still shown on students' timetables by name. To get their own timetable, the teacher's name in Campus must match (for example "Kuljit Kaur").</p><p class="small">${s.unmatched_teachers.map(esc).join('<br>')}</p></details>` : ''}
    ${s.groups_without_students.length ? `<details class="cc-details"><summary>${s.groups_without_students.length} class group${s.groups_without_students.length === 1 ? '' : 's'} in the file ${s.groups_without_students.length === 1 ? 'has' : 'have'} no students here</summary><p class="small">${s.groups_without_students.map(esc).join(', ')}</p></details>` : ''}
    <div class="portal-error" id="ri-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" id="ri-no">Not now</button><button class="btn btn-primary" id="ri-go" ${t.students_changed + t.teachers_changed ? '' : 'disabled'}>Apply to ${t.students_changed + t.teachers_changed} ${t.students_changed + t.teachers_changed === 1 ? 'person' : 'people'}</button></div>`);
  document.getElementById('ri-no').onclick = ev => act(ev.target, async () => { await Api.post(`/api/college/timetable/imports/${imp.id}/dismiss`); closeModal(); done(); });
  document.getElementById('ri-go').onclick = ev => act(ev.target, async () => {
    const r = await Api.post(`/api/college/timetable/imports/${imp.id}/apply`); closeModal();
    showToast(`Timetable updated for ${r.result.people_updated} people (${r.result.students} students, ${r.result.teachers} teachers). They were notified.`, 'success', 8000); done();
  }, document.getElementById('ri-err'));
}


/* ====== UPLOAD A TIMETABLE (PDF, Word, Excel or a photo): read it, let the person check it, then save ====== */
const DAY_FULL = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

function openUploadPicker(done) {
  const inp = document.createElement('input');
  inp.type = 'file'; inp.accept = '.pdf,.docx,.xlsx,.png,.jpg,.jpeg,.webp,image/*';
  inp.onchange = async () => {
    const f = inp.files[0]; if (!f) return;
    showToast('Reading your timetable… a photo can take up to 30 seconds.', 'info', 8000);
    const fd = new FormData(); fd.append('file', f);
    try { const r = await Api.post('/api/timetable/upload', fd); reviewUpload(r, done); }
    catch (e) { showToast(e.message, 'error', 9000); }
  };
  inp.click();
}

function reviewUpload(draft, done) {
  const rows = draft.entries.map(e => ({ ...e }));
  const paint = () => {
    document.getElementById('modal-box').innerHTML = `<h3>Check your timetable</h3>
      <p class="muted small">This was read from your file. Reading a picture is not perfect, so fix anything that looks wrong before saving.</p>
      ${draft.notes.map(n => `<div class="chat-notice warn">${esc(n)}</div>`).join('')}
      <div class="up-list">${rows.map((e, i) => `<div class="up-row" data-i="${i}">
        <select data-k="day">${DAY_FULL.map((d, di) => `<option value="${di}" ${di === e.day ? 'selected' : ''}>${d.slice(0, 3)}</option>`).join('')}</select>
        <input data-k="start" type="time" value="${esc(e.start)}" /><input data-k="end" type="time" value="${esc(e.end)}" />
        <input data-k="subject" value="${esc(e.subject)}" placeholder="Subject" /><input data-k="room" value="${esc(e.room || '')}" placeholder="Room" />
        <button class="icon-btn" data-del="${i}" aria-label="Remove this class">✕</button></div>`).join('')}</div>
      <label class="check-row"><input type="checkbox" id="up-replace" /> Replace my whole current timetable with this</label>
      <div class="portal-error" id="up-err" role="alert"></div>
      <div class="modal-actions"><button class="btn btn-secondary" id="up-cancel">Cancel</button><button class="btn btn-primary" id="up-save">Save ${rows.length} classes</button></div>`;
    document.querySelectorAll('.up-row [data-k]').forEach(el => el.onchange = () => { const r = rows[+el.closest('.up-row').dataset.i]; r[el.dataset.k] = el.dataset.k === 'day' ? +el.value : el.value; r.kind = /\blab\b|practical/i.test(r.subject) ? 'lab' : 'lecture'; });
    document.querySelectorAll('.up-row [data-del]').forEach(b => b.onclick = () => { rows.splice(+b.dataset.del, 1); paint(); });
    document.getElementById('up-cancel').onclick = closeModal;
    document.getElementById('up-save').onclick = ev => act(ev.target, async () => {
      await Api.post('/api/timetable/bulk', { entries: rows.map(r => ({ ...r, room: r.room || null })), replace_all: document.getElementById('up-replace').checked });
      closeModal(); showToast('Timetable saved.', 'success', 5000); done();
    }, document.getElementById('up-err'));
  };
  openModal(''); paint();
}

/** Buttons shown on the Time Table page: refresh from the college website, and upload a picture or document. */
function timetableSourceTools(box, role, reload) {
  const student = role === 'student';
  box.insertAdjacentHTML('beforeend', `<div class="tt-tools">${student ? '<button class="btn btn-secondary btn-sm" id="tt-sync">Update from the college website</button>' : ''}
      <button class="btn btn-secondary btn-sm" id="tt-upload">Upload timetable (photo, PDF, Word, Excel)</button><div class="portal-error" id="tt-tools-err" role="alert"></div></div>`);
  box.querySelector('#tt-upload').onclick = () => openUploadPicker(reload);
  box.querySelector('#tt-sync')?.addEventListener('click', ev => {
    const btn = ev.target, old = btn.textContent; btn.textContent = 'Reading the college website… up to a minute'; btn.disabled = true;
    Api.post('/api/college/me/sync?refresh=true').then(r => { showToast(r.message, r.state === 'ok' ? 'success' : 'info', 9000); reload(); })
      .catch(e => { btn.textContent = old; btn.disabled = false; box.querySelector('#tt-tools-err').textContent = e.message; });
  });
}
