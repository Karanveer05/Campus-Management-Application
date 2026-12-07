/* ====== NOTES & FILES JS ====== */

function renderNotes() {
  const notes = DB.get('notes', getDefaultNotes());
  const subjects = [...new Set(notes.map(n => n.subject))];
  const activeSubject = DB.get('notes_active_subject', subjects[0] || 'All');

  document.getElementById('page-notes').innerHTML = `
    <div class="page-hero">
      <h1>📁 Notes & File Organizer</h1>
      <p>Organize notes, PPTs, PDFs and lab files by subject</p>
    </div>
    <div class="page-body">
      <div style="display:flex;gap:10px;margin-bottom:20px;flex-wrap:wrap">
        <button class="btn btn-primary btn-sm" onclick="openAddNoteModal()">+ Upload / Add File</button>
      </div>

      <!-- Subject filter chips -->
      <div class="chip-group" style="margin-bottom:20px">
        <button class="chip ${activeSubject === 'All' ? 'active' : ''}" onclick="filterNotes('All')">📚 All</button>
        ${subjects.map(s => `<button class="chip ${activeSubject === s ? 'active' : ''}" onclick="filterNotes('${s}')">${s}</button>`).join('')}
      </div>

      <!-- File type tabs -->
      <div class="tabs" id="notes-type-tabs">
        <button class="tab-btn active" onclick="switchTab('notes-type','all',this)">All Files</button>
        <button class="tab-btn" onclick="switchTab('notes-type','notes',this)">📝 Notes</button>
        <button class="tab-btn" onclick="switchTab('notes-type','pyq',this)">📋 PYQ</button>
        <button class="tab-btn" onclick="switchTab('notes-type','assignment',this)">📄 Assignments</button>
        <button class="tab-btn" onclick="switchTab('notes-type','lab',this)">💻 Lab Files</button>
      </div>

      ${['all','notes','pyq','assignment','lab'].map((type, ti) => {
        const filtered = notes.filter(n =>
          (activeSubject === 'All' || n.subject === activeSubject) &&
          (type === 'all' || n.type === type)
        );
        return `<div class="tab-content ${ti === 0 ? 'active' : ''}" id="notes-type-tab-${type}">
          ${filtered.length ? `
            <div class="notes-grid">
              ${filtered.map((n, i) => `
                <div class="file-card" onclick="viewNote(${notes.indexOf(n)})">
                  <div class="file-icon">${getFileIcon(n.type, n.fileType)}</div>
                  <div class="file-name">${n.title}</div>
                  <div class="file-meta">${n.subject} · ${n.type.toUpperCase()} · ${n.date}</div>
                  <div class="file-actions" onclick="event.stopPropagation()">
                    <button class="btn btn-secondary btn-sm" style="flex:1" onclick="viewNote(${notes.indexOf(n)})">View</button>
                    <button class="btn btn-danger btn-sm" onclick="deleteNote(${notes.indexOf(n)})">🗑</button>
                  </div>
                </div>
              `).join('')}
            </div>
          ` : `<div class="empty-state"><div class="empty-icon">📭</div><h3>No ${type === 'all' ? '' : type} files yet</h3><button class="btn btn-primary btn-sm" onclick="openAddNoteModal()">Upload File</button></div>`}
        </div>`;
      }).join('')}
    </div>`;
}

function filterNotes(subject) {
  DB.set('notes_active_subject', subject);
  renderNotes();
}

function getFileIcon(type, fileType) {
  if (fileType === 'pdf') return '📄';
  if (fileType === 'image') return '🖼️';
  if (fileType === 'ppt') return '📊';
  const icons = { notes: '📝', pyq: '📋', assignment: '📄', lab: '💻', syllabus: '📋' };
  return icons[type] || '📁';
}

function openAddNoteModal() {
  const subjects = [...new Set(DB.get('notes', getDefaultNotes()).map(n => n.subject))];
  openModal(`
    <div class="modal-title">📁 Add File / Note</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div style="padding:24px;border:2px dashed var(--border);border-radius:var(--radius);text-align:center;cursor:pointer" onclick="document.getElementById('note-file-input').click()">
        <div style="font-size:2rem;margin-bottom:6px">📂</div>
        <p style="font-weight:600;font-size:0.9rem">Click to upload file</p>
        <p style="font-size:0.75rem;color:var(--text-muted)">PDF, Image, PPT, Word supported</p>
        <input type="file" id="note-file-input" hidden accept=".pdf,.jpg,.jpeg,.png,.ppt,.pptx,.doc,.docx" onchange="handleNoteFileSelect(this)"/>
      </div>
      <div id="note-file-preview" style="display:none;padding:10px;background:var(--bg-card2);border-radius:8px;font-size:0.85rem"></div>
      <div class="input-group"><label>Title *</label>
        <input type="text" id="note-title" placeholder="e.g. DBMS Unit 2 Notes"/>
      </div>
      <div class="form-row">
        <div class="input-group"><label>Subject</label>
          <input type="text" id="note-subject" placeholder="e.g. DBMS" list="subj-list"/>
          <datalist id="subj-list">${subjects.map(s => `<option>${s}</option>`).join('')}</datalist>
        </div>
        <div class="input-group"><label>Type</label>
          <select id="note-type">
            <option value="notes">📝 Notes</option>
            <option value="pyq">📋 PYQ</option>
            <option value="assignment">📄 Assignment</option>
            <option value="lab">💻 Lab File</option>
            <option value="syllabus">📋 Syllabus</option>
          </select>
        </div>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveNote()">Save File</button>
    </div>`);
}

function handleNoteFileSelect(input) {
  if (!input.files || !input.files[0]) return;
  const f = input.files[0];
  const preview = document.getElementById('note-file-preview');
  preview.style.display = 'block';
  preview.innerHTML = `📎 ${f.name} (${(f.size/1024).toFixed(1)} KB)`;
  const titleEl = document.getElementById('note-title');
  if (!titleEl.value) titleEl.value = f.name.replace(/\.[^/.]+$/, '');
}

function saveNote() {
  const title = document.getElementById('note-title').value.trim();
  if (!title) { showToast('Enter file title', 'error'); return; }
  const notes = DB.get('notes', getDefaultNotes());
  const fileInput = document.getElementById('note-file-input');
  const fileType = fileInput.files[0] ? (fileInput.files[0].name.split('.').pop().toLowerCase()) : 'manual';
  notes.push({
    id: genId(), title, subject: document.getElementById('note-subject').value || 'General',
    type: document.getElementById('note-type').value,
    fileType: fileType, date: new Date().toLocaleDateString('en-IN'),
    fileName: fileInput.files[0]?.name || ''
  });
  DB.set('notes', notes);
  closeModal(); showToast('File saved!', 'success'); renderNotes();
}

function viewNote(i) {
  const notes = DB.get('notes', getDefaultNotes());
  const n = notes[i];
  openModal(`
    <div class="modal-title">${getFileIcon(n.type, n.fileType)} ${n.title}</div>
    <div style="display:flex;flex-direction:column;gap:10px">
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
        <div style="padding:12px;background:var(--bg-card2);border-radius:8px">
          <div style="font-size:0.72rem;color:var(--text-muted)">SUBJECT</div>
          <div style="font-weight:600">${n.subject}</div>
        </div>
        <div style="padding:12px;background:var(--bg-card2);border-radius:8px">
          <div style="font-size:0.72rem;color:var(--text-muted)">TYPE</div>
          <div style="font-weight:600">${n.type.toUpperCase()}</div>
        </div>
        <div style="padding:12px;background:var(--bg-card2);border-radius:8px">
          <div style="font-size:0.72rem;color:var(--text-muted)">DATE</div>
          <div style="font-weight:600">${n.date}</div>
        </div>
        <div style="padding:12px;background:var(--bg-card2);border-radius:8px">
          <div style="font-size:0.72rem;color:var(--text-muted)">FILE</div>
          <div style="font-weight:600">${n.fileName || 'Manual Entry'}</div>
        </div>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Close</button>
      <button class="btn btn-danger" onclick="deleteNote(${i});closeModal()">Delete</button>
    </div>`);
}

function deleteNote(i) {
  const notes = DB.get('notes', getDefaultNotes());
  notes.splice(i, 1);
  DB.set('notes', notes); showToast('File removed', 'info'); renderNotes();
}

function getDefaultNotes() {
  return [
    { id: genId(), title: 'DBMS Unit 1 Notes', subject: 'DBMS', type: 'notes', fileType: 'pdf', date: '01 May 2026', fileName: 'dbms_unit1.pdf' },
    { id: genId(), title: 'OS PYQ 2023-24', subject: 'Operating System', type: 'pyq', fileType: 'pdf', date: '28 Apr 2026', fileName: 'os_pyq.pdf' },
    { id: genId(), title: 'CN Lab File', subject: 'Computer Networks', type: 'lab', fileType: 'pdf', date: '25 Apr 2026', fileName: 'cn_lab.pdf' },
    { id: genId(), title: 'DBMS Important Questions', subject: 'DBMS', type: 'pyq', fileType: 'pdf', date: '20 Apr 2026', fileName: '' },
    { id: genId(), title: 'SE Assignment 2', subject: 'Software Engineering', type: 'assignment', fileType: 'doc', date: '15 Apr 2026', fileName: 'se_asgn2.docx' },
  ];
}
