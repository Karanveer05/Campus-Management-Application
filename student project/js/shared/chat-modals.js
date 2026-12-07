/* ====== CHAT DIALOGS: new chat / group, person card, group info (owner · admins · rules), settings, starred, poll, forward, message info ====== */

const fmtDTchat = iso => iso ? new Date(iso).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';

/** People finder for groups. Tabs: Students (year / branch / section + name or roll number), Teachers (department / subject + name or teacher ID),
 *  and for teachers also "Whole class" (the audience picker). Ticked people from every tab are kept together. Returns { ids(), audience() }. */
function studentPicker(host, { audiencePrefix = null } = {}) {
  const sel = new Map(); let tab = audiencePrefix ? 'class' : 'students'; const rowsBy = { students: [], teachers: [] };
  const tabs = [...(audiencePrefix ? [['class', 'Whole class']] : []), ['students', 'Students'], ['teachers', 'Teachers']];
  host.innerHTML = `<div class="tabs sp-tabs">${tabs.map(([k, n]) => `<button type="button" class="tab-btn ${k === tab ? 'active' : ''}" data-t="${k}">${n}</button>`).join('')}</div>
    ${audiencePrefix ? `<div class="sp-pane" data-p="class">${audienceHtml(audiencePrefix)}</div>` : ''}
    <div class="sp-pane" data-p="students"><div class="portal-field"><label for="sp-q">Find students</label><input id="sp-q" autocomplete="off" placeholder="Search by name or roll number"></div>
      <div class="sp-filters"><select id="sp-year" aria-label="Year"><option value="">All years</option></select><select id="sp-branch" aria-label="Branch"><option value="">All branches</option></select><select id="sp-sec" aria-label="Section"><option value="">All sections</option></select></div></div>
    <div class="sp-pane" data-p="teachers"><div class="portal-field"><label for="st-q">Find teachers</label><input id="st-q" autocomplete="off" placeholder="Search by name or teacher ID"></div>
      <div class="sp-filters two"><select id="st-dept" aria-label="Department"><option value="">All departments</option></select><select id="st-sub" aria-label="Subject"><option value="">All subjects</option></select></div></div>
    <div class="sp-bar" data-for="students teachers"><span class="muted" id="sp-count"></span><button type="button" class="link-btn" id="sp-all" hidden>Select all shown</button></div>
    <div class="sp-res" data-for="students teachers"></div><div class="sp-chips"></div>`;
  const $ = s => host.querySelector(s), res = $('.sp-res'), chips = $('.sp-chips'), isPeople = () => tab !== 'class';
  const drawChips = () => {
    chips.innerHTML = [...sel.values()].map(p => `<span class="chip ${p.role === 'teacher' ? 'chip-success' : 'chip-primary'}">${esc(p.name)}${p.role === 'teacher' ? ' (teacher)' : ''} <button type="button" class="chip-x" data-x="${p.id}" aria-label="Remove ${esc(p.name)}">✕</button></span>`).join('');
    chips.querySelectorAll('[data-x]').forEach(b => b.onclick = () => { sel.delete(+b.dataset.x); drawChips(); drawRows(); });
  };
  const drawRows = () => {
    const rows = rowsBy[tab] || [];
    res.innerHTML = rows.length ? rows.map(p => `<label class="nc-row sp-row"><input type="checkbox" data-id="${p.id}" ${sel.has(p.id) ? 'checked' : ''}>${Avatar.html(p.id, p.name, p.has_avatar, 32)}<div><strong>${esc(p.name)}</strong>
      <div class="muted">${p.role === 'teacher' ? esc(p.teacher_id) + ' · ' + esc(p.department) + (p.subjects.length ? ' · ' + esc(p.subjects.join(', ')) : '') : esc(p.klass || '') + (p.roll ? ' · Roll ' + esc(p.roll) : '')}</div></div></label>`).join('') : '<p class="muted">Nobody found.</p>';
    Avatar.hydrate(res); $('#sp-all').hidden = !rows.length;
    $('#sp-count').textContent = `${rows.length} ${tab === 'teachers' ? 'teacher' : 'student'}${rows.length === 1 ? '' : 's'} shown`;
    res.querySelectorAll('input[data-id]').forEach(c => c.onchange = () => { const p = rows.find(r => r.id == c.dataset.id); if (c.checked) sel.set(p.id, p); else sel.delete(p.id); drawChips(); });
  };
  const search = async () => {
    if (!isPeople()) return;
    const qs = new URLSearchParams({ limit: 60, kind: tab === 'teachers' ? 'teacher' : 'student' });
    if (tab === 'students') {
      const q = $('#sp-q').value.trim(); if (q) qs.set('q', q);
      [['year', '#sp-year'], ['branch', '#sp-branch'], ['section', '#sp-sec']].forEach(([k, id]) => { if ($(id).value) qs.set(k, $(id).value); });
      if ([...qs.keys()].length === 2) { rowsBy.students = []; res.innerHTML = ''; $('#sp-count').textContent = 'Pick a class or type a name / roll number'; $('#sp-all').hidden = true; return; }
    } else {
      const q = $('#st-q').value.trim(); if (q) qs.set('q', q);
      if ($('#st-dept').value) qs.set('department', $('#st-dept').value); if ($('#st-sub').value) qs.set('subject', $('#st-sub').value);
    }
    try { rowsBy[tab] = await Api.get('/api/chat/people?' + qs); drawRows(); } catch (e) { res.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  };
  const show = t => {
    tab = t; host.querySelectorAll('.sp-tabs .tab-btn').forEach(b => b.classList.toggle('active', b.dataset.t === t));
    host.querySelectorAll('.sp-pane').forEach(p => p.hidden = p.dataset.p !== t);
    host.querySelectorAll('[data-for]').forEach(p => p.hidden = !p.dataset.for.split(' ').includes(t));
    if (t === 'class') bindAudiencePreview(audiencePrefix); else search();
  };
  host.querySelectorAll('.sp-tabs .tab-btn').forEach(b => b.onclick = () => show(b.dataset.t));
  Api.get('/api/chat/people/filters').then(f => {
    $('#sp-year').insertAdjacentHTML('beforeend', f.years.map(y => `<option value="${y}">Year ${y}</option>`).join(''));
    $('#sp-branch').insertAdjacentHTML('beforeend', f.branches.map(x => `<option>${esc(x)}</option>`).join(''));
    $('#sp-sec').insertAdjacentHTML('beforeend', f.sections.map(x => `<option>${esc(x)}</option>`).join(''));
    $('#st-dept').insertAdjacentHTML('beforeend', f.departments.map(x => `<option>${esc(x)}</option>`).join(''));
    $('#st-sub').insertAdjacentHTML('beforeend', f.subjects.map(x => `<option>${esc(x)}</option>`).join(''));
    if (f.mine && !audiencePrefix) { $('#sp-year').value = f.mine.year; $('#sp-branch').value = f.mine.branch; $('#sp-sec').value = f.mine.section; }   // students start with their own class showing
    if (tab !== 'class') search();
  }).catch(() => {});
  let t1, t2; $('#sp-q').oninput = () => { clearTimeout(t1); t1 = setTimeout(search, 250); }; $('#st-q').oninput = () => { clearTimeout(t2); t2 = setTimeout(search, 250); };
  host.querySelectorAll('select:not([id^=ng]):not([id^=ga])').forEach(x => { if (x.id.startsWith('sp-') || x.id.startsWith('st-')) x.onchange = search; });
  $('#sp-all').onclick = () => { (rowsBy[tab] || []).forEach(p => sel.set(p.id, p)); drawChips(); drawRows(); };
  show(tab);
  return { ids: () => [...sel.keys()], audience: () => audiencePrefix ? readAudience(audiencePrefix) : {} };
}

async function startDirect(userId) {
  try {
    const c = await Api.post('/api/chat/direct', { user_id: userId }); closeModal(); await refreshList();
    if (c.state === 'active' && !c.waiting) openConversation(c.id);
    else if (c.waiting) { showToast('Request sent. You can chat once they accept.', 'success', 4500); openConversation(c.id); }
    else openConversation(c.id);
  } catch (e) { showToast(e.message, 'error', 5000); }
}

// ================================================================== new chat
function newChatModal() {
  const isT = Chat.role === 'teacher';
  openModal(`<h3>New chat</h3>${isT ? '' : '<div class="tabs" id="nc-tabs"><button class="tab-btn active" data-t="teachers">Teachers</button><button class="tab-btn" data-t="students">Students</button></div>'}
    <div class="portal-field"><label for="nc-q" id="nc-label">${isT ? 'Find a student by name' : 'Find a teacher'}</label><input id="nc-q" autocomplete="off" placeholder="Type to search"></div>
    <p class="muted" id="nc-note"></p><div id="nc-list" class="nc-list"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button></div>`);
  let tab = isT ? 'students' : 'teachers';
  const draw = async () => {
    const q = document.getElementById('nc-q').value.trim(), box = document.getElementById('nc-list');
    document.getElementById('nc-note').textContent = tab === 'students' ? (isT ? '' : 'The other student gets a request and must accept before you can chat.') : '';
    try {
      let rows;
      if (tab === 'teachers') rows = (await Api.get('/api/teachers' + (q ? '?q=' + encodeURIComponent(q) : ''))).map(t => ({ id: t.user_id, name: t.name, sub: `${t.department} · ${t.subjects.join(', ')}`, has_avatar: t.has_avatar }));
      else rows = q.length < 2 ? null : (await Api.get('/api/chat/people?limit=8&q=' + encodeURIComponent(q))).map(p => ({ id: p.id, name: p.name, sub: p.identity ? `${p.klass} · URN ${p.identity.urn || '—'}` : (p.klass || ''), has_avatar: p.has_avatar }));
      box.innerHTML = rows === null ? '<p class="muted">Type at least 2 letters.</p>' : rows.length ? rows.map(r => `<button class="nc-row" data-u="${r.id}">${Avatar.html(r.id, r.name, r.has_avatar, 38)}<div><strong>${esc(r.name)}</strong><div class="muted">${esc(r.sub)}</div></div></button>`).join('') : '<p class="muted">Nobody found.</p>';
      Avatar.hydrate(box);
      box.querySelectorAll('[data-u]').forEach(b => b.onclick = () => startDirect(+b.dataset.u));
    } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
  };
  let t; document.getElementById('nc-q').oninput = () => { clearTimeout(t); t = setTimeout(draw, 250); };
  document.querySelectorAll('#nc-tabs .tab-btn').forEach(b => b.onclick = () => {
    tab = b.dataset.t; document.querySelectorAll('#nc-tabs .tab-btn').forEach(x => x.classList.toggle('active', x === b));
    document.getElementById('nc-label').textContent = tab === 'teachers' ? 'Find a teacher' : 'Find a student by name'; document.getElementById('nc-q').value = ''; draw();
  });
  draw();
}

// ================================================================ new group
function newGroupModal() {
  const isT = Chat.role === 'teacher';
  openModal(`<h3>New group</h3><div class="portal-field"><label for="ng-name">Group name *</label><input id="ng-name" maxlength="80" placeholder="${isT ? 'e.g. CSE 3rd Year A' : 'e.g. DBMS study group'}"></div>
    <div class="portal-field"><label for="ng-desc">Description</label><input id="ng-desc" maxlength="300"></div>
    <div id="ng-pick"></div>
    <p class="muted">${isT ? 'You become the group owner. Everyone you add is put in straight away. You can add students, whole classes and other teachers.' : 'You become the group owner. Everyone you add (students and teachers) gets an invitation and joins only if they accept.'}</p>
    <div class="portal-error" id="ng-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ng-go">Create group</button></div>`);
  const picker = studentPicker(document.getElementById('ng-pick'), { audiencePrefix: isT ? 'ng' : null });
  document.getElementById('ng-go').onclick = ev => {
    const name = document.getElementById('ng-name').value.trim(), err = document.getElementById('ng-err'), body = { name, description: document.getElementById('ng-desc').value.trim() || null };
    if (!name) return void (err.textContent = 'Give the group a name');
    const aud = picker.audience(); if (Object.keys(aud).length) body.audience = aud;
    if (!picker.ids().length && !body.audience) return void (err.textContent = 'Add at least one person');
    body.member_ids = picker.ids();
    act(ev.target, async () => { const c = await Api.post('/api/chat/groups', body); closeModal(); await refreshList(); if (!isT) showToast('Group created. Invitations sent.', 'success'); openConversation(c.id); }, err);
  };
}

// ==================================================================== person
async function personModal(uid) {
  openModal('<h3>Info</h3><div class="skeleton"></div>');
  try {
    const p = await Api.get('/api/chat/person/' + uid), me = Portal.user, idn = p.identity;
    const pr = p.presence, status = pr.visible ? (pr.online ? '<span class="online-text">● online</span>' : esc(lastSeenText(pr.last_seen))) : '';
    const rows = [];
    if (p.role === 'teacher') { rows.push(['Department', p.department], ['Subjects', (p.subjects || []).join(', ')], ['Office hours', p.office_hours], ['Cabin', p.cabin], ['Email', p.contact]); } else if (p.klass) rows.push(['Class', p.klass]);
    if (idn) rows.push(['Year / Branch', `Year ${idn.year} · ${idn.branch}`], ['Section', idn.section + (idn.subsection ? '/' + idn.subsection : '')], ['CRN', idn.crn], ['URN', idn.urn], ['Roll number', idn.roll_number], ['Email', p.email]);
    rows.push(['Phone', p.phone || (p.me ? '' : 'Not shared')]);
    const r = p.restriction;
    document.getElementById('modal-box').innerHTML = `<div class="person-head">${Avatar.html(p.id, p.name, p.has_avatar, 84)}<div><h3>${esc(p.name)}</h3><div class="muted">${p.role === 'teacher' ? 'Teacher' : 'Student'} ${status ? '· ' + status : ''}</div></div></div>
      ${p.bio ? `<p class="person-bio">${esc(p.bio)}</p>` : ''}
      <dl class="kv">${rows.filter(([, v]) => v).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
      ${p.common_groups.length ? `<div class="muted">Groups in common</div><div class="chips">${p.common_groups.map(g => chip(g)).join('')}</div>` : ''}
      ${r ? `<div class="chat-notice warn">Chat is switched off for this student${r.until ? ' until ' + fmtDTchat(r.until) : ''}. ${esc(r.reason || '')}</div>` : ''}
      <div class="portal-error" id="pm-err" role="alert"></div>
      <div class="modal-actions">${p.me ? '' : '<button class="btn btn-primary" id="pm-msg">Message</button>'}
        ${!p.me && me.role === 'student' && p.role === 'student' ? `<button class="btn btn-secondary" id="pm-block">${p.blocked_by_me ? 'Unblock' : 'Block'}</button>` : ''}
        ${me.role === 'teacher' && p.role === 'student' ? (r ? '<button class="btn btn-secondary" id="pm-lift">Switch chat on</button>' : '<button class="btn btn-danger" id="pm-off">Switch chat off…</button>') : ''}
        <button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`;
    Avatar.hydrate(document.getElementById('modal-box'));
    document.getElementById('pm-msg')?.addEventListener('click', () => startDirect(p.id));
    document.getElementById('pm-block')?.addEventListener('click', ev => act(ev.target, async () => {
      if (p.blocked_by_me) await Api.del('/api/chat/blocks/' + p.id); else { if (!(await uiConfirm(`Block ${p.name}? They won't be able to message you or add you to groups.`, { ok: 'Block', danger: true }))) return; await Api.post('/api/chat/blocks', { user_id: p.id }); }
      closeModal(); await refreshList(); if (Chat.active) { await openConversation(Chat.active); } showToast(p.blocked_by_me ? 'Unblocked' : 'Blocked', 'success');
    }, document.getElementById('pm-err')));
    document.getElementById('pm-off')?.addEventListener('click', () => restrictModal(p));
    document.getElementById('pm-lift')?.addEventListener('click', ev => act(ev.target, async () => { await Api.del('/api/chat/restrictions/' + p.id); showToast('Chat switched on for ' + p.name, 'success'); personModal(uid); }, document.getElementById('pm-err')));
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`; }
}
function restrictModal(p) {
  openModal(`<h3>Switch chat off for ${esc(p.name)}</h3><p class="muted">They can still read their chats but can't send messages, start chats or create groups. They are told why.</p>
    <div class="portal-field"><label for="rs-why">Reason (shown to the student)</label><input id="rs-why" maxlength="300" placeholder="e.g. Spamming the class group"></div>
    <div class="portal-field"><label for="rs-for">For how long?</label><select id="rs-for"><option value="1">1 hour</option><option value="24" selected>1 day</option><option value="168">1 week</option><option value="">Until I switch it on again</option></select></div>
    <div class="portal-error" id="rs-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-danger" id="rs-go">Switch chat off</button></div>`);
  document.getElementById('rs-go').onclick = ev => act(ev.target, async () => {
    const h = document.getElementById('rs-for').value;
    await Api.post('/api/chat/restrictions', { user_id: p.id, reason: document.getElementById('rs-why').value.trim(), hours: h ? +h : null });
    showToast('Chat switched off for ' + p.name, 'success'); personModal(p.id);
  }, document.getElementById('rs-err'));
}

// ================================================================== group info
async function groupInfoModal(id) {
  openModal('<h3>Group info</h3><div class="skeleton"></div>');
  try {
    const g = await Api.get('/api/chat/conversations/' + id), isAdmin = ['owner', 'admin'].includes(g.my_role), isOwner = g.my_role === 'owner', perms = g.permissions, s = g.settings;
    const reload = async (keepOpen = true) => { await refreshList(); if (Chat.active === id) { Chat.detail = await Api.get('/api/chat/conversations/' + id).catch(() => null); drawHeader(); drawPins(); drawComposer(); } if (keepOpen) groupInfoModal(id); else closeModal(); };
    const roleChip = m => m.group_role === 'owner' ? chip('Owner', 'primary') : m.group_role === 'admin' ? chip('Admin', 'success') : m.role === 'teacher' ? chip('Teacher') : '';
    const rule = (key, label, on) => isAdmin ? `<label class="check"><input type="checkbox" data-rule="${key}" ${on ? 'checked' : ''}> ${label}</label>` : `<div class="rule-line">${on ? '🔒' : '✅'} ${label.replace(/^Only admins can/, on ? 'Only admins can' : 'Everyone can')}</div>`;
    document.getElementById('modal-box').innerHTML = `<div class="gi-head">${convAvatar(g, 64)}<div><h3>${esc(g.title)}</h3><div class="muted">${esc(g.description || 'No description')}</div><div class="muted">Group · ${g.member_list.length} members</div></div></div>
      <div class="gi-tools"><button class="btn btn-secondary btn-sm" id="gi-lib">Media, links and docs</button>${perms.can_edit_info ? '<button class="btn btn-secondary btn-sm" id="gi-edit">Edit name / description</button><label class="btn btn-secondary btn-sm" for="gi-photo">Group photo</label><input id="gi-photo" type="file" hidden accept=".jpg,.jpeg,.png">' : ''}
        ${perms.can_add ? '<button class="btn btn-secondary btn-sm" id="gi-add">+ Add people</button>' : ''}</div>
      <h4 class="gi-h">Group rules ${isAdmin ? '' : '<small class="muted">(set by the admins)</small>'}</h4>
      <div class="gi-rules">${rule('only_admins_send', 'Only admins can send messages', s.only_admins_send)}${rule('only_admins_edit', 'Only admins can edit group info', s.only_admins_edit)}${rule('only_admins_add', 'Only admins can add people', s.only_admins_add)}</div>
      <h4 class="gi-h">Members</h4><div class="gi-members">${g.member_list.map(m => `<div class="gi-row"><button class="gi-who" data-p="${m.id}">${Avatar.html(m.id, m.name, m.has_avatar, 34)}<span><strong>${esc(m.name)}${m.id === Portal.user.id ? ' (you)' : ''}</strong> ${roleChip(m)}
          <small class="muted">${m.identity ? esc(m.klass) + ' · URN ' + esc(m.identity.urn || '—') : esc(m.klass || m.department || '')}</small></span></button>
        ${m.id !== Portal.user.id && ((isOwner && m.group_role !== 'owner') || (isAdmin && m.group_role === 'member')) ? `<button class="icon-btn" data-act="${m.id}" aria-label="Actions for ${esc(m.name)}">⋯</button>` : ''}</div>`).join('')}</div>
      ${isAdmin && g.invited_list?.length ? `<h4 class="gi-h">Waiting to accept</h4><div class="gi-members">${g.invited_list.map(m => `<div class="gi-row"><span class="gi-who">${Avatar.html(m.id, m.name, m.has_avatar, 30)}<span>${esc(m.name)}</span></span><button class="icon-btn" data-cancel="${m.id}" aria-label="Cancel invitation">✕</button></div>`).join('')}</div>` : ''}
      <div class="portal-error" id="gi-err" role="alert"></div>
      <div class="modal-actions">${isOwner ? '<button class="btn btn-danger" id="gi-del">Delete group</button>' : '<button class="btn btn-danger" id="gi-leave">Leave group</button>'}<button class="btn btn-secondary" onclick="closeModal()">Close</button></div>
      ${isOwner ? '<p class="muted small">You are the owner. Make someone else owner (⋯ next to their name) if you want to leave.</p>' : ''}`;
    const box = document.getElementById('modal-box'), err = document.getElementById('gi-err');
    Avatar.hydrate(box); hydrateGroupPhotos(box);
    box.querySelectorAll('[data-p]').forEach(b => b.onclick = () => personModal(+b.dataset.p));
    box.querySelectorAll('[data-rule]').forEach(c => c.onchange = () => act(c, async () => { await Api.put(`/api/chat/groups/${id}/settings`, { [c.dataset.rule]: c.checked }); await reload(); }, err));
    box.querySelectorAll('[data-cancel]').forEach(b => b.onclick = () => act(b, async () => { await Api.del(`/api/chat/groups/${id}/members/${b.dataset.cancel}`); await reload(); }, err));
    box.querySelectorAll('[data-act]').forEach(b => b.onclick = e => {
      e.stopPropagation(); const m = g.member_list.find(x => x.id == b.dataset.act), call = (fn) => act(b, async () => { await fn(); await reload(); }, err);
      popMenu(b, [
        { icon: '⭐', label: 'Make group admin', hidden: !isOwner || m.group_role !== 'member', fn: () => call(() => Api.post(`/api/chat/groups/${id}/admins/${m.id}`)) },
        { icon: '⬇', label: 'Remove as admin', hidden: !isOwner || m.group_role !== 'admin', fn: () => call(() => Api.del(`/api/chat/groups/${id}/admins/${m.id}`)) },
        { icon: '👑', label: 'Make group owner', hidden: !isOwner, fn: async () => { if (await uiConfirm(`Make ${m.name} the group owner? You will stay on as an admin.`)) call(() => Api.post(`/api/chat/groups/${id}/transfer`, { user_id: m.id })); } },
        { icon: '🚫', label: 'Remove from group', danger: true, fn: async () => { if (await uiConfirm(`Remove ${m.name} from the group?`)) call(() => Api.del(`/api/chat/groups/${id}/members/${m.id}`)); } },
      ]);
    });
    document.getElementById('gi-edit')?.addEventListener('click', () => {
      openModal(`<h3>Edit group</h3><div class="portal-field"><label for="ge-name">Name</label><input id="ge-name" maxlength="80" value="${esc(g.title)}"></div>
        <div class="portal-field"><label for="ge-desc">Description</label><input id="ge-desc" maxlength="300" value="${esc(g.description || '')}"></div><div class="portal-error" id="ge-err"></div>
        <div class="modal-actions"><button class="btn btn-secondary" id="ge-back">Back</button><button class="btn btn-primary" id="ge-go">Save</button></div>`);
      document.getElementById('ge-back').onclick = () => groupInfoModal(id);
      document.getElementById('ge-go').onclick = ev => act(ev.target, async () => { await Api.put('/api/chat/groups/' + id, { name: document.getElementById('ge-name').value.trim(), description: document.getElementById('ge-desc').value }); await reload(); }, document.getElementById('ge-err'));
    });
    document.getElementById('gi-photo')?.addEventListener('change', e => { const fd = new FormData(); fd.append('file', e.target.files[0]); act(null, async () => { await Api.post(`/api/chat/groups/${id}/avatar`, fd); Chat.media.delete('g' + id); showToast('Group photo updated', 'success'); await reload(); }, err); });
    document.getElementById('gi-lib').onclick = () => libraryModal(id);
    document.getElementById('gi-add')?.addEventListener('click', () => addPeopleModal(id, g, reload));
    document.getElementById('gi-leave')?.addEventListener('click', async ev => { if (await uiConfirm('Leave this group?')) act(ev.target, async () => { await Api.post(`/api/chat/groups/${id}/leave`); Chat.active = null; chatMain().innerHTML = chatEmpty(); await reload(false); }, err); });
    document.getElementById('gi-del')?.addEventListener('click', async ev => { if (await uiConfirm('Delete this group and all its messages for everyone?')) act(ev.target, async () => { await Api.del('/api/chat/groups/' + id); Chat.active = null; chatMain().innerHTML = chatEmpty(); await reload(false); }, err); });
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`; }
}
function addPeopleModal(id, g, done) {
  const isT = Chat.role === 'teacher';
  openModal(`<h3>Add people to ${esc(g.title)}</h3><div id="ga-pick"></div>
    <p class="muted">${isT ? 'They are added straight away.' : 'They get an invitation and join only if they accept.'}</p><div class="portal-error" id="ga-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" id="ga-back">Back</button><button class="btn btn-primary" id="ga-go">${isT ? 'Add' : 'Send invitations'}</button></div>`);
  const picker = studentPicker(document.getElementById('ga-pick'), { audiencePrefix: isT ? 'ga' : null });
  document.getElementById('ga-back').onclick = () => groupInfoModal(id);
  document.getElementById('ga-go').onclick = ev => {
    const err = document.getElementById('ga-err'), body = {};
    const aud = picker.audience(); if (Object.keys(aud).length) body.audience = aud;
    if (!picker.ids().length && !body.audience) return void (err.textContent = 'Pick at least one person');
    body.user_ids = picker.ids();
    act(ev.target, async () => { const r = await Api.post(`/api/chat/groups/${id}/members`, body); showToast(r.added ? `Added ${r.added}` : r.invited ? `Invited ${r.invited}` : 'Nobody new to add', 'success'); await done(); }, err);
  };
}

// =============================================================== settings + starred
async function chatSettingsModal() {
  await loadPrefs();
  const isT = Chat.role === 'teacher';
  openModal(`<h3>Chat settings</h3>
    <h4 class="gi-h">Privacy</h4>
    <label class="check"><input type="checkbox" id="cs-typing" ${Chat.prefs.show_typing ? 'checked' : ''}> Show when I'm typing (and see when others type)</label>
    <label class="check"><input type="checkbox" id="cs-online" ${Chat.prefs.show_online ? 'checked' : ''}> Show my online status / last seen (and see others')</label>
    <p class="muted small">These work both ways: if you turn one off, you also stop seeing it for other people.</p>
    <div id="cs-extra"><div class="skeleton"></div></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`);
  const save = key => e => act(e.target, async () => { Chat.prefs = await Api.put('/api/chat/prefs', { [key]: e.target.checked }); showToast('Saved', 'success'); });
  document.getElementById('cs-typing').onchange = save('show_typing'); document.getElementById('cs-online').onchange = save('show_online');
  const extra = document.getElementById('cs-extra');
  try {
    if (isT) {
      const rows = await Api.get('/api/chat/restrictions');
      extra.innerHTML = `<h4 class="gi-h">Students with chat switched off</h4>${rows.length ? rows.map(r => `<div class="gi-row"><span class="gi-who">${Avatar.html(r.student.id, r.student.name, r.student.has_avatar, 30)}<span><strong>${esc(r.student.name)}</strong><small class="muted">${esc(r.reason || 'No reason given')} · ${r.until ? 'until ' + fmtDTchat(r.until) : 'until lifted'} · by ${esc(r.by)}</small></span></span><button class="btn btn-secondary btn-sm" data-lift="${r.student.id}">Switch on</button></div>`).join('') : '<p class="muted">Nobody. You can switch chat off for a student from their profile card (tap their name).</p>'}`;
      extra.querySelectorAll('[data-lift]').forEach(b => b.onclick = () => act(b, async () => { await Api.del('/api/chat/restrictions/' + b.dataset.lift); showToast('Chat switched on', 'success'); chatSettingsModal(); }));
    } else {
      const rows = await Api.get('/api/chat/blocks');
      extra.innerHTML = `<h4 class="gi-h">Blocked students</h4>${rows.length ? rows.map(p => `<div class="gi-row"><span class="gi-who">${Avatar.html(p.id, p.name, p.has_avatar, 30)}<span>${esc(p.name)}</span></span><button class="btn btn-secondary btn-sm" data-unb="${p.id}">Unblock</button></div>`).join('') : '<p class="muted">You haven\'t blocked anyone. Open a student\'s info card to block them.</p>'}
        <p class="muted small">You can mute a teacher's chat instead of blocking, so you don't miss school messages.</p>`;
      extra.querySelectorAll('[data-unb]').forEach(b => b.onclick = () => act(b, async () => { await Api.del('/api/chat/blocks/' + b.dataset.unb); showToast('Unblocked', 'success'); chatSettingsModal(); refreshList(); }));
    }
    Avatar.hydrate(extra);
  } catch (e) { extra.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}
async function starredModal() {
  openModal('<h3>⭐ Starred messages</h3><div class="skeleton"></div>');
  try {
    const rows = await Api.get('/api/chat/starred');
    document.getElementById('modal-box').innerHTML = `<h3>⭐ Starred messages</h3>${rows.length ? `<div class="cs-res tall">${rows.map(r => `<button class="cs-item" data-c="${r.conversation_id}" data-m="${r.id}"><b>${esc(r.sender)}</b> <span class="muted">in ${esc(r.title || 'chat')} · ${fmtDTchat(r.created_at)}</span><div>${esc(r.text)}</div></button>`).join('')}</div>` : '<p class="muted">No starred messages yet. Open a message\'s ⋯ menu and choose Star.</p>'}
      <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`;
    document.querySelectorAll('#modal-box [data-c]').forEach(b => b.onclick = async () => { closeModal(); await refreshList(); openConversation(+b.dataset.c, +b.dataset.m); });
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}

// ======================================================= poll, forward, message info
function pollModal() {
  openModal(`<h3>Create a poll</h3><div class="portal-field"><label for="pl-q">Question</label><input id="pl-q" maxlength="300" placeholder="e.g. Which day for the extra class?"></div>
    <div id="pl-opts"></div><button class="btn btn-secondary btn-sm" id="pl-add">+ Add option</button>
    <label class="check"><input type="checkbox" id="pl-multi"> Allow more than one answer</label>
    <div class="portal-error" id="pl-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="pl-go">Send poll</button></div>`);
  const box = document.getElementById('pl-opts'); let n = 0;
  const add = () => { if (n >= 10) return; n++; box.insertAdjacentHTML('beforeend', `<div class="portal-field"><input class="pl-opt" maxlength="100" placeholder="Option ${n}" aria-label="Option ${n}"></div>`); };
  add(); add(); document.getElementById('pl-add').onclick = add;
  document.getElementById('pl-go').onclick = ev => {
    const options = [...document.querySelectorAll('.pl-opt')].map(i => i.value.trim()).filter(Boolean), q = document.getElementById('pl-q').value.trim(), err = document.getElementById('pl-err');
    if (!q) return void (err.textContent = 'Write the question'); if (options.length < 2) return void (err.textContent = 'Give at least two options');
    act(ev.target, async () => { const m = await Api.post(`/api/chat/conversations/${Chat.active}/polls`, { question: q, options, multiple: document.getElementById('pl-multi').checked }); closeModal(); Chat.msgs.set(m.id, m); drawMessages('bottom'); refreshList(); }, err);
  };
}
function forwardModal(m) {
  const targets = Chat.convs.filter(c => c.state === 'active' && !(c.kind === 'direct' && (c.waiting || c.blocked_by_me || c.blocked_me)));
  openModal(`<h3>Forward to…</h3><p class="muted">Choose up to 5 chats.</p><div class="nc-list">${targets.map(c => `<label class="nc-row fw-row"><input type="checkbox" value="${c.id}"> ${convAvatar(c, 32)}<strong>${esc(c.title)}</strong></label>`).join('')}</div>
    <div class="portal-error" id="fw-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="fw-go">Forward</button></div>`);
  Avatar.hydrate(document.getElementById('modal-box')); hydrateGroupPhotos(document.getElementById('modal-box'));
  document.getElementById('fw-go').onclick = ev => {
    const ids = [...document.querySelectorAll('.fw-row input:checked')].map(i => +i.value), err = document.getElementById('fw-err');
    if (!ids.length) return void (err.textContent = 'Pick at least one chat'); if (ids.length > 5) return void (err.textContent = 'Pick at most 5 chats');
    act(ev.target, async () => {
      const r = await Api.post(`/api/chat/messages/${m.id}/forward`, { conversation_ids: ids }); closeModal(); await refreshList();
      showToast(r.sent ? `Forwarded to ${r.sent} chat${r.sent === 1 ? '' : 's'}` : 'Could not forward', r.failed.length ? 'warning' : 'success', 5000);
      if (r.failed.length) showToast(r.failed.map(f => f.reason).join(' · '), 'warning', 6000);
    }, err);
  };
}
async function messageInfoModal(m) {
  openModal('<h3>Message info</h3><div class="skeleton"></div>');
  try {
    const i = await Api.get(`/api/chat/messages/${m.id}/info`);
    const list = (rows, empty) => rows.length ? rows.map(p => `<div class="gi-row"><span class="gi-who">${Avatar.html(p.id, p.name, false, 28)}<span>${esc(p.name)}</span></span></div>`).join('') : `<p class="muted">${empty}</p>`;
    document.getElementById('modal-box').innerHTML = `<h3>Message info</h3><p class="muted">Sent ${fmtDTchat(i.sent_at)}</p><h4 class="gi-h">✓✓ Read by</h4>${list(i.read, 'Nobody yet')}<h4 class="gi-h">✓ Not read yet</h4>${list(i.unread, 'Everyone has read it')}
      <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`;
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}

// ============================================================ media, links and docs
async function libraryModal(cid, tab = 'media') {
  openModal(`<h3>Media, links and docs</h3><div class="tabs" id="lib-tabs">${[['media', 'Media'], ['docs', 'Docs'], ['links', 'Links']].map(([k, n]) => `<button class="tab-btn ${k === tab ? 'active' : ''}" data-t="${k}">${n}</button>`).join('')}</div>
    <div id="lib-body" class="lib-body"><div class="skeleton"></div></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`);
  document.querySelectorAll('#lib-tabs .tab-btn').forEach(b => b.onclick = () => libraryModal(cid, b.dataset.t));
  const body = document.getElementById('lib-body');
  try {
    const rows = await Api.get(`/api/chat/conversations/${cid}/library?kind=${tab}`);
    if (!rows.length) { body.innerHTML = `<p class="muted">${tab === 'media' ? 'No photos' : tab === 'docs' ? 'No documents' : 'No links'} shared in this chat yet.</p>`; return; }
    const go = r => `<button class="link-btn" data-go="${r.id}">Show in chat</button>`, who = r => `<small class="muted">${esc(r.sender)} · ${fmtDTchat(r.created_at)}</small>`;
    if (tab === 'media') {
      body.innerHTML = `<div class="lib-grid">${rows.map(r => `<button class="lib-thumb" data-go="${r.id}" aria-label="Photo from ${esc(r.sender)}"><img data-mid="${r.id}" alt="${esc(r.name)}"></button>`).join('')}</div>`;
      body.querySelectorAll('img[data-mid]').forEach(async img => { const u = await fetchBlob(`/api/chat/messages/${img.dataset.mid}/file`, 'm' + img.dataset.mid); if (u) img.src = u; });
    } else if (tab === 'docs') {
      body.innerHTML = rows.map(r => `<div class="lib-row"><button class="chat-file" data-mid="${r.id}" data-name="${esc(r.name)}">📎 <span>${esc(r.name)}</span><small>${fmtSize(r.size)}</small></button>${who(r)}${go(r)}</div>`).join('');
      body.querySelectorAll('.chat-file').forEach(b => b.onclick = () => openFile(`/api/chat/messages/${b.dataset.mid}/file`, b.dataset.name));
    } else {
      body.innerHTML = rows.map(r => `<div class="lib-row"><a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer nofollow">🔗 ${esc(r.url)}</a>${who(r)}${go(r)}</div>`).join('');
    }
    body.querySelectorAll('[data-go]').forEach(b => b.onclick = async () => { closeModal(); await openConversation(cid, +b.dataset.go); });
  } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}
