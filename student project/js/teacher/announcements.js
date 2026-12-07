/* ====== TEACHER PANEL: announcements ====== */

async function teacherAnnouncements(body) {
  body.innerHTML = `<div class="card form-card"><h3>New announcement</h3>
    <div class="portal-field"><label for="an-title">Title *</label><input id="an-title" maxlength="200"></div>
    <div class="portal-field"><label for="an-body">Message *</label><textarea id="an-body" rows="4" maxlength="5000"></textarea></div>
    ${audienceHtml('an')}<div class="portal-error" id="an-err" role="alert"></div>
    <button class="btn btn-primary" id="an-send">Send</button></div>
    <h3 class="section-title">Sent</h3><div id="an-list"></div>`;
  bindAudiencePreview('an');
  document.getElementById('an-send').onclick = ev => {
    const title = document.getElementById('an-title').value.trim(), text = document.getElementById('an-body').value.trim(), aud = readAudience('an');
    const err = document.getElementById('an-err');
    if (!title || !text) return void (err.textContent = 'Title and message are required');
    if (!Object.keys(aud).length) return void (err.textContent = 'Choose who should receive it');
    act(ev.target, async () => { const r = await Api.post('/api/announcements', { title, body: text, audience: aud });
      showToast(`Sent to ${r.recipients} student${r.recipients === 1 ? '' : 's'}`, 'success'); teacherAnnouncements(body); }, err);
  };
  const list = document.getElementById('an-list'); loading(list);
  try {
    const items = await Api.get('/api/announcements/sent');
    list.innerHTML = items.length ? items.map(a => `<div class="card"><strong>${esc(a.title)}</strong> <span class="muted">· ${fmtDT(a.created_at)}</span>
      <p>${esc(a.body)}</p><small class="muted">${a.read} of ${a.recipients} students have seen it</small><div class="seen-bar" style="margin:4px 0 6px"><i style="width:${a.recipients ? Math.round(100 * a.read / a.recipients) : 0}%"></i></div>
      <button class="btn btn-secondary btn-sm" data-seen="${a.id}">Who has seen it</button></div>`).join('') : empty('📢', 'No announcements yet');
    list.querySelectorAll('[data-seen]').forEach(b => b.onclick = () => act(b, async () => seenModal(await Api.get(`/api/announcements/${b.dataset.seen}/recipients`))));
  } catch (e) { list.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}
