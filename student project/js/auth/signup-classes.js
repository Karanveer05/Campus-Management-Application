/* ====== SIGN-UP: pick branch, year, section and sub-section from the real classes in the college timetables ====== */

const ORD = { 1: '1st', 2: '2nd', 3: '3rd', 4: '4th' };
const SignupClasses = { data: null };

async function portalLoadClasses() {
  if (SignupClasses.data || !document.getElementById('ps-branch')) return;
  try { SignupClasses.data = (await Api.get('/api/college/classes/all')).departments; } catch (e) { return; }          // not reachable: the plain boxes stay
  const deps = SignupClasses.data, keys = Object.keys(deps);
  if (!keys.length) return;
  const hasData = k => deps[k] && Object.keys(deps[k].years || {}).length > 0;
  const field = (id, html) => { const el = document.getElementById(id); if (el) el.outerHTML = html; };
  const opts = (xs, none) => (none ? '<option value="">None</option>' : '') + xs.map(x => `<option value="${esc(x)}">${esc(x)}</option>`).join('');
  field('ps-branch', `<select id="ps-branch">${keys.map(k => `<option value="${esc(k)}">${esc(k)} (${esc(deps[k].name)})</option>`).join('')}<option value="__other">Another branch…</option></select>`);
  field('ps-section', '<select id="ps-section"></select>');
  field('ps-subsection', '<select id="ps-subsection"></select>');
  const yr = document.getElementById('ps-year'), br = document.getElementById('ps-branch');
  const note = document.createElement('span'); note.className = 'portal-hint hidden'; note.id = 'ps-branch-note'; br.insertAdjacentElement('afterend', note);

  const years = () => (deps[br.value] && deps[br.value].years) || {};
  const asText = on => {                                                   // plain boxes when the college timetable does not cover this branch yet
    for (const [id, ph] of [['ps-section', 'e.g. A'], ['ps-subsection', 'e.g. A1']]) {
      const el = document.getElementById(id);
      if (on && el.tagName === 'SELECT') el.outerHTML = `<input id="${id}" placeholder="${ph}" />`;
      if (!on && el.tagName === 'INPUT') el.outerHTML = `<select id="${id}"></select>`;
    }
  };
  const refreshSubs = () => {
    const sec = document.getElementById('ps-section'), sub = document.getElementById('ps-subsection');
    if (sub.tagName !== 'SELECT') return;
    sub.innerHTML = opts((years()[yr.value] || {})[sec.value] || [], true);
  };
  const refreshSections = () => {
    const sec = document.getElementById('ps-section');
    if (sec.tagName === 'SELECT') { sec.innerHTML = opts(Object.keys(years()[yr.value] || {})); sec.onchange = refreshSubs; }
    refreshSubs();
  };
  const refreshYears = () => {
    const known = hasData(br.value);
    asText(!known);
    yr.innerHTML = (known ? Object.keys(years()) : ['1', '2', '3', '4']).map(y => `<option value="${y}">${ORD[y] || y + 'th'}</option>`).join('');
    note.classList.toggle('hidden', known);
    note.textContent = "We have not saved this department's timetable yet. Type your section; we read your department's website when you sign up.";
    refreshSections();
    portalSemesterOptions();
  };
  br.onchange = () => {
    if (br.value === '__other') {                                            // a branch the college sites are not set up for: type it
      br.outerHTML = '<input id="ps-branch" placeholder="e.g. Mining" />';
      asText(true);
      note.textContent = 'The college website timetable is only loaded for the departments listed. You can add your classes by hand or upload your timetable.';
      note.classList.remove('hidden');
      return;
    }
    refreshYears();
  };
  yr.onchange = () => { refreshSections(); portalSemesterOptions(); };
  refreshYears();
}
