/* ====== STUDENT PANEL: Subject, Syllabus, Examinations ====== */

const gradeOf = pct => pct == null ? '—' : pct >= 90 ? 'O' : pct >= 80 ? 'A+' : pct >= 70 ? 'A' : pct >= 60 ? 'B+' : pct >= 50 ? 'B' : pct >= 40 ? 'C+' : pct >= 35 ? 'C' : 'F';
const progressTone = p => p >= 100 ? ['Completed', 'success'] : p > 0 ? ['In progress', 'warning'] : ['Not started', 'neutral'];

Object.assign(ServerPages, {
  async subject() {
    const el = document.getElementById('page-subject');
    el.innerHTML = pageHead('Subject', ['Dashboard', 'Academic', 'Subject']) + '<div class="page-body"><div id="sub-body" class="mt"></div></div>';
    const host = document.getElementById('sub-body'); loading(host);
    try {
      const [lp, att, my, mine] = await Promise.all([Api.get('/api/lessonplans/mine'), Api.get('/api/attendance/me'), Api.get('/api/college/syllabus/mine').catch(() => ({ subjects: [] })), Api.get('/api/college/teachers').catch(() => ({}))]);
      const teacherOf = {}; lp.plans.forEach(p => { teacherOf[p.subject] ??= p.teacher; });
      const attOf = {}; att.subjects.forEach(a => { attOf[a.subject.toLowerCase()] = a; });
      const findAtt = (...names) => names.filter(Boolean).map(n => attOf[n.toLowerCase()]).find(Boolean);
      // college courses matched to the timetable, then the subjects a teacher added a lesson plan for
      const rows = my.subjects.map(s => ({ code: s.code, name: s.title, credits: s.credits ?? '—', ltp: s.ltp || '—', key: s.printed || s.title, auto: s.teacher || '', att: findAtt(s.printed, s.title), course: s }));
      const have = new Set(my.subjects.flatMap(s => [s.title, s.printed]).filter(Boolean).map(n => n.toLowerCase()));
      lp.subjects.filter(s => !have.has(s.subject.toLowerCase())).forEach((s, i) => rows.push({ code: 'SU' + (128390 + i), name: s.subject, credits: '—', ltp: '—', key: s.subject, auto: teacherOf[s.subject] || '', att: findAtt(s.subject) }));
      rows.forEach(r => { r.manual = mine[r.key] || ''; r.teacher = r.manual || r.auto; });   // typed in by the student first, otherwise the name read from the timetable
      // the books named in the syllabus ("Author, “Title”, edition, publisher, year"): show the book name and the author only
      const bookOf = b => {
        const m = b.match(/^(.*?)[,\s]*[“"]([^”"]+)[”"][,\s]*(.*)$/s), rest = (m ? m[3] : '').replace(/[.\s]+$/, '').split(',').map(s => s.trim()).filter(Boolean);
        const edition = rest.find(s => /edition|\bed\b|ed\./i.test(s)) || '', year = rest.find(s => /^(19|20)\d\d$/.test(s)) || '';
        const publisher = rest.filter(s => s !== edition && s !== year).join(', ');
        return m ? { title: m[2].trim(), author: m[1].trim(), edition, publisher, year } : { title: b.split(',')[0].trim(), author: '', edition: '', publisher: '', year: '', raw: b };
      };
      const editTeacher = async r => {
        const v = await uiPrompt((r.auto ? 'From your Time Table: ' + r.auto + '\n' : '') + 'Leave empty to use the Time Table name.', { title: 'Teacher of ' + r.name, value: r.manual || r.auto || '', maxlength: 120 });
        if (v === null) return;
        try { await Api.put('/api/college/teachers', { subject: r.key, teacher: v.trim() === r.auto ? '' : v.trim() }); showToast('Teacher saved.', 'success', 3000); ServerPages.subject(); } catch (e) { showToast(e.message, 'error', 6000); }
      };
      const open = i => { const c = rows[i].course; openModal(`<h3>Books: ${esc(c.title)}</h3>
        ${c.books.map(b => { const x = bookOf(b); return `<div class="lib-row" style="display:block;margin:12px 0"><b>${esc(x.title)}</b>
          ${[['Author', x.author], ['Edition', x.edition], ['Publisher', x.publisher], ['Year', x.year]].filter(r => r[1]).map(r => `<div class="small"><span class="muted">${r[0]}:</span> ${esc(r[1])}</div>`).join('')}${x.raw ? `<div class="muted small">${esc(x.raw)}</div>` : ''}</div>`; }).join('')}
        <div class="modal-actions"><button class="btn btn-secondary" id="sub-close">Close</button></div>`); document.getElementById('sub-close').onclick = closeModal; };
      dataTable(host, { title: 'Subject List', rows, searchText: r => `${r.code} ${r.name} ${r.teacher}`, onRender: () => { host.querySelectorAll('[data-open]').forEach(b => b.onclick = () => open(+b.dataset.open)); host.querySelectorAll('[data-tch]').forEach(b => b.onclick = () => editTeacher(rows[+b.dataset.tch])); },
        columns: [{ label: 'Code', cell: r => `<span class="cs-code">${esc(r.code)}</span>` }, { label: 'Name', cell: r => `<strong>${esc(r.name)}</strong>` }, { label: 'Credits', cell: r => r.credits },
          { label: 'L-T-P', cell: r => esc(r.ltp) }, { label: 'Teacher', cell: r => `${r.teacher ? esc(r.teacher) : '<span class="muted">Not on timetable</span>'}${r.manual ? ' <span class="chip" title="You typed this in">edited</span>' : ''} <button class="btn btn-secondary btn-sm" data-tch="${rows.indexOf(r)}" title="Edit the teacher" aria-label="Edit teacher">✎</button>` },
          { label: 'Attendance', cell: r => r.att ? pill(r.att.percent + '%', r.att.below_target ? 'danger' : 'success') : '—' },
          { label: 'Books', cell: r => r.course?.books?.length ? `<button class="btn btn-secondary btn-sm" data-open="${rows.indexOf(r)}">📖 ${r.course.books.length} book${r.course.books.length === 1 ? '' : 's'}</button>` : '—' }],
        empty: { icon: '📚', title: 'No subjects yet', hint: 'Subjects appear from your Time Table and the college syllabus, or once a teacher adds a syllabus for your class.' } });
    } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  },

  async syllabus() {
    const el = document.getElementById('page-syllabus');
    el.innerHTML = pageHead('Syllabus', ['Dashboard', 'Academic', 'Syllabus']) + '<div class="page-body"><div id="cs-body"></div><div id="syl-body" class="mt"></div></div>'; drawCollegeSyllabus(document.getElementById('cs-body'), 'student');
    const host = document.getElementById('syl-body'); loading(host);
    try {
      const lp = await Api.get('/api/lessonplans/mine');
      host.innerHTML = lp.subjects.length ? `<div class="syl-grid">${lp.subjects.map((s, i) => panel(esc(s.subject), `<div class="syl-total"><b>${s.progress}%</b> of the syllabus covered</div>
        <div class="bar"><div class="bar-fill" style="width:${s.progress}%;background:${BAR_COLORS[i % 6]}"></div></div>
        <div class="topic-list">${lp.plans.filter(p => p.subject === s.subject).map(p => `<div class="topic-row"><span>${esc(p.title)}</span><div class="mini-bar"><div class="bar"><div class="bar-fill" style="width:${p.progress}%;background:${BAR_COLORS[i % 6]}"></div></div></div>${pill(...progressTone(p.progress))}</div>`).join('')}</div>`,
        { action: `<span class="muted">${esc((lp.plans.find(p => p.subject === s.subject) || {}).teacher || '')}</span>` })).join('')}</div>`
        : empty('📚', 'No syllabus yet', 'Your teachers add lesson plans here.');
    } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  },

  async exams() {
    const el = document.getElementById('page-exams');
    el.innerHTML = pageHead('Examinations', ['Dashboard', 'Academic', 'Examinations']) +
      `<div class="page-body"><div class="tabs ex-tabs" id="ex-tabs"><button class="tab-btn active" data-t="schedule">Exam Schedule</button><button class="tab-btn" data-t="results">Results</button></div><div id="ex-body" class="mt"></div></div>`;
    const host = document.getElementById('ex-body'); loading(host);
    let rows;
    try { rows = await Api.get('/api/exams/mine'); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    const show = tab => {
      document.querySelectorAll('#ex-tabs .tab-btn').forEach(b => b.classList.toggle('active', b.dataset.t === tab));
      if (tab === 'schedule') {
        const list = rows.filter(r => r.upcoming);
        dataTable(host, { title: 'Upcoming exams', rows: list, searchText: r => `${r.name} ${r.subject}`,
          columns: [{ label: 'Exam', cell: r => `<strong>${esc(r.name)}</strong>` }, { label: 'Subject', cell: r => esc(r.subject) }, { label: 'Date', cell: r => fmtD(r.exam_date) },
            { label: 'Time', cell: r => `${to12h(r.start)} – ${to12h(r.end)}` }, { label: 'Room', cell: r => esc(r.room || '—') }, { label: 'Max / Pass', cell: r => `${r.max_marks} / ${r.min_marks}` },
            { label: 'Teacher', cell: r => esc(r.teacher) }, { label: 'In', cell: r => { const n = daysFrom(r.exam_date); return pill(n <= 0 ? 'Today' : `${n} day${n === 1 ? '' : 's'}`, n <= 7 ? 'danger' : 'info'); } }],
          empty: { icon: '📝', title: 'No upcoming exams' } });
      } else {
        const list = rows.filter(r => r.result).sort((a, b) => b.exam_date.localeCompare(a.exam_date));
        const avg = list.filter(r => r.result.percent != null);
        host.innerHTML = '<div id="res-sum"></div><div id="res-tbl" class="mt"></div>';
        document.getElementById('res-sum').innerHTML = avg.length ? `<div class="portal-cards kpis">${kpiCard({ icon: '🏆', tone: 'green', title: 'Average score', value: Math.round(avg.reduce((n, r) => n + r.result.percent, 0) / avg.length) + '%', sub: `${avg.length} results` })}
          ${kpiCard({ icon: '✅', tone: 'blue', title: 'Passed', value: list.filter(r => r.result.passed).length, sub: `of ${list.length} exams` })}
          ${kpiCard({ icon: '📉', tone: 'rose', title: 'Needs attention', value: list.filter(r => !r.result.passed).length, danger: list.some(r => !r.result.passed), sub: 'below pass marks or absent' })}</div>` : '';
        dataTable(document.getElementById('res-tbl'), { title: 'Exam results', rows: list, searchText: r => `${r.name} ${r.subject}`,
          columns: [{ label: 'Exam', cell: r => `<strong>${esc(r.name)}</strong><div class="muted">${fmtD(r.exam_date)}</div>` }, { label: 'Subject', cell: r => esc(r.subject) },
            { label: 'Marks', cell: r => r.result.absent ? 'Absent' : `${r.result.marks} / ${r.max_marks}` }, { label: '%', cell: r => r.result.percent == null ? '—' : r.result.percent + '%' },
            { label: 'Grade', cell: r => `<b>${gradeOf(r.result.percent)}</b>` }, { label: 'Result', cell: r => r.result.absent ? pill('Absent', 'warning') : r.result.passed ? pill('Pass', 'success') : pill('Fail', 'danger') }],
          empty: { icon: '🏆', title: 'No results yet', hint: 'Results appear after your teacher enters the marks.' } });
      }
    };
    document.querySelectorAll('#ex-tabs .tab-btn').forEach(b => b.onclick = () => show(b.dataset.t));
    show('schedule');
  },
});
