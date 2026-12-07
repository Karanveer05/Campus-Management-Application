/* ====== STUDENT PANEL: Notes & Files (real uploads, by subject; Self Study reads them automatically) ====== */

const NF = { subject: 'All', type: 'all', data: null };
const nfIcon = ext => ({ pdf: '📄', docx: '📝', pptx: '📊', txt: '📃', png: '🖼️', jpg: '🖼️', jpeg: '🖼️' })[ext] || '📁';
const nfSize = n => n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';

ServerPages.notes = async function () {
  const el = document.getElementById('page-notes');
  el.innerHTML = pageHead('Notes & Files', ['Dashboard', 'Personal', 'Notes & Files']) + '<div class="page-body"><div id="nf-body"></div></div>';
  const host = document.getElementById('nf-body'); loading(host);
  try { NF.data = await Api.get('/api/files'); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;
  nfDraw(host);
  if (NF.data.files.some(f => f.study && f.study.status === 'processing')) setTimeout(() => document.getElementById('nf-body') === host && ServerPages.notes(), 2500);
};

function nfDraw(host) {
  const d = NF.data, kinds = d.kinds;
  const subjects = [...new Set(d.files.map(f => f.subject))];
  if (NF.subject !== 'All' && !subjects.includes(NF.subject)) NF.subject = 'All';
  const shown = d.files.filter(f => (NF.subject === 'All' || f.subject === NF.subject) && (NF.type === 'all' || f.kind === NF.type));
  host.innerHTML = `
    <div class="chat-notice">Notes, assignments and previous year papers you upload here with a subject are used by <b>Self Study</b> on their own: notes feed the daily quiz and “Ask about a topic”, and PYQs feed “Previous papers” (weightage, repeated questions, strategy).</div>
    <div class="card ss-card"><h3>Upload a file</h3>
      <div class="ss-form"><label>File<input id="nf-file" type="file" accept=".pdf,.docx,.pptx,.txt,.png,.jpg,.jpeg" /></label>
        <label>Title<input id="nf-title" placeholder="e.g. DAA Unit 2 notes" /></label>
        <label>Subject<select id="nf-subject">${d.subjects.map(s => `<option>${esc(s)}</option>`).join('')}<option>Other</option></select></label>
        <label>Type<select id="nf-kind">${Object.entries(kinds).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
        <span id="nf-pyq" style="display:none" class="ss-form"><label>Exam<select id="nf-exam">${Object.entries(SS_EXAMS).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select></label>
          <label>Year<input id="nf-year" type="number" min="1990" max="2100" style="width:90px" placeholder="${new Date().getFullYear() - 1}" /></label></span>
        <label class="check-row" id="nf-sharewrap"><input id="nf-share" type="checkbox" /> Share with my class</label>
        <button class="btn btn-primary btn-sm" id="nf-add">Upload</button></div>
      <p class="muted small" id="nf-hint"></p><div class="portal-error" id="nf-err" role="alert"></div></div>
    <div class="chip-group" style="margin:14px 0"><button class="chip ${NF.subject === 'All' ? 'active' : ''}" data-subj="All">📚 All</button>${subjects.map(s => `<button class="chip ${NF.subject === s ? 'active' : ''}" data-subj="${esc(s)}">${esc(s)}</button>`).join('')}</div>
    <div class="ss-tabs" role="tablist">${[['all', 'All files'], ...Object.entries(kinds)].map(([k, v]) => `<button class="ss-tab ${NF.type === k ? 'active' : ''}" data-type="${k}">${esc(v)}</button>`).join('')}</div>
    ${shown.length ? `<div class="notes-grid">${shown.map(nfCard).join('')}</div>` : empty('📭', d.files.length ? 'No files here' : 'No files yet', 'Upload your notes, PYQs and assignments above.')}`;
  const kind = host.querySelector('#nf-kind'), subj = host.querySelector('#nf-subject');
  const sync = () => {
    host.querySelector('#nf-pyq').style.display = kind.value === 'pyq' ? 'contents' : 'none';
    const used = subj.value !== 'Other' && ['notes', 'assignment', 'pyq'].includes(kind.value);
    host.querySelector('#nf-sharewrap').style.display = used ? '' : 'none';
    host.querySelector('#nf-hint').textContent = used ? (kind.value === 'pyq' ? 'Self Study will read the questions and add this paper to the weightage and repeated-question analysis.' : 'Self Study will read this file and use it for quizzes and “Ask about a topic”.')
      : 'This file is only stored; Self Study does not use it. Choose a subject and the type Notes, Assignment or PYQ to use it.';
  };
  kind.onchange = sync; subj.onchange = sync; sync();
  host.querySelector('#nf-file').onchange = e => { const f = e.target.files[0], t = host.querySelector('#nf-title'); if (f && !t.value) t.value = f.name.replace(/\.[^.]+$/, ''); };
  host.querySelector('#nf-add').onclick = ev => act(ev.target, async () => {
    const f = host.querySelector('#nf-file').files[0]; if (!f) throw new Error('Choose a file first.');
    const fd = new FormData(); fd.append('file', f); fd.append('title', host.querySelector('#nf-title').value); fd.append('subject', subj.value); fd.append('kind', kind.value);
    if (kind.value === 'pyq') { fd.append('exam', host.querySelector('#nf-exam').value); const y = host.querySelector('#nf-year').value; if (y) fd.append('year', y); }
    if (host.querySelector('#nf-share').checked && host.querySelector('#nf-sharewrap').style.display !== 'none') fd.append('share', 'true');
    await Api.post('/api/files', fd); showToast('Uploaded.', 'success', 3000); ServerPages.notes();
  }, host.querySelector('#nf-err'));
  host.querySelectorAll('[data-subj]').forEach(b => b.onclick = () => { NF.subject = b.dataset.subj; nfDraw(host); });
  host.querySelectorAll('[data-type]').forEach(b => b.onclick = () => { NF.type = b.dataset.type; nfDraw(host); });
  host.querySelectorAll('[data-nfget]').forEach(b => b.onclick = () => openFile(`/api/files/${b.dataset.nfget}/file`, b.dataset.name));
  host.querySelectorAll('[data-nfdel]').forEach(b => b.onclick = async () => { if (await uiConfirm('Delete this file? What Self Study made from it is removed too.')) act(b, async () => { await Api.del('/api/files/' + b.dataset.nfdel); ServerPages.notes(); }); });
  host.querySelectorAll('[data-nfshare]').forEach(b => b.onchange = () => Api.put('/api/files/' + b.dataset.nfshare, { share: b.checked }).then(() => { showToast(b.checked ? 'Shared with your class.' : 'Now only you can use it.', 'success', 2500); ServerPages.notes(); }).catch(e => { b.checked = !b.checked; showToast(e.message, 'error', 5000); }));
}

function nfCard(f) {
  const st = f.study;
  const state = !st ? '<span class="chip">Stored only</span>' : st.status === 'ready' ? `<span class="chip chip-success" title="${esc(st.note)}">Used by Self Study as ${esc(st.as)}</span>`
    : st.status === 'failed' ? `<span class="chip chip-danger">Self Study could not read it</span><div class="small muted">${esc(st.note)}</div>` : '<span class="chip chip-warning">Self Study is reading it…</span>';
  return `<div class="file-card"><div class="file-icon">${nfIcon(f.ext)}</div><div class="file-name">${esc(f.title)}</div>
    <div class="file-meta">${esc(f.subject)} · ${esc(f.kind_name)} · ${esc(f.date)} · ${nfSize(f.size)}</div><div style="margin:6px 0">${state}</div>
    ${st ? `<label class="check-row small"><input type="checkbox" data-nfshare="${f.id}" ${f.shared ? 'checked' : ''} /> Share with my class</label>` : ''}
    <div class="file-actions"><button class="btn btn-secondary btn-sm" style="flex:1" data-nfget="${f.id}" data-name="${esc(f.name)}">Open</button><button class="btn btn-danger btn-sm" data-nfdel="${f.id}" aria-label="Delete">🗑</button></div></div>`;
}
