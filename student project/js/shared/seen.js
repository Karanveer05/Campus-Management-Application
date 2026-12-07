/* ====== WHO HAS SEEN IT: one window for every notice (owner, HOD, teacher) — seen / not seen / confirmed, with search ======
   d = { title, requires_ack, recipients: [{ name, id_text, group, read_at, acked_at }] } */

function seenModal(d) {
  const all = d.recipients, seen = all.filter(p => p.read_at), unseen = all.filter(p => !p.read_at), acked = all.filter(p => p.acked_at);
  const pct = all.length ? Math.round(100 * seen.length / all.length) : 0;
  let tab = unseen.length ? 'unseen' : 'seen', q = '';
  const when = iso => iso ? new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '';
  openModal(`<h3>Who has seen “${esc(d.title)}”</h3>
    <div class="seen-sum"><div class="seen-bar"><i style="width:${pct}%"></i></div>
      <span><b>${seen.length}</b> of ${all.length} have seen it (${pct}%)${d.requires_ack ? ` · <b>${acked.length}</b> confirmed` : ''} · <b>${unseen.length}</b> not yet</span></div>
    <div class="seg hod-tabs seen-tabs">${[['unseen', `Not seen (${unseen.length})`], ['seen', `Seen (${seen.length})`], ...(d.requires_ack ? [['nack', `Seen, not confirmed (${seen.length - acked.length})`]] : []), ['all', `Everyone (${all.length})`]]
      .map(([k, l]) => `<button data-st="${k}">${l}</button>`).join('')}</div>
    <input id="seen-q" type="search" class="seen-q" placeholder="Search name, ID or class" aria-label="Search">
    <div class="seen-list" id="seen-list"></div>
    <div class="modal-actions"><button class="btn btn-secondary" id="seen-copy">Copy names of those who have not seen it</button><button class="btn btn-primary" onclick="closeModal()">Close</button></div>`);
  const draw = () => {
    document.querySelectorAll('[data-st]').forEach(b => b.classList.toggle('on', b.dataset.st === tab));
    const rows = (tab === 'seen' ? seen : tab === 'unseen' ? unseen : tab === 'nack' ? seen.filter(p => !p.acked_at) : all)
      .filter(p => !q || `${p.name} ${p.id_text} ${p.group}`.toLowerCase().includes(q));
    document.getElementById('seen-list').innerHTML = rows.length ? `<table class="ss-table"><thead><tr><th>Name</th><th>ID</th><th>Class / Dept</th><th>Seen</th>${d.requires_ack ? '<th>Confirmed</th>' : ''}</tr></thead><tbody>
      ${rows.map(p => `<tr><td>${esc(p.name)}</td><td>${esc(p.id_text || '')}</td><td>${esc(p.group || '')}</td><td>${p.read_at ? '✅ ' + esc(when(p.read_at)) : '<span class="ex-neg">Not yet</span>'}</td>
        ${d.requires_ack ? `<td>${p.acked_at ? '✅ ' + esc(when(p.acked_at)) : '—'}</td>` : ''}</tr>`).join('')}</tbody></table>`
      : `<p class="muted">${tab === 'unseen' ? 'Everyone has seen it. 🎉' : 'Nobody here.'}</p>`;
  };
  document.querySelectorAll('[data-st]').forEach(b => b.onclick = () => { tab = b.dataset.st; draw(); });
  document.getElementById('seen-q').oninput = e => { q = e.target.value.trim().toLowerCase(); draw(); };
  document.getElementById('seen-copy').onclick = () => navigator.clipboard?.writeText(unseen.map(p => `${p.name}${p.id_text ? ' (' + p.id_text + ')' : ''}`).join('\n'))
    .then(() => showToast(`${unseen.length} name${unseen.length === 1 ? '' : 's'} copied`, 'success', 2000));
  draw();
}
