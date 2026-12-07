/* ====== QUICK NAV: top-bar search that jumps to a page (Ctrl+K / ⌘K to focus) ====== */

const QuickNav = {
  getItems: () => [],

  /** Wire the search box in the visible top bar. items(): [{label, run}] built fresh on each keystroke. */
  init(inputId, listId, items) {
    const input = document.getElementById(inputId), list = document.getElementById(listId);
    if (!input || !list || input.dataset.bound) return;
    input.dataset.bound = '1';
    let sel = 0, shown = [];
    const render = () => {
      const raw = input.value.trim(), q = raw.toLowerCase();
      shown = q ? items().filter(i => i.label.toLowerCase().includes(q)).slice(0, 6) : [];
      if (typeof CollegeAI !== 'undefined') {                         // the college assistant answers questions: first when it looks like one, otherwise after the pages
        const ai = { icon: '🎓', label: raw ? `Ask the college assistant: ${raw.length > 60 ? raw.slice(0, 57) + '…' : raw}` : 'Ask the college assistant about the college', ask: true, run: () => CollegeAI.open(raw) };
        if (!raw || !shown.length || CollegeAI.isQuestion(raw)) shown.unshift(ai); else shown.push(ai);
      }
      sel = 0;
      list.innerHTML = shown.length ? shown.map((i, n) => `<button type="button" class="qn-item${n === sel ? ' on' : ''}${i.ask ? ' qn-ai' : ''}" data-i="${n}">${esc(i.icon || '')} ${esc(i.label)}</button>`).join('')
        : (q ? '<div class="qn-none">No matching page</div>' : '');
      list.classList.toggle('open', !!shown.length);
      list.querySelectorAll('.qn-item').forEach(b => b.onmousedown = e => { e.preventDefault(); pick(+b.dataset.i); });
    };
    const pick = n => { const it = shown[n]; if (!it) return; input.value = ''; render(); input.blur(); it.run(); };
    input.addEventListener('input', render);
    input.addEventListener('blur', () => setTimeout(() => list.classList.remove('open'), 120));
    input.addEventListener('focus', render);
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault(); sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + shown.length) % (shown.length || 1);
        list.querySelectorAll('.qn-item').forEach((b, n) => b.classList.toggle('on', n === sel));
      } else if (e.key === 'Enter') { e.preventDefault(); pick(sel); }
      else if (e.key === 'Escape') { input.value = ''; render(); input.blur(); }
    });
  },
};

document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    const el = [...document.querySelectorAll('.quick-search input')].find(i => i.offsetParent !== null);
    if (el) { e.preventDefault(); el.focus(); }
  }
});
