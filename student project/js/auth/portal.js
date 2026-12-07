/* ====== PORTAL LOGIN / REGISTER + ROLE ROUTING ====== */

const Portal = { user: null, role: 'student', mode: 'login' };

function portalSetRole(role) {
  Portal.role = role;
  document.querySelectorAll('#portal-role-tabs .tab-btn').forEach(b => b.classList.toggle('active', b.dataset.role === role));
  const isReg = Portal.mode === 'register';
  document.getElementById('portal-sub').textContent =
    `${isReg ? 'Create' : 'Sign in to'} ${isReg ? 'a' : 'your'} ${role} account`;
  // students and teachers sign in the same way: the ID the owner gave them (URN / staff ID) or their email, and the temporary password from the owner's list
  document.getElementById('pl-email').placeholder = role === 'teacher' ? 'your staff ID (e.g. CSE-001) or email' : role === 'owner' ? 'owner email' : 'your URN (e.g. 2302000) or email';
  document.getElementById('pl-email-label').textContent = role === 'teacher' ? 'Staff ID or email' : role === 'owner' ? 'Email' : 'URN or email';
  if (Portal.mode === 'register') return portalSetMode('login');       // nobody makes their own account: the owner creates them with a temporary password
  document.getElementById('portal-error').textContent = '';
  document.getElementById('portal-student-fields').classList.toggle('hidden', role !== 'student' || Portal.mode !== 'register');
  document.getElementById('portal-teacher-fields').classList.toggle('hidden', role !== 'teacher' || Portal.mode !== 'register');
  if (role === 'student' && Portal.mode === 'register') { portalSemesterOptions(); if (typeof portalLoadClasses === 'function') portalLoadClasses(); }
}

function portalSetMode(mode) {
  Portal.mode = mode;
  const reg = mode === 'register';
  document.getElementById('portal-name-row').classList.toggle('hidden', !reg);
  document.getElementById('portal-phone-row').classList.toggle('hidden', !reg);
  document.getElementById('portal-forgot').classList.toggle('hidden', reg);
  document.getElementById('portal-submit').textContent = reg ? 'Create account' : 'Sign in';
  portalSetRole(Portal.role);
}

/** Semester choices follow the year: 3rd year is semester 5 or 6. The one running now (July to December is the odd one) is picked first. */
function portalSemesterOptions() {
  const yr = parseInt(document.getElementById('ps-year')?.value, 10), sel = document.getElementById('ps-semester');
  if (!yr || !sel) return;
  const odd = new Date().getMonth() >= 6, now = odd ? 2 * yr - 1 : 2 * yr;
  sel.innerHTML = [2 * yr - 1, 2 * yr].map(n => `<option value="${n}" ${n === now ? 'selected' : ''}>Semester ${n}</option>`).join('');
}
document.addEventListener('change', e => { if (e.target.id === 'ps-year') portalSemesterOptions(); });

const pv = id => document.getElementById(id).value.trim();

/** What is still missing on the sign-in / sign-up form: [field id, what to tell the person]. Everything at once, so nobody fixes one thing and meets the next. */
function portalProblems() {
  const p = [], need = (id, text) => p.push([id, text]);
  if (Portal.mode === 'login') {
    if (!pv('pl-email')) need('pl-email', Portal.role === 'teacher' ? 'your staff ID or email' : 'your email');
    if (!document.getElementById('pl-password').value) need('pl-password', 'your password');
    return p;
  }
  if (pv('pl-name').length < 2) need('pl-name', 'your full name');
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(pv('pl-email'))) need('pl-email', 'a real email address, like name@college.edu');
  if (!pv('pl-phone')) need('pl-phone', 'your mobile number (reset codes are texted to it)');
  if (document.getElementById('pl-password').value.length < 8) need('pl-password', 'a password of at least 8 characters');
  if (Portal.role === 'student') {
    if (!pv('ps-crn')) need('ps-crn', 'your CRN');
    if (!pv('ps-urn')) need('ps-urn', 'your URN');
    if (!pv('ps-section')) need('ps-section', 'your section');
  } else {
    if (!pv('pt-id')) need('pt-id', 'your staff ID');
    if (!pv('pt-dept')) need('pt-dept', 'your department');
    if (!pv('pt-invite')) need('pt-invite', 'the invite code from your college');
  }
  return p;
}

/** "Too many wrong passwords": the Sign in button stays off, counting down, until the pause the server named is over (also after a reload).
 *  Typing a different account turns it back on: the pause belongs to the account that was tried. */
const SignInPause = {
  until: 0, who: '', timer: null,
  load() { try { const s = JSON.parse(sessionStorage.getItem('signin_pause') || 'null'); if (s && s.until > Date.now()) Object.assign(this, s); } catch (e) { } },
  start(minutes, who) {
    this.until = Date.now() + Math.max(1, minutes) * 60000; this.who = who;
    try { sessionStorage.setItem('signin_pause', JSON.stringify({ until: this.until, who })); } catch (e) { }
    this.tick();
  },
  active() { const id = document.getElementById('pl-email'); return Portal.mode === 'login' && Date.now() < this.until && !!id && id.value.trim().toLowerCase() === this.who; },
  tick() {
    const btn = document.getElementById('portal-submit'); if (!btn) return;
    clearInterval(this.timer);
    if (!this.active()) {
      if (btn.dataset.paused) { btn.disabled = false; btn.textContent = btn.dataset.paused; delete btn.dataset.paused; }
      if (Date.now() >= this.until) { try { sessionStorage.removeItem('signin_pause'); } catch (e) { } }
      return;
    }
    if (!btn.dataset.paused) btn.dataset.paused = btn.textContent;
    const show = () => {
      if (!this.active()) return this.tick();
      const s = Math.ceil((this.until - Date.now()) / 1000);
      btn.disabled = true; btn.textContent = `Try again in ${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
    };
    show(); this.timer = setInterval(show, 1000);
  },
};
SignInPause.load();
document.addEventListener('input', e => { if (e.target.id === 'pl-email') SignInPause.tick(); });

async function portalSubmit() {
  const btn = document.getElementById('portal-submit');
  if (SignInPause.active()) return;
  const errBox = document.getElementById('portal-error');
  errBox.textContent = '';
  document.querySelectorAll('#portal-auth-screen [aria-invalid]').forEach(i => i.removeAttribute('aria-invalid'));
  const missing = portalProblems();
  if (missing.length) {                                                          // nothing is sent until the form is complete; all gaps are named at once
    missing.forEach(([id]) => document.getElementById(id)?.setAttribute('aria-invalid', 'true'));
    errBox.textContent = `Please add: ${missing.map(([, t]) => t).join('; ')}.`;
    document.getElementById(missing[0][0])?.focus();
    return;
  }
  btn.disabled = true;
  try {
    let res;
    if (Portal.mode === 'login') {
      res = await Api.post('/api/auth/login', { email: pv('pl-email'), password: document.getElementById('pl-password').value });
      if (res.two_step) return twoStepModal(res);
      if (res.user.role !== Portal.role) {
        Api.setToken(null);
        throw new ApiError(403, `This is a ${res.user.role} account. Switch to the ${res.user.role} tab to sign in.`);
      }
    } else if (Portal.role === 'student') {
      res = await Api.post('/api/auth/register/student', {
        name: pv('pl-name'), email: pv('pl-email'), phone: pv('pl-phone'), password: document.getElementById('pl-password').value,
        crn: pv('ps-crn') || null, urn: pv('ps-urn') || null,
        year: parseInt(pv('ps-year'), 10) || 0, branch: pv('ps-branch'), section: pv('ps-section'),
        subsection: pv('ps-subsection') || null, semester: parseInt(pv('ps-semester'), 10) || null,
      });
    } else {
      res = await Api.post('/api/auth/register/teacher', {
        name: pv('pl-name'), email: pv('pl-email'), phone: pv('pl-phone'), password: document.getElementById('pl-password').value,
        teacher_id: pv('pt-id'), department: pv('pt-dept'),
        subjects: pv('pt-subjects').split(',').map(s => s.trim()).filter(Boolean),
        public_contact: pv('pt-contact') || null, invite_code: pv('pt-invite'),
      });
    }
    if (Portal.mode === 'register' && Portal.role === 'student') {
      Api.setToken(res.access_token, keepSignedIn());
      btn.textContent = 'Getting your timetable and syllabus…';
      errBox.innerHTML = '<span class="muted">Reading the college website for your class. This usually takes under a minute, and up to two minutes the first time for a department, please wait.</span>';
      try { Portal.firstSync = await Api.post('/api/college/me/sync'); }
      catch (e) { Portal.firstSync = { state: 'error', message: e.message + ' You can try again from the Time Table page.' }; }
      errBox.textContent = '';
    }
    finishSignIn(res);
    if (Portal.firstSync) afterFirstSync(Portal.firstSync);
  } catch (e) {
    errBox.textContent = e.message;
    if (e.status === 429 && Portal.mode === 'login') SignInPause.start(+(/(\d+)\s*minute/.exec(e.message) || [0, 10])[1], pv('pl-email').toLowerCase());
  } finally {
    btn.disabled = SignInPause.active();
  }
}

function afterFirstSync(r) {
  Portal.firstSync = null;
  setTimeout(() => {
    showPage('timetable');
    if (r.state === 'ok') showToast(r.message + ' Your syllabus is on the Syllabus page.', 'success', 9000);
    else showToast(r.message + (r.state === 'no_class' ? ' Use "Upload timetable" on this page.' : ''), r.state === 'no_class' ? 'info' : 'error', 14000);
  }, 1200);
}

function finishSignIn(res) {
  if (res.user.role !== Portal.role) {
    Api.setToken(null);
    throw new ApiError(403, `This is a ${res.user.role} account. Switch to the ${res.user.role} tab to sign in.`);
  }
  Api.setToken(res.access_token, keepSignedIn());
  enterPortal(res.user);
}

/** The "Keep me signed in on this device" box on the sign-in page (off unless ticked). */
function keepSignedIn() { const b = document.getElementById('pl-remember'); return !!(b && b.checked); }

function enterPortal(user) {
  Portal.user = user;
  DB.scope = `u${user.id}_`;
  if (new URLSearchParams(location.search).get('meet')) setTimeout(() => typeof openMeetingFromLink === 'function' && openMeetingFromLink(), 1500);
  closeSidebar();
  const startTab = NavHistory.start();
  if (startTab) { if (user.role === 'teacher') TeacherUI.tab = startTab; else if (user.role === 'owner') OwnerUI.tab = startTab; }
  if (user.role === 'owner') {
    showScreen('owner-screen');
    initOwnerPortal();
  } else if (user.role === 'teacher') {
    showScreen('teacher-screen');
    initTeacherPortal();
    Avatar.paintOwn();
  } else {
    // Hand the server profile to the existing student app, which reads it from DB 'profile'.
    const s = user.student;
    DB.set('profile', {
      ...(DB.get('profile', {})), name: user.name, email: user.email, roll: s.roll_number,
      branch: s.branch, semester: s.semester ? s.semester + ordinal(s.semester) : s.year + ordinal(s.year), section: s.section + (s.subsection ? ` (${s.subsection})` : ''),
      crn: s.crn, urn: s.urn, year: s.year,
    });
    DB.set('logged_in', true);
    showApp();
    installStudentServerHooks();
    if (startTab && startTab !== 'dashboard' && document.getElementById('page-' + startTab) && navFlat(STUDENT_NAV).some(i => i[0] === startTab)) showPage(startTab);
  }
  if (user.must_change_password) setTimeout(forcePasswordChange, 400);
}

/** A temporary password made by the owner: the person must choose their own before doing anything else. */
function forcePasswordChange() {
  window.__lockModal = false;
  openModal(`<h3>Choose your own password</h3><p class="muted small">You signed in with a temporary password made by the college. Set a password only you know (8 or more characters). You cannot use the app until you do.</p>
    <div class="portal-field"><label for="fp-cur">Temporary password</label><input id="fp-cur" type="password" autocomplete="current-password" /></div>
    <div class="portal-field"><label for="fp-new">New password</label><input id="fp-new" type="password" autocomplete="new-password" /></div>
    <div class="portal-field"><label for="fp-new2">Repeat new password</label><input id="fp-new2" type="password" autocomplete="new-password" /></div>
    <div class="portal-error" id="fp-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="portalLogout()">Sign out</button><button class="btn btn-primary" id="fp-ok">Set my password</button></div>`);
  window.__lockModal = true;
  document.getElementById('fp-ok').onclick = ev => act(ev.target, async () => {
    const nw = document.getElementById('fp-new').value;
    if (nw !== document.getElementById('fp-new2').value) throw new Error('The new passwords do not match.');
    const r = await Api.post('/api/auth/first-password', { current_password: document.getElementById('fp-cur').value, new_password: nw });
    Api.setToken(r.access_token); Portal.user.must_change_password = false; window.__lockModal = false; closeModal(); showToast('Your password is set. Welcome!', 'success', 4000);
  }, document.getElementById('fp-err'));
}

function ordinal(n) { return ['th', 'st', 'nd', 'rd'][(n % 100 >= 11 && n % 100 <= 13) ? 0 : Math.min(n % 10, 4) % 4] || 'th'; }

// Called after the splash screen: restore a valid server session, or show the role login.
async function portalBoot() {
  const demo = new URLSearchParams(location.search).get('demo');
  if (demo) {                                                                      // the demo copy only: /?demo=CSE-002 opens a tab already signed in as that person
    history.replaceState(null, '', location.pathname + '?login');
    try { Api.setToken((await Api.post('/api/demo/login', { id: demo })).access_token, false); } catch (e) { /* not the demo server: the normal sign-in page */ }
  }
  if (!Api.token) return showScreen('portal-auth-screen');
  try {
    enterPortal(await Api.get('/api/auth/me'));
  } catch (e) {
    Api.setToken(null);
    showScreen('portal-auth-screen');
    if (e.status !== 401) document.getElementById('portal-error').textContent = e.message;
  }
}

/** Sign in as someone else without leaving: each tab keeps its own sign-in, and /?login always starts at the sign-in page. */
function openOtherAccount() { window.open(location.pathname + '?login', '_blank', 'noopener'); }          // noopener: the new tab gets none of this tab's stored data

async function portalLogout() {
  Notifs.stop();
  RoleWatch.stop();
  document.body.classList.remove('server-session');
  closeSidebar();  // otherwise the mobile overlay keeps covering the login screen
  try { await Api.post('/api/auth/logout'); } catch (e) { /* token may already be invalid */ }
  Api.setToken(null);
  Portal.user = null;
  DB.remove('logged_in');
  location.replace(location.pathname + '?login');  // the sign-in page (not another tab's person); also restores the original menu and clears all in-memory state
}

function portalUseDemoMode() {
  showScreen(DB.get('logged_in') && DB.get('profile') ? 'app-screen' : 'auth-screen');
  if (DB.get('logged_in') && DB.get('profile')) showApp();
}

// ====== FORGOT PASSCODE: a code is texted to the saved mobile number; resetting signs out every device ======
function startResendTimer(btn, seconds) {
  clearInterval(btn._t); let left = seconds; btn.disabled = true;
  const tick = () => { btn.textContent = left > 0 ? `Resend code in ${left}s` : 'Resend code'; btn.disabled = left > 0; if (left-- <= 0) clearInterval(btn._t); };
  tick(); btn._t = setInterval(tick, 1000);
}
function forgotModal() {
  openModal(`<h3>Forgot passcode</h3><p class="muted">Enter your account email. We send a 6-digit code. You choose whether it comes by text message or email.</p>
    <div class="portal-field"><label for="fg-email">Email</label><input id="fg-email" type="email" autocomplete="username" value="${esc(document.getElementById('pl-email').value.trim())}"></div>
    <fieldset class="chan"><legend>Send the code by</legend><label class="check"><input type="radio" name="fg-chan" value="sms" checked> Text message (to my saved mobile number)</label>
      <label class="check"><input type="radio" name="fg-chan" value="email"> Email (to my account email)</label></fieldset>
    <div id="fg-step2" class="hidden"><p class="muted" id="fg-note"></p>
      <div class="portal-field"><label for="fg-code">6-digit code</label><input id="fg-code" inputmode="numeric" maxlength="6" autocomplete="one-time-code"></div>
      <div class="portal-field"><label for="fg-new">New passcode (8+ characters)</label><input id="fg-new" type="password" autocomplete="new-password"></div>
      <div class="portal-field"><label for="fg-new2">Repeat new passcode</label><input id="fg-new2" type="password" autocomplete="new-password"></div>
      <p class="muted small">Changing it signs you out of every device.</p></div>
    <div class="portal-error" id="fg-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-secondary hidden" id="fg-resend"></button><button class="btn btn-primary" id="fg-go">Send code</button></div>`);
  const $ = id => document.getElementById(id), err = $('fg-err'); let sent = false;
  const send = async btn => {
    if (!$('fg-email').value.trim()) return void (err.textContent = 'Enter your email');
    const r = await Api.post('/api/auth/forgot', { email: $('fg-email').value.trim(), channel: document.querySelector('input[name=fg-chan]:checked').value });
    sent = true; $('fg-step2').classList.remove('hidden'); $('fg-note').textContent = r.message; $('fg-go').textContent = 'Change passcode'; $('fg-email').readOnly = true;
    document.querySelectorAll('input[name=fg-chan]').forEach(r => r.disabled = true); $('fg-resend').classList.remove('hidden'); startResendTimer($('fg-resend'), r.resend_after || 45); $('fg-code').focus();
  };
  $('fg-resend').onclick = ev => act(ev.target, async () => { await send(); showToast('New code requested', 'success'); }, err);
  $('fg-go').onclick = ev => {
    err.textContent = '';
    if (!sent) return act(ev.target, () => send(), err);
    if (!/^\d{6}$/.test($('fg-code').value.trim())) return void (err.textContent = 'Enter the 6-digit code from the text message');
    if ($('fg-new').value !== $('fg-new2').value) return void (err.textContent = 'The new passcodes do not match');
    act(ev.target, async () => {
      await Api.post('/api/auth/reset', { email: $('fg-email').value.trim(), code: $('fg-code').value.trim(), new_password: $('fg-new').value });
      closeModal(); document.getElementById('pl-password').value = ''; showToast('Passcode changed. You were signed out of all devices. Sign in with the new one.', 'success', 7000);
    }, err);
  };
}

// ====== TWO-STEP SIGN-IN: the password was right, now enter the code that was sent ======
function twoStepModal(first) {
  const challenge = first.challenge;
  openModal(`<h3>Two-step verification</h3><p class="muted" id="ts-note">${esc(first.message)}</p>
    <div class="portal-field"><label for="ts-code">6-digit code</label><input id="ts-code" inputmode="numeric" maxlength="6" autocomplete="one-time-code"></div>
    <div class="portal-error" id="ts-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-secondary" id="ts-resend"></button><button class="btn btn-primary" id="ts-go">Verify</button></div>`);
  const $ = id => document.getElementById(id), err = $('ts-err');
  startResendTimer($('ts-resend'), 45); $('ts-code').focus();
  $('ts-code').onkeydown = e => { if (e.key === 'Enter') $('ts-go').click(); };
  $('ts-resend').onclick = ev => act(ev.target, async () => { const r = await Api.post('/api/auth/login/resend', { challenge }); $('ts-note').textContent = r.message; startResendTimer(ev.target, r.resend_after || 45); }, err);
  $('ts-go').onclick = ev => {
    if (!/^\d{6}$/.test($('ts-code').value.trim())) return void (err.textContent = 'Enter the 6-digit code');
    act(ev.target, async () => {
      const res = await Api.post('/api/auth/login/verify', { challenge, code: $('ts-code').value.trim() });
      closeModal(); finishSignIn(res);
    }, err);
  };
}
