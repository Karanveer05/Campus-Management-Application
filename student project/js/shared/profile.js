/* ====== PROFILE PAGE (teacher + student) ======
   Editable: name, photo, phone (+ visibility), bio, password. Teachers also: department, subjects, contact, office hours, cabin.
   Academic identity (year/branch/section/CRN/URN) is read-only here; a student's mentor teacher corrects it. */

async function renderProfile(el, role) {
  loading(el);
  let p;
  try { p = await Api.get('/api/profile/me'); }
  catch (e) { el.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const t = p.teacher, s = p.student, isT = role === 'teacher';
  const field = (id, label, val, attrs = '') => `<div class="portal-field"><label for="${id}">${label}</label><input id="${id}" value="${esc(val || '')}" ${attrs}></div>`;

  el.innerHTML = `
    <div class="card profile-head">
      ${Avatar.html(p.id, p.name, p.has_avatar, 96)}
      <div class="profile-who">
        <h2>${esc(p.name)}</h2>
        <div class="muted">${esc(shownEmail(p.email))} · ${isT ? 'Teacher' : 'Student'}</div>
        <div class="profile-photo-actions">
          <label class="btn btn-secondary btn-sm" for="pf-photo">📷 ${p.has_avatar ? 'Change photo' : 'Upload photo'}</label>
          <input id="pf-photo" type="file" accept=".jpg,.jpeg,.png" hidden>
          ${p.has_avatar ? '<button class="btn btn-secondary btn-sm" id="pf-photo-del">Remove</button>' : ''}
          <span class="muted">JPG or PNG, up to 2 MB</span>
        </div>
      </div>
    </div>

    <div class="profile-grid">
      ${isT ? `<div class="card form-card official"><h3>🏛️ Official details <small class="muted">set by the college</small></h3>
        <div class="of-row"><span>Staff ID</span><b>${esc(t.teacher_id)}</b></div><div class="of-row"><span>Department</span><b>${esc(t.department)}${Portal.user.is_hod ? ' <span class="chip chip-info">HOD</span>' : ''}</b></div>
        ${t.designation ? `<div class="of-row"><span>Designation</span><b>${esc(t.designation)}</b></div>` : ''}${t.qualification ? `<div class="of-row"><span>Qualification</span><b>${esc(t.qualification)}</b></div>` : ''}
        ${t.joining_date ? `<div class="of-row"><span>Date of joining</span><b>${esc(t.joining_date)}</b></div>` : ''}<div class="of-row"><span>Email</span><b>${esc(shownEmail(Portal.user.email))}</b></div>
        <p class="muted small">Your name, department and these details can only be changed by the owner. You can change your email and password with a code sent to your registered email.</p></div>` : ''}
      <div class="card form-card"><h3>About you</h3>
        ${field('pf-name', 'Full name', p.name, isT ? 'maxlength="120" disabled title="Set by the college"' : 'maxlength="120"')}
        <div class="portal-field"><label for="pf-bio">Bio</label><textarea id="pf-bio" rows="3" maxlength="500" placeholder="A line or two about you">${esc(p.bio || '')}</textarea></div>
        ${field('pf-phone', 'Phone number', p.phone, 'type="tel" maxlength="20" placeholder="+91 98765 43210"')}
        <label class="check"><input id="pf-phone-pub" type="checkbox" ${p.phone_public ? 'checked' : ''}>
          ${isT ? 'Show my phone number to students' : 'Let my mentor teacher see my phone number'}</label>
        ${isT ? `
          <div class="portal-grid">${field('pf-cabin', 'Cabin / room', p.cabin, 'maxlength="80" placeholder="e.g. B-204"')}</div>
          ${field('pf-subjects', 'Subjects (comma separated)', t.subjects.join(', '))}
          ${field('pf-hours', 'Office hours', p.office_hours, 'maxlength="200" placeholder="e.g. Mon & Wed 2-4 pm"')}
          ${field('pf-contact', 'Public contact (always visible to students)', t.public_contact, 'maxlength="120" placeholder="e.g. office email"')}` : ''}
        <div class="portal-error" id="pf-err" role="alert"></div>
        <button class="btn btn-primary" id="pf-save">Save changes</button>
      </div>

      <div class="profile-side">
        <div class="card form-card"><h3>${isT ? 'Teacher details' : 'Academic details'} <span class="lock" title="Locked">🔒</span></h3>
          ${isT ? `<dl class="kv"><dt>Teacher ID</dt><dd>${esc(t.teacher_id)}</dd></dl>` : `
          <dl class="kv"><dt>Year</dt><dd>${s.year}</dd><dt>Branch</dt><dd>${esc(s.branch)}</dd><dt>Section</dt><dd>${esc(s.section)}${s.subsection ? ' / ' + esc(s.subsection) : ''}</dd>
          <dt>CRN</dt><dd>${esc(s.crn || '—')}</dd><dt>URN</dt><dd>${esc(s.urn || '—')}</dd></dl>`}
          <p class="muted">${isT ? 'Your Teacher ID is fixed.' : 'These decide which assignments you receive, so you can’t change them. If something is wrong, ask your mentor teacher to correct it.'}</p>
        </div>
        ${isT ? '' : `<div class="card form-card"><h3>Your mentor</h3>${p.mentor ? `
          <div class="mentor-card">${Avatar.html(p.mentor.user_id, p.mentor.name, p.mentor.has_avatar, 52)}
            <div><strong>${esc(p.mentor.name)}</strong><div class="muted">${esc(p.mentor.department)}${p.mentor.public_contact ? ' · ' + esc(p.mentor.public_contact) : ''}</div></div></div>`
          : '<p class="muted">No mentor has been assigned to you yet. Your college assigns one; your teacher will add you to their mentee group.</p>'}</div>`}
        <div class="card form-card"><h3>Passcode and sessions</h3>
          <p class="muted">To change your passcode we send you a 6-digit code. Choose how you want to get it.</p>
          <div class="portal-field"><label for="pw-chan">Send the code by</label><select id="pw-chan"><option value="sms" ${p.phone ? '' : 'disabled'}>Text message${p.phone ? ' (' + esc(p.phone.replace(/.(?=.{4})/g, '•')) + ')' : ' (save a mobile number above first)'}</option><option value="email" ${p.phone ? '' : 'selected'}>Email (${esc(shownEmail(p.email))})</option></select></div>
          <div id="pw-step2" class="hidden">
            <div class="portal-field"><label for="pw-code">6-digit code</label><input id="pw-code" inputmode="numeric" maxlength="6" autocomplete="one-time-code"></div>
            <div class="portal-field"><label for="pw-new">New passcode (8+ characters)</label><input id="pw-new" type="password" autocomplete="new-password"></div>
            <div class="portal-field"><label for="pw-new2">Repeat new passcode</label><input id="pw-new2" type="password" autocomplete="new-password"></div>
          </div>
          <div class="portal-error" id="pw-err" role="alert"></div>
          <div class="toolbar">${isT || Portal.user.role === 'owner' ? '<button class="btn btn-secondary btn-sm" id="em-change">Change my email</button>' : ''}<button class="btn btn-primary btn-sm" id="pw-send">Send me a code</button><button class="btn btn-primary btn-sm hidden" id="pw-save">Change passcode</button>
            <button class="btn btn-secondary btn-sm" id="pw-others">Sign out other devices</button></div>
        </div>
        <div class="card form-card" id="tf-card"><h3>Two-step verification</h3><div class="skeleton"></div></div>
      </div>
    </div>`;
  Avatar.hydrate(el);
  drawTwoFactor(el.querySelector('#tf-card'), p);

  const refreshSelf = data => {                                   // keep the session object + header avatar in step
    Portal.user = { ...Portal.user, name: data.name, has_avatar: data.has_avatar };
    if (isT) { document.getElementById('teacher-name').textContent = data.name; }
    else { document.getElementById('sidebar-name').textContent = data.name; }
    Avatar.paintOwn();
  };

  el.querySelector('#pf-save').onclick = ev => act(ev.target, async () => {
    const g = id => document.getElementById(id).value.trim();
    const body = { name: g('pf-name'), bio: g('pf-bio'), phone: g('pf-phone'), phone_public: document.getElementById('pf-phone-pub').checked };
    if (isT) delete body.name;
    if (isT) Object.assign(body, { cabin: g('pf-cabin'), office_hours: g('pf-hours'), public_contact: g('pf-contact'),
      subjects: g('pf-subjects').split(',').map(x => x.trim()).filter(Boolean) });
    const data = await Api.put('/api/profile/me', body);
    refreshSelf(data); showToast('Profile saved', 'success');
    if (isT) Portal.user.teacher = { ...Portal.user.teacher, department: data.teacher.department, subjects: data.teacher.subjects, public_contact: data.teacher.public_contact };
    renderProfile(el, role);
  }, el.querySelector('#pf-err'));

  el.querySelector('#em-change')?.addEventListener('click', () => {
    openModal(`<h3>Change my email</h3><p class="muted small">We send a 6-digit code to the email you have now. Then enter the code and the new email.</p>
      <div class="portal-field"><label for="em-new">New email</label><input id="em-new" type="email" autocomplete="email" /></div>
      <div class="portal-field"><label for="em-code">Code</label><input id="em-code" inputmode="numeric" maxlength="6" placeholder="6 digits" /></div>
      <div class="portal-error" id="em-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-secondary" id="em-send">Send me a code</button><button class="btn btn-primary" id="em-ok">Change email</button></div>`);
    document.getElementById('em-send').onclick = ev => act(ev.target, async () => { const r = await Api.post('/api/auth/email/request'); showToast(r.message, 'success', 5000); }, document.getElementById('em-err'));
    document.getElementById('em-ok').onclick = ev => act(ev.target, async () => {
      const r = await Api.post('/api/auth/email/confirm', { code: document.getElementById('em-code').value.trim(), new_email: document.getElementById('em-new').value.trim() });
      Portal.user.email = r.email; closeModal(); showToast(r.message, 'success', 5000); renderProfile(el, role);
    }, document.getElementById('em-err'));
  });

  el.querySelector('#pf-photo').onchange = async ev => {
    const f = ev.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append('file', f);
    await act(null, async () => {
      await Api.post('/api/profile/avatar', fd);
      Avatar.bust(p.id); showToast('Photo updated', 'success');
      refreshSelf({ ...p, has_avatar: true }); renderProfile(el, role);
    });
  };
  el.querySelector('#pf-photo-del')?.addEventListener('click', ev => act(ev.target, async () => {
    await Api.del('/api/profile/avatar'); Avatar.bust(p.id); showToast('Photo removed', 'success');
    refreshSelf({ ...p, has_avatar: false }); renderProfile(el, role);
  }));

  el.querySelector('#pw-send').onclick = ev => act(ev.target, async () => {
    const r = await Api.post('/api/auth/passcode/request', { channel: document.getElementById('pw-chan').value }); showToast(r.message, 'success', 5000);
    el.querySelector('#pw-step2').classList.remove('hidden'); el.querySelector('#pw-save').classList.remove('hidden');
    ev.target.textContent = 'Send a new code'; document.getElementById('pw-code').focus();
    ev.target.disabled = true; setTimeout(() => { ev.target.disabled = false; }, (r.resend_after || 45) * 1000);
  }, document.getElementById('pw-err'));
  el.querySelector('#pw-save').onclick = ev => {
    const code = document.getElementById('pw-code').value.trim(), nw = document.getElementById('pw-new').value, err = document.getElementById('pw-err');
    if (!/^\d{6}$/.test(code)) return void (err.textContent = 'Enter the 6-digit code from the text message');
    if (nw !== document.getElementById('pw-new2').value) return void (err.textContent = 'The new passcodes do not match');
    act(ev.target, async () => {
      const r = await Api.post('/api/auth/passcode/confirm', { code, new_password: nw });
      Api.setToken(r.access_token);                               // this device stays signed in; all others are signed out
      showToast('Passcode changed. Other devices were signed out.', 'success');
      ['pw-code', 'pw-new', 'pw-new2'].forEach(i => document.getElementById(i).value = '');
      el.querySelector('#pw-step2').classList.add('hidden'); ev.target.classList.add('hidden');
    }, err);
  };
  el.querySelector('#pw-others').onclick = ev => act(ev.target, async () => {
    const r = await Api.post('/api/profile/logout-others'); Api.setToken(r.access_token);
    showToast('Signed out of all other devices', 'success');
  });
}

/** Two-step sign-in switch: after the password, a code is sent by the chosen way. Turning it on or off needs a code, so a stolen session can't change it. */
async function drawTwoFactor(card, p) {
  let st; try { st = await Api.get('/api/auth/2fa'); } catch (e) { card.innerHTML = `<h3>Two-step verification</h3><p class="portal-error">${esc(e.message)}</p>`; return; }
  const chanSel = id => `<div class="portal-field"><label for="${id}">Send the sign-in code by</label><select id="${id}"><option value="email" ${st.channel === 'email' ? 'selected' : ''}>Email (${esc(shownEmail(p.email))})</option>
    <option value="sms" ${st.channel === 'sms' ? 'selected' : ''} ${st.has_phone ? '' : 'disabled'}>Text message${st.has_phone ? '' : ' (save a mobile number first)'}</option></select></div>`;
  card.innerHTML = `<h3>Two-step verification <span class="chip ${st.enabled ? 'chip-success' : ''}">${st.enabled ? 'On' : 'Off'}</span></h3>
    <p class="muted">${st.enabled ? 'Every sign-in asks for a code after your password, sent by ' + (st.channel === 'sms' ? 'text message' : 'email') + '.' : 'Add a second step: after your password, a code is sent to you and must be entered to sign in.'}</p>
    ${chanSel('tf-chan')}<div id="tf-step2" class="hidden"><div class="portal-field"><label for="tf-code">6-digit code</label><input id="tf-code" inputmode="numeric" maxlength="6" autocomplete="one-time-code"></div></div>
    <div class="portal-error" id="tf-err" role="alert"></div>
    <div class="toolbar"><button class="btn btn-primary btn-sm" id="tf-send">${st.enabled ? 'Change or turn off…' : 'Turn on…'}</button>
      <button class="btn btn-primary btn-sm hidden" id="tf-on">${st.enabled ? 'Save choice' : 'Turn on'}</button>${st.enabled ? '<button class="btn btn-danger btn-sm hidden" id="tf-off">Turn off</button>' : ''}</div>`;
  const $ = id => card.querySelector('#' + id), err = $('tf-err');
  $('tf-send').onclick = ev => act(ev.target, async () => {
    const r = await Api.post('/api/auth/2fa/request', { channel: $('tf-chan').value }); showToast(r.message, 'success', 5000);
    $('tf-step2').classList.remove('hidden'); $('tf-on').classList.remove('hidden'); $('tf-off')?.classList.remove('hidden'); $('tf-code').focus();
    ev.target.disabled = true; setTimeout(() => { ev.target.disabled = false; }, (r.resend_after || 45) * 1000);
  }, err);
  const confirm = enabled => ev => {
    if (!/^\d{6}$/.test($('tf-code').value.trim())) return void (err.textContent = 'Enter the 6-digit code we sent you');
    act(ev.target, async () => { await Api.post('/api/auth/2fa/confirm', { code: $('tf-code').value.trim(), enabled, channel: $('tf-chan').value }); showToast(enabled ? 'Two-step verification is on' : 'Two-step verification is off', 'success'); drawTwoFactor(card, p); }, err);
  };
  $('tf-on').onclick = confirm(true); if ($('tf-off')) $('tf-off').onclick = confirm(false);
}
