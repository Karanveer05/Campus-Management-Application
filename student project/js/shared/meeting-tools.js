/* ====== MEETING TOOLS: private notes + screenshots, polls + Q&A, recording, meeting info, add people, attendance ====== */

// ======================================================================= screenshot of the meeting view
async function captureView() {
  const stage = document.getElementById('mr-stage'); if (!stage) throw new Error('Open the meeting first');
  const r = stage.getBoundingClientRect(), scale = Math.min(1.5, 1920 / Math.max(r.width, 1));
  const cv = document.createElement('canvas'); cv.width = Math.round(r.width * scale); cv.height = Math.round(r.height * scale);
  const c = cv.getContext('2d'); c.scale(scale, scale); c.fillStyle = '#202124'; c.fillRect(0, 0, r.width, r.height);
  const tiles = [...stage.querySelectorAll('.tile')].filter(t => t.offsetParent !== null).sort((a, b) => (a.classList.contains('pip') ? 1 : 0) - (b.classList.contains('pip') ? 1 : 0));
  for (const t of tiles) {
    const tr = t.getBoundingClientRect(), x = tr.left - r.left, y = tr.top - r.top, w = tr.width, h = tr.height;
    c.save(); c.beginPath(); c.roundRect(x, y, w, h, 8); c.clip(); c.fillStyle = '#3c4043'; c.fillRect(x, y, w, h);
    const v = t.querySelector('video');
    if (v && !t.classList.contains('novideo') && v.readyState >= 2 && v.videoWidth) {
      const k = (t.classList.contains('share') ? Math.min : Math.max)(w / v.videoWidth, h / v.videoHeight), dw = v.videoWidth * k, dh = v.videoHeight * k;
      c.drawImage(v, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
    } else if (t.querySelector('.tile-av span')) {
      const col = getComputedStyle(t.querySelector('.tile-av')).getPropertyValue('--av') || '#1a73e8', rad = Math.min(w, h) * 0.17;
      c.fillStyle = col.trim() || '#1a73e8'; c.beginPath(); c.arc(x + w / 2, y + h / 2, rad, 0, Math.PI * 2); c.fill();
      c.fillStyle = '#fff'; c.font = `500 ${rad}px Roboto, Arial`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(t.querySelector('.tile-av span').textContent, x + w / 2, y + h / 2 + 2);
    }
    const name = t.querySelector('.tile-name')?.textContent; if (name) { c.fillStyle = 'rgba(0,0,0,.55)'; c.fillRect(x, y + h - 28, w, 28); c.fillStyle = '#fff'; c.font = '500 13px Roboto, Arial'; c.textAlign = 'left'; c.textBaseline = 'middle'; c.fillText(name, x + 10, y + h - 14); }
    c.restore();
  }
  c.fillStyle = 'rgba(255,255,255,.75)'; c.font = '12px Roboto, Arial'; c.textAlign = 'right'; c.textBaseline = 'bottom'; c.fillText(`${Room.info.meeting.title} · ${new Date().toLocaleString()}`, r.width - 10, r.height - 6);
  return await new Promise((res, rej) => cv.toBlob(b => b ? res(b) : rej(new Error('Could not capture the screen')), 'image/png'));
}
async function takeScreenshot() {
  const blob = await captureView(), fd = new FormData(); fd.append('file', new File([blob], 'screenshot.png', { type: 'image/png' }));
  await Api.post(`/api/meetings/${Room.info.meeting.id}/shots`, fd);
  showToast('Screenshot saved in Notes & screenshots', 'success', 3500);
}

// ======================================================================= notes + screenshots (private)
const NS = { tab: 'notes' };
function drawNotes() {
  const side = document.getElementById('mr-side'); if (!side || Room.panel !== 'notes') return;
  side.innerHTML = `<div class="mr-side-h"><h3>Notes &amp; screenshots</h3><button class="mr-x" id="mr-close-side" aria-label="Close">${icon('close', 22)}</button></div><div id="ns-host" class="ns-host"></div>`;
  side.querySelector('#mr-close-side').onclick = () => setPanel(null);
  notesAndShots(side.querySelector('#ns-host'), Room.info.meeting.id, true);
}
/** Shared by the call panel and the "My notes" dialog after the meeting. */
function notesAndShots(host, mid, live) {
  host.innerHTML = `<p class="mr-note">Only you can see these.</p><div class="ns-tabs"><button class="ns-tab ${NS.tab === 'notes' ? 'on' : ''}" data-t="notes">Notes</button><button class="ns-tab ${NS.tab === 'shots' ? 'on' : ''}" data-t="shots">Screenshots</button></div><div class="ns-body"></div>`;
  host.querySelectorAll('.ns-tab').forEach(b => b.onclick = () => { NS.tab = b.dataset.t; notesAndShots(host, mid, live); });
  const body = host.querySelector('.ns-body'); NS.tab === 'notes' ? notesTab(body, mid) : shotsTab(body, mid, live);
}
async function notesTab(body, mid) {
  body.innerHTML = '<textarea id="ns-text" class="ns-text" placeholder="Write your notes here. They save by themselves." maxlength="20000" aria-label="Notes"></textarea><div class="ns-foot"><span class="muted small" id="ns-state">Loading…</span><button class="link-btn" id="ns-dl">Download .txt</button></div>';
  const ta = body.querySelector('#ns-text'), st = body.querySelector('#ns-state'); ta.disabled = true; let t, loaded = false;
  try { ta.value = (await Api.get(`/api/meetings/${mid}/notes`)).body; loaded = true; st.textContent = 'Saved'; } catch (e) { st.textContent = e.message; }
  ta.disabled = !loaded; if (loaded) ta.focus();
  const save = async () => { st.textContent = 'Saving…'; try { await Api.put(`/api/meetings/${mid}/notes`, { body: ta.value }); st.textContent = 'Saved'; } catch (e) { st.textContent = 'Could not save: ' + e.message; } };
  ta.oninput = () => { st.textContent = 'Typing…'; clearTimeout(t); t = setTimeout(save, 800); };
  body.querySelector('#ns-dl').onclick = () => { const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([ta.value], { type: 'text/plain' })), download: 'meeting-notes.txt' }); document.body.appendChild(a); a.click(); a.remove(); };
}
async function shotsTab(body, mid, live) {
  body.innerHTML = `${live ? '<button class="btn btn-primary btn-sm ns-snap" id="ns-snap">📸 Take screenshot</button>' : ''}<div class="ns-grid" id="ns-grid"><div class="skeleton"></div></div>`;
  const grid = body.querySelector('#ns-grid');
  const draw = async () => {
    let rows = []; try { rows = await Api.get(`/api/meetings/${mid}/shots`); } catch (e) { grid.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    grid.innerHTML = rows.length ? rows.map(s => `<div class="ns-shot"><img data-sid="${s.id}" alt="Screenshot"><div class="ns-shot-b"><small>${new Date(s.created_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</small><span><button class="link-btn" data-dl="${s.id}">Save</button> <button class="link-btn" data-del="${s.id}">Delete</button></span></div></div>`).join('') : '<p class="muted small">No screenshots yet.' + (live ? ' Use the button above to capture the meeting view.' : '') + '</p>';
    grid.querySelectorAll('img[data-sid]').forEach(async img => { const u = await fetchBlob(`/api/meetings/shots/${img.dataset.sid}/file`, 'ms' + img.dataset.sid); if (u) { img.src = u; img.onclick = () => window.open(u, '_blank', 'noopener'); } });
    grid.querySelectorAll('[data-dl]').forEach(b => b.onclick = () => openFile(`/api/meetings/shots/${b.dataset.dl}/file`, `meeting-screenshot-${b.dataset.dl}.png`));
    grid.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { if (await uiConfirm('Delete this screenshot?')) act(b, async () => { await Api.del(`/api/meetings/shots/${b.dataset.del}`); await draw(); }); });
  };
  body.querySelector('#ns-snap')?.addEventListener('click', e => act(e.target, async () => { await takeScreenshot(); await draw(); }));
  draw();
}
function myNotesModal(mid, title) {
  NS.tab = 'notes';
  openModal(`<h3>${esc(title)}: my notes</h3><div id="mn-host"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`);
  notesAndShots(document.getElementById('mn-host'), mid, false);
}

// ======================================================================= activities: polls + Q&A
const ACT = { tab: 'polls' };
function drawActivities() {
  const side = document.getElementById('mr-side'); if (!side || Room.panel !== 'activity') return;
  if (!side.querySelector('#act-body')) {
    side.innerHTML = `<div class="mr-side-h"><h3>Activities</h3><button class="mr-x" id="mr-close-side" aria-label="Close">${icon('close', 22)}</button></div>
      <div class="ns-tabs"><button class="ns-tab" data-t="polls">Polls</button><button class="ns-tab" data-t="qa">Q&amp;A</button></div><div class="act-body" id="act-body"></div>`;
    side.querySelector('#mr-close-side').onclick = () => setPanel(null);
    side.querySelectorAll('.ns-tab').forEach(b => b.onclick = () => { ACT.tab = b.dataset.t; drawActivities(); });
  }
  side.querySelectorAll('.ns-tab').forEach(b => b.classList.toggle('on', b.dataset.t === ACT.tab));
  ACT.tab === 'polls' ? drawPolls(side.querySelector('#act-body')) : drawQa(side.querySelector('#act-body'));
}
async function drawPolls(body) {
  const mid = Room.info.meeting.id; let polls = []; try { polls = await Api.get(`/api/meetings/${mid}/polls`); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (Room.panel !== 'activity' || ACT.tab !== 'polls') return;
  body.innerHTML = `${isMod() ? '<button class="btn btn-primary btn-sm" id="pl-new">＋ New poll</button>' : ''}${polls.length ? polls.map(p => { const max = Math.max(1, ...p.options.map(o => o.votes));
    return `<div class="poll-card ${p.open ? '' : 'closed'}"><b>${esc(p.question)}</b><small class="muted">${p.multiple ? 'Pick one or more' : 'Pick one'} · ${p.total_voters} vote${p.total_voters === 1 ? '' : 's'}${p.open ? '' : ' · closed'}</small>
      ${p.options.map(o => `<button class="pc-opt ${o.mine ? 'mine' : ''}" data-poll="${p.id}" data-opt="${o.id}" ${p.open ? '' : 'disabled'}><span class="pc-bar" style="width:${Math.round(o.votes * 100 / Math.max(1, p.total_voters))}%"></span><span class="pc-t">${o.mine ? '✔ ' : ''}${esc(o.text)}</span><b>${o.votes}</b></button>`).join('')}
      ${isMod() ? `<div class="pc-host">${p.open ? `<button class="link-btn" data-close="${p.id}">Close poll</button>` : ''}<button class="link-btn" data-delpoll="${p.id}">Delete</button></div>` : ''}</div>`; }).join('') : `<p class="muted small">${isMod() ? 'Start a poll to get quick answers from everyone.' : 'No polls yet. The host can start one.'}</p>`}`;
  body.querySelector('#pl-new')?.addEventListener('click', newPollModal);
  body.querySelectorAll('[data-opt]').forEach(b => b.onclick = () => {
    const p = polls.find(x => x.id == b.dataset.poll), id = +b.dataset.opt, mine = p.options.filter(o => o.mine).map(o => o.id);
    const next = p.multiple ? (mine.includes(id) ? mine.filter(i => i !== id) : [...mine, id]) : (mine.includes(id) ? [] : [id]);
    act(b, async () => { await Api.put(`/api/meetings/polls/${p.id}/vote`, { option_ids: next }); drawActivities(); });
  });
  body.querySelectorAll('[data-close]').forEach(b => b.onclick = () => act(b, async () => { await Api.post(`/api/meetings/polls/${b.dataset.close}/close`); drawActivities(); }));
  body.querySelectorAll('[data-delpoll]').forEach(b => b.onclick = async () => { if (await uiConfirm('Delete this poll and its votes?')) act(b, async () => { await Api.del(`/api/meetings/polls/${b.dataset.delpoll}`); drawActivities(); }); });
}
function newPollModal() {
  openModal(`<h3>New poll</h3><div class="portal-field"><label for="np-q">Question</label><input id="np-q" maxlength="200" placeholder="e.g. Did everyone understand entropy?"></div><div id="np-opts"></div>
    <button class="btn btn-secondary btn-sm" id="np-add">+ Add option</button><label class="check"><input type="checkbox" id="np-multi"> Allow more than one answer</label>
    <div class="portal-error" id="np-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="np-go">Start poll</button></div>`);
  const box = document.getElementById('np-opts'); let n = 0, defaults = ['Yes', 'No'];
  const add = () => { if (n >= 8) return; n++; box.insertAdjacentHTML('beforeend', `<div class="portal-field"><input class="np-opt" maxlength="100" placeholder="Option ${n}" aria-label="Option ${n}" value="${defaults[n - 1] || ''}"></div>`); };
  add(); add(); document.getElementById('np-add').onclick = add;
  document.getElementById('np-go').onclick = ev => {
    const options = [...document.querySelectorAll('.np-opt')].map(i => i.value.trim()).filter(Boolean), q = document.getElementById('np-q').value.trim(), err = document.getElementById('np-err');
    if (!q) return void (err.textContent = 'Write the question'); if (options.length < 2) return void (err.textContent = 'Give at least two options');
    act(ev.target, async () => { await Api.post(`/api/meetings/${Room.info.meeting.id}/polls`, { question: q, options, multiple: document.getElementById('np-multi').checked }); closeModal(); ACT.tab = 'polls'; if (Room.panel !== 'activity') setPanel('activity'); else drawActivities(); }, err);
  };
}
async function drawQa(body) {
  const mid = Room.info.meeting.id; let qs = []; try { qs = await Api.get(`/api/meetings/${mid}/questions`); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  if (Room.panel !== 'activity' || ACT.tab !== 'qa') return;
  const me = Portal.user.id;
  body.innerHTML = `${canChat() ? '<form class="qa-ask" id="qa-form"><input id="qa-in" maxlength="300" placeholder="Ask a question" autocomplete="off" aria-label="Ask a question"><button class="btn btn-primary btn-sm">Ask</button></form>' : '<p class="mc-off">🔒 Questions are off for guests.</p>'}
    ${qs.length ? qs.map(q => `<div class="qa-card ${q.answered ? 'done' : ''}"><div class="qa-t">${esc(q.text)}</div><small class="muted">${esc(q.author.name)}${q.answered ? ' · answered ✔' : ''}</small>
      <div class="qa-act"><button class="qa-up ${q.voted ? 'on' : ''}" data-up="${q.id}" aria-label="Upvote">▲ ${q.votes}</button>${isMod() ? `<button class="link-btn" data-ans="${q.id}" data-v="${q.answered ? 0 : 1}">${q.answered ? 'Mark open' : 'Mark answered'}</button>` : ''}${isMod() || q.author.id === me ? `<button class="link-btn" data-delq="${q.id}">Delete</button>` : ''}</div></div>`).join('') : '<p class="muted small">No questions yet.</p>'}`;
  body.querySelector('#qa-form')?.addEventListener('submit', e => { e.preventDefault(); const i = body.querySelector('#qa-in'), t = i.value.trim(); if (t) act(null, async () => { await Api.post(`/api/meetings/${mid}/questions`, { text: t }); drawActivities(); }); });
  body.querySelectorAll('[data-up]').forEach(b => b.onclick = () => act(b, async () => { await Api.put(`/api/meetings/questions/${b.dataset.up}/vote`); drawActivities(); }));
  body.querySelectorAll('[data-ans]').forEach(b => b.onclick = () => act(b, async () => { await Api.put(`/api/meetings/questions/${b.dataset.ans}/answered`, { answered: b.dataset.v === '1' }); drawActivities(); }));
  body.querySelectorAll('[data-delq]').forEach(b => b.onclick = () => act(b, async () => { await Api.del(`/api/meetings/questions/${b.dataset.delq}`); drawActivities(); }));
}
function onActivityData(d) {
  if (Room.panel === 'activity') drawActivities();
  else { Room.actBadge = (Room.actBadge || 0) + 1; drawBar(); if (d.kind === 'poll' && d.new) showToast(`📊 New poll: ${d.question}`, 'info', 6000); }
}

// ======================================================================= recording (the host's browser captures this tab and uploads it as it goes)
const Rec = { recorder: null, id: null, queue: Promise.resolve(), seq: 0, started: 0, disp: null, ctx: null, failed: false };
function recordingConsentModal() {
  openModal(`<h3>Record this meeting?</h3><p>Everyone in the meeting will see a red <b>Recording</b> badge. The video is saved in Campus and only invited people can watch it.</p>
    <p class="muted small">Your browser will ask what to share. Choose <b>This tab</b> and tick <b>Also share tab audio</b> so voices are captured.</p>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-danger" id="rc-go">Start recording</button></div>`);
  document.getElementById('rc-go').onclick = ev => { closeModal(); act(ev.target, startMeetingRecording); };
}
async function startMeetingRecording() {
  if (Rec.recorder) return;
  if (!navigator.mediaDevices?.getDisplayMedia || !window.MediaRecorder) throw new Error('This browser cannot record. Use Chrome or Edge on a computer.');
  let disp; try { disp = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 15 }, audio: true, preferCurrentTab: true, selfBrowserSurface: 'include', systemAudio: 'include' }); }
  catch (e) { throw new Error(e.name === 'NotAllowedError' ? 'Recording was cancelled. Choose "This tab" when your browser asks.' : 'Could not start screen capture: ' + e.message); }
  const ctx = new (window.AudioContext || window.webkitAudioContext)(), mix = ctx.createMediaStreamDestination();
  if (disp.getAudioTracks().length) ctx.createMediaStreamSource(new MediaStream(disp.getAudioTracks())).connect(mix);       // voices of everyone else (the tab's sound)
  const mic = Room.room.localParticipant.getTrackPublication(window.LivekitClient.Track.Source.Microphone)?.track?.mediaStreamTrack;
  if (mic) ctx.createMediaStreamSource(new MediaStream([mic])).connect(mix);                                                 // the host's own microphone
  const out = new MediaStream([...disp.getVideoTracks(), ...mix.stream.getAudioTracks()]);
  const mime = ['video/webm;codecs=vp8,opus', 'video/webm;codecs=vp9,opus', 'video/webm'].find(m => MediaRecorder.isTypeSupported(m));
  let rec; try { rec = await Api.post(`/api/meetings/${Room.info.meeting.id}/recording/start`); } catch (e) { disp.getTracks().forEach(t => t.stop()); ctx.close(); throw e; }
  Object.assign(Rec, { id: rec.id, queue: Promise.resolve(), seq: 0, started: Date.now(), disp, ctx, failed: false, recorder: new MediaRecorder(out, { mimeType: mime, videoBitsPerSecond: 1500000 }) });
  Rec.recorder.ondataavailable = e => { if (e.data?.size) Rec.queue = Rec.queue.then(() => uploadChunk(e.data)); };
  Rec.recorder.onstop = finishRecording;
  disp.getVideoTracks()[0].onended = () => stopMeetingRecording();                                                                 // the host clicked the browser's "Stop sharing"
  Rec.recorder.start(4000); drawBar();
}
async function uploadChunk(blob) {
  if (Rec.failed) return;
  const buf = await blob.arrayBuffer();
  for (let attempt = 0; attempt < 4; attempt++) {
    try {
      const r = await fetch(`${Api.base}/api/meetings/${Room.info.meeting.id}/recording/${Rec.id}/chunk?seq=${Rec.seq}`, { method: 'PUT', headers: { Authorization: 'Bearer ' + Api.token, 'Content-Type': 'application/octet-stream' }, body: buf });
      if (r.ok) { Rec.seq++; return; }
      if (r.status !== 0 && r.status < 500) { Rec.failed = true; showToast('Recording upload failed: ' + ((await r.json().catch(() => ({}))).detail || r.status), 'error', 8000); return; }
    } catch (e) { /* network blip: retry */ }
    await new Promise(res => setTimeout(res, 800 * (attempt + 1)));
  }
  Rec.failed = true; showToast('Recording stopped: the connection to the server kept failing.', 'error', 8000);
}
function stopMeetingRecording() { if (Rec.recorder && Rec.recorder.state !== 'inactive') Rec.recorder.stop(); }
async function finishRecording() {
  const mid = Room.info?.meeting.id, id = Rec.id, secs = Math.round((Date.now() - Rec.started) / 1000);
  Rec.disp?.getTracks().forEach(t => t.stop()); Rec.ctx?.close().catch(() => { }); Rec.recorder = null; drawBar();
  await Rec.queue;
  try { const r = await Api.post(`/api/meetings/${mid}/recording/stop`, { duration_s: secs }); showToast(r.saved && !Rec.failed ? 'Recording saved. Invited people can watch it from Meetings.' : 'Nothing was saved.', r.saved ? 'success' : 'info', 6000); } catch (e) { showToast(e.message, 'error'); }
  if (id !== undefined) Rec.id = null;
}
function setRecording(state) {
  Room.rec = state && state.on ? state : null;
  const el = document.getElementById('mr-rec'); const room = document.getElementById('meet-room'); if (!room) return;
  if (!Room.rec) { el?.remove(); return; }
  if (!el) room.insertAdjacentHTML('beforeend', '<div class="mr-rec" id="mr-rec" role="status"><i></i><span>Recording</span></div>');
  const e2 = document.getElementById('mr-rec'); if (e2) e2.title = `Recording started by ${Room.rec.by}`;
}
async function recordingsModal(mid, title) {
  openModal(`<h3>${esc(title)}: recordings</h3><div class="skeleton"></div>`);
  try {
    const rows = await Api.get(`/api/meetings/${mid}/recordings`), box = document.getElementById('modal-box');
    box.innerHTML = `<h3>${esc(title)}: recordings</h3>${rows.length ? rows.map(r => `<div class="lib-row"><b>${new Date(r.started_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</b><small class="muted">Recorded by ${esc(r.by)} · ${Math.floor(r.duration_s / 60)} min ${r.duration_s % 60}s · ${fmtSize(r.size)}</small>
      <span><button class="btn btn-primary btn-sm" data-watch="${r.id}">▶ Watch</button> ${r.can_delete ? `<button class="btn btn-secondary btn-sm" data-delrec="${r.id}">Delete</button>` : ''}</span></div>`).join('') : '<p class="muted">No recordings yet.</p>'}
      <div id="rec-player"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`;
    box.querySelectorAll('[data-watch]').forEach(b => b.onclick = () => act(b, async () => {
      const { url } = await Api.post(`/api/meetings/recordings/${b.dataset.watch}/url`);
      box.querySelector('#rec-player').innerHTML = `<video class="rec-video" controls autoplay playsinline src="${Api.base}${url}"></video><p class="muted small">Tip: recordings made in the browser may not let you jump ahead until they finish loading.</p>`;
    }));
    box.querySelectorAll('[data-delrec]').forEach(b => b.onclick = async () => { if (await uiConfirm('Delete this recording for everyone?')) act(b, async () => { await Api.del(`/api/meetings/recordings/${b.dataset.delrec}`); recordingsModal(mid, title); }); });
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`; }
}

// ======================================================================= meeting info, add people, attendance
function meetingInfoModal() {
  const m = Room.info.meeting, link = `${location.origin}/?meet=${m.code}`;
  openModal(`<h3>Meeting details</h3><p><b>${esc(m.title)}</b></p><p class="muted">${esc(m.host.name)} · ${m.mode === 'class' ? 'Class (viewers raise a hand to speak)' : 'Open meeting'} · ${m.invited} invited</p>
    <p class="muted">${whenLines(m).map(esc).join('<br>')}</p>
    <div class="portal-field"><label for="mi-link">Joining link (only invited people can use it)</label><div class="mi-copy"><input id="mi-link" readonly value="${esc(link)}"><button class="btn btn-secondary btn-sm" id="mi-copy">Copy</button></div></div>
    <p class="muted small">Code: <b>${esc(m.code)}</b></p><div class="modal-actions">${isMod() ? '<button class="btn btn-secondary" id="mi-add">Add people</button>' : ''}<button class="btn btn-primary" onclick="closeModal()">Done</button></div>`);
  document.getElementById('mi-copy').onclick = () => navigator.clipboard?.writeText(link).then(() => showToast('Link copied', 'success'), () => { document.getElementById('mi-link').select(); showToast('Press Ctrl+C to copy', 'info'); });
  document.getElementById('mi-add')?.addEventListener('click', addMeetingPeople);
}
function addMeetingPeople() {
  const isT = Portal.user.role === 'teacher';
  openModal(`<h3>Add people to the meeting</h3><div id="ap-pick"></div><p class="muted small">They get a notification and can join straight away.</p><div class="portal-error" id="ap-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ap-go">Invite</button></div>`);
  const picker = studentPicker(document.getElementById('ap-pick'), { audiencePrefix: isT ? 'mi' : null });
  document.getElementById('ap-go').onclick = ev => {
    const err = document.getElementById('ap-err'), body = { member_ids: picker.ids() }, aud = picker.audience(); if (Object.keys(aud).length) body.audience = aud;
    if (!body.member_ids.length && !body.audience) return void (err.textContent = 'Pick at least one person');
    act(ev.target, async () => { const r = await Api.post(`/api/meetings/${Room.info.meeting.id}/invite`, body); closeModal(); showToast(r.added ? `Invited ${r.added} ${r.added === 1 ? 'person' : 'people'}` : 'Everyone you picked was already invited', 'success'); Room.info.meeting.invited += r.added; }, err);
  };
}
/** The attendance sheet: everyone invited, present or absent, with the full details in the downloadable file. Works inside the call and afterwards. */
async function attendanceModal(mid = Room.info?.meeting.id, code = Room.info?.meeting.code) {
  const tz = -new Date().getTimezoneOffset();                                     // minutes ahead of UTC, so times in the file are the host's own local time
  openModal('<h3>Attendance</h3><div class="skeleton"></div>');
  try {
    const d = await Api.get(`/api/meetings/${mid}/attendance?tz=${tz}`), m = d.meeting, rows = d.rows;
    const chip = r => r.status === 'Present' ? (r.in_call ? '<span class="chip chip-success">In call</span>' : '<span class="chip chip-success">Present</span>') : r.status === 'Absent' ? '<span class="chip chip-danger">Absent</span>' : `<span class="chip">${esc(r.status)}</span>`;
    document.getElementById('modal-box').innerHTML = `<h3>Attendance: ${esc(m.title)}</h3>
      <div class="at-sum"><div><b>${m.invited}</b><small>Invited</small></div><div><b class="ok">${m.present}</b><small>Present</small></div><div><b class="bad">${m.absent}</b><small>Absent</small></div><div><b>${m.duration_min}</b><small>Minutes long</small></div></div>
      <p class="muted small">${m.started ? 'Started ' + esc(m.started) + ' (' + esc(m.timezone) + ')' : 'Not started yet'}. The downloaded file has every detail: ${d.identity ? 'email, CRN, URN, roll number, year, branch, section, ' : ''}first and last join times, minutes, attendance %, chat, questions and polls.</p>
      <div class="lib-body">${rows.length ? `<table class="data-table"><thead><tr><th>#</th><th>Name</th><th>Role</th><th>Status</th><th>First joined</th><th>Minutes</th><th>%</th></tr></thead><tbody>${rows.map((r, i) => `<tr><td>${i + 1}</td><td>${esc(r.name)}${d.identity && r.crn ? `<small class="muted"><br>CRN ${esc(r.crn)} · URN ${esc(r.urn)}</small>` : ''}</td><td>${esc(r.role)}</td><td>${chip(r)}</td><td>${esc(r.first_joined.slice(11, 16) || '-')}</td><td>${r.minutes}</td><td>${r.percent ?? '-'}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">Nobody was invited.</p>'}</div>
      <div class="modal-actions"><button class="btn btn-primary" id="at-csv">⬇ Download attendance sheet (CSV)</button><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`;
    document.getElementById('at-csv').onclick = () => downloadFile(`/api/meetings/${mid}/attendance.csv?tz=${tz}`, `attendance-${code || mid}.csv`);
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`; }
}

// ======================================================================= who is this person (tap a name)
/** One line under a name: class for students (and CRN / URN / roll when the viewer is a teacher), department for teachers. */
function personLine(info) {
  if (!info) return '';
  if (info.role === 'teacher') return `${esc(info.department || '')}${info.subjects?.length ? ' · ' + esc(info.subjects.join(', ')) : ''}`;
  const i = info.identity;
  return `${esc(info.klass || '')}${i ? ` · CRN ${esc(i.crn || '—')} · URN ${esc(i.urn || '—')} · Roll ${esc(i.roll_number || '—')}` : ''}`;
}
async function meetingPersonModal(uid) {
  openModal('<h3>Info</h3><div class="skeleton"></div>');
  try {
    const p = await Api.get('/api/chat/person/' + uid), i = p.identity, rows = [];
    if (p.role === 'teacher') rows.push(['Teacher ID', p.teacher_id], ['Department', p.department], ['Subjects', (p.subjects || []).join(', ')], ['Office hours', p.office_hours], ['Cabin', p.cabin], ['Email', p.contact]);
    else if (p.klass) rows.push(['Class', p.klass]);
    if (i) rows.push(['Year / Branch', `Year ${i.year} · ${i.branch}`], ['Section', i.section + (i.subsection ? '/' + i.subsection : '')], ['CRN', i.crn], ['URN', i.urn], ['Roll number', i.roll_number], ['Email', p.email]);
    rows.push(['Phone', p.phone || '']);
    document.getElementById('modal-box').innerHTML = `<div class="person-head">${Avatar.html(p.id, p.name, p.has_avatar, 72)}<div><h3>${esc(p.name)}</h3><div class="muted">${p.role === 'teacher' ? 'Teacher' : 'Student'}</div></div></div>
      ${p.bio ? `<p class="person-bio">${esc(p.bio)}</p>` : ''}<dl class="kv">${rows.filter(([, v]) => v).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
      <div class="modal-actions"><button class="btn btn-primary" onclick="closeModal()">Close</button></div>`;
    Avatar.hydrate(document.getElementById('modal-box'));
  } catch (e) { document.getElementById('modal-box').innerHTML = `<p class="portal-error">${esc(e.message)}</p><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`; }
}
