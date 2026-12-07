/* ====== SYLLABUS JS ====== */

function renderSyllabus() {
  const syllabus = DB.get('syllabus', getDefaultSyllabus());
  document.getElementById('page-syllabus').innerHTML = `
    <div class="page-hero">
      <h1>📋 Syllabus Manager</h1>
      <p>Track your subject-wise syllabus and identify important topics</p>
    </div>
    <div class="page-body">
      <div style="display:flex;gap:10px;margin-bottom:20px;flex-wrap:wrap">
        <button class="btn btn-primary btn-sm" onclick="openAddSubjectModal()">+ Add Subject</button>
        <button class="btn btn-secondary btn-sm" onclick="openSyllabusUploadModal()">📤 Upload Syllabus</button>
      </div>

      <div style="display:flex;flex-direction:column;gap:16px">
        ${syllabus.map((subj, si) => {
          const done = subj.units.filter(u => u.status === 'done').length;
          const pct = subj.units.length ? Math.round(done / subj.units.length * 100) : 0;
          return `
          <div class="syllabus-subject-card">
            <div class="syllabus-header">
              <div style="width:42px;height:42px;border-radius:10px;background:rgba(108,99,255,0.15);display:flex;align-items:center;justify-content:center;font-size:1.2rem">${['📚','💻','🌐','⚙️','🧮'][si%5]}</div>
              <div style="flex:1">
                <div style="font-weight:700;font-size:1rem">${subj.name}</div>
                <div style="font-size:0.75rem;color:var(--text-muted)">${subj.units.length} Units · ${done} Completed</div>
              </div>
              <div style="display:flex;gap:8px;align-items:center">
                <span style="font-family:Outfit;font-size:1.1rem;font-weight:700;color:var(--primary-light)">${pct}%</span>
                <button class="btn btn-primary btn-sm" onclick="openAddUnitModal(${si})">+ Unit</button>
                <button class="btn btn-danger btn-sm" onclick="deleteSubjectSyllabus(${si})">🗑</button>
              </div>
            </div>
            <div class="progress-bar" style="margin:0 18px 0;height:6px">
              <div class="progress-fill" style="width:${pct}%"></div>
            </div>
            <div class="syllabus-units">
              ${subj.units.map((unit, ui) => `
                <div class="unit-item">
                  <div class="unit-num">U${unit.number}</div>
                  <div class="unit-info">
                    <div class="unit-title">${unit.title}</div>
                    <div class="unit-topics">${unit.topics}</div>
                  </div>
                  <select onchange="updateUnitStatus(${si},${ui},this.value)" style="background:var(--bg-card);border:1px solid var(--border-light);border-radius:6px;color:var(--text-primary);font-size:0.75rem;padding:4px 8px">
                    <option value="pending" ${unit.status==='pending'?'selected':''}>⏳ Pending</option>
                    <option value="partial" ${unit.status==='partial'?'selected':''}>📝 Partial</option>
                    <option value="done" ${unit.status==='done'?'selected':''}>✅ Done</option>
                  </select>
                  <button class="icon-btn danger" onclick="deleteUnit(${si},${ui})" title="Delete">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
                  </button>
                </div>
              `).join('')}
              ${!subj.units.length ? '<p style="color:var(--text-muted);font-size:0.85rem;padding:8px 0">No units added yet.</p>' : ''}
            </div>
          </div>`;
        }).join('')}
        ${!syllabus.length ? `<div class="empty-state"><div class="empty-icon">📋</div><h3>No subjects added</h3><button class="btn btn-primary btn-sm" onclick="openAddSubjectModal()">Add First Subject</button></div>` : ''}
      </div>
    </div>`;
}

function openAddSubjectModal() {
  openModal(`
    <div class="modal-title">➕ Add Subject</div>
    <div class="input-group">
      <label>Subject Name *</label>
      <input type="text" id="syl-subject" placeholder="e.g. DBMS, Operating System" />
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveSyllabusSubject()">Add Subject</button>
    </div>`);
}

function saveSyllabusSubject() {
  const name = document.getElementById('syl-subject').value.trim();
  if (!name) { showToast('Enter subject name', 'error'); return; }
  const syllabus = DB.get('syllabus', getDefaultSyllabus());
  syllabus.push({ name, units: [] });
  DB.set('syllabus', syllabus);
  closeModal(); showToast('Subject added!', 'success'); renderSyllabus();
}

function openAddUnitModal(si) {
  openModal(`
    <div class="modal-title">➕ Add Unit</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="form-row">
        <div class="input-group"><label>Unit No.</label><input type="number" id="unit-num" value="1" min="1" max="10"/></div>
        <div class="input-group"><label>Status</label>
          <select id="unit-status">
            <option value="pending">⏳ Pending</option>
            <option value="partial">📝 Partial</option>
            <option value="done">✅ Done</option>
          </select>
        </div>
      </div>
      <div class="input-group"><label>Unit Title *</label><input type="text" id="unit-title" placeholder="e.g. Introduction to DBMS"/></div>
      <div class="input-group"><label>Topics</label><input type="text" id="unit-topics" placeholder="e.g. ER Diagram, Normalization, SQL"/></div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveUnit(${si})">Add Unit</button>
    </div>`);
}

function saveUnit(si) {
  const title = document.getElementById('unit-title').value.trim();
  if (!title) { showToast('Enter unit title', 'error'); return; }
  const syllabus = DB.get('syllabus', getDefaultSyllabus());
  syllabus[si].units.push({
    number: parseInt(document.getElementById('unit-num').value),
    title, topics: document.getElementById('unit-topics').value,
    status: document.getElementById('unit-status').value
  });
  syllabus[si].units.sort((a, b) => a.number - b.number);
  DB.set('syllabus', syllabus);
  closeModal(); showToast('Unit added!', 'success'); renderSyllabus();
}

function updateUnitStatus(si, ui, status) {
  const syllabus = DB.get('syllabus', getDefaultSyllabus());
  syllabus[si].units[ui].status = status;
  DB.set('syllabus', syllabus);
  if (status === 'done') showToast('Unit marked complete! 🎉', 'success');
  renderSyllabus();
}

function deleteUnit(si, ui) {
  const syllabus = DB.get('syllabus', getDefaultSyllabus());
  syllabus[si].units.splice(ui, 1);
  DB.set('syllabus', syllabus); renderSyllabus();
}

async function deleteSubjectSyllabus(si) {
  if (!(await uiConfirm('Delete this subject?'))) return;
  const syllabus = DB.get('syllabus', getDefaultSyllabus());
  syllabus.splice(si, 1);
  DB.set('syllabus', syllabus); showToast('Subject removed', 'info'); renderSyllabus();
}

function openSyllabusUploadModal() {
  openModal(`
    <div class="modal-title">📤 Upload Syllabus</div>
    <div style="padding:32px;border:2px dashed var(--border);border-radius:var(--radius);text-align:center;cursor:pointer" onclick="document.getElementById('syl-file').click()">
      <div style="font-size:2.5rem;margin-bottom:8px">📄</div>
      <p style="font-weight:600">Click to upload Syllabus PDF or Image</p>
      <input type="file" id="syl-file" hidden accept=".pdf,.jpg,.png" onchange="closeModal();showToast('Syllabus file uploaded!','success')"/>
    </div>
    <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`);
}

function getDefaultSyllabus() {
  return [
    { name: 'DBMS', units: [
      { number:1, title:'Introduction to DBMS', topics:'ER Diagram, Relational Model, Keys', status:'done' },
      { number:2, title:'SQL & Relational Algebra', topics:'SQL Queries, Joins, Aggregation', status:'done' },
      { number:3, title:'Normalization', topics:'1NF, 2NF, 3NF, BCNF', status:'partial' },
      { number:4, title:'Transaction Management', topics:'ACID, Serializability, Locking', status:'pending' },
      { number:5, title:'Indexing & File Organization', topics:'B-Tree, Hashing', status:'pending' },
    ]},
    { name: 'Operating System', units: [
      { number:1, title:'Process Management', topics:'Process, Thread, Scheduling', status:'done' },
      { number:2, title:'CPU Scheduling', topics:'FCFS, SJF, Round Robin, Priority', status:'partial' },
      { number:3, title:'Memory Management', topics:'Paging, Segmentation, Virtual Memory', status:'pending' },
      { number:4, title:'Deadlock', topics:'Detection, Prevention, Avoidance', status:'pending' },
      { number:5, title:'File Systems', topics:'Allocation, Directory, Protection', status:'pending' },
    ]},
  ];
}
