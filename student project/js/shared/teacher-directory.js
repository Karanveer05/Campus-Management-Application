/* ====== TEACHERS GRID (both panels): search, cards, details ====== */

async function renderTeacherDirectory(el) {
  el.innerHTML =
    `<div class="page-body"><div class="card dt-head2"><h3>Teachers Grid</h3><input id="td-q" class="dt-search" type="search" placeholder="Search by name, department or subject" autocomplete="off" aria-label="Search teachers"></div>
     <div id="td-list" class="mt"></div></div>`;
  const list = document.getElementById('td-list');
  const load = async () => {
    loading(list);
    try {
      const q = document.getElementById('td-q').value.trim();
      const rows = await Api.get('/api/teachers' + (q ? '?q=' + encodeURIComponent(q) : ''));
      list.innerHTML = rows.length ? `<div class="tdir-grid">${rows.map(t => `
        <div class="card tdir-card">
          <div class="tdir-id"><a href="javascript:void 0" class="link">${esc(t.teacher_id)}</a>${pill('Active', 'success')}</div>
          <div class="tdir-top">${Avatar.html(t.user_id, t.name, t.has_avatar, 52)}
            <div><strong>${esc(t.name)}</strong> ${t.is_my_mentor ? chip('Your mentor', 'primary') : ''}<div class="muted">${esc(t.department)}</div></div></div>
          <dl class="kv">
            ${t.public_contact ? `<dt>Email</dt><dd>${esc(t.public_contact)}</dd>` : ''}${t.phone ? `<dt>Phone</dt><dd>${esc(t.phone)}</dd>` : ''}
            ${t.office_hours ? `<dt>Office hours</dt><dd>${esc(t.office_hours)}</dd>` : ''}${t.cabin ? `<dt>Cabin</dt><dd>${esc(t.cabin)}</dd>` : ''}
          </dl>
          <div class="tdir-foot"><span class="chips">${t.subjects.slice(0, 2).map(s => `<span class="chip chip-danger-soft">${esc(s)}</span>`).join('')}</span>
            <span class="btn-pair">${Portal.user.role === 'student' ? `<button class="btn btn-primary btn-sm" data-msg="${t.user_id}">Message</button>` : ''}<button class="btn btn-secondary btn-sm" data-view="${t.user_id}">View Details</button></span></div>
        </div>`).join('')}</div>` : empty('🔍', q ? 'No teacher matches your search' : 'No teachers yet');
      Avatar.hydrate(list);
      list.querySelectorAll('[data-msg]').forEach(b => b.onclick = () => Chat.openWith(+b.dataset.msg));
      list.querySelectorAll('[data-view]').forEach(b => b.onclick = () => {
        const t = rows.find(r => r.user_id == b.dataset.view);
        openModal(`<div class="tdir-top big">${Avatar.html(t.user_id, t.name, t.has_avatar, 72)}<div><h3>${esc(t.name)}</h3><div class="muted">${esc(t.department)} · ${esc(t.teacher_id)}</div></div></div>
          ${t.bio ? `<p>${esc(t.bio)}</p>` : ''}<dl class="kv">
          <dt>Subjects</dt><dd>${esc(t.subjects.join(', ') || '—')}</dd><dt>Office hours</dt><dd>${esc(t.office_hours || '—')}</dd><dt>Cabin</dt><dd>${esc(t.cabin || '—')}</dd>
          <dt>Email</dt><dd>${t.public_contact ? `<a class="link" href="mailto:${esc(t.public_contact)}">${esc(t.public_contact)}</a>` : '—'}</dd><dt>Phone</dt><dd>${esc(t.phone || 'Not shared')}</dd></dl>
          <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`);
        Avatar.hydrate(document.getElementById('modal-box'));
      });
    } catch (e) { list.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  };
  let timer; document.getElementById('td-q').oninput = () => { clearTimeout(timer); timer = setTimeout(load, 300); };
  load();
}
