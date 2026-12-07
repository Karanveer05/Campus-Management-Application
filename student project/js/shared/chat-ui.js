/* ====== CHAT UI: popover menus and message actions (reply, react, edit, forward, pin, star, info, delete, mute, search, polls) ====== */

let _pop = null;
function closePop() { if (_pop) { _pop.remove(); _pop = null; } document.removeEventListener('click', closePop); }
/** A small floating menu next to `anchor`. html is trusted markup; it is removed on any outside click. */
function openPop(anchor, html, cls = '') {
  closePop();
  const p = document.createElement('div'); p.className = 'pop ' + cls; p.innerHTML = html; document.body.appendChild(p);
  const r = anchor.getBoundingClientRect(), w = p.offsetWidth, h = p.offsetHeight;
  p.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.right - w)) + 'px';
  p.style.top = (r.bottom + h + 8 > window.innerHeight ? Math.max(8, r.top - h - 6) : r.bottom + 6) + 'px';
  _pop = p; setTimeout(() => document.addEventListener('click', closePop), 0);
  return p;
}
function popMenu(anchor, items) {
  const rows = items.filter(i => !i.hidden);
  const p = openPop(anchor, rows.map((i, n) => `<button class="pop-item ${i.danger ? 'danger' : ''}" data-n="${n}"><span>${i.icon || ''}</span>${esc(i.label)}</button>`).join(''), 'menu');
  p.querySelectorAll('.pop-item').forEach(b => b.onclick = e => { e.stopPropagation(); closePop(); rows[+b.dataset.n].fn(); });
}

// ------------------------------------------------------------------ reactions + reply
const CHAT_EMOJI = ['👍', '❤️', '😂', '😮', '😢', '🙏'];
function emojiPicker(anchor, m) {
  const mine = (m.reactions.find(r => r.mine) || {}).emoji;
  const p = openPop(anchor, CHAT_EMOJI.map(e => `<button class="pop-emoji ${e === mine ? 'on' : ''}" data-e="${e}" aria-label="React ${e}">${e}</button>`).join(''), 'emoji');
  p.querySelectorAll('.pop-emoji').forEach(b => b.onclick = e => { e.stopPropagation(); closePop(); reactTo(m, b.dataset.e); });
}
async function reactTo(m, emoji) {
  await act(null, async () => { const u = await Api.put(`/api/chat/messages/${m.id}/reaction`, { emoji }); Chat.msgs.set(u.id, u); drawMessages('auto'); });
}
function startReply(m) {
  if (!canSendNow().ok) return void showToast(canSendNow().why || 'You can\'t reply here', 'error');
  Chat.replyTo = m; Chat.editing = null; drawComposerMode(); document.getElementById('ch-text')?.focus();
}

// ------------------------------------------------------------------- message menu
const canEdit = m => m.mine && ['text', 'image', 'file'].includes(m.kind) && !m.deleted && (Date.now() - new Date(m.created_at)) < 15 * 60 * 1000;
function messageMenu(anchor, m) {
  const conv = activeConv(), d = Chat.detail, group = conv.kind === 'group';
  popMenu(anchor, [
    { icon: '↩', label: 'Reply', fn: () => startReply(m) },
    { icon: '😊', label: 'React', fn: () => emojiPicker(anchor, m) },
    { icon: '↪', label: 'Forward', hidden: m.kind === 'poll', fn: () => forwardModal(m) },
    { icon: '📋', label: 'Copy text', hidden: !m.body, fn: () => navigator.clipboard?.writeText(m.body).then(() => showToast('Copied', 'success'), () => showToast('Could not copy', 'error')) },
    { icon: '⭐', label: m.starred ? 'Unstar' : 'Star', fn: () => toggleStar(m) },
    { icon: '📌', label: m.pinned ? 'Unpin' : 'Pin', hidden: !d.permissions.can_pin, fn: () => togglePin(m) },
    { icon: '✏️', label: 'Edit', hidden: !canEdit(m), fn: () => startEdit(m) },
    { icon: 'ⓘ', label: 'Message info', hidden: !m.mine, fn: () => messageInfoModal(m) },
    { icon: '🙈', label: 'Delete for me', fn: () => deleteForMe(m) },
    { icon: '🗑', label: 'Delete for everyone', danger: true, hidden: !(m.mine || (group && ['owner', 'admin'].includes(conv.my_role))), fn: () => deleteForAll(m) },
  ]);
}
function startEdit(m) {
  Chat.editing = m; Chat.replyTo = null; drawComposerMode();
  const ta = document.getElementById('ch-text'); ta.value = m.body || ''; ta.focus(); ta.dispatchEvent(new Event('input'));
}
async function toggleStar(m) { await act(null, async () => { const u = await Api.put(`/api/chat/messages/${m.id}/star`, { starred: !m.starred }); Chat.msgs.set(u.id, u); drawMessages('auto'); showToast(u.starred ? 'Starred' : 'Removed star', 'success'); }); }
async function togglePin(m) {
  await act(null, async () => {
    const u = await Api.put(`/api/chat/messages/${m.id}/pin`, { pinned: !m.pinned }); Chat.msgs.set(u.id, u);
    Chat.detail = await Api.get('/api/chat/conversations/' + Chat.active); drawPins(); drawMessages('auto'); showToast(u.pinned ? 'Pinned' : 'Unpinned', 'success');
  });
}
async function deleteForMe(m) { await act(null, async () => { await Api.post(`/api/chat/messages/${m.id}/hide`); Chat.msgs.delete(m.id); drawMessages('auto'); refreshList(); }); }
async function deleteForAll(m) {
  if (!(await uiConfirm('Delete this message for everyone?'))) return;
  await act(null, async () => { await Api.del('/api/chat/messages/' + m.id); Object.assign(m, { deleted: true, body: null, file: null, poll: null, reactions: [], reply_to: null, pinned: false }); drawMessages('auto'); refreshList(); Chat.detail = await Api.get('/api/chat/conversations/' + Chat.active); drawPins(); });
}
async function votePoll(m, optionId) {
  const mineIds = m.poll.options.filter(o => o.mine).map(o => o.id);
  let next;
  if (m.poll.multiple) next = mineIds.includes(optionId) ? mineIds.filter(i => i !== optionId) : [...mineIds, optionId];
  else next = mineIds.includes(optionId) ? [] : [optionId];
  await act(null, async () => { const u = await Api.put(`/api/chat/messages/${m.id}/vote`, { option_ids: next }); Chat.msgs.set(u.id, u); drawMessages('auto'); });
}

// ----------------------------------------------------------------------- popovers
function attachMenu(anchor) {
  const pick = accept => { const f = document.getElementById('ch-file'); f.accept = accept; f.click(); };
  popMenu(anchor, [{ icon: '🖼', label: 'Photo', fn: () => pick('.jpg,.jpeg,.png') }, { icon: '📎', label: 'Document', fn: () => pick('.pdf,.doc,.docx,.xls,.xlsx,.csv') }, { icon: '📊', label: 'Poll', fn: pollModal }]);
}
function muteMenu(anchor, conv) {
  const set = body => act(null, async () => { await Api.put(`/api/chat/conversations/${conv.id}/mute`, body); await refreshList(); drawHeader(); showToast(body.hours || body.forever ? 'Chat muted' : 'Chat unmuted', 'success'); Chat.badgeTick?.(); });
  popMenu(anchor, [{ icon: '🔕', label: 'Mute for 8 hours', fn: () => set({ hours: 8 }) }, { icon: '🔕', label: 'Mute for 1 week', fn: () => set({ hours: 168 }) },
    { icon: '🔕', label: 'Mute always', fn: () => set({ forever: true }) }, { icon: '🔔', label: 'Unmute', hidden: !conv.muted, fn: () => set({}) }]);
}

// ------------------------------------------------------------------ search in chat
function toggleSearch() {
  const box = document.getElementById('ch-search'); if (!box) return;
  box.hidden = !box.hidden;
  if (box.hidden) { box.innerHTML = ''; return; }
  box.innerHTML = '<div class="cs-row"><input id="cs-q" class="dt-search" type="search" placeholder="Search in this chat" autocomplete="off" aria-label="Search in this chat"><button class="icon-btn" id="cs-x" aria-label="Close search">✕</button></div><div id="cs-res" class="cs-res"></div>';
  document.getElementById('cs-x').onclick = toggleSearch;
  let t; const input = document.getElementById('cs-q'); input.focus();
  input.oninput = () => {
    clearTimeout(t); t = setTimeout(async () => {
      const q = input.value.trim(), res = document.getElementById('cs-res');
      if (q.length < 2) { res.innerHTML = '<p class="muted">Type at least 2 letters.</p>'; return; }
      try {
        const rows = await Api.get(`/api/chat/conversations/${Chat.active}/search?q=${encodeURIComponent(q)}`);
        const re = new RegExp('(' + q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'ig');
        res.innerHTML = rows.length ? rows.map(r => `<button class="cs-item" data-id="${r.id}"><b>${esc(r.sender || '')}</b> <span class="muted">${dayLabel(r.created_at)} ${fmtClock(r.created_at)}</span><div>${esc(r.text).replace(re, '<mark>$1</mark>')}</div></button>`).join('') : '<p class="muted">No messages found.</p>';
        res.querySelectorAll('.cs-item').forEach(b => b.onclick = () => jumpToMessage(+b.dataset.id));
      } catch (e) { res.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
    }, 300);
  };
}

// ------------------------------------------------------------------ header "more" menu
function chatMoreMenu(anchor, conv) {
  const canBlock = Portal.user.role === 'student' && conv.kind === 'direct' && conv.partner.role === 'student';
  const phone = window.matchMedia('(max-width: 600px)').matches;                 // on a phone the header shows only back, the name and this menu
  popMenu(anchor, [
    { icon: '🔍', label: 'Search in this chat', hidden: !phone, fn: toggleSearch },
    { icon: conv.muted ? '🔕' : '🔔', label: conv.muted ? 'Muted: change' : 'Mute notifications', hidden: !phone, fn: () => muteMenu(anchor, conv) },
    { icon: 'ⓘ', label: conv.kind === 'group' ? 'Group info' : 'Contact info', hidden: !phone, fn: () => conv.kind === 'group' ? groupInfoModal(conv.id) : personModal(conv.partner.id) },
    { icon: '🖼', label: 'Media, links and docs', fn: () => libraryModal(conv.id) },
    { icon: '⭐', label: 'Starred messages', fn: starredModal },
    { icon: '🗄', label: conv.archived ? 'Unarchive chat' : 'Archive chat', fn: () => archiveChat(conv) },
    { icon: '🚫', label: conv.blocked_by_me ? 'Unblock ' + (conv.partner?.name || '') : 'Block ' + (conv.partner?.name || ''), danger: !conv.blocked_by_me, hidden: !canBlock, fn: () => toggleBlock(conv) },
  ]);
}
async function toggleBlock(conv) {
  const p = conv.partner, was = !!conv.blocked_by_me;
  if (!was && !(await uiConfirm('Block ' + p.name + '? They will not be able to message you or add you to groups. You can unblock them any time.', { ok: 'Block', danger: true }))) return;
  await act(null, async () => {
    if (was) await Api.del('/api/chat/blocks/' + p.id); else await Api.post('/api/chat/blocks', { user_id: p.id });
    await refreshList(); await openConversation(conv.id); showToast(was ? 'Unblocked' : p.name + ' blocked', 'success');
  });
}

async function archiveChat(conv) {
  await act(null, async () => {
    await Api.put(`/api/chat/conversations/${conv.id}/archive`, { archived: !conv.archived });
    if (!conv.archived) { Chat.active = null; chatMain().innerHTML = chatEmpty(); }
    await refreshList(); showToast(conv.archived ? 'Chat unarchived' : 'Chat archived. Find it under Archived.', 'success');
  });
}
