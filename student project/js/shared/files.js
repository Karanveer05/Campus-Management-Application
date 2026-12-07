/* ====== FILES (both panels): authenticated download, and an in-app viewer for every uploaded file ====== */

/** Fetch a file the person may see (a plain link can't send the Authorization header). While it loads the button is disabled (a second click does
 *  nothing) and, after a moment, says "Preparing…"; it gives up after 2 minutes with a clear message; a session that ran out asks for the password and
 *  carries on; no connection says so in plain words instead of "Failed to fetch". Resolves with the Blob, or null after showing what went wrong. */
async function fetchFileBlob(path, btn) {
  btn = btn || (document.activeElement?.tagName === 'BUTTON' ? document.activeElement : null);
  if (btn?.dataset.busy) return null;
  const label = btn?.innerHTML;
  if (btn) { btn.dataset.busy = '1'; btn.disabled = true; btn.setAttribute('aria-busy', 'true'); }
  const slowNote = setTimeout(() => { if (btn) btn.textContent = 'Preparing…'; showToast('Preparing the file… a large file can take a minute.', 'info', 4000); }, 1500);
  let ctl, cap;
  const get = () => { ctl = new AbortController(); clearTimeout(cap); cap = setTimeout(() => ctl.abort(), 120000); return fetch(Api.base + path, { headers: { Authorization: 'Bearer ' + Api.token }, signal: ctl.signal }); };
  const problem = async res => { const d = await res.json().catch(() => null); return { d, msg: Api.messageFrom(d) || `The file could not be opened (${res.status}).` }; };
  try {
    let res = await get();
    if (res.status === 401) {
      const { d, msg } = await problem(res);
      if (!(Api.SESSION_GONE.includes(d?.detail) && typeof Reauth !== 'undefined' && await Reauth.ask())) throw new ApiError(401, msg);
      res = await get();
    }
    if (!res.ok) throw new ApiError(res.status, (await problem(res)).msg);
    return await res.blob();
  } catch (e) {
    showToast(e.name === 'AbortError' ? 'The file took too long and was stopped. Try again, or narrow the filters to make the file smaller.'
      : e instanceof ApiError ? e.message : 'Cannot reach the server. Check your connection and try again.', 'error', 7000);
    return null;
  } finally {
    clearTimeout(slowNote); clearTimeout(cap);
    if (btn) { delete btn.dataset.busy; btn.disabled = false; btn.removeAttribute('aria-busy'); btn.innerHTML = label; }
  }
}

function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Download straight away (exports such as "Download as Excel", backups). */
async function downloadFile(path, name, btn) {
  const blob = await fetchFileBlob(path, btn);
  if (blob) saveBlob(blob, name);
}

/* ---------- the viewer: every uploaded file opens here first, with Download inside ---------- */
const VIEW_KIND = { pdf: 'pdf', png: 'img', jpg: 'img', jpeg: 'img', gif: 'img', webp: 'img', bmp: 'img', txt: 'text', md: 'text', json: 'text', log: 'text', csv: 'csv',
  mp4: 'video', webm: 'video', mov: 'video', mp3: 'audio', ogg: 'audio', m4a: 'audio', wav: 'audio', docx: 'office', xlsx: 'office', pptx: 'office' };
const VIEW_TYPE = { pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp', bmp: 'image/bmp', mp4: 'video/mp4',
  webm: 'video/webm', mov: 'video/quicktime', mp3: 'audio/mpeg', ogg: 'audio/ogg', m4a: 'audio/mp4', wav: 'audio/wav' };

/** Open a file in the viewer (PDF, pictures, video, sound, text, CSV, and Word / Excel / PowerPoint as readable text, tables and slides).
 *  Anything else shows "can't be shown here" with the Download button. */
async function openFile(path, name, btn) {
  const blob = await fetchFileBlob(path, btn);
  if (!blob) return;
  let ext = String(name || '').includes('.') ? String(name).split('.').pop().toLowerCase() : '';
  if (!VIEW_KIND[ext] && blob.type) {                                              // no telling name (a receipt): go by the type the server sent
    const t = blob.type.split(';')[0].trim(), found = Object.entries(VIEW_TYPE).find(([, v]) => v === t);
    if (found) { ext = found[0]; name = `${name || 'file'}.${ext}`; } else if (t.startsWith('text/')) ext = 'txt';
  }
  const kind = VIEW_KIND[ext];
  const typed = VIEW_TYPE[ext] ? new Blob([blob], { type: VIEW_TYPE[ext] }) : blob;   // the browser needs the right type to show a PDF or play a video
  const url = URL.createObjectURL(typed);
  document.getElementById('file-view')?.remove();
  const prev = document.activeElement;
  const box = document.createElement('div');
  box.id = 'file-view'; box.className = 'file-view'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', 'File: ' + name);
  box.innerHTML = `<header class="fv-head"><span class="fv-name" title="${esc(name)}">${esc(name)}</span>
      <button type="button" class="btn btn-secondary btn-sm" id="fv-dl">⬇ Download</button><button type="button" class="fv-x" id="fv-x" aria-label="Close">✕</button></header>
    <div class="fv-body" id="fv-body" tabindex="0"></div>`;
  document.body.appendChild(box); document.body.classList.add('fv-open');
  const body = box.querySelector('#fv-body');
  const close = () => { box.remove(); document.body.classList.remove('fv-open'); URL.revokeObjectURL(url); document.removeEventListener('keydown', keys, true); prev?.focus?.(); };
  const keys = e => { if (e.key === 'Escape' && !document.querySelector('.ui-dialog, #reauth')) { e.stopImmediatePropagation(); close(); } };
  document.addEventListener('keydown', keys, true);
  box.querySelector('#fv-x').onclick = close;
  box.querySelector('#fv-dl').onclick = () => saveBlob(blob, name);
  box.querySelector('#fv-x').focus();
  const cant = why => { body.innerHTML = `<div class="fv-none">${empty('📄', 'This file cannot be shown here', why || 'Download it to open it on your device.')}</div>`; };
  try {
    if (kind === 'pdf') body.innerHTML = `<iframe class="fv-frame" src="${url}#view=FitH" title="${esc(name)}"></iframe>`;
    else if (kind === 'img') body.innerHTML = `<div class="fv-center"><img class="fv-img" src="${url}" alt="${esc(name)}"></div>`;
    else if (kind === 'video') body.innerHTML = `<div class="fv-center"><video class="fv-media" src="${url}" controls playsinline></video></div>`;
    else if (kind === 'audio') body.innerHTML = `<div class="fv-center"><audio src="${url}" controls></audio></div>`;
    else if (kind === 'text') { const t = await blob.text(); body.innerHTML = `<pre class="fv-text"></pre>`; body.querySelector('pre').textContent = t.slice(0, 500000); }
    else if (kind === 'csv') body.innerHTML = fvSheet([{ name: '', rows: fvCsv(await blob.text()) }]);
    else if (kind === 'office') {
      body.innerHTML = '<div class="fv-center"><div class="spinner"></div></div>';
      const fd = new FormData(); fd.append('file', new File([blob], name));
      const p = await Api.post('/api/preview', fd);
      body.innerHTML = p.kind === 'doc' ? fvDoc(p) : p.kind === 'sheet' ? fvSheet(p.sheets) : fvSlides(p.slides);
      if (p.note) body.insertAdjacentHTML('afterbegin', `<p class="fv-note">${esc(p.note)}</p>`);
    } else cant(ext ? `Files of type .${ext} open on your device: use Download.` : '');
  } catch (e) { cant(e.message); }
}

function fvCsv(text) {
  const rows = []; let row = [], cell = '', q = false;
  for (let i = 0; i < text.length && rows.length < 1000; i++) {
    const ch = text[i];
    if (q) { if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; } else if (ch === '"') q = false; else cell += ch; }
    else if (ch === '"') q = true; else if (ch === ',') { row.push(cell); cell = ''; }
    else if (ch === '\n' || ch === '\r') { if (ch === '\r' && text[i + 1] === '\n') i++; row.push(cell); rows.push(row); row = []; cell = ''; }
    else cell += ch;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows;
}
function fvSheet(sheets) {
  return sheets.map(s => `${s.name ? `<h4 class="fv-sheet">${esc(s.name)}</h4>` : ''}${s.rows.length ? `<div class="fv-table"><table class="data keep-table">${s.rows.map((r, i) =>
    `<tr>${r.map(c => i === 0 ? `<th>${esc(c)}</th>` : `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</table></div>` : '<p class="muted">Empty sheet</p>'}${s.more ? `<p class="fv-note">Showing the first ${s.rows.length} rows. Download to see everything.</p>` : ''}`).join('');
}
function fvDoc(p) {
  return `<article class="fv-doc">${p.blocks.map(b => b.t === 'h' ? `<h${Math.min(4, b.level + 1)}>${esc(b.text)}</h${Math.min(4, b.level + 1)}>`
    : b.t === 'table' ? `<div class="fv-table"><table class="data keep-table">${b.rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</table></div>`
    : b.t === 'li' ? `<p class="fv-li">• ${esc(b.text)}</p>` : `<p>${esc(b.text)}</p>`).join('')}</article>`;
}
function fvSlides(slides) {
  return `<div class="fv-slides">${slides.map((s, i) => `<section class="fv-slide"><span class="fv-num">Slide ${i + 1}</span>${s.title ? `<h3>${esc(s.title)}</h3>` : ''}
    ${s.lines.map(l => `<p>${esc(l)}</p>`).join('')}${(s.tables || []).map(t => `<div class="fv-table"><table class="data keep-table">${t.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</table></div>`).join('')}</section>`).join('')}</div>`;
}
