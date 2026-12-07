/* ====== ROLE WATCH: a role changed while the person is signed in (made HOD, replaced as HOD, given or left without mentees, moved department)
   The open app notices within seconds, says what changed, rebuilds the menu and moves the person to a page they can still use. */

const RoleWatch = {
  timer: null, busy: false,
  sig: u => JSON.stringify(u.role === 'teacher' ? [u.is_hod, u.hod_of, u.is_mentor, u.is_admin, u.teacher && u.teacher.department]
    : u.role === 'student' ? [u.student && [u.student.branch, u.student.year, u.student.section, u.student.subsection, u.student.semester]] : []),
  start() { this.stop(); this.over = false; this.timer = setInterval(() => this.check(), 15000); },
  stop() { clearInterval(this.timer); this.timer = null; },

  /** Ask the server who the person is now; called on a timer and whenever a page is refused (403). */
  async check() {
    if (this.busy || !Portal.user) return;
    if (!Api.token) return this.ended();                                          // another request already found the session gone
    this.busy = true;
    try {
      let me;
      try { me = await Api.get('/api/auth/me'); }
      catch (e) {
        if (e.status === 401) this.ended();                                        // suspended, deleted, or signed out everywhere
        return;
      }
      const old = Portal.user;
      if (this.sig(me) === this.sig(old)) return;
      Portal.user = { ...old, ...me };
      if (me.role === 'teacher') this.teacherChanged(old, me);
      else if (me.role === 'student') this.studentChanged(old, me);
    } finally { this.busy = false; }
  },

  ended() {
    if (this.over) return;
    this.over = true; this.stop(); Notifs.stop();
    showToast('Your session has ended (signed out, or the account was suspended). Please sign in again.', 'warning', 6000);
    setTimeout(portalLogout, 1800);
  },

  teacherChanged(old, me) {
    const said = [];
    if (me.is_hod && (!old.is_hod || old.hod_of !== me.hod_of)) said.push(`You are now the HOD of ${me.hod_of}. The Department menu is open for you.`);
    if (!me.is_hod && old.is_hod) said.push(`You are no longer the HOD of ${old.hod_of}.`);
    if (me.is_mentor && !old.is_mentor) said.push('You are now a mentor: your mentees are on the Mentor dashboard.');
    if (!me.is_mentor && old.is_mentor) said.push('You no longer have mentees.');
    if (me.is_admin !== old.is_admin) said.push(me.is_admin ? 'College Documents is now open for you.' : 'College Documents is no longer open for you.');
    if (me.teacher && old.teacher && me.teacher.department !== old.teacher.department) said.push(`Your department is now ${me.teacher.department}.`);
    teacherMenu();
    if (!TeacherUI.dashTab || !dashboardTabs().some(t => t[0] === TeacherUI.dashTab)) TeacherUI.dashTab = null;
    const stay = TeacherUI.tab !== 'dashboard' && navFlat(TEACHER_NAV).some(i => i[0] === TeacherUI.tab);
    teacherGo(stay ? TeacherUI.tab : 'dashboard');                                // a page they lost sends them to the dashboard; the dashboard redraws its tabs
    Notifs.refresh(); Notifs.badges();
    if (said.length) showToast(said.join(' '), 'info', 9000);
  },

  studentChanged(old, me) {
    const s = me.student, o = old.student || {};
    const p = DB.get('profile', {});
    DB.set('profile', { ...p, branch: s.branch, year: s.year, roll: s.roll_number, semester: s.semester ? s.semester + ordinal(s.semester) : s.year + ordinal(s.year), section: s.section + (s.subsection ? ` (${s.subsection})` : '') });
    const info = document.getElementById('sidebar-info');
    if (info) info.textContent = `${s.branch} · ${DB.get('profile', {}).semester} Sem`;
    showToast(s.branch !== o.branch ? `You are now in ${s.branch}, year ${s.year} section ${s.section}.` : `Your class is now year ${s.year} section ${s.section}.`, 'info', 9000);
    Notifs.refresh();
  },
};
