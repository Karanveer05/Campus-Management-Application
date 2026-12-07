/* ====== OWNER PANEL: reports, backups, email setup and policies ====== */

const oBytes = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';
const oNum = v => v == null ? '<span class="muted">—</span>' : v;
const oPct = (v, bad = null) => v == null ? '<span class="muted">—</span>' : `<span class="${bad != null ? (v < bad ? 'o-bad' : 'o-good') : ''}">${v}%</span>`;

/* ---------------------------------------------------------------- reports */
async function ownerReports(body) {
  let r; try { r = await Api.get('/api/owner/reports'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const c = r.college, min = r.min_percent;
  body.innerHTML = `<div class="tf-actions top"><button class="btn btn-primary" id="rp-xlsx">⬇ Download as Excel</button><span class="muted small">Attendance is measured against your minimum of <b>${min}%</b> (change it under Policies).</span></div>
    <div class="portal-cards kpis">${kpiCard({ icon: '🎓', tone: 'blue', title: 'Students', value: c.students, sub: c.unlisted_students ? `${c.unlisted_students} are in a department not on your list` : '' })}
      ${kpiCard({ icon: '📊', tone: c.attendance_avg != null && c.attendance_avg < min ? 'rose' : 'green', title: 'Average attendance', value: c.attendance_avg == null ? '—' : c.attendance_avg + '%', sub: `${c.below} students below ${min}%` })}
      ${kpiCard({ icon: '📝', tone: 'amber', title: 'Pass rate', value: c.pass_pct == null ? '—' : c.pass_pct + '%', sub: `${c.results} results counted` })}${kpiCard({ icon: '🌴', tone: 'cyan', title: 'Leaves waiting', value: c.leaves_pending })}</div>
    ${r.alerts.length ? `<div class="card ss-card"><h3>⚠️ Needs attention</h3>${r.alerts.map(a => `<div class="o-alert"><span>${esc(a.text)}</span></div>`).join('')}</div>` : '<div class="gp-note">✅ Nothing needs your attention right now.</div>'}
    <div class="card ss-card"><h3>By department</h3><p class="muted small">Click a department to see its classes and the students who fall short.</p>
    <div class="table-wrap"><table class="ss-table o-rep"><thead><tr><th>Department</th><th>Students</th><th>Attendance</th><th>Below ${min}%</th><th>Pass rate</th><th>Leaves (90 days)</th><th>Assignments handed in</th><th>Mentors</th><th>HOD</th></tr></thead><tbody>
      ${r.departments.map(d => `<tr class="o-click ${d.active ? '' : 'o-off'}" data-dept="${esc(d.code)}"><td><b>${esc(d.code)}</b><br><small class="muted">${esc(d.name)}</small></td><td>${d.students}</td><td>${oPct(d.attendance.avg, min)}</td><td>${d.attendance.below ? `<b class="o-bad">${d.attendance.below}</b>` : d.attendance.with_data ? '0' : '—'}</td>
        <td>${oPct(d.results.pass_pct)}</td><td>${d.leaves.pending} pending · ${d.leaves.approved} approved · ${d.leaves.declined} declined${d.leaves.overdue ? ` <span class="chip chip-danger">${d.leaves.overdue} late</span>` : ''}</td>
        <td>${d.assignments.expected ? `${d.assignments.submitted} of ${d.assignments.expected} (${d.assignments.rate}%)` : '—'}</td><td>${d.mentors.mentors} <small class="muted">(${d.mentors.mentees} mentees${d.mentors.without ? ', ' + d.mentors.without + ' students without' : ''})</small></td>
        <td>${d.staff.hod ? esc(d.staff.hod) : '<span class="o-nohod">No HOD</span>'}</td></tr>`).join('')}</tbody></table></div></div><div id="rp-detail"></div>`;
  document.getElementById('rp-xlsx').onclick = () => tfDownload('/api/owner/reports/export.xlsx', 'College report.xlsx');
  body.querySelectorAll('[data-dept]').forEach(tr => tr.onclick = async () => {
    const box = document.getElementById('rp-detail'); box.innerHTML = '<div class="skeleton"></div>';
    try { const d = await Api.get('/api/owner/reports/department/' + tr.dataset.dept);
      box.innerHTML = `<div class="card ss-card"><h3>${esc(d.department)}: by class</h3>${d.classes.length ? `<div class="table-wrap"><table class="ss-table"><thead><tr><th>Year</th><th>Section</th><th>Students</th><th>Attendance</th><th>Below ${d.min_percent}%</th><th>Pass rate</th></tr></thead><tbody>
        ${d.classes.map(x => `<tr><td>${x.year}</td><td>${esc(x.section)}</td><td>${x.students}</td><td>${oPct(x.attendance_avg, d.min_percent)}</td><td>${x.below}</td><td>${oPct(x.pass_pct)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">No students in this department yet.</p>'}
        ${d.lowest.length ? `<h4>Lowest attendance${d.below_total > d.lowest.length ? ` (showing ${d.lowest.length} of ${d.below_total})` : ''}</h4><div class="table-wrap"><table class="ss-table"><thead><tr><th>Student</th><th>Roll no</th><th>Class</th><th>Attendance</th></tr></thead><tbody>
        ${d.lowest.map(s => `<tr><td>${esc(s.name)}</td><td>${esc(s.roll)}</td><td>Year ${s.year} · ${esc(s.section)}</td><td><span class="o-bad">${s.percent}%</span> <small class="muted">of ${s.classes} classes</small></td></tr>`).join('')}</tbody></table></div>` : ''}</div>`;
      box.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  });
}

/* ---------------------------------------------------------------- backups */
async function ownerBackups(body) {
  let s; try { s = await Api.get('/api/owner/backups'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  body.innerHTML = `${s.supported ? '' : '<p class="gp-note warn">Backups here work for the built-in database only. Back up your database server with its own tools.</p>'}
    <div class="card ss-card"><h3>Backups</h3><p class="muted">A backup is a safe copy of everything: staff, students, attendance, marks and settings. Keep some somewhere other than this computer, such as a pen drive or cloud storage.</p>
      <div class="o-bk"><div><small>Nightly backup</small><b>${s.auto ? `On, at ${String(s.hour).padStart(2, '0')}:00` : 'Off'}</b><small class="muted">keeps the last ${s.keep}</small></div><div><small>Latest backup</small><b>${s.last_any ? esc(oWhen(s.last_any)) : 'None yet'}</b></div><div><small>Free disk space</small><b>${oBytes(s.free_bytes)}</b></div></div>
      ${!s.items.length ? '<p class="gp-note warn">⚠️ There is no backup yet. Press “Back up now”.</p>' : ''}
      <div class="tf-actions" style="justify-content:flex-start"><button class="btn btn-primary" id="bk-now" ${s.supported ? '' : 'disabled'}>Back up now</button><button class="btn btn-secondary" id="bk-full" ${s.supported ? '' : 'disabled'}>Back up with uploaded files</button><button class="btn btn-secondary" data-go="policies">Change the schedule</button></div>
      <div class="portal-error" id="bk-err" role="alert"></div></div>
    <div class="card ss-card"><h3>Saved backups</h3>${s.items.length ? `<div class="table-wrap"><table class="ss-table"><thead><tr><th>Made</th><th>Kind</th><th>Contents</th><th>Size</th><th></th></tr></thead><tbody>${s.items.map(b => `<tr><td>${esc(oWhen(b.created))}</td><td>${b.kind === 'auto' ? 'Nightly' : 'By hand'}</td><td>${b.full ? 'Database + uploaded files' : 'Database'}</td><td>${oBytes(b.size)}</td>
      <td class="o-acts"><button class="btn btn-secondary btn-sm" data-dl="${esc(b.name)}">⬇ Download</button><button class="btn btn-secondary btn-sm danger" data-del="${esc(b.name)}">Delete</button></td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Nothing saved yet.</p>'}
      <p class="muted small">Saved in <code>${esc(s.folder)}</code>. Nightly backups older than the last ${s.keep} are removed automatically. Backups you make by hand are never removed.</p></div>
    <div class="card ss-card"><h3>How to restore</h3><ol class="ss-booklist"><li>Close the app (the black server window).</li><li>Double-click <b>restore_backup.bat</b> and type the backup's file name (or drag the file into the window).</li><li>Type <b>yes</b>. Your current database is kept beside it, renamed “before-restore”, so nothing is lost.</li><li>Start the app again.</li></ol></div>`;
  body.querySelectorAll('[data-go]').forEach(b => b.onclick = () => ownerGo(b.dataset.go));
  const make = (full, btn) => act(btn, async () => { const b = await Api.post('/api/owner/backups', { include_files: full }); showToast(`Backup saved (${oBytes(b.size)})`, 'success', 3500); ownerBackups(body); }, document.getElementById('bk-err'));
  document.getElementById('bk-now').onclick = ev => make(false, ev.target);
  document.getElementById('bk-full').onclick = ev => make(true, ev.target);
  body.querySelectorAll('[data-dl]').forEach(b => b.onclick = () => tfDownload('/api/owner/backups/' + encodeURIComponent(b.dataset.dl), b.dataset.dl));
  body.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { if (await uiConfirm('Delete this backup? This cannot be undone.')) Api.del('/api/owner/backups/' + encodeURIComponent(b.dataset.del)).then(() => { showToast('Backup deleted', 'info', 2000); ownerBackups(body); }).catch(oErr); });
}

/* ---------------------------------------------------------------- the mail server */
async function ownerEmail(body) {
  let m; try { m = await Api.get('/api/owner/email'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const on = m.provider === 'smtp';
  body.innerHTML = `<div class="card ss-card o-mailstate ${on ? 'on' : ''}"><h3>${on ? '✅ Email is connected' : '⚠️ Email is not connected yet'}</h3>
      <p>${on ? `Codes and messages are sent through <b>${esc(m.host)}:${m.port}</b>${m.source === 'environment' ? ' (set in the server’s environment, not here)' : ''}.` : 'The app cannot send real email yet. Password-reset and sign-in codes are only written to a log file on this computer (<code>server/email_outbox.log</code>), so people who ask for a code by email never receive it.'}</p></div>
    <div class="card ss-card"><h3>Mail server (SMTP)</h3><p class="muted small">Ask whoever runs the college email, or use a provider. Gmail: smtp.gmail.com, port 587, STARTTLS, your address as the user and an <i>app password</i> (not your normal password). Microsoft 365: smtp.office365.com, port 587.</p>
      <div class="portal-grid"><div class="portal-field"><label for="em-host">Server *</label><input id="em-host" value="${esc(m.host)}" placeholder="smtp.gmail.com" /></div><div class="portal-field"><label for="em-port">Port *</label><input id="em-port" type="number" value="${m.port}" /></div></div>
      <div class="portal-grid"><div class="portal-field"><label for="em-sec">Security</label><select id="em-sec">${[['starttls', 'STARTTLS (usually port 587)'], ['ssl', 'SSL/TLS (usually port 465)'], ['none', 'None (port 25, a trusted internal server)']].map(([v, l]) => `<option value="${v}" ${m.security === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
        <div class="portal-field"><label for="em-from">Send from *</label><input id="em-from" type="email" value="${esc(m.sender)}" placeholder="noreply@college.edu" /></div></div>
      <div class="portal-grid"><div class="portal-field"><label for="em-user">User name</label><input id="em-user" value="${esc(m.user)}" autocomplete="off" /></div><div class="portal-field"><label for="em-pass">Password</label><input id="em-pass" type="password" autocomplete="new-password" placeholder="${m.has_password ? '•••••••• (leave empty to keep it)' : ''}" /></div></div>
      <div class="portal-error" id="em-err" role="alert"></div><div class="tf-actions" style="justify-content:flex-start"><button class="btn btn-primary" id="em-save">Save</button>${m.source === 'owner' ? '<button class="btn btn-secondary danger" id="em-clear">Remove these settings</button>' : ''}</div>
      <p class="muted small">The password is stored encrypted and is never shown again.</p></div>
    <div class="card ss-card"><h3>Send a test email</h3><div class="o-form"><label class="grow">To<input id="em-to" type="email" value="${esc(Portal.user.email)}" /></label><button class="btn btn-secondary" id="em-test">Send test</button></div><div id="em-result" class="mt"></div></div>`;
  const val = id => document.getElementById(id).value.trim();
  document.getElementById('em-save').onclick = ev => act(ev.target, async () => {
    await Api.put('/api/owner/email', { host: val('em-host'), port: +val('em-port') || 0, security: val('em-sec'), sender: val('em-from'), user: val('em-user'), password: document.getElementById('em-pass').value });
    showToast('Email settings saved. Send a test to check them.', 'success', 4000); ownerEmail(body);
  }, document.getElementById('em-err'));
  document.getElementById('em-clear')?.addEventListener('click', async () => { if (await uiConfirm('Remove the saved mail server? The app goes back to not sending real email.')) Api.del('/api/owner/email').then(() => ownerEmail(body)).catch(oErr); });
  document.getElementById('em-test').onclick = ev => act(ev.target, async () => {
    const box = document.getElementById('em-result'); box.innerHTML = '<span class="muted">Sending…</span>';
    try { const r = await Api.post('/api/owner/email/test', { to: val('em-to') }); box.innerHTML = `<p class="${r.sent ? 'ex-pos' : 'gp-note warn'}">${esc(r.message)}</p>`; } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  });
}

/* ---------------------------------------------------------------- policies */
async function ownerPolicies(body) {
  let p; try { p = await Api.get('/api/owner/policy'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const groups = [['Attendance', ['attendance_min_percent', 'attendance_edit_free_days']], ['Leave', ['leave_mentor_max_days', 'leave_proof_required_days', 'leave_escalate_days']], ['People', ['max_mentees_per_mentor', 'hod_inactive_days']], ['Backups', ['backup_auto', 'backup_hour', 'backup_keep']]];
  const by = Object.fromEntries(p.settings.map(s => [s.key, s]));
  const field = s => s.key === 'backup_auto' ? `<label class="check-row"><input type="checkbox" data-k="${s.key}" ${s.value ? 'checked' : ''} /> <span><b>Make a backup every night</b><small class="muted"> ${esc(s.text)}</small></span></label>`
    : `<div class="o-pol"><div><b>${esc(s.text.split('.')[0])}.</b><small class="muted">${esc(s.text.split('.').slice(1).join('.').trim())} (${s.min} to ${s.max}, usual: ${s.default})</small></div><input type="number" data-k="${s.key}" aria-label="${esc(s.text.split('.')[0])}" min="${s.min}" max="${s.max}" value="${s.value}" /></div>`;
  body.innerHTML = `<p class="muted">These are the college's rules. Attendance reports, alerts and (as they are built) leave approval and attendance editing follow them. Students and teachers can read the attendance and leave rules that concern them.</p>
    ${groups.map(([title, keys]) => `<div class="card ss-card"><h3>${title}</h3>${keys.map(k => field(by[k])).join('')}</div>`).join('')}
    <div class="portal-error" id="po-err" role="alert"></div><div class="tf-actions"><button class="btn btn-secondary" id="po-reset">Back to the usual values</button><button class="btn btn-primary" id="po-save">Save the rules</button></div>`;
  const read = () => Object.fromEntries([...body.querySelectorAll('[data-k]')].map(i => [i.dataset.k, i.type === 'checkbox' ? (i.checked ? 1 : 0) : i.value]));
  document.getElementById('po-save').onclick = ev => act(ev.target, async () => { const r = await Api.put('/api/owner/policy', { values: read() }); showToast(r.changed.length ? 'Rules saved' : 'Nothing was changed', 'success', 2500); ownerPolicies(body); }, document.getElementById('po-err'));
  document.getElementById('po-reset').onclick = () => body.querySelectorAll('[data-k]').forEach(i => { const d = by[i.dataset.k].default; if (i.type === 'checkbox') i.checked = !!d; else i.value = d; });
}
