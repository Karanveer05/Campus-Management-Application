/* ====== OWNER PANEL: notices to staff (and the teacher-side page that shows them) ====== */

const ON = { links: [] };

async function ownerNotices(body) {
  let depts = []; try { depts = (await Api.get('/api/owner/departments')).items; } catch (e) { /* the form still works */ }
  ON.links = [];
  body.innerHTML = `<div class="card ss-card"><h3>New notice</h3>
      <div class="portal-field"><label for="on-title">Title *</label><input id="on-title" maxlength="200" placeholder="Exam schedule for the odd semester" /></div>
      <div class="portal-field"><label for="on-body">Message</label><textarea id="on-body" rows="4" maxlength="20000" placeholder="Write the details here"></textarea></div>
      <div class="portal-field"><label>Links</label><div id="on-links"></div><button class="ex-link" id="on-addlink">+ Add a link</button></div>
      <div class="portal-field"><label for="on-files">Files (PDF, Excel, Word, images; up to 5)</label><input id="on-files" type="file" multiple accept=".pdf,.xlsx,.xls,.csv,.doc,.docx,.pptx,.txt,.jpg,.jpeg,.png" /></div>
      <div class="portal-grid"><div class="portal-field"><label for="on-prio">Priority</label><select id="on-prio"><option value="normal">Normal</option><option value="important">Important</option><option value="urgent">Urgent</option></select></div>
        <div class="portal-field"><label for="on-exp">Stops showing on (optional)</label><input id="on-exp" type="datetime-local" /></div></div>
      <div class="portal-field"><label for="on-scope">Send to</label><select id="on-scope"><option value="all">All HODs and teachers</option><option value="hods">All HODs only</option><option value="teachers">Teachers only (not HODs)</option></select></div>
      <div class="portal-field"><label>Only these departments (leave empty for all)</label><div class="gp-chips" id="on-depts">${depts.map(d => `<button type="button" class="ss-daychip" data-d="${esc(d.code)}">${esc(d.code)}</button>`).join('')}</div></div>
      <label class="check-row"><input type="checkbox" id="on-ack" /> People must press “I have read this” (you see who has)</label>
      <div class="portal-error" id="on-err" role="alert"></div><button class="btn btn-primary" id="on-send">Send notice</button></div>
    <div id="on-list" class="mt"></div>`;
  const drawLinks = () => { document.getElementById('on-links').innerHTML = ON.links.map((l, i) => `<div class="o-link"><input data-ll="${i}" placeholder="Label" value="${esc(l.label)}" /><input data-lu="${i}" placeholder="https://…" value="${esc(l.url)}" /><button class="ex-link danger" data-ld="${i}">✕</button></div>`).join('');
    body.querySelectorAll('[data-ll]').forEach(i => i.oninput = () => { ON.links[+i.dataset.ll].label = i.value; }); body.querySelectorAll('[data-lu]').forEach(i => i.oninput = () => { ON.links[+i.dataset.lu].url = i.value; });
    body.querySelectorAll('[data-ld]').forEach(b => b.onclick = () => { ON.links.splice(+b.dataset.ld, 1); drawLinks(); }); };
  document.getElementById('on-addlink').onclick = () => { ON.links.push({ label: '', url: '' }); drawLinks(); };
  body.querySelectorAll('#on-depts [data-d]').forEach(b => b.onclick = () => b.classList.toggle('on'));
  document.getElementById('on-send').onclick = ev => act(ev.target, async () => {
    if (!oVal('on-title')) throw new Error('Give the notice a title.');
    const fd = new FormData(), picked = [...body.querySelectorAll('#on-depts .on')].map(b => b.dataset.d);
    fd.append('title', oVal('on-title')); fd.append('body', document.getElementById('on-body').value); fd.append('priority', oVal('on-prio')); fd.append('requires_ack', document.getElementById('on-ack').checked);
    if (oVal('on-exp')) fd.append('expires_at', new Date(oVal('on-exp')).toISOString());
    fd.append('audience', JSON.stringify({ scope: oVal('on-scope'), departments: picked })); fd.append('links', JSON.stringify(ON.links.filter(l => l.url.trim())));
    [...document.getElementById('on-files').files].forEach(f => fd.append('files', f));
    const r = await Api.post('/api/owner/notices', fd); showToast(`Sent to ${r.sent} ${r.sent === 1 ? 'person' : 'people'}`, 'success', 3500); ownerNotices(body);
  }, document.getElementById('on-err'));
  const r = await Api.get('/api/owner/notices').catch(() => ({ items: [] }));
  document.getElementById('on-list').innerHTML = `<h3 class="section-title">Notices you sent</h3>${r.items.length ? r.items.map(n => `<div class="card ss-card o-notice"><div class="ss-head"><div><b>${esc(n.title)}</b> ${n.priority !== 'normal' ? `<span class="chip chip-${n.priority === 'urgent' ? 'danger' : 'warning'}">${n.priority}</span>` : ''}<br><small class="muted">${esc(oWhen(n.created_at))} · to ${esc(n.audience)}</small></div>
      <div class="o-acts"><button class="btn btn-secondary btn-sm" data-nview="${n.id}">Who has seen it</button><button class="btn btn-secondary btn-sm danger" data-ndel="${n.id}">Withdraw</button></div></div>
      <div class="ex-prog thin"><i style="width:${n.sent ? Math.round(100 * n.read / n.sent) : 0}%"></i></div><small class="muted">${n.read} of ${n.sent} read${n.requires_ack ? ` · ${n.acked} acknowledged` : ''}${n.files.length ? ` · ${n.files.length} file(s)` : ''}${n.links.length ? ` · ${n.links.length} link(s)` : ''}</small></div>`).join('') : empty('📣', 'No notices yet', 'Write one above.')}`;
  document.querySelectorAll('[data-ndel]').forEach(b => b.onclick = async () => { if (await uiConfirm('Withdraw this notice? It disappears for everyone, with its files.')) Api.del('/api/owner/notices/' + b.dataset.ndel).then(() => ownerNotices(body)).catch(oErr); });
  document.querySelectorAll('[data-nview]').forEach(b => b.onclick = async () => { try { const d = await Api.get('/api/owner/notices/' + b.dataset.nview);
    seenModal({ title: d.title, requires_ack: d.requires_ack, recipients: d.recipients.map(p => ({ name: p.name, id_text: p.staff_id, group: p.department, read_at: p.read_at, acked_at: p.acked_at })) }); } catch (e) { oErr(e); } });
}

/* ---------------------------------------------------------------- what a teacher or HOD sees */
async function teacherNotices(body) {
  let r; try { r = await Api.get('/api/staff-notices'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  body.innerHTML = r.items.length ? `<p class="muted small">${r.unread} unread${r.to_acknowledge ? ` · ${r.to_acknowledge} waiting for you to confirm` : ''}</p>${r.items.map(n => `<div class="card ss-card o-notice ${n.read ? '' : 'unread'} ${n.expired ? 'old' : ''}" data-n="${n.id}">
      <div class="ss-head"><div><b>${n.read ? '' : '🔵 '}${esc(n.title)}</b> ${n.priority !== 'normal' ? `<span class="chip chip-${n.priority === 'urgent' ? 'danger' : 'warning'}">${n.priority}</span>` : ''}${n.expired ? ' <span class="chip chip-neutral">Expired</span>' : ''}<br><small class="muted">From ${esc(n.from)} · ${esc(oWhen(n.created_at))}</small></div></div>
      ${n.body ? `<p class="o-body">${esc(n.body).replace(/\n/g, '<br>')}</p>` : ''}${n.links.map(l => `<div><a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">🔗 ${esc(l.label)}</a></div>`).join('')}
      ${n.files.map(f => `<div><button class="ex-link" data-file="${f.id}|${esc(f.name)}">📎 ${esc(f.name)}</button> <small class="muted">${Math.round(f.size / 1024)} KB</small></div>`).join('')}
      ${n.requires_ack ? (n.acked ? '<p class="ex-pos">✔ You confirmed you read this.</p>' : `<button class="btn btn-primary btn-sm" data-ack="${n.id}">I have read this</button>`) : ''}</div>`).join('')}`
    : empty('📭', 'No notices yet', 'Notices from the owner and your HOD show here.');
  body.querySelectorAll('[data-file]').forEach(b => b.onclick = () => { const [id, name] = b.dataset.file.split('|'); openFile('/api/staff-notices/files/' + id, name); });
  body.querySelectorAll('[data-ack]').forEach(b => b.onclick = () => Api.post(`/api/staff-notices/${b.dataset.ack}/ack`).then(() => teacherNotices(body)).catch(oErr));
  Promise.all(r.items.filter(n => !n.read).map(n => Api.post(`/api/staff-notices/${n.id}/read`).catch(() => {}))).then(() => Notifs.badges());        // opening the page counts as reading
}
