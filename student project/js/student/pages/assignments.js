/* ====== ASSIGNMENTS JS ====== */

function renderAssignments() {
  const assignments = DB.get('assignments', getDefaultAssignments());
  const pending = assignments.filter(a => !a.submitted);
  const submitted = assignments.filter(a => a.submitted);

  document.getElementById('page-assignments').innerHTML = `
    <div class="page-hero">
      <h1>📄 Assignment Manager</h1>
      <p>Track all your assignments, deadlines and submission status</p>
    </div>
    <div class="page-body">
      <div style="display:flex;gap:10px;margin-bottom:20px">
        <button class="btn btn-primary btn-sm" onclick="openAddAssignmentModal()">+ New Assignment</button>
      </div>

      <div class="tabs" id="asgn-tabs">
        <button class="tab-btn active" onclick="switchTab('asgn','pending',this)">⏳ Pending (${pending.length})</button>
        <button class="tab-btn" onclick="switchTab('asgn','submitted',this)">✅ Submitted (${submitted.length})</button>
      </div>

      <div class="tab-content active" id="asgn-tab-pending">
        ${pending.length ? `<div style="display:flex;flex-direction:column;gap:12px">${pending.map((a,i) => renderAssignmentCard(a, assignments.indexOf(a))).join('')}</div>`
          : `<div class="empty-state"><div class="empty-icon">🎉</div><h3>No pending assignments!</h3></div>`}
      </div>
      <div class="tab-content" id="asgn-tab-submitted">
        ${submitted.length ? `<div style="display:flex;flex-direction:column;gap:12px">${submitted.map((a) => renderAssignmentCard(a, assignments.indexOf(a))).join('')}</div>`
          : `<div class="empty-state"><div class="empty-icon">📭</div><h3>No submitted assignments</h3></div>`}
      </div>
    </div>`;
}

function renderAssignmentCard(a, i) {
  const days = daysLeft(a.dueDate);
  const urgency = days !== null && days <= 0 ? 'overdue' : days <= 1 ? 'soon' : '';
  return `
    <div class="assignment-card ${a.priority}">
      <div class="asgn-header">
        <div>
          <div class="asgn-title">${a.title}</div>
          <div class="asgn-subject">${a.subject}</div>
        </div>
        <span class="badge badge-${a.priority === 'high' ? 'danger' : a.priority === 'medium' ? 'warning' : 'success'}">${a.priority}</span>
      </div>
      <div class="asgn-meta">
        <span class="asgn-due ${urgency}">
          📅 ${days !== null && days <= 0 ? 'Overdue!' : days === 0 ? 'Due Today!' : `Due in ${days} day${days !== 1 ? 's' : ''}`} · ${formatDate(a.dueDate)}
        </span>
      </div>
      ${a.notes ? `<p style="font-size:0.8rem;color:var(--text-muted);margin-top:8px">${a.notes}</p>` : ''}
      <div class="asgn-actions">
        ${!a.submitted
          ? `<button class="btn btn-success btn-sm" onclick="submitAssignment(${i})">✅ Mark Submitted</button>`
          : `<span class="badge badge-success">✅ Submitted</span>`}
        <button class="btn btn-secondary btn-sm" onclick="editAssignment(${i})">✏️ Edit</button>
        <button class="btn btn-danger btn-sm" onclick="deleteAssignment(${i})">🗑</button>
      </div>
    </div>`;
}

function switchTab(prefix, tab, btn) {
  document.querySelectorAll(`#${prefix}-tabs .tab-btn`).forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll(`[id^="${prefix}-tab-"]`).forEach(el => { el.classList.remove('active'); el.style.display = 'none'; });
  const el = document.getElementById(`${prefix}-tab-${tab}`);
  el.classList.add('active'); el.style.display = 'block';
}

function openAddAssignmentModal() {
  openModal(`
    <div class="modal-title">➕ Add Assignment</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="input-group"><label>Assignment Title *</label>
        <input type="text" id="asgn-title" placeholder="e.g. DBMS Lab Report"/>
      </div>
      <div class="form-row">
        <div class="input-group"><label>Subject</label>
          <input type="text" id="asgn-subject" placeholder="e.g. DBMS"/>
        </div>
        <div class="input-group"><label>Due Date *</label>
          <input type="date" id="asgn-due"/>
        </div>
      </div>
      <div class="input-group"><label>Priority</label>
        <select id="asgn-priority">
          <option value="high">🔴 High</option>
          <option value="medium" selected>🟡 Medium</option>
          <option value="low">🟢 Low</option>
        </select>
      </div>
      <div class="input-group"><label>Notes</label>
        <textarea id="asgn-notes" placeholder="Additional details..."></textarea>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveAssignment()">Save</button>
    </div>`);
}

function saveAssignment() {
  const title = document.getElementById('asgn-title').value.trim();
  const due = document.getElementById('asgn-due').value;
  if (!title || !due) { showToast('Please fill required fields', 'error'); return; }
  const assignments = DB.get('assignments', getDefaultAssignments());
  assignments.push({
    id: genId(), title, subject: document.getElementById('asgn-subject').value,
    dueDate: due, priority: document.getElementById('asgn-priority').value,
    notes: document.getElementById('asgn-notes').value, submitted: false
  });
  assignments.sort((a,b) => new Date(a.dueDate) - new Date(b.dueDate));
  DB.set('assignments', assignments);
  closeModal(); showToast('Assignment added!', 'success');
  addNotification('📄', `New assignment: ${title} due in ${daysLeft(due)} days`);
  renderAssignments();
}

function submitAssignment(i) {
  const assignments = DB.get('assignments', getDefaultAssignments());
  assignments[i].submitted = true;
  DB.set('assignments', assignments); showToast('Assignment marked as submitted! ✅', 'success'); renderAssignments();
}

function deleteAssignment(i) {
  const assignments = DB.get('assignments', getDefaultAssignments());
  assignments.splice(i, 1);
  DB.set('assignments', assignments); showToast('Assignment removed', 'info'); renderAssignments();
}

function editAssignment(i) {
  const assignments = DB.get('assignments', getDefaultAssignments());
  const a = assignments[i];
  openModal(`
    <div class="modal-title">✏️ Edit Assignment</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="input-group"><label>Title</label><input type="text" id="ea-title" value="${a.title}"/></div>
      <div class="form-row">
        <div class="input-group"><label>Subject</label><input type="text" id="ea-subject" value="${a.subject}"/></div>
        <div class="input-group"><label>Due Date</label><input type="date" id="ea-due" value="${a.dueDate}"/></div>
      </div>
      <div class="input-group"><label>Priority</label>
        <select id="ea-priority">
          <option value="high" ${a.priority==='high'?'selected':''}>🔴 High</option>
          <option value="medium" ${a.priority==='medium'?'selected':''}>🟡 Medium</option>
          <option value="low" ${a.priority==='low'?'selected':''}>🟢 Low</option>
        </select>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="updateAssignment(${i})">Update</button>
    </div>`);
}

function updateAssignment(i) {
  const assignments = DB.get('assignments', getDefaultAssignments());
  assignments[i].title = document.getElementById('ea-title').value;
  assignments[i].subject = document.getElementById('ea-subject').value;
  assignments[i].dueDate = document.getElementById('ea-due').value;
  assignments[i].priority = document.getElementById('ea-priority').value;
  DB.set('assignments', assignments);
  closeModal(); showToast('Assignment updated!', 'success'); renderAssignments();
}

function getDefaultAssignments() {
  const d1 = new Date(); d1.setDate(d1.getDate() + 1);
  const d2 = new Date(); d2.setDate(d2.getDate() + 5);
  const d3 = new Date(); d3.setDate(d3.getDate() - 1);
  return [
    { id: genId(), title: 'DBMS Lab Report — Unit 2', subject: 'DBMS', dueDate: d1.toISOString().split('T')[0], priority: 'high', notes: 'Include ER diagrams and SQL queries', submitted: false },
    { id: genId(), title: 'OS Assignment — CPU Scheduling', subject: 'Operating System', dueDate: d2.toISOString().split('T')[0], priority: 'medium', notes: 'Solve FCFS, SJF, RR examples', submitted: false },
    { id: genId(), title: 'CN Lab File', subject: 'Computer Networks', dueDate: d3.toISOString().split('T')[0], priority: 'high', notes: '', submitted: true },
  ];
}
