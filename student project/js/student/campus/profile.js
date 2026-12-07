/* ====== STUDENT PANEL: profile + teacher directory ====== */

Object.assign(ServerPages, {
  profile() {
    const el = document.getElementById('page-profile');
    el.innerHTML = pageHero('👤 My Profile', 'Your photo, contact details and password') + '<div class="page-body"><div id="st-pf"></div><div id="st-dc"></div></div>';
    renderProfile(document.getElementById('st-pf'), 'student').then(() => studentDeptChange(document.getElementById('st-dc')));
  },
});
