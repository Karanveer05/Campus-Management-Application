/* ====== STUDENT PANEL: pages that reuse the shared builders (Teachers, To-Do, Events) ====== */

const wrapPage = (id, title, crumbs, build) => {
  const el = document.getElementById('page-' + id);
  el.innerHTML = pageHead(title, ['Dashboard', ...crumbs, title]) + '<div id="wrap-' + id + '"></div>';
  build(document.getElementById('wrap-' + id));
};

Object.assign(ServerPages, {
  teachers: () => wrapPage('teachers', 'Teachers', ['Peoples'], renderTeacherDirectory),
  todo: () => wrapPage('todo', 'To-Do', ['Personal'], renderTodoPage),
  meetings: () => wrapPage('meetings', 'Meetings', ['Applications'], el => renderMeetingsPage(el, 'student')),
  messages: () => wrapPage('messages', 'Chat', ['Applications'], el => renderChatPage(el, 'student')),
  events: () => wrapPage('events', 'Events', ['Announcements'], el => renderEventsPage(el, 'student')),
});
