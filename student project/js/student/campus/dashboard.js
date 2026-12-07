/* ====== STUDENT PANEL: dashboard (Preskool layout, real data only) ====== */

Object.assign(ServerPages, {
  async dashboard() {
    const el = document.getElementById('page-dashboard');
    el.innerHTML = pageHead('Student Dashboard', ['Dashboard', 'Student Dashboard'],
      `<button class="btn btn-primary btn-sm" onclick="showPage('exams')">Exam Result</button><button class="btn btn-secondary btn-sm" onclick="showPage('leaves')">Apply Leave</button>`) +
      '<div class="pdash" id="campus-snap"><div class="skeleton"></div><div class="skeleton"></div></div>';
    const box = document.getElementById('campus-snap');
    try {
      const [dash, now, work, plan] = await Promise.all([Api.get('/api/dashboard/student'), Api.get('/api/timetable/now?' + nowQuery()), Api.get('/api/assignments/mine'), Api.get('/api/todos/planner').catch(() => ({ day: '', items: [] }))]);
      const u = Portal.user, s = u.student;
      const pending = dash.homeworks.filter(h => h.status !== 'submitted');
      const att = dash.attendance, attTotal = att.present + att.absent + att.late + att.halfday;
      const sub = x => x ? `${to12h(x.start)}–${to12h(x.end)}${x.room ? ' · Room ' + esc(x.room) : ''}${x.teacher_name ? '<br>' + esc(x.teacher_name) : ''}` : 'Nothing scheduled';
      const rl = dash.result_latest;
      const passed = rl && rl.subjects.every(x => !x.absent && x.marks != null && x.marks >= x.min);
      const perfLabels = dash.performance.map(p => p.month);
      const calMarks = new Map(); dash.marks.forEach(m => calMarks.set(m.date, (calMarks.get(m.date) ? calMarks.get(m.date) + ' · ' : '') + m.title));

      box.innerHTML = `
        <div class="a-hero">${heroCard({ avatar: Avatar.html(u.id, u.name, u.has_avatar, 76), tag: '#' + (s.urn || s.roll_number), name: u.name,
          lines: [`Class: ${esc(s.branch)} · Year ${s.year} &nbsp;|&nbsp; Section ${esc(s.section)}${s.subsection ? '/' + esc(s.subsection) : ''} &nbsp;|&nbsp; Roll No: ${esc(s.roll_number)}`,
            rl ? `${esc(rl.name)} &nbsp; <span class="chip pill chip-${passed ? 'success' : 'danger'}">${passed ? 'Pass' : 'Needs attention'}</span>` : `CRN ${esc(s.crn || '—')}`],
          action: `<button class="btn btn-primary btn-sm" onclick="showPage('profile')">Edit Profile</button>` })}</div>

        <div class="a-kpi portal-cards kpis">
          ${kpiCard({ icon: '📚', tone: 'blue', title: 'Current class', value: now.current ? esc(now.current.subject) : 'None', text: true, sub: sub(now.current) })}
          ${kpiCard({ icon: '⏭️', tone: 'teal', title: 'Next class', value: now.next ? esc(now.next.subject) : 'None', text: true, sub: sub(now.next) })}
          ${kpiCard({ icon: '📝', tone: 'amber', title: 'Pending work', value: pending.length, onclick: "showPage('assignments')",
            sub: pending[0] ? esc(pending[0].title) + ' · ' + timeLeft(pending[0].due_at) : 'All caught up 🎉' })}
          ${kpiCard({ icon: '📊', tone: 'green', title: 'Attendance', value: attTotal ? Math.round((att.present + att.late + att.halfday) * 100 / attTotal) + '%' : att.overall?.held ? Math.round(att.overall.percent) + '%' : '—', onclick: "showPage('attendance')",
            sub: attTotal ? `${att.absent} absent in ${att.window.toLowerCase()}` : att.overall?.held ? `${att.overall.attended} of ${att.overall.held} classes, all subjects` : 'No classes marked yet' })}
        </div>

        <div class="a-today" id="today-box"></div>
        <div class="a-quick">${quickLinks([{ icon: '📝', label: 'Home Work', tone: 'blue', go: "showPage('assignments')" }, { icon: '🏆', label: 'Exam Result', tone: 'green', go: "showPage('exams')" },
          { icon: '📅', label: 'Time Table', tone: 'amber', go: "showPage('timetable')" }, { icon: '✅', label: 'Attendance', tone: 'rose', go: "showPage('attendance')" }])}</div>

        <div class="a-att">${attendanceCard(att, dash.last7)}</div>

        <div class="a-side">
          ${panel('Schedules', '<div id="cal-box"></div>')}
          ${panel('Exams', dash.exams_upcoming.length ? `<div class="exam-list">${dash.exams_upcoming.map(e => { const n = daysFrom(e.exam_date);
            return `<div class="exam-item"><div class="exam-top"><strong>${esc(e.name)}</strong>${pill(n <= 0 ? 'Today' : `${n} Day${n === 1 ? '' : 's'} More`, n <= 7 ? 'danger' : 'info')}</div>
              <div class="muted">${esc(e.subject)}</div><div class="exam-meta"><span>📅 ${fmtD(e.exam_date)}</span><span>🕘 ${to12h(e.start)} - ${to12h(e.end)}</span>${e.room ? `<span>Room No : <b>${esc(e.room)}</b></span>` : ''}</div></div>`; }).join('')}</div>`
            : empty('📝', 'No upcoming exams'), { action: `<a class="link" href="javascript:showPage('exams')">View all</a>` })}
        </div>

        <div class="a-perf">${panel('Performance', dash.performance.some(p => p.score != null || p.attendance != null)
          ? AreaChart.html(perfLabels, [{ name: 'Avg. Score', color: ChartColors.blue, values: dash.performance.map(p => p.score) }, { name: 'Avg. Attendance', color: ChartColors.cyan, values: dash.performance.map(p => p.attendance) }])
          : empty('📈', 'No data yet', 'Scores and attendance show up here month by month.'))}</div>

        <div class="a-hw">${panel('Home Works', dash.homeworks.length ? `<div class="hw-list">${dash.homeworks.map(h => `<button class="hw-row" data-w="${h.id}">
          <div class="hw-main"><span class="hw-tag">🏷 ${esc(h.subject)}</span><strong>${esc(h.title)}</strong>
            <span class="muted">${esc(h.teacher)} · Due by : ${fmtDT(h.due_at)}</span></div>${ring(h.progress, h.status === 'submitted' ? ChartColors.green : h.status === 'overdue' ? ChartColors.red : ChartColors.yellow)}</button>`).join('')}</div>`
          : empty('🎉', 'No home work'), { action: `<a class="link" href="javascript:showPage('assignments')">View all</a>` })}</div>

        <div class="a-leave">${panel('Leave Status', dash.leaves.length ? `<div class="notice-list">${dash.leaves.map(l => iconRow({ icon: '📅', tone: 'rose', title: esc(l.kind) + ' Leave',
          sub: `Leave Date : ${fmtDShort(l.from_date)}${l.to_date !== l.from_date ? ' - ' + fmtDShort(l.to_date) : ''}`, right: pill(...LEAVE_PILL[l.status]) })).join('')}</div>` : empty('🌴', 'No leave requests'),
          { action: `<a class="link" href="javascript:showPage('leaves')">Apply</a>` })}</div>

        <div class="a-result">${panel('Exam Result', rl ? `<div class="chip-row">${rl.subjects.map((x, i) => `<span class="mchip" style="--c:${BAR_COLORS[i % 6]}">${esc(x.subject.slice(0, 3))}: <b>${x.absent ? 'Abs' : x.marks}</b></span>`).join('')}</div>
          ${barChart(rl.subjects.map(x => ({ label: x.subject.slice(0, 3), percent: x.absent || x.marks == null ? null : Math.round(x.marks * 100 / x.max), title: `${x.subject}: ${x.absent ? 'absent' : x.marks + '/' + x.max}` })))}`
          : empty('🏆', 'No results yet'), { action: rl ? `<span class="pill-select">${esc(rl.name)}</span>` : '' })}</div>

        <div class="a-events">${panel('Upcoming Events', dash.events.length ? `<div class="notice-list">${dash.events.map(e => iconRow({ icon: EVENT_ICON[e.kind][0], tone: EVENT_ICON[e.kind][1], title: esc(e.title),
          sub: `${fmtDShort(e.start_date)}${e.start_time ? ' · ' + to12h(e.start_time) : ''}${e.location ? ' · ' + esc(e.location) : ''}` })).join('')}</div>` : empty('🎉', 'No upcoming events'),
          { action: `<a class="link" href="javascript:showPage('events')">View all</a>` })}</div>

        <div class="a-fac">${panel('Class Faculties', dash.faculties.length ? `<div class="fac-row">${dash.faculties.map(f => `<div class="fac">${Avatar.html(f.user_id, f.name, f.has_avatar, 52)}
          <strong>${esc(f.name)}</strong><span class="muted">${esc(f.subject)}${f.is_mentor ? ' · Mentor' : ''}</span>
          <div class="fac-btns">${f.contact ? `<a class="btn btn-secondary btn-sm" href="mailto:${esc(f.contact)}">Email</a>` : ''}<button class="btn btn-primary btn-sm" onclick="Chat.openWith(${f.user_id})">Message</button></div></div>`).join('')}</div>`
          : empty('👩‍🏫', 'No faculty yet'))}</div>

        <div class="a-notice">${panel('Notice Board', dash.notices.length ? `<div class="notice-list">${dash.notices.map((n, i) => iconRow({ icon: '📢', tone: ['blue', 'green', 'rose', 'teal', 'amber'][i % 5], title: esc(n.title),
          sub: `Added on : ${fmtD(n.created_at)}`, right: '<span class="chev">›</span>', attrs: `onclick="showPage('announcements')" role="button" tabindex="0"` })).join('')}</div>` : empty('📢', 'No notices'),
          { action: `<a class="link" href="javascript:showPage('announcements')">View all</a>` })}</div>

        <div class="a-syl">${panel('Syllabus', dash.syllabus.length ? `<div class="syl-note">These results are obtained from the syllabus completion of your class.</div>
          <div class="syl-list">${dash.syllabus.map((x, i) => `<div class="syl-row"><span>${esc(x.subject)}</span><div class="bar"><div class="bar-fill" style="width:${x.progress}%;background:${BAR_COLORS[i % 6]}"></div></div><b>${x.progress}%</b></div>`).join('')}</div>`
          : empty('📚', 'No syllabus yet'), { action: `<a class="link" href="javascript:showPage('syllabus')">View all</a>` })}</div>

        <div class="a-todo">${panel('Todo', TodoPanel.html(dash.todos) + plannerList(plan), { id: 'todo-panel' })}</div>`;

      const drawToday = async offset => {
        const target = new Date(); target.setDate(target.getDate() + offset);
        const q = `day=${(target.getDay() + 6) % 7}&time=${hhmmNow()}`;
        const data = offset === 0 ? now : await Api.get('/api/timetable/now?' + q);
        const rows = data.today.filter(e => e.kind !== 'break' || true);
        const status = e => offset < 0 ? ['Completed', 'success'] : offset > 0 ? ['Upcoming', 'info'] : classStatus(e, hhmmNow());
        document.getElementById('today-box').innerHTML = panel("Today's Class", rows.length ? `<div class="class-list">${rows.map(e => { const [txt, tone] = status(e);
          return `<div class="class-row tone-${subjectTone(e.subject)}"><span class="class-time">${to12h(e.start)}<small>${to12h(e.end)}</small></span>
            <div><strong>${esc(e.subject)}</strong><div class="muted">${[e.kind !== 'lecture' ? e.kind : '', e.room ? 'Room ' + esc(e.room) : '', esc(e.teacher_name || '')].filter(Boolean).join(' · ') || ' '}</div></div>${e.kind === 'break' ? '' : pill(txt, tone)}</div>`; }).join('')}</div>`
          : empty('🎉', offset === 0 ? 'No classes today' : 'No classes this day', 'Add or change classes on the Time Table page.'),
          { action: `<span class="datenav"><button aria-label="Previous day" data-d="-1">‹</button><span>${target.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })}</span><button aria-label="Next day" data-d="1">›</button></span>` });
        document.querySelectorAll('#today-box [data-d]').forEach(b => b.onclick = () => drawToday(offset + +b.dataset.d));
      };
      drawToday(0);
      Calendar.mount(document.getElementById('cal-box'), calMarks);
      AreaChart.bind(box);
      Avatar.hydrate(box);
      TodoPanel.bind(document.getElementById('todo-panel'), () => keepPlace(() => ServerPages.dashboard()));     // a new task: redraw, but stay where you were
      plannerBind(document.getElementById('todo-panel'), plan.day, () => keepPlace(() => ServerPages.dashboard()));
      box.querySelectorAll('[data-w]').forEach(b => b.onclick = () => assignmentModal(work.find(a => a.id == b.dataset.w)));
    } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  },
});
