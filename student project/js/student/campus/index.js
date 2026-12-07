/* ====== STUDENT PANEL: server-backed pages registry ======
   When a student is signed in to the server, ServerPages[pageId] replaces the matching local-only page
   (core/app.js showPage checks it first). Offline demo mode keeps the original pages in student/pages/. */

const ServerPages = {};

function pageHero(title, sub) {
  const clean = title.replace(/^[^\p{L}\p{N}]+/u, '').trim();
  return pageHead(clean, ['Dashboard', clean]) + (sub ? `<p class="page-sub">${esc(sub)}</p>` : '');
}

/* Student notification bell: server-backed, marks everything read on "clear". */
function installStudentServerHooks() {
  document.body.classList.add('server-session');
  Nav.renderStudent();
  Chat.startBadge();  // reveals the server-only sidebar items (profile, announcements)
  const card = document.querySelector('.sidebar-profile');
  if (card) { card.style.cursor = 'pointer'; card.setAttribute('role', 'button'); card.tabIndex = 0; card.title = 'Open my profile';
    card.onclick = () => showPage('profile'); card.onkeydown = e => { if (e.key === 'Enter') showPage('profile'); }; }
  Avatar.paintOwn();
  QuickNav.init('qs-input', 'qs-list', () => [...document.querySelectorAll('.sidebar .nav-item[data-page]')]
    .map(b => ({ label: b.textContent.trim(), run: () => b.click() })));
  Notifs.start();
  RoleWatch.start();
}
