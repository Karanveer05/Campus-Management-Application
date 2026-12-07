/* ====== TEACHER PANEL: assignments, submissions, grading ====== */

async function teacherAssignments(body) {
  body.innerHTML = `
    <div class="card form-card"><h3>New home work</h3>
      <div class="portal-grid">
        <div class="portal-field"><label for="as-title">Title *</label><input id="as-title" maxlength="200"></div>
        <div class="portal-field"><label for="as-subject">Subject *</label><input id="as-subject" maxlength="120" list="as-subjects"></div>
      </div>
      <datalist id="as-subjects">${(Portal.user.teacher.subjects || []).map(s => `<option value="${esc(s)}">`).join('')}</datalist>
      <div class="portal-field"><label for="as-desc">Description / instructions</label><textarea id="as-desc" rows="3" maxlength="10000"></textarea></div>
      <div class="portal-grid">
        <div class="portal-field"><label for="as-due">Due *</label><input id="as-due" type="datetime-local"></div>
        <div class="portal-field"><label for="as-marks">Max marks</label><input id="as-marks" type="number" min="1" max="1000"></div>
      </div>
      <div class="portal-field"><label for="as-file">Attachment (PDF, DOC/DOCX, JPG, PNG · max 10 MB)</label><input id="as-file" type="file" accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"></div>
      <label class="check"><input id="as-resubmit" type="checkbox" checked> Allow students to resubmit</label>
      ${audienceHtml('as')}
      <div class="portal-error" id="as-err" role="alert"></div>
      <button class="btn btn-primary" id="as-publish">Publish</button>
    </div>
    <div id="as-list" class="mt"></div>`;
  bindAudiencePreview('as');
  document.getElementById('as-publish').onclick = ev => {
    const g = id => document.getElementById(id).value.trim();
    if (!g('as-title') || !g('as-subject') || !g('as-due')) return void (document.getElementById('as-err').textContent = 'Title, subject and due date are required');
    const aud = readAudience('as');
    if (!Object.keys(aud).length) return void (document.getElementById('as-err').textContent = 'Choose who should receive it');
    const fd = new FormData();
    fd.append('title', g('as-title')); fd.append('subject', g('as-subject')); fd.append('description', g('as-desc'));
    fd.append('due_at', new Date(g('as-due')).toISOString()); if (g('as-marks')) fd.append('max_marks', g('as-marks'));
    fd.append('allow_resubmit', document.getElementById('as-resubmit').checked); fd.append('audience', JSON.stringify(aud));
    const f = document.getElementById('as-file').files[0]; if (f) fd.append('file', f);
    act(ev.target, async () => {
      const r = await Api.post('/api/assignments', fd);
      showToast(`Published to ${r.recipients} student${r.recipients === 1 ? '' : 's'}`, 'success');
      teacherAssignments(body);
    }, document.getElementById('as-err'));
  };
  const list = document.getElementById('as-list'); loading(list);
  try {
    const items = await Api.get('/api/assignments/sent');
    dataTable(list, { title: 'Published assignments', rows: items, searchText: a => `${a.title} ${a.subject}`,
      columns: [{ label: 'Title', cell: a => `<strong>${esc(a.title)}</strong>` }, { label: 'Subject', cell: a => chip(a.subject) }, { label: 'Class', cell: a => esc(audLabel(a.audience)) },
        { label: 'Due', cell: a => fmtDT(a.due_at) }, { label: 'Progress', cell: a => `${a.submitted}/${a.recipients} submitted` },
        { label: 'Action', cell: a => `<button class="btn btn-secondary btn-sm" data-sub="${a.id}">View submissions</button>` }],
      empty: { icon: '📝', title: 'Nothing published yet' },
      onRender: root => root.querySelectorAll('[data-sub]').forEach(b => b.onclick = () => showSubmissions(b.dataset.sub)) });
  } catch (e) { list.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}

async function showSubmissions(aid) {
  openModal('<h3>Submissions</h3><div class="skeleton"></div>');
  try {
    const { assignment: a, items } = await Api.get(`/api/assignments/${aid}/submissions`);
    document.getElementById('modal-box').innerHTML = `<h3>${esc(a.title)}</h3>
      <p class="muted">${items.filter(i => i.submission).length}/${items.length} submitted${a.max_marks ? ' · out of ' + a.max_marks : ''}</p>
      <div class="sub-list">${items.map(i => {
        const s = i.submission, st = i.student;
        return `<div class="sub-item"><div class="sub-head"><strong>${esc(st.name)}</strong>
          <span class="muted">${esc(st.branch)} ${st.year} · ${esc(st.section)}${st.subsection ? '/' + esc(st.subsection) : ''} · URN ${esc(st.urn || '-')}</span> ${statusChip(i.status)}</div>
          ${s ? `<div class="sub-body">${s.text ? `<p>${esc(s.text)}</p>` : ''}
            ${s.file_name ? `<button class="btn btn-secondary btn-sm" data-file="${s.id}" data-name="${esc(s.file_name)}">⬇ ${esc(s.file_name)}</button>` : ''}
            <div class="muted">Submitted ${fmtDT(s.submitted_at)}${s.is_late ? ' (late)' : ''}</div>
            <div class="grade-row"><input type="number" min="0" placeholder="Marks" value="${s.marks ?? ''}" data-marks="${s.id}">
              <input placeholder="Feedback" value="${esc(s.feedback || '')}" data-fb="${s.id}">
              <button class="btn btn-primary btn-sm" data-grade="${s.id}">Save</button></div></div>` : ''}</div>`;
      }).join('')}</div>
      <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`;
    document.querySelectorAll('[data-file]').forEach(b => b.onclick = () => openFile(`/api/assignments/submissions/${b.dataset.file}/file`, b.dataset.name));
    document.querySelectorAll('[data-grade]').forEach(b => b.onclick = () => act(b, async () => {
      const m = document.querySelector(`[data-marks="${b.dataset.grade}"]`).value;
      await Api.put(`/api/assignments/submissions/${b.dataset.grade}/grade`,
        { marks: m === '' ? null : +m, feedback: document.querySelector(`[data-fb="${b.dataset.grade}"]`).value || null });
      showToast('Saved', 'success');
    }));
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}
