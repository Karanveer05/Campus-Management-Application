/* ====== NOTIFICATIONS (server-backed; teacher + student) ====== */

const Notifs = {
  items: [], unread: 0, timer: null, seen: '', ticks: 0,
  async refresh() {
    try {
      const r = await Api.get('/api/notifications');
      this.items = r.items; this.unread = r.unread; this.seen = `${r.items[0]?.id || 0}/${r.unread}`;
      document.querySelectorAll('.notif-count').forEach(b => { b.textContent = r.unread; b.style.display = r.unread ? 'flex' : 'none'; });
      if (typeof App !== 'undefined' && Portal.user?.role === 'student') {
        App.notifications = r.items.map(n => ({ id: n.id, link: n.link, icon: NOTIF_ICON[n.kind] || '🔔', text: `<strong>${esc(n.title)}</strong>${n.body ? '<br>' + esc(n.body) : ''}`, time: fmtDT(n.created_at), read: n.is_read }));
        updateBadge(); renderNotifications();
      }
    } catch (e) { /* offline: keep the last list */ }
  },
  /** Every 10 s a tiny check; the full list (and the teacher's menu counts) only when something changed, and at least every 60 s for the counts. Paused while the tab is hidden. */
  async poll(force) {
    if (document.hidden && !force) return;
    this.ticks++;
    let r; try { r = await Api.get('/api/notifications/latest'); } catch (e) { return; }
    const changed = `${r.latest}/${r.unread}` !== this.seen;
    if (changed) this.refresh();
    if (changed || force || this.ticks % 6 === 0) this.badges();
  },
  start() {
    this.stop(); this.refresh(); this.badges();
    this.timer = setInterval(() => this.poll(), 10000);
    if (!this.onShow) { this.onShow = () => { if (!document.hidden && this.timer) this.poll(true); }; document.addEventListener('visibilitychange', this.onShow); }
  },
  /** Counts on the teacher's menu (leaves to answer, leaves for the HOD, unread notices). */
  async badges() {
    if (Portal.user?.role !== 'teacher') return;
    let r; try { r = await Api.get('/api/dashboard/badges'); } catch (e) { return; }
    Object.entries(r).forEach(([tab, n]) => document.querySelectorAll(`#teacher-tabs [data-tab="${tab}"]`).forEach(el => {
      let b = el.querySelector('.nav-badge');
      if (!b) { b = document.createElement('span'); b.className = 'nav-badge'; el.appendChild(b); }
      b.textContent = n > 99 ? '99+' : n; b.style.display = n ? 'inline-flex' : 'none';
    }));
  },
  stop() { clearInterval(this.timer); this.timer = null; },
  async readAll() { try { await Api.post('/api/notifications/read-all'); } catch (e) { } await this.refresh(); this.badges(); },
  async clearAll() { try { await Api.del('/api/notifications'); } catch (e) { showToast(e.message, 'error'); } await this.refresh(); this.badges(); },
  open() {
    openModal(`<h3>Notifications</h3><div class="notif-modal">${this.items.length ? this.items.map(n => `
      <div class="notif-row ${n.is_read ? '' : 'unread'} ${Notifs.target(n.link) ? 'go' : ''}" data-nid="${n.id}" ${Notifs.target(n.link) ? 'role="button" tabindex="0"' : ''}><span>${NOTIF_ICON[n.kind] || '🔔'}</span><div><strong>${esc(n.title)}</strong>
      <div class="muted">${esc(n.body)}</div><small class="muted">${fmtDT(n.created_at)}</small></div></div>`).join('') : empty('🔔', 'No notifications')}</div>
      <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button>${this.items.length ? `<button class="btn btn-secondary danger" id="nf-clear">Clear all</button>` : ''}<button class="btn btn-primary" onclick="Notifs.readAll();closeModal()">Read all</button></div>`);
    document.getElementById('nf-clear')?.addEventListener('click', async () => { if (await uiConfirm('Delete all your notifications? This cannot be undone.', { ok: 'Clear all' })) { await this.clearAll(); closeModal(); showToast('Notifications cleared', 'success', 2000); } });
    document.querySelectorAll('.notif-modal [data-nid]').forEach(row => {
      const go = () => { closeModal(); this.go(+row.dataset.nid); };
      row.onclick = go; row.onkeydown = e => e.key === 'Enter' && go();
    });
  },
  /** The page a notification's link opens for the signed-in person, or null when there is none. */
  target(link) {
    if (!link) return null;
    const role = Portal.user?.role;
    if (role === 'teacher') return navFlat(TEACHER_NAV).some(i => i[0] === link) ? link : null;
    if (role === 'student') return navFlat(STUDENT_NAV).some(i => i[0] === link) ? link : null;
    return null;
  },
  /** Open what a notification is about, and count it as read. */
  go(id) {
    const n = this.items.find(x => x.id === id);
    if (!n) return;
    if (!n.is_read) Api.post(`/api/notifications/${id}/read`).then(() => this.refresh()).catch(() => {});
    const page = this.target(n.link);
    if (!page) return;
    if (Portal.user.role === 'teacher') teacherGo(page);
    else { document.getElementById('notif-panel')?.classList.add('hidden'); showPage(page); }
  },
};
const NOTIF_ICON = { assignment: '📝', announcement: '📢', attendance: '📊', submission: '📥', grade: '✅', mentor: '🎓', profile: '👤', chat: '💬', meeting: '🎥', timetable: '🗓', syllabus: '📘', exam: '📝', result: '🏆', leave: '🌴', event: '🎉' };
