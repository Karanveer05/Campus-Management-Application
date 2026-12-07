/* ====== STUDENT PANEL: Expenses (my spending and budget, and groups that split shared costs) ====== */

const EX = { tab: 'mine', month: null, gid: null, gtab: 'expenses', me: null };
const EX_CATS = { Food: ['🍕', '#f59e0b'], Transport: ['🚌', '#3b82f6'], Stationery: ['✏️', '#8b5cf6'], Books: ['📚', '#10b981'], Entertainment: ['🎬', '#ef4444'], Health: ['💊', '#06b6d4'],
  Clothing: ['👕', '#f97316'], Groceries: ['🛒', '#84cc16'], Rent: ['🏠', '#64748b'], Utilities: ['💡', '#eab308'], Trip: ['✈️', '#0ea5e9'], Miscellaneous: ['💰', '#6b7280'] };
const exCat = c => EX_CATS[c] || EX_CATS.Miscellaneous;
const exMoney = p => '₹' + (Math.abs(p) / 100).toLocaleString('en-IN', { minimumFractionDigits: p % 100 ? 2 : 0, maximumFractionDigits: 2 });
const exPaise = v => Math.round(parseFloat(v || 0) * 100);
const exToday = () => { const d = new Date(); return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; };
const exMonthOf = d => d.slice(0, 7);
const exShiftMonth = (m, n) => { const d = new Date(+m.slice(0, 4), +m.slice(5) - 1 + n, 1); return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}`; };
const exMonthName = m => new Date(+m.slice(0, 4), +m.slice(5) - 1, 1).toLocaleString('en-IN', { month: 'long', year: 'numeric' });
const exWhen = (day, time) => `${new Date(day + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}${time ? ' · ' + to12h(time) : ''}`;
const exBalText = b => b > 0 ? `<span class="ex-pos">gets back ${exMoney(b)}</span>` : b < 0 ? `<span class="ex-neg">owes ${exMoney(b)}</span>` : '<span class="muted">settled up</span>';
const exErr = e => showToast(e.message, 'error', 6000);

ServerPages.expense = async function () {
  const el = document.getElementById('page-expense');
  EX.month = EX.month || exMonthOf(exToday());
  el.innerHTML = pageHead('Expenses', ['Dashboard', 'Personal', 'Expenses']) + `<div class="page-body"><div class="ss-tabs" role="tablist">${[['mine', 'My spending'], ['groups', 'Groups']].map(([id, l]) => `<button class="ss-tab ${EX.tab === id ? 'active' : ''}" role="tab" data-extab="${id}">${l}</button>`).join('')}</div><div id="ex-body" class="mt"></div></div>`;
  el.querySelectorAll('[data-extab]').forEach(b => b.onclick = () => { EX.tab = b.dataset.extab; EX.gid = null; ServerPages.expense(); });
  const host = document.getElementById('ex-body'); loading(host);
  try { await (EX.tab === 'mine' ? exMine(host) : EX.gid ? exGroup(host) : exGroups(host)); } catch (e) { if (host.isConnected) host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; }
};
const exReload = () => ServerPages.expense();

/* ---------------------------------------------------------------- my spending */
async function exMine(host) {
  const p = await Api.get('/api/expenses/personal?month=' + EX.month);
  if (!host.isConnected) return;
  const pct = p.budget ? Math.min(100, Math.round(100 * p.spent / p.budget)) : 0, left = p.budget == null ? null : p.budget - p.spent, ins = p.insight;
  host.innerHTML = `<div class="card ex-hero"><div class="ex-herotop"><div><div class="ex-nav"><button data-m="-1" aria-label="Previous month">‹</button><span>${esc(exMonthName(p.month))} budget</span><button data-m="1" aria-label="Next month" ${p.month >= exMonthOf(exToday()) ? 'disabled' : ''}>›</button></div>
      <div class="ex-big">${p.budget == null ? 'Not set' : exMoney(p.budget)}</div></div><button class="ex-ghost" id="ex-budget">${p.budget == null ? 'Set budget' : 'Edit budget'}</button></div>
    <div class="ex-two"><div><small>Spent</small><b>${exMoney(p.spent)}</b><em>${exMoney(p.own)} yours + ${exMoney(p.group_share)} group shares</em></div><div><small>Remaining</small><b class="${left != null && left < 0 ? 'ex-red' : ''}">${left == null ? '—' : (left < 0 ? '-' : '') + exMoney(left)}</b></div></div>
    <div class="ex-prog"><i style="width:${pct}%" class="${pct > 90 ? 'hot' : ''}"></i></div><small>${p.budget ? pct + '% of budget used' : 'Set a monthly budget to track it'}</small>
    ${ins.daily_allowance != null ? `<p class="ex-ins">💡 You can spend about <b>${exMoney(ins.daily_allowance)}</b> a day for the next ${ins.days_left} days.${ins.projected && p.budget && ins.projected > p.budget ? ` At this pace you will spend ${exMoney(ins.projected)} this month, which is over your budget.` : ''}</p>` : ''}</div>
    <div class="ex-actions"><button class="btn btn-primary" id="ex-add">+ Add expense</button>${p.items.some(i => i.kind === 'personal') ? '<button class="btn btn-secondary" id="ex-clear">Clear my expenses of this month</button>' : ''}</div>
    ${Object.keys(p.categories).length ? `<div class="card ss-card"><h3>📂 By category</h3>${Object.entries(p.categories).map(([c, a]) => { const [ic, col] = exCat(c), w = Math.round(100 * a / p.spent);
      return `<div class="ex-cat"><span class="ex-ci">${ic}</span><div><div class="ex-cattop"><b>${esc(c)}</b><span class="muted">${exMoney(a)} (${w}%)</span></div><div class="ex-prog thin"><i style="width:${w}%;background:${col}"></i></div></div></div>`; }).join('')}</div>` : ''}
    <div class="card ss-card"><h3>🧾 Transactions</h3>${p.items.length ? p.items.map(i => { const [ic] = exCat(i.category);
      return `<div class="ex-row"><span class="ex-ci big">${ic}</span><div class="ex-main"><b>${esc(i.title)}</b><small class="muted">${esc(i.category)} · ${esc(exWhen(i.day))}${i.note ? ' · ' + esc(i.note) : ''}</small>
        ${i.kind === 'group' ? `<small><span class="chip chip-info">Group: ${esc(i.group)}</span> your share of ${exMoney(i.total)}</small>` : ''}</div>
        <div class="ex-amt"><b class="ex-neg">-${exMoney(i.amount)}</b>${i.kind === 'personal' ? `<button class="ex-link" data-del="${i.id}">Delete</button>` : `<button class="ex-link" data-grp="${i.group_id}">Open group</button>`}</div></div>`; }).join('')
      : empty('💸', 'No expenses this month', 'Add your first expense, or split one with friends in Groups.')}</div>`;
  host.querySelectorAll('[data-m]').forEach(b => b.onclick = () => { EX.month = exShiftMonth(EX.month, +b.dataset.m); exReload(); });
  document.getElementById('ex-budget').onclick = () => exBudgetModal(p);
  document.getElementById('ex-add').onclick = () => exPersonalModal();
  document.getElementById('ex-clear')?.addEventListener('click', async () => { if (await uiConfirm('Delete all your own expenses of ' + exMonthName(p.month) + '? Group expenses stay.')) Api.del('/api/expenses/personal/expenses?month=' + p.month).then(exReload).catch(exErr); });
  host.querySelectorAll('[data-del]').forEach(b => b.onclick = () => Api.del('/api/expenses/personal/expenses/' + b.dataset.del).then(() => { showToast('Deleted', 'info', 1800); exReload(); }).catch(exErr));
  host.querySelectorAll('[data-grp]').forEach(b => b.onclick = () => { EX.tab = 'groups'; EX.gid = +b.dataset.grp; EX.gtab = 'expenses'; exReload(); });
}
function exBudgetModal(p) {
  openModal(`<h3>💰 Budget for ${esc(exMonthName(p.month))}</h3><div class="portal-field"><label for="exb">Amount (₹)</label><input id="exb" type="number" min="1" max="1000000" step="1" value="${p.budget ? p.budget / 100 : ''}" /></div>
    <div class="portal-error" id="exb-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="exb-ok">Save</button></div>`);
  document.getElementById('exb-ok').onclick = ev => act(ev.target, async () => {
    const v = exPaise(document.getElementById('exb').value);
    if (v <= 0 || v > 100000000) throw new Error('Enter a budget between ₹1 and ₹10,00,000.');
    await Api.put('/api/expenses/personal/budget', { month: p.month, amount: v }); closeModal(); exReload();
  }, document.getElementById('exb-err'));
}
function exCatSelect(id, val) { return `<select id="${id}">${Object.keys(EX_CATS).map(c => `<option value="${c}" ${c === val ? 'selected' : ''}>${EX_CATS[c][0]} ${c}</option>`).join('')}</select>`; }
function exPersonalModal() {
  openModal(`<h3>💸 Add expense</h3><div class="portal-field"><label for="pe-t">What was it?</label><input id="pe-t" maxlength="120" placeholder="Canteen lunch" /></div>
    <div class="portal-grid"><div class="portal-field"><label for="pe-a">Amount (₹)</label><input id="pe-a" type="number" min="0.01" step="0.01" /></div><div class="portal-field"><label for="pe-c">Category</label>${exCatSelect('pe-c', 'Food')}</div></div>
    <div class="portal-grid"><div class="portal-field"><label for="pe-d">Date</label><input id="pe-d" type="date" value="${exToday()}" max="${exToday()}" /></div><div class="portal-field"><label for="pe-n">Note (optional)</label><input id="pe-n" maxlength="300" /></div></div>
    <div class="portal-error" id="pe-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="pe-ok">Add</button></div>`);
  document.getElementById('pe-ok').onclick = ev => act(ev.target, async () => {
    const v = id => document.getElementById(id).value.trim(), amount = exPaise(v('pe-a'));
    if (!v('pe-t')) throw new Error('Write what the expense was.');
    if (amount <= 0) throw new Error('Enter the amount.');
    const day = v('pe-d');
    await Api.post('/api/expenses/personal/expenses', { title: v('pe-t'), amount, category: v('pe-c'), day, note: v('pe-n') });
    closeModal(); showToast('Expense added', 'success', 1800); EX.month = exMonthOf(day); exReload();
  }, document.getElementById('pe-err'));
}

/* ---------------------------------------------------------------- the list of groups */
async function exGroups(host) {
  const [r, upi] = await Promise.all([Api.get('/api/expenses/groups'), Api.get('/api/expenses/upi')]);
  if (!host.isConnected) return;
  host.innerHTML = `${r.invites.map(i => `<div class="gp-note">${esc(i.emoji)} <b>${esc(i.invited_by)}</b> invited you to <b>${esc(i.name)}</b> <button class="btn btn-primary btn-sm" data-acc="${i.group_id}">Accept</button> <button class="btn btn-secondary btn-sm" data-dec="${i.group_id}">Decline</button></div>`).join('')}
    <div class="ex-actions"><button class="btn btn-primary" id="ex-newg">+ New group</button></div>
    <div class="card ss-card ex-upi"><div><b>💳 My UPI ID</b><p class="muted small">Group members see it so they can pay you with one tap. Leave it empty to hide it.</p></div>
      <div class="ex-upirow"><input id="ex-upi" placeholder="name@okaxis" maxlength="60" value="${esc(upi.upi_id)}" aria-label="My UPI ID" /><button class="btn btn-secondary btn-sm" id="ex-upi-save">Save</button></div></div>
    ${r.groups.length ? `<div class="ex-groups">${r.groups.map(g => `<button class="card ex-gcard" data-g="${g.id}"><span class="ex-gemoji">${esc(g.emoji)}</span><b>${esc(g.name)}</b><small class="muted">${g.members} members · ${exMoney(g.total_spent)} spent</small>
      <span>${exBalText(g.my_balance)}</span>${g.pending_settlements ? `<span class="chip chip-warning">${g.pending_settlements} payment to confirm</span>` : ''}</button>`).join('')}</div>`
      : empty('👥', 'No groups yet', 'Create a group for your flat, a trip or a project, add classmates, and split what you spend together.')}`;
  host.querySelectorAll('[data-g]').forEach(b => b.onclick = () => { EX.gid = +b.dataset.g; EX.gtab = 'expenses'; exReload(); });
  host.querySelectorAll('[data-acc],[data-dec]').forEach(b => b.onclick = () => Api.post(`/api/expenses/invites/${b.dataset.acc || b.dataset.dec}/${b.dataset.acc ? 'accept' : 'decline'}`).then(exReload).catch(exErr));
  document.getElementById('ex-upi-save').onclick = ev => act(ev.target, async () => { await Api.put('/api/expenses/upi', { upi_id: document.getElementById('ex-upi').value }); showToast('UPI ID saved', 'success', 2000); });
  document.getElementById('ex-newg').onclick = () => {
    openModal(`<h3>New group</h3><div class="portal-field"><label for="ng-n">Group name</label><input id="ng-n" maxlength="80" placeholder="Flat 4B, Goa trip, Project team…" /></div>
      <div class="portal-field"><label for="ng-e">Icon</label><select id="ng-e">${['👥', '🏠', '✈️', '🍕', '🎓', '🎉', '🚗', '🏕️'].map(e => `<option>${e}</option>`).join('')}</select></div>
      <p class="muted small">After creating it you can invite classmates by name, department, year, roll number or CRN. They join when they accept.</p>
      <div class="portal-error" id="ng-err" role="alert"></div><div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ng-ok">Create</button></div>`);
    document.getElementById('ng-ok').onclick = ev => act(ev.target, async () => {
      const name = document.getElementById('ng-n').value.trim(); if (!name) throw new Error('Give the group a name.');
      const r = await Api.post('/api/expenses/groups', { name, emoji: document.getElementById('ng-e').value }); closeModal(); EX.gid = r.id; EX.gtab = 'members'; await exReload(); setTimeout(() => exInviteModal(r.id), 300);
    }, document.getElementById('ng-err'));
  };
}

/* ---------------------------------------------------------------- one group */
async function exGroup(host) {
  const g = await Api.get('/api/expenses/groups/' + EX.gid);
  if (!host.isConnected) return;
  EX.me = g.me; EX.data = g;
  const mem = Object.fromEntries(g.members.map(m => [m.id, m])), amAdmin = g.members.find(m => m.id === g.me)?.role === 'admin';
  const pendingMine = g.settlements.filter(s => s.status === 'pending' && s.recorded_by !== g.me && [s.from.id, s.to.id].includes(g.me)).length;
  const tabs = [['expenses', 'Expenses'], ['balances', 'Balances' + (pendingMine ? ' ●' : '')], ['members', 'Members'], ['activity', 'Activity']];
  host.innerHTML = `<div class="ex-ghead"><button class="btn btn-secondary btn-sm" id="ex-back">‹ All groups</button><h2>${esc(g.emoji)} ${esc(g.name)}</h2>
      <span class="ex-gright"><button class="btn btn-secondary btn-sm" id="ex-leave">Leave group</button>${amAdmin ? '<button class="btn btn-danger btn-sm" id="ex-delgrp">Delete group</button>' : ''}</span></div>
    <div class="portal-cards kpis">${kpiCard({ icon: '💸', tone: 'blue', title: 'Group spent', value: exMoney(g.total_spent), sub: g.expenses.length + ' expenses' })}
      ${kpiCard({ icon: g.my_balance < 0 ? '📤' : '📥', tone: g.my_balance < 0 ? 'rose' : 'green', title: g.my_balance < 0 ? 'You owe' : g.my_balance > 0 ? 'You get back' : 'Your balance', value: g.my_balance ? exMoney(g.my_balance) : 'Settled up', sub: '' })}
      ${kpiCard({ icon: '👥', tone: 'cyan', title: 'Members', value: g.members.filter(m => m.status === 'active').length, sub: g.members.some(m => m.status === 'invited') ? g.members.filter(m => m.status === 'invited').length + ' invited' : '' })}</div>
    <div class="ex-actions"><button class="btn btn-primary" id="ex-gadd">+ Add expense</button><button class="btn btn-secondary" id="ex-gpay">Record a payment</button><button class="btn btn-secondary" id="ex-ginv">Invite people</button></div>
    <div class="ss-tabs">${tabs.map(([id, l]) => `<button class="ss-tab ${EX.gtab === id ? 'active' : ''}" data-gt="${id}">${l}</button>`).join('')}</div><div id="ex-gbody"></div>`;
  document.getElementById('ex-back').onclick = () => { EX.gid = null; exReload(); };
  host.querySelectorAll('[data-gt]').forEach(b => b.onclick = () => { EX.gtab = b.dataset.gt; exReload(); });
  document.getElementById('ex-leave').onclick = () => exLeave(g);
  document.getElementById('ex-delgrp')?.addEventListener('click', () => exDeleteGroup(g));
  document.getElementById('ex-gadd').onclick = () => exExpenseModal(g);
  document.getElementById('ex-gpay').onclick = () => exPayModal(g);
  document.getElementById('ex-ginv').onclick = () => exInviteModal(g.id);
  const body = document.getElementById('ex-gbody');
  if (EX.gtab === 'expenses') {
    body.innerHTML = (g.recurring.length ? `<div class="card ss-card"><h3>🔁 Repeats every month</h3>${g.recurring.map(r => `<div class="ex-brow"><span>${esc(r.title)} · ${exMoney(r.amount)} on day ${r.day_of_month} <small class="muted">(added by ${esc(r.created_by.name)})</small></span>${r.created_by.id === g.me || amAdmin ? `<button class="ex-link danger" data-stop="${r.id}">Stop repeating</button>` : ''}</div>`).join('')}</div>` : '')
      + (g.expenses.length ? g.expenses.map(e => { const [ic] = exCat(e.category), mine = e.my_paid - e.my_share, canEdit = e.created_by.id === g.me || amAdmin;
      return `<div class="card ex-exp"><div class="ex-row"><span class="ex-ci big">${ic}</span><div class="ex-main"><b>${esc(e.title)}</b>
        <small class="muted">${esc(exWhen(e.day, e.time))} · ${esc(e.category)} · added by ${esc(e.created_by.name)}${e.edited_at ? ' (edited)' : ''}</small>
        <small>💳 Paid by ${e.payers.map(p => `<b>${esc(p.id === g.me ? 'You' : p.name)}</b>${e.payers.length > 1 ? ' ' + exMoney(p.amount) : ''}`).join(' and ')} · split ${esc({ equal: 'equally', exact: 'by exact amounts', percent: 'by percentage', shares: 'by shares' }[e.split_type])}</small>
        ${e.note ? `<small class="ex-note">📝 ${esc(e.note)}</small>` : ''}</div>
        <div class="ex-amt"><b>${exMoney(e.amount)}</b><small>${mine > 0 ? `<span class="ex-pos">you lent ${exMoney(mine)}</span>` : mine < 0 ? `<span class="ex-neg">you owe ${exMoney(mine)}</span>` : e.my_share ? 'your share is exactly what you paid' : '<span class="muted">not in this split</span>'}</small></div></div>
        <details class="ex-split"><summary>Who owes what</summary><ul>${e.shares.map(s => `<li><span>${esc(s.id === g.me ? 'You' : s.name)}</span><b>${exMoney(s.amount)}</b></li>`).join('')}</ul></details>
        <div class="ex-rowact">${e.receipt ? `<button class="ex-link" data-rcv="${e.id}">📎 View receipt (${esc(e.receipt)})</button>` : ''}${canEdit ? `<button class="ex-link" data-rca="${e.id}">${e.receipt ? 'Replace receipt' : '📎 Attach receipt'}</button>${e.receipt ? `<button class="ex-link danger" data-rcd="${e.id}">Remove receipt</button>` : ''}<button class="ex-link" data-edit="${e.id}">Edit</button><button class="ex-link danger" data-del="${e.id}">Delete</button>` : ''}</div></div>`; }).join('')
      : empty('🧾', 'No expenses yet', 'Add what you spent together and choose how to split it.'));
    body.insertAdjacentHTML('beforeend', '<input type="file" id="ex-rfile" accept="image/png,image/jpeg,application/pdf" hidden />');
    body.querySelectorAll('[data-stop]').forEach(b => b.onclick = async () => { if (await uiConfirm('Stop adding this expense every month? Expenses already added stay.')) Api.del(`/api/expenses/groups/${g.id}/recurring/${b.dataset.stop}`).then(exReload).catch(exErr); });
    body.querySelectorAll('[data-rcv]').forEach(b => b.onclick = () => exOpenReceipt(g.id, b.dataset.rcv));
    body.querySelectorAll('[data-rcd]').forEach(b => b.onclick = async () => { if (await uiConfirm('Remove this receipt?')) Api.del(`/api/expenses/groups/${g.id}/expenses/${b.dataset.rcd}/receipt`).then(exReload).catch(exErr); });
    body.querySelectorAll('[data-rca]').forEach(b => b.onclick = () => {
      const inp = document.getElementById('ex-rfile'); inp.value = '';
      inp.onchange = () => { const f = inp.files[0]; if (!f) return; if (f.size > 5 * 1024 * 1024) return showToast('The receipt can be 5 MB at most.', 'error', 4000);
        const fd = new FormData(); fd.append('file', f); Api.post(`/api/expenses/groups/${g.id}/expenses/${b.dataset.rca}/receipt`, fd).then(() => { showToast('Receipt attached', 'success', 2000); exReload(); }).catch(exErr); };
      inp.click();
    });
    body.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => exExpenseModal(g, g.expenses.find(e => e.id === +b.dataset.edit)));
    body.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { if (await uiConfirm('Delete this expense? Everyone’s balance changes.')) Api.del(`/api/expenses/groups/${g.id}/expenses/${b.dataset.del}`).then(exReload).catch(exErr); });
  } else if (EX.gtab === 'balances') exBalances(body, g, mem);
  else if (EX.gtab === 'members') {
    body.innerHTML = `<div class="card ss-card">${g.members.map(m => `<div class="ex-row"><span class="ex-ci big">🎓</span><div class="ex-main"><b>${esc(m.name)}${m.id === g.me ? ' (you)' : ''}</b><small class="muted">${esc([m.department, m.year ? 'Year ' + m.year : '', m.roll_number ? 'Roll ' + m.roll_number : ''].filter(Boolean).join(' · '))}</small></div>
      <div class="ex-amt">${m.status === 'invited' ? '<span class="chip chip-warning">Invited</span>' : `${m.role === 'admin' ? '<span class="chip chip-info">Admin</span> ' : ''}${exBalText(m.balance)}${amAdmin ? `<button class="ex-link" data-role="${m.id}|${m.role === 'admin' ? 'member' : 'admin'}">${m.role === 'admin' ? (m.id === g.me ? 'Step down as admin' : 'Make regular member') : 'Make admin'}</button>` : ''}`}</div></div>`).join('')}
      </div>`;
    body.querySelectorAll('[data-role]').forEach(b => b.onclick = () => { const [id, role] = b.dataset.role.split('|'); Api.post(`/api/expenses/groups/${g.id}/members/${id}/role`, { role }).then(exReload).catch(exErr); });
  } else {
    body.innerHTML = `<div class="card ss-card">${g.activity.length ? g.activity.map(a => `<div class="ex-act"><span>${esc(a.text)}</span><small class="muted">${esc(new Date(a.at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }))}</small></div>`).join('') : '<p class="muted">Nothing yet.</p>'}</div>`;
  }
}

/** A receipt (photo or PDF) opens in the in-app viewer, with Download there. */
function exOpenReceipt(gid, eid) { return openFile(`/api/expenses/groups/${gid}/expenses/${eid}/receipt`, 'Receipt'); }
function exLeave(g) {
  const pending = g.settlements.some(s => s.status === 'pending' && [s.from.id, s.to.id].includes(g.me));
  const blocked = g.my_balance !== 0 ? `You cannot leave yet: ${g.my_balance > 0 ? 'you are owed' : 'you owe'} ${exMoney(g.my_balance)} in this group. Settle up first (Balances tab).` : pending ? 'You cannot leave yet: a payment involving you is waiting to be confirmed.' : '';
  openModal(`<h3>Leave “${esc(g.name)}”?</h3>${blocked ? `<p class="gp-note warn">${esc(blocked)}</p>` : '<p>You will no longer see this group or its expenses. The others keep their records.</p>'}
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">${blocked ? 'Close' : 'Cancel'}</button>${blocked ? '<button class="btn btn-primary" id="lv-bal">Go to balances</button>' : '<button class="btn btn-danger" id="lv-ok">Leave group</button>'}</div>`);
  document.getElementById('lv-bal')?.addEventListener('click', () => { closeModal(); EX.gtab = 'balances'; exReload(); });
  document.getElementById('lv-ok')?.addEventListener('click', ev => act(ev.target, async () => { await Api.post(`/api/expenses/groups/${g.id}/leave`); closeModal(); showToast('You left the group', 'info', 2500); EX.gid = null; exReload(); }));
}
function exDeleteGroup(g) {
  const owed = g.members.filter(m => m.balance !== 0).length;
  openModal(`<h3>Delete “${esc(g.name)}”?</h3><p>This removes the group, all ${g.expenses.length} expenses, the payments and the history <b>for every member</b>, and cannot be undone. Everyone is told.</p>
    ${owed ? `<p class="gp-note warn">⚠️ The group is not settled up: ${owed} ${owed === 1 ? 'person has' : 'people have'} money still owed. Deleting erases that record.</p>` : '<p class="ex-pos">Everyone is settled up.</p>'}
    <div class="portal-field"><label for="dg-n">Type the group name to confirm</label><input id="dg-n" autocomplete="off" /></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-danger" id="dg-ok" disabled>Delete group</button></div>`);
  const ok = document.getElementById('dg-ok');
  document.getElementById('dg-n').oninput = e => { ok.disabled = e.target.value.trim().toLowerCase() !== g.name.trim().toLowerCase(); };
  ok.onclick = ev => act(ev.target, async () => { await Api.del('/api/expenses/groups/' + g.id); closeModal(); showToast('Group deleted', 'info', 2500); EX.gid = null; exReload(); });
}

/** A UPI payment link: it opens the payment app on a phone with the payee, amount and note filled in. */
const exUpiLink = (upi, name, paise, group) => `upi://pay?pa=${encodeURIComponent(upi)}&pn=${encodeURIComponent(name)}&am=${(paise / 100).toFixed(2)}&cu=INR&tn=${encodeURIComponent('Campus: ' + group)}`;

function exBalances(body, g, mem) {
  const name = u => u.id === g.me ? 'You' : u.name;
  body.innerHTML = `<div class="ss-grid"><div><div class="card ss-card"><h3>Suggested payments</h3><p class="muted small">The fewest payments that clear everything.</p>
      ${g.suggestions.length ? g.suggestions.map(s => `<div class="ex-row"><span class="ex-ci big">➡️</span><div class="ex-main"><b>${esc(name(s.from))} → ${esc(name(s.to))}</b><small class="muted">${esc(name(s.from))} ${s.from.id === g.me ? 'pay' : 'pays'} ${esc(name(s.to))}</small></div>
        <div class="ex-amt"><b>${exMoney(s.amount)}</b>${s.from.id === g.me && s.to_upi ? `<a class="btn btn-primary btn-sm" href="${esc(exUpiLink(s.to_upi, s.to.name, s.amount, g.name))}">Pay with UPI</a> <button class="ex-link" data-copy="${esc(s.to_upi)}">Copy ${esc(s.to_upi)}</button>` : ''}${[s.from.id, s.to.id].includes(g.me) ? `<button class="ex-link" data-pay="${s.from.id}|${s.to.id}|${s.amount}">${s.from.id === g.me ? 'I paid' : 'They paid me'}</button>` : ''}</div></div>`).join('') : '<p class="ex-pos">🎉 Everyone is settled up.</p>'}</div>
      <div class="card ss-card"><h3>Payments</h3>${g.settlements.length ? g.settlements.map(s => { const waiting = s.status === 'pending' && s.recorded_by !== g.me && [s.from.id, s.to.id].includes(g.me);
        return `<div class="ex-row"><span class="ex-ci big">${s.method === 'upi' ? '📱' : s.method === 'cash' ? '💵' : '🔁'}</span><div class="ex-main"><b>${esc(name(s.from))} paid ${esc(name(s.to))} ${exMoney(s.amount)}</b><small class="muted">${esc(s.method.toUpperCase())}${s.note ? ' · ' + esc(s.note) : ''} · ${esc(new Date(s.created_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }))}</small></div>
          <div class="ex-amt">${s.status === 'confirmed' ? '<span class="chip chip-success">Confirmed</span>' : s.status === 'rejected' ? '<span class="chip chip-danger">Rejected</span>'
            : waiting ? `<button class="btn btn-primary btn-sm" data-sd="confirm|${s.id}">Confirm</button> <button class="btn btn-secondary btn-sm" data-sd="reject|${s.id}">Reject</button>`
            : s.recorded_by === g.me ? `<span class="chip chip-warning">Waiting for ${esc(name(s.from.id === g.me ? s.to : s.from))}</span> <button class="ex-link" data-sd="cancel|${s.id}">Cancel</button>` : ''}</div></div>`; }).join('') : '<p class="muted">No payments recorded yet.</p>'}</div></div>
    <div class="ss-side"><div class="card ss-card"><h3>Balances</h3>${g.members.filter(m => m.status === 'active').map(m => `<div class="ex-brow"><span>${esc(m.id === g.me ? 'You' : m.name)}</span>${exBalText(m.balance)}</div>`).join('')}</div></div></div>`;
  body.querySelectorAll('[data-copy]').forEach(b => b.onclick = () => { (navigator.clipboard ? navigator.clipboard.writeText(b.dataset.copy) : Promise.reject()).then(() => showToast('UPI ID copied', 'success', 1800)).catch(() => showToast(b.dataset.copy, 'info', 6000)); });
  body.querySelectorAll('[data-pay]').forEach(b => b.onclick = () => { const [f, t, a] = b.dataset.pay.split('|').map(Number); exPayModal(g, { from: f, to: t, amount: a }); });
  body.querySelectorAll('[data-sd]').forEach(b => b.onclick = () => { const [act_, id] = b.dataset.sd.split('|'); Api.post(`/api/expenses/settlements/${id}/${act_}`).then(exReload).catch(exErr); });
}

function exPayModal(g, pre) {
  const active = g.members.filter(m => m.status === 'active'), others = active.filter(m => m.id !== g.me);
  const suggestion = pre || (() => { const s = g.suggestions.find(x => [x.from.id, x.to.id].includes(g.me)); return s && { from: s.from.id, to: s.to.id, amount: s.amount }; })() || { from: g.me, to: others[0]?.id, amount: 0 };
  const dir = suggestion.from === g.me ? 'paid' : 'got', other = suggestion.from === g.me ? suggestion.to : suggestion.from;
  openModal(`<h3>Record a payment</h3><p class="muted small">Cash or UPI that was paid outside the app. The other person confirms it before the balances change.</p>
    <div class="portal-grid"><div class="portal-field"><label for="py-d">I…</label><select id="py-d"><option value="paid" ${dir === 'paid' ? 'selected' : ''}>paid</option><option value="got" ${dir === 'got' ? 'selected' : ''}>received money from</option></select></div>
      <div class="portal-field"><label for="py-o">Member</label><select id="py-o">${others.map(m => `<option value="${m.id}" ${m.id === other ? 'selected' : ''}>${esc(m.name)}</option>`).join('')}</select></div></div>
    <div class="portal-grid"><div class="portal-field"><label for="py-a">Amount (₹)</label><input id="py-a" type="number" min="0.01" step="0.01" value="${suggestion.amount ? suggestion.amount / 100 : ''}" /></div>
      <div class="portal-field"><label for="py-m">How</label><select id="py-m"><option value="upi">UPI</option><option value="cash">Cash</option><option value="other">Other</option></select></div></div>
    <div class="portal-field"><label for="py-n">Note (optional)</label><input id="py-n" maxlength="200" /></div><div class="portal-error" id="py-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="py-ok">Record</button></div>`);
  document.getElementById('py-ok').onclick = ev => act(ev.target, async () => {
    const o = +document.getElementById('py-o').value, mine = document.getElementById('py-d').value === 'paid', amount = exPaise(document.getElementById('py-a').value);
    if (!o) throw new Error('Pick the member.'); if (amount <= 0) throw new Error('Enter the amount.');
    await Api.post(`/api/expenses/groups/${g.id}/settlements`, { from_user: mine ? g.me : o, to_user: mine ? o : g.me, amount, method: document.getElementById('py-m').value, note: document.getElementById('py-n').value });
    closeModal(); showToast('Recorded. Waiting for the other person to confirm.', 'success', 3500); EX.gtab = 'balances'; exReload();
  }, document.getElementById('py-err'));
}

/* ---------------------------------------------------------------- invite people by name, department, year, roll no or CRN */
function exInviteModal(gid) {
  const picked = new Set();
  openModal(`<h3>Invite classmates</h3><p class="muted small">Search by name, roll number or CRN, and narrow by department, year or section. They get an invitation and join when they accept.</p>
    <div class="ex-find"><input id="iv-q" placeholder="Name, roll no or CRN" /><input id="iv-dep" placeholder="Dept (CSE)" size="6" /><select id="iv-yr"><option value="">Year</option>${[1, 2, 3, 4].map(y => `<option value="${y}">${y}</option>`).join('')}</select><input id="iv-sec" placeholder="Sec" size="3" /><button class="btn btn-secondary btn-sm" id="iv-go">Search</button></div>
    <div id="iv-res" class="ex-results"><p class="muted small">Results show here.</p></div><div class="portal-error" id="iv-err" role="alert"></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button><button class="btn btn-primary" id="iv-ok" disabled>Invite</button></div>`);
  const search = async () => {
    const q = new URLSearchParams({ group_id: gid, q: document.getElementById('iv-q').value, department: document.getElementById('iv-dep').value, section: document.getElementById('iv-sec').value });
    if (document.getElementById('iv-yr').value) q.set('year', document.getElementById('iv-yr').value);
    const r = await Api.get('/api/expenses/students?' + q), box = document.getElementById('iv-res');
    box.innerHTML = r.items.length ? r.items.map(s => `<label class="ex-person ${s.member ? 'in' : ''}"><input type="checkbox" value="${s.id}" ${s.member ? 'disabled' : ''} ${picked.has(s.id) ? 'checked' : ''} /><span><b>${esc(s.name)}${s.demo ? ' <span class="chip chip-warning">Demo</span>' : ''}</b><small class="muted">${esc(s.department)} · Year ${s.year} · Sec ${esc(s.section)} · Roll ${esc(s.roll_number)}${s.crn_tail ? ' · CRN …' + esc(s.crn_tail) : ''}</small></span>${s.member ? `<em>${s.member === 'active' ? 'In group' : 'Invited'}</em>` : ''}</label>`).join('')
      : `<p class="muted small">${esc(r.hint || 'Nobody matched.')}</p>`;
    box.querySelectorAll('input[type=checkbox]').forEach(c => c.onchange = () => { c.checked ? picked.add(+c.value) : picked.delete(+c.value); document.getElementById('iv-ok').disabled = !picked.size; document.getElementById('iv-ok').textContent = picked.size ? `Invite ${picked.size}` : 'Invite'; });
  };
  document.getElementById('iv-go').onclick = ev => act(ev.target, search, document.getElementById('iv-err'));
  document.getElementById('iv-q').onkeydown = e => e.key === 'Enter' && search().catch(err => { document.getElementById('iv-err').textContent = err.message; });
  document.getElementById('iv-ok').onclick = ev => act(ev.target, async () => { const r = await Api.post(`/api/expenses/groups/${gid}/invite`, { user_ids: [...picked] }); closeModal(); showToast(r.invited ? `Invited ${r.invited}` : 'They are already in the group.', 'success', 2500); exReload(); }, document.getElementById('iv-err'));
}

/* ---------------------------------------------------------------- add or change a shared expense */
/** Divide `total` paise by the typed values the way the server does (the leftover paise go to the largest fractions), for the live preview. */
function exPreview(total, type, entries) {
  const ids = Object.keys(entries); if (!ids.length || total <= 0) return {};
  const w = Object.fromEntries(ids.map(i => [i, type === 'equal' ? 1 : (+entries[i] || 0)])), sum = Object.values(w).reduce((a, b) => a + b, 0);
  if (type === 'exact') return Object.fromEntries(ids.map(i => [i, Math.round((+entries[i] || 0) * 100)]));
  if (sum <= 0) return {};
  const raw = Object.fromEntries(ids.map(i => [i, total * w[i] / sum])), out = Object.fromEntries(ids.map(i => [i, Math.floor(raw[i])]));
  let left = total - Object.values(out).reduce((a, b) => a + b, 0);
  ids.slice().sort((a, b) => (raw[b] - out[b]) - (raw[a] - out[a]) || a - b).slice(0, left).forEach(i => out[i]++);
  return out;
}
function exExpenseModal(g, edit) {
  const active = g.members.filter(m => m.status === 'active'), now = new Date();
  const st = { type: edit?.split_type || 'equal', multi: !!(edit && edit.payers.length > 1) };
  const sel = new Set(edit ? edit.shares.map(s => s.id) : active.map(m => m.id));
  const val = Object.fromEntries((edit ? edit.shares : []).map(s => [s.id, edit.split_type === 'exact' ? s.value / 100 : s.value]));
  const paid = Object.fromEntries((edit ? edit.payers : [{ id: g.me, amount: 0 }]).map(p => [p.id, p.amount / 100]));
  openModal(`<h3>${edit ? 'Edit expense' : '🧾 Add an expense'}</h3><div class="ex-modal">
    <div class="portal-field"><label for="ge-t">What was it for?</label><input id="ge-t" maxlength="120" placeholder="Dinner, groceries, cab…" value="${esc(edit?.title || '')}" /></div>
    <div class="portal-grid"><div class="portal-field"><label for="ge-a">Total (₹)</label><input id="ge-a" type="number" min="0.01" step="0.01" value="${edit ? edit.amount / 100 : ''}" /></div><div class="portal-field"><label for="ge-c">Category</label>${exCatSelect('ge-c', edit?.category || 'Food')}</div></div>
    <div class="portal-grid"><div class="portal-field"><label for="ge-d">Date</label><input id="ge-d" type="date" max="${exToday()}" value="${edit?.day || exToday()}" /></div><div class="portal-field"><label for="ge-tm">Time</label><input id="ge-tm" type="time" value="${edit ? edit.time : pad2(now.getHours()) + ':' + pad2(now.getMinutes())}" /></div></div>
    <div class="portal-field"><label for="ge-n">Note (optional)</label><input id="ge-n" maxlength="500" placeholder="Which shop, what was ordered…" value="${esc(edit?.note || '')}" /></div>
    ${edit ? '' : '<label class="check-row"><input type="checkbox" id="ge-rep" /> Repeat every month on this date (rent, Wi-Fi, subscriptions)</label>'}
    <div class="ex-sec"><b>Who paid?</b> <label class="check-row inline"><input type="checkbox" id="ge-multi" ${st.multi ? 'checked' : ''} /> More than one person paid</label><div id="ge-payers"></div></div>
    <div class="ex-sec"><b>How to split</b><div class="gp-chips" id="ge-types">${[['equal', 'Equally'], ['exact', 'Exact amounts'], ['percent', 'Percentages'], ['shares', 'Shares']].map(([k, l]) => `<button type="button" class="ss-daychip" data-st="${k}">${l}</button>`).join('')}</div>
      <div id="ge-people"></div><div id="ge-sum" class="ex-sum"></div></div>
    <div class="portal-error" id="ge-err" role="alert"></div></div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ge-ok">${edit ? 'Save' : 'Add expense'}</button></div>`);
  const total = () => exPaise(document.getElementById('ge-a').value);
  const drawPayers = () => {
    const box = document.getElementById('ge-payers');
    if (!st.multi) { const only = Object.keys(paid).find(k => paid[k] !== undefined) || g.me; box.innerHTML = `<select id="ge-p1">${active.map(m => `<option value="${m.id}" ${m.id == only ? 'selected' : ''}>${esc(m.id === g.me ? 'You' : m.name)}</option>`).join('')}</select>`; document.getElementById('ge-p1').onchange = e => { Object.keys(paid).forEach(k => delete paid[k]); paid[e.target.value] = 0; }; Object.keys(paid).length || (paid[g.me] = 0); return; }
    box.innerHTML = active.map(m => `<div class="ex-prow"><span>${esc(m.id === g.me ? 'You' : m.name)}</span><input type="number" min="0" step="0.01" data-paid="${m.id}" value="${paid[m.id] || ''}" placeholder="0" /></div>`).join('');
    box.querySelectorAll('[data-paid]').forEach(i => i.oninput = () => { paid[i.dataset.paid] = +i.value || 0; drawSum(); });
  };
  const drawPeople = () => {
    document.querySelectorAll('#ge-types [data-st]').forEach(b => b.classList.toggle('on', b.dataset.st === st.type));
    const unit = { equal: '', exact: '₹', percent: '%', shares: 'shares' }[st.type];
    document.getElementById('ge-people').innerHTML = active.map(m => `<div class="ex-prow"><label class="check-row"><input type="checkbox" data-sel="${m.id}" ${sel.has(m.id) ? 'checked' : ''} /> ${esc(m.id === g.me ? 'You' : m.name)}</label>
      ${st.type === 'equal' ? '<span class="muted" data-calc="' + m.id + '"></span>' : `<span class="ex-valwrap"><input type="number" min="0" step="${st.type === 'shares' ? 1 : 0.01}" data-val="${m.id}" value="${val[m.id] ?? (st.type === 'shares' ? 1 : '')}" ${sel.has(m.id) ? '' : 'disabled'} /> ${unit}</span><span class="muted" data-calc="${m.id}"></span>`}</div>`).join('');
    document.querySelectorAll('[data-sel]').forEach(c => c.onchange = () => { c.checked ? sel.add(+c.dataset.sel) : sel.delete(+c.dataset.sel); drawPeople(); });
    document.querySelectorAll('[data-val]').forEach(i => i.oninput = () => { val[i.dataset.val] = i.value; drawSum(); });
    drawSum();
  };
  const entries = () => Object.fromEntries([...sel].map(id => [id, st.type === 'equal' ? 0 : (val[id] ?? (st.type === 'shares' ? 1 : 0))]));
  const drawSum = () => {
    const t = total(), e = entries(), pv = exPreview(t, st.type, e);
    document.querySelectorAll('[data-calc]').forEach(s => s.textContent = sel.has(+s.dataset.calc) && pv[s.dataset.calc] != null ? exMoney(pv[s.dataset.calc]) : '');
    const sumV = Object.values(e).reduce((a, b) => a + (+b || 0), 0);
    const msg = st.type === 'exact' ? (Math.round(sumV * 100) === t ? '✔ Adds up to the total' : `${exMoney(t - Math.round(sumV * 100))} ${t - Math.round(sumV * 100) > 0 ? 'left to assign' : 'too much'}`)
      : st.type === 'percent' ? (Math.abs(sumV - 100) < 0.01 ? '✔ 100%' : `${(100 - sumV).toFixed(2).replace(/\.00$/, '')}% ${100 - sumV > 0 ? 'left' : 'too much'}`) : sel.size ? `${sel.size} people` : 'Choose who shared it';
    const paidSum = Object.values(paid).reduce((a, b) => a + (+b || 0), 0), pm = st.multi ? (Math.round(paidSum * 100) === t ? '' : ` · payments: ${exMoney(t - Math.round(paidSum * 100))} ${t - Math.round(paidSum * 100) > 0 ? 'missing' : 'too much'}`) : '';
    document.getElementById('ge-sum').textContent = msg + pm;
  };
  document.getElementById('ge-a').oninput = drawSum;
  document.getElementById('ge-multi').onchange = e => { st.multi = e.target.checked; if (st.multi) { const only = Object.keys(paid)[0] || g.me; Object.keys(paid).forEach(k => delete paid[k]); paid[only] = total() / 100 || 0; } else { const first = Object.keys(paid).find(k => paid[k]) || g.me; Object.keys(paid).forEach(k => delete paid[k]); paid[first] = 0; } drawPayers(); drawSum(); };
  document.querySelectorAll('#ge-types [data-st]').forEach(b => b.onclick = () => { st.type = b.dataset.st; drawPeople(); });
  drawPayers(); drawPeople();
  document.getElementById('ge-ok').onclick = ev => act(ev.target, async () => {
    const t = total(), title = document.getElementById('ge-t').value.trim();
    if (!title) throw new Error('Write what the expense was for.'); if (t <= 0) throw new Error('Enter the total amount.'); if (!sel.size) throw new Error('Choose at least one person to share it with.');
    const e = entries();
    const participants = [...sel].map(id => ({ user_id: id, value: st.type === 'exact' ? Math.round((+e[id] || 0) * 100) : st.type === 'equal' ? 0 : +e[id] || 0 }));
    const payers = st.multi ? Object.entries(paid).filter(([, v]) => +v > 0).map(([id, v]) => ({ user_id: +id, amount: Math.round(v * 100) })) : [{ user_id: +document.getElementById('ge-p1').value, amount: t }];
    const body = { title, amount: t, category: document.getElementById('ge-c').value, day: document.getElementById('ge-d').value, time: document.getElementById('ge-tm').value, note: document.getElementById('ge-n').value, split_type: st.type, participants, payers, repeat_monthly: !edit && !!document.getElementById('ge-rep')?.checked };
    if (edit) await Api.put(`/api/expenses/groups/${g.id}/expenses/${edit.id}`, body); else await Api.post(`/api/expenses/groups/${g.id}/expenses`, body);
    closeModal(); showToast(edit ? 'Expense updated' : 'Expense added', 'success', 2000); exReload();
  }, document.getElementById('ge-err'));
}
