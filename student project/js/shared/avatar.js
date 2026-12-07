/* ====== AVATARS: round photos (fetched with the session token) with initials as fallback ====== */

const Avatar = {
  cache: new Map(),  // user id -> object URL, or null when the user has no photo

  initials(name) {
    const parts = String(name || '?').trim().split(/\s+/);
    return ((parts[0] || '?')[0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase();
  },

  /** Markup for an avatar; call Avatar.hydrate(container) after inserting it to load the real photo. */
  html(uid, name, has, size = 40) {
    return `<span class="avatar" style="--s:${size}px" data-uid="${uid}" data-has="${has ? 1 : 0}" role="img" aria-label="${esc(name)}">${esc(Avatar.initials(name))}</span>`;
  },

  async url(uid) {
    if (this.cache.has(uid)) return this.cache.get(uid);
    let url = null;
    try {
      const res = await fetch(Api.base + '/api/profile/avatar/' + uid, { headers: { Authorization: 'Bearer ' + Api.token } });
      if (res.ok) url = URL.createObjectURL(await res.blob());
    } catch (e) { /* offline: keep initials */ }
    this.cache.set(uid, url);
    return url;
  },

  async hydrate(root = document) {
    for (const el of root.querySelectorAll('.avatar[data-has="1"]:not([data-done])')) {
      el.dataset.done = '1';
      const url = await this.url(+el.dataset.uid);
      if (url) { el.style.backgroundImage = `url(${url})`; el.textContent = ''; }
    }
  },

  /** Forget a cached photo after the owner changed or removed it. */
  bust(uid) {
    const u = this.cache.get(uid);
    if (u) URL.revokeObjectURL(u);
    this.cache.delete(uid);
  },

  /** Show the signed-in user's own photo in the sidebar (student) and top bar (teacher). */
  paintOwn() {
    const u = Portal.user;
    if (!u) return;
    for (const id of ['sidebar-avatar', 'teacher-avatar', 'top-avatar', 'teacher-top-avatar']) {
      const host = document.getElementById(id);
      if (!host) continue;
      host.innerHTML = Avatar.html(u.id, u.name, u.has_avatar, id.includes('top-avatar') ? 34 : id === 'teacher-avatar' ? 38 : 44);
      Avatar.hydrate(host);
    }
  },
};
