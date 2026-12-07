/* ====== COLLEGE ASSISTANT: the chat panel that opens from the top search bar (students and teachers) ====== */

const CollegeAI = {
  msgs: [],            // {from: 'me' | 'bot', text?, a?}
  el: null,
  busy: false,
  info: null,

  isQuestion(q) { return /\?\s*$/.test(q) || /^(what|when|where|who|which|how|why|can|could|is|are|do|does|did|will|tell|show|give|my|am|i )\b/i.test(q.trim()); },

  suggestions() {
    const t = Portal.user?.role === 'teacher';
    return t ? ['My classes tomorrow', 'When is my next exam?', 'Holiday list', 'Exam rules', 'Notices about fees']
      : ['When is my next exam?', 'My classes tomorrow', 'What is my attendance?', 'Hostel fee', 'Holiday list', 'Scholarship rules'];
  },

  build() {
    if (this.el) return this.el;
    const d = document.createElement('div');
    d.className = 'cai'; d.setAttribute('role', 'dialog'); d.setAttribute('aria-label', 'College assistant');
    d.innerHTML = `<div class="cai-head"><div><b>🎓 College Assistant</b><div class="small muted" id="cai-sub">Answers from the college documents, notices, events and your own data</div></div>
        <div><button class="icon-btn" id="cai-clear" title="Clear the chat" aria-label="Clear the chat">🗑</button><button class="icon-btn" id="cai-close" title="Close" aria-label="Close">✕</button></div></div>
      <div class="cai-body" id="cai-body"></div>
      <div class="cai-chips" id="cai-chips"></div>
      <form class="cai-form" id="cai-form"><input id="cai-input" placeholder="Ask about the college…" autocomplete="off" maxlength="300" aria-label="Your question" /><button class="btn btn-primary btn-sm" type="submit">Ask</button></form>`;
    document.body.appendChild(d);
    this.el = d;
    d.querySelector('#cai-close').onclick = () => this.close();
    d.querySelector('#cai-clear').onclick = () => { this.msgs = []; this.draw(); };
    d.querySelector('#cai-form').onsubmit = e => { e.preventDefault(); const i = d.querySelector('#cai-input'); const q = i.value.trim(); i.value = ''; if (q) this.ask(q); };
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && this.el.classList.contains('open') && document.activeElement?.closest('.cai')) this.close(); });
    document.addEventListener('mousedown', e => { if (this.el.classList.contains('open') && !e.target.closest('.cai') && !e.target.closest('.quick-search') && !e.target.closest('#modal-container')) this.close(); });
    return d;
  },

  async open(q) {
    const d = this.build();
    d.classList.add('open');
    if (!this.info) { try { this.info = await Api.get('/api/college-ai/sources'); } catch (e) { this.info = { documents: [] }; } }
    this.draw();
    if (q) this.ask(q); else d.querySelector('#cai-input').focus();
  },

  close() { this.el?.classList.remove('open'); },

  draw() {
    const body = this.el.querySelector('#cai-body');
    const docs = this.info?.documents || [];
    if (!this.msgs.length) {
      body.innerHTML = `<div class="cai-msg bot"><div class="cai-intro">Hello! Ask me about the college: fees, rules, hostel, holidays, admission, exams, notices and events, or about you: your timetable, exams${Portal.user?.role === 'student' ? ', attendance and syllabus' : ''}.</div>
        <div class="small muted">${docs.length ? `I can quote ${docs.length} college document${docs.length === 1 ? '' : 's'}: ${docs.slice(0, 4).map(x => esc(x.title)).join(', ')}${docs.length > 4 ? '…' : ''}.` : 'No college document has been uploaded yet, so I can answer from notices, events and your own data.'}</div></div>`;
    } else body.innerHTML = this.msgs.map(m => m.from === 'me' ? `<div class="cai-msg me">${esc(m.text)}</div>` : `<div class="cai-msg bot">${m.a ? this.render(m.a) : esc(m.text)}</div>`).join('');
    this.el.querySelector('#cai-chips').innerHTML = this.suggestions().map(s => `<button type="button" class="cai-chip">${esc(s)}</button>`).join('');
    this.el.querySelectorAll('.cai-chip').forEach(b => b.onclick = () => this.ask(b.textContent));
    body.querySelectorAll('[data-go]').forEach(b => b.onclick = () => this.go(b.dataset.go));
    body.querySelectorAll('[data-doc]').forEach(b => b.onclick = () => openFile(`/api/college-ai/docs/${b.dataset.doc}/file`, b.dataset.name));
    body.scrollTop = body.scrollHeight;
  },

  go(page) { this.close(); if (Portal.user?.role === 'teacher') teacherGo(page); else showPage(page); },

  render(a) {
    const icon = { document: '📄', notice: '📢', event: '📅', holiday: '🏖️' };
    return `${a.intro ? `<div class="cai-intro">${esc(a.intro)}</div>` : ''}
      ${a.cards.map(c => `<div class="cai-card"><b>${esc(c.title)}</b><ul>${c.lines.map(l => `<li>${esc(l)}</li>`).join('')}</ul>${c.go ? `<button class="btn btn-secondary btn-sm" data-go="${esc(c.go)}">Open</button>` : ''}</div>`).join('')}
      ${a.passages.map(p => `<div class="cai-pass"><div class="small muted">${icon[p.kind] || '📄'} <b>${esc(p.kind === 'document' ? p.source : (p.title || p.source))}</b>${p.kind === 'document' ? ` · page ${p.page}${p.category ? ' · ' + esc(p.category) : ''}` : ` · ${esc(p.source)}${p.date ? ' · ' + esc(p.date) : ''}`}</div>
        <p>${p.sentences.map(s => s.key ? `<mark>${esc(s.t)}</mark>` : esc(s.t)).join(' ')}</p>
        ${p.kind === 'document' ? `<button class="btn btn-secondary btn-sm" data-doc="${p.doc_id}" data-name="${esc(p.source)}">Open the document</button>` : p.go ? `<button class="btn btn-secondary btn-sm" data-go="${esc(p.go)}">Open ${p.go === 'events' ? 'Events' : 'Notice Board'}</button>` : ''}</div>`).join('')}`;
  },

  async ask(q) {
    if (this.busy) return;
    this.busy = true; this.msgs.push({ from: 'me', text: q }); this.draw();
    const body = this.el.querySelector('#cai-body'); body.insertAdjacentHTML('beforeend', '<div class="cai-msg bot cai-wait">Looking…</div>'); body.scrollTop = body.scrollHeight;
    try { this.msgs.push({ from: 'bot', a: await Api.post('/api/college-ai/ask', { q }) }); }
    catch (e) { this.msgs.push({ from: 'bot', text: e.message || 'Something went wrong. Try again.' }); }
    this.busy = false; this.draw();
  },
};
