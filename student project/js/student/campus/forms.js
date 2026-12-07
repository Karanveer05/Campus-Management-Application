/* ====== STUDENT PANEL: Forms & Quizzes (the forms a teacher sent: fill, upload files, timer, results) ====== */

const SF = { tab: 'todo', id: null, ans: {}, form: null, rid: null, timer: null, saver: null, dirty: false, skew: 0 };
const sfWhen = iso => iso ? new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' }) : '';
const sfLeft = iso => { if (!iso) return ''; const ms = new Date(iso) - Date.now(); if (ms <= 0) return 'closed'; const h = ms / 36e5; return h < 1 ? `${Math.max(1, Math.round(ms / 6e4))} min left` : h < 48 ? `${Math.round(h)} h left` : `${Math.round(h / 24)} days left`; };
const sfStop = () => { clearInterval(SF.timer); clearTimeout(SF.saver); SF.timer = SF.saver = null; };

ServerPages.forms = async function () {
  sfStop();
  const el = document.getElementById('page-forms');
  el.innerHTML = pageHead('Forms & Quizzes', ['Dashboard', 'Academic', 'Forms & Quizzes']) + '<div class="page-body"><div id="sf-body"></div></div>';
  const host = document.getElementById('sf-body'); loading(host);
  try { await (SF.id ? sfOpen(host) : sfList(host)); } catch (e) { if (host.isConnected) host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
};
const sfReload = () => ServerPages.forms();

/* ---------------------------------------------------------------- the list */
async function sfList(host) {
  const { items } = await Api.get('/api/myforms');
  if (!host.isConnected) return;
  const groups = { todo: items.filter(i => ['todo', 'inprogress'].includes(i.status) && i.state !== 'closed'), done: items.filter(i => i.status === 'submitted'), closed: items.filter(i => i.status === 'missed') };
  const tabs = [['todo', 'To fill'], ['done', 'Submitted'], ['closed', 'Missed']];
  const must = groups.todo.filter(i => i.compulsory && i.state === 'open');
  host.innerHTML = `${must.length ? `<div class="gp-note warn tf-must">🚨 <b>${must.length} compulsory ${must.length === 1 ? 'form needs' : 'forms need'} your answers:</b> ${must.map(i => `<a href="#" data-go="${i.id}">${esc(i.title)}</a> (${esc(sfLeft(i.closes_at) || 'no deadline')})`).join(', ')}</div>` : ''}
    <div class="ss-tabs">${tabs.map(([id, l]) => `<button class="ss-tab ${SF.tab === id ? 'active' : ''}" data-sft="${id}">${l} <small>${groups[id].length}</small></button>`).join('')}</div>
    ${groups[SF.tab].length ? `<div class="tf-cards">${groups[SF.tab].map(i => `<div class="card tf-card k-${i.kind} ${i.compulsory && i.status !== 'submitted' ? 'must' : ''}">
      <div class="tf-ctop"><div class="tf-ctitle"><b>${esc(i.title)}</b><small class="muted">${esc(i.subject || 'General')} · from ${esc(i.teacher)}</small></div>
        <div class="tf-chips">${kindPill(i.kind)}${i.compulsory ? ' <span class="chip chip-danger">Compulsory</span>' : ''}</div></div>
      ${i.description ? `<p class="small muted">${esc(i.description)}</p>` : ''}
      <div class="tf-cmid"><span>❓ ${i.questions} questions</span>${i.time_limit_min ? `<span>⏱ ${i.time_limit_min} min</span>` : ''}${i.max_attempts > 1 ? `<span>🔁 ${i.max_attempts} attempts</span>` : ''}
        <span>🗓 ${i.state === 'upcoming' ? 'opens ' + esc(sfWhen(i.opens_at)) : i.closes_at ? 'closes ' + esc(sfWhen(i.closes_at)) + ' · ' + esc(sfLeft(i.closes_at)) : 'no deadline'}</span></div>
      ${i.status === 'submitted' && i.result_available ? `<p class="small ex-pos">Your score: <b>${i.score != null ? i.score + ' / ' + i.max : 'being marked'}</b></p>` : i.result_pending ? '<p class="small muted">Your result will be shown later.</p>' : ''}
      <div class="tf-cact"><button class="btn ${i.status === 'submitted' || i.state === 'upcoming' ? 'btn-secondary' : 'btn-primary'} btn-sm" data-open="${i.id}" ${i.state === 'upcoming' ? 'disabled' : ''}>${i.state === 'upcoming' ? 'Not open yet' : i.status === 'inprogress' ? 'Continue' : i.status === 'submitted' ? (i.can_edit ? 'View / edit answers' : i.result_available ? 'See result' : 'View') : i.status === 'missed' ? 'View' : i.kind === 'quiz' ? 'Start quiz' : 'Fill form'}</button></div></div>`).join('')}</div>`
      : empty(SF.tab === 'todo' ? '🎉' : '📭', SF.tab === 'todo' ? 'Nothing to fill' : SF.tab === 'done' ? 'Nothing submitted yet' : 'Nothing missed', SF.tab === 'todo' ? 'When a teacher sends you a form or a quiz it shows here.' : '')}`;
  host.querySelectorAll('[data-sft]').forEach(b => b.onclick = () => { SF.tab = b.dataset.sft; sfList(host); });
  host.querySelectorAll('[data-open],[data-go]').forEach(b => b.onclick = ev => { ev.preventDefault(); SF.id = +(b.dataset.open || b.dataset.go); sfReload(); });
}

/* ---------------------------------------------------------------- one form */
async function sfOpen(host) {
  const f = SF.form = await Api.get('/api/myforms/' + SF.id);
  if (!host.isConnected) return;
  SF.skew = new Date(f.server_now) - Date.now();
  const head = `<div class="tf-head"><button class="btn btn-secondary btn-sm" id="sf-back">‹ All forms</button><h2>${esc(f.title)}</h2>${kindPill(f.kind)}${f.compulsory ? ' <span class="chip chip-danger">Compulsory</span>' : ''}</div>`;
  const back = () => { document.getElementById('sf-back').onclick = () => { sfStop(); SF.id = null; sfReload(); }; };
  const info = `<div class="card ss-card"><p class="muted small">From ${esc(f.teacher)}${f.subject ? ' · ' + esc(f.subject) : ''}</p>${f.description ? `<p>${esc(f.description).replace(/\n/g, '<br>')}</p>` : ''}
    <div class="tf-cmid"><span>❓ ${f.questions.length} questions${f.total_marks ? ` · ${f.total_marks} marks` : ''}</span>${f.time_limit_min ? `<span>⏱ ${f.time_limit_min} minutes</span>` : ''}<span>🗓 ${f.closes_at ? 'closes ' + esc(sfWhen(f.closes_at)) : 'no deadline'}</span>${f.max_attempts > 1 ? `<span>🔁 ${f.attempts_used} of ${f.max_attempts} attempts used</span>` : ''}</div></div>`;
  const mine = f.mine;
  if (mine && mine.status === 'inprogress') return sfForm(host, head, back, mine, false);
  if (mine && mine.status === 'submitted') {
    host.innerHTML = head + info + `<div class="card ss-card"><h3>✅ Submitted${mine.attempt > 1 ? ' (attempt ' + mine.attempt + ')' : ''}</h3><p class="muted">${f.can_edit ? 'You can change your answers until the deadline.' : 'Your teacher has your answers.'}</p>
      <div class="tf-actions">${f.can_edit ? '<button class="btn btn-primary" id="sf-edit">Change my answers</button>' : ''}${f.result_available ? '<button class="btn btn-secondary" id="sf-result">See my result</button>' : f.result_pending ? '<span class="muted">Your result will be shown later.</span>' : ''}
      ${f.can_start ? `<button class="btn btn-secondary" id="sf-again">Try again (attempt ${f.attempts_used + 1} of ${f.max_attempts})</button>` : ''}</div><div id="sf-res"></div></div>`;
    back();
    document.getElementById('sf-edit')?.addEventListener('click', () => sfForm(host, head, back, mine, true));
    document.getElementById('sf-result')?.addEventListener('click', () => sfResult(document.getElementById('sf-res')));
    document.getElementById('sf-again')?.addEventListener('click', () => sfStart(host));
    if (f.result_available) sfResult(document.getElementById('sf-res'));
    return;
  }
  const blocked = f.state === 'upcoming' ? `This opens ${sfWhen(f.opens_at)}.` : f.state === 'closed' ? 'This form is closed.' : !f.can_start ? 'You have used all your attempts.' : '';
  host.innerHTML = head + info + `<div class="card ss-card">${blocked ? `<p class="gp-note warn">${esc(blocked)}</p>` : `<p>${f.time_limit_min ? `<b>The timer starts when you press Start and runs for ${f.time_limit_min} minutes.</b> Your answers are saved as you go, and what is saved is submitted when the time ends.` : 'Your answers are saved as you go, so you can leave and come back.'}</p>
    <div class="tf-actions"><button class="btn btn-primary" id="sf-start">${f.kind === 'quiz' ? 'Start quiz' : 'Start'}</button></div>`}</div>`;
  back();
  document.getElementById('sf-start')?.addEventListener('click', () => sfStart(host));
}
async function sfStart(host) {
  try { await Api.post(`/api/myforms/${SF.id}/start`); sfReload(); } catch (e) { showToast(e.message, 'error', 5000); }
}

async function sfResult(box) {
  try {
    const r = await Api.get(`/api/myforms/${SF.id}/result`);
    if (r.survey) { box.innerHTML = `<h3>📊 Everyone's answers so far (${r.submitted} submitted)</h3><p class="muted small">Counts only: nobody's name is shown.</p>${surveyBars(r.questions)}`; return; }
    box.innerHTML = `<h3>Your result: ${r.score} / ${r.max}${r.max ? ` (${Math.round(100 * r.score / r.max)}%)` : ''}</h3>${r.waiting ? '<p class="gp-note">Some answers are still being marked by your teacher, so this total may go up.</p>' : ''}
      ${r.questions.map((q, i) => `<div class="tf-vq"><b>${i + 1}. ${esc(q.text)}</b><div class="tf-vans">Your answer: ${q.answer == null || q.answer === '' ? '<span class="muted">none</span>' : esc(Array.isArray(q.answer) ? (q.qtype === 'file' ? q.answer.length + ' file(s)' : q.answer.join(', ')) : String(q.answer))}</div>
        ${q.graded ? `<div class="${q.got != null && q.got >= q.marks ? 'ex-pos' : 'ex-neg'}">${q.got ?? 'to be marked'} / ${q.marks}${q.correct && q.got != null && q.got < q.marks ? ` · correct answer: ${esc(q.correct.join(', '))}` : ''}</div>` : ''}</div>`).join('')}`;
  } catch (e) { box.innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
}

/* ---------------------------------------------------------------- answering */
function sfInput(q, v, files, locked) {
  const c = q.config, d = locked ? 'disabled' : '', name = 'q' + q.id;
  if (q.qtype === 'short') return `<input data-a="${q.id}" maxlength="300" value="${esc(v ?? '')}" ${d} />`;
  if (q.qtype === 'paragraph') return `<textarea data-a="${q.id}" rows="4" maxlength="5000" ${d}>${esc(v ?? '')}</textarea>`;
  if (q.qtype === 'single' || q.qtype === 'yesno') return `<div class="tf-choices">${c.options.map(o => `<label class="tf-choice"><input type="radio" name="${name}" data-a="${q.id}" value="${esc(o)}" ${v === o ? 'checked' : ''} ${d} /> ${esc(o)}</label>`).join('')}</div>`;
  if (q.qtype === 'multi') return `<div class="tf-choices">${c.options.map(o => `<label class="tf-choice"><input type="checkbox" data-am="${q.id}" value="${esc(o)}" ${(v || []).includes(o) ? 'checked' : ''} ${d} /> ${esc(o)}</label>`).join('')}</div>`;
  if (q.qtype === 'dropdown') return `<select data-a="${q.id}" ${d}><option value="">Choose…</option>${c.options.map(o => `<option ${v === o ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select>`;
  if (q.qtype === 'number') return `<input type="number" data-a="${q.id}" ${c.min != null ? `min="${c.min}"` : ''} ${c.max != null ? `max="${c.max}"` : ''} step="${c.integer ? 1 : 'any'}" value="${v ?? ''}" ${d} style="max-width:220px" />${c.min != null || c.max != null ? `<small class="muted"> ${c.min != null ? 'from ' + c.min : ''} ${c.max != null ? 'to ' + c.max : ''}</small>` : ''}`;
  if (q.qtype === 'date') return `<input type="date" data-a="${q.id}" ${c.min ? `min="${c.min}"` : ''} ${c.max ? `max="${c.max}"` : ''} value="${v ?? ''}" ${d} />`;
  if (q.qtype === 'scale') return `<div class="tf-scale">${c.low ? `<small>${esc(c.low)}</small>` : ''}${Array.from({ length: c.max - c.min + 1 }, (_, k) => c.min + k).map(n => `<label class="tf-sc"><input type="radio" name="${name}" data-a="${q.id}" data-num="1" value="${n}" ${+v === n && v !== undefined && v !== null ? 'checked' : ''} ${d} /><span>${n}</span></label>`).join('')}${c.high ? `<small>${esc(c.high)}</small>` : ''}</div>`;
  return `<div class="tf-upl" data-fq="${q.id}">${files.map(x => `<div class="tf-file">📎 ${esc(x.name)} <small class="muted">${Math.round(x.size / 1024)} KB</small> ${locked ? '' : `<button class="ex-link danger" data-fdel="${x.id}">Remove</button>`}</div>`).join('')}
    ${files.length < c.max_files && !locked ? `<label class="btn btn-secondary btn-sm tf-pick">+ Choose a file<input type="file" data-fup="${q.id}" accept="${c.types.join(',')}" hidden /></label>` : ''}<small class="muted"> ${esc(c.types.join(' '))} · up to ${c.max_mb} MB${c.max_files > 1 ? ' · ' + c.max_files + ' files at most' : ''}</small></div>`;
}

function sfForm(host, head, back, mine, editing) {
  const f = SF.form;
  SF.rid = mine.id; SF.ans = { ...(mine.answers || {}) }; SF.dirty = false;
  // answers typed while offline are also kept in this browser, so closing the tab before the connection returns loses nothing
  const backupKey = `c365_sf_${mine.id}`;
  const backup = { put: () => { try { localStorage.setItem(backupKey, JSON.stringify(SF.ans)); } catch (e) { } }, drop: () => { try { localStorage.removeItem(backupKey); } catch (e) { } } };
  if (mine.status === 'inprogress') {
    try { const kept = JSON.parse(localStorage.getItem(backupKey) || 'null'); if (kept && JSON.stringify(kept) !== JSON.stringify(SF.ans)) { SF.ans = { ...SF.ans, ...kept }; SF.dirty = true; setTimeout(() => showToast('Answers you typed while offline were brought back.', 'info', 5000), 300); } } catch (e) { }
  } else backup.drop();
  let files = mine.files.slice();
  const draw = () => {
    host.innerHTML = head + `${mine.ends_at ? '<div class="tf-timer" id="sf-timer" role="timer"></div>' : ''}
      <div class="card ss-card"><p class="muted small">From ${esc(f.teacher)}${f.closes_at ? ' · closes ' + esc(sfWhen(f.closes_at)) : ''}${editing ? ' · you are changing answers you already submitted' : ''}</p>${f.description ? `<p>${esc(f.description).replace(/\n/g, '<br>')}</p>` : ''}<p class="small muted">Questions marked <span class="tf-star">*</span> are required.</p></div>
      ${f.questions.map((q, i) => `<div class="card tf-ask" id="sf-q${q.id}"><div class="tf-asktext"><b>${i + 1}. ${esc(q.text)}</b>${q.required ? ' <span class="tf-star" title="Required">*</span>' : ''}${q.marks ? ` <small class="muted">(${q.marks} mark${q.marks === 1 ? '' : 's'})</small>` : ''}</div>
        ${q.help ? `<p class="small muted">${esc(q.help)}</p>` : ''}<div class="tf-answer">${sfInput(q, SF.ans[q.id], files.filter(x => x.qid === q.id), false)}</div><div class="tf-qerr" id="sf-err${q.id}" role="alert"></div></div>`).join('')}
      <div class="portal-error" id="sf-gerr" role="alert"></div><div class="tf-actions"><span class="muted small" id="sf-saved"></span><button class="btn btn-primary" id="sf-submit">${editing ? 'Save my changes' : 'Submit'}</button></div>`;
    back();
    host.querySelectorAll('[data-a]').forEach(i => { const ev = i.type === 'text' || i.tagName === 'TEXTAREA' || i.type === 'number' ? 'input' : 'change';
      i.addEventListener(ev, () => { if ((i.type === 'radio' || i.type === 'checkbox') && !i.checked) return; SF.ans[i.dataset.a] = i.dataset.num ? +i.value : i.value; changed(i.dataset.a); }); });
    host.querySelectorAll('[data-am]').forEach(i => i.onchange = () => { SF.ans[i.dataset.am] = [...host.querySelectorAll(`[data-am="${i.dataset.am}"]:checked`)].map(x => x.value); changed(i.dataset.am); });
    host.querySelectorAll('[data-fup]').forEach(i => i.onchange = async () => {
      const file = i.files[0]; if (!file) return; const fd = new FormData(); fd.append('file', file);
      try { const r = await Api.post(`/api/myforms/responses/${SF.rid}/files/${i.dataset.fup}`, fd); files.push({ id: r.id, qid: +i.dataset.fup, name: r.name, size: r.size }); redrawFiles(+i.dataset.fup); showToast('Uploaded', 'success', 1500); } catch (e) { showToast(e.message, 'error', 6000); }
    });
    bindDel();
  };
  const redrawFiles = qid => { const q = f.questions.find(x => x.id === qid), box = host.querySelector(`#sf-q${qid} .tf-answer`); box.innerHTML = sfInput(q, null, files.filter(x => x.qid === qid), false); box.querySelectorAll('[data-fup]').forEach(i => i.onchange = async () => {
    const file = i.files[0]; if (!file) return; const fd = new FormData(); fd.append('file', file);
    try { const r = await Api.post(`/api/myforms/responses/${SF.rid}/files/${qid}`, fd); files.push({ id: r.id, qid, name: r.name, size: r.size }); redrawFiles(qid); } catch (e) { showToast(e.message, 'error', 6000); } }); bindDel(); };
  const bindDel = () => host.querySelectorAll('[data-fdel]').forEach(b => b.onclick = async () => { try { await Api.del(`/api/myforms/responses/${SF.rid}/files/${b.dataset.fdel}`); const gone = files.find(x => x.id === +b.dataset.fdel); files = files.filter(x => x.id !== +b.dataset.fdel); redrawFiles(gone.qid); } catch (e) { showToast(e.message, 'error', 5000); } });
  const changed = qid => { document.getElementById('sf-err' + qid).textContent = ''; SF.dirty = true; if (mine.status !== 'inprogress') return; backup.put(); clearTimeout(SF.saver); SF.saver = setTimeout(save, 1500); };
  const save = async () => {
    if (!SF.dirty || mine.status !== 'inprogress') return; SF.dirty = false;
    const s = document.getElementById('sf-saved');
    try {
      await Api.put(`/api/myforms/responses/${SF.rid}/draft`, { answers: SF.ans }); backup.drop();
      if (s) { s.textContent = 'Saved ' + new Date().toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' }); s.classList.remove('text-danger'); }
    } catch (e) {
      SF.dirty = true;
      if (s && e.status === 0) { s.textContent = '⚠ Not saved: no connection. Your answers are kept on this device and will be saved when you are back online.'; s.classList.add('text-danger'); }
    }
  };
  if (SF.onOnline) window.removeEventListener('online', SF.onOnline);
  SF.onOnline = () => { if (document.getElementById('sf-submit')?.isConnected) save(); else window.removeEventListener('online', SF.onOnline); };
  window.addEventListener('online', SF.onOnline);                                        // back online: save at once, not on the next 15-second tick
  if (SF.dirty && navigator.onLine) SF.saver = setTimeout(save, 800);                   // answers brought back from this device: send them now
  const submit = async auto => {
    const btn = document.getElementById('sf-submit'); if (btn) btn.disabled = true;
    try {
      const r = await Api.post(`/api/myforms/responses/${SF.rid}/submit`, { answers: SF.ans });
      backup.drop(); sfStop(); showToast(r.timed_out ? 'Time was up: your saved answers were submitted.' : (editing ? 'Changes saved' : 'Submitted. Thank you!'), 'success', 4000); sfReload();
    } catch (e) {
      if (btn) btn.disabled = false;
      const errs = e.data && e.data.errors;
      if (errs) { Object.entries(errs).forEach(([id, m]) => { const t = document.getElementById('sf-err' + id); if (t) t.textContent = m; }); document.getElementById('sf-gerr').textContent = e.message; const first = Object.keys(errs)[0]; document.getElementById('sf-q' + first)?.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
      else { document.getElementById('sf-gerr').textContent = e.status === 0 ? 'No connection, so it was not submitted. Your answers are kept: press Submit again when you are back online.' : e.message; if (auto && e.status !== 0) sfReload(); }
    }
  };
  draw();
  document.getElementById('sf-submit').onclick = () => submit(false);
  if (mine.ends_at) {                                                                    // the timer: red in the last minute, submits by itself at zero
    const end = new Date(mine.ends_at).getTime();
    const tick = () => { const t = document.getElementById('sf-timer'); if (!t || !t.isConnected) return sfStop(); const left = Math.max(0, Math.round((end - (Date.now() + SF.skew)) / 1000));
      t.textContent = `⏱ ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')} left`; t.classList.toggle('hot', left <= 60); if (left === 0) { sfStop(); submit(true); } };
    tick(); SF.timer = setInterval(tick, 1000);
  }
  if (mine.status === 'inprogress') SF.timer = SF.timer || setInterval(() => { if (!document.getElementById('sf-submit')?.isConnected) return sfStop(); save(); }, 15000);
}
