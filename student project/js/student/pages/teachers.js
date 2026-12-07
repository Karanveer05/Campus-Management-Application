/* ====== TEACHERS DIRECTORY JS ====== */

function renderTeachers() {
  const teachers = DB.get('teachers', getDefaultTeachers());
  const search = DB.get('teacher_search', '');

  const filtered = search
    ? teachers.filter(t =>
        t.name.toLowerCase().includes(search.toLowerCase()) ||
        t.subject.toLowerCase().includes(search.toLowerCase())
      )
    : teachers;

  document.getElementById('page-teachers').innerHTML = `
    <div class="page-hero">
      <h1>👩‍🏫 Teachers Directory</h1>
      <p>All your faculty contacts and office hours in one place</p>
    </div>
    <div style="padding:0 24px 24px;">

      <!-- Search & Add -->
      <div style="display:flex;gap:12px;margin-bottom:20px;">
        <div style="flex:1;position:relative;">
          <input type="text" id="teacher-search" placeholder="🔍 Search teacher or subject..." value="${search}"
            oninput="teacherSearch(this.value)"
            style="width:100%;padding:12px 16px;border-radius:12px;border:1px solid var(--border-light);background:var(--bg-card);color:var(--text-primary);font-size:0.9rem;"/>
        </div>
        <button class="btn btn-primary" onclick="openAddTeacher()" style="white-space:nowrap;">+ Add</button>
      </div>

      <!-- Teachers Grid -->
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(min(280px,100%),1fr));gap:16px;">
        ${filtered.length === 0 ? `
          <div style="grid-column:1/-1;text-align:center;padding:60px 20px;color:var(--text-muted);">
            <div style="font-size:3rem;margin-bottom:12px;">👩‍🏫</div>
            <p>${search ? 'No teachers found for "'+search+'"' : 'No teachers added yet. Add your first faculty!'}</p>
          </div>` :
          filtered.map((t, i) => {
            const originalIndex = teachers.indexOf(t);
            return `
              <div class="card" style="padding:20px;position:relative;">
                <div style="display:flex;gap:14px;align-items:flex-start;margin-bottom:14px;">
                  <div style="width:52px;height:52px;border-radius:50%;background:linear-gradient(135deg,var(--primary),var(--accent));display:flex;align-items:center;justify-content:center;font-size:1.4rem;flex-shrink:0;">
                    ${t.avatar || '👩‍🏫'}
                  </div>
                  <div style="flex:1;min-width:0;">
                    <div style="font-weight:700;font-size:1rem;margin-bottom:2px;">${t.name}</div>
                    <div style="font-size:0.8rem;color:var(--primary);font-weight:600;">${t.subject}</div>
                    <div style="font-size:0.75rem;color:var(--text-muted);margin-top:2px;">${t.designation || 'Faculty'}</div>
                  </div>
                  <div style="display:flex;gap:6px;">
                    <button onclick="editTeacher(${originalIndex})" style="background:none;border:none;cursor:pointer;color:var(--text-muted);padding:4px;">✏️</button>
                    <button onclick="deleteTeacher(${originalIndex})" style="background:none;border:none;cursor:pointer;color:var(--danger);padding:4px;">🗑️</button>
                  </div>
                </div>
                <div style="display:flex;flex-direction:column;gap:8px;font-size:0.8rem;">
                  ${t.email ? `<div style="display:flex;align-items:center;gap:8px;"><span>📧</span><a href="mailto:${t.email}" style="color:var(--primary);text-decoration:none;">${t.email}</a></div>` : ''}
                  ${t.phone ? `<div style="display:flex;align-items:center;gap:8px;"><span>📱</span><a href="tel:${t.phone}" style="color:var(--primary);text-decoration:none;">${t.phone}</a></div>` : ''}
                  ${t.cabin ? `<div style="display:flex;align-items:center;gap:8px;"><span>🚪</span><span>${t.cabin}</span></div>` : ''}
                  ${t.hours ? `<div style="display:flex;align-items:center;gap:8px;"><span>🕐</span><span>${t.hours}</span></div>` : ''}
                  ${t.rating ? `<div style="margin-top:6px;">
                    ${'⭐'.repeat(t.rating)}${'☆'.repeat(5-t.rating)}
                    <span style="color:var(--text-muted);margin-left:6px;">${['','Poor','Fair','Good','Great','Excellent'][t.rating]}</span>
                  </div>` : ''}
                </div>
              </div>`;
          }).join('')
        }
      </div>
    </div>
  `;
}

function teacherSearch(val) {
  DB.set('teacher_search', val);
  renderTeachers();
}

function openAddTeacher(prefill = {}) {
  openModal(`
    <h3 style="margin-bottom:16px;">${prefill.name ? '✏️ Edit Teacher' : '👩‍🏫 Add Teacher'}</h3>
    <div class="form-row">
      <div class="input-group"><label>Name *</label><input type="text" id="t-name" value="${prefill.name||''}" placeholder="Prof. John Smith"/></div>
      <div class="input-group"><label>Subject *</label><input type="text" id="t-subject" value="${prefill.subject||''}" placeholder="Mathematics"/></div>
    </div>
    <div class="form-row">
      <div class="input-group"><label>Designation</label><input type="text" id="t-desig" value="${prefill.designation||''}" placeholder="Assistant Professor"/></div>
      <div class="input-group"><label>Email</label><input type="email" id="t-email" value="${prefill.email||''}" placeholder="prof@college.edu"/></div>
    </div>
    <div class="form-row">
      <div class="input-group"><label>Phone</label><input type="tel" id="t-phone" value="${prefill.phone||''}" placeholder="9876543210"/></div>
      <div class="input-group"><label>Cabin/Room</label><input type="text" id="t-cabin" value="${prefill.cabin||''}" placeholder="Room 203, Block A"/></div>
    </div>
    <div class="input-group"><label>Office Hours</label><input type="text" id="t-hours" value="${prefill.hours||''}" placeholder="Mon-Fri 10am-12pm"/></div>
    <div class="input-group">
      <label>Rating</label>
      <select id="t-rating">
        <option value="0">No Rating</option>
        <option value="1" ${prefill.rating==1?'selected':''}>⭐ Poor</option>
        <option value="2" ${prefill.rating==2?'selected':''}>⭐⭐ Fair</option>
        <option value="3" ${prefill.rating==3?'selected':''}>⭐⭐⭐ Good</option>
        <option value="4" ${prefill.rating==4?'selected':''}>⭐⭐⭐⭐ Great</option>
        <option value="5" ${prefill.rating==5?'selected':''}>⭐⭐⭐⭐⭐ Excellent</option>
      </select>
    </div>
    <div style="display:flex;gap:12px;margin-top:16px;">
      <button class="btn btn-primary" style="flex:1;" onclick="saveTeacher(${prefill._idx !== undefined ? prefill._idx : -1})">Save</button>
      <button class="btn" style="flex:1;" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

function saveTeacher(idx) {
  const name = document.getElementById('t-name').value.trim();
  const subject = document.getElementById('t-subject').value.trim();
  if (!name || !subject) { showToast('Name and subject required', 'error'); return; }
  const teacher = {
    name, subject,
    designation: document.getElementById('t-desig').value,
    email: document.getElementById('t-email').value,
    phone: document.getElementById('t-phone').value,
    cabin: document.getElementById('t-cabin').value,
    hours: document.getElementById('t-hours').value,
    rating: parseInt(document.getElementById('t-rating').value) || 0,
    avatar: '👩‍🏫',
  };
  const teachers = DB.get('teachers', getDefaultTeachers());
  if (idx >= 0) teachers[idx] = teacher;
  else teachers.push(teacher);
  DB.set('teachers', teachers);
  closeModal();
  renderTeachers();
  showToast(idx >= 0 ? 'Teacher updated!' : 'Teacher added!', 'success');
}

function editTeacher(i) {
  const teachers = DB.get('teachers', getDefaultTeachers());
  openAddTeacher({ ...teachers[i], _idx: i });
}

async function deleteTeacher(i) {
  if (!(await uiConfirm('Remove this teacher?'))) return;
  const teachers = DB.get('teachers', getDefaultTeachers());
  teachers.splice(i, 1);
  DB.set('teachers', teachers);
  renderTeachers();
  showToast('Removed', 'info');
}

function getDefaultTeachers() {
  return [
    { name: 'Dr. Priya Sharma', subject: 'Mathematics', designation: 'Professor', email: 'priya@college.edu', phone: '9876543210', cabin: 'Room 101, Block B', hours: 'Mon-Wed 11am-1pm', rating: 5, avatar: '👩‍🏫' },
    { name: 'Prof. Rajesh Kumar', subject: 'Physics', designation: 'Assistant Professor', email: 'rajesh@college.edu', phone: '9876543211', cabin: 'Room 205, Block A', hours: 'Tue-Thu 2pm-4pm', rating: 4, avatar: '👨‍🏫' },
    { name: 'Dr. Anita Singh', subject: 'Programming', designation: 'Associate Professor', email: 'anita@college.edu', phone: '9876543212', cabin: 'CS Dept, Room 301', hours: 'Mon-Fri 10am-11am', rating: 5, avatar: '👩‍💻' },
  ];
}
