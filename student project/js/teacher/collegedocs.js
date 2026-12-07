/* ====== TEACHER PANEL (admins only): College documents the search-bar assistant answers from, and who the admins are ====== */

async function teacherCollegeDocs(body) {
  body.innerHTML = '<div id="cd-body"></div>'; const host = document.getElementById('cd-body'); loading(host);
  let d, admins; try { [d, admins] = await Promise.all([Api.get('/api/college-ai/docs'), Api.get('/api/college-ai/admins')]); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (!host.isConnected) return;
  host.innerHTML = `<div class="chat-notice">Documents you add here are what the <b>college assistant</b> (the search bar at the top) answers from. It quotes them with the document name and page, so upload the real rules, fee structure, circulars and calendars. Students and teachers can ask it questions; only admins can add or remove documents.</div>
    <div class="card ss-card"><h3>Add a college document</h3>
      <div class="ss-form"><label>Title<input id="cd-title" placeholder="e.g. Hostel rules and fees 2026-27" /></label>
        <label>Category<select id="cd-cat">${Object.entries(d.categories).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
        <label>For<select id="cd-dept"><option value="">All departments</option>${d.departments.map(x => `<option>${esc(x)}</option>`).join('')}</select></label>
        <label>File<input id="cd-file" type="file" accept=".pdf,.docx,.pptx,.txt,.png,.jpg,.jpeg" /></label>
        <button class="btn btn-primary btn-sm" id="cd-add">Add the document</button></div>
      <p class="muted small">PDF, Word, PowerPoint, text or a photo, up to 30 MB. A scanned PDF or a photo is read with text recognition, which can make mistakes, so a text PDF is better.</p><div class="portal-error" id="cd-err" role="alert"></div></div>
    <div class="card ss-card"><h3>Documents the assistant knows (${d.docs.length})</h3>${d.docs.length ? `<div class="table-wrap"><table class="ss-table"><thead><tr><th>Document</th><th>Category</th><th>For</th><th>Pages</th><th>Status</th><th>Added</th><th></th></tr></thead><tbody>
      ${d.docs.map(x => `<tr><td><b>${esc(x.title)}</b><div class="small muted">${esc(x.filename)}</div></td><td>${esc(x.category_name)}</td><td>${esc(x.dept)}</td><td>${x.pages || '–'}</td>
        <td>${x.status === 'ready' ? `<span class="chip chip-success">Ready</span>${x.note ? `<div class="small muted">${esc(x.note)}</div>` : ''}` : x.status === 'failed' ? `<span class="chip chip-danger">Could not read</span><div class="small muted">${esc(x.note)}</div>` : '<span class="chip chip-warning">Reading…</span>'}</td>
        <td>${esc(x.date)}</td><td class="ss-bact"><button class="btn btn-secondary btn-sm" data-open="${x.id}" data-name="${esc(x.filename || x.title)}">Open</button><button class="icon-btn" data-del="${x.id}" aria-label="Remove this document">🗑</button></td></tr>`).join('')}</tbody></table></div>`
        : empty('📚', 'No college document yet', 'Add the first one above and the assistant can answer from it.')}</div>
    <div class="card ss-card"><h3>Admins</h3><p class="muted small">Admins can add and remove college documents. Tick a teacher to make them an admin. There is always at least one admin.</p>
      ${admins.map(a => `<label class="check-row"><input type="checkbox" data-admin="${a.id}" ${a.admin ? 'checked' : ''} /> ${esc(a.name)} <span class="muted small">${esc(a.email)} · ${esc(a.department)}${a.me ? ' · you' : ''}</span></label>`).join('')}</div>`;
  if (d.docs.some(x => x.status === 'processing')) setTimeout(() => document.getElementById('cd-body') && teacherCollegeDocs(body), 2500);
  document.getElementById('cd-add').onclick = ev => act(ev.target, async () => {
    const f = document.getElementById('cd-file').files[0]; if (!f) throw new Error('Choose the file first.');
    const title = document.getElementById('cd-title').value.trim() || f.name.replace(/\.[^.]+$/, '');
    const fd = new FormData(); fd.append('title', title); fd.append('category', document.getElementById('cd-cat').value); fd.append('dept', document.getElementById('cd-dept').value); fd.append('file', f);
    await Api.post('/api/college-ai/docs', fd); showToast('Added. The assistant can use it in a moment.', 'success', 4000); teacherCollegeDocs(body);
  }, document.getElementById('cd-err'));
  host.querySelectorAll('[data-open]').forEach(b => b.onclick = () => openFile(`/api/college-ai/docs/${b.dataset.open}/file`, b.dataset.name));
  host.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { if (await uiConfirm('Remove this document? The assistant will stop answering from it.')) act(b, async () => { await Api.del('/api/college-ai/docs/' + b.dataset.del); teacherCollegeDocs(body); }); });
  host.querySelectorAll('[data-admin]').forEach(c => c.onchange = () => Api.put('/api/college-ai/admins/' + c.dataset.admin, { admin: c.checked }).then(() => showToast(c.checked ? 'Made an admin.' : 'No longer an admin.', 'success', 2500)).catch(e => { c.checked = !c.checked; showToast(e.message, 'error', 5000); }));
}
