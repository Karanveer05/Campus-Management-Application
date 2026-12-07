/* ====== OWNER PANEL: shell (sidebar menu, routing) ====== */

const OwnerUI = { tab: 'dashboard', staffFilter: {} };
const oErr = e => showToast(e.message, 'error', 6000);
const oWhen = iso => iso ? new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' }) : '';
const oVal = id => document.getElementById(id).value.trim();

function initOwnerPortal() {
  const u = Portal.user, c = u.college || {};
  document.getElementById('owner-name').textContent = u.name;
  document.getElementById('owner-meta').textContent = c.short_name || c.name || 'Owner';
  document.getElementById('owner-top-avatar').textContent = (u.name || 'O').trim()[0].toUpperCase();
  Nav.renderOwner(document.getElementById('owner-tabs'));
  QuickNav.init('o-qs-input', 'o-qs-list', () => navFlat(OWNER_NAV).map(([id, label]) => ({ label, run: () => ownerGo(id) })));
  ownerGo(OwnerUI.tab);
}

const OWNER_PAGES = {
  dashboard: b => ownerDashboard(b),
  departments: b => ownerDepartments(b),
  staff: b => ownerStaff(b),
  import: b => ownerImport(b),
  deptchanges: b => ownerDeptChanges(b),
  notices: b => ownerNotices(b),
  audit: b => ownerAudit(b),
  reports: b => ownerReports(b),
  backups: b => ownerBackups(b),
  email: b => ownerEmail(b),
  policies: b => ownerPolicies(b),
  college: b => ownerCollege(b),
  profile: b => ownerProfile(b),
};

function ownerGo(tab) {
  if (!OWNER_PAGES[tab]) tab = 'dashboard';
  OwnerUI.tab = tab;
  NavHistory.push(tab);
  const item = navFlat(OWNER_NAV).find(i => i[0] === tab), section = OWNER_NAV.find(([, items]) => items.some(i => i[0] === tab))[0], label = item[1];
  document.getElementById('owner-head').innerHTML = tab === 'dashboard' ? pageHead('Owner Dashboard', ['Dashboard', 'Owner Dashboard']) : pageHead(label, ['Dashboard', section === 'Main' ? 'Main' : section, label]);
  document.querySelectorAll('#owner-tabs .tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
  const body = document.getElementById('owner-body'); loading(body);
  if (tab === 'import' && typeof OI !== 'undefined') { OI.view = 'start'; OI.preview = OI.result = null; }     // an old result (with its temporary passwords) is never shown again; earlier uploads can be continued from the list
  OWNER_PAGES[tab](body);
  window.scrollTo({ top: 0 });
}

/** Where a person is told their login: copyable, and printed from the same window. */
function ownerShowLogin(r) {
  openModal(`<h3>New temporary password</h3><p class="muted small">Give this to ${esc(r.name || 'the person')}. They must choose their own password the first time they sign in.</p>
    <div class="o-cred"><div><small>Staff ID (username)</small><b>${esc(r.staff_id)}</b></div><div><small>Temporary password</small><b class="o-pw">${esc(r.temp_password)}</b></div></div>
    <div class="modal-actions"><button class="btn btn-secondary" id="oc-copy">Copy both</button><button class="btn btn-primary" onclick="closeModal()">Done</button></div>`);
  document.getElementById('oc-copy').onclick = () => { navigator.clipboard?.writeText(`Staff ID: ${r.staff_id}\nTemporary password: ${r.temp_password}`).then(() => showToast('Copied', 'success', 1500)); };
}
