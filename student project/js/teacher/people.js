/* ====== TEACHER PANEL: Students (grid / list) and Classes ====== */

const StudentView = { year: '', branch: '', section: '', q: '', sort: 'name', mode: 'grid' };

function teacherStudents(body) {
  const f = StudentView;
  body.innerHTML = `
    <div class="card sf-bar"><h3>Students ${f.mode === 'grid' ? 'Grid' : 'List'}</h3>
      <div class="sf-tools">
        <input id="sf-q" class="dt-search" type="search" placeholder="Search name, URN, CRN or roll" value="${esc(f.q)}" aria-label="Search students">
        <select id="sf-year" class="dt-size" aria-label="Year"><option value="">All years</option>${[1, 2, 3, 4].map(y => `<option value="${y}" ${f.year == y ? 'selected' : ''}>Year ${y}</option>`).join('')}</select>
        <input id="sf-branch" class="dt-search narrow" placeholder="Branch" value="${esc(f.branch)}" aria-label="Branch">
        <input id="sf-section" class="dt-search narrow" placeholder="Section" value="${esc(f.section)}" aria-label="Section">
        <select id="sf-sort" class="dt-size" aria-label="Sort"><option value="name" ${f.sort === 'name' ? 'selected' : ''}>Sort by A-Z</option><option value="class" ${f.sort === 'class' ? 'selected' : ''}>Sort by class</option><option value="newest" ${f.sort === 'newest' ? 'selected' : ''}>Newest first</option></select>
        <span class="seg"><button data-m="grid" class="${f.mode === 'grid' ? 'on' : ''}" aria-label="Grid view">▦</button><button data-m="list" class="${f.mode === 'list' ? 'on' : ''}" aria-label="List view">☰</button></span>
      </div></div>
    <div id="sf-list" class="mt"></div>`;
  const list = document.getElementById('sf-list');
  let items = [], total = 0;
  const card = s => `<div class="card scard"><div class="tdir-id"><a class="link" data-view="${s.id}" href="javascript:void 0">${esc(s.urn || s.roll_number)}</a>${pill('Active', 'success')}</div>
      <div class="tdir-top">${Avatar.html(s.id, s.name, s.has_avatar, 48)}<div><strong>${esc(s.name)}</strong>${s.is_mentee ? ' ' + chip('Mentee', 'primary') : ''}<div class="muted">${esc(s.branch)} · Year ${s.year} · ${esc(s.section)}${s.subsection ? '/' + esc(s.subsection) : ''}</div></div></div>
      <div class="scard-facts"><div><span class="muted">Roll No</span><b>${esc(s.roll_number)}</b></div><div><span class="muted">CRN</span><b>${esc(s.crn || '—')}</b></div>
        <div><span class="muted">Attendance</span><b class="${s.attendance != null && s.attendance < 75 ? 'text-danger' : ''}">${s.attendance == null ? '—' : s.attendance + '%'}</b></div></div>
      <div class="scard-foot"><a class="icon-btn" href="mailto:${esc(s.email)}" title="Email ${esc(s.name)}" aria-label="Email ${esc(s.name)}">✉</a>${s.phone ? `<a class="icon-btn" href="tel:${esc(s.phone)}" title="${esc(s.phone)}" aria-label="Call ${esc(s.name)}">☎</a>` : ''}
        <button class="btn btn-primary btn-sm" data-msg="${s.id}">Message</button><button class="btn btn-secondary btn-sm" data-view="${s.id}">View Details</button></div></div>`;
  const draw = () => {
    list.innerHTML = items.length
      ? (f.mode === 'grid' ? `<div class="sgrid">${items.map(card).join('')}</div>` :
        `<div class="card dt"><div class="table-wrap dt-wrap"><table class="data"><thead><tr><th>URN</th><th>Name</th><th>Class</th><th>Roll</th><th>CRN</th><th>Attendance</th><th></th></tr></thead><tbody>${items.map(s => `<tr>
          <td><a class="link">${esc(s.urn || '—')}</a></td><td><div class="row-who">${Avatar.html(s.id, s.name, s.has_avatar, 32)}<strong>${esc(s.name)}</strong></div></td>
          <td>${esc(s.branch)} · Y${s.year} · ${esc(s.section)}</td><td>${esc(s.roll_number)}</td><td>${esc(s.crn || '—')}</td>
          <td>${s.attendance == null ? '—' : pill(s.attendance + '%', s.attendance < 75 ? 'danger' : 'success')}</td><td><button class="btn btn-secondary btn-sm" data-view="${s.id}">View Details</button></td></tr>`).join('')}</tbody></table></div></div>`)
        + `<div class="load-more"><span class="muted">Showing ${items.length} of ${total}</span>${items.length < total ? '<button class="btn btn-primary btn-sm" id="sf-more">⟳ Load More</button>' : ''}</div>`
      : empty('🔍', 'No students match these filters');
    Avatar.hydrate(list);
    list.querySelectorAll('[data-msg]').forEach(b => b.onclick = () => Chat.openWith(+b.dataset.msg));
    list.querySelectorAll('[data-view]').forEach(b => b.onclick = () => studentModal(items.find(s => s.id == b.dataset.view)));
    document.getElementById('sf-more')?.addEventListener('click', () => load(true));
  };
  const load = async more => {
    if (!more) { loading(list); items = []; }
    const qs = new URLSearchParams({ q: f.q, year: f.year, branch: f.branch, section: f.section, sort: f.sort, limit: 12, offset: items.length });
    [...qs.keys()].forEach(k => { if (!qs.get(k)) qs.delete(k); });
    try { const r = await Api.get('/api/people/students?' + qs); total = r.total; items = items.concat(r.items); draw(); }
    catch (e) { list.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  };
  let timer; const reload = () => { clearTimeout(timer); timer = setTimeout(() => load(false), 300); };
  const bindVal = (id, key) => document.getElementById(id).addEventListener('input', e => { f[key] = e.target.value.trim(); reload(); });
  bindVal('sf-q', 'q'); bindVal('sf-year', 'year'); bindVal('sf-branch', 'branch'); bindVal('sf-section', 'section'); bindVal('sf-sort', 'sort');
  document.querySelectorAll('.seg button').forEach(b => b.onclick = () => { f.mode = b.dataset.m; teacherStudents(body); });
  load(false);
}

function studentModal(s) {
  openModal(`<div class="tdir-top big">${Avatar.html(s.id, s.name, s.has_avatar, 72)}<div><h3>${esc(s.name)}</h3><div class="muted">${esc(s.branch)} · Year ${s.year} · Section ${esc(s.section)}${s.subsection ? '/' + esc(s.subsection) : ''}</div></div></div>
    <dl class="kv"><dt>URN</dt><dd>${esc(s.urn || '—')}</dd><dt>CRN</dt><dd>${esc(s.crn || '—')}</dd><dt>Roll No</dt><dd>${esc(s.roll_number)}</dd>
      <dt>Email</dt><dd><a class="link" href="mailto:${esc(s.email)}">${esc(s.email)}</a></dd><dt>Phone</dt><dd>${esc(s.phone || 'Not shared')}</dd>
      <dt>Attendance</dt><dd>${s.attendance == null ? 'No classes recorded' : s.attendance + '%'}</dd><dt>Mentee</dt><dd>${s.is_mentee ? 'Yes, you are the mentor' : 'No'}</dd></dl>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`);
  Avatar.hydrate(document.getElementById('modal-box'));
}

async function teacherClasses(body) {
  body.innerHTML = '<div id="cl-body"></div>'; const host = document.getElementById('cl-body'); loading(host);
  try {
    const rows = await Api.get('/api/people/classes');
    dataTable(host, { title: 'Class List', rows, searchText: r => r.label,
      columns: [{ label: 'ID', cell: r => `<a class="link">C-${esc(r.branch)}${r.year}${esc(r.section)}</a>` }, { label: 'Class', cell: r => `Year ${r.year}` }, { label: 'Branch', cell: r => esc(r.branch) },
        { label: 'Section', cell: r => esc(r.section) }, { label: 'No of Students', cell: r => r.students }, { label: 'Status', cell: () => pill('Active', 'success') },
        { label: 'Action', cell: r => `<button class="btn btn-secondary btn-sm" data-go='${JSON.stringify({ year: r.year, branch: r.branch, section: r.section })}'>View students</button>` }],
      empty: { icon: '🏫', title: 'No classes yet', hint: 'Classes appear when students register.' },
      onRender: root => root.querySelectorAll('[data-go]').forEach(b => b.onclick = () => { Object.assign(StudentView, { q: '', ...JSON.parse(b.dataset.go) }); teacherGo('students'); }) });
  } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}
