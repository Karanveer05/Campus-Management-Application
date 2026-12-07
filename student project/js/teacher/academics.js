/* ====== TEACHER PANEL: Subject, Syllabus (lesson plans), Examinations, Leaves ====== */

async function teacherSubject(body) {
  body.innerHTML = '<div id="sj-body"></div>'; const host = document.getElementById('sj-body'); loading(host);
  try {
    const plans = await Api.get('/api/lessonplans/sent');
    const by = {};
    (Portal.user.teacher.subjects || []).forEach(s => by[s] ??= { subject: s, classes: new Set(), topics: 0, sum: 0 });
    plans.forEach(p => { const x = by[p.subject] ??= { subject: p.subject, classes: new Set(), topics: 0, sum: 0 }; if (p.class_label) x.classes.add(p.class_label); x.topics++; x.sum += p.progress; });
    const rows = Object.values(by).map((x, i) => ({ id: 'SU' + (128390 + i), subject: x.subject, classes: [...x.classes], topics: x.topics, progress: x.topics ? Math.round(x.sum / x.topics) : 0 }));
    dataTable(host, { title: 'Subject List', rows, searchText: r => r.subject,
      columns: [{ label: 'ID', cell: r => `<a class="link">${r.id}</a>` }, { label: 'Name', cell: r => `<strong>${esc(r.subject)}</strong>` },
        { label: 'Classes', cell: r => r.classes.length ? esc(r.classes.join(' · ')) : '—' }, { label: 'Topics', cell: r => r.topics },
        { label: 'Syllabus', cell: r => `<div class="mini-bar"><div class="bar"><div class="bar-fill" style="width:${r.progress}%;background:${BAR_COLORS[r.progress % 6]}"></div></div><b>${r.progress}%</b></div>` },
        { label: 'Status', cell: () => pill('Active', 'success') }],
      empty: { icon: '📚', title: 'No subjects yet', hint: 'Add your subjects on My Profile, then add topics on the Syllabus page.' } });
  } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}

async function teacherSyllabus(body) {
  body.innerHTML = '<div id="cs-body"></div><div id="sy-body"></div>'; drawCollegeSyllabus(document.getElementById('cs-body'), 'teacher'); const host = document.getElementById('sy-body'); loading(host);
  const load = async () => {
    let rows;
    try { rows = await Api.get('/api/lessonplans/sent'); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    dataTable(host, { title: 'Syllabus / Lesson Plan', rows, searchText: r => `${r.subject} ${r.title} ${r.class_label}`,
      toolbar: '<button class="btn btn-primary btn-sm" id="sy-add">+ Add Topic</button>',
      columns: [{ label: 'Topic', cell: r => `<strong>${esc(r.title)}</strong>` }, { label: 'Subject', cell: r => esc(r.subject) }, { label: 'Class', cell: r => esc(r.class_label || '—') },
        { label: 'Students', cell: r => r.students },
        { label: 'Progress', cell: r => `<div class="range-cell"><input type="range" min="0" max="100" step="5" value="${r.progress}" data-p="${r.id}" aria-label="Progress for ${esc(r.title)}"><b id="pv-${r.id}">${r.progress}%</b></div>` },
        { label: 'Status', cell: r => pill(...progressTone(r.progress)) }, { label: 'Action', cell: r => `<button class="icon-btn" data-del="${r.id}" aria-label="Delete topic">🗑</button>` }],
      empty: { icon: '📚', title: 'No topics yet', hint: 'Add the topics you plan to teach and keep their progress up to date.' },
      onRender: root => {
        root.querySelectorAll('[data-p]').forEach(r => {
          r.oninput = () => document.getElementById('pv-' + r.dataset.p).textContent = r.value + '%';
          r.onchange = () => act(r, async () => { await Api.put('/api/lessonplans/' + r.dataset.p, { progress: +r.value }); showToast('Progress saved', 'success'); load(); });
        });
        root.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { if (await uiConfirm('Delete this topic?')) act(b, async () => { await Api.del('/api/lessonplans/' + b.dataset.del); load(); }); });
        document.getElementById('sy-add')?.addEventListener('click', addTopicModal);
      } });
  };
  const addTopicModal = () => {
    openModal(`<h3>Add syllabus topic</h3>
      <div class="portal-grid"><div class="portal-field"><label for="lp-subject">Subject *</label><input id="lp-subject" list="lp-subs" maxlength="120"></div>
        <div class="portal-field"><label for="lp-progress">Progress so far (%)</label><input id="lp-progress" type="number" min="0" max="100" value="0"></div></div>
      <datalist id="lp-subs">${(Portal.user.teacher.subjects || []).map(s => `<option value="${esc(s)}">`).join('')}</datalist>
      <div class="portal-field"><label for="lp-title">Topic *</label><input id="lp-title" maxlength="200" placeholder="e.g. Decision Trees"></div>
      <div class="portal-field"><label for="lp-class">Class label</label><input id="lp-class" maxlength="80" placeholder="e.g. CSE 3rd Year, Section A"></div>
      ${audienceHtml('lp')}<div class="portal-error" id="lp-err" role="alert"></div>
      <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="lp-save">Add topic</button></div>`);
    bindAudiencePreview('lp');
    document.getElementById('lp-save').onclick = ev => {
      const g = id => document.getElementById(id).value.trim(), err = document.getElementById('lp-err'), aud = readAudience('lp');
      if (!g('lp-subject') || !g('lp-title')) return void (err.textContent = 'Subject and topic are required');
      if (!Object.keys(aud).length) return void (err.textContent = 'Choose the class this topic is for');
      act(ev.target, async () => { await Api.post('/api/lessonplans', { subject: g('lp-subject'), title: g('lp-title'), class_label: g('lp-class'), progress: +g('lp-progress') || 0, audience: aud });
        closeModal(); showToast('Topic added', 'success'); load(); }, err);
    };
  };
  load();
}

async function teacherExams(body) {
  body.innerHTML = '<div id="ex-body"></div>'; const host = document.getElementById('ex-body'); loading(host);
  const load = async () => {
    let rows;
    try { rows = await Api.get('/api/exams/sent'); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    dataTable(host, { title: 'Exam List', rows, searchText: r => `${r.name} ${r.subject}`,
      toolbar: '<button class="btn btn-primary btn-sm" id="ex-add">+ Add Exam</button>',
      columns: [{ label: 'Exam', cell: r => `<strong>${esc(r.name)}</strong>` }, { label: 'Subject', cell: r => esc(r.subject) }, { label: 'Class', cell: r => esc(audLabel(r.audience)) }, { label: 'Date', cell: r => fmtD(r.exam_date) },
        { label: 'Time', cell: r => `${to12h(r.start)} – ${to12h(r.end)}` }, { label: 'Room', cell: r => esc(r.room || '—') }, { label: 'Max / Pass', cell: r => `${r.max_marks} / ${r.min_marks}` },
        { label: 'Marks entered', cell: r => r.results_entered >= r.recipients && r.recipients ? pill('All ' + r.recipients, 'success') : pill(`${r.results_entered}/${r.recipients}`, r.results_entered ? 'warning' : 'neutral') },
        { label: 'Action', cell: r => `<button class="btn btn-secondary btn-sm" data-marks="${r.id}">Enter marks</button> <button class="icon-btn" data-del="${r.id}" aria-label="Delete exam">🗑</button>` }],
      empty: { icon: '📝', title: 'No exams yet', hint: 'Schedule an exam for a class, then enter the marks.' },
      onRender: root => {
        root.querySelectorAll('[data-marks]').forEach(b => b.onclick = () => marksSheet(b.dataset.marks, load));
        root.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { if (await uiConfirm('Delete this exam and its results?')) act(b, async () => { await Api.del('/api/exams/' + b.dataset.del); showToast('Exam deleted', 'success'); load(); }); });
        document.getElementById('ex-add')?.addEventListener('click', () => addExamModal(load));
      } });
  };
  load();
}

function addExamModal(done) {
  openModal(`<h3>Schedule an exam</h3>
    <div class="portal-grid"><div class="portal-field"><label for="ex-name">Exam name *</label><input id="ex-title" maxlength="120" placeholder="e.g. Unit Test 3"></div>
      <div class="portal-field"><label for="ex-subject">Subject *</label><input id="ex-subject" list="ex-subs" maxlength="120"></div>
      <div class="portal-field"><label for="ex-date">Date *</label><input id="ex-date" type="date"></div><div class="portal-field"><label for="ex-room">Room</label><input id="ex-room" maxlength="64"></div>
      <div class="portal-field"><label for="ex-start">Start *</label><input id="ex-start" type="time" value="10:00"></div><div class="portal-field"><label for="ex-end">End *</label><input id="ex-end" type="time" value="11:30"></div>
      <div class="portal-field"><label for="ex-max">Max marks</label><input id="ex-max" type="number" min="1" max="1000" value="50"></div><div class="portal-field"><label for="ex-min">Pass marks</label><input id="ex-min" type="number" min="0" max="1000" value="20"></div></div>
    <datalist id="ex-subs">${(Portal.user.teacher.subjects || []).map(s => `<option value="${esc(s)}">`).join('')}</datalist>
    ${audienceHtml('ex')}<div class="portal-error" id="ex-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ex-save">Schedule</button></div>`);
  bindAudiencePreview('ex');
  document.getElementById('ex-save').onclick = ev => {
    const g = id => document.getElementById(id).value.trim(), err = document.getElementById('ex-err'), aud = readAudience('ex');
    if (!g('ex-title') || !g('ex-subject') || !g('ex-date')) return void (err.textContent = 'Name, subject and date are required');
    if (!Object.keys(aud).length) return void (err.textContent = 'Choose which class takes this exam');
    act(ev.target, async () => { const r = await Api.post('/api/exams', { name: g('ex-title'), subject: g('ex-subject'), exam_date: g('ex-date'), start: g('ex-start'), end: g('ex-end'),
      room: g('ex-room') || null, max_marks: +g('ex-max') || 100, min_marks: +g('ex-min') || 0, audience: aud });
      closeModal(); showToast(`Exam scheduled for ${r.recipients} student${r.recipients === 1 ? '' : 's'}`, 'success'); done(); }, err);
  };
}

async function marksSheet(eid, done) {
  openModal('<h3>Marks</h3><div class="skeleton"></div>');
  try {
    const { exam, rows } = await Api.get(`/api/exams/${eid}/sheet`);
    document.getElementById('modal-box').innerHTML = `<h3>${esc(exam.name)} · ${esc(exam.subject)}</h3><p class="muted">${fmtD(exam.exam_date)} · out of ${exam.max_marks} (pass ${exam.min_marks})</p>
      <div class="table-wrap"><table class="data"><thead><tr><th>Roll</th><th>Student</th><th>Class</th><th>Marks</th><th>Absent</th></tr></thead><tbody>
      ${rows.map(r => `<tr><td>${esc(r.roll_number)}</td><td><strong>${esc(r.name)}</strong></td><td>${esc(r.branch)} ${r.year}${esc(r.section)}</td>
        <td><input class="num mk" type="number" min="0" max="${exam.max_marks}" step="0.5" data-s="${r.id}" value="${r.marks ?? ''}" ${r.absent ? 'disabled' : ''}></td>
        <td><input type="checkbox" class="ab" data-s="${r.id}" ${r.absent ? 'checked' : ''} aria-label="Absent: ${esc(r.name)}"></td></tr>`).join('')}</tbody></table></div>
      <div class="portal-error" id="mk-err" role="alert"></div>
      <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button><button class="btn btn-primary" id="mk-save">Save marks</button></div>`;
    document.querySelectorAll('.ab').forEach(c => c.onchange = () => { const m = document.querySelector(`.mk[data-s="${c.dataset.s}"]`); m.disabled = c.checked; if (c.checked) m.value = ''; });
    document.getElementById('mk-save').onclick = ev => {
      const out = [], err = document.getElementById('mk-err');
      for (const r of rows) {
        const m = document.querySelector(`.mk[data-s="${r.id}"]`), ab = document.querySelector(`.ab[data-s="${r.id}"]`).checked;
        if (!ab && m.value === '') continue;                                        // not entered yet: leave as is
        if (!ab && (+m.value < 0 || +m.value > exam.max_marks)) return void (err.textContent = `${r.name}: marks must be between 0 and ${exam.max_marks}`);
        out.push({ student_id: r.id, marks: ab ? null : +m.value, absent: ab });
      }
      if (!out.length) return void (err.textContent = 'Enter at least one mark');
      act(ev.target, async () => { const r = await Api.put(`/api/exams/${eid}/results`, { rows: out }); closeModal(); showToast(`Saved ${r.saved} result${r.saved === 1 ? '' : 's'}`, 'success'); done(); }, err);
    };
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}

async function teacherLeaves(body) {
  body.innerHTML = '<div id="lv-body"></div>'; const host = document.getElementById('lv-body'); loading(host);
  const load = async () => {
    let rows;
    try { rows = await Api.get('/api/leaves/inbox'); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    dataTable(host, { title: 'Leave Requests (your mentees)', rows, searchText: r => `${r.student.name} ${r.kind} ${r.status}`,
      columns: [{ label: 'Student', cell: r => `<div class="row-who">${Avatar.html(r.student.id, r.student.name, r.student.has_avatar, 34)}<div><strong>${esc(r.student.name)}</strong><div class="muted">${esc(r.student.branch)} · Y${r.student.year} · ${esc(r.student.section)}</div></div></div>` },
        { label: 'Type', cell: r => esc(r.kind) }, { label: 'Dates', cell: r => `${fmtDShort(r.from_date)}${r.to_date !== r.from_date ? ' – ' + fmtDShort(r.to_date) : ''}` }, { label: 'Days', cell: r => dayCount(r.from_date, r.to_date) },
        { label: 'Reason', cell: r => esc(r.reason || '—') }, { label: 'Documents', cell: r => leaveFilesHtml(r) }, { label: 'Status', cell: r => pill(...LEAVE_PILL[r.status]) },
        { label: 'Action', cell: r => r.status === 'pending' ? `<button class="icon-btn ok" data-ok="${r.id}" aria-label="Approve">✓</button> <button class="icon-btn no" data-no="${r.id}" aria-label="Decline">✕</button>` : esc(r.decision_note || r.mentor_note || '') }],
      empty: { icon: '🌴', title: 'No leave requests', hint: 'Requests from your mentees show up here.' },
      onRender: root => (bindLeaveFiles(root), root).querySelectorAll('[data-ok],[data-no]').forEach(b => b.onclick = () => {
        const approve = !!b.dataset.ok, id = b.dataset.ok || b.dataset.no;
        openModal(`<h3>${approve ? 'Approve' : 'Decline'} leave</h3>${approve ? '<p class="muted small">Long leaves are only verified by you; the HOD then gives the final approval.</p>' : ''}<div class="portal-field"><label for="lv-note">Note (optional)</label><input id="lv-note" maxlength="300"></div>
          ${leaveFileField('lv-afiles', 'Attach a document to your answer (optional)')}
          <div class="portal-error" id="lv-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="lv-go">${approve ? 'Approve' : 'Decline'}</button></div>`);
        document.getElementById('lv-go').onclick = ev => act(ev.target, async () => { const r = await Api.post(`/api/leaves/${id}/decide`, { approve, note: document.getElementById('lv-note').value });
          await uploadLeaveFiles(id, document.getElementById('lv-afiles')).catch(e => showToast('Answer saved, but the document was not added: ' + e.message, 'warning', 8000)); closeModal();
          showToast(r.status === 'verified' ? 'Verified: sent to the HOD for approval' : approve ? 'Leave approved' : 'Leave declined', 'success'); Notifs.badges(); load(); }, document.getElementById('lv-err'));
      }) });
  };
  load();
}
