/* ============================================
   SMART STUDENT LIFE PLANNER — MAIN APP JS
   ============================================ */

// ====== STATE ======
const App = {
  currentPage: 'dashboard',
  currentMood: { emoji: '😊', label: 'Normal' },
  notifications: [],
  sidebarOpen: false,
};

// ====== DATA STORAGE ======
const DB = {
  // While someone is signed in to the server, the saved profile is kept per person, so two students signed in in two tabs do not overwrite each other.
  scope: '', SCOPED: new Set(['profile']),
  _k(key) { return 'sslp_' + (this.scope && this.SCOPED.has(key) ? this.scope : '') + key; },
  get(key, def = null) {
    try { const v = localStorage.getItem(this._k(key)); return v ? JSON.parse(v) : def; }
    catch(e) { return def; }
  },
  set(key, val) {
    try { localStorage.setItem(this._k(key), JSON.stringify(val)); } catch(e) {}
  },
  remove(key) { try { localStorage.removeItem(this._k(key)); } catch(e) {} }
};

// ====== INIT ======
// Screens are loaded from views/*.html first (see core/loader.js), then the splash starts.
Views.ready.then(initSplash);

function initSplash() {
  const particles = document.getElementById('splash-particles');
  for (let i = 0; i < 15; i++) {
    const p = document.createElement('div');
    p.className = 'particle';
    const size = Math.random() * 10 + 4;
    p.style.cssText = `width:${size}px;height:${size}px;left:${Math.random()*100}%;animation-duration:${Math.random()*8+6}s;animation-delay:${Math.random()*4}s;opacity:${Math.random()*0.2+0.05}`;
    particles.appendChild(p);
  }

  const messages = ['Initializing...', 'Loading your schedule...', 'Setting up planner...', 'Almost ready...', 'Welcome! 🎓'];
  let msgIdx = 0, progress = 0;
  const loaderFill = document.getElementById('loader-fill');
  const loaderText = document.getElementById('loader-text');

  const interval = setInterval(() => {
    progress += Math.random() * 25 + 10;
    if (progress > 100) progress = 100;
    loaderFill.style.width = progress + '%';
    if (msgIdx < messages.length - 1 && progress > msgIdx * 25) {
      loaderText.textContent = messages[++msgIdx];
    }
    if (progress >= 100) {
      clearInterval(interval);
      setTimeout(afterSplash, 600);
    }
  }, 400);
}

function afterSplash() {
  document.getElementById('splash-screen').classList.add('hidden');
  // Server-backed, role-based login is the default entry. The legacy OTP flow stays reachable
  // through "Use offline demo mode" so existing localStorage-only data keeps working.
  portalBoot();
}

function showScreen(id) {
  document.querySelectorAll('.screen').forEach(s => {
    s.classList.remove('active');
    s.classList.add('hidden');
  });
  const el = document.getElementById(id);
  el.classList.remove('hidden');
  el.classList.add('active');
}

function showApp() {
  showScreen('app-screen');
  initApp();
}

function initApp() {
  const profile = DB.get('profile', {});
  document.getElementById('sidebar-name').textContent = profile.name || 'Student';
  document.getElementById('sidebar-info').textContent = `${profile.branch || 'CS'} · ${profile.semester || '6th'} Sem`;

  initNotifications();
  showPage('dashboard');
}

// ====== PAGE NAVIGATION ======
function showPage(pageId) {
  document.querySelectorAll('.page').forEach(p => {
    p.classList.remove('active'); p.classList.add('hidden');
  });
  const page = document.getElementById('page-' + pageId);
  if (!page) return;
  page.classList.remove('hidden'); page.classList.add('active');

  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  const navBtn = document.querySelector(`.nav-item[data-page="${pageId}"]`);
  if (navBtn) navBtn.classList.add('active');

  const titles = {
    dashboard: 'Dashboard', timetable: 'Class Timetable', schedule: 'Daily Schedule',
    syllabus: 'Syllabus Manager', exams: 'Exam Planner', attendance: 'Attendance Tracker',
    assignments: 'Assignments', notes: 'Notes & Files', todo: 'To-Do List',
    gym: 'Gym Planner', forms: 'Forms & Quizzes', events: 'Events & Activities', progress: 'Study Progress',
    expense: 'Expense Tracker', teachers: 'Teacher Info', group: 'Group Study', announcements: 'Notice Board', profile: 'My Profile', subject: 'Subject', selfstudy: 'Self Study', leaves: 'Leaves', messages: 'Chat', meetings: 'Meetings'
  };
  document.getElementById('topbar-title').textContent = titles[pageId] || pageId;
  App.currentPage = pageId;
  if (typeof NavHistory !== 'undefined') NavHistory.push(pageId);

  // Close sidebar on mobile
  if (window.innerWidth < 900) closeSidebar();

  // Render pages dynamically
  const renderers = {
    dashboard: renderDashboard,
    timetable: renderTimetable,
    schedule: renderSchedule,
    syllabus: renderSyllabus,
    exams: renderExams,
    attendance: renderAttendance,
    assignments: renderAssignments,
    notes: renderNotes,
    todo: renderTodo,
    gym: renderGym,
    events: renderEvents,
    progress: renderProgress,
    expense: renderExpense,
    teachers: renderTeachers,
    group: renderGroup
  };
  // Server-signed-in students get the server-backed version of a page when one exists.
  if (Api.token && typeof ServerPages !== 'undefined' && ServerPages[pageId]) { App.navigating = true; try { ServerPages[pageId](); } finally { App.navigating = false; } }   // a new page: from the top
  else if (renderers[pageId]) renderers[pageId]();
}

// ====== SIDEBAR ======
function toggleSidebar() {
  App.sidebarOpen = !App.sidebarOpen;
  const sb = document.getElementById('sidebar');
  const ov = document.getElementById('sidebar-overlay');
  if (App.sidebarOpen) {
    sb.classList.add('open');
    ov.classList.remove('hidden');
  } else {
    sb.classList.remove('open');
    ov.classList.add('hidden');
  }
  document.getElementById('menu-btn')?.setAttribute('aria-expanded', String(App.sidebarOpen));
}
function closeSidebar() {
  App.sidebarOpen = false;
  document.getElementById('sidebar').classList.remove('open');
  document.getElementById('sidebar-overlay').classList.add('hidden');
  document.getElementById('menu-btn')?.setAttribute('aria-expanded', 'false');
}

// ====== MOOD ======
function toggleMoodPicker() {
  document.getElementById('mood-picker').classList.toggle('hidden');
}
function setMood(emoji, label) {
  App.currentMood = { emoji, label };
  document.getElementById('mood-btn').textContent = emoji;
  document.getElementById('mood-picker').classList.add('hidden');
  const moodMessages = {
    Tired: '😴 You seem tired today. Schedule lighter tasks and take short breaks.',
    Normal: '😊 You are in normal mode. Stick to your full schedule!',
    Focused: '🎯 You are focused! Great time for hard topics and deep study.',
    Stressed: '😰 Take a short walk first. Then tackle easiest tasks to build momentum.'
  };
  showToast(moodMessages[label], 'info', 4000);
  if (App.currentPage === 'dashboard') renderDashboard();
}

// ====== NOTIFICATIONS ======
function initNotifications() {
  App.notifications = Api.token ? [] : DB.get('notifications', [
    { id: 1, icon: '⏰', text: 'OS class starts in 15 minutes', time: 'Just now', read: false },
    { id: 2, icon: '📝', text: 'DBMS assignment due tomorrow!', time: '1h ago', read: false },
    { id: 3, icon: '📊', text: 'DBMS attendance dropped to 72%', time: '2h ago', read: false },
  ]);
  updateBadge();
  renderNotifications();
}

function toggleNotifications() {
  document.getElementById('notif-panel').classList.toggle('hidden');
}
/** "Read all": every notification is marked read (they stay in the list, no longer bold; the red count goes away). */
async function readAllNotifications() {
  if (typeof Portal !== 'undefined' && Portal.user) { await Notifs.readAll(); showToast('All marked as read', 'success', 2000); return; }
  App.notifications.forEach(n => n.read = true); DB.set('notifications', App.notifications); renderNotifications(); updateBadge();
}
/** "Clear all": the notifications are deleted, after a yes. */
async function clearNotifications() {
  if (!App.notifications.length && !(typeof Notifs !== 'undefined' && Notifs.items.length)) return;
  if (!(await uiConfirm('Delete all your notifications? This cannot be undone.', { ok: 'Clear all' }))) return;
  if (typeof Portal !== 'undefined' && Portal.user) { await Notifs.clearAll(); showToast('Notifications cleared', 'success', 2000); return; }
  App.notifications = [];
  DB.set('notifications', []);
  renderNotifications(); updateBadge();
  document.getElementById('notif-panel').classList.add('hidden');
}
function updateBadge() {
  const unread = App.notifications.filter(n => !n.read).length;
  const badge = document.getElementById('notif-badge');
  badge.textContent = unread;
  badge.style.display = unread > 0 ? 'flex' : 'none';
}
function renderNotifications() {
  const list = document.getElementById('notif-list');
  if (!App.notifications.length) {
    list.innerHTML = '<div class="empty-state" style="padding:24px"><div class="empty-icon">🔔</div><h3>No notifications</h3></div>';
    return;
  }
  list.innerHTML = App.notifications.map(n => `
    <div class="notif-item ${n.read ? '' : 'unread'} ${n.link ? 'go' : ''}" ${n.link ? `onclick="Notifs.go(${n.id})" role="button" tabindex="0"` : ''}>
      <div class="notif-icon">${n.icon}</div>
      <div class="notif-text">
        <p>${n.text}</p>
        <span>${n.time}</span>
      </div>
    </div>
  `).join('');
}
function addNotification(icon, text) {
  App.notifications.unshift({ id: Date.now(), icon, text, time: 'Just now', read: false });
  DB.set('notifications', App.notifications);
  updateBadge(); renderNotifications();
}

// ====== TOAST ======
function showToast(message, type = 'info', duration = 3000) {
  const container = document.getElementById('toast-container');
  if (!container.getAttribute('aria-live')) { container.setAttribute('role', 'status'); container.setAttribute('aria-live', 'polite'); }
  const icons = { success: '✅', error: '❌', info: 'ℹ️', warning: '⚠️' };
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  if (type === 'error') toast.setAttribute('role', 'alert');
  toast.innerHTML = `<span aria-hidden="true">${icons[type] || 'ℹ️'}</span><span class="toast-msg"></span><button type="button" class="toast-x" aria-label="Dismiss">✕</button>`;
  toast.querySelector('.toast-msg').textContent = message;                    // text, never markup: a server message can carry what someone typed
  while (container.children.length >= 4) container.firstElementChild.remove(); // a burst of messages never covers the screen
  container.appendChild(toast);
  const hide = () => { toast.style.opacity = '0'; toast.style.transform = 'translateX(60px)'; toast.style.transition = 'all 0.3s ease'; setTimeout(() => toast.remove(), 300); };
  toast.querySelector('.toast-x').onclick = hide;
  setTimeout(hide, type === 'error' ? Math.max(duration, 6000) : duration);   // errors stay long enough to read
}

// ====== MODAL ======
function openModal(content) {
  document.getElementById('modal-box').innerHTML = content;
  document.getElementById('modal-container').classList.remove('hidden');
}
function closeModal() {
  if (window.__lockModal) return;                       // a form that must be completed (the first password change) cannot be dismissed
  document.getElementById('modal-container').classList.add('hidden');
  document.getElementById('modal-box').innerHTML = '';
}

// ====== LOGOUT ======
async function logout() {
  if (!(await uiConfirm('Sign out of Campus?', { ok: 'Sign out', danger: false }))) return;
  DB.remove('logged_in');
  closeSidebar();
  if (Api.token) { portalLogout(); return; }
  showScreen('portal-auth-screen');
  showToast('Logged out successfully', 'info');
}

// ====== UTILS ======
function genId() { return Date.now().toString(36) + Math.random().toString(36).substr(2); }
function formatDate(d) {
  if (!d) return '';
  const dt = new Date(d);
  return dt.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}
function daysLeft(dateStr) {
  if (!dateStr) return null;
  const diff = new Date(dateStr) - new Date();
  return Math.ceil(diff / (1000 * 60 * 60 * 24));
}
function getTodayName() {
  return ['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'][new Date().getDay()];
}
function previewAvatar(input) {
  if (!input.files || !input.files[0]) return;
  const reader = new FileReader();
  reader.onload = e => {
    const preview = document.getElementById('avatar-preview');
    preview.innerHTML = `<img src="${e.target.result}" style="width:100%;height:100%;object-fit:cover;border-radius:50%"/>`;
    DB.set('avatar', e.target.result);
  };
  reader.readAsDataURL(input.files[0]);
}
function saveProfile() {
  const name = document.getElementById('p-name').value.trim();
  if (!name) { showToast('Please enter your full name', 'error'); return; }
  const profile = {
    name, roll: document.getElementById('p-roll').value,
    college: document.getElementById('p-college').value,
    branch: document.getElementById('p-branch').value,
    semester: document.getElementById('p-sem').value,
    section: document.getElementById('p-section').value,
    email: document.getElementById('p-email').value,
    accom: document.getElementById('p-accom').value,
    target: document.getElementById('p-target').value,
  };
  DB.set('profile', profile);
  DB.set('logged_in', true);
  showToast('Profile saved! Welcome, ' + name + '! 🎉', 'success');
  setTimeout(showApp, 500);
}

// Close dropdowns on outside click (elements may be absent on some screens)
document.addEventListener('click', e => {
  const mood = document.getElementById('mood-picker');
  if (mood && !e.target.closest('.mood-selector')) mood.classList.add('hidden');
  const panel = document.getElementById('notif-panel');
  if (panel && !e.target.closest('.notification-bell') && !e.target.closest('.notif-panel')) {
    panel.classList.add('hidden');
  }
});

