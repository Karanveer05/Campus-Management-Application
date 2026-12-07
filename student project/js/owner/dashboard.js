/* ====== OWNER PANEL: dashboard (the college at a glance) ====== */

const O_ACTIONS = { 'staff.import': 'Uploaded a staff list', 'hod.appoint': 'Appointed a HOD', 'hod.remove': 'Removed a HOD', 'hod.replace': 'Replaced a HOD', 'staff.suspend': 'Suspended a staff member', 'staff.reactivate': 'Reactivated a staff member',
  'staff.update': 'Changed staff details', 'staff.reset_password': 'Reset a password', 'staff.delete': 'Removed an account', 'staff.export': 'Downloaded the staff Excel', 'department.add': 'Added a department', 'department.rename': 'Renamed a department',
  'department.activate': 'Activated a department', 'department.deactivate': 'Deactivated a department', 'department.delete': 'Removed a department', 'notice.send': 'Sent a notice', 'notice.retract': 'Withdrew a notice', 'college.register': 'Registered the college',
  'college.update': 'Updated the college details', 'account.email_change': 'Changed an email', 'mentor.assign': 'HOD assigned mentees', 'mentor.list': 'HOD uploaded a mentor list', 'students.import': 'Uploaded a student list', 'logins.view': 'Looked at the temporary passwords of an upload', 'mentor.remove': 'HOD removed a mentee',
  'student.correct': 'HOD corrected student details', 'leave.decide': 'HOD answered a leave', 'hod.notice': 'HOD sent a notice to teachers', 'hod.notice_retract': 'HOD withdrew a notice',
  'document.add': 'HOD added a department document', 'document.delete': 'HOD removed a department document',
  'student.dept_change': 'Student moved department', 'dept_change.start': 'Department change asked', 'dept_change.release': 'HOD released a student', 'dept_change.accept': 'HOD accepted a student',
  'dept_change.refuse': 'HOD said no to a department change', 'dept_change.cancel': 'Department change withdrawn', 'dept_change.owner_approve': 'Owner approved a department change', 'dept_change.owner_reject': 'Owner refused a department change' };
const oAction = a => O_ACTIONS[a] || a;

async function ownerDashboard(body) {
  let o; try { o = await Api.get('/api/owner/overview'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const c = o.college || {}, t = o.totals;
  body.innerHTML = `<div class="card o-hero"><div><small>Welcome, ${esc(o.owner.name)}</small><h2>${esc(c.name || 'Your college')}</h2>
      <p>${esc([c.affiliation, [c.city, c.state].filter(Boolean).join(', '), c.official_email].filter(Boolean).join(' · '))}</p></div>
      <div class="o-quick"><button class="btn btn-secondary btn-sm" data-go="import">⬆ Upload staff list</button><button class="btn btn-secondary btn-sm" data-go="notices">📣 Send a notice</button><button class="btn btn-secondary btn-sm" id="od-xlsx">⬇ Staff Excel</button></div></div>
    <div class="portal-cards kpis">${kpiCard({ icon: '🏛️', tone: 'blue', title: 'Departments', value: t.departments })}${kpiCard({ icon: '🎖️', tone: 'amber', title: 'HODs appointed', value: `${t.hods} / ${t.departments}` })}
      ${kpiCard({ icon: '👩‍🏫', tone: 'green', title: 'Teachers', value: t.teachers, sub: `${t.mentors} are mentors` })}${kpiCard({ icon: '🔑', tone: 'rose', title: 'Not signed in yet', value: t.pending, sub: 'still on a temporary password' })}
      ${kpiCard({ icon: '🎓', tone: 'cyan', title: 'Students', value: t.students })}</div>
    ${o.alerts.length ? `<div class="card ss-card"><h3>⚠️ Needs your attention</h3>${o.alerts.map(a => `<div class="o-alert"><span>${esc(a.text)}</span>${a.kind === 'dept_change' ? '<button class="btn btn-primary btn-sm" data-go="deptchanges">Decide</button>' : a.kind === 'no_hod' ? '<button class="btn btn-primary btn-sm" data-go="departments">Appoint HODs</button>' : a.kind === 'stray' ? '<button class="btn btn-secondary btn-sm" data-go="staff">See staff</button>' : ['low_attendance', 'leave_overdue', 'mentor_load'].includes(a.kind) ? '<button class="btn btn-secondary btn-sm" data-go="reports">See the report</button>' : a.kind === 'hod_quiet' ? '<button class="btn btn-secondary btn-sm" data-go="departments">See HODs</button>' : '<button class="btn btn-secondary btn-sm" data-pending="1">See them</button>'}</div>`).join('')}</div>` : ''}
    <h3 class="section-title">Departments</h3>
    <div class="o-depts">${o.departments.map(d => `<div class="card o-dept ${d.active ? '' : 'off'}" data-dept-open="${esc(d.code)}" tabindex="0" role="button"><div class="o-dhead"><b>${esc(d.code)}</b>${d.active ? '' : '<span class="chip chip-neutral">Inactive</span>'}</div><small class="muted">${esc(d.name)}</small>
        <div class="o-hod">${d.hod ? `🎖️ <b>${esc(d.hod.name)}</b> <small class="muted">${esc(d.hod.staff_id)}</small>` : '<span class="o-nohod">No HOD yet</span>'}</div>
        <div class="o-nums"><span><b>${d.teachers}</b> teachers</span><span><b>${d.mentors}</b> mentors</span><span><b>${d.students}</b> students</span></div>${d.pending ? `<small class="muted">${d.pending} not signed in yet</small>` : ''}</div>`).join('')}</div>
    <div class="ss-grid"><div class="card ss-card"><h3>Recent activity</h3>${o.recent.length ? o.recent.map(a => `<div class="o-act"><div><b>${esc(oAction(a.action))}</b><br><small class="muted">${esc(a.target)}${a.department ? ' · ' + esc(a.department) : ''}</small></div><small class="muted">${esc(oWhen(a.at))}</small></div>`).join('') : '<p class="muted">Nothing yet.</p>'}
        <button class="ex-link" data-go="audit">See the full audit log →</button></div>
      <div class="card ss-card"><h3>Latest notices</h3>${o.notices.length ? o.notices.map(n => `<div class="o-act"><div><b>${esc(n.title)}</b><br><small class="muted">${n.read} of ${n.sent} read${n.requires_ack ? ` · ${n.acked} acknowledged` : ''}</small></div><small class="muted">${esc(oWhen(n.created_at))}</small></div>`).join('') : '<p class="muted">No notices sent yet.</p>'}
        <button class="ex-link" data-go="notices">Send or see notices →</button></div></div>`;
  body.querySelectorAll('[data-go]').forEach(b => b.onclick = () => ownerGo(b.dataset.go));
  body.querySelectorAll('[data-dept]').forEach(b => b.onclick = () => { OwnerUI.hodFor = b.dataset.dept; ownerGo('departments'); });
  body.querySelectorAll('[data-pending]').forEach(b => b.onclick = () => { OwnerUI.staffFilter = { status: 'pending' }; ownerGo('staff'); });
  body.querySelectorAll('[data-dept-open]').forEach(c_ => { const go = () => { OwnerUI.staffFilter = { department: c_.dataset.deptOpen }; ownerGo('staff'); }; c_.onclick = go; c_.onkeydown = e => e.key === 'Enter' && go(); });
  document.getElementById('od-xlsx').onclick = () => tfDownload('/api/owner/staff/export.xlsx', 'Staff details.xlsx');
}
