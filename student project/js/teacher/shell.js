/* ====== TEACHER PANEL: shell (Preskool sidebar menu, routing, init) ====== */

const TeacherUI = { tab: 'dashboard' };

function initTeacherPortal() {
  teacherMenu();
  Notifs.start();
  Chat.startBadge();
  RoleWatch.start();
  teacherGo(TeacherUI.tab);
}

/** The sidebar for the roles the person holds now (HOD, admin); run again when a role changes while they are signed in. */
function teacherMenu() {
  const u = Portal.user, t = u.teacher;
  document.getElementById('teacher-name').textContent = u.name;
  document.getElementById('teacher-meta').textContent = `${t.department} · ID ${t.teacher_id}`;
  const hasAdmin = TEACHER_NAV.findIndex(([n]) => n === 'Administration');          // the Administration menu is only for teachers marked as admin
  if (u.is_admin && hasAdmin < 0) TEACHER_NAV.splice(TEACHER_NAV.length - 1, 0, ['Administration', [['collegedocs', 'College Documents', 'book']]]);
  else if (!u.is_admin && hasAdmin >= 0) TEACHER_NAV.splice(hasAdmin, 1);
  const hasHod = TEACHER_NAV.findIndex(([n]) => n === 'Department (HOD)');           // the HOD's department pages, right under the dashboard
  if (u.is_hod && hasHod < 0) TEACHER_NAV.splice(1, 0, ['Department (HOD)', [['hodteachers', 'Teachers & Mentors', 'userCheck'], ['hodstudents', 'Students & Classes', 'cap'],
    ['hodleaves', 'Leave Approvals', 'leave'], ['hoddeptchange', 'Department Changes', 'layers'], ['hodnotices', 'Notices & Documents', 'megaphone']]]);
  else if (!u.is_hod && hasHod >= 0) TEACHER_NAV.splice(hasHod, 1);
  Nav.renderTeacher(document.getElementById('teacher-tabs'));
  QuickNav.init('t-qs-input', 't-qs-list', () => navFlat(TEACHER_NAV).map(([id, label, ico]) => ({ label, run: () => teacherGo(id) })));
}

const TEACHER_PAGES = {
  dashboard: b => roleDashboard(b),
  hodteachers: b => hodTeachers(b),
  hodstudents: b => hodStudents(b),
  hodleaves: b => hodLeaves(b),
  hoddeptchange: b => hodDeptChange(b),
  hodnotices: b => hodNotices(b),
  deptdocs: b => deptDocs(b),
  students: b => teacherStudents(b),
  teachers: b => renderTeacherDirectory(b),
  mentees: b => teacherMentees(b),
  classes: b => teacherClasses(b),
  subject: b => teacherSubject(b),
  syllabus: b => teacherSyllabus(b),
  timetable: b => renderTimetableEditor(b, 'teacher'),
  studybooks: b => teacherStudyBooks(b),
  collegedocs: b => teacherCollegeDocs(b),
  assignments: b => teacherAssignments(b),
  forms: b => teacherForms(b),
  notices: b => teacherNotices(b),
  exams: b => teacherExams(b),
  attendance: b => teacherAttendance(b),
  leaves: b => teacherLeaves(b),
  announcements: b => teacherAnnouncements(b),
  messages: b => renderChatPage(b, 'teacher'),
  meetings: b => renderMeetingsPage(b, 'teacher'),
  events: b => renderEventsPage(b, 'teacher'),
  todo: b => renderTodoPage(b),
  profile: b => teacherProfile(b),
};

function teacherGo(tab) {
  if (!TEACHER_PAGES[tab] || !navFlat(TEACHER_NAV).some(i => i[0] === tab)) tab = 'dashboard';      // e.g. a HOD page after the person stopped being HOD
  TeacherUI.tab = tab;
  NavHistory.push(tab);
  const item = navFlat(TEACHER_NAV).find(i => i[0] === tab), section = TEACHER_NAV.find(([, items]) => items.some(i => i[0] === tab))[0];
  const label = item[1];
  document.getElementById('teacher-head').innerHTML = tab === 'dashboard' ? pageHead(dashboardTitle(), ['Dashboard', dashboardTitle()])
    : pageHead(label, ['Dashboard', section === 'Main' ? 'Main' : section, label]);
  document.querySelectorAll('#teacher-tabs .tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
  TEACHER_PAGES[tab](document.getElementById('teacher-body'));
  if (['leaves', 'hodleaves', 'hoddeptchange', 'notices', 'dashboard'].includes(tab)) setTimeout(() => Notifs.badges(), 1500);      // a decision or a read changes the counts
  window.scrollTo({ top: 0 });
}
