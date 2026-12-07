/* ====== TEACHER PANEL: Study Books (books added here are used by every student of the subject for the quiz and "ask about a topic") ====== */

async function teacherStudyBooks(body) {
  body.innerHTML = '<div id="sb-body"></div>'; const host = document.getElementById('sb-body'); loading(host);
  let books, cat; try { [books, cat] = await Promise.all([Api.get('/api/selfstudy/books'), Api.get('/api/selfstudy/catalogue')]); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  host.innerHTML = `<div class="card ss-card"><h3>Add a book for a subject</h3>
      <p class="muted small">Students of the subject get quiz questions made from this book and can ask about a topic and see the pages that answer it. Add books you may share with your students (your own licensed copy, or a free book). Scanned books are read with text recognition, which is slow and only covers the first pages.</p>
      <div class="ss-form"><label>Subject<select id="sb-sub">${cat.titles.map(t => `<option>${esc(t)}</option>`).join('')}</select></label>
        <label>Book name (optional)<input id="sb-title" placeholder="e.g. Introduction to Algorithms, Cormen" /></label><label>PDF file<input id="sb-file" type="file" accept="application/pdf,.pdf" /></label>
        <button class="btn btn-primary btn-sm" id="sb-add">Add the book</button></div><div class="portal-error" id="sb-err" role="alert"></div></div>
    <div class="card ss-card"><h3>Books in the library (${esc(cat.dept)})</h3>${books.length ? `<table class="ss-table"><thead><tr><th>Subject</th><th>Book</th><th>Pages</th><th>Status</th><th></th></tr></thead><tbody>
      ${books.map(b => `<tr><td>${esc(b.subject)}</td><td><b>${esc(b.title)}</b> ${b.private ? '<span class="chip">Private to you</span>' : '<span class="chip chip-info">Shared</span>'}</td><td>${b.pages || '–'}</td>
        <td>${b.status === 'ready' ? '<span class="chip chip-success">Ready</span>' : b.status === 'failed' ? `<span class="chip chip-danger">Could not read</span><div class="small muted">${esc(b.note)}</div>` : '<span class="chip chip-warning">Reading…</span>'}${b.status === 'ready' && b.note ? `<div class="small muted">${esc(b.note)}</div>` : ''}</td>
        <td><button class="icon-btn" data-del="${b.id}" aria-label="Remove this book">🗑</button></td></tr>`).join('')}</tbody></table>` : empty('📚', 'No books yet', 'Add the books of your subjects so students can study from them.')}</div>`;
  ssFindBooks(host, cat.titles, () => teacherStudyBooks(body), true);
  teacherPapers(host, cat.titles);
  teacherSyllabusBooks(host);
  if (books.some(b => b.status === 'processing')) setTimeout(() => document.getElementById('sb-body') && teacherStudyBooks(body), 2500);
  document.getElementById('sb-add').onclick = ev => act(ev.target, async () => {
    const f = document.getElementById('sb-file').files[0]; if (!f) throw new Error('Choose a PDF file first.');
    const fd = new FormData(); fd.append('subject', document.getElementById('sb-sub').value); fd.append('title', document.getElementById('sb-title').value); fd.append('file', f);
    await Api.post('/api/selfstudy/books', fd); showToast('Uploaded. Reading the book can take a minute.', 'success', 5000); teacherStudyBooks(body);
  }, document.getElementById('sb-err'));
  host.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { if (await uiConfirm('Remove this book from the library?')) act(b, async () => { await Api.del('/api/selfstudy/books/' + b.dataset.del); teacherStudyBooks(body); }); });
}

async function teacherSyllabusBooks(host) {
  const box = document.createElement('div'); box.className = 'card ss-card'; host.appendChild(box);
  const state = async () => { try { return await Api.get('/api/selfstudy/books/fetch-open'); } catch (e) { return {}; } };
  const draw = async () => {
    let all, st; try { [all, st] = await Promise.all([Api.get('/api/selfstudy/syllabus-books/all'), state()]); } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    const missing = s => [...s.textbooks, ...s.reference].filter(b => !b.in_library).length;
    box.innerHTML = `<div class="ss-head"><h3>Books named in the syllabus</h3><button class="btn btn-secondary btn-sm" id="sb-fetch" ${st.running ? 'disabled' : ''}>${st.running ? 'Looking for free books…' : 'Fetch the free books it links to'}</button></div>
      <p class="muted small">Textbooks and reference books are commercial, so they are only listed: add a licensed copy above. "Fetch" downloads only PDFs the syllabus links to on open sources (MIT OpenCourseWare, NPTEL, open textbooks...), one request at a time. Videos and course pages stay links.</p>
      ${st.error ? `<div class="chat-notice warn">${esc(st.error)}</div>` : st.links !== undefined && !st.running ? `<div class="chat-notice">Last look: ${st.links} links in the syllabus, ${st.open_pdfs} open PDFs, ${st.added} added, ${st.already} already there, ${st.links_only} left as links${st.failed?.length ? `, ${st.failed.length} could not be fetched` : ''}.</div>` : ''}
      ${all.length ? `<div class="table-wrap"><table class="ss-table"><thead><tr><th>Subject</th><th>Sem</th><th>Books in the library</th><th>Textbooks and reference books still missing</th><th>Free links</th></tr></thead><tbody>
      ${all.map(s => `<tr><td><b>${esc(s.title)}</b></td><td>${s.semester}</td><td>${s.books_in_library}</td><td>${missing(s) ? [...s.textbooks, ...s.reference].filter(b => !b.in_library).slice(0, 4).map(b => `<div class="small">${esc(b.title)}</div>`).join('') + (missing(s) > 4 ? `<div class="small muted">+${missing(s) - 4} more</div>` : '') : '<span class="chip chip-success">All in the library</span>'}</td>
        <td>${s.online.filter(o => o.open).length} open PDF${s.online.filter(o => o.open).length === 1 ? '' : 's'}${s.online.filter(o => o.in_library).length ? ` (${s.online.filter(o => o.in_library).length} added)` : ''} · ${s.online.filter(o => !o.open).length} other links</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">The syllabus has not been loaded for your department yet.</p>'}`;
    document.getElementById('sb-fetch').onclick = ev => act(ev.target, async () => { await Api.post('/api/selfstudy/books/fetch-open'); showToast('Looking for free books. This takes a few minutes; the list updates itself.', 'success', 6000); draw(); });
    if (st.running) setTimeout(() => document.getElementById('sb-fetch') && draw(), 4000);
  };
  draw();
}

/** Previous year question papers a teacher shares with the students of a subject. */
async function teacherPapers(host, titles) {
  const up = document.createElement('div'); up.className = 'card ss-card'; const list = document.createElement('div'); list.className = 'card ss-card';
  host.append(up, list);
  const draw = async () => {
    ssPyqUpload(up, titles, titles[0], draw, true);
    let papers; try { papers = await Api.get('/api/selfstudy/pyq'); } catch (e) { list.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    papers.forEach(p => { p.canDelete = !p.private; });
    list.innerHTML = `<h3>Previous year papers in the library</h3>${ssPyqList(papers, draw)}`;
    ssPyqWire(list, draw);
    if (papers.some(p => p.status === 'processing')) setTimeout(() => document.getElementById('sb-body') && list.isConnected && draw(), 2500);
  };
  draw();
}
