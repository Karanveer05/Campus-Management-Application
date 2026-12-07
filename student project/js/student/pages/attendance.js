/* ====== ATTENDANCE JS ====== */

function renderAttendance() {
  const attendance = DB.get('attendance', getDefaultAttendance());
  document.getElementById('page-attendance').innerHTML = `
    <div class="page-hero">
      <h1>✅ Attendance Tracker</h1>
      <p>Track your subject-wise attendance and bunk safely</p>
    </div>
    <div class="page-body">
      <div style="display:flex;gap:10px;margin-bottom:20px;flex-wrap:wrap">
        <button class="btn btn-primary btn-sm" onclick="openAddAttendanceModal()">+ Add Subject</button>
        <button class="btn btn-secondary btn-sm" onclick="markTodayAttendance()">📋 Mark Today's Attendance</button>
      </div>

      <!-- Summary -->
      <div class="grid-3" style="margin-bottom:20px">
        <div class="card" style="text-align:center;padding:16px">
          <div style="font-family:Outfit;font-size:2rem;font-weight:800;color:var(--success)">${getAvgAttendance(attendance)}%</div>
          <div style="font-size:0.78rem;color:var(--text-muted)">Overall Attendance</div>
        </div>
        <div class="card" style="text-align:center;padding:16px">
          <div style="font-family:Outfit;font-size:2rem;font-weight:800;color:var(--danger)">${attendance.filter(a => a.attended/a.total*100 < 75).length}</div>
          <div style="font-size:0.78rem;color:var(--text-muted)">Below 75%</div>
        </div>
        <div class="card" style="text-align:center;padding:16px">
          <div style="font-family:Outfit;font-size:2rem;font-weight:800;color:var(--primary-light)">${attendance.reduce((s,a)=>s+a.total,0)}</div>
          <div style="font-size:0.78rem;color:var(--text-muted)">Total Classes Held</div>
        </div>
      </div>

      <div class="grid-2">
        ${attendance.map((a, idx) => {
          const pct = Math.round(a.attended / a.total * 100);
          const safe = Math.floor(a.attended / 0.75 - a.total);
          const needed = Math.ceil((0.75 * a.total - a.attended) / 0.25);
          return `
          <div class="attendance-subject-card">
            <div class="att-card-header">
              <div class="att-subject-icon">${['📚','💻','🌐','⚙️','🧮'][idx % 5]}</div>
              <div style="flex:1">
                <div class="att-subject-name">${a.subject}</div>
                <div class="att-bunk-info ${pct >= 75 ? 'safe' : 'danger'}">
                  ${pct >= 75 ? `✓ Can bunk ${Math.max(0, safe)} more class${safe !== 1 ? 'es' : ''}` : `⚠ Attend ${needed} more to reach 75%`}
                </div>
              </div>
              <span class="att-pct ${pct < 65 ? 'danger' : pct < 75 ? 'warning' : 'good'}">${pct}%</span>
            </div>
            <div class="progress-bar" style="height:10px">
              <div class="progress-fill ${pct < 65 ? 'danger' : pct < 75 ? 'warning' : 'success'}" style="width:${pct}%"></div>
            </div>
            <div class="att-stats">
              <div>
                <div class="att-stat-num" style="color:var(--success)">${a.attended}</div>
                <div class="att-stat-label">Attended</div>
              </div>
              <div>
                <div class="att-stat-num" style="color:var(--danger)">${a.total - a.attended}</div>
                <div class="att-stat-label">Missed</div>
              </div>
              <div>
                <div class="att-stat-num">${a.total}</div>
                <div class="att-stat-label">Total</div>
              </div>
            </div>
            <div class="att-actions">
              <button class="btn btn-success btn-sm" onclick="markAttendance(${idx}, true)" style="flex:1">✅ Present</button>
              <button class="btn btn-danger btn-sm" onclick="markAttendance(${idx}, false)" style="flex:1">❌ Absent</button>
              <button class="btn btn-secondary btn-sm" onclick="deleteSubject(${idx})">🗑</button>
            </div>
          </div>
        `}).join('')}
      </div>

      <!-- Bunk Planner section -->
      <div style="margin-top:24px">
        <div class="section-title">🎓 Bunk Planner</div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${attendance.map(a => {
            const pct = Math.round(a.attended / a.total * 100);
            const safe = Math.max(0, Math.floor(a.attended / 0.75 - a.total));
            return `
            <div class="card" style="padding:14px;display:flex;align-items:center;gap:14px">
              <div style="flex:1">
                <div style="font-weight:600;font-size:0.9rem">${a.subject}</div>
                <div style="font-size:0.78rem;color:var(--text-muted)">Current: ${pct}%</div>
              </div>
              <div style="text-align:right">
                ${safe > 0
                  ? `<div style="color:var(--success);font-weight:700">Can safely bunk ${safe} class${safe!==1?'es':''}</div>`
                  : `<div style="color:var(--danger);font-weight:700">⚠️ Do NOT bunk ${a.subject}!</div>`}
              </div>
            </div>`;
          }).join('')}
        </div>
      </div>
    </div>
  `;
}

function markAttendance(idx, present) {
  const attendance = DB.get('attendance', getDefaultAttendance());
  attendance[idx].total++;
  if (present) attendance[idx].attended++;
  DB.set('attendance', attendance);
  showToast(present ? '✅ Marked Present' : '❌ Marked Absent', present ? 'success' : 'warning');
  renderAttendance();
  const pct = Math.round(attendance[idx].attended / attendance[idx].total * 100);
  if (pct < 75) addNotification('📊', `${attendance[idx].subject} attendance dropped to ${pct}%`);
}

function openAddAttendanceModal() {
  openModal(`
    <div class="modal-title">➕ Add Subject</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="input-group">
        <label>Subject Name *</label>
        <input type="text" id="new-att-subject" placeholder="e.g. DBMS" />
      </div>
      <div class="form-row">
        <div class="input-group">
          <label>Total Classes Held</label>
          <input type="number" id="new-att-total" value="0" min="0" />
        </div>
        <div class="input-group">
          <label>Classes Attended</label>
          <input type="number" id="new-att-attended" value="0" min="0" />
        </div>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveAttendanceSubject()">Add Subject</button>
    </div>
  `);
}

function saveAttendanceSubject() {
  const subject = document.getElementById('new-att-subject').value.trim();
  if (!subject) { showToast('Enter subject name', 'error'); return; }
  const total = parseInt(document.getElementById('new-att-total').value) || 0;
  const attended = Math.min(parseInt(document.getElementById('new-att-attended').value) || 0, total);
  const attendance = DB.get('attendance', getDefaultAttendance());
  attendance.push({ subject, total, attended });
  DB.set('attendance', attendance);
  closeModal(); showToast('Subject added!', 'success'); renderAttendance();
}

function deleteSubject(idx) {
  const attendance = DB.get('attendance', getDefaultAttendance());
  attendance.splice(idx, 1);
  DB.set('attendance', attendance);
  showToast('Subject removed', 'info'); renderAttendance();
}

function markTodayAttendance() {
  const attendance = DB.get('attendance', getDefaultAttendance());
  openModal(`
    <div class="modal-title">📋 Mark Today's Attendance</div>
    <div style="display:flex;flex-direction:column;gap:10px">
      ${attendance.map((a, i) => `
        <div style="display:flex;align-items:center;justify-content:space-between;padding:12px;background:var(--bg-card2);border-radius:8px">
          <span style="font-weight:600">${a.subject}</span>
          <div style="display:flex;gap:8px">
            <button id="att-p-${i}" class="btn btn-success btn-sm" onclick="quickMark(${i},true)">Present</button>
            <button id="att-a-${i}" class="btn btn-danger btn-sm" onclick="quickMark(${i},false)">Absent</button>
          </div>
        </div>
      `).join('')}
    </div>
    <div class="modal-actions">
      <button class="btn btn-primary" onclick="closeModal();renderAttendance()">Done</button>
    </div>
  `);
}

function quickMark(idx, present) {
  markAttendance(idx, present);
  document.getElementById(`att-p-${idx}`).style.opacity = present ? '1' : '0.4';
  document.getElementById(`att-a-${idx}`).style.opacity = !present ? '1' : '0.4';
}
