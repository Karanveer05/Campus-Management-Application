/* ====== STUDENT PANEL: Progress, from the student's real exam results and attendance (replaces the offline demo page when signed in) ====== */

Object.assign(ServerPages, {
  async progress() {
    const el = document.getElementById('page-progress');
    el.innerHTML = pageHead('Progress', ['Dashboard', 'Personal', 'Progress']) + '<div class="page-body" id="pg-body"></div>';
    const host = document.getElementById('pg-body'); loading(host);
    let exams, att, pol;
    try { [exams, att, pol] = await Promise.all([Api.get('/api/exams/mine'), Api.get('/api/attendance/me'), Api.get('/api/policy').catch(() => ({}))]); }
    catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    const min = pol.attendance_min_percent || 75;
    const graded = exams.filter(e => e.result && !e.result.absent && e.result.percent != null);
    const avg = list => list.length ? Math.round(list.reduce((a, b) => a + b, 0) / list.length * 10) / 10 : null;
    const scoreAvg = avg(graded.map(e => e.result.percent)), passed = graded.filter(e => e.result.passed).length;
    const key = s => s.trim().toLowerCase();
    const subjects = new Map();
    graded.forEach(e => { const k = key(e.subject); subjects.set(k, { name: e.subject, scores: [...(subjects.get(k)?.scores || []), e.result.percent], att: null }); });
    att.subjects.forEach(s => { const k = key(s.subject); subjects.set(k, { name: subjects.get(k)?.name || s.subject, scores: subjects.get(k)?.scores || [], att: s.percent }); });
    const rows = [...subjects.values()].sort((a, b) => a.name.localeCompare(b.name));
    const tone = p => p == null ? 'neutral' : p >= 75 ? 'success' : p >= 50 ? 'warning' : 'danger';
    if (!graded.length && !att.subjects.length) {
      host.innerHTML = empty('📈', 'Nothing to show yet', 'Your progress appears here once teachers enter exam marks or attendance.');
      return;
    }
    host.innerHTML = `<div class="portal-cards kpis">
        ${kpiCard({ icon: '📝', tone: 'blue', title: 'Average exam score', value: scoreAvg == null ? '—' : scoreAvg + '%', sub: `${graded.length} exam${graded.length === 1 ? '' : 's'} marked` })}
        ${kpiCard({ icon: '🏆', tone: 'amber', title: 'Exams passed', value: graded.length ? `${passed} / ${graded.length}` : '—', sub: graded.length - passed ? `${graded.length - passed} to work on` : graded.length ? 'all passed' : 'no marks yet', danger: graded.length - passed > 0 })}
        ${kpiCard({ icon: '📊', tone: 'green', title: 'Attendance', value: att.overall.percent == null ? '—' : Math.round(att.overall.percent) + '%', sub: `college minimum ${min}%`, danger: att.overall.percent != null && att.overall.percent < min, onclick: "showPage('attendance')" })}
        ${kpiCard({ icon: '⏳', tone: 'rose', title: 'Upcoming exams', value: exams.filter(e => e.upcoming).length, onclick: "showPage('exams')" })}</div>
      <div class="hod-charts">
        ${panel('By subject', groupBarChart(rows.map(r => r.name.length > 22 ? r.name.slice(0, 21) + '…' : r.name), [
          { name: 'Exam average', color: ChartColors.blue, values: rows.map(r => avg(r.scores)) }, { name: 'Attendance', color: ChartColors.cyan, values: rows.map(r => r.att) }], { max: 100, unit: '%' })
          + `<details class="hod-table"><summary>Show as a table</summary><table class="data"><thead><tr><th>Subject</th><th>Exam average</th><th>Attendance</th></tr></thead><tbody>
            ${rows.map(r => `<tr><td>${esc(r.name)}</td><td>${avg(r.scores) ?? '—'}${avg(r.scores) == null ? '' : '%'}</td><td>${r.att ?? '—'}${r.att == null ? '' : '%'}</td></tr>`).join('')}</tbody></table></details>`)}
        ${panel('Where to focus', (() => {
          const weak = rows.filter(r => (avg(r.scores) != null && avg(r.scores) < 50) || (r.att != null && r.att < min));
          return weak.length ? `<div class="notice-list">${weak.map(r => iconRow({ icon: '🎯', tone: 'rose', title: esc(r.name),
            sub: [avg(r.scores) != null && avg(r.scores) < 50 ? `exam average ${avg(r.scores)}%` : '', r.att != null && r.att < min ? `attendance ${r.att}% (below ${min}%)` : ''].filter(Boolean).join(' · ') })).join('')}</div>`
            : empty('🌟', 'Nothing below the mark', `Every subject is at least 50% in exams and ${min}% in attendance.`);
        })())}
      </div>
      <div id="pg-results"></div>`;
    dataTable(document.getElementById('pg-results'), { title: 'My exam results', rows: exams.filter(e => e.result).sort((a, b) => b.exam_date.localeCompare(a.exam_date)),
      searchText: e => `${e.name} ${e.subject}`,
      columns: [{ label: 'Exam', cell: e => `<strong>${esc(e.name)}</strong><div class="muted">${esc(e.teacher)}</div>` }, { label: 'Subject', cell: e => esc(e.subject) },
        { label: 'Date', cell: e => fmtDShort(e.exam_date) }, { label: 'Marks', cell: e => e.result.absent ? '—' : `${e.result.marks} / ${e.max_marks}` },
        { label: 'Score', cell: e => e.result.absent ? pill('Absent', 'warning') : `<span class="pct-badge pb-${tone(e.result.percent)}">${e.result.percent}%</span>` },
        { label: 'Result', cell: e => e.result.absent ? '' : e.result.passed ? pill('Pass', 'success') : pill('Fail', 'danger') }],
      empty: { icon: '📝', title: 'No marks yet', hint: 'Marks show here when your teachers enter them.' } });
  },
});
