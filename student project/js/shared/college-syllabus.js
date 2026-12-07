/* ====== COLLEGE SYLLABUS: read from the college website, shown to students and teachers; teachers check and review ====== */

const sylSubject = (s, mySem) => `<details class="cs-subj"><summary>${s.printed ? `<button class="cs-del" data-hide="${esc(s.printed)}" title="Delete permanently" aria-label="Delete ${esc(s.printed)}">✕</button>` : ''}<span class="cs-code">${esc(s.code)}</span><strong>${esc(s.title)}</strong>${s.printed ? `<span class="chip chip-info" title="Shown as this on your timetable">${esc(s.printed)}</span>` : ''}${s.uploaded ? '<span class="chip chip-warning" title="You uploaded this">Uploaded by you</span>' : ''}${s.linked ? '<span class="chip chip-warning" title="You chose this course for the subject">Chosen by you</span>' : ''}${mySem && s.semester && s.semester !== mySem && !s.uploaded ? `<span class="chip" title="This course is in another semester of the syllabus">Sem ${s.semester}</span>` : ''}
    <small class="muted">${s.credits ? s.credits + ' credits · ' : ''}L-T-P ${esc(s.ltp)} · ${esc(s.kind)}${s.course_type ? ' · ' + esc(s.course_type) : ''}</small></summary>
  <div class="cs-body">
    ${s.outcomes?.length ? `<h5>What you will be able to do</h5><ol class="cs-list">${s.outcomes.map(o => `<li>${esc(o)}</li>`).join('')}</ol>` : ''}
    ${s.units?.length ? `<h5>Units</h5>${s.units.map(u => `<div class="cs-unit"><div class="cs-unit-h"><span>Unit ${u.no}</span><strong>${esc(u.title)}</strong>${u.hours ? `<small class="muted">${u.hours} hrs</small>` : ''}</div><p>${esc(u.text || u.topics.join(', '))}</p></div>`).join('')}` : '<p class="muted small">This course has no theory units (practical work only).</p>'}
    ${s.experiments?.length ? `<h5>Lab experiments (${s.experiments.length})</h5><ol class="cs-list">${s.experiments.map(o => `<li>${esc(o)}</li>`).join('')}</ol>` : ''}
    ${s.books?.length ? `<h5>Text books</h5><ul class="cs-list">${s.books.map(o => `<li>${esc(o)}</li>`).join('')}</ul>` : ''}
    ${s.uploaded ? `<p class="muted small">From your file: ${esc(s.filename || '')}</p>` : ''}
    ${s.printed ? `<div class="cs-acts"><button class="btn btn-secondary btn-sm" data-chg="${esc(s.printed)}">Change course</button><button class="btn btn-secondary btn-sm" data-up="${esc(s.printed)}">Upload my own syllabus</button><button class="btn btn-secondary btn-sm" data-hide="${esc(s.printed)}">Delete permanently</button>${s.uploaded || s.linked ? `<button class="btn btn-secondary btn-sm" data-rmup="${esc(s.printed)}">${s.uploaded ? 'Remove my upload' : 'Remove my choice'}</button>` : ''}</div>` : ''}
  </div></details>`;

/** The college courses to choose from, grouped by semester (the person's own first). */
function pickOptions(choices, mySem, q = '', sem = '') {
  const bySem = {}, words = q.toLowerCase().split(/\s+/).filter(Boolean);
  choices.filter(c => (!sem || c.semester === +sem) && words.every(w => (c.code + ' ' + c.title).toLowerCase().includes(w))).forEach(c => (bySem[c.semester] = bySem[c.semester] || []).push(c));
  return Object.keys(bySem).map(Number).sort((a, b) => a - b).map(n =>
    `<optgroup label="Semester ${n}${n === mySem ? ' (yours)' : ''}">${bySem[n].map(c => `<option value="${c.id}">${esc(c.code)} · ${esc(c.title)}</option>`).join('')}</optgroup>`).join('');
}

async function drawCollegeSyllabus(box, role, semester) {
  if (!box) return;
  const teacher = role === 'teacher', mineMode = semester === 'mine' || (!semester && !teacher);
  let st, my; try {
    st = await Api.get('/api/college/syllabus' + (!mineMode && semester ? '?semester=' + semester : ''));
    if (mineMode) my = await Api.get('/api/college/syllabus/mine');
  } catch (e) { box.innerHTML = ''; return; }
  if (mineMode && my.subjects.length) st = { ...st, subjects: my.subjects };
  const sem = mineMode && my.subjects.length ? null : st.semester, again = s => drawCollegeSyllabus(box, role, s);
  box.innerHTML = `<div class="card college-card"><div class="cc-head"><div><h3>📘 Syllabus from the college website <small class="muted">(${esc(st.dept_name || st.dept)}${mineMode && my.subjects.length ? ', your timetable subjects' : sem ? ', semester ' + sem : ''})</small></h3>
      <p class="muted small">${st.applied ? `Scheme and syllabus read from <a href="${esc(st.source[0] || '#')}" target="_blank" rel="noopener noreferrer">the college PDF</a>, updated ${collegeWhen(st.applied.applied_at)}.` : 'Not read from the college website yet.'}${st.last_check?.error ? ` <span class="bad">Last check failed: ${esc(st.last_check.error)}</span>` : ''}</p></div>
      <div class="cc-actions">${mineMode ? '<button class="btn btn-secondary btn-sm" id="cs-addc">+ Add a college course</button><button class="btn btn-secondary btn-sm" id="cs-add">+ Upload a syllabus</button>' : ''}${st.semesters.length ? `<select id="cs-sem" aria-label="Which subjects">${my?.subjects.length || !teacher ? `<option value="mine" ${mineMode && my.subjects.length ? 'selected' : ''}>My timetable subjects</option>` : ''}${st.semesters.map(n => `<option value="${n}" ${n === sem && !(mineMode && my.subjects.length) ? 'selected' : ''}>Semester ${n}${n === st.my_semester ? ' (yours)' : ''}</option>`).join('')}</select>` : ''}
      ${teacher ? '<button class="btn btn-secondary btn-sm" id="cs-check">Check the college website now</button>' : ''}</div></div>
    ${mineMode && my.subjects.length ? `<p class="muted small">Matched to the subjects on your Time Table (${my.subjects.length}).</p>` : ''}
    ${mineMode && my.unmatched.length ? `<div class="cs-missing"><p class="muted small">We could not tell which course these timetable subjects are. Pick the course from the college syllabus, or upload the syllabus (PDF, Word or a photo). Either way it is kept for you only:</p>${my.unmatched.map(n => `<span class="cs-miss"><button class="cs-del" data-hide="${esc(n)}" title="Delete permanently" aria-label="Delete ${esc(n)}">✕</button><b>${esc(n)}</b>${my.choices?.length ? `<input type="search" data-psearch placeholder="Search by code or name" aria-label="Search courses for ${esc(n)}"><select data-psem aria-label="Semester"><option value="">All semesters</option>${[...new Set(my.choices.map(c => c.semester))].sort((a, b) => a - b).map(x => `<option value="${x}">Sem ${x}</option>`).join('')}</select><select data-pick="${esc(n)}" aria-label="Choose the course for ${esc(n)}"><option value="">Choose the course…</option>${pickOptions(my.choices, my.semester)}</select>` : ''}<button class="btn btn-secondary btn-sm" data-up="${esc(n)}">Upload syllabus</button></span>`).join('')}</div>` : ''}
    ${mineMode && my.hidden?.length ? `<details class="cs-hidden"><summary>Deleted subjects (${my.hidden.length})</summary>${my.hidden.map(n => `<span class="cs-miss"><b>${esc(n)}</b><button class="btn btn-secondary btn-sm" data-show="${esc(n)}">Restore</button></span>`).join('')}</details>` : ''}
    ${st.pending && teacher ? `<div class="cc-new"><span>🆕 The syllabus changed on the website: ${st.pending.summary.new.length} new, ${st.pending.summary.changed.length} changed courses</span><button class="btn btn-primary btn-sm" id="cs-review">Review and apply</button></div>` : ''}
    <div class="portal-error" id="cs-err" role="alert"></div>
    ${st.subjects.length ? `<div class="cs-list-wrap">${st.subjects.map(x => sylSubject(x, st.my_semester)).join('')}</div>` : `<p class="muted">${teacher ? 'Press "Check the college website now" to read the syllabus.' : 'The syllabus has not been added yet. A teacher can load it from the college website.'}</p>`}</div>`;
  box.querySelectorAll('[data-chg]').forEach(b => b.onclick = () => changeCourse(b.dataset.chg, my.choices || [], my.semester, () => again(semester)));
  box.querySelectorAll('[data-hide]').forEach(b => b.onclick = async ev => { ev.preventDefault(); ev.stopPropagation(); if (!(await uiConfirm('Delete ' + b.dataset.hide + ' from your syllabus list permanently?'))) return; act(b, async () => { await Api.put('/api/college/syllabus/hide/' + encodeURIComponent(b.dataset.hide), {}); again(semester); }); });
  box.querySelectorAll('[data-show]').forEach(b => b.onclick = () => act(b, async () => { await Api.del('/api/college/syllabus/mine/' + encodeURIComponent(b.dataset.show)); again(semester); }));
  box.querySelector('#cs-addc')?.addEventListener('click', () => changeCourse(null, my.choices || [], my.semester, () => again(semester)));
  box.querySelector('#cs-add')?.addEventListener('click', async () => {
    const name = (await uiPrompt('Which subject is this syllabus for?', { title: 'Add a syllabus', placeholder: 'e.g. Data Structures', required: true, maxlength: 160 })) || '';
    if (name) pickSyllabusFile(name, () => again(semester));
  });
  box.querySelectorAll('[data-up]').forEach(b => b.onclick = () => pickSyllabusFile(b.dataset.up, () => again(semester)));
  box.querySelectorAll('[data-pick]').forEach(sel => {
    const wrap = sel.parentElement, q = wrap.querySelector('[data-psearch]'), sm = wrap.querySelector('[data-psem]');
    const refill = () => { sel.innerHTML = `<option value="">Choose the course…</option>` + (pickOptions(my.choices, my.semester, q.value, sm.value) || '<option value="" disabled>No course found</option>'); };
    q.oninput = sm.onchange = refill;
  });
  box.querySelectorAll('[data-pick]').forEach(sel => sel.onchange = () => sel.value && act(sel, async () => { await Api.put('/api/college/syllabus/link/' + encodeURIComponent(sel.dataset.pick), { curriculum_id: +sel.value }); showToast('Saved for ' + sel.dataset.pick + '.', 'success', 4000); again(semester); }));
  box.querySelectorAll('[data-rmup]').forEach(b => b.onclick = async () => { if (await uiConfirm('Remove the syllabus you uploaded for ' + b.dataset.rmup + '?')) act(b, async () => { await Api.del('/api/college/syllabus/mine/' + encodeURIComponent(b.dataset.rmup)); again(semester); }); });
  box.querySelector('#cs-sem')?.addEventListener('change', e => again(e.target.value === 'mine' ? 'mine' : +e.target.value));
  box.querySelector('#cs-review')?.addEventListener('click', () => reviewSyllabus(st.pending, () => again(semester)));
  box.querySelector('#cs-check')?.addEventListener('click', ev => {
    const btn = ev.target, old = btn.textContent; btn.textContent = 'Reading the syllabus files… up to two minutes'; btn.disabled = true;
    Api.post('/api/college/syllabus/check', { dept: st.dept }).then(r => {
      if (r.state === 'current') showToast('The syllabus is already up to date with the college website.', 'success', 5000);
      else if (r.state === 'applied') showToast(`Syllabus loaded: ${r.import.summary.total} courses.`, 'success', 6000);
      again(semester).then(() => r.state === 'pending' && reviewSyllabus(r.import, () => again(semester)));
    }).catch(e => { btn.textContent = old; btn.disabled = false; box.querySelector('#cs-err').textContent = e.message; });
  });
}

/** Pick another college course for a timetable subject (search by code or name, or by semester). */
function changeCourse(subject, choices, mySem, done) {
  const sems = [...new Set(choices.map(c => c.semester))].sort((a, b) => a - b);
  openModal(`<h3>${subject ? 'Change the course for ' + esc(subject) : 'Add a college course'}</h3>
    <div class="cs-miss"><input type="search" id="cc-q" placeholder="Search by code or name" aria-label="Search courses"><select id="cc-sem" aria-label="Semester"><option value="">All semesters</option>${sems.map(x => `<option value="${x}">Sem ${x}</option>`).join('')}</select></div>
    <select id="cc-pick" size="8" style="width:100%;margin-top:8px" aria-label="Courses">${pickOptions(choices, mySem)}</select>
    <div class="portal-error" id="cc-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" id="cc-no">Cancel</button><button class="btn btn-primary" id="cc-go">Use this course</button></div>`);
  const q = document.getElementById('cc-q'), sm = document.getElementById('cc-sem'), sel = document.getElementById('cc-pick');
  q.oninput = sm.onchange = () => { sel.innerHTML = pickOptions(choices, mySem, q.value, sm.value) || '<option disabled>No course found</option>'; };
  document.getElementById('cc-no').onclick = closeModal;
  document.getElementById('cc-go').onclick = ev => act(ev.target, async () => {
    if (!sel.value) throw new Error('Pick a course first.');
    const name = subject || choices.find(c => c.id === +sel.value)?.code || 'Course';
    await Api.put('/api/college/syllabus/link/' + encodeURIComponent(name), { curriculum_id: +sel.value });
    closeModal(); showToast('Saved for ' + name + '.', 'success', 4000); done();
  }, document.getElementById('cc-err'));
}

function reviewSyllabus(imp, done) {
  const s = imp.summary, list = (xs, why) => xs.length ? `<h4 class="gi-h">${why} (${xs.length})</h4><div class="lib-body cc-list">${xs.slice(0, 15).map(x => `<div class="lib-row"><b>${esc(x.code)}</b><small class="muted">${esc(x.title)} · semester ${x.semester}</small></div>`).join('')}</div>` : '';
  openModal(`<h3>Review: syllabus changed on the college website</h3><p class="muted small">Nothing changes for students until you press Apply.</p>
    <div class="at-sum"><div><b>${s.total}</b><small>Courses in file</small></div><div><b>${s.new.length}</b><small>New</small></div><div><b>${s.changed.length}</b><small>Changed</small></div><div><b>${s.removed.length}</b><small>Not in file now</small></div></div>
    ${list(s.new, 'New courses')}${list(s.changed, 'Courses whose contents changed')}${list(s.removed, 'Not in the new file (kept as they are)')}
    <div class="portal-error" id="rs-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" id="rs-no">Not now</button><button class="btn btn-primary" id="rs-go">Apply</button></div>`);
  document.getElementById('rs-no').onclick = ev => act(ev.target, async () => { await Api.post(`/api/college/syllabus/imports/${imp.id}/dismiss`); closeModal(); done(); });
  document.getElementById('rs-go').onclick = ev => act(ev.target, async () => { const r = await Api.post(`/api/college/syllabus/imports/${imp.id}/apply`); closeModal(); showToast(`Syllabus updated: ${r.result.new} new, ${r.result.changed} changed.`, 'success', 6000); done(); }, document.getElementById('rs-err'));
}


/* ====== UPLOAD A SYLLABUS FOR A SUBJECT THE COLLEGE FILES DID NOT HAVE ====== */
function pickSyllabusFile(subject, done) {
  const inp = document.createElement('input');
  inp.type = 'file'; inp.accept = '.pdf,.docx,.txt,.png,.jpg,.jpeg,.webp,image/*';
  inp.onchange = async () => {
    const f = inp.files[0]; if (!f) return;
    showToast('Reading your file… a photo or scanned PDF can take up to 30 seconds.', 'info', 8000);
    const fd = new FormData(); fd.append('subject', subject); fd.append('file', f);
    try { reviewOwnSyllabus(subject, await Api.post('/api/college/syllabus/upload', fd), done); }
    catch (e) { showToast(e.message, 'error', 9000); }
  };
  inp.click();
}

function reviewOwnSyllabus(subject, draft, done) {
  const units = draft.units.map(u => ({ ...u }));
  const paint = () => {
    document.getElementById('modal-box').innerHTML = `<h3>Check the syllabus for ${esc(subject)}</h3>
      <p class="muted small">This was read from <b>${esc(draft.source || 'your file')}</b>. Remove anything that is not part of the syllabus. Only you will see it.</p>
      <label class="small muted" for="os-title">Subject name</label><input id="os-title" class="full" value="${esc(draft.title)}" maxlength="160" />
      <div class="up-list">${units.map((u, i) => `<div class="os-unit"><div class="cs-unit-h"><span>Unit ${i + 1}</span><strong>${esc(u.title)}</strong>${u.hours ? `<small class="muted">${u.hours} hrs</small>` : ''}<button class="icon-btn" data-rm="${i}" aria-label="Remove this unit">✕</button></div><p>${esc((u.text || u.topics.join(', ')).slice(0, 220))}${(u.text || '').length > 220 ? '…' : ''}</p></div>`).join('')}</div>
      <div class="portal-error" id="os-err" role="alert"></div>
      <div class="modal-actions"><button class="btn btn-secondary" id="os-cancel">Cancel</button><button class="btn btn-primary" id="os-save" ${units.length ? '' : 'disabled'}>Save ${units.length} unit${units.length === 1 ? '' : 's'}</button></div>`;
    document.querySelectorAll('[data-rm]').forEach(b => b.onclick = () => { units.splice(+b.dataset.rm, 1); paint(); });
    document.getElementById('os-cancel').onclick = closeModal;
    document.getElementById('os-save').onclick = ev => act(ev.target, async () => {
      await Api.put('/api/college/syllabus/mine/' + encodeURIComponent(subject), { title: document.getElementById('os-title').value.trim() || subject, units, outcomes: draft.outcomes || [], experiments: draft.experiments || [], books: draft.books || [], filename: draft.source || '' });
      closeModal(); showToast('Syllabus saved for ' + subject + '.', 'success', 5000); done();
    }, document.getElementById('os-err'));
  };
  openModal(''); paint();
}
