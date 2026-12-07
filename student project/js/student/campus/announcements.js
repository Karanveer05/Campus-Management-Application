/* ====== STUDENT PANEL: announcements ====== */

Object.assign(ServerPages, {
  async announcements() {
    const el = document.getElementById('page-announcements');
    el.innerHTML = pageHero('Notice Board', 'Messages from your teachers') + '<div class="page-body" id="st-an"></div>';
    const box = document.getElementById('st-an'); loading(box);
    try {
      const items = await Api.get('/api/announcements/mine');
      box.innerHTML = items.length ? items.map(a => `<div class="card"><strong>${a.new ? '🔵 ' : ''}${esc(a.title)}</strong>${a.new ? ' <span class="chip chip-primary">New</span>' : ''}
        <span class="muted">· ${esc(a.teacher)} · ${fmtDT(a.created_at)}</span><p>${esc(a.body).replace(/\n/g, '<br>')}</p>
        ${(a.files || []).map(f => `<div><button class="ex-link" data-af="${f.id}" data-name="${esc(f.name)}">📎 ${esc(f.name)}</button> <small class="muted">${Math.round(f.size / 1024)} KB</small></div>`).join('')}</div>`).join('') : empty('📢', 'No announcements');
      box.querySelectorAll('[data-af]').forEach(b => b.onclick = () => openFile('/api/announcements/files/' + b.dataset.af, b.dataset.name));
      Notifs.refresh();
    } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  },
});
