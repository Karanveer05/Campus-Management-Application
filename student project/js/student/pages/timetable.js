/* ====== TIMETABLE JS ====== */

function renderTimetable() {
  const timetable = DB.get('timetable', getDefaultTimetable());
  const days = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
  const today = getTodayName();

  document.getElementById('page-timetable').innerHTML = `
    <div class="page-hero">
      <h1>📅 Class Timetable</h1>
      <p>View and manage your weekly class schedule</p>
    </div>
    <div class="page-body">
      <div style="display:flex;gap:10px;margin-bottom:20px;flex-wrap:wrap">
        <button class="btn btn-primary btn-sm" onclick="openAddClassModal()">+ Add Class</button>
        <button class="btn btn-secondary btn-sm" onclick="openUploadModal()">📤 Upload Timetable</button>
        <button class="btn btn-secondary btn-sm" onclick="clearTimetable()">🗑 Clear All</button>
      </div>

      <div class="tabs" id="tt-tabs">
        ${days.map(d => `<button class="tab-btn ${d === today ? 'active' : ''}" onclick="switchTTTab('${d}',this)">${d.slice(0,3)}</button>`).join('')}
      </div>

      ${days.map(d => `
        <div class="tab-content ${d === today ? 'active' : ''}" id="tt-${d}">
          <div class="section-title">${d} Classes</div>
          ${renderDaySchedule(timetable[d] || [], d)}
        </div>
      `).join('')}
    </div>
  `;
}

function switchTTTab(day, btn) {
  document.querySelectorAll('#tt-tabs .tab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('[id^="tt-"]').forEach(el => el.classList.remove('active'));
  document.getElementById('tt-' + day).classList.add('active');
}

function renderDaySchedule(classes, day) {
  if (!classes.length) return `
    <div class="empty-state">
      <div class="empty-icon">📭</div>
      <h3>No classes on ${day}</h3>
      <button class="btn btn-primary btn-sm" onclick="openAddClassModal('${day}')">Add Class</button>
    </div>`;

  return `<div style="display:flex;flex-direction:column;gap:8px">
    ${classes.map((cls, i) => `
      <div class="card" style="padding:14px;display:flex;align-items:center;gap:14px">
        <div style="min-width:70px;font-size:0.82rem;font-weight:600;color:var(--text-muted)">${cls.time}</div>
        <div style="width:4px;height:40px;border-radius:2px;background:${subjectColor(i)};flex-shrink:0"></div>
        <div style="flex:1">
          <div style="font-weight:700;font-size:0.95rem">${cls.subject}</div>
          <div style="font-size:0.78rem;color:var(--text-muted)">${cls.teacher || '—'} · Room ${cls.room || 'TBD'}</div>
        </div>
        <div style="display:flex;gap:6px">
          <button class="btn btn-secondary btn-sm" onclick="editClass('${day}',${i})">✏️</button>
          <button class="btn btn-danger btn-sm" onclick="deleteClass('${day}',${i})">🗑</button>
        </div>
      </div>
    `).join('')}
  </div>`;
}

function openAddClassModal(day) {
  const days = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
  openModal(`
    <div class="modal-title">➕ Add Class</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="input-group">
        <label>Day</label>
        <select id="modal-day">
          ${days.map(d => `<option ${d === day ? 'selected' : ''}>${d}</option>`).join('')}
        </select>
      </div>
      <div class="form-row">
        <div class="input-group">
          <label>Time</label>
          <input type="time" id="modal-time" value="09:00" />
        </div>
        <div class="input-group">
          <label>Room No.</label>
          <input type="text" id="modal-room" placeholder="e.g. 101, Lab-1" />
        </div>
      </div>
      <div class="input-group">
        <label>Subject Name *</label>
        <input type="text" id="modal-subject" placeholder="e.g. DBMS, Operating System" />
      </div>
      <div class="input-group">
        <label>Teacher Name</label>
        <input type="text" id="modal-teacher" placeholder="e.g. Dr. Sharma" />
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveClass()">Save Class</button>
    </div>
  `);
}

function saveClass() {
  const day = document.getElementById('modal-day').value;
  const time = document.getElementById('modal-time').value;
  const subject = document.getElementById('modal-subject').value.trim();
  const teacher = document.getElementById('modal-teacher').value.trim();
  const room = document.getElementById('modal-room').value.trim();
  if (!subject) { showToast('Please enter subject name', 'error'); return; }

  const timetable = DB.get('timetable', getDefaultTimetable());
  if (!timetable[day]) timetable[day] = [];
  timetable[day].push({ time, subject, teacher, room });
  timetable[day].sort((a, b) => a.time.localeCompare(b.time));
  DB.set('timetable', timetable);
  closeModal(); showToast('Class added!', 'success'); renderTimetable();
}

function deleteClass(day, idx) {
  const timetable = DB.get('timetable', getDefaultTimetable());
  timetable[day].splice(idx, 1);
  DB.set('timetable', timetable);
  showToast('Class removed', 'info'); renderTimetable();
}

function editClass(day, idx) {
  const timetable = DB.get('timetable', getDefaultTimetable());
  const cls = timetable[day][idx];
  openModal(`
    <div class="modal-title">✏️ Edit Class</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="form-row">
        <div class="input-group">
          <label>Time</label>
          <input type="time" id="edit-time" value="${cls.time}" />
        </div>
        <div class="input-group">
          <label>Room</label>
          <input type="text" id="edit-room" value="${cls.room}" />
        </div>
      </div>
      <div class="input-group">
        <label>Subject</label>
        <input type="text" id="edit-subject" value="${cls.subject}" />
      </div>
      <div class="input-group">
        <label>Teacher</label>
        <input type="text" id="edit-teacher" value="${cls.teacher}" />
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="updateClass('${day}',${idx})">Update</button>
    </div>
  `);
}

function updateClass(day, idx) {
  const timetable = DB.get('timetable', getDefaultTimetable());
  timetable[day][idx] = {
    time: document.getElementById('edit-time').value,
    subject: document.getElementById('edit-subject').value,
    teacher: document.getElementById('edit-teacher').value,
    room: document.getElementById('edit-room').value,
  };
  timetable[day].sort((a,b) => a.time.localeCompare(b.time));
  DB.set('timetable', timetable);
  closeModal(); showToast('Class updated!', 'success'); renderTimetable();
}

async function clearTimetable() {
  if (!(await uiConfirm('Clear the entire timetable?'))) return;
  DB.set('timetable', {});
  showToast('Timetable cleared', 'info'); renderTimetable();
}

function openUploadModal() {
  openModal(`
    <div class="modal-title">📤 Upload Timetable</div>
    <div style="display:flex;flex-direction:column;gap:16px;text-align:center">
      <div style="padding:32px;border:2px dashed var(--border);border-radius:var(--radius);cursor:pointer" onclick="document.getElementById('tt-upload').click()">
        <div style="font-size:2.5rem;margin-bottom:8px">📂</div>
        <p style="font-weight:600">Click to upload PDF or Image</p>
        <p style="font-size:0.78rem;color:var(--text-muted);margin-top:4px">PDF, JPG, PNG supported</p>
        <input type="file" id="tt-upload" hidden accept=".pdf,.jpg,.jpeg,.png" onchange="handleTimetableUpload(this)" />
      </div>
      <p style="color:var(--text-muted);font-size:0.82rem">Or add classes manually using the "Add Class" button</p>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Close</button>
    </div>
  `);
}

function handleTimetableUpload(input) {
  if (!input.files || !input.files[0]) return;
  showToast('Timetable file uploaded! Manual parsing in production version.', 'success', 4000);
  closeModal();
}
