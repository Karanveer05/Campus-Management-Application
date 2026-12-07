/* ====== UX SAFETY NETS for the whole app: the page never jumps to the top when an in-page tab or filter is switched, an "offline" bar when the
   network drops, and in-app dialogs (uiConfirm / uiPrompt) in place of the browser's own confirm() / prompt() boxes. */

// ------------------------------------------------------------------ 1. keep the reading position when a tab / filter / page-of-results is switched
const KeepScroll = {
  // things that switch what is shown INSIDE the current page (the main menu is not one of them: a new page starts at the top on purpose)
  TABS: '[role="tab"], .ss-tab, .tab-btn, [data-t], [data-tab], [data-sft], [data-gptab], [data-extab], [data-rt], [data-gtab], [data-dtab], .ns-tab, .seg button, .pill-tabs button, .pager button',
  NOT: '#teacher-tabs, #owner-tabs, .sidebar, .sidebar-nav, nav.sidebar, #meet-room, .modal-box, #reauth',
  hold(target) {
    const host = target.closest('.page.active, #teacher-body, #owner-body') || document.querySelector('.page.active, #teacher-body, #owner-body');
    if (!host) return;
    const y = window.scrollY, h = host.offsetHeight;
    if (y < 40) return;                                                            // already at the top: nothing to keep
    host.style.minHeight = h + 'px';
    let quiet, until = Date.now() + 4000;
    const restore = () => { if (Math.abs(window.scrollY - y) > 40 && document.documentElement.scrollHeight >= y + window.innerHeight - 2) window.scrollTo(0, y); };
    const release = () => { obs.disconnect(); restore(); host.style.minHeight = ''; };
    const obs = new MutationObserver(() => { restore(); clearTimeout(quiet); quiet = setTimeout(release, Date.now() > until ? 0 : 700); });
    obs.observe(host, { childList: true, subtree: true });
    quiet = setTimeout(release, 900);                                               // nothing re-drew: let go
  },
};
document.addEventListener('click', e => {
  const t = e.target.closest?.(KeepScroll.TABS);
  if (t && !t.closest(KeepScroll.NOT)) KeepScroll.hold(t);
}, true);
document.addEventListener('change', e => {                                       // a filter dropdown that redraws the list below it
  const t = e.target;
  if (t.matches?.('select') && !t.closest(KeepScroll.NOT) && !t.closest('form, .portal-field, .modal-box')) KeepScroll.hold(t);
}, true);
// a table cell that holds only a checkbox: tapping anywhere in the cell ticks it (a 24 px box alone is too small a target for a finger)
document.addEventListener('click', e => {
  const cell = e.target.closest?.('td, th');
  if (!cell || e.target.closest('input, label, button, a, select')) return;
  const boxes = cell.querySelectorAll('input[type="checkbox"]');
  if (boxes.length === 1 && cell.children.length === 1 && !boxes[0].disabled) { boxes[0].click(); boxes[0].focus(); }
});
/** On a phone a list table is shown as one card per row (css/base/polish.css); each cell needs its column's name to say what it is. */
function labelTableCells() {
  document.querySelectorAll('table.data, table.ss-table').forEach(t => {
    if (t.matches('.ss-routines, .keep-table')) return;
    const names = [...t.querySelectorAll(':scope > thead > tr:last-child > th')].map(th => th.textContent.replace(/\s+/g, ' ').trim());   // textContent: the words as written (innerText would be in the header's capitals)
    if (!names.length) return;
    t.classList.add('to-cards');
    t.querySelectorAll(':scope > tbody > tr').forEach(tr => [...tr.children].forEach((td, i) => {
      if (td.dataset.label === undefined) td.dataset.label = td.colSpan > 1 ? '' : (names[i] || '');
    }));
  });
}
let tickQueued = false;                                                            // at most once per frame, however busy the page is
new MutationObserver(() => {
  if (tickQueued) return; tickQueued = true;
  requestAnimationFrame(() => {
    tickQueued = false;
    document.querySelectorAll('td > input[type="checkbox"]:only-child, th > input[type="checkbox"]:only-child').forEach(b => b.parentElement.classList.add('tick-cell'));
    labelTableCells();
  });
}).observe(document.documentElement, { childList: true, subtree: true });
// links that only exist to be clicked never jump to the top of the page
document.addEventListener('click', e => { const a = e.target.closest?.('a[href="#"]'); if (a) e.preventDefault(); });

/** Redraw a page (after adding something) without losing the reader's place: the page keeps its height while it redraws, then the scroll position
 *  is put back. await keepPlace(() => ServerPages.dashboard()) */
async function keepPlace(redraw) {
  const y = window.scrollY, host = document.querySelector('.page.active, #teacher-body, #owner-body');
  if (host) host.style.minHeight = host.offsetHeight + 'px';
  try { await redraw(); }
  finally {
    requestAnimationFrame(() => { window.scrollTo(0, y); if (host) host.style.minHeight = ''; if (Math.abs(window.scrollY - y) > 2) window.scrollTo(0, y); });
  }
}

/** A row of day buttons over a week view (phones and tablets; on a desktop the whole week shows). Opens on today, shows only the chosen day,
 *  "Week" shows them all again; the choice is kept for this tab. days: [{col: element, name: 'Mon', sub: '12 Oct', today: bool}] */
function dayPicker(board, days, key) {
  if (!board || !days.length) return;
  board.previousElementSibling?.classList.contains('day-pick') && board.previousElementSibling.remove();
  let saved = null; try { saved = sessionStorage.getItem('daypick:' + key); } catch (e) { }
  const todayAt = days.findIndex(d => d.today);
  let pick = saved === 'all' ? 'all' : days.findIndex(d => d.name === saved);
  if (pick === -1) pick = todayAt >= 0 ? todayAt : 0;
  const bar = document.createElement('div');
  bar.className = 'day-pick'; bar.setAttribute('role', 'tablist'); bar.setAttribute('aria-label', 'Choose a day');
  bar.innerHTML = days.map((d, i) => `<button type="button" role="tab" data-i="${i}" class="${d.today ? 'is-today' : ''}"><b>${esc(d.name)}</b>${d.sub ? `<small>${esc(d.sub)}</small>` : ''}</button>`).join('')
    + '<button type="button" role="tab" data-i="all"><b>Week</b><small>all days</small></button>';
  board.before(bar);
  board.classList.add('day-pick-board');
  const show = i => {
    pick = i; board.dataset.day = i;
    days.forEach((d, k) => d.col.classList.toggle('pick-on', i === 'all' || k === i));
    bar.querySelectorAll('[data-i]').forEach(b => { const on = String(i) === b.dataset.i; b.classList.toggle('on', on); b.setAttribute('aria-selected', String(on)); });
    try { sessionStorage.setItem('daypick:' + key, i === 'all' ? 'all' : days[i].name); } catch (e) { }
  };
  bar.querySelectorAll('[data-i]').forEach(b => b.onclick = () => show(b.dataset.i === 'all' ? 'all' : +b.dataset.i));
  show(pick);
  const on = bar.querySelector('.on');                                              // bring the chosen day into view in the row only (never scroll the page)
  if (on) bar.scrollLeft = on.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;
}

/* A student page that redraws itself after an action (a tick on the Gym day, a new expense, a saved answer) keeps the reader's place. Opening a page
   from the menu (showPage sets App.navigating) still starts at the top. Every page function is wrapped once, after all the scripts have loaded. */
document.addEventListener('DOMContentLoaded', () => {
  if (typeof ServerPages === 'undefined') return;
  for (const [key, fn] of Object.entries(ServerPages)) {
    if (typeof fn !== 'function' || fn.keepsPlace) continue;
    const wrapped = function (...args) {
      const redraw = typeof App !== 'undefined' && App.currentPage === key && !App.navigating && window.scrollY > 40;
      return redraw ? keepPlace(() => fn.apply(this, args)) : fn.apply(this, args);
    };
    wrapped.keepsPlace = true;
    ServerPages[key] = wrapped;
  }
});

// ------------------------------------------------------------------ staff / owner menu on a phone or tablet: a drawer, like the student app
/** staffMenu() toggles, staffMenu(true / false) opens / closes the menu of the panel on screen (only matters below 900 px; wider, it is always shown). */
function staffMenu(open) {
  const screen = document.querySelector('#teacher-screen.active, #owner-screen.active') || document.querySelector('#teacher-screen:not(.hidden), #owner-screen:not(.hidden)');
  if (!screen) return;
  const side = screen.querySelector('.t-sidebar'), ov = screen.querySelector('.t-overlay'), btn = screen.querySelector('.t-menu-btn');
  open = open ?? !side.classList.contains('open');
  side.classList.toggle('open', open); if (ov) ov.hidden = !open;
  btn?.setAttribute('aria-expanded', String(open));
  document.body.classList.toggle('t-menu-open', open);
  if (open) (side.querySelector('.tab-btn.active') || side.querySelector('.tab-btn'))?.focus();
  else if (screen.contains(document.activeElement) && side.contains(document.activeElement)) btn?.focus();
}
document.addEventListener('click', e => { if (e.target.closest?.('.t-sidebar .tab-btn') && document.body.classList.contains('t-menu-open')) staffMenu(false); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && document.body.classList.contains('t-menu-open') && !document.querySelector('.ui-dialog, #reauth')) staffMenu(false); });
window.matchMedia('(min-width: 901px)').addEventListener('change', m => { if (m.matches && document.body.classList.contains('t-menu-open')) staffMenu(false); });

// ------------------------------------------------------------------ a script error never leaves a silently blank page: it is said on screen
const PageErrors = {
  last: 0,
  show(msg) {
    if (!msg || /ResizeObserver loop|Script error\.?$/.test(msg) || Date.now() - this.last < 4000) return;     // harmless browser noise; one message at a time
    this.last = Date.now();
    try { console.error('[Campus] ' + msg); } catch (e) { }
    if (typeof showToast === 'function') showToast(`Something on this page went wrong: ${String(msg).slice(0, 160)}. Press Ctrl+F5 to reload; if it stays, send this message.`, 'error', 9000);
  },
};
window.addEventListener('error', e => PageErrors.show(e.message || String(e.error || '')));
window.addEventListener('unhandledrejection', e => { const r = e.reason; if (r instanceof ApiError || r?.name === 'AbortError') return; PageErrors.show(r?.message || String(r)); });

// ------------------------------------------------------------------ 2. offline bar
const NetBar = {
  show(off) {
    let el = document.getElementById('net-bar');
    if (!off) { if (el) { el.textContent = 'Back online'; el.classList.add('ok'); setTimeout(() => el.remove(), 2500); } return; }
    if (!el) { el = document.createElement('div'); el.id = 'net-bar'; el.setAttribute('role', 'status'); document.body.appendChild(el); }
    el.classList.remove('ok');
    el.textContent = 'You are offline. What you type is kept; it will be sent when the connection returns.';
  },
};
window.addEventListener('offline', () => NetBar.show(true));
window.addEventListener('online', () => NetBar.show(false));
if (!navigator.onLine) document.addEventListener('DOMContentLoaded', () => NetBar.show(true));

// ------------------------------------------------------------------ 3. in-app dialogs
/** Its own layer above any open form (like the sign-in prompt), so a confirm from inside a modal does not wipe that modal. Resolves with the result. */
function uiDialog({ title = '', message = '', input = null, ok = 'OK', cancel = 'Cancel', danger = false }) {
  return new Promise(resolve => {
    const prev = document.activeElement;
    const box = document.createElement('div');
    box.className = 'modal-container ui-dialog'; box.style.zIndex = 9400;
    box.innerHTML = `<div class="modal-backdrop" data-x></div>
      <div class="modal-box" role="dialog" aria-modal="true" aria-labelledby="uid-t" aria-describedby="uid-m" style="max-width:440px">
        <h3 id="uid-t"></h3><p class="prewrap" id="uid-m"></p>
        ${input ? `<div class="portal-field"><label for="uid-in" class="sr-only">Your answer</label>${input.multiline ? '<textarea id="uid-in" rows="3"></textarea>' : '<input id="uid-in" autocomplete="off">'}<p class="portal-error" id="uid-err" role="alert"></p></div>` : ''}
        <div class="modal-actions"><button type="button" class="btn btn-secondary" id="uid-no"></button><button type="button" class="btn ${danger ? 'btn-danger' : 'btn-primary'}" id="uid-ok"></button></div>
      </div>`;
    box.querySelector('#uid-t').textContent = title || (input ? 'Please enter' : 'Are you sure?');
    box.querySelector('#uid-m').textContent = message;
    box.querySelector('#uid-ok').textContent = ok; box.querySelector('#uid-no').textContent = cancel;
    document.body.appendChild(box);
    const field = box.querySelector('#uid-in');
    if (field) { field.value = input.value || ''; if (input.placeholder) field.placeholder = input.placeholder; if (input.maxlength) field.maxLength = input.maxlength; }
    const done = v => { box.remove(); document.removeEventListener('keydown', keys, true); prev?.focus?.(); resolve(v); };
    const submit = () => {
      if (!field) return done(true);
      const v = field.value.trim();
      if (input.required && !v) { box.querySelector('#uid-err').textContent = 'Please fill this in.'; field.setAttribute('aria-invalid', 'true'); return field.focus(); }
      done(v);
    };
    const keys = e => {
      if (e.key === 'Escape') { e.stopImmediatePropagation(); done(field ? null : false); }
      else if (e.key === 'Enter' && !(field && field.tagName === 'TEXTAREA')) { e.preventDefault(); submit(); }
      else if (e.key === 'Tab') {                                                    // keep the keyboard inside the dialog
        const f = [...box.querySelectorAll('input, textarea, button')]; const i = f.indexOf(document.activeElement);
        if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); } else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
      }
    };
    document.addEventListener('keydown', keys, true);
    box.querySelector('#uid-ok').onclick = submit;
    box.querySelector('#uid-no').onclick = () => done(field ? null : false);
    box.querySelector('[data-x]').onclick = () => done(field ? null : false);
    (field || box.querySelector(danger ? '#uid-no' : '#uid-ok')).focus();             // a risky action starts on Cancel
  });
}
/** await uiConfirm('Delete this file?') -> true / false. Words that sound destructive get a red button that does not have the focus. */
function uiConfirm(message, opts = {}) {
  const danger = opts.danger ?? /\b(delete|remove|end|cancel|suspend|withdraw|clear|reset|leave|discard|revoke|close|stop|kick|deny|decline|refuse|undo|erase|replace|overwrite)\b/i.test(message);
  return uiDialog({ message, ok: opts.ok || (danger ? 'Yes, go ahead' : 'OK'), cancel: opts.cancel || 'Cancel', danger, title: opts.title });
}
/** await uiPrompt('Subject name', {value: ''}) -> the text, or null when cancelled. */
function uiPrompt(message, opts = {}) {
  return uiDialog({ message, title: opts.title || '', input: { value: opts.value || '', placeholder: opts.placeholder || '', required: opts.required, multiline: opts.multiline, maxlength: opts.maxlength }, ok: opts.ok || 'OK' });
}
