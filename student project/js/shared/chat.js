/* ====== CHAT (both panels) — core: conversation list, message view, composer, voice, polling ======
   Students <-> teachers, student-to-student (with acceptance), class groups and student groups. See chat-ui.js (menus/actions) and chat-modals.js (dialogs). */

const Chat = { convs: [], active: null, detail: null, msgs: new Map(), hasMore: false, hasNewer: false, context: false, replyTo: null, editing: null, file: null, role: 'student',
  pending: null, media: new Map(), timer: null, prefs: { show_typing: true, show_online: true, restriction: null }, typingNames: [], mentionMap: new Map(), lastTypingPing: 0, rec: null };
const fmtSize = n => n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';
const fmtClock = iso => new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
const fmtDur = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;
const dayLabel = iso => {
  const d = new Date(iso), t = new Date(), y = new Date(Date.now() - 864e5);
  return d.toDateString() === t.toDateString() ? 'Today' : d.toDateString() === y.toDateString() ? 'Yesterday' : d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
};
const lastSeenText = iso => { if (!iso) return ''; const d = new Date(iso), t = new Date(); return 'last seen ' + (d.toDateString() === t.toDateString() ? 'today at ' + fmtClock(iso) : dayLabel(iso) + ' ' + fmtClock(iso)); };
const chatMain = () => document.getElementById('ch-main');
const activeConv = () => Chat.convs.find(c => c.id === Chat.active);

/** Open (or create) the private chat with someone, from anywhere in the app. */
Chat.openWith = function (userId) {
  Chat.pending = userId;
  if (Portal.user.role === 'teacher') teacherGo('messages'); else showPage('messages');
};

/** Unread badge on the sidebar's Chat item (invitations count too); runs for the whole session. */
Chat.startBadge = function () {
  clearInterval(Chat.badgeTimer);
  const tick = async () => {
    try {
      const { total } = await Api.get('/api/chat/unread');
      document.querySelectorAll('[data-page="messages"], [data-tab="messages"]').forEach(el => {
        let b = el.querySelector('.nav-badge');
        if (!b) { b = document.createElement('span'); b.className = 'nav-badge'; el.appendChild(b); }
        b.textContent = total > 99 ? '99+' : total; b.style.display = total ? 'inline-flex' : 'none';
      });
    } catch (e) { /* offline: keep the last number */ }
  };
  tick(); Chat.badgeTimer = setInterval(tick, 12000); Chat.badgeTick = tick;
};
Chat.stopBadge = () => clearInterval(Chat.badgeTimer);

// ============================================================================ page + list
async function renderChatPage(el, role) {
  Object.assign(Chat, { showArchived: false, role, active: null, detail: null, msgs: new Map(), replyTo: null, editing: null, file: null, context: false });
  el.innerHTML = `<div class="page-body"><div class="chat" id="chat-root">
    <aside class="chat-side">
      <header><h3>Chats</h3><span class="chat-actions">
        <button class="icon-btn" id="ch-new" title="New chat" aria-label="New chat">✎</button>
        <button class="icon-btn" id="ch-group" title="New group" aria-label="New group">👥</button>
        <button class="icon-btn" id="ch-star" title="Starred messages" aria-label="Starred messages">⭐</button>
        <button class="icon-btn" id="ch-set" title="Chat settings" aria-label="Chat settings">⚙</button></span></header>
      <input class="dt-search" id="ch-q" type="search" placeholder="Search chats" aria-label="Search chats" autocomplete="off">
      <button class="arch-toggle" id="ch-arch" hidden></button>
      <div class="chat-items" id="ch-items"></div>
    </aside>
    <section class="chat-main" id="ch-main">${chatEmpty()}</section></div></div>`;
  document.getElementById('ch-new').onclick = newChatModal;
  document.getElementById('ch-group').onclick = newGroupModal;
  document.getElementById('ch-star').onclick = starredModal;
  document.getElementById('ch-set').onclick = chatSettingsModal;
  document.getElementById('ch-q').oninput = drawList;
  document.getElementById('ch-arch').onclick = () => { Chat.showArchived = !Chat.showArchived; drawList(); };
  loadPrefs();
  await refreshList();
  if (Chat.pending) { const uid = Chat.pending; Chat.pending = null; try { const c = await Api.post('/api/chat/direct', { user_id: uid }); await refreshList(); openConversation(c.id); } catch (e) { showToast(e.message, 'error'); } }
  clearInterval(Chat.timer); Chat.timer = setInterval(poll, 4000);
}
const chatEmpty = () => `<div class="chat-empty">${empty('💬', 'Select a chat', 'Or start a new one with the ✎ button.')}</div>`;
async function loadPrefs() { try { Chat.prefs = await Api.get('/api/chat/prefs'); } catch (e) { } }

async function refreshList() {
  try { Chat.convs = await Api.get('/api/chat/conversations'); } catch (e) { if (e.status === 401) portalLogout(); return; }
  drawList();
}
function convAvatar(c, size = 44) {
  if (c.kind === 'group') return c.has_avatar ? `<span class="avatar" style="--s:${size}px" data-gid="${c.id}">👥</span>` : `<span class="avatar group-ico" style="--s:${size}px" aria-hidden="true">👥</span>`;
  const p = c.partner;
  return `<span class="av-wrap">${Avatar.html(p.id, p.name, p.has_avatar, size)}${c.presence?.online ? '<i class="online-dot" title="Online"></i>' : ''}</span>`;
}
function drawList() {
  const box = document.getElementById('ch-items'); if (!box) return;
  const q = (document.getElementById('ch-q')?.value || '').trim().toLowerCase();
  const list = Chat.convs.filter(c => !q || (c.title || '').toLowerCase().includes(q));
  const invites = list.filter(c => c.state === 'invited'), all = list.filter(c => c.state === 'active');
  const nArch = Chat.convs.filter(c => c.state === 'active' && c.archived).length, chats = all.filter(c => !!c.archived === !!Chat.showArchived);
  const tog = document.getElementById('ch-arch');
  if (tog) { tog.hidden = !nArch && !Chat.showArchived; tog.textContent = Chat.showArchived ? '‹ Back to chats' : `🗄 Archived (${nArch})`; }
  const inviteHtml = invites.map(c => `<div class="invite-card">${convAvatar(c, 38)}<div class="ci-main"><strong>${esc(c.title)}</strong>
      <div class="muted">${esc(c.invited_by || 'Someone')} ${c.kind === 'group' ? 'invited you to this group' : 'wants to chat with you'}</div>
      <div class="invite-btns"><button class="btn btn-primary btn-sm" data-acc="${c.id}">Accept</button><button class="btn btn-secondary btn-sm" data-dec="${c.id}">Decline</button></div></div></div>`).join('');
  box.innerHTML = (invites.length ? `<div class="list-label">Invitations (${invites.length})</div>${inviteHtml}` : '') + (chats.length ? chats.map(c => {
    const l = c.last, mine = l && l.sender_id === Portal.user.id;
    return `<button class="chat-item ${c.id === Chat.active ? 'on' : ''}" data-id="${c.id}">${convAvatar(c)}<div class="ci-main"><div class="ci-top"><strong>${esc(c.title)}</strong><span class="muted">${l ? fmtClock(l.created_at) : ''}</span></div>
      <div class="ci-bot"><span class="muted ci-prev">${l ? (mine ? 'You: ' : '') + esc(l.text) : (c.kind === 'group' ? 'Group created' : c.waiting ? 'Waiting for them to accept' : 'No messages yet')}</span>
        ${c.muted ? '<span class="muted" title="Muted">🔕</span>' : ''}${c.unread ? `<span class="nav-badge${c.muted && !c.mentioned ? ' quiet' : ''}" style="display:inline-flex">${c.mentioned ? '@' : c.unread}</span>` : ''}</div></div></button>`; }).join('')
    : (invites.length ? '' : empty('💬', q ? 'No chats match' : 'No chats yet', q ? '' : 'Start one with the ✎ button.')));
  Avatar.hydrate(box); hydrateGroupPhotos(box);
  box.querySelectorAll('.chat-item').forEach(b => b.onclick = () => openConversation(+b.dataset.id));
  box.querySelectorAll('[data-acc]').forEach(b => b.onclick = () => act(b, async () => { await Api.post(`/api/chat/conversations/${b.dataset.acc}/accept`); await refreshList(); Chat.badgeTick?.(); openConversation(+b.dataset.acc); }));
  box.querySelectorAll('[data-dec]').forEach(b => b.onclick = () => act(b, async () => { await Api.post(`/api/chat/conversations/${b.dataset.dec}/decline`); await refreshList(); Chat.badgeTick?.(); }));
}
async function hydrateGroupPhotos(root) {
  for (const el of root.querySelectorAll('[data-gid]:not([data-done])')) {
    el.dataset.done = '1'; const url = await fetchBlob(`/api/chat/groups/${el.dataset.gid}/avatar`, 'g' + el.dataset.gid);
    if (url) { el.style.backgroundImage = `url(${url})`; el.textContent = ''; }
  }
}
async function fetchBlob(path, key) {
  if (Chat.media.has(key)) return Chat.media.get(key);
  let url = null;
  try { const r = await fetch(Api.base + path, { headers: { Authorization: 'Bearer ' + Api.token } }); if (r.ok) url = URL.createObjectURL(await r.blob()); } catch (e) { }
  Chat.media.set(key, url); return url;
}

// ==================================================================== conversation view
async function openConversation(id, jumpTo) {
  const conv = Chat.convs.find(c => c.id === id); if (!conv || conv.state !== 'active') return;
  Object.assign(Chat, { active: id, msgs: new Map(), file: null, replyTo: null, editing: null, context: false, typingNames: [], mentionMap: new Map() });
  const main = chatMain(); if (!main) return;
  document.getElementById('chat-root').classList.add('show-pane');
  main.innerHTML = `<header class="chat-head" id="ch-head"></header><div id="ch-banner"></div><div id="ch-pins"></div><div class="chat-search" id="ch-search" hidden></div>
    <div class="chat-msgs" id="ch-msgs" aria-live="polite"></div><div id="ch-newer" hidden><button class="btn btn-primary btn-sm" id="ch-latest">⬇ Jump to latest</button></div>
    <footer class="chat-compose" id="ch-compose"></footer>`;
  drawList();
  try { Chat.detail = await Api.get('/api/chat/conversations/' + id); } catch (e) { showToast(e.message, 'error'); return; }
  if (id !== Chat.active) return;
  drawHeader(); drawBanner(); drawPins(); drawComposer();
  if (jumpTo) await jumpToMessage(jumpTo); else await loadMessages('bottom');
  document.getElementById('ch-text')?.focus();
}

function headerSubtitle(conv) {
  if (Chat.typingNames.length) return `<span class="typing">${esc(Chat.typingNames.join(', '))} ${Chat.typingNames.length > 1 ? 'are' : 'is'} typing…</span>`;
  if (conv.kind === 'group') return `${conv.members} members`;
  if (conv.waiting) return 'Waiting to accept';
  const pr = conv.presence;
  if (pr && pr.visible) return pr.online ? '<span class="online-text">● online</span>' : esc(lastSeenText(pr.last_seen));
  const p = conv.partner;
  return p.role === 'teacher' ? esc(p.department) + (p.subjects.length ? ' · ' + esc(p.subjects.join(', ')) : '') : esc(p.klass || 'Student');
}
function drawHeader() {
  const head = document.getElementById('ch-head'), conv = activeConv(); if (!head || !conv) return;
  head.innerHTML = `<button class="icon-btn back" id="ch-back" aria-label="Back to chats">‹</button><button class="head-id" id="ch-id" aria-label="Open info">${convAvatar(conv, 42)}
      <span class="ch-title"><strong>${esc(conv.title)}</strong><span class="muted" id="ch-sub">${headerSubtitle(conv)}</span></span></button>
    <span class="chat-actions"><button class="icon-btn" id="ch-find" title="Search in this chat" aria-label="Search in this chat">🔍</button>
      <button class="icon-btn" id="ch-mute" title="${conv.muted ? 'Muted' : 'Mute'}" aria-label="Mute options">${conv.muted ? '🔕' : '🔔'}</button>
      <button class="icon-btn" id="ch-info" title="Info" aria-label="Info">ⓘ</button><button class="icon-btn" id="ch-more" title="More" aria-label="More options">⋮</button></span>`;
  Avatar.hydrate(head); hydrateGroupPhotos(head);
  document.getElementById('ch-back').onclick = () => { document.getElementById('chat-root').classList.remove('show-pane'); Chat.active = null; drawList(); };
  const info = () => conv.kind === 'group' ? groupInfoModal(conv.id) : personModal(conv.partner.id);
  document.getElementById('ch-id').onclick = info; document.getElementById('ch-info').onclick = info;
  document.getElementById('ch-find').onclick = toggleSearch;
  document.getElementById('ch-mute').onclick = e => muteMenu(e.currentTarget, conv);
  document.getElementById('ch-more').onclick = e => chatMoreMenu(e.currentTarget, conv);
}
function drawBanner() {
  const box = document.getElementById('ch-banner'), conv = activeConv(); if (!box || !conv) return;
  let html = '';
  if (conv.kind === 'direct') {
    const p = conv.partner, idn = p.identity;
    if (idn) html += `<div class="identity-bar"><span><b>${esc(p.name)}</b></span><span>${esc(idn.branch)} · Year ${idn.year}</span><span>Section ${esc(idn.section)}${idn.subsection ? '/' + esc(idn.subsection) : ''}</span>
        <span>CRN <b>${esc(idn.crn || '—')}</b></span><span>URN <b>${esc(idn.urn || '—')}</b></span><span class="muted">from the student's account</span></div>`;
    if (conv.blocked_by_me) html += `<div class="chat-notice warn">You blocked ${esc(p.name)}. <button class="link-btn" id="ch-unblock">Unblock</button> to chat again.</div>`;
    else if (conv.blocked_me) html += `<div class="chat-notice warn">You can't send messages in this chat.</div>`;
    else if (conv.waiting) html += `<div class="chat-notice">Waiting for ${esc(p.name)} to accept your request. You can write once they accept.</div>`;
  }
  if (Chat.prefs.restriction) html += `<div class="chat-notice warn">Chat has been switched off for you${Chat.prefs.restriction.until ? ' until ' + fmtDT(Chat.prefs.restriction.until) : ''}. ${esc(Chat.prefs.restriction.reason || '')}</div>`;
  box.innerHTML = html;
  document.getElementById('ch-unblock')?.addEventListener('click', e => act(e.target, async () => { await Api.del('/api/chat/blocks/' + conv.partner.id); await refreshList(); await openConversation(conv.id); }));
}
function drawPins() {
  const box = document.getElementById('ch-pins'); if (!box) return;
  const pins = Chat.detail?.pinned || [];
  box.innerHTML = pins.length ? `<div class="pin-bar" id="pin-go" role="button" tabindex="0"><span>📌 ${pins.length > 1 ? `<b>${pins.length} pinned</b> · ` : ''}${esc(pins[0].text)}</span></div>` : '';
  document.getElementById('pin-go')?.addEventListener('click', () => jumpToMessage(pins[0].id));
}

// -------------------------------------------------------------------------- composer
function canSendNow() {
  const conv = activeConv(), d = Chat.detail;
  if (!conv || !d) return { ok: false, why: '' };
  if (Chat.prefs.restriction) return { ok: false, why: 'Chat is switched off for you.' };
  if (conv.kind === 'group' && !d.permissions.can_send) return { ok: false, why: 'Only admins can send messages in this group.' };
  if (conv.kind === 'direct' && (conv.blocked_by_me || conv.blocked_me)) return { ok: false, why: 'You can\'t send messages in this chat.' };
  if (conv.kind === 'direct' && conv.waiting) return { ok: false, why: 'Waiting for them to accept.' };
  return { ok: true };
}
function drawComposer() {
  const box = document.getElementById('ch-compose'); if (!box) return;
  const st = canSendNow();
  if (!st.ok) { box.innerHTML = `<div class="compose-off">🔒 ${esc(st.why)}</div>`; return; }
  box.innerHTML = `<div id="ch-reply" class="reply-bar" hidden></div><div id="ch-attach" class="attach-chip" hidden></div><div id="ch-mentions" class="mention-pop" hidden></div>
    <div id="ch-recbar" class="rec-bar" hidden><span class="rec-dot"></span><b id="rec-time">0:00</b><span class="muted">Recording…</span><button class="btn btn-secondary btn-sm" id="rec-cancel">Cancel</button><button class="btn btn-primary btn-sm" id="rec-send">Send</button></div>
    <div class="compose-row" id="ch-row"><button class="icon-btn" id="ch-plus" title="Attach" aria-label="Attach">📎</button>
      <input id="ch-file" type="file" hidden accept=".jpg,.jpeg,.png,.pdf,.doc,.docx,.xls,.xlsx,.csv">
      <textarea id="ch-text" rows="1" maxlength="4000" placeholder="Type a message" aria-label="Message"></textarea>
      <button class="icon-btn" id="ch-mic" title="Record a voice message" aria-label="Record a voice message">🎤</button>
      <button class="btn btn-primary" id="ch-send" aria-label="Send">➤</button></div>`;
  const ta = document.getElementById('ch-text');
  ta.oninput = () => { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 120) + 'px'; pingTyping(); mentionSuggest(); };
  ta.onkeydown = e => {
    if (!document.getElementById('ch-mentions').hidden && ['ArrowDown', 'ArrowUp', 'Enter', 'Tab', 'Escape'].includes(e.key)) { if (mentionKey(e)) return; }
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
    else if (e.key === 'Escape' && (Chat.replyTo || Chat.editing)) { clearComposerMode(); }
  };
  document.getElementById('ch-send').onclick = sendMessage;
  document.getElementById('ch-file').onchange = e => pickFile(e.target.files[0]);
  document.getElementById('ch-plus').onclick = e => attachMenu(e.currentTarget);
  document.getElementById('ch-mic').onclick = startRecording;
  document.getElementById('rec-cancel').onclick = () => stopRecording(true);
  document.getElementById('rec-send').onclick = () => stopRecording(false);
  drawComposerMode();
}
function drawComposerMode() {
  const bar = document.getElementById('ch-reply'); if (!bar) return;
  const m = Chat.editing || Chat.replyTo;
  if (!m) { bar.hidden = true; return; }
  bar.hidden = false;
  bar.innerHTML = `<div class="rb-text"><b>${Chat.editing ? '✏️ Editing message' : '↩ Replying to ' + esc(m.mine ? 'yourself' : m.sender.name)}</b><span>${esc(quoteText(m))}</span></div><button class="icon-btn" id="rb-x" aria-label="Cancel">✕</button>`;
  document.getElementById('rb-x').onclick = clearComposerMode;
}
function clearComposerMode() {
  Chat.replyTo = null;
  if (Chat.editing) { Chat.editing = null; const ta = document.getElementById('ch-text'); if (ta) { ta.value = ''; ta.style.height = 'auto'; } }
  drawComposerMode();
}
const quoteText = m => m.deleted ? 'This message was deleted' : (m.body || { image: '📷 Photo', file: '📎 ' + (m.file?.name || 'File'), voice: '🎤 Voice message', poll: '📊 ' + (m.poll?.question || 'Poll') }[m.kind] || '').slice(0, 100);
function pickFile(f) {
  Chat.file = null; const chip = document.getElementById('ch-attach');
  if (!f) { chip.hidden = true; return; }
  const img = /\.(jpe?g|png)$/i.test(f.name), max = img ? 5 : 10;
  if (f.size > max * 1048576) { showToast(`${img ? 'Photos' : 'Files'} can be up to ${max} MB`, 'error'); document.getElementById('ch-file').value = ''; chip.hidden = true; return; }
  Chat.file = f; chip.hidden = false;
  chip.innerHTML = `${img ? '🖼' : '📎'} <span>${esc(f.name)}</span> <span class="muted">${fmtSize(f.size)}</span> <button type="button" class="icon-btn" id="ch-unattach" aria-label="Remove attachment">✕</button>`;
  document.getElementById('ch-unattach').onclick = () => { Chat.file = null; chip.hidden = true; document.getElementById('ch-file').value = ''; };
}
function pingTyping() {
  const now = Date.now(); if (!Chat.active || now - Chat.lastTypingPing < 3000 || !Chat.prefs.show_typing) return;
  Chat.lastTypingPing = now; Api.post(`/api/chat/conversations/${Chat.active}/typing`).catch(() => { });
}

// ----------------------------------------------------------------------- @mentions
function mentionSuggest() {
  const ta = document.getElementById('ch-text'), pop = document.getElementById('ch-mentions'), conv = activeConv();
  if (!ta || !pop || !conv || conv.kind !== 'group') return;
  const upto = ta.value.slice(0, ta.selectionStart), m = upto.match(/(?:^|\s)@([^\s@]{0,20})$/);
  if (!m) { pop.hidden = true; return; }
  const q = m[1].toLowerCase();
  const list = (Chat.detail.member_list || []).filter(p => p.id !== Portal.user.id && p.name.toLowerCase().includes(q)).slice(0, 6);
  if (!list.length) { pop.hidden = true; return; }
  pop.hidden = false; pop.dataset.sel = '0';
  pop.innerHTML = list.map((p, i) => `<button type="button" class="mn-item ${i === 0 ? 'on' : ''}" data-id="${p.id}" data-name="${esc(p.name)}">${Avatar.html(p.id, p.name, p.has_avatar, 24)} ${esc(p.name)}</button>`).join('');
  Avatar.hydrate(pop);
  pop.querySelectorAll('.mn-item').forEach(b => b.onmousedown = e => { e.preventDefault(); insertMention(+b.dataset.id, b.dataset.name); });
}
function mentionKey(e) {
  const pop = document.getElementById('ch-mentions'), items = [...pop.querySelectorAll('.mn-item')]; let sel = +pop.dataset.sel || 0;
  if (e.key === 'Escape') { pop.hidden = true; return true; }
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length; pop.dataset.sel = sel; items.forEach((b, i) => b.classList.toggle('on', i === sel)); return true; }
  e.preventDefault(); const b = items[sel]; insertMention(+b.dataset.id, b.dataset.name); return true;
}
function insertMention(id, name) {
  const ta = document.getElementById('ch-text'), pos = ta.selectionStart, before = ta.value.slice(0, pos).replace(/@[^\s@]{0,20}$/, '@' + name + ' ');
  ta.value = before + ta.value.slice(pos); ta.selectionStart = ta.selectionEnd = before.length; Chat.mentionMap.set(name, id);
  document.getElementById('ch-mentions').hidden = true; ta.focus();
}
const currentMentions = text => [...Chat.mentionMap].filter(([name]) => text.includes('@' + name)).map(([, id]) => id);

// ------------------------------------------------------------------------ voice notes
async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) return void showToast('Voice messages need a browser that can record audio (use Chrome, Edge or Firefox).', 'error');
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { return void showToast('Allow the microphone to record a voice message.', 'error'); }
  const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'].find(t => MediaRecorder.isTypeSupported(t)) || '';
  const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined), chunks = [], t0 = Date.now();
  Chat.rec = { rec, stream, cancel: false, t0, timer: setInterval(() => { const s = (Date.now() - t0) / 1000; document.getElementById('rec-time').textContent = fmtDur(s); if (s >= 300) stopRecording(false); }, 250) };
  rec.ondataavailable = e => e.data.size && chunks.push(e.data);
  rec.onstop = async () => {
    const r = Chat.rec; clearInterval(r.timer); stream.getTracks().forEach(t => t.stop()); Chat.rec = null;
    document.getElementById('ch-recbar')?.setAttribute('hidden', ''); document.getElementById('ch-row')?.removeAttribute('hidden');
    if (r.cancel || !chunks.length) return;
    const type = rec.mimeType || 'audio/webm', ext = type.includes('mp4') ? '.m4a' : type.includes('ogg') ? '.ogg' : '.webm';
    const seconds = Math.max(1, Math.round((Date.now() - r.t0) / 1000));
    const fd = new FormData(); fd.append('file', new File(chunks, 'voice' + ext, { type })); fd.append('duration', seconds); fd.append('body', '');
    if (Chat.replyTo) fd.append('reply_to_id', Chat.replyTo.id);
    await postMessage(fd);
  };
  rec.start();
  document.getElementById('ch-row').setAttribute('hidden', ''); document.getElementById('ch-recbar').removeAttribute('hidden');
}
function stopRecording(cancel) { if (Chat.rec) { Chat.rec.cancel = cancel; Chat.rec.rec.stop(); } }

// ==================================================================== messages
async function loadMessages(scroll, before) {
  const id = Chat.active; if (!id) return;
  try {
    const r = await Api.get(`/api/chat/conversations/${id}/messages?limit=50${before ? '&before=' + before : ''}`);
    if (id !== Chat.active) return;
    r.messages.forEach(m => Chat.msgs.set(m.id, m)); Chat.hasMore = r.has_more; Chat.hasNewer = false; Chat.typingNames = r.typing;
    drawMessages(scroll || 'auto'); markRead();
  } catch (e) { const b = document.getElementById('ch-msgs'); if (b) b.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
}
let _readTimer;
function markRead() {
  clearTimeout(_readTimer);
  _readTimer = setTimeout(async () => {
    const c = activeConv(); if (!c || !(c.unread || c.mentioned) || Chat.context) return;
    try { await Api.post(`/api/chat/conversations/${c.id}/read`); c.unread = 0; c.mentioned = 0; drawList(); Chat.badgeTick?.(); } catch (e) { }
  }, 300);
}

function renderBody(m) {
  let t = esc(m.body || '');
  (m.mentions || []).forEach(u => { const tag = '@' + esc(u.name); t = t.split(tag).join(`<span class="mention${u.id === Portal.user.id ? ' me' : ''}">${tag}</span>`); });
  return t;
}
function pollHtml(m) {
  const p = m.poll; if (!p) return '';
  const total = Math.max(1, p.total_voters);
  return `<div class="poll"><b>📊 ${esc(p.question)}</b><small class="muted">${p.multiple ? 'Select one or more' : 'Select one'}</small>${p.options.map(o => `<button class="poll-opt ${o.mine ? 'mine' : ''}" data-vote="${o.id}" data-m="${m.id}" title="${esc(o.voters.join(', '))}">
      <span class="po-top"><span>${o.mine ? '✔ ' : ''}${esc(o.text)}</span><b>${o.votes}</b></span><span class="po-bar"><i style="width:${Math.round(o.votes * 100 / total)}%"></i></span></button>`).join('')}<small class="muted">${p.total_voters} vote${p.total_voters === 1 ? '' : 's'}</small></div>`;
}
function bubble(m, conv) {
  if (m.deleted) return `<div class="msg ${m.mine ? 'mine' : ''} gone" data-id="${m.id}"><div class="bub"><i>🚫 ${m.mine ? 'You deleted this message' : 'This message was deleted'}</i><span class="mt-time">${fmtClock(m.created_at)}</span></div></div>`;
  const ticks = m.mine ? `<span class="ticks ${m.recipients && m.seen_by >= m.recipients ? 'seen' : ''}" title="${m.seen_by ? 'Seen' + (m.recipients > 1 ? ' by ' + m.seen_by : '') : 'Sent'}">${m.seen_by ? '✓✓' : '✓'}</span>` : '';
  const media = m.kind === 'image' ? `<img class="chat-img" data-mid="${m.id}" alt="${esc(m.file.name)}" loading="lazy">` :
    m.kind === 'file' ? `<button class="chat-file" data-mid="${m.id}" data-name="${esc(m.file.name)}">📎 <span>${esc(m.file.name)}</span><small>${fmtSize(m.file.size)}</small></button>` :
    m.kind === 'voice' ? `<div class="voice" data-mid="${m.id}"><button class="vplay" aria-label="Play voice message">▶</button><span class="vbar"><i></i></span><small>${fmtDur(m.duration || 0)}</small></div>` : m.kind === 'poll' ? pollHtml(m) : '';
  const reply = m.reply_to ? `<button class="quote" data-jump="${m.reply_to.id}"><b>${esc(m.reply_to.mine ? 'You' : m.reply_to.sender)}</b><span>${esc(m.reply_to.text)}</span></button>` : '';
  const reacts = m.reactions.length ? `<div class="reacts">${m.reactions.map(r => `<button class="react ${r.mine ? 'mine' : ''}" data-react="${esc(r.emoji)}" title="${esc(r.users.join(', '))}">${r.emoji} ${r.count > 1 ? r.count : ''}</button>`).join('')}</div>` : '';
  const who = !m.mine && conv.kind === 'group' ? `<button class="who" data-person="${m.sender.id}">${esc(m.sender.name)}${m.sender.role === 'teacher' ? ' · Teacher' : ''}</button>` : '';
  return `<div class="msg ${m.mine ? 'mine' : ''}" data-id="${m.id}"><div class="bub">${who}${m.forwarded ? '<span class="fwd">↪ Forwarded</span>' : ''}${reply}${media}
    ${m.body ? `<div class="mt-body">${renderBody(m)}</div>` : ''}
    <span class="mt-time">${m.pinned ? '📌' : ''}${m.starred ? '⭐' : ''}${m.edited ? 'edited ' : ''}${fmtClock(m.created_at)} ${ticks}</span>${reacts}
    <span class="msg-tools"><button class="mt-btn" data-emoji aria-label="React">😊</button><button class="mt-btn" data-reply aria-label="Reply">↩</button><button class="mt-btn" data-more aria-label="More options">⋯</button></span></div></div>`;
}
function drawMessages(scroll) {
  const box = document.getElementById('ch-msgs'); if (!box) return;
  const conv = activeConv(); if (!conv) return;
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80, prevH = box.scrollHeight;
  const msgs = [...Chat.msgs.values()].sort((a, b) => a.id - b.id);
  let last = '', html = Chat.hasMore ? '<button class="btn btn-secondary btn-sm load-older" id="ch-older">Load earlier messages</button>' : '';
  for (const m of msgs) { const dl = dayLabel(m.created_at); if (dl !== last) { html += `<div class="day-sep"><span>${dl}</span></div>`; last = dl; } html += bubble(m, conv); }
  box.innerHTML = html || '<div class="chat-empty-note">No messages yet. Say hello 👋</div>';
  document.getElementById('ch-older')?.addEventListener('click', () => loadMessages('keep', msgs[0].id));
  document.getElementById('ch-newer').hidden = !Chat.context;
  wireMessages(box);
  const sub = document.getElementById('ch-sub'); if (sub) sub.innerHTML = headerSubtitle(conv);
  if (scroll === 'bottom' || (scroll === 'auto' && nearBottom && !Chat.context)) box.scrollTop = box.scrollHeight;
  else if (scroll === 'keep' && prevH) box.scrollTop = box.scrollTop + (box.scrollHeight - prevH);
}
function wireMessages(box) {
  const get = el => Chat.msgs.get(+el.closest('.msg').dataset.id);
  box.querySelectorAll('[data-emoji]').forEach(b => b.onclick = e => { e.stopPropagation(); emojiPicker(b, get(b)); });
  box.querySelectorAll('[data-reply]').forEach(b => b.onclick = () => startReply(get(b)));
  box.querySelectorAll('[data-more]').forEach(b => b.onclick = e => { e.stopPropagation(); messageMenu(b, get(b)); });
  box.querySelectorAll('.react').forEach(b => b.onclick = () => reactTo(get(b), b.dataset.react));
  box.querySelectorAll('[data-jump]').forEach(b => b.onclick = () => jumpToMessage(+b.dataset.jump));
  box.querySelectorAll('[data-person]').forEach(b => b.onclick = () => personModal(+b.dataset.person));
  box.querySelectorAll('[data-vote]').forEach(b => b.onclick = () => votePoll(get(b), +b.dataset.vote));
  box.querySelectorAll('.chat-file').forEach(b => b.onclick = () => openFile(`/api/chat/messages/${b.dataset.mid}/file`, b.dataset.name));
  box.querySelectorAll('.voice').forEach(v => v.querySelector('.vplay').onclick = () => playVoice(v));
  box.querySelectorAll('img.chat-img').forEach(async img => {
    const url = await fetchBlob(`/api/chat/messages/${img.dataset.mid}/file`, 'm' + img.dataset.mid);
    if (url) { img.src = url; img.onclick = () => openModal(`<img class="lightbox" src="${url}" alt=""><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`); }
  });
}
let _audio = null;
async function playVoice(v) {
  const btn = v.querySelector('.vplay'), bar = v.querySelector('.vbar i');
  if (_audio && _audio.dataset.mid === v.dataset.mid) { _audio.paused ? _audio.play() : _audio.pause(); return; }
  if (_audio) { _audio.pause(); document.querySelectorAll('.vplay').forEach(b => b.textContent = '▶'); }
  btn.textContent = '…';
  const url = await fetchBlob(`/api/chat/messages/${v.dataset.mid}/file`, 'm' + v.dataset.mid);
  if (!url) { btn.textContent = '▶'; return void showToast('Could not load the voice message', 'error'); }
  const a = _audio = new Audio(url); a.dataset.mid = v.dataset.mid;
  a.onplay = () => btn.textContent = '❚❚'; a.onpause = () => btn.textContent = '▶'; a.onended = () => { btn.textContent = '▶'; bar.style.width = '0'; _audio = null; };
  a.ontimeupdate = () => bar.style.width = (a.duration ? a.currentTime * 100 / a.duration : 0) + '%';
  a.play();
}

async function jumpToMessage(id) {
  const row = document.querySelector(`#ch-msgs .msg[data-id="${id}"]`);
  const flash = el => { el.scrollIntoView({ block: 'center', behavior: 'smooth' }); el.classList.add('flash'); setTimeout(() => el.classList.remove('flash'), 1600); };
  if (row) return flash(row);
  const r = await Api.get(`/api/chat/conversations/${Chat.active}/messages?around=${id}&limit=40`).catch(e => { showToast(e.message, 'error'); return null; });
  if (!r) return;
  Chat.msgs = new Map(r.messages.map(m => [m.id, m])); Chat.hasMore = r.has_more; Chat.hasNewer = r.has_newer; Chat.context = r.has_newer;
  drawMessages('none');
  const el = document.querySelector(`#ch-msgs .msg[data-id="${id}"]`); if (el) flash(el); else document.getElementById('ch-msgs').scrollTop = 0;
  document.getElementById('ch-latest')?.addEventListener('click', () => { Chat.context = false; Chat.msgs = new Map(); loadMessages('bottom'); });
}

// ------------------------------------------------------------------------ sending
async function postMessage(fd) {
  const id = Chat.active;
  try {
    const m = await Api.post(`/api/chat/conversations/${id}/messages`, fd);
    if (id !== Chat.active) return;
    if (Chat.context) { Chat.context = false; Chat.msgs = new Map(); await loadMessages('bottom'); } else { Chat.msgs.set(m.id, m); drawMessages('bottom'); }
    await refreshList();
  } catch (e) {
    if (e.status === 403) { await loadPrefs(); drawBanner(); drawComposer(); }
    showToast(e.message, 'error', 5000);
  }
}
async function sendMessage() {
  const ta = document.getElementById('ch-text'), btn = document.getElementById('ch-send'), id = Chat.active; if (!ta || !id) return;
  const text = ta.value.trim();
  if (Chat.editing) {                                         // saving an edit
    const m = Chat.editing; if (!text && m.kind === 'text') return;
    return act(btn, async () => { const u = await Api.put('/api/chat/messages/' + m.id, { body: text }); Chat.msgs.set(u.id, u); clearComposerMode(); drawMessages('auto'); });
  }
  if (!text && !Chat.file) return;
  const fd = new FormData(); fd.append('body', text);
  if (Chat.file) fd.append('file', Chat.file);
  if (Chat.replyTo) fd.append('reply_to_id', Chat.replyTo.id);
  const ments = currentMentions(text); if (ments.length) fd.append('mentions', JSON.stringify(ments));
  btn.disabled = true;
  await postMessage(fd);
  btn.disabled = false;
  ta.value = ''; ta.style.height = 'auto'; Chat.file = null; Chat.replyTo = null; Chat.mentionMap = new Map();
  const at = document.getElementById('ch-attach'); if (at) at.hidden = true; const fi = document.getElementById('ch-file'); if (fi) fi.value = '';
  drawComposerMode(); ta.focus();
}

// ---------------------------------------------------------------------- polling
async function poll() {
  const root = document.getElementById('chat-root');
  if (!root) { clearInterval(Chat.timer); return; }
  if (root.offsetParent === null) return;                       // page hidden: stay quiet
  await refreshList();
  if (!Chat.active) return;
  const conv = activeConv();
  if (!conv || conv.state !== 'active') { Chat.active = null; chatMain().innerHTML = chatEmpty(); return; }   // removed from the group / declined
  if (Chat.context) return;
  try {
    const r = await Api.get(`/api/chat/conversations/${Chat.active}/messages?limit=50`);
    const sig = m => JSON.stringify([m.id, m.deleted, m.edited, m.seen_by, m.reactions, m.poll && m.poll.options.map(o => o.votes + (o.mine ? 'm' : '')), m.pinned, m.starred]);
    const before = [...Chat.msgs.values()].map(sig).sort().join(), typingBefore = Chat.typingNames.join();
    r.messages.forEach(m => Chat.msgs.set(m.id, m)); Chat.typingNames = r.typing;
    const after = [...Chat.msgs.values()].map(sig).sort().join();
    if (before !== after) { drawMessages('auto'); markRead(); } else if (typingBefore !== Chat.typingNames.join()) { const s = document.getElementById('ch-sub'); if (s) s.innerHTML = headerSubtitle(conv); }
    if (conv.kind === 'group' || r.messages.some(m => m.pinned) || (Chat.detail?.pinned || []).length) {
      const d = await Api.get('/api/chat/conversations/' + Chat.active), rules = x => JSON.stringify([x.permissions, x.settings, x.my_role]), changed = rules(d) !== rules(Chat.detail || {});
      Chat.detail = d; drawPins();
      if (changed) { drawHeader(); drawComposer(); }
    }
  } catch (e) { /* a removed member just loses the pane on the next list refresh */ }
}
