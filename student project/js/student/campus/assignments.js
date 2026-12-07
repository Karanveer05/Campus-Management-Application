/* ====== STUDENT PANEL: assignments ====== */

Object.assign(ServerPages, {
  async assignments() {
    const el = document.getElementById('page-assignments');
    el.innerHTML = pageHero('Home Work', 'Work sent to you by your teachers') + '<div class="page-body" id="st-as"></div>';
    const box = document.getElementById('st-as'); loading(box);
    try {
      const items = await Api.get('/api/assignments/mine');
      const order = { overdue: 0, pending: 1, late: 2, submitted: 3, reviewed: 4 };
      items.sort((a, b) => order[a.status] - order[b.status] || new Date(a.due_at) - new Date(b.due_at));
      const open = items.filter(a => a.status === 'pending' || a.status === 'overdue').length;
      box.innerHTML = `<p class="muted">${open} to do · ${items.length} total</p>` + (items.length ? items.map(a => `
        <div class="card tt-row clickable" data-open="${a.id}" tabindex="0" role="button">
          <span class="tt-main"><strong>${esc(a.title)}</strong> ${chip(a.subject)}
            <div class="muted">${esc(a.teacher)} · Due ${fmtDT(a.due_at)} ${['pending', 'overdue'].includes(a.status) ? '· ' + timeLeft(a.due_at) : ''}</div></span>
          ${a.submission?.marks != null ? chip(`${a.submission.marks}${a.max_marks ? '/' + a.max_marks : ''}`, 'primary') : ''}
          ${statusChip(a.status)}</div>`).join('') : empty('🎉', 'No assignments yet', 'When a teacher sends you one, it will show up here.'));
      box.querySelectorAll('[data-open]').forEach(r => {
        const go = () => assignmentModal(items.find(a => a.id == r.dataset.open));
        r.onclick = go; r.onkeydown = e => { if (e.key === 'Enter') go(); };
      });
    } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  },
});

function assignmentModal(a) {
  const canSubmit = !a.submission || a.allow_resubmit;
  const s = a.submission;
  openModal(`<h3>${esc(a.title)}</h3>
    <p class="muted">${esc(a.subject)} · ${esc(a.teacher)} · Due ${fmtDT(a.due_at)} ${!s ? '· ' + timeLeft(a.due_at) : ''} ${statusChip(a.status)}${a.max_marks ? ` · ${a.max_marks} marks` : ''}</p>
    ${a.description ? `<p class="prewrap">${esc(a.description)}</p>` : ''}
    ${a.file_name ? `<button class="btn btn-secondary btn-sm" id="am-dl">⬇ ${esc(a.file_name)}</button>` : ''}
    ${s ? `<div class="card sub-body"><strong>Your submission</strong> <span class="muted">${fmtDT(s.submitted_at)}${s.is_late ? ' (late)' : ''}</span>
      ${s.text ? `<p class="prewrap">${esc(s.text)}</p>` : ''}${s.file_name ? `<div class="muted">📎 ${esc(s.file_name)}</div>` : ''}
      ${s.reviewed_at ? `<div><strong>Marks:</strong> ${s.marks ?? '—'}${a.max_marks ? '/' + a.max_marks : ''}${s.feedback ? `<p class="prewrap"><strong>Feedback:</strong> ${esc(s.feedback)}</p>` : ''}</div>` : ''}</div>` : ''}
    ${canSubmit ? `<div class="portal-field"><label for="sb-text">${s ? 'Update your answer' : 'Your answer'}</label><textarea id="sb-text" rows="4" maxlength="20000">${esc(s?.text || '')}</textarea></div>
      <div class="portal-field"><label for="sb-file">Attach a file (PDF, DOC/DOCX, JPG, PNG · max 10 MB)</label><input id="sb-file" type="file" accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"></div>
      ${s && a.status !== 'reviewed' ? '' : ''}${s?.reviewed_at ? '<p class="muted">Resubmitting will clear your current marks until it is reviewed again.</p>' : ''}
      <div class="portal-error" id="sb-err" role="alert"></div>` : '<p class="muted">Resubmission is turned off for this assignment.</p>'}
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button>
      ${canSubmit ? `<button class="btn btn-primary" id="sb-go">${s ? 'Resubmit' : 'Submit'}</button>` : ''}</div>`);
  document.getElementById('am-dl')?.addEventListener('click', () => openFile(`/api/assignments/${a.id}/file`, a.file_name));
  document.getElementById('sb-go')?.addEventListener('click', ev => {
    const fd = new FormData(); fd.append('text', document.getElementById('sb-text').value);
    const f = document.getElementById('sb-file').files[0]; if (f) fd.append('file', f);
    act(ev.target, async () => {
      const r = await Api.post(`/api/assignments/${a.id}/submit`, fd);
      closeModal(); showToast(r.status === 'late' ? 'Submitted (marked late)' : 'Submitted!', r.status === 'late' ? 'warning' : 'success'); ServerPages.assignments(); Notifs.refresh();
    }, document.getElementById('sb-err'));
  });
}
