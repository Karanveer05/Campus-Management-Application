/* ====== MEETING CHAT (WhatsApp style): replies, reactions, images and documents. History is kept, so it can be opened after the meeting. ====== */

const MC = { reply: null, file: null };
const MC_REACTIONS = ['👍', '❤️', '😂', '😮', '😢', '🙏'];
const mcTime = iso => new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });

function mcBubble(m, interactive) {
  const me = Portal.user.id, mine = m.sender.id === me, mod = interactive && isMod();
  if (m.deleted) return `<div class="cm ${mine ? 'mine' : ''} gone" data-id="${m.id}"><i>🚫 ${mine ? 'You deleted this message' : 'This message was deleted'}</i></div>`;
  const quote = m.reply_to ? `<button class="cm-quote" data-jump="${m.reply_to.id}"><b>${esc(m.reply_to.sender)}</b><span>${esc(m.reply_to.text)}</span></button>` : '';
  const media = m.kind === 'image' ? `<img class="cm-img" data-mid="${m.id}" alt="${esc(m.file?.name || 'Photo')}">`
    : m.kind === 'file' ? `<button class="cm-file" data-file="${m.id}" data-name="${esc(m.file?.name || 'file')}">📎 <span>${esc(m.file?.name || 'File')}</span><small>${fmtSize(m.file?.size || 0)}</small></button>` : '';
  const reacts = m.reactions.length ? `<div class="cm-reacts">${m.reactions.map(r => `<button class="cm-react ${r.user_ids.includes(me) ? 'mine' : ''}" data-react="${esc(r.emoji)}" data-id="${m.id}" title="${esc(r.users.join(', '))}">${r.emoji} ${r.count > 1 ? r.count : ''}</button>`).join('')}</div>` : '';
  const tools = interactive ? `<span class="cm-tools"><button data-reply="${m.id}" aria-label="Reply" title="Reply">↩</button><button data-emoji="${m.id}" aria-label="React" title="React">😊</button>${mine || mod ? `<button data-del="${m.id}" aria-label="Delete" title="Delete">🗑</button>` : ''}</span>` : '';
  return `<div class="cm ${mine ? 'mine' : ''}" data-id="${m.id}">${mine ? '' : `<button class="cm-who" data-person="${m.sender.id}" title="See who this is">${esc(m.sender.name)}${m.sender.role === 'teacher' ? ' · Teacher' : ''}</button>`}${quote}${media}${m.body ? `<div class="cm-t">${esc(m.body)}</div>` : ''}${reacts}<div class="cm-foot">${tools}<span class="cm-time">${mcTime(m.created_at)}</span></div></div>`;
}
function mcHydrate(root, readOnlyPrefix = 'mm') {
  root.querySelectorAll('img.cm-img:not([data-done])').forEach(async img => {
    img.dataset.done = '1'; const url = await fetchBlob(`/api/meetings/messages/${img.dataset.mid}/file`, readOnlyPrefix + img.dataset.mid);
    if (url) { img.src = url; img.onclick = () => window.open(url, '_blank', 'noopener'); } else img.alt = 'Image unavailable';
  });
  root.querySelectorAll('.cm-who:not([data-done])').forEach(b => { b.dataset.done = '1'; b.onclick = () => meetingPersonModal(+b.dataset.person); });
  root.querySelectorAll('.cm-file:not([data-done])').forEach(b => { b.dataset.done = '1'; b.onclick = () => openFile(`/api/meetings/messages/${b.dataset.file}/file`, b.dataset.name); });
  root.querySelectorAll('.cm-quote:not([data-done])').forEach(b => { b.dataset.done = '1'; b.onclick = () => { const t = root.querySelector(`.cm[data-id="${b.dataset.jump}"]`); t?.scrollIntoView({ block: 'center', behavior: 'smooth' }); t?.classList.add('flash'); setTimeout(() => t?.classList.remove('flash'), 1500); }; });
}

// ------------------------------------------------------------------------------- live panel
async function loadChat() {
  try { Room.chat = await Api.get(`/api/meetings/${Room.info.meeting.id}/messages`); } catch (e) { Room.chat = Room.chat || []; }
  if (Room.panel === 'chat') drawChat();
}
function onChatData(d) {
  if (!d?.message) return;
  const i = Room.chat.findIndex(m => m.id === d.message.id);
  if (i >= 0) Room.chat[i] = d.message; else if (d.type === 'new') { Room.chat.push(d.message); if (Room.panel !== 'chat' && d.message.sender.id !== Portal.user.id) { Room.unread++; drawBar(); } }
  if (Room.panel === 'chat') drawChat(true);
}
function canChat() { const m = Room.info.meeting; return m.chat_on || isMod(); }

function drawChat(keepScroll) {
  const side = document.getElementById('mr-side'); if (!side || Room.panel !== 'chat') return;
  if (!side.querySelector('#mr-chat-log')) {
    side.innerHTML = `<div class="mr-side-h"><h3>In-call messages</h3><button class="mr-x" id="mr-close-side" aria-label="Close">${icon('close', 22)}</button></div>
      <p class="mr-note">Messages are kept with the meeting. Only invited people can read them later.</p><div class="mr-chat-log" id="mr-chat-log"></div>
      <div class="mc-compose" id="mc-compose"></div>`;
    side.querySelector('#mr-close-side').onclick = () => setPanel(null);
    const log = side.querySelector('#mr-chat-log');
    log.addEventListener('click', async e => {
      const t = e.target.closest('button'); if (!t) return; const id = +(t.dataset.reply || t.dataset.emoji || t.dataset.del || t.dataset.id || 0), m = Room.chat.find(x => x.id === id);
      if (t.dataset.reply && m) { MC.reply = m; drawMeetingComposer(); document.getElementById('mr-chat-in')?.focus(); }
      else if (t.dataset.emoji && m) chatReactPicker(t, m);
      else if (t.dataset.del && m) { if (await uiConfirm('Delete this message for everyone?')) act(t, () => Api.del(`/api/meetings/messages/${id}`)); }
      else if (t.dataset.react && m) act(t, () => Api.put(`/api/meetings/messages/${id}/reaction`, { emoji: t.dataset.react }));
    });
  }
  const log = side.querySelector('#mr-chat-log'), atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  log.innerHTML = Room.chat.length ? Room.chat.map(m => mcBubble(m, true)).join('') : '<p class="muted center">No messages yet. Say hello.</p>';
  mcHydrate(log); if (!keepScroll || atEnd) log.scrollTop = log.scrollHeight;
  if (!side.querySelector('#mr-chat-in') || !keepScroll) drawMeetingComposer();           // never redraw the box while someone is typing in it
}
function chatReactPicker(anchor, m) {
  const mine = m.reactions.find(r => r.user_ids.includes(Portal.user.id))?.emoji;
  const p = openPop(anchor, MC_REACTIONS.map(e => `<button class="pop-emoji ${e === mine ? 'on' : ''}" data-e="${e}">${e}</button>`).join(''), 'emoji up chatreact');
  p.querySelectorAll('.pop-emoji').forEach(b => b.onclick = ev => { ev.stopPropagation(); closePop(); act(null, () => Api.put(`/api/meetings/messages/${m.id}/reaction`, { emoji: b.dataset.e })); });
}
function drawMeetingComposer() {
  const box = document.getElementById('mc-compose'); if (!box) return;
  if (!canChat()) { box.innerHTML = '<div class="mc-off">🔒 The host turned chat off for guests.</div>'; return; }
  if (Room.info.meeting.status === 'ended') { box.innerHTML = '<div class="mc-off">This meeting has ended.</div>'; return; }
  const typed = document.getElementById('mr-chat-in')?.value || '';
  box.innerHTML = `${MC.reply ? `<div class="mc-reply"><div><b>Replying to ${esc(MC.reply.sender.name)}</b><span>${esc(MC.reply.body || (MC.reply.kind === 'image' ? '📷 Photo' : '📎 ' + (MC.reply.file?.name || 'File')))}</span></div><button class="mr-icon-btn" id="mc-reply-x" aria-label="Cancel reply">${icon('close', 18)}</button></div>` : ''}
    ${MC.file ? `<div class="mc-attach"><span>${MC.file.type.startsWith('image/') ? '🖼' : '📎'} ${esc(MC.file.name)} <small>${fmtSize(MC.file.size)}</small></span><button class="mr-icon-btn" id="mc-file-x" aria-label="Remove attachment">${icon('close', 18)}</button></div>` : ''}
    <form class="mr-chat-form" id="mr-chat-form"><button type="button" class="mr-send" id="mc-attach" aria-label="Attach a photo or document" title="Attach a photo or document">📎</button><input type="file" id="mc-file" hidden accept=".jpg,.jpeg,.png,.pdf,.doc,.docx,.xls,.xlsx,.csv">
      <input id="mr-chat-in" maxlength="2000" placeholder="Send a message" autocomplete="off" aria-label="Send a message" value="${esc(typed)}"><button class="mr-send" aria-label="Send">${icon('send', 22)}</button></form>`;
  const $ = id => box.querySelector('#' + id);
  $('mc-attach').onclick = () => $('mc-file').click();
  $('mc-file').onchange = e => { const f = e.target.files[0]; if (!f) return; if (f.size > 10 * 1024 * 1024) return void showToast('Files can be up to 10 MB', 'error'); MC.file = f; drawMeetingComposer(); };
  $('mc-reply-x')?.addEventListener('click', () => { MC.reply = null; drawMeetingComposer(); });
  $('mc-file-x')?.addEventListener('click', () => { MC.file = null; drawMeetingComposer(); });
  $('mr-chat-form').onsubmit = e => {
    e.preventDefault(); const input = $('mr-chat-in'), text = input.value.trim(); if (!text && !MC.file) return;
    const fd = new FormData(), sent = { reply: MC.reply, file: MC.file }; fd.append('body', text); if (MC.reply) fd.append('reply_to_id', MC.reply.id); if (MC.file) fd.append('file', MC.file);
    input.value = ''; MC.reply = null; MC.file = null;                                // clear straight away, so the server's live broadcast can't bring the old text back
    act(null, async () => {
      try {
        const m = await Api.post(`/api/meetings/${Room.info.meeting.id}/messages`, fd);
        if (!Room.chat.some(x => x.id === m.id)) Room.chat.push(m);
        drawChat(); drawMeetingComposer();
      } catch (err) { MC.reply = sent.reply; MC.file = sent.file; drawMeetingComposer(); const i = document.getElementById('mr-chat-in'); if (i) i.value = text; throw err; }   // keep what they wrote if it failed
    }).finally(() => document.getElementById('mr-chat-in')?.focus());
  };
}

// ------------------------------------------------------------------------------- history after the meeting (read only)
async function meetingChatModal(mid, title = 'Meeting chat') {
  openModal(`<h3>${esc(title)}</h3><div class="skeleton"></div>`);
  try {
    const rows = await Api.get(`/api/meetings/${mid}/messages?limit=200`);
    document.getElementById('modal-box').innerHTML = `<h3>${esc(title)}</h3><p class="muted small">Messages and files shared during the meeting.</p>
      <div class="mc-history" id="mc-history">${rows.length ? rows.map(m => mcBubble(m, false)).join('') : '<p class="muted">Nobody wrote anything in this meeting.</p>'}</div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`;
    mcHydrate(document.getElementById('mc-history'), 'mh');
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`; }
}
