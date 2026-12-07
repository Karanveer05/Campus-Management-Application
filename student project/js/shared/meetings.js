/* ====== MEETINGS PAGE: live now / upcoming / earlier, start or schedule a meeting, join (waiting for host / waiting room / ready) ====== */

const Meet = { role: 'student', list: [], timer: null, joinTimer: null };

async function renderMeetingsPage(el, role) {
  Meet.role = role;
  el.innerHTML = `<div class="page-body"><div class="toolbar mt-bar"><span class="muted">Start a class or a study session. Only the people you invite can join.</span><div class="mt-join"><button class="btn btn-primary" id="mt-new">＋ New meeting</button><form id="mt-code-form" class="mt-join"><input id="mt-code" placeholder="Enter a code or link" autocomplete="off" aria-label="Enter a meeting code or link"><button class="btn btn-secondary">Join</button></form></div></div>
    <div id="mt-body"><div class="skeleton"></div><div class="skeleton"></div></div></div>`;
  document.getElementById('mt-new').onclick = newMeetingModal;
  document.getElementById('mt-code-form').onsubmit = e => {
    e.preventDefault(); const raw = document.getElementById('mt-code').value, hit = raw.match(/[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}/i);
    const m = hit && Meet.list.find(x => x.code === hit[0].toLowerCase());
    if (m && m.status !== 'ended') joinMeeting(m.id); else showToast(hit ? 'No meeting with that code that you are invited to, or it has ended.' : 'Enter a code like abcd-efgh-ijkl', 'error', 5000);
  };
  await refreshMeetings();
  clearInterval(Meet.timer); Meet.timer = setInterval(() => { if (document.getElementById('mt-body')?.offsetParent) refreshMeetings(); else clearInterval(Meet.timer); }, 10000);
}

async function refreshMeetings() {
  const box = document.getElementById('mt-body'); if (!box) return;
  try { Meet.list = await Api.get('/api/meetings'); } catch (e) { box.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const group = (title, rows) => rows.length ? `<h3 class="mt-h">${title}</h3><div class="mt-grid">${rows.map(card).join('')}</div>` : '';
  const t = x => x ? new Date(x).getTime() : 0;
  const live = Meet.list.filter(m => m.status === 'live').sort((a, b) => t(b.started_at) - t(a.started_at));
  const up = Meet.list.filter(m => m.status === 'scheduled').sort((a, b) => (t(a.scheduled_at) || Infinity) - (t(b.scheduled_at) || Infinity) || t(b.created_at) - t(a.created_at));   // soonest first
  const done = Meet.list.filter(m => m.status === 'ended').sort((a, b) => t(b.ended_at || b.started_at || b.created_at) - t(a.ended_at || a.started_at || a.created_at));                     // most recent first
  box.innerHTML = Meet.list.length ? group('🔴 Live now', live) + group('Upcoming', up) + group('Earlier', done)
    : empty('🎥', 'No meetings yet', 'Start one with “New meeting”. You choose who is invited. Only invited people can join.');
  box.querySelectorAll('[data-join]').forEach(b => b.onclick = () => joinMeeting(+b.dataset.join));
  box.querySelectorAll('[data-chat]').forEach(b => b.onclick = () => meetingChatModal(+b.dataset.chat, b.dataset.title));
  box.querySelectorAll('[data-recs]').forEach(b => b.onclick = () => recordingsModal(+b.dataset.recs, b.dataset.title));
  box.querySelectorAll('[data-att]').forEach(b => b.onclick = () => attendanceModal(+b.dataset.att, b.dataset.code));
  box.querySelectorAll('[data-notes]').forEach(b => b.onclick = () => myNotesModal(+b.dataset.notes, b.dataset.title));
  box.querySelectorAll('[data-copy]').forEach(b => b.onclick = () => navigator.clipboard?.writeText(`${location.origin}/?meet=${b.dataset.copy}`).then(() => showToast('Link copied. Only invited people can use it.', 'success'), () => showToast('Could not copy', 'error')));
  box.querySelectorAll('[data-end]').forEach(b => b.onclick = async () => { if (await uiConfirm('End this meeting for everyone?')) act(b, async () => { await Api.post(`/api/meetings/${b.dataset.end}/end`); await refreshMeetings(); }); });
}

/** "Mon, 5 Oct, 2:16 pm" (the year is added when it is not this year). */
const mtWhen = iso => { if (!iso) return ''; const d = new Date(iso); return d.toLocaleString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', ...(d.getFullYear() !== new Date().getFullYear() ? { year: 'numeric' } : {}), hour: 'numeric', minute: '2-digit' }); };
const mtClock = iso => new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
const mtLength = (a, b) => { const mins = Math.max(0, Math.round((new Date(b) - new Date(a)) / 60000)); return mins >= 60 ? `${Math.floor(mins / 60)} h ${mins % 60} min` : `${mins} min`; };
/** Every meeting shows when it is, was, or will be: scheduled time, start and end, length. */
function whenLines(m) {
  if (m.status === 'live') return [`🔴 Started ${mtWhen(m.started_at)}`, ...(m.scheduled_at ? [`📅 Scheduled for ${mtWhen(m.scheduled_at)}`] : []), `⏱ ${mtLength(m.started_at, Date.now())} so far`];
  if (m.status === 'ended') {
    if (m.started_at) return [`📅 ${mtWhen(m.started_at)}${m.ended_at ? ' – ' + mtClock(m.ended_at) : ''}`, ...(m.ended_at ? [`⏱ Lasted ${mtLength(m.started_at, m.ended_at)}`] : []), ...(m.scheduled_at ? [`Scheduled for ${mtWhen(m.scheduled_at)}`] : [])];
    return [`📅 Not held. ${m.scheduled_at ? 'Was scheduled for ' + mtWhen(m.scheduled_at) : 'Created ' + mtWhen(m.created_at)}`];
  }
  return m.scheduled_at ? [`📅 ${mtWhen(m.scheduled_at)}`, `Created ${mtWhen(m.created_at)}`] : ['⏳ Starts when the host joins', `Created ${mtWhen(m.created_at)}`];
}

function card(m) {
  const when = whenLines(m).map(l => `<div class="muted mt-when">${esc(l)}</div>`).join('');
  const mine = m.my_role === 'host';
  return `<div class="mt-card ${m.status}"><div class="mt-top"><strong>${esc(m.title)}</strong>${m.status === 'live' ? '<span class="live-dot">LIVE</span>' : ''}</div>
    <div class="muted">${esc(m.host.name)}${mine ? ' (you)' : ''} · ${m.invited} invited</div>${when}
    <div class="mt-chips">${chip(m.mode === 'class' ? 'Class' : 'Open', m.mode === 'class' ? 'primary' : 'info')}${m.lobby ? chip('Waiting room') : ''}${m.my_role !== 'guest' ? chip(m.my_role === 'host' ? 'Host' : 'Moderator', 'success') : ''}</div>
    <div class="mt-actions mt-extra"><button class="btn btn-secondary btn-sm" data-chat="${m.id}" data-title="${esc(m.title)}">💬 Chat</button>${m.recordings ? `<button class="btn btn-secondary btn-sm" data-recs="${m.id}" data-title="${esc(m.title)}">▶ Recordings (${m.recordings})</button>` : ''}<button class="btn btn-secondary btn-sm" data-notes="${m.id}" data-title="${esc(m.title)}">📝 My notes</button>${m.my_role !== 'guest' && (m.status !== 'scheduled' || m.invited) ? `<button class="btn btn-secondary btn-sm" data-att="${m.id}" data-code="${esc(m.code)}">📋 Attendance</button>` : ''}</div>
    <div class="mt-actions">${m.status !== 'ended' ? `<button class="btn btn-primary btn-sm" data-join="${m.id}">${m.status === 'live' ? 'Join' : mine ? 'Start' : 'Open'}</button><button class="btn btn-secondary btn-sm" data-copy="${esc(m.code)}">Copy link</button>` : ''}
      ${mine && m.status !== 'ended' ? `<button class="btn btn-secondary btn-sm" data-end="${m.id}">${m.status === 'live' ? 'End' : 'Cancel'}</button>` : ''}</div></div>`;
}

// ================================================================ create
function newMeetingModal() {
  const isT = Meet.role === 'teacher';
  openModal(`<h3>New meeting</h3><div class="portal-field"><label for="nm-title">Title *</label><input id="nm-title" maxlength="120" placeholder="${isT ? 'e.g. Physics: Thermodynamics, class 3A' : 'e.g. DBMS revision'}"></div>
    <fieldset class="chan"><legend>Type</legend>
      <label class="check"><input type="radio" name="nm-mode" value="class" checked> <span><b>Class</b>: everyone watches; you let people speak when they raise a hand. Best for 50+ people.</span></label>
      <label class="check"><input type="radio" name="nm-mode" value="open"> <span><b>Open meeting</b>: everyone can use camera and mic. Best for small groups.</span></label></fieldset>
    <div class="portal-grid"><div class="portal-field"><label for="nm-when">When</label><select id="nm-when"><option value="now">Start now</option><option value="later">Schedule for later</option></select></div>
      <div class="portal-field hidden" id="nm-at-row"><label for="nm-at">Date and time</label><input id="nm-at" type="datetime-local"></div></div>
    <label class="check"><input type="checkbox" id="nm-lobby" checked> Waiting room: people ask to join and I admit them (you can admit everyone at once)</label>
    <h4 class="gi-h">Invite people</h4><div id="nm-pick"></div>
    <p class="muted small">Only invited people can join, even with the link. Invited teachers can help moderate.</p>
    <div class="portal-error" id="nm-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="nm-go">Create</button></div>`);
  const picker = studentPicker(document.getElementById('nm-pick'), { audiencePrefix: isT ? 'mt' : null });
  document.getElementById('nm-when').onchange = e => document.getElementById('nm-at-row').classList.toggle('hidden', e.target.value !== 'later');
  document.getElementById('nm-go').onclick = ev => {
    const err = document.getElementById('nm-err'), title = document.getElementById('nm-title').value.trim(), later = document.getElementById('nm-when').value === 'later', at = document.getElementById('nm-at').value;
    if (!title) return void (err.textContent = 'Give the meeting a title');
    if (later && !at) return void (err.textContent = 'Pick the date and time');
    const body = { title, mode: document.querySelector('input[name=nm-mode]:checked').value, lobby: document.getElementById('nm-lobby').checked, member_ids: picker.ids(), scheduled_at: later ? new Date(at).toISOString() : null };
    const aud = picker.audience(); if (Object.keys(aud).length) body.audience = aud;
    if (!body.member_ids.length && !body.audience) return void (err.textContent = 'Invite at least one person');
    act(ev.target, async () => {
      const m = await Api.post('/api/meetings', body); closeModal(); await refreshMeetings();
      if (later) showToast('Meeting scheduled. Invitations sent.', 'success'); else joinMeeting(m.id);
    }, err);
  };
}

// ================================================================ join: get ready first, then (if there is a waiting room) ask to join, like Google Meet
async function joinMeeting(id) {
  clearInterval(Meet.joinTimer);
  let m; try { m = await Api.get(`/api/meetings/${id}`); } catch (e) { return void showToast(e.message, 'error', 6000); }
  if (m.status === 'ended') return void showToast('This meeting has ended.', 'info');
  prejoinModal(m, opts => enterMeeting(id, m, opts));
}
/** After the person pressed Join / Ask to join: wait for the host to start or admit them, then open the room. */
function enterMeeting(id, m, opts, again = false) {
  clearInterval(Meet.joinTimer); let retry = again;
  const attempt = async () => {
    let r; try { r = await Api.post(`/api/meetings/${id}/join${retry ? '?again=true' : ''}`); retry = false; } catch (e) { clearInterval(Meet.joinTimer); closeAsk(); showToast(e.message, 'error', 7000); return true; }
    if (r.state === 'ready') { clearInterval(Meet.joinTimer); closeAsk(); openMeetingRoom(r, opts); return true; }
    if (r.state === 'denied') { clearInterval(Meet.joinTimer); askScreen('denied', m, { again: () => enterMeeting(id, m, opts, true) }); return true; }
    askScreen(r.state, m, {}); return false;
  };
  attempt().then(done => { if (!done) Meet.joinTimer = setInterval(attempt, 3000); });
}
const closeAsk = () => document.getElementById('meet-ask')?.remove();
/** The full-page waiting screens: asking to join / waiting for the host to start / the host said no. */
function askScreen(state, m, { again } = {}) {
  let el = document.getElementById('meet-ask');
  if (!el) { el = document.createElement('div'); el.id = 'meet-ask'; el.className = 'meet-pre'; document.body.appendChild(el); }
  const T = { waiting: ['Asking to join…', 'Someone in the meeting will let you in soon.', true], not_started: ['Waiting for the host', 'The meeting has not started. You will join automatically when the host arrives.', true],
    denied: ["You can't join this meeting", 'Someone in the meeting denied your request to join.', false] }[state];
  el.innerHTML = `<div class="ask-box"><div class="ask-av" style="--av:${colorOf(Portal.user.name)}">${esc(Portal.user.name[0].toUpperCase())}</div><h2>${T[0]}</h2><p><b>${esc(m.title)}</b><br>${esc(m.host.name)}</p><p class="muted">${T[1]}</p>
    ${T[2] ? '<div class="spinner"></div>' : ''}<div class="pj-btns">${again ? '<button class="pj-join" id="ask-again">Ask again</button>' : ''}<button class="pj-cancel" id="ask-cancel">${state === 'denied' ? 'Back to meetings' : 'Cancel'}</button></div></div>`;
  el.querySelector('#ask-cancel').onclick = () => { clearInterval(Meet.joinTimer); closeAsk(); };
  el.querySelector('#ask-again')?.addEventListener('click', () => { closeAsk(); again(); });
}
/** "Ready to join?": camera preview, mic level meter and device pickers, like Google Meet. */
async function prejoinModal(m, go) {
  const canPub = m.can_publish, me = Portal.user, guestOpen = m.mode === 'open' && m.my_role === 'guest';
  const st = { mic: canPub && !guestOpen, cam: canPub && !guestOpen, micId: '', camId: '' }; let cam = null, mic = null, ctx = null, raf = 0;
  const el = document.createElement('div'); el.className = 'meet-pre'; el.id = 'meet-pre';
  el.innerHTML = `<div class="pj-wrap"><div><div class="pj-video"><video id="pj-video" autoplay playsinline muted hidden></video>
      <div class="pj-off" id="pj-off"><span class="pj-av" style="--av:${colorOf(me.name)}">${esc(me.name[0].toUpperCase())}</span><span id="pj-msg"></span></div>
      ${canPub ? `<div class="pj-ctl"><button class="round" id="pj-mic" aria-label="Microphone"></button><button class="round" id="pj-cam" aria-label="Camera"></button></div>` : ''}</div>
      ${canPub ? `<div class="pj-dev"><label>Microphone<select id="pj-micdev" aria-label="Microphone"></select></label><div class="pj-meter" title="Speak: the bar should move"><i id="pj-level"></i></div><p class="pj-hint" id="pj-hint"></p><button type="button" class="link-btn" id="pj-check">Camera or microphone not working? Run a check</button>
        <label>Camera<select id="pj-camdev" aria-label="Camera"></select></label></div>` : ''}</div>
    <div class="pj-side"><h2>Ready to join?</h2><p><b>${esc(m.title)}</b></p><p>${esc(m.host.name)} · ${m.mode === 'class' ? 'Class: you watch and can raise your hand to speak' : 'Open meeting'}</p>
      <div class="pj-btns"><button class="pj-join" id="pj-go">${m.lobby && m.my_role === 'guest' && m.my_state !== 'admitted' ? 'Ask to join' : 'Join now'}</button><button class="pj-cancel" id="pj-cancel">Cancel</button></div></div></div>`;
  document.body.appendChild(el);
  const $ = id => el.querySelector('#' + id);
  const stopCam = () => { cam?.getTracks().forEach(t => t.stop()); cam = null; };
  const stopMic = () => { cancelAnimationFrame(raf); mic?.getTracks().forEach(t => t.stop()); mic = null; ctx?.close().catch(() => { }); ctx = null; if ($('pj-level')) $('pj-level').style.width = '0'; };
  const hint = t => { if ($('pj-hint')) $('pj-hint').textContent = t || ''; };
  const devices = async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    const list = await navigator.mediaDevices.enumerateDevices(), fill = (id, kind, cur) => { const sel = $(id); if (!sel) return; const items = list.filter(d => d.kind === kind && d.deviceId);
      sel.innerHTML = items.length ? items.map((d, i) => `<option value="${esc(d.deviceId)}" ${d.deviceId === cur ? 'selected' : ''}>${esc(d.label || (kind === 'audioinput' ? 'Microphone ' : 'Camera ') + (i + 1))}</option>`).join('') : '<option value="">None found</option>'; };
    let saved = {}; try { saved = JSON.parse(localStorage.getItem('c365_media') || '{}'); } catch (e) { }
    st.micId = pickDevice(list.filter(d => d.kind === 'audioinput' && d.deviceId), st.micId, saved.micId, 'audioinput');
    st.camId = pickDevice(list.filter(d => d.kind === 'videoinput' && d.deviceId), st.camId, saved.camId, 'videoinput');   // skips the infrared camera that shows black
    fill('pj-micdev', 'audioinput', st.micId); fill('pj-camdev', 'videoinput', st.camId);
    if (!list.some(d => d.kind === 'audioinput' && d.deviceId)) hint(mediaProblem(Object.assign(new Error('none'), { name: 'NotFoundError' }), 'microphone'));
  };
  const startMic = async () => {                                         // opens the mic only to prove it works and drive the level meter
    stopMic(); hint('');
    try {
      mic = await navigator.mediaDevices.getUserMedia({ audio: st.micId ? { deviceId: { exact: st.micId } } : true });
      ctx = new (window.AudioContext || window.webkitAudioContext)(); const an = ctx.createAnalyser(); an.fftSize = 512; ctx.createMediaStreamSource(mic).connect(an); const buf = new Uint8Array(an.fftSize);
      const loop = () => { an.getByteTimeDomainData(buf); let peak = 0; for (const v of buf) peak = Math.max(peak, Math.abs(v - 128)); if ($('pj-level')) $('pj-level').style.width = Math.min(100, peak * 2.2) + '%'; raf = requestAnimationFrame(loop); }; loop();
      await devices();
    } catch (e) { st.mic = false; hint(mediaProblem(e, 'microphone')); stopMic(); }
  };
  const paint = async () => {
    if ($('pj-mic')) { $('pj-mic').classList.toggle('off', !st.mic); $('pj-mic').innerHTML = icon(st.mic ? 'mic' : 'micOff'); $('pj-mic').setAttribute('aria-pressed', st.mic); }
    if ($('pj-cam')) { $('pj-cam').classList.toggle('off', !st.cam); $('pj-cam').innerHTML = icon(st.cam ? 'cam' : 'camOff'); $('pj-cam').setAttribute('aria-pressed', st.cam); }
    if (canPub && st.cam && !cam) { try { $('pj-msg').textContent = 'Starting camera…'; const got = await acquireCamera(st.camId); cam = got.stream; if (got.id) st.camId = got.id; await devices(); if (got.note) hint(got.note); } catch (e) { st.cam = false; $('pj-msg').textContent = mediaProblem(e, 'camera'); return void paint(); } }
    if (!st.cam) stopCam();
    const v = $('pj-video'); v.srcObject = st.cam ? cam : null; v.hidden = !st.cam; $('pj-off').hidden = st.cam;
    if (!st.cam) $('pj-msg').textContent = canPub ? 'Camera is off' : 'You will watch. Raise your hand if you want to speak.';
    if ($('pj-mic')) { if (st.mic && !mic) await startMic(); else if (!st.mic) stopMic(); if (!st.mic && $('pj-mic')) { $('pj-mic').classList.add('off'); $('pj-mic').innerHTML = icon('micOff'); } }
  };
  $('pj-check')?.addEventListener('click', () => { stopCam(); stopMic(); mediaCheck(); });
  if ($('pj-mic')) $('pj-mic').onclick = () => { st.mic = !st.mic; paint(); };
  if ($('pj-cam')) $('pj-cam').onclick = () => { st.cam = !st.cam; paint(); };
  if ($('pj-micdev')) $('pj-micdev').onchange = e => { st.micId = e.target.value; st.mic = true; stopMic(); paint(); };
  if ($('pj-camdev')) $('pj-camdev').onchange = e => { st.camId = e.target.value; stopCam(); paint(); };
  const onDevices = () => { devices().then(() => { if (st.mic && !mic) startMic(); }); };            // plugging in a headset takes effect without reloading
  navigator.mediaDevices?.addEventListener?.('devicechange', onDevices);
  const done = () => { navigator.mediaDevices?.removeEventListener?.('devicechange', onDevices); stopCam(); stopMic(); el.remove(); };
  $('pj-cancel').onclick = done;
  $('pj-go').onclick = () => { const o = { mic: st.mic, cam: st.cam, micId: st.micId, camId: st.camId }; try { localStorage.setItem('c365_media', JSON.stringify({ micId: st.micId, camId: st.camId })); } catch (e) { } done(); go(o); };
  paint();
}

// join links: https://host/?meet=CODE  (opens the meeting after sign-in)
function openMeetingFromLink() {
  const code = new URLSearchParams(location.search).get('meet'); if (!code) return;
  history.replaceState(null, '', location.pathname);
  Api.get('/api/meetings').then(list => { const m = list.find(x => x.code === code); if (m) joinMeeting(m.id); else showToast('You are not invited to that meeting, or it has ended.', 'error', 6000); }).catch(() => { });
}
