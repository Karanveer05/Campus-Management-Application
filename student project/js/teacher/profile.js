/* ====== TEACHER PANEL: profile tab + mentees (mentor groups, fixing student details) ====== */

function teacherProfile(body) {
  renderProfile(body, 'teacher');
}

async function teacherMentees(body) {
  body.innerHTML = `
    <div class="card form-card"><h3>Create a mentee group</h3>
      <p class="muted">Your college assigns you a group of students. Select them with the filters below. A student can have only one mentor, so a group that overlaps another teacher’s mentees is refused.</p>
      <div class="portal-field"><label for="mg-label">Group name *</label><input id="mg-label" maxlength="80" placeholder="e.g. CSE 3rd Year, Section A"></div>
      ${audienceHtml('mg')}
      <div class="portal-error" id="mg-err" role="alert"></div>
      <button class="btn btn-primary" id="mg-create">Create group</button>
    </div>
    <h3 class="section-title">My groups</h3><div id="mg-groups"></div>
    <div id="mg-students" class="mt"></div>`;
  bindAudiencePreview('mg');
  document.getElementById('mg-create').onclick = ev => {
    const label = document.getElementById('mg-label').value.trim(), aud = readAudience('mg'), err = document.getElementById('mg-err');
    if (!label) return void (err.textContent = 'Give the group a name');
    if (!Object.keys(aud).length) return void (err.textContent = 'Choose which students belong to it');
    act(ev.target, async () => {
      const r = await Api.post('/api/mentor/groups', { label, audience: aud });
      showToast(`Group created with ${r.added} student${r.added === 1 ? '' : 's'}`, 'success'); teacherMentees(body);
    }, err);
  };
  loadMentorLists();
}

async function loadMentorLists() {
  const gBox = document.getElementById('mg-groups'), sBox = document.getElementById('mg-students');
  loading(gBox);
  try {
    const [groups, students] = await Promise.all([Api.get('/api/mentor/groups'), Api.get('/api/mentor/students')]);
    Portal.user.is_mentor = groups.length > 0 || students.length > 0;          // the Mentor tab of the dashboard follows at once
    gBox.innerHTML = groups.length ? groups.map(g => `<div class="card tt-row"><span class="tt-main"><strong>${esc(g.label)}</strong>
        <div class="muted">${g.students} student${g.students === 1 ? '' : 's'}</div></span>
        <button class="btn btn-secondary btn-sm" data-sync="${g.id}" title="Add students who registered after the group was made">Sync</button>
        <button class="btn btn-danger btn-sm" data-delg="${g.id}" aria-label="Delete group">🗑</button></div>`).join('')
      : empty('🎓', 'No mentee groups yet');
    gBox.querySelectorAll('[data-sync]').forEach(b => b.onclick = () => act(b, async () => {
      const r = await Api.post(`/api/mentor/groups/${b.dataset.sync}/sync`);
      showToast(r.added ? `Added ${r.added} new student${r.added === 1 ? '' : 's'}` : 'Already up to date', 'success');
      if (r.skipped_other_mentor) showToast(`${r.skipped_other_mentor} skipped: they have another mentor`, 'warning', 5000);
      loadMentorLists();
    }));
    gBox.querySelectorAll('[data-delg]').forEach(b => b.onclick = async () => {
      if (!(await uiConfirm('Delete this group? Its students will have no mentor until they are added to a group again.'))) return;
      act(b, async () => { await Api.del('/api/mentor/groups/' + b.dataset.delg); showToast('Group deleted', 'success'); loadMentorLists(); });
    });

    dataTable(sBox, { title: 'My mentees', rows: students, searchText: s => `${s.name} ${s.email} ${s.urn} ${s.crn} ${s.section} ${s.group}`,
      columns: [{ label: 'Student', cell: s => `<strong>${esc(s.name)}</strong><div class="muted">${esc(s.email)}${s.phone ? ' · ' + esc(s.phone) : ''}</div>` },
        { label: 'Class', cell: s => `${esc(s.branch)} · Year ${s.year} · ${esc(s.section)}${s.subsection ? '/' + esc(s.subsection) : ''}` },
        { label: 'CRN', cell: s => esc(s.crn || '—') }, { label: 'URN', cell: s => esc(s.urn || '—') }, { label: 'Group', cell: s => esc(s.group) },
        { label: 'Action', cell: s => `<button class="btn btn-secondary btn-sm" data-fix="${s.id}">Edit details</button>` }],
      empty: { icon: '🙈', title: 'No mentees yet', hint: 'Create a group above to see your students here.' },
      onRender: root => root.querySelectorAll('[data-fix]').forEach(b => b.onclick = () => fixIdentityModal(students.find(s => s.id == b.dataset.fix))) });
  } catch (e) { gBox.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; sBox.innerHTML = ''; }
}

function fixIdentityModal(s) {
  const f = (id, label, val, attrs = '') => `<div class="portal-field"><label for="fx-${id}">${label}</label><input id="fx-${id}" value="${esc(val ?? '')}" ${attrs}></div>`;
  openModal(`<h3>Correct details: ${esc(s.name)}</h3>
    <p class="muted">Only fix mistakes here. Changing the section changes which assignments and announcements this student receives. The student is notified.</p>
    <div class="portal-grid">${f('year', 'Year', s.year, 'type="number" min="1" max="6"')}${f('branch', 'Branch', s.branch)}${f('section', 'Section', s.section)}${f('subsection', 'Subsection', s.subsection)}
      ${f('crn', 'CRN', s.crn)}${f('urn', 'URN', s.urn)}</div>${f('roll', 'Roll number', s.roll_number)}
    <div class="portal-error" id="fx-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="fx-save">Save</button></div>`);
  document.getElementById('fx-save').onclick = ev => {
    const g = id => document.getElementById('fx-' + id).value.trim() || null;
    act(ev.target, async () => {
      await Api.put(`/api/mentor/students/${s.id}/identity`, { year: parseInt(g('year'), 10) || 0, branch: g('branch') || '', section: g('section') || '',
        subsection: g('subsection'), crn: g('crn'), urn: g('urn'), roll_number: g('roll') });
      closeModal(); showToast('Details updated. The student has been notified.', 'success'); loadMentorLists();
    }, document.getElementById('fx-err'));
  };
}
