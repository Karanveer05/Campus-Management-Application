/* ====== TEACHER PANEL: dashboard (Preskool teacher layout, real data only) ====== */

const COMING_ICON = { exam: '📝', assignment: '📚', event: '🎉', meeting: '👥', holiday: '🌴' };

async function teacherDashboard(body) {
  loading(body);
  try {
    const [dash, now] = await Promise.all([Api.get('/api/dashboard/teacher'), Api.get('/api/timetable/now?' + nowQuery())]);
    const u = Portal.user, t = u.teacher, hhmm = hhmmNow();
    const sy = dash.syllabus, att = dash.attendance;
    const calMarks = new Map(); dash.marks.forEach(m => calMarks.set(m.date, (calMarks.get(m.date) ? calMarks.get(m.date) + ' · ' : '') + m.title));
    const pend = dash.leaves_pending_count, today = localKey(new Date().toISOString());
    const upcoming = dash.marks.filter(m => m.date >= today).sort((x, y) => x.date.localeCompare(y.date)).slice(0, 6);
    const shortClass = l => l.replace(' Year, Section ', ' · ').replace('rd', '').replace('nd', '').replace('st', '');

    body.innerHTML = `
      <div class="welcome-banner tbanner"><div class="welcome-text"><h2>${greeting()}, ${esc(u.name)} 👋</h2><p>Have a good day at work</p>
        <p class="notice-line">Notice : ${pend ? `${pend} leave request${pend === 1 ? ' is' : 's are'} waiting for your decision.` : 'Nothing is waiting for you right now.'}</p></div></div>

      <div class="pdash teacher-dash">
        <div class="t-hero">${heroCard({ avatar: Avatar.html(u.id, u.name, u.has_avatar, 76), tag: '#' + t.teacher_id, name: u.name,
          lines: [`${dash.classes_taught.length ? 'Classes : ' + esc(dash.classes_taught.map(shortClass).join(', ')) : 'Add your timetable to see your classes'}`, `${esc(t.department)}${t.subjects.length ? ' &nbsp;•&nbsp; ' + esc(t.subjects.join(', ')) : ''}`],
          action: `<button class="btn btn-primary btn-sm" onclick="teacherGo('profile')">Edit Profile</button>` })}</div>

        <div class="t-syl">${panel('Syllabus', sy.completed == null ? empty('📚', 'No lesson plans yet', 'Add topics on the Syllabus page.') :
          `<div class="syl-donut">${donut([{ value: sy.completed, color: ChartColors.green }, { value: 100 - sy.completed, color: ChartColors.red }], sy.completed + '%', 'Completed', 130)}
            <div class="att-legend wide col"><span><i style="background:${ChartColors.green}"></i>Completed : <b>${sy.completed}%</b></span><span><i style="background:${ChartColors.red}"></i>Pending : <b>${100 - sy.completed}%</b></span></div></div>`)}</div>

        <div class="t-side">
          ${panel('Schedules', '<div id="cal-box"></div>', { action: `<a class="link" href="javascript:teacherGo('events')">+ Add New</a>` })}
          ${panel('Upcoming Events', dash.events.length ? `<div class="ev-cards">${dash.events.map(e => `<div class="ev-card ek-${e.kind}"><strong>${esc(e.title)}</strong>
            <span class="muted">📅 ${fmtDShort(e.start_date)}${e.end_date !== e.start_date ? ' - ' + fmtDShort(e.end_date) : ''}</span>
            <span class="muted">🕘 ${e.start_time ? to12h(e.start_time) + (e.end_time ? ' - ' + to12h(e.end_time) : '') : 'All day'}${e.location ? ' · ' + esc(e.location) : ''}</span></div>`).join('')}</div>` : empty('🎉', 'No upcoming events'),
            { action: `<a class="link" href="javascript:teacherGo('events')">View all</a>` })}
        </div>

        <div class="t-today">${panel("Today's Class", now.today.length ? `<div class="class-strip">${now.today.map(e => { const [txt, tone] = classStatus(e, hhmm);
          return `<div class="class-chip ${e.end <= hhmm ? 'past' : ''}"><span class="time-pill ${e.end <= hhmm ? 'red' : 'blue'}">${to12h(e.start)} - ${to12h(e.end)}</span>
            <strong>${esc(e.subject)}</strong><div class="muted">${esc(shortClass(e.class_label || ''))}${e.room ? ' · Room ' + esc(e.room) : ''}</div>${pill(txt, tone)}</div>`; }).join('')}</div>`
          : empty('📭', 'No classes today', 'Add your timetable on the Time Table page.'), { action: `<a class="link" href="javascript:teacherGo('timetable')">Time Table</a>` })}</div>

        <div class="t-att">${attendanceCard(att, dash.last7)}</div>

        <div class="t-mid">
          ${panel('Best Performers', dash.best_performers.length ? `<div class="bp-list">${dash.best_performers.map((b, i) => `<div class="bp-row"><span>${esc(b.label)}</span>
            <div class="bar"><div class="bar-fill" style="width:${b.percent}%;background:${BAR_COLORS[i % 6]}"></div></div><b>${b.percent}%</b></div>`).join('')}</div>` : empty('🏆', 'No exam results yet'))}
          ${panel('Student Progress', dash.student_progress.length ? `<div class="sp-list">${dash.student_progress.map(s => `<div class="sp-row">${Avatar.html(s.id, s.name, s.has_avatar, 40)}
            <div><strong>${esc(s.name)}</strong><div class="muted">${esc(s.class)}</div></div><span class="pct-badge pb-${s.percent >= 75 ? 'success' : s.percent >= 50 ? 'warning' : 'danger'}">${s.percent}%</span></div>`).join('')}</div>` : empty('📈', 'No exam results yet'))}
        </div>

        <div class="t-plans">${panel('Syllabus / Lesson Plan', sy.plans.length ? `<div class="plan-grid">${sy.plans.slice(0, 4).map((p, i) => `<div class="plan-card"><span class="plan-tag" style="--c:${BAR_COLORS[i % 6]}">${esc(shortClass(p.class_label) || p.subject)}</span>
          <strong>${esc(p.title)}</strong><div class="muted">${esc(p.subject)}</div><div class="bar"><div class="bar-fill" style="width:${p.progress}%;background:${BAR_COLORS[i % 6]}"></div></div>
          <div class="plan-foot"><span>${p.progress}% done</span><a class="link" href="javascript:teacherGo('syllabus')">Update</a></div></div>`).join('')}</div>` : empty('📚', 'No lesson plans yet'),
          { action: `<a class="link" href="javascript:teacherGo('syllabus')">View all</a>` })}</div>

        <div class="t-marks">${panel('Student Marks', dash.marks_table ? `<div class="marks-meta">${pill(dash.marks_table.exam.name + ' · ' + dash.marks_table.exam.subject, 'primary')}</div>
          <div class="table-wrap"><table class="data"><thead><tr><th>ID</th><th>Name</th><th>Class</th><th>Section</th><th>Marks %</th><th>Status</th></tr></thead><tbody>
          ${dash.marks_table.rows.map(r => `<tr><td>${esc(r.roll)}</td><td>${esc(r.name)}</td><td>${esc(r.class)}</td><td>${esc(r.section)}</td><td>${r.absent ? '—' : r.percent + '%'}</td>
            <td>${r.absent ? pill('Absent', 'warning') : r.passed ? pill('Pass', 'success') : pill('Fail', 'danger')}</td></tr>`).join('')}</tbody></table></div>` : empty('📝', 'No marks entered yet', 'Enter marks on the Examinations page.'),
          { action: `<a class="link" href="javascript:teacherGo('exams')">Exams</a>` })}</div>

        <div class="t-leave">${panel('Coming up', upcoming.length ? `<div class="notice-list">${upcoming.map(m => iconRow({ icon: COMING_ICON[m.kind] || '📌', tone: m.kind === 'exam' ? 'rose' : m.kind === 'assignment' ? 'amber' : 'blue',
          title: esc(m.title), sub: `${fmtDShort(m.date)} · ${m.kind === 'assignment' ? 'Home work due' : m.kind[0].toUpperCase() + m.kind.slice(1)}`, right: daysFrom(m.date) === 0 ? pill('Today', 'warning') : `<small class="muted">in ${daysFrom(m.date)} day${daysFrom(m.date) === 1 ? '' : 's'}</small>` })).join('')}</div>`
          : empty('📅', 'Nothing coming up', 'Exams, home work and events you set show here.'))}</div>
      </div>`;

    Calendar.mount(document.getElementById('cal-box'), calMarks);
    Avatar.hydrate(body);
  } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}
