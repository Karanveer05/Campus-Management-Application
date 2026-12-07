/* ====== EXPENSE TRACKER JS ====== */

function renderExpense() {
  const data = DB.get('expense', getDefaultExpense());
  const now = new Date();
  const month = now.toLocaleString('default', { month: 'long', year: 'numeric' });
  const totalSpent = data.transactions.reduce((s, t) => s + t.amount, 0);
  const remaining = data.budget - totalSpent;
  const pct = Math.min(100, Math.round((totalSpent / data.budget) * 100));

  const categories = {};
  data.transactions.forEach(t => {
    categories[t.category] = (categories[t.category] || 0) + t.amount;
  });

  document.getElementById('page-expense').innerHTML = `
    <div class="page-hero">
      <h1>💸 Expense Tracker</h1>
      <p>Manage your monthly budget and spending</p>
    </div>
    <div style="padding:0 24px 24px;">

      <!-- Budget Overview -->
      <div class="card" style="margin-bottom:20px;background:linear-gradient(135deg,var(--primary),var(--accent));">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:16px;">
          <div>
            <div style="color:rgba(255,255,255,0.75);font-size:0.8rem;">${month} Budget</div>
            <div style="color:#fff;font-size:2rem;font-weight:800;">₹${data.budget.toLocaleString()}</div>
          </div>
          <button onclick="editBudget()" style="background:rgba(255,255,255,0.2);border:none;color:#fff;padding:8px 14px;border-radius:8px;cursor:pointer;font-size:0.85rem;">Edit Budget</button>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px;">
          <div style="background:rgba(255,255,255,0.15);padding:12px;border-radius:10px;">
            <div style="color:rgba(255,255,255,0.75);font-size:0.75rem;">Spent</div>
            <div style="color:#fff;font-size:1.3rem;font-weight:700;">₹${totalSpent.toLocaleString()}</div>
          </div>
          <div style="background:rgba(255,255,255,0.15);padding:12px;border-radius:10px;">
            <div style="color:rgba(255,255,255,0.75);font-size:0.75rem;">Remaining</div>
            <div style="color:${remaining<0?'#ff8080':'#fff'};font-size:1.3rem;font-weight:700;">₹${remaining.toLocaleString()}</div>
          </div>
        </div>
        <div style="background:rgba(255,255,255,0.2);border-radius:10px;height:8px;overflow:hidden;">
          <div style="height:100%;width:${pct}%;background:${pct>90?'#ff6b6b':'#fff'};border-radius:10px;transition:width 0.5s;"></div>
        </div>
        <div style="color:rgba(255,255,255,0.75);font-size:0.75rem;margin-top:6px;">${pct}% of budget used</div>
      </div>

      <!-- Add Transaction -->
      <div style="display:flex;gap:12px;margin-bottom:20px;">
        <button class="btn btn-primary" style="flex:1;" onclick="openAddExpense()">+ Add Expense</button>
        <button class="btn" style="flex:1;" onclick="exportExpenses()">📊 Summary</button>
      </div>

      <!-- Category Breakdown -->
      ${Object.keys(categories).length ? `
      <div class="card" style="margin-bottom:20px;">
        <h3 style="font-size:1rem;font-weight:700;margin-bottom:14px;">📂 By Category</h3>
        ${Object.entries(categories).sort((a,b)=>b[1]-a[1]).map(([cat, amt]) => {
          const catPct = Math.round((amt/totalSpent)*100);
          const catData = EXPENSE_CATEGORIES.find(c=>c.name===cat) || { icon:'💰', color:'#6C63FF' };
          return `
            <div style="display:flex;align-items:center;gap:12px;margin-bottom:12px;">
              <div style="font-size:1.3rem;">${catData.icon}</div>
              <div style="flex:1;">
                <div style="display:flex;justify-content:space-between;font-size:0.875rem;margin-bottom:5px;">
                  <span style="font-weight:600;">${cat}</span>
                  <span style="color:var(--text-muted);">₹${amt.toLocaleString()} (${catPct}%)</span>
                </div>
                <div style="background:var(--border-light);border-radius:10px;height:5px;overflow:hidden;">
                  <div style="height:100%;width:${catPct}%;background:${catData.color};border-radius:10px;"></div>
                </div>
              </div>
            </div>`;
        }).join('')}
      </div>` : ''}

      <!-- Transaction History -->
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
          <h3 style="font-size:1rem;font-weight:700;">🧾 Transactions</h3>
          ${data.transactions.length ? `<button onclick="clearExpenses()" style="background:none;border:none;color:var(--danger);cursor:pointer;font-size:0.8rem;">Clear All</button>` : ''}
        </div>
        ${data.transactions.length === 0 ? `
          <div style="text-align:center;padding:40px 20px;color:var(--text-muted);">
            <div style="font-size:3rem;margin-bottom:12px;">💸</div>
            <p>No transactions yet. Add your first expense!</p>
          </div>` :
          [...data.transactions].reverse().map((t, ri) => {
            const i = data.transactions.length - 1 - ri;
            const catData = EXPENSE_CATEGORIES.find(c=>c.name===t.category) || { icon:'💰' };
            return `
              <div style="display:flex;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--border-light);">
                <div style="width:40px;height:40px;border-radius:50%;background:var(--bg-card2);display:flex;align-items:center;justify-content:center;font-size:1.2rem;">${catData.icon}</div>
                <div style="flex:1;">
                  <div style="font-weight:600;font-size:0.9rem;">${t.note || t.category}</div>
                  <div style="font-size:0.75rem;color:var(--text-muted);">${t.category} • ${t.date}</div>
                </div>
                <div style="text-align:right;">
                  <div style="font-weight:700;color:var(--danger);">-₹${t.amount.toLocaleString()}</div>
                  <button onclick="deleteExpense(${i})" style="background:none;border:none;cursor:pointer;color:var(--text-muted);font-size:0.75rem;">Delete</button>
                </div>
              </div>`;
          }).join('')
        }
      </div>
    </div>
  `;
}

const EXPENSE_CATEGORIES = [
  { name: 'Food', icon: '🍕', color: '#f59e0b' },
  { name: 'Transport', icon: '🚌', color: '#3b82f6' },
  { name: 'Stationery', icon: '✏️', color: '#8b5cf6' },
  { name: 'Books', icon: '📚', color: '#10b981' },
  { name: 'Entertainment', icon: '🎬', color: '#ef4444' },
  { name: 'Health', icon: '💊', color: '#06b6d4' },
  { name: 'Clothing', icon: '👕', color: '#f97316' },
  { name: 'Miscellaneous', icon: '💰', color: '#6b7280' },
];

function openAddExpense() {
  openModal(`
    <h3 style="margin-bottom:16px;">💸 Add Expense</h3>
    <div class="input-group">
      <label>Amount (₹)</label>
      <input type="number" id="exp-amount" placeholder="e.g. 250" min="1"/>
    </div>
    <div class="input-group">
      <label>Category</label>
      <select id="exp-category">
        ${EXPENSE_CATEGORIES.map(c=>`<option value="${c.name}">${c.icon} ${c.name}</option>`).join('')}
      </select>
    </div>
    <div class="input-group">
      <label>Note (optional)</label>
      <input type="text" id="exp-note" placeholder="e.g. Lunch at canteen"/>
    </div>
    <div class="input-group">
      <label>Date</label>
      <input type="date" id="exp-date" value="${new Date().toISOString().split('T')[0]}"/>
    </div>
    <div style="display:flex;gap:12px;margin-top:16px;">
      <button class="btn btn-primary" style="flex:1;" onclick="saveExpense()">Add</button>
      <button class="btn" style="flex:1;" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

function saveExpense() {
  const amount = parseInt(document.getElementById('exp-amount').value);
  if (!amount || amount <= 0) { showToast('Enter valid amount', 'error'); return; }
  const data = DB.get('expense', getDefaultExpense());
  data.transactions.push({
    amount,
    category: document.getElementById('exp-category').value,
    note: document.getElementById('exp-note').value,
    date: document.getElementById('exp-date').value,
  });
  DB.set('expense', data);
  closeModal();
  renderExpense();
  showToast('Expense added!', 'success');
}

function deleteExpense(i) {
  const data = DB.get('expense', getDefaultExpense());
  data.transactions.splice(i, 1);
  DB.set('expense', data);
  renderExpense();
  showToast('Deleted', 'info');
}

async function clearExpenses() {
  if (!(await uiConfirm('Clear all transactions?'))) return;
  const data = DB.get('expense', getDefaultExpense());
  data.transactions = [];
  DB.set('expense', data);
  renderExpense();
  showToast('Cleared', 'info');
}

function editBudget() {
  const data = DB.get('expense', getDefaultExpense());
  openModal(`
    <h3 style="margin-bottom:16px;">💰 Set Monthly Budget</h3>
    <div class="input-group">
      <label>Budget Amount (₹)</label>
      <input type="number" id="exp-budget" value="${data.budget}" min="1"/>
    </div>
    <div style="display:flex;gap:12px;margin-top:16px;">
      <button class="btn btn-primary" style="flex:1;" onclick="saveBudget()">Save</button>
      <button class="btn" style="flex:1;" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

function saveBudget() {
  const b = parseInt(document.getElementById('exp-budget').value);
  if (!b || b <= 0) { showToast('Enter valid budget', 'error'); return; }
  const data = DB.get('expense', getDefaultExpense());
  data.budget = b;
  DB.set('expense', data);
  closeModal();
  renderExpense();
  showToast('Budget updated!', 'success');
}

function exportExpenses() {
  const data = DB.get('expense', getDefaultExpense());
  const total = data.transactions.reduce((s,t)=>s+t.amount, 0);
  const cats = {};
  data.transactions.forEach(t => { cats[t.category] = (cats[t.category]||0)+t.amount; });
  openModal(`
    <h3 style="margin-bottom:16px;">📊 Monthly Summary</h3>
    <div style="background:var(--bg-card2);padding:16px;border-radius:10px;margin-bottom:16px;">
      <div style="display:flex;justify-content:space-between;margin-bottom:8px;">
        <span>Budget:</span><strong>₹${data.budget.toLocaleString()}</strong>
      </div>
      <div style="display:flex;justify-content:space-between;margin-bottom:8px;">
        <span>Spent:</span><strong style="color:var(--danger);">₹${total.toLocaleString()}</strong>
      </div>
      <div style="display:flex;justify-content:space-between;">
        <span>Remaining:</span><strong style="color:${data.budget-total<0?'var(--danger)':'var(--success)'};">₹${(data.budget-total).toLocaleString()}</strong>
      </div>
    </div>
    <h4 style="margin-bottom:10px;">By Category:</h4>
    ${Object.entries(cats).map(([c,a])=>`<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--border-light);"><span>${c}</span><strong>₹${a.toLocaleString()}</strong></div>`).join('')}
    <button class="btn btn-primary" style="width:100%;margin-top:16px;" onclick="closeModal()">Close</button>
  `);
}

function getDefaultExpense() {
  return {
    budget: 5000,
    transactions: [
      { amount: 120, category: 'Food', note: 'Canteen lunch', date: new Date().toISOString().split('T')[0] },
      { amount: 250, category: 'Books', note: 'Reference book', date: new Date().toISOString().split('T')[0] },
      { amount: 80, category: 'Transport', note: 'Bus pass', date: new Date().toISOString().split('T')[0] },
    ]
  };
}
