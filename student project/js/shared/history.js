/* ====== BROWSER HISTORY: every page change is a step the browser's Back and Forward buttons can take (and a phone's Back button no longer closes the app);
   the page is kept in the address (#leaves), so a refresh opens the same page again. */

const NavHistory = {
  restoring: false,
  /** Called by showPage / teacherGo / ownerGo after a page is shown. */
  push(tab) {
    if (this.restoring || !Portal.user || !tab) return;
    const url = location.pathname + location.search.replace(/[?&]login\b/, '').replace(/^&/, '?') + '#' + tab;
    if (location.hash.slice(1) === tab) history.replaceState({ tab }, '', url);
    else history.pushState({ tab }, '', url);
  },
  /** The page in the address when the app starts (only if this person has it). */
  start() { return decodeURIComponent(location.hash.slice(1)) || null; },
  go(tab) {
    const role = Portal.user && Portal.user.role;
    this.restoring = true;
    try {
      if (role === 'teacher' && typeof teacherGo === 'function') teacherGo(tab);
      else if (role === 'owner' && typeof ownerGo === 'function') ownerGo(tab);
      else if (role === 'student') showPage(tab);
    } finally { this.restoring = false; }
  },
};

window.addEventListener('popstate', e => {
  const tab = (e.state && e.state.tab) || NavHistory.start();
  if (!tab || !Portal.user) return;
  const modal = document.getElementById('modal-container');
  if (modal && !modal.classList.contains('hidden') && !window.__lockModal) closeModal();                  // Back also closes an open window
  NavHistory.go(tab);
});
