/* ====== DATA TABLE: title + search + rows-per-page + table + "Pre 1 2 … Next" pagination ======
   columns: [{label, cell: row => trustedHtml}]   searchText: row => string   onRender(root) re-binds buttons after each draw */

function dataTable(host, { title, columns, rows, searchText = r => JSON.stringify(r), pageSize = 10, empty, onRender, toolbar = '' }) {
  const st = { q: '', page: 1, size: pageSize };
  const draw = () => {
    const q = st.q.trim().toLowerCase();
    const list = q ? rows.filter(r => searchText(r).toLowerCase().includes(q)) : rows;
    const pages = Math.max(1, Math.ceil(list.length / st.size));
    st.page = Math.min(st.page, pages);
    const slice = list.slice((st.page - 1) * st.size, st.page * st.size);
    const nums = [];
    for (let p = 1; p <= pages; p++) if (p === 1 || p === pages || Math.abs(p - st.page) <= 1) nums.push(p); else if (nums[nums.length - 1] !== '…') nums.push('…');
    host.innerHTML = `<div class="card dt">
      <header class="dt-head"><h3>${title}</h3><div class="dt-tools">${toolbar}</div></header>
      <div class="dt-bar"><label>Row per page <select class="dt-size">${[10, 25, 50].map(n => `<option ${n === st.size ? 'selected' : ''}>${n}</option>`).join('')}</select> entries</label>
        <input class="dt-search" type="search" placeholder="Search" value="${esc(st.q)}" aria-label="Search table"></div>
      ${slice.length ? `<div class="table-wrap dt-wrap"><table class="data"><thead><tr>${columns.map(c => `<th>${c.label}</th>`).join('')}</tr></thead>
        <tbody>${slice.map(r => `<tr>${columns.map(c => `<td>${c.cell(r)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
        <footer class="dt-foot"><span class="muted">Showing ${(st.page - 1) * st.size + 1}–${(st.page - 1) * st.size + slice.length} of ${list.length}</span>
          <nav class="pager" aria-label="Pagination"><button data-p="${st.page - 1}" ${st.page === 1 ? 'disabled' : ''} aria-label="Previous page">Prev</button>
          ${nums.map(n => n === '…' ? '<span>…</span>' : `<button data-p="${n}" class="${n === st.page ? 'on' : ''}"${n === st.page ? ' aria-current="page"' : ''} aria-label="Page ${n}">${n}</button>`).join('')}
          <button data-p="${st.page + 1}" ${st.page === pages ? 'disabled' : ''}>Next</button></nav></footer>`
        : `<div class="dt-empty">${q ? emptyHtml({ icon: '🔍', title: 'No results', hint: 'Try a different search.' }) : emptyHtml(empty || { icon: '🔍', title: 'Nothing here yet' })}</div>`}
    </div>`;
    host.querySelector('.dt-size').onchange = e => { st.size = +e.target.value; st.page = 1; draw(); };
    const s = host.querySelector('.dt-search');
    s.oninput = e => { st.q = e.target.value; st.page = 1; const pos = e.target.selectionStart; draw(); const n = host.querySelector('.dt-search'); n.focus(); n.setSelectionRange(pos, pos); };
    host.querySelectorAll('.pager button').forEach(b => b.onclick = () => { st.page = +b.dataset.p; draw(); });
    if (onRender) onRender(host);
  };
  draw();
  return { refresh(newRows) { rows = newRows; draw(); } };
}
const emptyHtml = e => empty(e.icon || '🔍', e.title, e.hint || '');
