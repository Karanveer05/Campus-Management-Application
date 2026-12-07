/* ====== TEACHER PANEL: the dashboard by role, and the mentor's dashboard ======
   Everyone teaches, so the Teacher tab is always there. A mentor (has a mentee group) also gets the Mentor tab, and a HOD the Department tab.
   With only one tab there is no tab bar: a plain teacher just sees the teacher dashboard. */

function dashboardTabs() {
  const u = Portal.user, tabs = [];
  if (u.is_hod) tabs.push(['dept', `🏛️ Department (${esc(u.hod_of)})`, hodDepartment]);
  if (u.is_mentor) tabs.push(['mentor', '🧭 Mentor', mentorDashboard]);
  tabs.push(['teacher', '👩‍🏫 Teacher', teacherDashboard]);
  return tabs;
}

function roleDashboard(body) {
  const tabs = dashboardTabs();
  if (tabs.length === 1) return teacherDashboard(body);
  const cur = tabs.find(t => t[0] === TeacherUI.dashTab) || tabs[0];
  body.innerHTML = `<div class="seg hod-tabs" role="tablist">${tabs.map(([k, label]) => `<button role="tab" data-t="${k}" class="${k === cur[0] ? 'on' : ''}" aria-selected="${k === cur[0]}">${label}</button>`).join('')}</div><div id="role-tab-body"></div>`;
  body.querySelectorAll('[data-t]').forEach(b => b.onclick = () => { TeacherUI.dashTab = b.dataset.t; roleDashboard(body); });
  cur[2](document.getElementById('role-tab-body'));
}

/** The title over the dashboard: the highest role the person holds. */
const dashboardTitle = () => Portal.user.is_hod ? 'HOD Dashboard' : Portal.user.is_mentor ? 'Mentor Dashboard' : 'Teacher Dashboard';

async function mentorDashboard(body) {
  loading(body);
  let o; try { o = await Api.get('/api/mentor/overview'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const t = o.totals, cls = o.classes;
  const range = l => `${fmtDShort(l.from_date)}${l.to_date !== l.from_date ? ' – ' + fmtDShort(l.to_date) : ''}`;
  const who = s => `${Avatar.html(s.id, s.name, s.has_avatar, 36)}<div><strong>${esc(s.name)}</strong><div class="muted">${esc(s.class)} · ${esc(s.roll)}</div></div>`;
  body.innerHTML = `
    <div class="portal-cards kpis">
      ${kpiCard({ icon: '🧑‍🎓', tone: 'blue', title: 'My mentees', value: t.mentees, sub: `${o.groups.length} group${o.groups.length === 1 ? '' : 's'}${t.mentees > o.max_mentees ? ` · over the ${o.max_mentees} limit` : ''}`, onclick: "teacherGo('mentees')" })}
      ${kpiCard({ icon: '📊', tone: 'cyan', title: 'Their attendance', value: t.attendance_avg == null ? '—' : t.attendance_avg + '%', sub: t.attendance_avg == null ? 'none recorded yet' : t.below ? `${t.below} below ${o.min_percent}%` : 'nobody is short', danger: t.attendance_avg != null && t.attendance_avg < o.min_percent })}
      ${kpiCard({ icon: '🏆', tone: 'amber', title: 'Their pass rate', value: t.pass_pct == null ? '—' : t.pass_pct + '%', sub: t.failed_recent ? `${t.failed_recent} failed an exam lately` : `${t.results} exam result${t.results === 1 ? '' : 's'}` })}
      ${kpiCard({ icon: '⏳', tone: 'rose', title: 'Leaves to answer', value: t.pending, sub: t.with_hod ? `${t.with_hod} verified, with the HOD` : 'none with the HOD', danger: t.pending > 0, onclick: "teacherGo('leaves')" })}
      ${kpiCard({ icon: '🌴', tone: 'green', title: 'On leave today', value: t.away, sub: `${o.away.length} away in the next 7 days` })}</div>
    <div class="hod-charts">
      ${panel('Leave requests to answer', o.pending.length ? `<p class="muted small">You approve leaves of up to ${o.mentor_max_days} day${o.mentor_max_days === 1 ? '' : 's'} yourself; longer ones you verify and the HOD approves.</p>
        <div class="notice-list">${o.pending.map(l => `<div class="leave-card"><div class="leave-top">${who(l)}</div>
          <div class="muted">${pill(l.kind, 'danger')} ${range(l)} · ${l.days} day${l.days === 1 ? '' : 's'}${l.days > o.mentor_max_days ? ' · goes to the HOD' : ''}${l.reason ? ' · ' + esc(l.reason) : ''}</div>
          <div class="small">${l.needs_proof ? '<span class="chip chip-danger" title="A medical or long leave needs a document before it can be approved">Document needed</span> <span class="muted">Ask the student to add one, or decline.</span>' : l.documents ? `<a href="javascript:teacherGo('leaves')">📎 ${l.documents} document${l.documents === 1 ? '' : 's'}: open in Leaves</a>` : ''}</div>
          <div class="leave-act"><button class="icon-btn ok" data-ok="${l.leave_id}" ${l.needs_proof ? 'disabled title="Document needed"' : ''} aria-label="${l.days > o.mentor_max_days ? 'Verify' : 'Approve'} leave for ${esc(l.name)}">✓</button><button class="icon-btn no" data-no="${l.leave_id}" aria-label="Decline leave for ${esc(l.name)}">✕</button></div></div>`).join('')}</div>`
        : empty('✅', 'No leave requests waiting'), { action: `<a class="link" href="javascript:teacherGo('leaves')">View all</a>` })}
      ${panel('My mentees by class', cls.length ? groupBarChart(cls.map(c => c.label), [{ name: 'Average attendance', color: ChartColors.blue, values: cls.map(c => c.attendance_avg) },
        { name: 'Pass rate', color: ChartColors.cyan, values: cls.map(c => c.pass_pct) }], { max: 100, unit: '%' })
        + `<details class="hod-table"><summary>Show as a table</summary><table class="data"><thead><tr><th>Class</th><th>Mentees</th><th>Attendance</th><th>Pass rate</th></tr></thead><tbody>
          ${cls.map(c => `<tr><td>${esc(c.label)}</td><td>${c.students}</td><td>${c.attendance_avg ?? '—'}${c.attendance_avg == null ? '' : '%'}</td><td>${c.pass_pct ?? '—'}${c.pass_pct == null ? '' : '%'}</td></tr>`).join('')}</tbody></table></details>`
        : empty('🧭', 'No mentees yet', 'Make a mentee group on the Mentees page.'))}
    </div>
    <div class="hod-charts">
      ${panel(`Short of attendance (below ${o.min_percent}%)`, o.short.length ? `<div class="bp-list">${o.short.map(s => `<div class="bp-row"><span>${esc(s.name)} <small class="muted">${esc(s.class)}</small></span>
        <div class="bar"><div class="bar-fill" style="width:${s.percent}%;background:${ChartColors.red}"></div></div><b>${s.percent}%</b></div>`).join('')}</div>` : empty('👏', 'Every mentee is above the minimum'))}
      ${panel('Failed an exam (last 45 days)', o.failed.length ? `<div class="sp-list">${o.failed.map(f => `<div class="sp-row">${Avatar.html(f.id, f.name, f.has_avatar, 36)}
        <div><strong>${esc(f.name)}</strong><div class="muted">${esc(f.exam)} · ${fmtDShort(f.date)}</div></div><span class="pct-badge pb-danger">${f.marks}/${f.max}</span></div>`).join('')}</div>` : empty('🏆', 'No recent failures'))}
      ${panel('Away on leave (next 7 days)', o.away.length || o.with_hod.length ? `<div class="sp-list">${o.away.map(l => `<div class="sp-row">${Avatar.html(l.id, l.name, l.has_avatar, 36)}
        <div><strong>${esc(l.name)}</strong><div class="muted">${esc(l.kind)} · ${range(l)}</div></div>${pill('Approved', 'success')}</div>`).join('')}
        ${o.with_hod.map(l => `<div class="sp-row">${Avatar.html(l.id, l.name, l.has_avatar, 36)}<div><strong>${esc(l.name)}</strong><div class="muted">${esc(l.kind)} · ${range(l)}</div></div>${pill('With HOD', 'warning')}</div>`).join('')}</div>`
        : empty('🏫', 'Nobody is away'))}
    </div>
    ${panel('My mentee groups', o.groups.length ? `<div class="hod-classes">${o.groups.map(g => `<button class="card hod-class" onclick="teacherGo('mentees')"><b>${esc(g.label)}</b><span>${g.students} student${g.students === 1 ? '' : 's'}</span></button>`).join('')}</div>`
      : empty('🧭', 'No groups yet'), { action: `<a class="link" href="javascript:teacherGo('mentees')">Manage</a>` })}`;
  Avatar.hydrate(body);
  body.querySelectorAll('[data-ok],[data-no]').forEach(b => b.onclick = () => act(b, async () => {
    const r = await Api.post(`/api/leaves/${b.dataset.ok || b.dataset.no}/decide`, { approve: !!b.dataset.ok });
    showToast(r.status === 'verified' ? 'Verified: sent to the HOD for approval' : b.dataset.ok ? 'Leave approved' : 'Leave declined', 'success'); Notifs.badges(); mentorDashboard(body);
  }));
}
