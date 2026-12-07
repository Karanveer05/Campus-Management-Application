/* ====== STUDENT PANEL: Attendance report (per-subject table with day dots) + skip / recover calculator ====== */

const DOT = { present: 'ok', absent: 'bad', late: 'late', halfday: 'half' };

Object.assign(ServerPages, {
  async attendance() {
    const el = document.getElementById('page-attendance');
    el.innerHTML = pageHead('Attendance', ['Dashboard', 'Academic', 'Attendance']) + '<div class="page-body" id="st-at"></div>';
    const box = document.getElementById('st-at'); loading(box);
    const target = +(DB.get('att_target', 75)) || 75;
    try {
      const d = await Api.get('/api/attendance/me?target=' + target);
      const tone = p => p >= d.target ? 'success' : p >= d.target - 10 ? 'warning' : 'danger';
      // columns = the last 14 school days that have any record
      const dates = [...new Set(d.history.map(h => h.date))].sort().slice(-14);
      const per = {};
      d.history.forEach(h => { (per[h.subject] ??= { P: 0, L: 0, A: 0, H: 0, by: {} }); const s = per[h.subject]; s[{ present: 'P', late: 'L', absent: 'A', halfday: 'H' }[h.status] || 'P']++; s.by[h.date] = h.status; });
      const rows = d.subjects.map(s => ({ ...s, ...(per[s.subject] || { P: 0, L: 0, A: 0, H: 0, by: {} }) }));
      box.innerHTML = `
        <div class="toolbar"><label>Target <input id="at-target" type="number" min="1" max="100" value="${d.target}" class="num">%</label>
          <span class="legend"><i class="dot dot-ok"></i>Present <i class="dot dot-bad"></i>Absent <i class="dot dot-late"></i>Late <i class="dot dot-half"></i>Half day</span></div>
        <div class="portal-cards kpis">
          ${kpiCard({ icon: '📊', tone: tone(d.overall.percent) === 'danger' ? 'rose' : 'green', title: 'Overall attendance', value: d.overall.total ? d.overall.percent + '%' : '—', danger: tone(d.overall.percent) === 'danger' && d.overall.total > 0, sub: `${d.overall.attended} of ${d.overall.total} classes` })}
          ${kpiCard({ icon: '📚', tone: 'blue', title: 'Subjects', value: d.subjects.length, sub: `${d.subjects.filter(s => s.below_target).length} below ${d.target}%` })}
          ${kpiCard({ icon: '🗓', tone: 'amber', title: 'Days recorded', value: new Set(d.history.map(h => h.date)).size, sub: 'in the report below' })}</div>
        <div id="at-table" class="mt"></div>
        <h3 class="section-title">What this means for you</h3>
        <div class="advice-grid">${d.subjects.length ? d.subjects.map(s => `<div class="card att-card"><div class="att-head"><strong>${esc(s.subject)}</strong><span class="muted">${esc(s.teacher)}</span><span class="pct text-${tone(s.percent)}">${s.percent}%</span></div>
          <div class="bar"><div class="bar-fill ${tone(s.percent)}" style="width:${Math.min(100, s.percent)}%"></div><div class="bar-mark" style="left:${d.target}%"></div></div>
          <div class="muted">${s.attended} / ${s.total} classes · ${s.below_target ? (s.must_attend == null ? 'Target not reachable' : `Attend the next <strong>${s.must_attend}</strong> class${s.must_attend === 1 ? '' : 'es'} in a row to reach ${d.target}%`)
            : `You can miss <strong>${s.can_skip}</strong> more class${s.can_skip === 1 ? '' : 'es'} and stay above ${d.target}%`}</div></div>`).join('') : empty('📊', 'No attendance recorded yet')}</div>`;
      dataTable(document.getElementById('at-table'), { title: 'Attendance Report List', rows, searchText: r => r.subject,
        columns: [{ label: 'Subject', cell: r => `<strong>${esc(r.subject)}</strong><div class="muted">${esc(r.teacher)}</div>` },
          { label: '%', cell: r => `<span class="pct-badge pb-${tone(r.percent)}">${Math.round(r.percent)}</span>` },
          { label: 'P', cell: r => r.P }, { label: 'L', cell: r => r.L }, { label: 'A', cell: r => r.A }, { label: 'H', cell: r => r.H },
          { label: dates.length ? `Last ${dates.length} days` : 'Days', cell: r => `<span class="dots">${dates.map(dt => `<i class="dot dot-${DOT[r.by[dt]] || 'none'}" title="${dt}${r.by[dt] ? ' · ' + r.by[dt] : ''}"></i>`).join('')}</span>` }],
        empty: { icon: '📊', title: 'No attendance recorded yet', hint: 'Your teachers will add it here.' } });
      document.getElementById('at-target').onchange = e => { DB.set('att_target', Math.min(100, Math.max(1, +e.target.value || 75))); ServerPages.attendance(); };
    } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  },
});
