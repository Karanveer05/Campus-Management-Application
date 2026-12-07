/* ====== TEACHER PANEL: Forms & Quizzes (build, send to a filtered audience, search, marks, Excel and ZIP) ====== */

const TF = { view: 'list', id: null, tab: 'rows', draft: null, f: { q: '', kind: '', state: '', subject: '', year: '', branch: '', section: '', compulsory: false, created_from: '', created_to: '', sort: 'new' }, rf: { status: 'all', branch: '', year: '', section: '', q: '' } };
const TF_TYPES = [['short', '✏️', 'Short answer'], ['paragraph', '📝', 'Paragraph'], ['single', '🔘', 'Multiple choice'], ['multi', '☑️', 'Tick boxes'], ['dropdown', '🔽', 'Dropdown'], ['number', '🔢', 'Number'],
  ['date', '📅', 'Date'], ['yesno', '👍', 'Yes / No'], ['scale', '⭐', 'Rating scale'], ['file', '📎', 'File upload']];
const TF_FILE_TYPES = ['.pdf', '.jpg', '.jpeg', '.png', '.doc', '.docx', '.xls', '.xlsx', '.csv', '.txt', '.pptx'];
const tfLabel = t => (TF_TYPES.find(x => x[0] === t) || [, '', t])[2];
const tfPad = n => String(n).padStart(2, '0');
const tfToInput = iso => { if (!iso) return ''; const d = new Date(iso); return `${d.getFullYear()}-${tfPad(d.getMonth() + 1)}-${tfPad(d.getDate())}T${tfPad(d.getHours())}:${tfPad(d.getMinutes())}`; };
const tfToIso = v => v ? new Date(v).toISOString() : null;
const tfWhen = iso => iso ? new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' }) : '';
const tfState = { draft: ['Draft', 'neutral'], upcoming: ['Opens later', 'info'], open: ['Open', 'success'], closed: ['Closed', 'danger'] };
const tfErr = e => showToast(e.message, 'error', 6000);

const tfDownload = (path, filename) => downloadFile(path, filename);   // busy button, time limit and plain-words errors: see shared/files.js
const tfSafe = s => s.replace(/[\\/:*?"<>|]+/g, '_').trim().slice(0, 60) || 'form';

function teacherForms(body) {
  if (TF.view === 'build') return tfBuilder(body);
  if (TF.view === 'responses') return tfResponses(body);
  return tfList(body);
}

/* ---------------------------------------------------------------- the list: search every form made before */
async function tfList(body) {
  const f = TF.f;
  body.innerHTML = `<div class="card ss-card tf-bar">
      <div class="tf-bar1"><input id="tf-q" type="search" placeholder="🔍 Search by title, subject or a word in a question" value="${esc(f.q)}" aria-label="Search forms" />
</div>
      <div class="tf-new"><span class="muted small">New:</span>${Object.entries(FORM_KINDS).map(([k, m]) => `<button class="btn btn-secondary btn-sm tf-newk k-${k}" data-newk="${k}" title="${esc(m.desc)}">${m.icon} ${m.label}</button>`).join('')}</div>
      <div class="tf-filters">
        <select id="tf-kind" aria-label="Type"><option value="">All types</option>${Object.entries(FORM_KINDS).map(([k, m]) => `<option value="${k}" ${f.kind === k ? 'selected' : ''}>${m.icon} ${m.label}</option>`).join('')}</select>
        <select id="tf-state" aria-label="State">${[['', 'Any state'], ['draft', 'Drafts'], ['upcoming', 'Opens later'], ['open', 'Open now'], ['closed', 'Closed']].map(([v, l]) => `<option value="${v}" ${f.state === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
        <select id="tf-subject" aria-label="Subject"><option value="">Any subject</option></select>
        <input id="tf-branch" placeholder="Branch" size="8" value="${esc(f.branch)}" aria-label="Branch sent to" />
        <select id="tf-year" aria-label="Year"><option value="">Any year</option>${[1, 2, 3, 4].map(y => `<option value="${y}" ${String(f.year) === String(y) ? 'selected' : ''}>Year ${y}</option>`).join('')}</select>
        <input id="tf-section" placeholder="Section" size="6" value="${esc(f.section)}" aria-label="Section" />
        <label class="check-row inline"><input type="checkbox" id="tf-comp" ${f.compulsory ? 'checked' : ''} /> Compulsory only</label>
        <label class="tf-date">Made from <input type="date" id="tf-from" value="${f.created_from}" /></label><label class="tf-date">to <input type="date" id="tf-to" value="${f.created_to}" /></label>
        <select id="tf-sort" aria-label="Sort">${[['new', 'Newest first'], ['old', 'Oldest first'], ['title', 'Title A to Z'], ['closing', 'Closing soonest']].map(([v, l]) => `<option value="${v}" ${f.sort === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
        <button class="btn btn-secondary btn-sm" id="tf-clear">Clear filters</button></div></div>
    <div id="tf-results" class="mt"></div>`;
  const read = () => { Object.assign(TF.f, { q: val('tf-q'), kind: val('tf-kind'), state: val('tf-state'), subject: val('tf-subject'), branch: val('tf-branch'), year: val('tf-year'), section: val('tf-section'),
    compulsory: document.getElementById('tf-comp').checked, created_from: val('tf-from'), created_to: val('tf-to'), sort: val('tf-sort') }); };
  const val = id => document.getElementById(id).value.trim();
  let timer;
  const load = async () => {
    const box = document.getElementById('tf-results'); if (!box) return;
    const qs = new URLSearchParams(); Object.entries(TF.f).forEach(([k, v]) => { if (v !== '' && v !== false) qs.set(k, v); });
    let r; try { r = await Api.get('/api/forms?' + qs); } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    const sub = document.getElementById('tf-subject');
    if (sub && sub.options.length === 1) { sub.innerHTML += r.subjects.map(s => `<option ${TF.f.subject.toLowerCase() === s.toLowerCase() ? 'selected' : ''}>${esc(s)}</option>`).join(''); }
    box.innerHTML = r.items.length ? `<p class="muted small">${r.total} form${r.total === 1 ? '' : 's'}${r.total > r.items.length ? ' (showing the first ' + r.items.length + ')' : ''}</p>
      <div class="tf-cards">${r.items.map(i => `<div class="card tf-card k-${i.kind}">
        <div class="tf-ctop"><div class="tf-ctitle"><b>${esc(i.title)}</b><small class="muted">${esc(i.subject || 'No subject')} · made ${esc(tfWhen(i.created_at))}</small></div>
          <div class="tf-chips">${kindPill(i.kind, i.anonymous ? ' · anonymous' : '')} ${pill(...tfState[i.state])}${i.compulsory ? ' <span class="chip chip-danger">Compulsory</span>' : ''}</div></div>
        <div class="tf-cmid"><span>👥 ${esc(i.audience || 'Not sent yet')}</span><span>❓ ${i.questions} questions</span>${i.time_limit_min ? `<span>⏱ ${i.time_limit_min} min</span>` : ''}<span>🗓 ${i.closes_at ? 'closes ' + esc(tfWhen(i.closes_at)) : 'no deadline'}</span></div>
        ${i.state === 'draft' ? '' : `<div class="tf-prog"><div class="ex-prog thin"><i style="width:${i.sent ? Math.round(100 * i.submitted / i.sent) : 0}%"></i></div><small>${i.submitted} of ${i.sent} submitted${i.avg_pct != null ? ` · average ${i.avg_pct}%` : ''}</small></div>`}
        <div class="tf-cact">${i.state !== 'draft' ? `<button class="btn btn-primary btn-sm" data-resp="${i.id}">Responses</button><button class="btn btn-secondary btn-sm" data-xlsx="${i.id}|${esc(i.title)}">⬇ Excel</button>` : ''}
          <button class="btn btn-secondary btn-sm" data-edit="${i.id}">${i.state === 'draft' ? 'Edit & send' : 'Edit'}</button><button class="btn btn-secondary btn-sm" data-dup="${i.id}">Use again</button><button class="btn btn-secondary btn-sm danger" data-del="${i.id}|${esc(i.title)}">Delete</button></div></div>`).join('')}</div>`
      : empty('🔍', 'No forms found', Object.values(TF.f).some(v => v && v !== 'new') ? 'Try fewer filters.' : 'Create your first form or quiz with the buttons above.');
    box.querySelectorAll('[data-resp]').forEach(b => b.onclick = () => { const it = r.items.find(x => x.id === +b.dataset.resp); TF.view = 'responses'; TF.id = +b.dataset.resp; TF.tab = it && (it.anonymous || it.kind === 'survey') ? 'stats' : 'rows'; TF.rf = { status: 'all', branch: '', year: '', section: '', q: '' }; teacherForms(document.getElementById('teacher-body')); });
    box.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => tfOpenBuilder(+b.dataset.edit));
    box.querySelectorAll('[data-xlsx]').forEach(b => b.onclick = () => { const [id, t] = b.dataset.xlsx.split('|'); tfDownload(`/api/forms/${id}/export.xlsx`, tfSafe(t) + '_responses.xlsx'); });
    box.querySelectorAll('[data-dup]').forEach(b => b.onclick = () => Api.post(`/api/forms/${b.dataset.dup}/duplicate`).then(r => { showToast('A copy was made as a draft.', 'success', 2500); tfOpenBuilder(r.id); }).catch(tfErr));
    box.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { const [id, t] = b.dataset.del.split('|'); if (await uiConfirm(`Delete “${t}” with all its answers and uploaded files? This cannot be undone.`)) Api.del('/api/forms/' + id).then(() => { showToast('Deleted', 'info', 2000); load(); }).catch(tfErr); });
  };
  ['tf-kind', 'tf-state', 'tf-subject', 'tf-year', 'tf-comp', 'tf-from', 'tf-to', 'tf-sort'].forEach(id => document.getElementById(id).onchange = () => { read(); load(); });
  ['tf-q', 'tf-branch', 'tf-section'].forEach(id => document.getElementById(id).oninput = () => { clearTimeout(timer); timer = setTimeout(() => { read(); load(); }, 300); });
  document.getElementById('tf-clear').onclick = () => { TF.f = { q: '', kind: '', state: '', subject: '', year: '', branch: '', section: '', compulsory: false, created_from: '', created_to: '', sort: 'new' }; tfList(body); };
  body.querySelectorAll('[data-newk]').forEach(b => b.onclick = () => tfNew(b.dataset.newk));
  load();
}

/* ---------------------------------------------------------------- the builder */
function tfStarter(kind) {
  const q = (qtype, text, extra = {}) => Object.assign(tfQuestion(qtype), { text }, extra);
  if (kind === 'quiz') return [q('single', '', { marks: 1 })];
  if (kind === 'feedback') return [q('scale', 'How would you rate this overall?', { required: true }), q('scale', 'How clear were the explanations?'), q('paragraph', 'What could be better?')];
  if (kind === 'submission') { const f = q('file', 'Upload your file', { required: true }); f.config.types = ['.pdf', '.doc', '.docx', '.pptx', '.jpg', '.jpeg', '.png']; f.config.max_mb = 10; return [f, q('paragraph', 'Anything you want to add (optional)')]; }
  if (kind === 'survey') return [q('single', 'Which option do you prefer?', { required: true })];
  return [q('short', '')];
}
function tfBlank(kind) {
  return { id: null, anonymous: kind === 'feedback', title: '', description: '', subject: '', kind, compulsory: false, opens_at: '', closes_at: tfToInput(new Date(Date.now() + 7 * 864e5).toISOString()), time_limit_min: '', max_attempts: 1, keep_attempt: 'best', show_results: kind === 'quiz' ? 'after_submit' : 'never',
    allow_edit: false, locked: false, status: 'draft', questions: tfStarter(kind) };
}
function tfQuestion(qtype) {
  const config = { single: { options: ['Option 1', 'Option 2'], correct: [] }, multi: { options: ['Option 1', 'Option 2'], correct: [] }, dropdown: { options: ['Option 1', 'Option 2'], correct: [] }, yesno: { correct: [] }, short: { correct: [] },
    number: { integer: false }, scale: { min: 1, max: 5, low: '', high: '' }, file: { types: ['.pdf', '.jpg', '.jpeg', '.png'], max_mb: 5, max_files: 1 }, date: {}, paragraph: {} }[qtype];
  return { qtype, text: '', help: '', required: false, marks: 0, config: JSON.parse(JSON.stringify(config)) };
}
function tfNew(kind) { TF.draft = tfBlank(kind); TF.view = 'build'; teacherForms(document.getElementById('teacher-body')); }
async function tfOpenBuilder(id) {
  try {
    const d = await Api.get('/api/forms/' + id);
    TF.draft = { id: d.id, title: d.title, description: d.description, subject: d.subject, kind: d.kind, anonymous: !!d.anonymous, compulsory: d.compulsory, opens_at: tfToInput(d.opens_at), closes_at: tfToInput(d.closes_at), time_limit_min: d.time_limit_min || '',
      max_attempts: d.max_attempts, keep_attempt: d.keep_attempt, show_results: d.show_results, allow_edit: d.allow_edit, locked: d.locked, status: d.status, questions: d.questions.map(q => ({ qtype: q.qtype, text: q.text, help: q.help, required: q.required, marks: q.marks, config: ['single', 'multi', 'dropdown', 'yesno', 'short'].includes(q.qtype) ? { ...q.config, correct: q.config.correct || [] } : q.config })) };
    TF.view = 'build'; teacherForms(document.getElementById('teacher-body'));
  } catch (e) { tfErr(e); }
}

function tfQuestionHtml(q, i, d) {
  const quiz = d.kind === 'quiz', lock = d.locked ? 'disabled' : '', c = q.config, n = d.questions.length;
  const optRows = () => c.options.map((o, k) => `<div class="tf-opt">${quiz ? `<input type="${q.qtype === 'multi' ? 'checkbox' : 'radio'}" name="cor${i}" data-cor="${i}|${k}" ${c.correct.includes(o) ? 'checked' : ''} title="Correct answer" ${lock} />` : '<span class="tf-dot"></span>'}
      <input data-opt="${i}|${k}" value="${esc(o)}" maxlength="200" ${lock} aria-label="Option ${k + 1}" />${c.options.length > 2 && !d.locked ? `<button class="ex-link danger" data-optdel="${i}|${k}" aria-label="Remove option">✕</button>` : ''}</div>`).join('');
  let extra = '';
  if (['single', 'multi', 'dropdown'].includes(q.qtype)) extra = `<div class="tf-opts">${optRows()}${d.locked ? '' : `<button class="ex-link" data-optadd="${i}">+ Add option</button>`}${quiz ? '<small class="muted">Tick the correct answer.</small>' : ''}</div>`;
  else if (q.qtype === 'yesno') extra = quiz ? `<label class="tf-inl">Correct answer <select data-yn="${i}" ${lock}><option value="">Not graded</option>${['Yes', 'No'].map(v => `<option ${c.correct[0] === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label>` : '';
  else if (q.qtype === 'short') extra = quiz ? `<label class="tf-inl">Accepted answers (one per line, not case-sensitive; leave empty to mark by hand)<textarea data-short="${i}" rows="2" ${lock}>${esc((c.correct || []).join('\n'))}</textarea></label>` : '';
  else if (q.qtype === 'number') extra = `<div class="tf-row"><label class="tf-inl">Smallest<input type="number" data-num="${i}|min" value="${c.min ?? ''}" ${lock} /></label><label class="tf-inl">Largest<input type="number" data-num="${i}|max" value="${c.max ?? ''}" ${lock} /></label>
      <label class="check-row inline"><input type="checkbox" data-int="${i}" ${c.integer ? 'checked' : ''} ${lock} /> Whole numbers only</label>${quiz ? `<label class="tf-inl">Correct answer<input type="number" step="any" data-numc="${i}" value="${(c.correct || [])[0] ?? ''}" ${lock} /></label><label class="tf-inl">± allowed<input type="number" min="0" step="any" data-num="${i}|tolerance" value="${c.tolerance ?? ''}" ${lock} /></label>` : ''}</div>`;
  else if (q.qtype === 'date') extra = `<div class="tf-row"><label class="tf-inl">Earliest<input type="date" data-dt="${i}|min" value="${c.min || ''}" ${lock} /></label><label class="tf-inl">Latest<input type="date" data-dt="${i}|max" value="${c.max || ''}" ${lock} /></label></div>`;
  else if (q.qtype === 'scale') extra = `<div class="tf-row"><label class="tf-inl">From<select data-sc="${i}|min" ${lock}>${[0, 1].map(v => `<option ${c.min === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label>
      <label class="tf-inl">To<select data-sc="${i}|max" ${lock}>${[2, 3, 4, 5, 6, 7, 8, 9, 10].map(v => `<option ${c.max === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label>
      <label class="tf-inl">Label for the low end<input data-sctext="${i}|low" maxlength="40" value="${esc(c.low || '')}" ${lock} /></label><label class="tf-inl">Label for the high end<input data-sctext="${i}|high" maxlength="40" value="${esc(c.high || '')}" ${lock} /></label></div>`;
  else if (q.qtype === 'file') extra = `<div class="tf-files"><small class="muted">Students can upload:</small><div class="gp-chips">${TF_FILE_TYPES.map(t => `<button type="button" class="ss-daychip ${c.types.includes(t) ? 'on' : ''}" data-ft="${i}|${t}" ${lock}>${t}</button>`).join('')}</div>
      <div class="tf-row"><label class="tf-inl">Largest file<select data-fm="${i}|max_mb" ${lock}>${[1, 2, 5, 10].map(v => `<option value="${v}" ${c.max_mb === v ? 'selected' : ''}>${v} MB</option>`).join('')}</select></label>
      <label class="tf-inl">How many files<select data-fm="${i}|max_files" ${lock}>${[1, 2, 3, 4, 5].map(v => `<option value="${v}" ${c.max_files === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label></div></div>`;
  return `<div class="card tf-q" data-qi="${i}"><div class="tf-qhead"><span class="tf-qn">${i + 1}</span>
      <select data-type="${i}" ${lock} aria-label="Question type">${TF_TYPES.map(([v, ic, l]) => `<option value="${v}" ${q.qtype === v ? 'selected' : ''}>${ic} ${l}</option>`).join('')}</select>
      <span class="tf-qtools">${d.locked ? '' : `<button class="ex-link" data-mv="${i}|-1" ${i === 0 ? 'disabled' : ''} aria-label="Move up">↑</button><button class="ex-link" data-mv="${i}|1" ${i === n - 1 ? 'disabled' : ''} aria-label="Move down">↓</button><button class="ex-link" data-qdup="${i}">Copy</button><button class="ex-link danger" data-qdel="${i}" ${n === 1 ? 'disabled' : ''}>Delete</button>`}</span></div>
    <input class="tf-qtext" data-qt="${i}" maxlength="1000" placeholder="Your question" value="${esc(q.text)}" ${lock} aria-label="Question ${i + 1}" />
    <input class="tf-qhelp" data-qh="${i}" maxlength="500" placeholder="Hint or instructions (optional)" value="${esc(q.help)}" ${lock} aria-label="Hint" />${extra}
    <div class="tf-qfoot"><label class="tf-req ${q.required ? 'on' : ''}"><input type="checkbox" data-req="${i}" ${q.required ? 'checked' : ''} ${lock} /> <b>Required</b><small>students cannot submit without answering</small></label>
      ${quiz ? `<label class="tf-inl">Marks<input type="number" min="0" max="1000" step="0.5" data-marks="${i}" value="${q.marks || ''}" placeholder="0" ${lock} /></label>` : ''}</div></div>`;
}

function tfBuilder(body) {
  const d = TF.draft, quiz = d.kind === 'quiz', sent = d.status !== 'draft';
  body.innerHTML = `<div class="tf-head k-${d.kind}"><button class="btn btn-secondary btn-sm" id="tfb-back">‹ All forms</button><h2>${formKind(d.kind).icon} ${d.id ? 'Edit' : 'New'} ${esc(formKind(d.kind).word)}</h2>${sent ? pill('Sent to students', 'success') : pill('Draft', 'neutral')}</div>
    ${d.locked ? '<p class="gp-note warn">Students have already answered, so the questions are locked. You can still change the title, dates and rules. To change the questions, use “Use again” on the list to make a new copy.</p>' : ''}
    <div class="card ss-card"><h3>Details</h3>
      <div class="portal-field"><label for="tfb-title">Title *</label><input id="tfb-title" maxlength="200" value="${esc(d.title)}" placeholder="${quiz ? 'Unit 1 quiz' : 'Lab feedback form'}" /></div>
      <div class="portal-field"><label for="tfb-desc">Instructions for students</label><textarea id="tfb-desc" rows="3" maxlength="5000" placeholder="What is this for? Anything they should know before starting.">${esc(d.description)}</textarea></div>
      <div class="portal-grid"><div class="portal-field"><label for="tfb-subject">Subject</label><input id="tfb-subject" maxlength="120" list="tfb-subjects" value="${esc(d.subject)}" /></div>
        <div class="portal-field"><label for="tfb-kind">Type</label><select id="tfb-kind" ${d.locked ? 'disabled' : ''}>${Object.entries(FORM_KINDS).map(([k, m]) => `<option value="${k}" ${d.kind === k ? 'selected' : ''}>${m.icon} ${m.label}: ${esc(m.desc)}</option>`).join('')}</select></div></div>
      <datalist id="tfb-subjects">${(Portal.user.teacher.subjects || []).map(s => `<option value="${esc(s)}">`).join('')}</datalist></div>
    <div class="card ss-card"><h3>Rules</h3>
      <label class="tf-compulsory ${d.compulsory ? 'on' : ''}"><input type="checkbox" id="tfb-comp" ${d.compulsory ? 'checked' : ''} /> <span><b>🚨 Compulsory: every student must fill this</b><small>It shows with a red “Compulsory” badge in their To-Do and dashboard, they are reminded a day and an hour before it closes, and you can see and remind everyone who has not filled it.</small></span></label>
      <div class="portal-grid"><div class="portal-field"><label for="tfb-open">Opens (leave empty to open at once)</label><input id="tfb-open" type="datetime-local" value="${d.opens_at}" /></div>
        <div class="portal-field"><label for="tfb-close">Closes (deadline)</label><input id="tfb-close" type="datetime-local" value="${d.closes_at}" /></div></div>
      ${quiz ? `<div class="portal-grid"><div class="portal-field"><label for="tfb-timer">Time limit in minutes (empty: no timer)</label><input id="tfb-timer" type="number" min="1" max="600" value="${d.time_limit_min}" /></div>
        <div class="portal-field"><label for="tfb-att">Attempts allowed</label><select id="tfb-att">${[1, 2, 3, 5, 10].map(v => `<option ${d.max_attempts === v ? 'selected' : ''}>${v}</option>`).join('')}</select></div></div>
        <div class="portal-grid"><div class="portal-field"><label for="tfb-keep">With several attempts, count the…</label><select id="tfb-keep"><option value="best" ${d.keep_attempt === 'best' ? 'selected' : ''}>best attempt</option><option value="last" ${d.keep_attempt === 'last' ? 'selected' : ''}>last attempt</option></select></div>
        <div class="portal-field"><label for="tfb-show">Show students their score and the correct answers</label><select id="tfb-show">${[['never', 'Never'], ['after_submit', 'Right after they submit'], ['after_close', 'After the quiz closes']].map(([v, l]) => `<option value="${v}" ${d.show_results === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div></div>` : ''}
      ${d.kind === 'feedback' ? `<label class="check-row"><input type="checkbox" id="tfb-anon" ${d.anonymous ? 'checked' : ''} ${d.locked ? 'disabled' : ''} /> <b>Anonymous:</b> you see who has submitted, but never who wrote which answer (also in the Excel)</label>` : ''}
      ${d.kind === 'survey' ? `<div class="portal-field"><label for="tfb-show">Show students everyone's results (counts and percentages, never names)</label><select id="tfb-show">${[['never', 'Never'], ['after_submit', 'Right after they submit'], ['after_close', 'After the survey closes']].map(([v, l]) => `<option value="${v}" ${d.show_results === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>` : ''}
      ${d.kind === 'submission' ? '<p class="muted small">📤 Students upload files. On the Responses page, “All files (ZIP)” downloads every file in a folder per student.</p>' : ''}
      <label class="check-row"><input type="checkbox" id="tfb-edit" ${d.allow_edit ? 'checked' : ''} /> Students can change their answers after submitting, until the deadline${quiz ? ' (not for a timed quiz)' : ''}</label></div>
    <div id="tfb-questions">${d.questions.map((q, i) => tfQuestionHtml(q, i, d)).join('')}</div>
    ${d.locked ? '' : `<div class="card ss-card tf-add"><b>Add a question</b><div class="tf-addrow">${TF_TYPES.map(([v, ic, l]) => `<button class="btn btn-secondary btn-sm" data-add="${v}">${ic} ${l}</button>`).join('')}</div></div>`}
    ${quiz ? `<p class="muted small" id="tfb-total"></p>` : ''}
    <div class="portal-error" id="tfb-err" role="alert"></div>
    <div class="tf-actions"><button class="btn btn-secondary" id="tfb-save">${sent ? 'Save changes' : 'Save as draft'}</button>${sent ? '<button class="btn btn-primary" id="tfb-more">Send to more students</button>' : '<button class="btn btn-primary" id="tfb-send">Save and send to students…</button>'}</div>`;
  tfBindBuilder(body);
}

function tfBindBuilder(body) {
  const d = TF.draft, Q = () => d.questions;
  const redraw = () => { readSettings(); tfBuilder(body); };
  const g = id => document.getElementById(id);
  const readSettings = () => {
    d.title = g('tfb-title').value; d.description = g('tfb-desc').value; d.subject = g('tfb-subject').value; d.compulsory = g('tfb-comp').checked; d.opens_at = g('tfb-open').value; d.closes_at = g('tfb-close').value;
    d.allow_edit = g('tfb-edit').checked;
    if (g('tfb-kind') && !d.locked) d.kind = g('tfb-kind').value;
    if (g('tfb-anon')) d.anonymous = g('tfb-anon').checked;
    if (d.kind === 'survey' && g('tfb-show')) d.show_results = g('tfb-show').value;
    if (d.kind === 'quiz' && g('tfb-timer')) { d.time_limit_min = g('tfb-timer').value; d.max_attempts = +g('tfb-att').value; d.keep_attempt = g('tfb-keep').value; d.show_results = g('tfb-show').value; }
  };
  const total = () => { const t = g('tfb-total'); if (t) t.textContent = `Total marks: ${Q().reduce((a, q) => a + (+q.marks || 0), 0)}`; }; total();
  g('tfb-back').onclick = () => { TF.view = 'list'; teacherForms(body); };
  g('tfb-kind')?.addEventListener('change', () => {
    const before = JSON.stringify(tfStarter(d.kind)); readSettings();
    if (!d.id && JSON.stringify(d.questions) === before) d.questions = tfStarter(d.kind);       // untouched starter questions follow the new type
    d.show_results = d.kind === 'quiz' ? (d.show_results === 'never' ? 'after_submit' : d.show_results) : d.kind === 'survey' ? 'after_submit' : 'never';
    d.anonymous = d.kind === 'feedback'; tfBuilder(body); });
  g('tfb-comp').onchange = e => g('tfb-comp').closest('.tf-compulsory').classList.toggle('on', e.target.checked);
  body.querySelectorAll('[data-qt]').forEach(i => i.oninput = () => { Q()[+i.dataset.qt].text = i.value; });
  body.querySelectorAll('[data-qh]').forEach(i => i.oninput = () => { Q()[+i.dataset.qh].help = i.value; });
  body.querySelectorAll('[data-req]').forEach(i => i.onchange = () => { Q()[+i.dataset.req].required = i.checked; i.closest('.tf-req').classList.toggle('on', i.checked); });
  body.querySelectorAll('[data-marks]').forEach(i => i.oninput = () => { Q()[+i.dataset.marks].marks = +i.value || 0; total(); });
  body.querySelectorAll('[data-type]').forEach(s => s.onchange = () => { const i = +s.dataset.type, old = Q()[i]; Q()[i] = { ...tfQuestion(s.value), text: old.text, help: old.help, required: old.required, marks: old.marks }; redraw(); });
  body.querySelectorAll('[data-add]').forEach(b => b.onclick = () => { readSettings(); Q().push(tfQuestion(b.dataset.add)); tfBuilder(body); setTimeout(() => body.querySelector('.tf-q:last-child .tf-qtext')?.focus(), 50); });
  body.querySelectorAll('[data-qdel]').forEach(b => b.onclick = () => { Q().splice(+b.dataset.qdel, 1); redraw(); });
  body.querySelectorAll('[data-qdup]').forEach(b => b.onclick = () => { const i = +b.dataset.qdup; Q().splice(i + 1, 0, JSON.parse(JSON.stringify(Q()[i]))); redraw(); });
  body.querySelectorAll('[data-mv]').forEach(b => b.onclick = () => { const [i, dir] = b.dataset.mv.split('|').map(Number), j = i + dir; if (j < 0 || j >= Q().length) return; [Q()[i], Q()[j]] = [Q()[j], Q()[i]]; redraw(); });
  body.querySelectorAll('[data-opt]').forEach(i => i.oninput = () => { const [a, k] = i.dataset.opt.split('|').map(Number), c = Q()[a].config, was = c.options[k]; c.options[k] = i.value; c.correct = c.correct.map(x => x === was ? i.value : x); });
  body.querySelectorAll('[data-optadd]').forEach(b => b.onclick = () => { const c = Q()[+b.dataset.optadd].config; c.options.push('Option ' + (c.options.length + 1)); redraw(); });
  body.querySelectorAll('[data-optdel]').forEach(b => b.onclick = () => { const [a, k] = b.dataset.optdel.split('|').map(Number), c = Q()[a].config, gone = c.options.splice(k, 1)[0]; c.correct = c.correct.filter(x => x !== gone); redraw(); });
  body.querySelectorAll('[data-cor]').forEach(i => i.onchange = () => { const [a, k] = i.dataset.cor.split('|').map(Number), qq = Q()[a], o = qq.config.options[k]; qq.config.correct = qq.qtype === 'multi' ? (i.checked ? [...new Set([...qq.config.correct, o])] : qq.config.correct.filter(x => x !== o)) : [o]; });
  body.querySelectorAll('[data-yn]').forEach(s => s.onchange = () => { Q()[+s.dataset.yn].config.correct = s.value ? [s.value] : []; });
  body.querySelectorAll('[data-short]').forEach(t => t.oninput = () => { Q()[+t.dataset.short].config.correct = t.value.split('\n').map(x => x.trim()).filter(Boolean); });
  body.querySelectorAll('[data-num]').forEach(i => i.oninput = () => { const [a, k] = i.dataset.num.split('|'); Q()[+a].config[k] = i.value === '' ? null : +i.value; });
  body.querySelectorAll('[data-numc]').forEach(i => i.oninput = () => { Q()[+i.dataset.numc].config.correct = i.value === '' ? [] : [+i.value]; });
  body.querySelectorAll('[data-int]').forEach(i => i.onchange = () => { Q()[+i.dataset.int].config.integer = i.checked; });
  body.querySelectorAll('[data-dt]').forEach(i => i.onchange = () => { const [a, k] = i.dataset.dt.split('|'); Q()[+a].config[k] = i.value || null; });
  body.querySelectorAll('[data-sc]').forEach(s => s.onchange = () => { const [a, k] = s.dataset.sc.split('|'); Q()[+a].config[k] = +s.value; });
  body.querySelectorAll('[data-sctext]').forEach(i => i.oninput = () => { const [a, k] = i.dataset.sctext.split('|'); Q()[+a].config[k] = i.value; });
  body.querySelectorAll('[data-ft]').forEach(b => b.onclick = () => { const [a, t] = b.dataset.ft.split('|'), c = Q()[+a].config; c.types = c.types.includes(t) ? c.types.filter(x => x !== t) : [...c.types, t]; if (!c.types.length) c.types = [t]; b.classList.toggle('on', c.types.includes(t)); });
  body.querySelectorAll('[data-fm]').forEach(s => s.onchange = () => { const [a, k] = s.dataset.fm.split('|'); Q()[+a].config[k] = +s.value; });

  const payload = () => {
    readSettings();
    return { title: d.title, description: d.description, subject: d.subject, kind: d.kind, compulsory: d.compulsory, opens_at: tfToIso(d.opens_at), closes_at: tfToIso(d.closes_at), time_limit_min: d.kind === 'quiz' && d.time_limit_min ? +d.time_limit_min : null,
      max_attempts: d.kind === 'quiz' ? d.max_attempts : 1, keep_attempt: d.keep_attempt, show_results: ['quiz', 'survey'].includes(d.kind) ? d.show_results : 'never', anonymous: d.kind === 'feedback' && !!d.anonymous, allow_edit: d.allow_edit, questions: d.questions };
  };
  const save = async () => {
    const p = payload();
    if (!p.title.trim()) throw new Error('Give the form a title.');
    if (d.id) await Api.put('/api/forms/' + d.id, p); else d.id = (await Api.post('/api/forms', p)).id;
    d.status = d.status || 'draft';
  };
  const err = g('tfb-err');
  g('tfb-save').onclick = ev => act(ev.target, async () => { await save(); showToast(d.status === 'draft' ? 'Draft saved' : 'Changes saved', 'success', 2000); if (d.status !== 'draft') { TF.view = 'list'; teacherForms(body); } }, err);
  g('tfb-send')?.addEventListener('click', ev => act(ev.target, async () => { await save(); tfSendModal(d.id, false, () => { TF.view = 'responses'; TF.id = d.id; teacherForms(body); }); }, err));
  g('tfb-more')?.addEventListener('click', ev => act(ev.target, async () => { await save(); tfSendModal(d.id, true, () => { TF.view = 'responses'; TF.id = d.id; teacherForms(body); }); }, err));
}

/** Choose who gets it: the same filters used for homework (branch, year, section, roll no, CRN, name), with a live count. */
function tfSendModal(id, more, done) {
  openModal(`<h3>${more ? 'Send to more students' : 'Send to students'}</h3><p class="muted small">Pick the group. The count below shows exactly who will get it. Students who already have it are skipped.</p>${audienceHtml('fs')}
    <div class="portal-error" id="fs-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="fs-ok">${more ? 'Send' : 'Send now'}</button></div>`);
  bindAudiencePreview('fs');
  document.getElementById('fs-ok').onclick = ev => act(ev.target, async () => {
    const a = readAudience('fs'); if (!Object.keys(a).length) throw new Error('Choose at least one filter, such as a branch and year.');
    const r = await Api.post(`/api/forms/${id}/${more ? 'audience' : 'publish'}`, { audience: a });
    closeModal(); showToast(more ? `${r.added} new student${r.added === 1 ? '' : 's'} added` : `Sent to ${r.sent} student${r.sent === 1 ? '' : 's'}`, 'success', 3500); done();
  }, document.getElementById('fs-err'));
}

/* ---------------------------------------------------------------- the answers */
async function tfResponses(body) {
  const rf = TF.rf, qs = new URLSearchParams(); Object.entries(rf).forEach(([k, v]) => { if (v && !(k === 'status' && v === 'all')) qs.set(k, v); });
  let r; try { r = await Api.get(`/api/forms/${TF.id}/responses?${qs}`); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const f = r.form, s = r.summary, quiz = f.kind === 'quiz', pending = s.sent - s.submitted;
  body.innerHTML = `<div class="tf-head k-${f.kind}"><button class="btn btn-secondary btn-sm" id="tfr-back">‹ All forms</button><h2>${esc(f.title)}</h2>${kindPill(f.kind, f.anonymous ? ' · anonymous' : '')} ${pill(...tfState[f.state])}${f.compulsory ? ' <span class="chip chip-danger">Compulsory</span>' : ''}</div>
    ${f.anonymous ? '<p class="gp-note">🕶️ Anonymous feedback: you can see who has submitted, but not who wrote which answer. The answers are in “Question statistics” and in the Excel (without names).</p>' : ''}
    <div class="tf-actions top"><button class="btn btn-${f.kind === 'submission' ? 'secondary' : 'primary'}" id="tfr-xlsx">⬇ Excel (student details + answers)</button><button class="btn btn-${f.kind === 'submission' ? 'primary' : 'secondary'}" id="tfr-zip">⬇ ${f.kind === 'submission' ? 'All files (ZIP, a folder per student)' : 'Excel + uploaded files (ZIP)'}</button>
      ${f.state === 'open' && pending ? `<button class="btn btn-secondary" id="tfr-remind">🔔 Remind ${pending} pending</button>` : ''}<button class="btn btn-secondary" id="tfr-more">+ Add students</button><button class="btn btn-secondary" id="tfr-edit">Edit rules</button>
      ${f.state === 'closed' ? '<button class="btn btn-secondary" id="tfr-reopen">Reopen</button>' : '<button class="btn btn-secondary" id="tfr-close">Close now</button>'}</div>
    <div class="portal-cards kpis">${kpiCard({ icon: '📤', tone: 'blue', title: 'Sent to', value: s.sent, sub: esc(f.audience) })}${kpiCard({ icon: '✅', tone: 'green', title: 'Submitted', value: s.submitted, sub: s.sent ? Math.round(100 * s.submitted / s.sent) + '%' : '' })}
      ${kpiCard({ icon: f.compulsory && pending ? '🚨' : '⏳', tone: f.compulsory && pending ? 'rose' : 'amber', title: f.compulsory ? 'Not filled (compulsory)' : 'Not submitted', value: pending, sub: `${s.inprogress} started, ${s.notstarted} not opened` })}
      ${quiz ? kpiCard({ icon: '🎯', tone: 'cyan', title: 'Average score', value: s.avg_pct == null ? '—' : s.avg_pct + '%', sub: s.waiting ? `${s.waiting} waiting for your marks` : (s.high_pct != null ? `highest ${s.high_pct}%` : '') }) : ''}</div>
    <div class="ss-tabs"><button class="ss-tab ${TF.tab === 'rows' ? 'active' : ''}" data-rt="rows">Students and answers</button><button class="ss-tab ${TF.tab === 'stats' ? 'active' : ''}" data-rt="stats">${f.kind === 'survey' ? '📊 Results' : 'Question statistics'}</button></div><div id="tfr-body"></div>`;
  document.getElementById('tfr-back').onclick = () => { TF.view = 'list'; teacherForms(body); };
  body.querySelectorAll('[data-rt]').forEach(b => b.onclick = () => { TF.tab = b.dataset.rt; tfResponses(body); });
  document.getElementById('tfr-xlsx').onclick = () => tfDownload(`/api/forms/${f.id}/export.xlsx`, tfSafe(f.title) + '_responses.xlsx');
  document.getElementById('tfr-zip').onclick = () => tfDownload(`/api/forms/${f.id}/export.zip`, tfSafe(f.title) + '_responses.zip');
  document.getElementById('tfr-remind')?.addEventListener('click', ev => act(ev.target, async () => { const x = await Api.post(`/api/forms/${f.id}/remind`); showToast(`Reminded ${x.reminded} student${x.reminded === 1 ? '' : 's'}`, 'success', 3000); }));
  document.getElementById('tfr-more').onclick = () => tfSendModal(f.id, true, () => tfResponses(body));
  document.getElementById('tfr-edit').onclick = () => tfOpenBuilder(f.id);
  document.getElementById('tfr-close')?.addEventListener('click', async () => { if (await uiConfirm('Close this form now? Students can no longer submit.')) Api.post(`/api/forms/${f.id}/close`).then(() => tfResponses(body)).catch(tfErr); });
  document.getElementById('tfr-reopen')?.addEventListener('click', () => {
    openModal(`<h3>Reopen</h3><div class="portal-field"><label for="ro-t">New closing time</label><input id="ro-t" type="datetime-local" value="${tfToInput(new Date(Date.now() + 3 * 864e5).toISOString())}" /></div><div class="portal-error" id="ro-err" role="alert"></div>
      <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ro-ok">Reopen</button></div>`);
    document.getElementById('ro-ok').onclick = ev => act(ev.target, async () => { await Api.post(`/api/forms/${f.id}/reopen`, { closes_at: tfToIso(document.getElementById('ro-t').value) }); closeModal(); tfResponses(body); }, document.getElementById('ro-err'));
  });
  const host = document.getElementById('tfr-body');
  if (TF.tab === 'stats') return tfStats(host, r);
  const sel = (id, label, opts, cur) => `<select id="${id}" aria-label="${label}"><option value="">${label}</option>${opts.map(o => `<option value="${o}" ${String(cur) === String(o) ? 'selected' : ''}>${o}</option>`).join('')}</select>`;
  host.innerHTML = `<div class="card ss-card"><div class="tf-filters"><select id="rf-status" aria-label="Status">${[['all', 'Everyone'], ['submitted', 'Submitted'], ['pending', 'Not submitted']].map(([v, l]) => `<option value="${v}" ${rf.status === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
      ${sel('rf-branch', 'Any branch', r.branches, rf.branch)}${sel('rf-year', 'Any year', r.years, rf.year)}${sel('rf-section', 'Any section', r.sections, rf.section)}
      <input id="rf-q" type="search" placeholder="Name, roll no, CRN or URN" value="${esc(rf.q)}" /></div>
    ${r.rows.length ? `<div class="table-wrap"><table class="ss-table tf-table"><thead><tr><th>#</th><th>Student</th><th>Roll no</th><th>CRN</th><th>Class</th><th>Status</th><th>Submitted</th>${quiz ? '<th>Score</th>' : ''}<th></th></tr></thead><tbody>
      ${r.rows.map((x, n) => `<tr><td>${n + 1}</td><td><b>${esc(x.student.name)}</b><br><small class="muted">${esc(x.student.email)}</small></td><td>${esc(x.student.roll)}</td><td>${esc(x.student.crn || '—')}</td><td>${esc(x.student.branch)} · Y${x.student.year} · ${esc(x.student.section)}</td>
        <td>${x.status === 'submitted' ? '<span class="chip chip-success">Submitted</span>' : x.status === 'inprogress' ? '<span class="chip chip-warning">Started</span>' : `<span class="chip chip-${f.compulsory ? 'danger' : 'neutral'}">Not opened</span>`}${x.timed_out ? ' <span class="chip chip-warning">timer ran out</span>' : ''}</td>
        <td>${x.submitted_at ? esc(tfWhen(x.submitted_at)) : '—'}${x.attempts_used > 1 ? `<br><small class="muted">${x.attempts_used} attempts</small>` : ''}</td>
        ${quiz ? `<td>${x.status === 'submitted' ? `<b>${x.score ?? '—'}</b> / ${x.max}${x.needs_review ? ' <span class="chip chip-warning">to mark</span>' : ''}` : '—'}</td>` : ''}<td>${x.status === 'submitted' && x.response_id ? `<button class="btn btn-secondary btn-sm" data-view="${x.response_id}">View${quiz ? ' / mark' : ''}</button>` : ''}</td></tr>`).join('')}</tbody></table></div>` : empty('🔍', 'No students match', 'Change the filters above.')}</div>`;
  const reload = () => { TF.rf = { status: document.getElementById('rf-status').value, branch: document.getElementById('rf-branch').value, year: document.getElementById('rf-year').value, section: document.getElementById('rf-section').value, q: document.getElementById('rf-q').value.trim() }; tfResponses(body); };
  ['rf-status', 'rf-branch', 'rf-year', 'rf-section'].forEach(id => document.getElementById(id).onchange = reload);
  let t; document.getElementById('rf-q').oninput = () => { clearTimeout(t); t = setTimeout(reload, 350); };
  host.querySelectorAll('[data-view]').forEach(b => b.onclick = () => tfViewAnswer(r, r.rows.find(x => x.response_id === +b.dataset.view), () => tfResponses(body)));
}

function tfViewAnswer(r, row, refresh) {
  const quiz = r.form.kind === 'quiz', st = row.student;
  const show = (q, v) => v == null || v === '' || (Array.isArray(v) && !v.length) ? '<span class="muted">No answer</span>' : esc(Array.isArray(v) ? v.join(', ') : String(v));
  openModal(`<h3>${esc(st.name)} <small class="muted">· Roll ${esc(st.roll)} · ${esc(st.branch)} Year ${st.year} ${esc(st.section)}</small></h3><div class="tf-view">
    ${r.questions.map((q, i) => { const files = row.file_rows.filter(x => x.qid === q.id), got = row.marks[q.id], manual = quiz && q.marks > 0 && !(q.config.correct && q.config.correct.length);
      return `<div class="tf-vq"><div class="tf-vtop"><b>${i + 1}. ${esc(q.text)}</b>${q.required ? ' <span class="chip chip-danger">Required</span>' : ''}</div>
        ${q.qtype === 'file' ? (files.length ? files.map(x => `<div><button class="ex-link" data-file="${x.id}|${esc(x.name)}">📎 ${esc(x.name)}</button> <small class="muted">${Math.round(x.size / 1024)} KB</small></div>`).join('') : '<span class="muted">No file</span>') : `<div class="tf-vans">${show(q, row.answers[q.id])}</div>`}
        ${quiz && q.marks > 0 ? `<div class="tf-vmarks">${manual ? `<label>Marks <input type="number" min="0" max="${q.marks}" step="0.5" data-mk="${q.id}" value="${got ?? ''}" style="width:80px" /> / ${q.marks}</label>${got == null ? ' <span class="chip chip-warning">to mark</span>' : ''}` : `<span class="${got >= q.marks ? 'ex-pos' : 'ex-neg'}">${got ?? 0} / ${q.marks}</span> <small class="muted">marked automatically · correct: ${esc((q.config.correct || []).join(', '))}</small>`}</div>` : ''}</div>`; }).join('')}</div>
    <div class="portal-error" id="va-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button>${quiz ? '<button class="btn btn-primary" id="va-save">Save marks</button>' : ''}</div>`);
  document.querySelectorAll('#modal-box [data-file]').forEach(b => b.onclick = () => { const [id, name] = b.dataset.file.split('|'); openFile('/api/forms/files/' + id, name); });
  document.getElementById('va-save')?.addEventListener('click', ev => act(ev.target, async () => {
    const marks = {}; document.querySelectorAll('#modal-box [data-mk]').forEach(i => { if (i.value !== '') marks[i.dataset.mk] = +i.value; });
    if (!Object.keys(marks).length) throw new Error('Type the marks first.');
    const x = await Api.put(`/api/forms/responses/${row.response_id}/marks`, { marks }); closeModal(); showToast(`Saved: ${x.score} / ${x.max}`, 'success', 2500); refresh();
  }, document.getElementById('va-err')));
}

function tfStats(host, r) {
  host.innerHTML = r.question_stats.length ? r.question_stats.map((s, i) => { const total = Object.values(s.counts || {}).reduce((a, b) => a + b, 0);
    return `<div class="card ss-card"><b>${i + 1}. ${esc(s.text)}</b> <small class="muted">${esc(tfLabel(s.qtype))} · ${s.answered} answered, ${s.skipped} skipped${s.correct_pct != null ? ` · ${s.correct_pct}% got it right` : ''}</small>
      ${s.counts ? Object.entries(s.counts).map(([k, v]) => `<div class="ex-cat"><div style="flex:1"><div class="ex-cattop"><span>${esc(k)}</span><span class="muted">${v} (${total ? Math.round(100 * v / total) : 0}%)</span></div><div class="ex-prog thin"><i style="width:${total ? Math.round(100 * v / total) : 0}%"></i></div></div></div>`).join('')
        : s.avg != null ? `<p class="small">Smallest ${s.min} · average ${s.avg} · largest ${s.max}</p>` : '<p class="muted small">Written answers are in the Excel file.</p>'}</div>`; }).join('') : empty('📊', 'No questions');
}
