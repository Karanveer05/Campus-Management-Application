/* ====== SIDEBAR MENUS (Preskool-style sections) for both panels ====== */

const _svg = body => `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
const NAV_ICONS = {
  grid: _svg('<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>'),
  users: _svg('<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>'),
  user: _svg('<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>'),
  userCheck: _svg('<path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><path d="M17 11l2 2 4-4"/>'),
  cap: _svg('<path d="M22 10L12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 2 9 2 12 0v-5"/>'),
  book: _svg('<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2zM22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'),
  list: _svg('<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>'),
  calendar: _svg('<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>'),
  clipboard: _svg('<path d="M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2"/><rect x="9" y="3" width="6" height="4" rx="1"/>'),
  award: _svg('<circle cx="12" cy="8" r="7"/><path d="M8.21 13.89L7 23l5-3 5 3-1.21-9.12"/>'),
  check: _svg('<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="M22 4L12 14.01l-3-3"/>'),
  leave: _svg('<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18M10 14l4 4M14 14l-4 4"/>'),
  megaphone: _svg('<path d="M3 11v2a1 1 0 0 0 1 1h3l5 4V6L7 10H4a1 1 0 0 0-1 1zM16 8a5 5 0 0 1 0 8"/>'),
  flag: _svg('<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><path d="M4 22v-7"/>'),
  todo: _svg('<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>'),
  layers: _svg('<path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5M2 12l10 5 10-5"/>'),
  edit: _svg('<path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>'),
  activity: _svg('<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>'),
  dollar: _svg('<circle cx="12" cy="12" r="10"/><path d="M12 6v12M9 9h6M9 15h6"/>'),
  video: _svg('<rect x="2" y="6" width="14" height="12" rx="2"/><path d="M22 8l-6 4 6 4z"/>'),
  chat: _svg('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>'),
  dumbbell: _svg('<path d="M6 4v16M18 4v16M2 8h4M18 8h4M2 16h4M18 16h4M6 12h12"/>'),
};

// [section, [[page id, label, icon], ...]]
const STUDENT_NAV = [
  ['Main', [['dashboard', 'Dashboard', 'grid']]],
  ['Applications', [['messages', 'Chat', 'chat'], ['meetings', 'Meetings', 'video']]],
  ['Peoples', [['teachers', 'Teachers', 'users']]],
  ['Academic', [['subject', 'Subject', 'book'], ['syllabus', 'Syllabus', 'list'], ['timetable', 'Time Table', 'calendar'], ['selfstudy', 'Self Study', 'edit'], ['assignments', 'Home Work', 'clipboard'], ['forms', 'Forms & Quizzes', 'list'],
    ['exams', 'Examinations', 'award'], ['attendance', 'Attendance', 'check']]],
  ['Management', [['leaves', 'Leaves', 'leave']]],
  ['Announcements', [['announcements', 'Notice Board', 'megaphone'], ['events', 'Events', 'flag']]],
  ['Personal', [['todo', 'To-Do', 'todo'], ['notes', 'Notes & Files', 'edit'], ['progress', 'Progress', 'activity'],
    ['gym', 'Gym Planner', 'dumbbell'], ['expense', 'Expenses', 'dollar']]],
  ['Account', [['profile', 'My Profile', 'user']]],
];
const TEACHER_NAV = [
  ['Main', [['dashboard', 'Dashboard', 'grid']]],
  ['Applications', [['messages', 'Chat', 'chat'], ['meetings', 'Meetings', 'video']]],
  ['Peoples', [['students', 'Students', 'cap'], ['teachers', 'Teachers', 'users'], ['mentees', 'Mentees', 'userCheck']]],
  ['Academic', [['classes', 'Classes', 'layers'], ['subject', 'Subject', 'book'], ['syllabus', 'Syllabus', 'list'], ['timetable', 'Time Table', 'calendar'], ['studybooks', 'Study Books', 'book'],
    ['assignments', 'Home Work', 'clipboard'], ['forms', 'Forms & Quizzes', 'list'], ['exams', 'Examinations', 'award'], ['attendance', 'Attendance', 'check']]],
  ['Management', [['leaves', 'Leaves', 'leave']]],
  ['Announcements', [['announcements', 'Notice Board', 'megaphone'], ['notices', 'Staff Notices', 'megaphone'], ['deptdocs', 'Department Docs', 'book'], ['events', 'Events', 'flag']]],
  ['Personal', [['todo', 'To-Do', 'todo']]],
  ['Account', [['profile', 'My Profile', 'user']]],
];
const OWNER_NAV = [
  ['Main', [['dashboard', 'Dashboard', 'grid'], ['reports', 'Reports', 'activity']]],
  ['College', [['departments', 'Departments & HODs', 'layers'], ['staff', 'Teachers & HODs', 'users'], ['import', 'Upload staff / student list', 'edit'], ['deptchanges', 'Department changes', 'cap'], ['policies', 'College rules', 'check']]],
  ['Communication', [['notices', 'Notices to staff', 'megaphone'], ['email', 'Email setup', 'chat']]],
  ['Records', [['audit', 'Audit log', 'list'], ['college', 'College details', 'book'], ['backups', 'Backups', 'dollar']]],
  ['Account', [['profile', 'My Profile', 'user']]],
];
const navFlat = spec => spec.flatMap(([, items]) => items);

const Nav = {
  /** Replace the student sidebar menu (server session only; offline demo mode keeps the original menu). */
  renderStudent() {
    const nav = document.querySelector('#sidebar .sidebar-nav');
    if (!nav) return;
    nav.innerHTML = STUDENT_NAV.map(([sec, items]) => `<div class="nav-section">${sec}</div>` + items.map(([id, label, ico]) =>
      `<button class="nav-item" onclick="showPage('${id}')" data-page="${id}">${NAV_ICONS[ico]}<span class="nav-label">${label}</span></button>`).join('')).join('');
  },
  renderOwner(el) {
    el.innerHTML = OWNER_NAV.map(([sec, items]) => `<div class="nav-section">${sec}</div>` + items.map(([id, label, ico]) =>
      `<button class="tab-btn" data-tab="${id}" onclick="ownerGo('${id}')"><span class="nav-ico">${NAV_ICONS[ico]}</span><span class="nav-label">${label}</span></button>`).join('')).join('');
  },
  renderTeacher(el) {
    el.innerHTML = TEACHER_NAV.map(([sec, items]) => `<div class="nav-section">${sec}</div>` + items.map(([id, label, ico]) =>
      `<button class="tab-btn" data-tab="${id}" onclick="teacherGo('${id}')"><span class="nav-ico">${NAV_ICONS[ico]}</span><span class="nav-label">${label}</span></button>`).join('')).join('');
  },
};
