/* ====== OWNER PANEL: audit log, college details, my profile ====== */

const OA = { f: { q: '', action: '', department: '', actor: '', date_from: '', date_to: '' }, page: 0 };

async function ownerAudit(body) {
  const f = OA.f, size = 25;
  const qs = new URLSearchParams({ limit: size, offset: OA.page * size }); Object.entries(f).forEach(([k, v]) => v && qs.set(k, v));
  let r; try { r = await Api.get('/api/owner/audit?' + qs); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const groups = [...new Set(r.actions.map(a => a.split('.')[0]))];
  body.innerHTML = `<div class="card ss-card tf-bar"><div class="tf-filters"><input id="oa-q" type="search" placeholder="🔍 Search who, what or details" value="${esc(f.q)}" />
      <select id="oa-act" aria-label="Action"><option value="">All actions</option>${groups.map(g => `<option value="${esc(g)}" ${f.action === g ? 'selected' : ''}>${esc(g)}</option>`).join('')}</select>
      <input id="oa-dept" placeholder="Department" size="8" value="${esc(f.department)}" /><input id="oa-actor" placeholder="Done by" size="10" value="${esc(f.actor)}" />
      <label class="tf-date">From <input type="date" id="oa-from" value="${f.date_from}" /></label><label class="tf-date">to <input type="date" id="oa-to" value="${f.date_to}" /></label><button class="btn btn-secondary btn-sm" id="oa-clear">Clear</button></div></div>
    <div class="card ss-card"><p class="muted small">${r.total} ${r.total === 1 ? 'entry' : 'entries'}. The log is a permanent record: entries cannot be changed or deleted.</p>
    ${r.items.length ? `<div class="table-wrap"><table class="ss-table"><thead><tr><th>When</th><th>Who</th><th>What</th><th>About</th><th>Details</th></tr></thead><tbody>${r.items.map(a => `<tr><td>${esc(oWhen(a.at))}</td><td>${esc(a.actor)}<br><small class="muted">${esc(a.role)}</small></td><td><b>${esc(oAction(a.action))}</b><br><small class="muted">${esc(a.action)}</small></td>
      <td>${esc(a.target)}${a.department ? `<br><small class="muted">${esc(a.department)}</small>` : ''}</td><td><small>${Object.entries(a.detail).map(([k, v]) => `${esc(k.replace(/_/g, ' '))}: ${esc(typeof v === 'object' ? JSON.stringify(v) : String(v))}`).join('<br>')}</small></td></tr>`).join('')}</tbody></table></div>
      <div class="tf-actions"><button class="btn btn-secondary btn-sm" id="oa-prev" ${OA.page ? '' : 'disabled'}>‹ Newer</button><span class="muted small">Page ${OA.page + 1} of ${Math.max(1, Math.ceil(r.total / size))}</span><button class="btn btn-secondary btn-sm" id="oa-next" ${(OA.page + 1) * size >= r.total ? 'disabled' : ''}>Older ›</button></div>` : empty('📜', 'Nothing matches', 'Change the filters.')}</div>`;
  const read = () => { Object.assign(OA.f, { q: oVal('oa-q'), action: oVal('oa-act'), department: oVal('oa-dept'), actor: oVal('oa-actor'), date_from: oVal('oa-from'), date_to: oVal('oa-to') }); OA.page = 0; ownerAudit(body); };
  ['oa-act', 'oa-from', 'oa-to'].forEach(id => document.getElementById(id).onchange = read);
  let t; ['oa-q', 'oa-dept', 'oa-actor'].forEach(id => document.getElementById(id).oninput = () => { clearTimeout(t); t = setTimeout(read, 350); });
  document.getElementById('oa-clear').onclick = () => { OA.f = { q: '', action: '', department: '', actor: '', date_from: '', date_to: '' }; OA.page = 0; ownerAudit(body); };
  document.getElementById('oa-prev')?.addEventListener('click', () => { OA.page--; ownerAudit(body); });
  document.getElementById('oa-next')?.addEventListener('click', () => { OA.page++; ownerAudit(body); });
}

async function ownerCollege(body) {
  let c; try { c = await Api.get('/api/owner/college'); } catch (e) { body.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
  const F = [['name', 'College name *', 'maxlength="200"'], ['short_name', 'Short name'], ['code', 'College code'], ['affiliation', 'Affiliated to (university)'], ['address', 'Address'], ['city', 'City'], ['state', 'State'], ['pincode', 'PIN code'],
    ['official_email', 'Official email', 'type="email"'], ['phone', 'Phone'], ['website', 'Website'], ['principal', 'Principal'], ['established', 'Year established', 'maxlength="4" inputmode="numeric"']];
  body.innerHTML = `<div class="card ss-card"><h3>College details</h3><p class="muted small">The official details registered when the college was set up. There is one owner for the college, and the owner can update these.</p>
    <div class="portal-grid">${F.map(([k, l, x = '']) => `<div class="portal-field"><label for="oc-${k}">${l}</label><input id="oc-${k}" value="${esc(c[k] || '')}" ${x} /></div>`).join('')}</div>
    <div class="portal-error" id="oc-err" role="alert"></div><button class="btn btn-primary" id="oc-save">Save changes</button></div>`;
  document.getElementById('oc-save').onclick = ev => act(ev.target, async () => { const b = {}; F.forEach(([k]) => { b[k] = oVal('oc-' + k); }); const r = await Api.put('/api/owner/college', b); Portal.user.college = r; showToast('College details saved', 'success', 2500); }, document.getElementById('oc-err'));
}

function ownerProfile(body) {
  const u = Portal.user, c = u.college || {};
  body.innerHTML = `<div class="card ss-card"><h3>${esc(u.name)}</h3><p class="muted">Owner of ${esc(c.name || 'the college')}</p>
      <div class="of-row"><span>Email (sign-in)</span><b>${esc(u.email)}</b></div><div class="of-row"><span>Role</span><b>Owner (the only one for this college)</b></div></div>
    <div class="card ss-card"><h3>Sign-in and security</h3><p class="muted small">Codes are sent to your email. Changing your password signs you out of every other device.</p>
      <div class="tf-actions" style="justify-content:flex-start"><button class="btn btn-primary" id="op-pw">Change my password</button><button class="btn btn-secondary" id="op-em">Change my email</button></div></div>`;
  document.getElementById('op-pw').onclick = () => {
    openModal(`<h3>Change my password</h3><p class="muted small">We email a 6-digit code to ${esc(u.email)}.</p>
      <div class="portal-field"><label for="op-code">Code</label><input id="op-code" inputmode="numeric" maxlength="6" /></div><div class="portal-field"><label for="op-new">New password (8+ characters)</label><input id="op-new" type="password" autocomplete="new-password" /></div>
      <div class="portal-error" id="op-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-secondary" id="op-send">Email me a code</button><button class="btn btn-primary" id="op-ok">Change password</button></div>`);
    document.getElementById('op-send').onclick = ev => act(ev.target, async () => { const r = await Api.post('/api/auth/passcode/request', { channel: 'email' }); showToast(r.message, 'success', 5000); }, document.getElementById('op-err'));
    document.getElementById('op-ok').onclick = ev => act(ev.target, async () => { const r = await Api.post('/api/auth/passcode/confirm', { code: oVal('op-code'), new_password: document.getElementById('op-new').value }); Api.setToken(r.access_token); closeModal(); showToast('Password changed', 'success', 3000); }, document.getElementById('op-err'));
  };
  document.getElementById('op-em').onclick = () => {
    openModal(`<h3>Change my email</h3><p class="muted small">We email a code to your current address. Then enter the code and the new email.</p>
      <div class="portal-field"><label for="oe-new">New email</label><input id="oe-new" type="email" /></div><div class="portal-field"><label for="oe-code">Code</label><input id="oe-code" inputmode="numeric" maxlength="6" /></div>
      <div class="portal-error" id="oe-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-secondary" id="oe-send">Email me a code</button><button class="btn btn-primary" id="oe-ok">Change email</button></div>`);
    document.getElementById('oe-send').onclick = ev => act(ev.target, async () => { const r = await Api.post('/api/auth/email/request'); showToast(r.message, 'success', 5000); }, document.getElementById('oe-err'));
    document.getElementById('oe-ok').onclick = ev => act(ev.target, async () => { const r = await Api.post('/api/auth/email/confirm', { code: oVal('oe-code'), new_email: oVal('oe-new') }); Portal.user.email = r.email; closeModal(); showToast(r.message, 'success', 4000); ownerProfile(body); }, document.getElementById('oe-err'));
  };
}
