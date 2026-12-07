/* ====== SHARED UI HELPERS: formatting, chips, empty/loading states, act() ====== */

const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const pad2 = n => String(n).padStart(2, '0');

function to12h(hhmm) {
  const [h, m] = hhmm.split(':').map(Number);
  return `${h % 12 || 12}:${pad2(m)} ${h < 12 ? 'AM' : 'PM'}`;
}
function fmtDT(iso) {
  return new Date(iso).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
}
function timeLeft(iso) {
  const ms = new Date(iso) - Date.now();
  const abs = Math.abs(ms), d = Math.floor(abs / 864e5), h = Math.floor(abs % 864e5 / 36e5), m = Math.floor(abs % 36e5 / 6e4);
  const txt = d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`;
  return ms < 0 ? `${txt} overdue` : `${txt} left`;
}
function nowQuery() {
  const d = new Date();
  return `day=${(d.getDay() + 6) % 7}&time=${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}
/** A student made from the owner's list without an email has a placeholder address (…@students.invalid): it is never shown as if it were real. */
const shownEmail = e => /@students\.invalid$/i.test(e || '') ? 'no email yet' : (e || '');
function empty(icon, title, hint = '') {
  return `<div class="empty-state"><div class="empty-icon">${icon}</div><h3>${esc(title)}</h3>${hint ? `<p class="muted">${esc(hint)}</p>` : ''}</div>`;
}
function chip(text, tone = 'neutral') { return `<span class="chip chip-${tone}">${esc(text)}</span>`; }
const STATUS_TONE = { pending: 'info', overdue: 'danger', submitted: 'success', late: 'warning', reviewed: 'primary' };
const statusChip = s => pill(s[0].toUpperCase() + s.slice(1), STATUS_TONE[s] || 'neutral');

/** Run an async action, disable the button meanwhile, and surface errors as toasts. While it runs the button shows a small spinner (it keeps its
 *  width and words, so nothing jumps) and further clicks are ignored. */
async function act(btn, fn, errBox) {
  if (btn?.classList.contains('is-busy')) return;                                 // a second click while the first is still working
  if (btn) { btn.disabled = true; btn.classList.add('is-busy'); btn.setAttribute('aria-busy', 'true'); }
  if (errBox) errBox.textContent = '';
  try { return await fn(); }
  catch (e) {
    // only a session that is really gone signs out (the sign-in prompt has already been offered); a wrong password is a 401 too, and is just shown
    if (e.status === 401 && (!e.data || Api.SESSION_GONE.includes(e.data.detail))) { portalLogout(); return; }
    if (errBox) errBox.textContent = e.message; else showToast(e.message, 'error', 5000);
  } finally { if (btn) { btn.disabled = false; btn.classList.remove('is-busy'); btn.removeAttribute('aria-busy'); } }
}
/** The grey placeholders while a page loads. If the box already shows something (a tab or filter is being switched), its height is kept until the new
 *  content arrives: otherwise the page shrinks for a moment and the browser throws the reader back to the top. */
function loading(el) {
  const h = el.offsetHeight;
  if (h > 150) {
    el.style.minHeight = h + 'px';
    const release = () => { el.style.minHeight = ''; obs.disconnect(); clearTimeout(t); };
    const obs = new MutationObserver(() => { if (!el.querySelector(':scope > .skeleton')) requestAnimationFrame(release); });
    obs.observe(el, { childList: true });
    const t = setTimeout(release, 15000);
  }
  el.innerHTML = '<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton short"></div>';
}

/** Dashboard stat card: coloured icon tile + title + value + hint. `value` and `sub` are trusted HTML (callers escape). */
function kpiCard({ icon, tone = 'blue', title, value, sub = '', text = false, danger = false, onclick = '' }) {
  return `<div class="card kpi portal-card${onclick ? ' clickable' : ''}"${onclick ? ` onclick="${onclick}" tabindex="0" role="button"` : ''}>
    <span class="kpi-ico tone-${tone}">${icon}</span>
    <div class="kpi-body"><div class="kpi-title">${title}</div>
      <div class="kpi-val${text ? ' text' : ''}${danger ? ' text-danger' : ''}">${value}</div>${sub ? `<div class="kpi-sub">${sub}</div>` : ''}</div></div>`;
}

/** "CSE · Y3 · A" from an audience filter object. */
function audLabel(a) {
  a = a || {};
  const p = [a.branch, a.year ? 'Y' + a.year : '', a.section ? (a.subsection ? a.section + '/' + a.subsection : a.section) : ''].filter(Boolean);
  return p.length ? p.join(' · ') : (a.roll_numbers || a.urns || a.crns || a.student_ids || a.name ? 'Selected students' : 'All students');
}
