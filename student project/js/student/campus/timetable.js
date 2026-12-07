/* ====== STUDENT PANEL: timetable ====== */

Object.assign(ServerPages, {
  timetable: () => {
    const el = document.getElementById('page-timetable');
    el.innerHTML = pageHero('Time Table', 'Your weekly classes, saved to your account') + '<div class="page-body" id="st-tt"></div>';
    renderTimetableEditor(document.getElementById('st-tt'), 'student');
  },
});
