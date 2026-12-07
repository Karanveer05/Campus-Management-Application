/* ====== AUDIENCE PICKER (teacher): one filter UI reused by assignments, attendance, announcements ====== */

function audienceHtml(p) {
  const f = (id, label, ph = '') => `<div class="portal-field"><label for="${p}-${id}">${label}</label><input id="${p}-${id}" placeholder="${ph}" autocomplete="off" /></div>`;
  return `<fieldset class="audience" id="${p}-box"><legend>Send to</legend>
    <div class="portal-grid">
      <div class="portal-field"><label for="${p}-year">Year</label><select id="${p}-year"><option value="">Any</option>${[1, 2, 3, 4].map(y => `<option value="${y}">${y}</option>`).join('')}</select></div>
      ${f('branch', 'Branch', 'e.g. CSE')}${f('section', 'Section', 'e.g. A')}${f('subsection', 'Subsection', 'e.g. A1')}
    </div>
    <details><summary>Specific students</summary>
      <div class="portal-grid">${f('sname', 'Name contains')}${f('urns', 'URNs (comma separated)')}${f('crns', 'CRNs (comma separated)')}${f('rolls', 'Roll numbers (comma separated)')}</div>
    </details>
    <div class="audience-preview muted" id="${p}-preview">Choose at least one filter</div></fieldset>`;
}
function readAudience(p) {
  const v = id => document.getElementById(`${p}-${id}`).value.trim();
  const list = id => v(id).split(',').map(s => s.trim()).filter(Boolean);
  const a = {};
  if (v('year')) a.year = parseInt(v('year'), 10);
  for (const k of ['branch', 'section', 'subsection']) if (v(k)) a[k] = v(k);
  if (v('sname')) a.name = v('sname');
  if (list('urns').length) a.urns = list('urns');
  if (list('crns').length) a.crns = list('crns');
  if (list('rolls').length) a.roll_numbers = list('rolls');
  return a;
}
function bindAudiencePreview(p, onChange) {
  let timer;
  const box = document.getElementById(`${p}-box`), out = document.getElementById(`${p}-preview`);
  const run = async () => {
    const a = readAudience(p);
    if (onChange) onChange(a);
    if (!Object.keys(a).length) { out.textContent = 'Choose at least one filter'; return; }
    try {
      const r = await Api.post('/api/targeting/preview', a);
      out.innerHTML = r.count
        ? `<strong>${r.count}</strong> student${r.count === 1 ? '' : 's'}: ${esc(r.students.slice(0, 5).map(s => s.name).join(', '))}${r.count > 5 ? '…' : ''}`
        : '<span class="text-danger">No students match these filters</span>';
    } catch (e) { out.textContent = e.message; }
  };
  box.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 350); });
}
