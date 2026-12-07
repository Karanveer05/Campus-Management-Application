/* ====== MEETING ROOM (Google Meet style): tiles, layouts, pin, present, chat, notes, activities, recording, people and host controls. Media via LiveKit. ====== */

const Room = { tileCap: 16, camId: '', camTried: null, warn: null, watchCam: null, watchMic: null, prevWait: 0, room: null, info: null, tiles: new Map(), panel: null, chat: [], unread: 0, actBadge: 0, timers: [], hands: new Set(), waiting: [], layout: 'auto', pinned: null, rec: null, peopleQ: '' };
const MAX_TILES = 12, MAX_TILED = 25, REACTIONS_IN_CALL = ['👍', '👏', '❤️', '😂', '😮', '🎉'];
const roleOf = p => { try { return JSON.parse(p.metadata || '{}'); } catch (e) { return {}; } };
const isMod = () => ['host', 'cohost'].includes(Room.info?.meeting.my_role);

const IC = {
  mic: 'M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3zm5.3-3c0 3-2.54 5.1-5.3 5.1S6.7 14 6.7 11H5c0 3.41 2.72 6.23 6 6.72V21h2v-3.28c3.28-.48 6-3.3 6-6.72h-1.7z',
  micOff: 'M19 11h-1.7c0 .74-.16 1.43-.43 2.05l1.23 1.23c.56-.98.9-2.09.9-3.28zm-4.02.17c0-.06.02-.11.02-.17V5c0-1.66-1.34-3-3-3S9 3.34 9 5v.18l5.98 5.99zM4.27 3L3 4.27l6.01 6.01V11c0 1.66 1.33 3 2.99 3 .22 0 .44-.03.65-.08l1.66 1.66c-.71.33-1.5.52-2.31.52-2.76 0-5.3-2.1-5.3-5.1H5c0 3.41 2.72 6.23 6 6.72V21h2v-3.28c.91-.13 1.77-.45 2.54-.9L19.73 21 21 19.73 4.27 3z',
  cam: 'M17 10.5V7c0-.55-.45-1-1-1H4c-.55 0-1 .45-1 1v10c0 .55.45 1 1 1h12c.55 0 1-.45 1-1v-3.5l4 4v-11l-4 4z',
  camOff: 'M21 6.5l-4 4V7c0-.55-.45-1-1-1H9.82L21 17.18V6.5zM3.27 2L2 3.27 4.73 6H4c-.55 0-1 .45-1 1v10c0 .55.45 1 1 1h12c.21 0 .39-.08.54-.18L19.73 21 21 19.73 3.27 2z',
  present: 'M21 3H3c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h5v2h8v-2h5c1.1 0 1.99-.9 1.99-2L23 5c0-1.1-.9-2-2-2zm0 14H3V5h18v12zm-5-6l-4-4-4 4h3v4h2v-4h3z',
  hand: 'M23 5.5V20c0 2.2-1.8 4-4 4h-7.3c-1.08 0-2.1-.43-2.85-1.19L1 14.83s1.26-1.23 1.3-1.25c.22-.19.49-.29.79-.29.22 0 .42.06.6.16.04.01 4.31 2.46 4.31 2.46V4c0-.83.67-1.5 1.5-1.5S11 3.17 11 4v7h1V1.5c0-.83.67-1.5 1.5-1.5S15 .67 15 1.5V11h1V2.5c0-.83.67-1.5 1.5-1.5S19 1.67 19 2.5V11h1V5.5c0-.83.67-1.5 1.5-1.5s1.5.67 1.5 1.5z',
  gear: 'M19.14 12.94c.04-.3.06-.61.06-.94 0-.32-.02-.64-.07-.94l2.03-1.58c.18-.14.23-.41.12-.61l-1.92-3.32c-.12-.22-.37-.29-.59-.22l-2.39.96c-.5-.38-1.03-.7-1.62-.94l-.36-2.54c-.04-.24-.24-.41-.48-.41h-3.84c-.24 0-.43.17-.47.41l-.36 2.54c-.59.24-1.13.57-1.62.94l-2.39-.96c-.22-.08-.47 0-.59.22L2.74 8.87c-.12.21-.08.47.12.61l2.03 1.58c-.05.3-.09.63-.09.94s.02.64.07.94l-2.03 1.58c-.18.14-.23.41-.12.61l1.92 3.32c.12.22.37.29.59.22l2.39-.96c.5.38 1.03.7 1.62.94l.36 2.54c.05.24.24.41.48.41h3.84c.24 0 .44-.17.47-.41l.36-2.54c.59-.24 1.13-.56 1.62-.94l2.39.96c.22.08.47 0 .59-.22l1.92-3.32c.12-.22.07-.47-.12-.61l-2.01-1.58zM12 15.6c-1.98 0-3.6-1.62-3.6-3.6s1.62-3.6 3.6-3.6 3.6 1.62 3.6 3.6-1.62 3.6-3.6 3.6z',
  smile: 'M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zM12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8zm3.5-9c.83 0 1.5-.67 1.5-1.5S16.33 8 15.5 8 14 8.67 14 9.5s.67 1.5 1.5 1.5zm-7 0c.83 0 1.5-.67 1.5-1.5S9.33 8 8.5 8 7 8.67 7 9.5 7.67 11 8.5 11zm3.5 6.5c2.33 0 4.31-1.46 5.11-3.5H6.89c.8 2.04 2.78 3.5 5.11 3.5z',
  chat: 'M20 2H4c-1.1 0-1.99.9-1.99 2L2 22l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zM6 9h12v2H6V9zm8 5H6v-2h8v2zm4-6H6V6h12v2z',
  people: 'M16 11c1.66 0 2.99-1.34 2.99-3S17.66 5 16 5c-1.66 0-3 1.34-3 3s1.34 3 3 3zm-8 0c1.66 0 2.99-1.34 2.99-3S9.66 5 8 5C6.34 5 5 6.34 5 8s1.34 3 3 3zm0 2c-2.33 0-7 1.17-7 3.5V19h14v-2.5c0-2.33-4.67-3.5-7-3.5zm8 0c-.29 0-.62.02-.97.05 1.16.84 1.97 1.97 1.97 3.45V19h6v-2.5c0-2.33-4.67-3.5-7-3.5z',
  dots: 'M12 8c1.1 0 2-.9 2-2s-.9-2-2-2-2 .9-2 2 .9 2 2 2zm0 2c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm0 6c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2z',
  leave: 'M12 9c-1.6 0-3.15.25-4.6.72v3.1c0 .39-.23.74-.56.9-.98.49-1.87 1.12-2.66 1.85-.18.18-.43.28-.7.28-.28 0-.53-.11-.71-.29L.29 13.08c-.18-.17-.29-.42-.29-.7 0-.28.11-.53.29-.71C3.34 8.78 7.46 7 12 7s8.66 1.78 11.71 4.67c.18.18.29.43.29.71 0 .28-.11.53-.29.71l-2.48 2.48c-.18.18-.43.29-.71.29-.27 0-.52-.11-.7-.28-.79-.73-1.68-1.36-2.66-1.85-.33-.16-.56-.51-.56-.9v-3.1C15.15 9.25 13.6 9 12 9z',
  close: 'M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z',
  send: 'M2.01 21L23 12 2.01 3 2 10l15 2-15 2z',
  block: 'M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zM4 12c0-4.42 3.58-8 8-8 1.85 0 3.55.63 4.9 1.69L5.69 16.9C4.63 15.55 4 13.85 4 12zm8 8c-1.85 0-3.55-.63-4.9-1.69L18.31 7.1C19.37 8.45 20 10.15 20 12c0 4.42-3.58 8-8 8z',
  info: 'M11 7h2v2h-2zm0 4h2v6h-2zm1-9C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 18c-4.41 0-8-3.59-8-8s3.59-8 8-8 8 3.59 8 8-3.59 8-8 8z',
  poll: 'M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zM9 17H7v-7h2v7zm4 0h-2V7h2v10zm4 0h-2v-4h2v4z',
  note: 'M14 2H6c-1.1 0-1.99.9-1.99 2L4 20c0 1.1.89 2 1.99 2H18c1.1 0 2-.9 2-2V8l-6-6zm2 16H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z',
  wait: 'M6 2v6h.01L6 8.01 10 12l-4 4 .01.01H6V22h12v-5.99h-.01L18 16l-4-4 4-3.99-.01-.01H18V2H6zm10 14.5V20H8v-3.5l4-4 4 4zm-4-5l-4-4V4h8v3.5l-4 4z',
  check: 'M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z',
  voice: 'M9 13c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0-6c1.1 0 2 .9 2 2s-.9 2-2 2-2-.9-2-2 .9-2 2-2zm0 8c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4zm-6 4c.22-.72 3.31-2 6-2 2.7 0 5.8 1.29 6 2H3zM15.08 7.05c.84 1.18.84 2.71 0 3.89l1.68 1.69c2.02-2.02 2.02-5.07 0-7.27l-1.68 1.69zM20.07 2l-1.63 1.63c2.77 3.02 2.77 7.56 0 10.74L20.07 16c3.9-3.89 3.91-9.95 0-14z',
  chevron: 'M7.41 15.41L12 10.83l4.59 4.58L18 14l-6-6-6 6z',
  shield: 'M12 1L3 5v6c0 5.55 3.84 10.74 9 12 5.16-1.26 9-6.45 9-12V5l-9-4zm0 10.99h7c-.53 4.12-3.28 7.79-7 8.94V12H5V6.3l7-3.11v8.99z',
  pin: 'M16 9V4h1c.55 0 1-.45 1-1s-.45-1-1-1H7c-.55 0-1 .45-1 1s.45 1 1 1h1v5c0 1.66-1.34 3-3 3v2h5.97v7l1 1 1-1v-7H19v-2c-1.66 0-3-1.34-3-3z',
};
const icon = (n, size = 24) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="${IC[n]}"/></svg>`;
const PALETTE = ['#1a73e8', '#188038', '#d93025', '#e37400', '#9334e6', '#007b83', '#a50e0e', '#3c4043'];
const colorOf = name => PALETTE[[...String(name)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7) % PALETTE.length];
const clock = () => new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });

async function openMeetingRoom(joined, start) {
  if (!window.LivekitClient) return void showToast('The meeting library failed to load. Refresh the page and try again.', 'error', 6000);
  const LK = window.LivekitClient;
  Object.assign(Room, { info: joined, tiles: new Map(), chat: [], unread: 0, actBadge: 0, hands: new Set(), panel: null, waiting: [], pinned: null, rec: null, peopleQ: '' });
  MC.reply = null; MC.file = null;
  try { const L = JSON.parse(localStorage.getItem('c365_layout') || '{}'); if (['auto', 'tiled', 'spotlight', 'sidebar'].includes(L.layout)) Room.layout = L.layout; if (L.cap >= 6 && L.cap <= 36) Room.tileCap = L.cap; } catch (e) { }
  const root = document.createElement('div'); root.id = 'meet-room'; root.className = 'meet-room';
  root.innerHTML = `<div class="mr-body"><main class="mr-stage" id="mr-stage"></main><aside class="mr-side hidden" id="mr-side"></aside></div>
    <div class="mr-ask-host" id="mr-ask"></div><div class="mr-warn-host" id="mr-warn"></div><div class="mr-audio" id="mr-audio"></div><div class="mr-float" id="mr-float"></div><footer class="mr-bar" id="mr-bar"></footer>`;
  document.body.appendChild(root); document.body.classList.add('in-meeting');
  const room = Room.room = new LK.Room({ adaptiveStream: true, dynacast: true, publishDefaults: { simulcast: true, videoSimulcastLayers: [LK.VideoPresets.h180, LK.VideoPresets.h360] }, videoCaptureDefaults: { resolution: LK.VideoPresets.h540 } });

  const redraw = () => { drawStage(); if (Room.panel === 'people') drawPeople(); if (Room.panel === 'waiting') drawWaiting(); if (Room.panel === 'host') drawHostControls(); drawBar(); startWatches(); };
  [LK.RoomEvent.TrackSubscribed, LK.RoomEvent.TrackUnsubscribed, LK.RoomEvent.TrackMuted, LK.RoomEvent.TrackUnmuted, LK.RoomEvent.LocalTrackPublished, LK.RoomEvent.LocalTrackUnpublished,
    LK.RoomEvent.ParticipantConnected, LK.RoomEvent.ParticipantDisconnected, LK.RoomEvent.TrackPublished, LK.RoomEvent.TrackUnpublished].forEach(ev => room.on(ev, redraw));
  room.on(LK.RoomEvent.TrackSubscribed, track => { if (track.kind === 'audio') document.getElementById('mr-audio')?.appendChild(track.attach()); });
  room.on(LK.RoomEvent.TrackUnsubscribed, track => track.detach().forEach(e => e.remove()));
  room.on(LK.RoomEvent.ParticipantMetadataChanged, () => { syncHands(); redraw(); });
  room.on(LK.RoomEvent.ParticipantPermissionsChanged, (_, p) => {
    if (p === room.localParticipant) { const can = room.localParticipant.permissions?.canPublish; showToast(can ? 'The host allowed you to speak. Turn on your mic.' : 'Your speaking permission was removed.', can ? 'success' : 'info', 5000); }
    redraw();                                                            // anyone's speaking right changed: the People buttons must show it
  });
  room.on(LK.RoomEvent.ActiveSpeakersChanged, sp => { const ids = new Set(sp.map(p => p.identity)); Room.tiles.forEach((t, id) => t.el.classList.toggle('speaking', ids.has(id))); });
  room.on(LK.RoomEvent.ConnectionQualityChanged, (q, p) => { if (p === room.localParticipant) document.getElementById('meet-room')?.setAttribute('data-q', q); });
  room.on(LK.RoomEvent.AudioPlaybackStatusChanged, () => { if (!room.canPlaybackAudio) showToast('Tap anywhere to turn on meeting sound', 'info', 4000); });
  room.on(LK.RoomEvent.DataReceived, (payload, p, _k, topic) => onData(payload, p, topic));
  // the network drops: the library tries to reconnect by itself; say so on screen instead of freezing silently
  [LK.RoomEvent.Reconnecting, LK.RoomEvent.SignalReconnecting].forEach(ev => room.on(ev, () => netBanner('Connection lost. Reconnecting… (the meeting goes on; you will be back in when the network returns)')));
  room.on(LK.RoomEvent.Reconnected, () => { netBanner(null); showToast('Reconnected', 'success', 2500); });
  room.on(LK.RoomEvent.Disconnected, reason => {
    const R = LK.DisconnectReason;
    const msg = reason === R.PARTICIPANT_REMOVED ? 'The host removed you from the meeting.' : reason === R.ROOM_DELETED ? 'The host ended the meeting.'
      : reason === R.DUPLICATE_IDENTITY ? 'You joined this meeting from another tab or device, so this one was closed.' : reason === R.CLIENT_INITIATED ? '' : null;
    const info = Room.info;
    closeMeetingRoom();
    if (msg === null) meetingLost(info.meeting.id);                              // the connection could not be saved: rejoin by itself when the network is back
    else if (msg) showToast(msg, 'info', 7000);
  });
  document.addEventListener('click', () => room.startAudio?.(), { once: true });
  document.addEventListener('fullscreenchange', drawBar);

  try {
    await room.connect(joined.url, joined.token);
    if (room.localParticipant.permissions?.canPublish) {
      if (start.mic) await room.localParticipant.setMicrophoneEnabled(true, start.micId ? { deviceId: start.micId } : undefined).catch(deviceError);
      if (start.cam) await startCameraSmart(room.localParticipant, start.camId).catch(deviceError);
    }
  } catch (e) { closeMeetingRoom(); return void showToast('Could not join the meeting: ' + (e.message || e) + '. Check that the meeting server is running.', 'error', 8000); }
  syncHands(); setRecording(joined.meeting.recording); loadChat(); redraw();
  Room.timers.push(setInterval(() => { const c = document.getElementById('mr-clock'); if (c) c.textContent = clock(); }, 20000));
  if (isMod()) Room.timers.push(setInterval(pollWaiting, 4000)), pollWaiting();
}
/** A plain-words reason a camera / microphone could not start, with what to do about it. */
function mediaProblem(e, what = 'camera or microphone') {
  const name = e?.name || '', text = String(e?.message || e);
  if (!window.isSecureContext || !navigator.mediaDevices) return `Your browser blocks the ${what} on this address. Open the site as http://localhost:8000 on this computer, or over https://.`;
  if (name === 'NotAllowedError' || /Permission|NotAllowed|denied/i.test(text)) return `The ${what} is blocked. Click the lock icon in the address bar, set it to Allow, then reload and join again. Also check Windows Settings > Privacy > ${what.includes('mic') ? 'Microphone' : 'Camera'}.`;
  if (name === 'NotFoundError' || /not found|Requested device/i.test(text)) return what.includes('mic') || what === 'camera or microphone' ? `No microphone was found on this computer. Connect a microphone or headset (for a Bluetooth headset, connect it first in Windows). If your laptop should have one: Windows Settings > System > Sound > Input must list a microphone; if it does not, open "More sound settings", right-click empty space, tick "Show disabled devices" and enable it. Then press Refresh in Settings.` : `No ${what} was found. Plug one in or choose another device in Settings (gear button).`;
  if (name === 'NotReadableError' || /in use|could not start|Starting audio|Starting video/i.test(text)) return `Another app is using your ${what}. Close it (Zoom, Teams, another tab) or pick a different device in Settings.`;
  return `Could not start your ${what}: ${text}`;
}
const deviceError = e => { const msg = mediaProblem(e); showToast(msg, 'error', 9000); setWarn(msg, 'error'); };

// ------------------------------------------------------------------------------- a warning that stays on screen until the problem is fixed
function setWarn(msg, kind = 'warn') {
  Room.warn = msg ? { msg, kind } : null;
  const host = document.getElementById('mr-warn'); if (!host) return;
  host.innerHTML = msg ? `<div class="mr-warn ${kind}" role="alert"><span>⚠</span><div>${esc(msg)}</div><button class="btn btn-secondary btn-sm" id="mw-fix">Fix it</button><button class="mr-icon-btn" id="mw-x" aria-label="Dismiss">${icon('close', 18)}</button></div>` : '';
  host.querySelector('#mw-fix')?.addEventListener('click', mediaCheck); host.querySelector('#mw-x')?.addEventListener('click', () => setWarn(null));
}
/** Is the camera really sending a picture, and does the microphone really hear something? Tell the person if not. */
function startWatches() {
  const lp = Room.room?.localParticipant; if (!lp) return; const S = window.LivekitClient.Track.Source;
  const cam = lp.getTrackPublication(S.Camera)?.track, mic = lp.getTrackPublication(S.Microphone)?.track;
  if (!cam || cam.isMuted) Room.watchCam = null; else if (Room.watchCam !== cam) { Room.watchCam = cam; watchPicture(cam); }
  if (!mic || mic.isMuted) Room.watchMic = null; else if (Room.watchMic !== mic) { Room.watchMic = mic; watchSound(mic); }
}
function watchPicture(track) {
  const cv = document.createElement('canvas'); cv.width = 24; cv.height = 14; const c = cv.getContext('2d', { willReadFrequently: true }); let bad = 0, tries = 0;
  const iv = setInterval(() => {
    if (Room.watchCam !== track || !Room.room) return clearInterval(iv);
    const v = Room.tiles.get(Room.room.localParticipant.identity)?.v; tries++;
    if (v && v.videoWidth) { c.drawImage(v, 0, 0, 24, 14); const d = c.getImageData(0, 0, 24, 14).data; let sum = 0; for (let i = 0; i < d.length; i += 4) sum += (d[i] + d[i + 1] + d[i + 2]) / 3; const avg = sum / (d.length / 4); if (avg < 7) bad++; else { if (Room.warn?.kind === 'black') setWarn(null); return clearInterval(iv); } }
    else bad++;
    if (bad >= 4) { clearInterval(iv); nextCamera().then(ok => { if (!ok) setWarn('Your camera is on but the picture is black. Check the privacy shutter and that nothing covers the lens. Many Windows laptops also list an "IR camera" that only shows black: choose another camera in Settings (gear).', 'black'); }); }
    else if (tries >= 10) clearInterval(iv);
  }, 1000);
}
function watchSound(track) {
  let quiet = 0;
  const iv = setInterval(() => {
    if (Room.watchMic !== track || !Room.room) return clearInterval(iv);
    const lvl = Room.room.localParticipant.audioLevel || 0;
    if (lvl > 0.02) { quiet = 0; if (Room.warn?.kind === 'silent') setWarn(null); return; }
    if (++quiet === 16) setWarn('Your microphone is on but the call hears nothing yet. Say something. If it stays silent, pick another microphone in Settings (gear). With a Bluetooth headset, choose the headset\'s own microphone.', 'silent');
  }, 500);
}
const chime = () => { try { const a = new (window.AudioContext || window.webkitAudioContext)(); [660, 880].forEach((f, i) => { const o = a.createOscillator(), g = a.createGain(); o.frequency.value = f; g.gain.setValueAtTime(0.0001, a.currentTime + i * 0.16); g.gain.exponentialRampToValueAtTime(0.12, a.currentTime + i * 0.16 + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, a.currentTime + i * 0.16 + 0.22); o.connect(g).connect(a.destination); o.start(a.currentTime + i * 0.16); o.stop(a.currentTime + i * 0.16 + 0.25); }); setTimeout(() => a.close(), 800); } catch (e) { } };

/** Which camera / microphone to use by default: the one remembered last time, else the first that is not an infrared (Windows Hello) camera. */
const VIRTUAL_CAM = /virtual|obs\b|snap camera|manycam|xsplit|nvidia broadcast|droidcam|iriun|epoccam/i, IR_CAM = /\b(ir|infrared|depth|hello)\b/i;
const camRank = d => (IR_CAM.test(d.label) ? 2 : VIRTUAL_CAM.test(d.label) ? 1 : 0);                 // real cameras first, then virtual ones, infrared last
const withTimeout = (p, ms, what) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(Object.assign(new Error(`${what} did not respond`), { name: 'Timeout' })), ms))]);
async function listCameras() {
  const get = async () => (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'videoinput' && d.deviceId);
  let l = await get();
  if (l.length && l.every(d => !d.label)) { try { (await withTimeout(navigator.mediaDevices.getUserMedia({ video: true }), 6000, 'The camera')).getTracks().forEach(t => t.stop()); } catch (e) { } l = await get(); }   // names stay hidden until permission was given once
  return l.sort((a, b) => camRank(a) - camRank(b));
}
/** Open a camera: the wanted one first, then the others, best first, skipping any that does not answer. Returns { stream, id, label, note }. */
async function acquireCamera(preferId) {
  const cams = await listCameras(); let order = preferId ? [...cams.filter(c => c.deviceId === preferId), ...cams.filter(c => c.deviceId !== preferId)] : cams, first = order[0], lastErr;
  if (!order.length) return { stream: await withTimeout(navigator.mediaDevices.getUserMedia({ video: true }), 8000, 'The camera'), id: '', label: '', note: '' };
  for (const c of order) {
    try {
      const stream = await withTimeout(navigator.mediaDevices.getUserMedia({ video: { deviceId: { exact: c.deviceId } } }), 7000, c.label || 'This camera');
      return { stream, id: c.deviceId, label: c.label, note: c !== first ? `“${first.label}” did not respond, so “${c.label}” is being used.` : '' };
    } catch (e) { lastErr = e; }
  }
  throw lastErr;
}
/** Turn the camera on in the call, skipping cameras that do not answer, and remember which one worked. */
async function startCameraSmart(lp, preferId) {
  const cams = await listCameras(), order = preferId ? [...cams.filter(c => c.deviceId === preferId), ...cams.filter(c => c.deviceId !== preferId)] : cams; let lastErr;
  if (!order.length) { await withTimeout(lp.setCameraEnabled(true), 9000, 'The camera'); return null; }
  for (const c of order) {
    try { await withTimeout(lp.setCameraEnabled(true, { deviceId: c.deviceId }), 8000, c.label || 'This camera'); Room.camId = c.deviceId; Room.camTried = new Set([c.deviceId]); if (c !== order[0]) showToast(`“${order[0].label}” did not respond, so “${c.label}” is being used.`, 'info', 7000); return c; }
    catch (e) { lastErr = e; try { await lp.setCameraEnabled(false); } catch (e2) { } }
  }
  throw lastErr;
}
/** The camera started but sends a black picture: move on to the next camera by ourselves. */
async function nextCamera() {
  const lp = Room.room?.localParticipant; if (!lp) return false;
  Room.camTried = Room.camTried || new Set(); const cams = (await listCameras()).filter(c => !Room.camTried.has(c.deviceId)); const c = cams[0]; if (!c) return false;
  Room.camTried.add(c.deviceId);
  try { await withTimeout(lp.setCameraEnabled(true, { deviceId: c.deviceId }), 8000, c.label); Room.camId = c.deviceId; showToast(`That camera showed a black picture, so we switched to “${c.label}”.`, 'info', 7000); return true; } catch (e) { return false; }
}
function pickDevice(list, current, saved, kind) {
  const ids = list.map(d => d.deviceId);
  if (current && ids.includes(current)) return current;
  if (saved && ids.includes(saved)) {                                   // a remembered choice, unless it is a virtual / infrared camera and a real one exists
    if (kind !== 'videoinput') return saved;
    const sd = list.find(d => d.deviceId === saved), best = [...list].sort((a, b) => camRank(a) - camRank(b))[0];
    if (!sd || !best || camRank(sd) <= camRank(best)) return saved;
  }
  if (kind === 'videoinput') { const best = [...list].sort((a, b) => camRank(a) - camRank(b))[0]; if (best) return best.deviceId; }
  return ids[0] || '';
}

/** A bar across the top of the meeting while the connection is being restored (null removes it). */
function netBanner(msg) {
  let el = document.getElementById('mr-net');
  if (!msg) return void el?.remove();
  const root = document.getElementById('meet-room'); if (!root) return;
  if (!el) { el = document.createElement('div'); el.id = 'mr-net'; el.className = 'mr-net'; el.setAttribute('role', 'status'); root.appendChild(el); }
  el.innerHTML = `<span class="spinner"></span><span>${esc(msg)}</span>`;
}
/** The meeting connection was lost for good: a screen that rejoins by itself once the browser is online again (mic and camera off), or on a click. */
function meetingLost(id) {
  closeAsk();
  const el = document.createElement('div'); el.id = 'meet-ask'; el.className = 'meet-pre';
  el.innerHTML = `<div class="ask-box"><h2>You lost the connection</h2><p class="muted" id="ml-text"></p><div class="spinner"></div>
    <div class="pj-btns"><button class="pj-join" id="ml-now">Rejoin now</button><button class="pj-cancel" id="ml-cancel">Back to meetings</button></div></div>`;
  document.body.appendChild(el);
  const text = () => { const t = el.querySelector('#ml-text'); if (t) t.textContent = navigator.onLine ? 'Rejoining the meeting…' : 'You are offline. You will rejoin automatically when your internet is back.'; };
  let tries = 0, timer = null;
  const stop = () => { clearTimeout(timer); window.removeEventListener('online', soon); window.removeEventListener('offline', text); };
  const rejoin = async () => {
    if (!document.getElementById('meet-ask')) return stop();
    if (!navigator.onLine) return text();
    tries++; text();
    let m; try { m = await Api.get(`/api/meetings/${id}`); }
    catch (e) { if (tries < 20) timer = setTimeout(rejoin, 5000); return; }                // the server is not reachable yet: keep trying for a while
    stop(); closeAsk();
    if (m.status === 'ended') return void showToast('The meeting ended while you were away.', 'info', 7000);
    enterMeeting(id, m, { mic: false, cam: false });                                        // back in muted, like a fresh join; turn them on again from the bar
    showToast('Rejoined. Your microphone and camera are off: turn them on when you are ready.', 'info', 7000);
  };
  const soon = () => { clearTimeout(timer); timer = setTimeout(rejoin, 1500); };
  window.addEventListener('online', soon); window.addEventListener('offline', text);
  el.querySelector('#ml-now').onclick = () => { clearTimeout(timer); rejoin(); };
  el.querySelector('#ml-cancel').onclick = () => { stop(); closeAsk(); };
  text(); if (navigator.onLine) soon();
}
function closeMeetingRoom() {
  Room.timers.forEach(clearInterval); Room.timers = [];
  document.removeEventListener('fullscreenchange', drawBar);
  stopMeetingRecording();                                                       // finishes the upload and tells the server
  const mid = Room.info?.meeting.id;
  if (mid && Api.token) fetch(`${Api.base}/api/meetings/${mid}/leave`, { method: 'POST', keepalive: true, headers: { Authorization: 'Bearer ' + Api.token } }).catch(() => { });   // attendance
  try { Room.room?.disconnect(); } catch (e) { }
  if (document.fullscreenElement) document.exitFullscreen().catch(() => { });
  if (document.pictureInPictureElement) document.exitPictureInPicture().catch(() => { });
  document.getElementById('meet-room')?.remove(); document.body.classList.remove('in-meeting'); Room.room = null;
  if (typeof refreshMeetings === 'function') refreshMeetings();
}

// ------------------------------------------------------------------------------- stage (tiles)
const everyone = () => { const r = Room.room; return r ? [r.localParticipant, ...r.remoteParticipants.values()] : []; };
function syncHands() {
  const before = Room.hands, now = everyone().filter(p => roleOf(p).hand);
  Room.hands = new Set(now.map(p => p.identity));
  if (isMod()) now.filter(p => !before.has(p.identity) && p !== Room.room.localParticipant).forEach(p => showToast(`${p.name} raised a hand`, 'info', 4000));
}
const gridShape = n => n <= 1 ? [1, 1] : n === 2 ? [2, 1] : n <= 4 ? [2, 2] : n <= 6 ? [3, 2] : n <= 9 ? [3, 3] : n <= 12 ? [4, 3] : n <= 16 ? [4, 4] : n <= 20 ? [5, 4] : n <= 25 ? [5, 5] : n <= 30 ? [6, 5] : [6, 6];

/** Layouts like Meet: auto (grid, or spotlight when someone presents / is pinned), tiled (everyone), spotlight (one big tile), sidebar (one big tile + strip). */
function drawStage() {
  const stage = document.getElementById('mr-stage'); if (!stage || !Room.room) return;
  const all = everyone(), LK = window.LivekitClient, me = Room.room.localParticipant, lay = Room.layout;
  const share = all.find(p => p.getTrackPublication(LK.Track.Source.ScreenShare)?.track);
  const shows = p => p.isCameraEnabled || p.isMicrophoneEnabled || ['host', 'cohost'].includes(roleOf(p).role) || p === me || p.isScreenShareEnabled;
  let list = all.filter(p => shows(p) || p.identity === Room.pinned).sort((a, b) => (b.isSpeaking - a.isSpeaking) || (b.isCameraEnabled - a.isCameraEnabled) || (a === me ? -1 : 0));
  const pinned = list.find(p => p.identity === Room.pinned) || null; if (!pinned) Room.pinned = null;
  const cap = Room.tileCap, hidden = Math.max(0, list.length - cap); list = list.slice(0, cap);
  const mainPerson = pinned || (lay === 'spotlight' || lay === 'sidebar' ? (list.find(p => p !== me) || me) : null);
  const focus = share ? 'share' : mainPerson ? 'person' : null, only = lay === 'spotlight' && focus;
  const pip = !focus && lay !== 'tiled' && list.length === 2 && list.includes(me);                 // 1-to-1: your own picture floats in the corner, like Meet
  const gridCount = pip ? 1 : list.length, [cols, rows] = gridShape(gridCount + (hidden ? 1 : 0));
  stage.className = 'mr-stage' + (focus ? ' spotlight' : '') + (only ? ' focus-only' : ''); stage.style.setProperty('--cols', cols); stage.style.setProperty('--rows', rows);
  const keep = new Set();
  const place = (id, build, update) => { keep.add(id); let t = Room.tiles.get(id); if (!t) { t = build(); Room.tiles.set(id, t); } update(t); stage.appendChild(t.el); return t; };
  if (share) place('share:' + share.identity, () => mkTile('share'), t => { fillVideo(t, share, LK.Track.Source.ScreenShare, `${share.name} is presenting`); t.el.classList.add('main'); });
  list.forEach(p => {
    const isMain = focus === 'person' && p === mainPerson, t = place(p.identity, () => mkTile('cam'), t => fillVideo(t, p, LK.Track.Source.Camera, p === me ? 'You' : p.name));
    t.el.classList.toggle('main', isMain); t.el.classList.toggle('pip', pip && p === me); t.el.classList.toggle('pinned', p.identity === Room.pinned); t.el.dataset.id = p.identity;
    const other = p !== me && !['host', 'cohost'].includes(roleOf(p).role);
    t.pin.setAttribute('aria-label', p.identity === Room.pinned ? 'Unpin' : 'Pin to the screen'); t.pin.title = t.pin.getAttribute('aria-label');
    t.mute.hidden = !(isMod() && other && p.isMicrophoneEnabled); t.rm.hidden = !(isMod() && other);
  });
  Room.tiles.forEach((t, id) => { if (!keep.has(id)) { t.el.remove(); Room.tiles.delete(id); } else if (id.startsWith('share:')) t.el.classList.add('main'); });
  stage.querySelector('.tile-more')?.remove();
  if (hidden) stage.insertAdjacentHTML('beforeend', `<button class="tile tile-more" id="mr-more-tiles">+${hidden}<small>others · open People</small></button>`);
  stage.querySelector('#mr-more-tiles')?.addEventListener('click', () => { if (Room.panel !== 'people') setPanel('people'); });
  if (!list.length && !share) stage.innerHTML = '<div class="mr-empty">Waiting for others…</div>';
}
function mkTile(kind) {
  const el = document.createElement('div'); el.className = 'tile ' + kind;
  el.innerHTML = `<video autoplay playsinline muted></video><div class="tile-av"><span></span></div><span class="tile-hand" hidden></span><span class="tile-mic" hidden></span><div class="tile-name"></div>${kind === 'cam' ? `<div class="tile-ctl"><button class="tc-pin" aria-label="Pin to the screen" title="Pin to the screen">${icon('pin', 20)}</button><button class="tc-mute" aria-label="Mute" title="Mute" hidden>${icon('micOff', 20)}</button><button class="tc-rm" aria-label="Remove from call" title="Remove from call" hidden>${icon('block', 20)}</button></div>` : ''}`;
  const q = c => el.querySelector(c) || document.createElement('i');
  const t = { el, v: el.querySelector('video'), av: el.querySelector('.tile-av span'), avBox: el.querySelector('.tile-av'), name: el.querySelector('.tile-name'), mic: el.querySelector('.tile-mic'), hand: el.querySelector('.tile-hand'), pin: q('.tc-pin'), mute: q('.tc-mute'), rm: q('.tc-rm'), attached: null };
  t.pin.onclick = e => { e.stopPropagation(); toggleTilePin(el.dataset.id); };
  t.mute.onclick = e => { e.stopPropagation(); act(t.mute, () => Api.post(`/api/meetings/${Room.info.meeting.id}/mute/${el.dataset.id}`)); };
  t.rm.onclick = async e => { e.stopPropagation(); const p = everyone().find(x => x.identity === el.dataset.id); if (p && await uiConfirm(`Remove ${p.name} from the meeting?`)) act(t.rm, () => Api.post(`/api/meetings/${Room.info.meeting.id}/remove/${el.dataset.id}`)); };
  return t;
}
function toggleTilePin(id) { Room.pinned = Room.pinned === id ? null : id; drawStage(); if (Room.panel === 'people') drawPeople(); }
function fillVideo(t, p, source, label) {
  const pub = p.getTrackPublication(source), track = pub?.track, on = !!track && !pub.isMuted;
  if (on && t.attached !== track) { t.attached?.detach(t.v); track.attach(t.v); t.attached = track; }
  if (!on && t.attached) { t.attached.detach(t.v); t.attached = null; }
  t.el.classList.toggle('novideo', !on); t.av.textContent = (p.name || '?').trim().charAt(0).toUpperCase(); t.avBox.style.setProperty('--av', colorOf(p.name)); t.name.textContent = label;
  const isCam = source === window.LivekitClient.Track.Source.Camera;
  t.mic.hidden = !(isCam && !p.isMicrophoneEnabled); t.mic.innerHTML = t.mic.hidden ? '' : icon('micOff', 16);
  const hand = Room.hands.has(p.identity); t.hand.hidden = !hand; t.hand.innerHTML = hand ? icon('hand', 16) + '<span>' + esc(p === Room.room.localParticipant ? 'You' : p.name.split(' ')[0]) + '</span>' : '';
  t.v.muted = true;
}

// ------------------------------------------------------------------------------- people panel
function drawPeople() {
  const side = document.getElementById('mr-side'); if (!side || Room.panel !== 'people') return;
  if (!side.querySelector('#mr-plist')) {                                 // the search box lives outside the list so typing is never interrupted
    side.innerHTML = `<div class="mr-side-h"><h3>People</h3><button class="mr-x" id="mr-close-side" aria-label="Close">${icon('close', 22)}</button></div>
      ${isMod() ? '<div class="mr-hostbar"><button class="btn btn-primary btn-sm" id="mr-addp">＋ Add people</button><span class="mr-share-hint muted small">Invite more people to this meeting</span></div>' : ''}
      <div class="mr-search"><input id="mr-psearch" type="search" placeholder="Search for people" aria-label="Search for people" autocomplete="off" value="${esc(Room.peopleQ)}"></div><div id="mr-pwait"></div><div class="mr-sec" id="mr-pcount"></div><div class="mr-list" id="mr-plist"></div>`;
    side.querySelector('#mr-close-side').onclick = () => setPanel(null);
    side.querySelector('#mr-psearch').oninput = e => { Room.peopleQ = e.target.value; drawPeople(); };
  }
  const q = Room.peopleQ.trim().toLowerCase(), me = Room.room.localParticipant, m = Room.info.meeting;
  const rows = everyone().filter(p => !q || p.name.toLowerCase().includes(q)).sort((a, b) => (Room.hands.has(b.identity) - Room.hands.has(a.identity)) || a.name.localeCompare(b.name));
  side.querySelector('#mr-pwait').innerHTML = !isMod() ? '' : `<div class="mr-wait"><div class="mr-sec"><b>Waiting room${Room.waiting.length ? ` (${Room.waiting.length})` : ''}</b>${Room.waiting.length > 1 ? '<button class="link-btn" id="mr-admit-all">Admit all</button>' : ''}</div>
    <label class="mr-lobby"><input type="checkbox" id="mr-lobby" ${m.lobby ? 'checked' : ''}><span>${m.lobby ? 'On: people ask to join and you let them in' : 'Off: invited people join straight away'}</span></label>
    ${Room.waiting.length ? Room.waiting.map(waitRow).join('') : `<p class="mr-empty-wait">${m.lobby ? 'Nobody is waiting. People who ask to join will appear here.' : 'Turn the waiting room on to let people in one by one.'}</p>`}</div>`;
  side.querySelector('#mr-pcount').innerHTML = `<b>In the meeting (${everyone().length})</b>`;
  side.querySelector('#mr-plist').innerHTML = rows.length ? rows.map(p => peopleRow(p, me, m)).join('') : '<p class="muted small" style="padding:8px 20px">Nobody matches.</p>';
  const mid = m.id, call = (btn, fn) => act(btn, async () => { await fn(); await pollWaiting(); });
  side.querySelectorAll('[data-admit]').forEach(b => b.onclick = () => call(b, () => Api.post(`/api/meetings/${mid}/admit/${b.dataset.admit}`)));
  side.querySelectorAll('[data-deny]').forEach(b => b.onclick = () => call(b, () => Api.post(`/api/meetings/${mid}/deny/${b.dataset.deny}`)));
  side.querySelector('#mr-admit-all')?.addEventListener('click', e => call(e.target, () => Api.post(`/api/meetings/${mid}/admit-all`)));
  side.querySelector('#mr-addp')?.addEventListener('click', addMeetingPeople);
  side.querySelector('#mr-lobby')?.addEventListener('change', e => act(e.target, async () => { const d = await Api.put(`/api/meetings/${mid}/settings`, { lobby: e.target.checked }); m.lobby = d.lobby; showToast(d.lobby ? 'Waiting room on: new people wait for you to let them in' : 'Waiting room off: people join straight away', 'success'); drawPeople(); }));
  side.querySelectorAll('[data-more]').forEach(b => b.onclick = e => { e.stopPropagation(); personMenu(b, b.dataset.more); });
  side.querySelectorAll('[data-person]').forEach(b => b.onclick = () => meetingPersonModal(+b.dataset.person));
  side.querySelectorAll('[data-speak]').forEach(b => b.onclick = () => act(b, async () => { await Api.post(`/api/meetings/${mid}/speaker/${b.dataset.speak}`, { on: b.dataset.on === '1' }); }));
}
async function pollWaiting() {
  try { const d = await Api.get('/api/meetings/' + Room.info.meeting.id); Room.waiting = d.waiting || []; Object.assign(Room.info.meeting, { lobby: d.lobby, locked: d.locked, chat_on: d.chat_on, present_on: d.present_on }); } catch (e) { return; }
  if (Room.waiting.length > Room.prevWait) chime();
  Room.prevWait = Room.waiting.length; drawAsk(); if (Room.panel === 'people') drawPeople(); if (Room.panel === 'waiting') drawWaiting(); drawBar();
}
/** Meet shows "Someone wants to join" in a small card; same here, one person at a time. */
function drawAsk() {
  const box = document.getElementById('mr-ask'); if (!box) return;
  const w = Room.waiting[0];
  if (!w || Room.panel === 'people') { box.innerHTML = ''; return; }                    // the People panel already lists them
  box.innerHTML = `<div class="mr-ask"><div class="mr-ask-t"><i class="mr-dot" style="--av:${colorOf(w.name)}">${esc(w.name[0])}</i><div><button class="mr-ask-name" data-ask-person="${w.id}"><b>${esc(w.name)}</b></button> wants to join this call<div class="mr-ask-info">${personLine(w.info)}</div></div></div>
    <div class="mr-ask-b">${Room.waiting.length > 1 ? `<button class="link-btn" id="mr-ask-all">View all (${Room.waiting.length})</button>` : '<span></span>'}<span><button class="btn btn-secondary btn-sm" data-ask-deny="${w.id}">Deny entry</button> <button class="btn btn-primary btn-sm" data-ask-admit="${w.id}">Admit</button></span></div></div>`;
  const id = Room.info.meeting.id, go = (b, path) => act(b, async () => { await Api.post(path); await pollWaiting(); });
  box.querySelector('[data-ask-person]').onclick = () => meetingPersonModal(w.id);
  box.querySelector('#mr-ask-all')?.addEventListener('click', () => setPanel('people'));
  box.querySelector('[data-ask-admit]').onclick = e => go(e.target, `/api/meetings/${id}/admit/${w.id}`);
  box.querySelector('[data-ask-deny]').onclick = e => go(e.target, `/api/meetings/${id}/deny/${w.id}`);
}

// ------------------------------------------------------------------------------- live messages from the server and from other people
function onData(payload, p, topic) {
  let d; try { d = JSON.parse(new TextDecoder().decode(payload)); } catch (e) { return; }
  if (topic === 'chat') onChatData(d);
  else if (topic === 'activity') onActivityData(d);
  else if (topic === 'react' && REACTIONS_IN_CALL.includes(d.e)) floatEmoji(d.e, p?.name);
  else if (topic === 'recording') { const was = !!Room.rec; setRecording(d); if (d.on && !was) showToast(`${d.by} started recording this meeting`, 'info', 6000); else if (!d.on && was) showToast('Recording stopped', 'info', 4000); }
  else if (topic === 'settings') { Object.assign(Room.info.meeting, d); if (Room.panel === 'chat') drawMeetingComposer(); if (Room.panel === 'activity') drawActivities(); if (Room.panel === 'host') drawHostControls(); drawBar(); }
}
function floatEmoji(e, name) {
  const host = document.getElementById('mr-float'); if (!host) return;
  const s = document.createElement('span'); s.className = 'float-emoji'; s.textContent = e; s.title = name || ''; s.style.left = 4 + Math.random() * 18 + '%'; host.appendChild(s); setTimeout(() => s.remove(), 2800);
}
function setPanel(name) {
  Room.panel = Room.panel === name ? null : name; const side = document.getElementById('mr-side'); if (!side) return;
  side.classList.toggle('hidden', !Room.panel); side.innerHTML = '';
  if (Room.panel === 'chat') { Room.unread = 0; drawChat(); document.getElementById('mr-chat-in')?.focus(); }
  else if (Room.panel === 'people') drawPeople(); else if (Room.panel === 'waiting') drawWaiting(); else if (Room.panel === 'host') drawHostControls(); else if (Room.panel === 'notes') drawNotes(); else if (Room.panel === 'activity') { Room.actBadge = 0; drawActivities(); }
  drawBar(); drawAsk(); setTimeout(drawStage, 0);
}

// ------------------------------------------------------------------------------- bottom bar
function drawBar() {
  const bar = document.getElementById('mr-bar'); if (!bar || !Room.room) return;
  const lp = Room.room.localParticipant, can = !!lp.permissions?.canPublish, m = Room.info.meeting, hand = Room.hands.has(lp.identity), mod = isMod(), n = everyone().length;
  const handsUp = [...Room.hands].filter(i => i !== lp.identity).length, attention = mod ? Room.waiting.length + handsUp : 0;
  const b = (id, ic, label, { on = false, off = false, badge = 0, cls = '', quiet = false } = {}) => `<button class="mr-btn ${cls} ${on ? 'on' : ''} ${off ? 'off' : ''}" id="${id}" aria-label="${label}" aria-pressed="${on}" title="${label}">${icon(ic)}${badge ? `<span class="mr-badge ${quiet ? 'quiet' : ''}">${badge}</span>` : ''}</button>`;
  const split = (id, ic, label, isOff, devKind) => `<div class="mr-split ${isOff ? 'off' : ''}"><button class="mr-btn main ${isOff ? 'off' : ''}" id="${id}" aria-label="${label}" aria-pressed="${isOff}" title="${label}">${icon(ic)}</button><button class="mr-btn chev" id="${id}-dev" data-dev="${devKind}" aria-label="${devKind === 'mic' ? 'Audio settings' : 'Video settings'}" title="${devKind === 'mic' ? 'Audio settings' : 'Video settings'}">${icon('chevron', 18)}</button></div>`;
  bar.innerHTML = `<div class="mr-left"><span id="mr-clock">${clock()}</span><i></i><span class="mr-code">${esc(m.code)}</span><span id="mr-count" class="mr-count">${n} here</span></div>
    <div class="mr-mid">${can ? split('mr-mic', lp.isMicrophoneEnabled ? 'mic' : 'micOff', lp.isMicrophoneEnabled ? 'Turn off microphone' : 'Turn on microphone', !lp.isMicrophoneEnabled, 'mic') + split('mr-cam', lp.isCameraEnabled ? 'cam' : 'camOff', lp.isCameraEnabled ? 'Turn off camera' : 'Turn on camera', !lp.isCameraEnabled, 'cam') : ''}
      ${b('mr-react', 'smile', 'Send a reaction')}${can && (mod || m.present_on) ? b('mr-share', 'present', lp.isScreenShareEnabled ? 'Stop presenting' : 'Present now', { on: lp.isScreenShareEnabled }) : ''}${b('mr-hand', 'hand', hand ? 'Lower hand' : 'Raise hand', { on: hand })}${b('mr-more', 'dots', 'More options')}${b('mr-leave', 'leave', 'Leave call', { cls: 'leave' })}</div>
    <div class="mr-right">${b('mr-info', 'info', 'Meeting details')}${b('mr-people', 'people', 'People', { on: Room.panel === 'people', badge: attention || n, quiet: !attention })}${b('mr-chat', 'chat', 'Chat with everyone', { on: Room.panel === 'chat', badge: Room.unread })}${b('mr-activity', 'poll', 'Activities: polls and questions', { on: Room.panel === 'activity', badge: Room.actBadge })}${b('mr-notes', 'note', 'Notes and screenshots (private)', { on: Room.panel === 'notes' })}${mod ? b('mr-host', 'shield', 'Host controls', { on: Room.panel === 'host' }) : ''}</div>`;
  const $ = id => bar.querySelector('#' + id), toggle = async (fn, what = 'camera or microphone') => {
    const slow = setTimeout(() => showToast(`Your browser has not answered yet. Look near the address bar for a "${what}" permission box and choose Allow. If there is none, open More options > Settings > Check my camera and microphone.`, 'info', 14000), 3500);
    try { await fn(); if (Room.warn?.kind === 'error') setWarn(null); } catch (e) { deviceError(e); } finally { clearTimeout(slow); }
    drawBar(); drawStage();
  };
  if ($('mr-mic')) $('mr-mic').onclick = () => toggle(async () => { await lp.setMicrophoneEnabled(!lp.isMicrophoneEnabled); if (lp.isMicrophoneEnabled && !lp.getTrackPublication(window.LivekitClient.Track.Source.Microphone)?.track) throw new Error('Starting audio failed'); }, 'microphone');
  if ($('mr-cam')) $('mr-cam').onclick = () => toggle(() => lp.isCameraEnabled ? lp.setCameraEnabled(false) : startCameraSmart(lp, Room.camId), 'camera');
  bar.querySelectorAll('.chev').forEach(c => c.onclick = e => { e.stopPropagation(); devicePop(c, c.dataset.dev); });
  if ($('mr-share')) $('mr-share').onclick = () => toggle(() => lp.setScreenShareEnabled(!lp.isScreenShareEnabled), 'screen sharing');
  $('mr-hand').onclick = () => act($('mr-hand'), async () => { await Api.post(`/api/meetings/${m.id}/hand`, { up: !hand }); });
  $('mr-react').onclick = e => openPop(e.currentTarget, REACTIONS_IN_CALL.map(x => `<button class="pop-emoji" data-e="${x}">${x}</button>`).join(''), 'emoji up');
  $('mr-chat').onclick = () => setPanel('chat'); $('mr-people').onclick = () => setPanel('people'); $('mr-activity').onclick = () => setPanel('activity'); $('mr-notes').onclick = () => setPanel('notes');
  if ($('mr-host')) $('mr-host').onclick = () => setPanel('host');
  $('mr-info').onclick = meetingInfoModal; $('mr-more').onclick = e => moreMenu(e.currentTarget);
  $('mr-leave').onclick = e => {
    if (m.my_role !== 'host') return void Room.room.disconnect();
    popMenu(e.currentTarget, [{ icon: '📞', label: 'Leave call', fn: () => Room.room.disconnect() }, { icon: '⛔', label: 'End call for everyone', danger: true, fn: async () => { if (await uiConfirm('End the meeting for everyone?')) act(null, () => Api.post(`/api/meetings/${m.id}/end`)); } }]);
  };
}
document.addEventListener('click', e => { const b = e.target.closest?.('.pop.emoji:not(.chatreact) .pop-emoji'); if (b && Room.room) { closePop(); Room.room.localParticipant.publishData(new TextEncoder().encode(JSON.stringify({ e: b.dataset.e })), { reliable: false, topic: 'react' }); floatEmoji(b.dataset.e, 'You'); } });

// ------------------------------------------------------------------------------- More options (everyone) + host tools
/** The small arrow beside the microphone / camera button: pick a device without leaving the call (like Meet). */
async function devicePop(anchor, kind) {
  const room = Room.room; if (!room) return;
  let devs = []; try { devs = await navigator.mediaDevices.enumerateDevices(); } catch (e) { }
  const group = (title, k, current) => { const l = devs.filter(d => d.kind === k && d.deviceId); return `<div class="dp-h">${title}</div>` + (l.length ? l.map((d, i) => `<button class="pop-item ${d.deviceId === current ? 'cur' : ''}" data-k="${k}" data-id="${esc(d.deviceId)}"><span>${d.deviceId === current ? '✓' : ''}</span>${esc(d.label || title + ' ' + (i + 1))}</button>`).join('') : `<div class="dp-none">No ${title.toLowerCase()} found</div>`); };
  const html = (kind === 'mic' ? group('Microphone', 'audioinput', room.getActiveDevice('audioinput')) + group('Speaker', 'audiooutput', room.getActiveDevice('audiooutput')) : group('Camera', 'videoinput', room.getActiveDevice('videoinput'))) + `<div class="dp-sep"></div><button class="pop-item" data-open="1"><span>⚙</span>Settings</button>`;
  const p = openPop(anchor, html, 'menu devpop up');
  p.querySelectorAll('[data-id]').forEach(b => b.onclick = e => { e.stopPropagation(); closePop(); room.switchActiveDevice(b.dataset.k, b.dataset.id).then(() => { if (b.dataset.k === 'videoinput') Room.camId = b.dataset.id; try { localStorage.setItem('c365_media', JSON.stringify({ ...JSON.parse(localStorage.getItem('c365_media') || '{}'), [b.dataset.k === 'audioinput' ? 'micId' : 'camId']: b.dataset.id })); } catch (e2) { } }).catch(err => showToast(mediaProblem(err), 'error', 8000)); });
  p.querySelector('[data-open]').onclick = e => { e.stopPropagation(); closePop(); deviceSettings(); };
}
function toggleFullscreen() { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen().catch(() => showToast('Your browser did not allow full screen', 'error')); }
async function togglePip() {
  if (document.pictureInPictureElement) return document.exitPictureInPicture();
  const v = [...document.querySelectorAll('#mr-stage .tile:not(.novideo) video')].find(x => x.readyState >= 2 && x.videoWidth) || null;
  if (!v) return void showToast('Picture-in-picture needs someone with their camera on or presenting', 'info', 5000);
  if (!document.pictureInPictureEnabled) return void showToast('This browser does not support picture-in-picture', 'error');
  try { v.muted = true; await v.requestPictureInPicture(); } catch (e) { showToast('Could not open picture-in-picture: ' + e.message, 'error'); }
}
function moreMenu(anchor) {
  const mod = isMod();
  popMenu(anchor, [
    { icon: '▦', label: 'Change layout', fn: layoutDialog },
    { icon: document.fullscreenElement ? '🗗' : '⛶', label: document.fullscreenElement ? 'Exit full screen' : 'Full screen', fn: toggleFullscreen },
    { icon: '🪟', label: document.pictureInPictureElement ? 'Close picture-in-picture' : 'Picture-in-picture', fn: togglePip },
    { icon: '📸', label: 'Take a screenshot', fn: () => act(null, takeScreenshot) },
    { icon: '⏺', label: Room.rec ? 'Stop recording' : 'Record meeting', hidden: !mod || (Room.rec && !Rec.recorder), fn: () => Rec.recorder ? stopMeetingRecording() : recordingConsentModal() },
    { icon: '⚙', label: 'Settings', fn: deviceSettings },
  ]);
}
const LAYOUTS = [['auto', 'Auto (dynamic)', 'Adapts to the number of people and to presentations.'], ['tiled', 'Tiled', 'Everyone in an even grid.'], ['spotlight', 'Spotlight', 'The active speaker or presentation fills the window.'], ['sidebar', 'Sidebar', 'The speaker or presentation, with the others at the side.']];
function layoutDialog() {
  openModal(`<h3>Change layout</h3><div class="ly-list">${LAYOUTS.map(([k, n, d]) => `<label class="ly-opt"><input type="radio" name="ly" value="${k}" ${Room.layout === k ? 'checked' : ''}><span><b>${n}</b><small>${d}</small></span></label>`).join('')}</div>
    <div class="ly-tiles"><label for="ly-cap">Tiles: <b id="ly-cap-v">${Room.tileCap}</b></label><input type="range" id="ly-cap" min="6" max="36" step="1" value="${Room.tileCap}"><small class="muted">Most people shown at once in Auto and Tiled.</small></div>
    <div class="modal-actions"><button class="btn btn-primary" onclick="closeModal()">Done</button></div>`);
  const save = () => { try { localStorage.setItem('c365_layout', JSON.stringify({ layout: Room.layout, cap: Room.tileCap })); } catch (e) { } drawStage(); };
  document.querySelectorAll('input[name=ly]').forEach(r => r.onchange = () => { Room.layout = r.value; save(); });
  document.getElementById('ly-cap').oninput = e => { Room.tileCap = +e.target.value; document.getElementById('ly-cap-v').textContent = Room.tileCap; save(); };
}

// ------------------------------------------------------------------------------- Host controls panel (shield button): the same switches Meet has
function drawHostControls() {
  const side = document.getElementById('mr-side'); if (!side || Room.panel !== 'host') return;
  const m = Room.info.meeting, mid = m.id, host = m.my_role === 'host';
  const sw = (key, title, desc) => `<label class="hc-row"><span><b>${title}</b><small>${desc}</small></span><input type="checkbox" class="hc-sw" data-k="${key}" ${m[key] ? 'checked' : ''}><i class="hc-track"></i></label>`;
  side.innerHTML = `<div class="mr-side-h"><h3>Host controls</h3><button class="mr-x" id="mr-close-side" aria-label="Close">${icon('close', 22)}</button></div>
    <p class="mr-note">These settings apply to everyone else in the call. Hosts and invited teachers are never restricted.</p>
    <div class="hc-sec">Quick access</div>${sw('lobby', 'Ask to join', 'People must ask to join and you let them in. Turn off to let invited people in straight away.')}
    <div class="hc-sec">Let everyone</div>${sw('present_on', 'Share their screen', 'People who can speak may present.')}${sw('chat_on', 'Send chat messages', 'Also turns questions on or off.')}${sw('mic_on', 'Turn on their microphone', 'Off mutes everyone and keeps microphones locked.')}${sw('cam_on', 'Turn on their video', 'Off turns cameras off and keeps them locked.')}
    <div class="hc-sec">Meeting</div>${sw('locked', 'Lock the meeting', 'Nobody new can join, even if invited.')}
    <div class="hc-acts"><button class="btn btn-secondary btn-sm" id="hc-mute">Mute all</button><button class="btn btn-secondary btn-sm" id="hc-att">Attendance</button><button class="btn btn-secondary btn-sm" id="hc-add">＋ Add people</button>${host ? '<button class="btn btn-danger btn-sm" id="hc-end">End for everyone</button>' : ''}</div>`;
  side.querySelector('#mr-close-side').onclick = () => setPanel(null);
  side.querySelectorAll('.hc-sw').forEach(c => c.onchange = () => act(c, async () => { const d = await Api.put(`/api/meetings/${mid}/settings`, { [c.dataset.k]: c.checked }); Object.assign(m, { [c.dataset.k]: d[c.dataset.k] }); drawBar(); }).then(() => drawHostControls()));
  side.querySelector('#hc-mute').onclick = e => act(e.target, async () => { const r = await Api.post(`/api/meetings/${mid}/mute-all`); showToast(r.muted ? `Muted ${r.muted} microphone${r.muted === 1 ? '' : 's'}` : 'Nobody was unmuted', 'success'); });
  side.querySelector('#hc-att').onclick = () => attendanceModal(); side.querySelector('#hc-add').onclick = addMeetingPeople;
  side.querySelector('#hc-end')?.addEventListener('click', async () => { if (await uiConfirm('End the meeting for everyone?')) act(null, () => Api.post(`/api/meetings/${mid}/end`)); });
}

/** Settings (gear): choose which microphone / camera / speaker the call uses. */
async function deviceSettings() {
  const LK = window.LivekitClient, room = Room.room; if (!room) return;
  let mics = [], cams = [], outs = [];
  try { [mics, cams, outs] = await Promise.all(['audioinput', 'videoinput', 'audiooutput'].map(k => LK.Room.getLocalDevices(k, false).catch(() => []))); } catch (e) { }
  const opt = (list, cur, label) => list.length ? list.map((d, i) => `<option value="${esc(d.deviceId)}" ${d.deviceId === cur ? 'selected' : ''}>${esc(d.label || label + ' ' + (i + 1))}</option>`).join('') : `<option value="">No ${label.toLowerCase()} found</option>`;
  openModal(`<h3>Settings</h3><div class="portal-field"><label for="ds-mic">Microphone</label><select id="ds-mic">${opt(mics, room.getActiveDevice('audioinput'), 'Microphone')}</select></div>
    <div class="portal-field"><label for="ds-cam">Camera</label><select id="ds-cam">${opt(cams, room.getActiveDevice('videoinput'), 'Camera')}</select></div>
    ${outs.length ? `<div class="portal-field"><label for="ds-out">Speaker</label><select id="ds-out">${opt(outs, room.getActiveDevice('audiooutput'), 'Speaker')}</select></div>` : ''}
    <div class="pj-meter dark"><i id="ds-level"></i></div><p class="muted small" id="ds-note">Speak: the bar moves when the call hears you.</p><div class="modal-actions"><button class="btn btn-secondary" id="ds-check">Check my camera and microphone</button><button class="btn btn-primary" onclick="closeModal()">Done</button></div>`);
  document.getElementById('ds-check').onclick = mediaCheck;
  const sw = (kind, id) => room.switchActiveDevice(kind, id).catch(e => showToast(mediaProblem(e), 'error', 8000));
  document.getElementById('ds-mic').onchange = e => sw('audioinput', e.target.value); document.getElementById('ds-cam').onchange = e => sw('videoinput', e.target.value);
  document.getElementById('ds-out')?.addEventListener('change', e => sw('audiooutput', e.target.value));
  const tick = setInterval(() => {                                       // level of the microphone the call is actually using
    const el = document.getElementById('ds-level'); if (!el) return clearInterval(tick);
    const t = room.localParticipant.getTrackPublication(LK.Track.Source.Microphone)?.track;
    el.style.width = (t && !t.isMuted ? Math.min(100, (room.localParticipant.audioLevel || 0) * 160) : 0) + '%';
    document.getElementById('ds-note').textContent = !t || t.isMuted ? 'Your microphone is off. Turn it on with the mic button.' : 'Speak: the bar moves when the call hears you.';
  }, 150);
}

/** Step by step test of the camera and microphone, with the exact browser answer for each step. */
async function mediaCheck() {
  const steps = [];
  openModal(`<h3>Camera and microphone check</h3><div id="mcheck" class="mcheck"></div><div class="modal-actions"><button class="btn btn-secondary" id="mc-again">Run again</button><button class="btn btn-primary" onclick="closeModal()">Close</button></div>`);
  const box = () => document.getElementById('mcheck'), draw = () => { if (box()) box().innerHTML = steps.map(s => `<div class="mc-row ${s.state}"><span>${s.state === 'ok' ? '✅' : s.state === 'bad' ? '❌' : s.state === 'warn' ? '⚠️' : '⏳'}</span><div><b>${esc(s.title)}</b><div class="muted small">${esc(s.detail || '')}</div></div></div>`).join(''); };
  const add = (title, state, detail) => { const s = { title, state, detail }; steps.push(s); draw(); return s; };
  document.getElementById('mc-again').onclick = () => { closeModal(); mediaCheck(); };
  const secure = add('Page address', window.isSecureContext ? 'ok' : 'bad', window.isSecureContext ? location.origin + ' is allowed to use the camera and microphone.' : `${location.origin} is not a secure address. Browsers block the camera and microphone here. Open http://localhost:8000 on this computer, or use https://.`);
  if (!secure || !navigator.mediaDevices) return void add('Browser support', 'bad', 'This browser or address cannot access media devices.');
  for (const name of ['microphone', 'camera']) {
    try { const st = (await navigator.permissions.query({ name })).state; add(`Browser permission: ${name}`, st === 'granted' ? 'ok' : st === 'prompt' ? 'warn' : 'bad', st === 'granted' ? 'Allowed.' : st === 'prompt' ? 'Not decided yet. Your browser will ask when you try. Choose Allow.' : 'Blocked. Click the lock icon in the address bar, set it to Allow, then reload this page.'); } catch (e) { add(`Browser permission: ${name}`, 'warn', 'This browser does not report it. The tests below will show.'); }
  }
  try { const d = await navigator.mediaDevices.enumerateDevices(); const n = k => d.filter(x => x.kind === k).length; add('Devices the browser can see', n('audioinput') && n('videoinput') ? 'ok' : 'warn', `${n('audioinput')} microphone(s), ${n('videoinput')} camera(s), ${n('audiooutput')} speaker(s).${n('audioinput') ? '' : ' No microphone found.'}${n('videoinput') ? '' : ' No camera found.'}`); } catch (e) { add('Devices the browser can see', 'bad', e.message); }
  for (const [what, constraints] of [['microphone', { audio: true }], ['camera', { video: true }]]) {
    const s = add(`Test: ${what}`, 'run', 'Starting… if your browser shows a permission box, choose Allow.');
    const slow = setTimeout(() => { s.detail = `Still waiting. Look near the address bar for a ${what} permission box and choose Allow.`; draw(); }, 3500);
    try { const st = await Promise.race([navigator.mediaDevices.getUserMedia(constraints), new Promise((_, rej) => setTimeout(() => rej(Object.assign(new Error('The browser never answered (timed out after 15 seconds).'), { name: 'Timeout' })), 15000))]);
      const label = st.getTracks()[0]?.label || 'device'; st.getTracks().forEach(t => t.stop()); s.state = 'ok'; s.detail = `Working: ${label}`; }
    catch (e) { s.state = 'bad'; s.detail = `${e.name}: ${e.message}. ${e.name === 'Timeout' ? 'A permission box may be hidden behind another window, or the device driver is not responding. Close other apps that use the ' + what + ' and try again.' : mediaProblem(e, what)}`; }
    clearTimeout(slow); draw();
  }
}

// ------------------------------------------------------------------------------- Waiting room panel (host and invited teachers)
function drawWaiting() {
  const side = document.getElementById('mr-side'); if (!side || Room.panel !== 'waiting') return;
  const m = Room.info.meeting, mid = m.id, list = Room.waiting;
  side.innerHTML = `<div class="mr-side-h"><h3>Waiting room</h3><button class="mr-x" id="mr-close-side" aria-label="Close">${icon('close', 22)}</button></div>
    <label class="mr-lobby big"><input type="checkbox" id="mr-lobby" ${m.lobby ? 'checked' : ''}><span><b>${m.lobby ? 'Waiting room is on' : 'Waiting room is off'}</b><br><small>${m.lobby ? 'People ask to join and you let them in.' : 'Invited people join straight away. Turn it on to admit people one by one.'}</small></span></label>
    <div class="mr-hostbar"><button class="btn btn-primary btn-sm" id="mr-addp">＋ Add people</button>${list.length > 1 ? '<button class="btn btn-secondary btn-sm" id="mr-admit-all">Admit all</button>' : ''}</div>
    <div class="mr-sec"><b>${list.length ? `Waiting to join (${list.length})` : 'Nobody is waiting'}</b></div>
    <div class="mr-list">${list.length ? list.map(waitRow).join('')
      : `<p class="mr-empty-wait">${m.lobby ? 'People who ask to join will appear here with their class and ID numbers, and you will hear a chime.' : 'Switch the waiting room on above to see people who ask to join.'}</p>`}</div>`;
  side.querySelector('#mr-close-side').onclick = () => setPanel(null);
  const call = (btn, fn) => act(btn, async () => { await fn(); await pollWaiting(); });
  side.querySelectorAll('[data-admit]').forEach(b => b.onclick = () => call(b, () => Api.post(`/api/meetings/${mid}/admit/${b.dataset.admit}`)));
  side.querySelectorAll('[data-deny]').forEach(b => b.onclick = () => call(b, () => Api.post(`/api/meetings/${mid}/deny/${b.dataset.deny}`)));
  side.querySelector('#mr-admit-all')?.addEventListener('click', e => call(e.target, () => Api.post(`/api/meetings/${mid}/admit-all`)));
  side.querySelectorAll('[data-person]').forEach(b => b.onclick = () => meetingPersonModal(+b.dataset.person));
  side.querySelector('#mr-addp')?.addEventListener('click', addMeetingPeople);
  side.querySelector('#mr-lobby')?.addEventListener('change', e => act(e.target, async () => { const d = await Api.put(`/api/meetings/${mid}/settings`, { lobby: e.target.checked }); m.lobby = d.lobby; showToast(d.lobby ? 'Waiting room on: new people wait for you to let them in' : 'Waiting room off: people join straight away', 'success'); drawWaiting(); }));
}

// ------------------------------------------------------------------------------- list rows (Meet style: name on the left, two small buttons on the right, one line)
/** Someone asking to join: avatar, name and class on the left; Deny (x) and Admit (tick) as small round buttons. */
function waitRow(w) {
  return `<div class="mr-row"><button class="mr-who mr-whoBtn" data-person="${w.id}"><i class="mr-dot" style="--av:${colorOf(w.name)}">${esc(w.name[0])}</i><span><span class="mr-nm">${esc(w.name)}</span><small>${personLine(w.info)}</small></span></button>
    <span class="mr-acts"><button class="mr-icon-btn deny" data-deny="${w.id}" title="Deny" aria-label="Deny ${esc(w.name)}">${icon('close', 18)}</button><button class="mr-icon-btn admit" data-admit="${w.id}" title="Admit" aria-label="Admit ${esc(w.name)}">${icon('check', 18)}</button></span></div>`;
}
/** Someone in the call. The two buttons: let them speak (class meetings, hosts only) and a menu (pin, remove). */
function peopleRow(p, me, m) {
  const r = roleOf(p), mod = ['host', 'cohost'].includes(r.role), self = p === me, canSpeak = !!p.permissions?.canPublish, hosting = isMod();
  return `<div class="mr-row"><button class="mr-who mr-whoBtn" data-person="${p.identity}" title="See who this is"><i class="mr-dot" style="--av:${colorOf(p.name)}">${esc((p.name || '?')[0].toUpperCase())}</i><span><span class="mr-nm">${esc(p.name)}${self ? ' (You)' : ''}</span>${mod ? `<small>${r.role === 'host' ? 'Meeting host' : 'Teacher'}</small>` : ''}</span></button>
    <span class="mr-acts">${Room.hands.has(p.identity) ? `<span class="mr-handico" title="Hand raised">${icon('hand', 18)}</span>` : ''}<span class="mr-micico ${p.isMicrophoneEnabled ? '' : 'off'}" title="${p.isMicrophoneEnabled ? 'Microphone on' : 'Microphone off'}">${icon(p.isMicrophoneEnabled ? 'mic' : 'micOff', 18)}</span>
      ${hosting && !self && !mod && m.mode === 'class' ? `<button class="mr-icon-btn spk ${canSpeak ? 'on' : ''}" data-speak="${p.identity}" data-on="${canSpeak ? 0 : 1}" title="${canSpeak ? 'Stop speaking' : 'Allow to speak'}" aria-label="${canSpeak ? 'Stop' : 'Allow'} ${esc(p.name)} speaking">${icon('voice', 18)}</button>` : ''}
      <button class="mr-icon-btn" data-more="${p.identity}" title="More" aria-label="More for ${esc(p.name)}">${icon('dots', 18)}</button></span></div>`;
}
function personMenu(anchor, identity) {
  const m = Room.info.meeting, p = everyone().find(x => x.identity === identity); if (!p) return;
  const r = roleOf(p), mod = ['host', 'cohost'].includes(r.role), self = p === Room.room.localParticipant, pinned = Room.pinned === identity;
  popMenu(anchor, [
    { icon: '📌', label: pinned ? 'Unpin from the screen' : 'Pin to the screen', fn: () => toggleTilePin(identity) },
    { icon: '🔇', label: 'Mute', hidden: !isMod() || self || mod || !p.isMicrophoneEnabled, fn: () => act(null, () => Api.post(`/api/meetings/${m.id}/mute/${identity}`)) },
    { icon: '👤', label: 'See who this is', fn: () => meetingPersonModal(+identity) },
    { icon: '🚫', label: 'Remove from call', danger: true, hidden: !isMod() || self || mod, fn: async () => { if (await uiConfirm(`Remove ${p.name} from the meeting?`)) act(null, () => Api.post(`/api/meetings/${m.id}/remove/${identity}`)); } },
  ]);
}
