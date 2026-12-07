/* ====== GROUP STUDY JS ====== */

function renderGroup() {
  const groups = DB.get('groups', getDefaultGroups());
  const sessions = DB.get('study_sessions', getDefaultSessions());
  const now = new Date();

  const upcoming = sessions.filter(s => new Date(s.date + 'T' + s.time) >= now);
  const past = sessions.filter(s => new Date(s.date + 'T' + s.time) < now);

  document.getElementById('page-group').innerHTML = `
    <div class="page-hero">
      <h1>👥 Group Study</h1>
      <p>Organize study groups and schedule collaborative sessions</p>
    </div>
    <div style="padding:0 24px 24px;">

      <!-- Stats -->
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:24px;">
        <div class="card" style="text-align:center;padding:18px;">
          <div style="font-size:2rem;font-weight:800;color:var(--primary);">${groups.length}</div>
          <div style="font-size:0.8rem;color:var(--text-muted);">Groups</div>
        </div>
        <div class="card" style="text-align:center;padding:18px;">
          <div style="font-size:2rem;font-weight:800;color:var(--success);">${upcoming.length}</div>
          <div style="font-size:0.8rem;color:var(--text-muted);">Upcoming</div>
        </div>
        <div class="card" style="text-align:center;padding:18px;">
          <div style="font-size:2rem;font-weight:800;color:var(--accent);">${past.length}</div>
          <div style="font-size:0.8rem;color:var(--text-muted);">Completed</div>
        </div>
      </div>

      <!-- Action Buttons -->
      <div style="display:flex;gap:12px;margin-bottom:24px;">
        <button class="btn btn-primary" style="flex:1;" onclick="openCreateGroup()">👥 Create Group</button>
        <button class="btn btn-primary" style="flex:1;" onclick="openScheduleSession()">📅 Schedule Session</button>
      </div>

      <!-- My Groups -->
      <div class="card" style="margin-bottom:24px;">
        <h3 style="font-size:1rem;font-weight:700;margin-bottom:16px;">👥 My Study Groups</h3>
        ${groups.length === 0 ? `
          <div style="text-align:center;padding:30px;color:var(--text-muted);">
            <div style="font-size:2.5rem;margin-bottom:8px;">👥</div>
            <p>No groups yet. Create your first study group!</p>
          </div>` :
          groups.map((g, i) => `
            <div style="display:flex;align-items:center;gap:14px;padding:14px 0;border-bottom:1px solid var(--border-light);">
              <div style="width:48px;height:48px;border-radius:14px;background:linear-gradient(135deg,${g.color||'var(--primary)'},var(--accent));display:flex;align-items:center;justify-content:center;font-size:1.4rem;flex-shrink:0;">${g.icon||'📚'}</div>
              <div style="flex:1;">
                <div style="font-weight:700;font-size:0.95rem;">${g.name}</div>
                <div style="font-size:0.8rem;color:var(--primary);margin-top:2px;">${g.subject}</div>
                <div style="display:flex;gap:8px;margin-top:6px;flex-wrap:wrap;">
                  ${(g.members||[]).map(m=>`<span style="background:var(--bg-card2);padding:2px 8px;border-radius:20px;font-size:0.7rem;color:var(--text-muted);">${m}</span>`).join('')}
                </div>
              </div>
              <div style="display:flex;gap:6px;">
                <button onclick="editGroup(${i})" style="background:none;border:none;cursor:pointer;color:var(--text-muted);">✏️</button>
                <button onclick="deleteGroup(${i})" style="background:none;border:none;cursor:pointer;color:var(--danger);">🗑️</button>
              </div>
            </div>`
          ).join('')
        }
      </div>

      <!-- Upcoming Sessions -->
      <div class="card" style="margin-bottom:24px;">
        <h3 style="font-size:1rem;font-weight:700;margin-bottom:16px;">📅 Upcoming Sessions</h3>
        ${upcoming.length === 0 ? `
          <div style="text-align:center;padding:30px;color:var(--text-muted);">
            <p>No upcoming sessions. Schedule one now!</p>
          </div>` :
          upcoming.map((s, ri) => {
            const origIdx = sessions.indexOf(s);
            const d = new Date(s.date);
            const daysLeft = Math.ceil((d - now) / (1000*60*60*24));
            return `
              <div style="display:flex;gap:14px;padding:14px 0;border-bottom:1px solid var(--border-light);align-items:center;">
                <div style="text-align:center;background:var(--bg-card2);padding:8px 12px;border-radius:12px;min-width:52px;">
                  <div style="font-size:1.2rem;font-weight:800;color:var(--primary);">${d.getDate()}</div>
                  <div style="font-size:0.65rem;color:var(--text-muted);">${d.toLocaleString('default',{month:'short'})}</div>
                </div>
                <div style="flex:1;">
                  <div style="font-weight:600;font-size:0.9rem;">${s.topic}</div>
                  <div style="font-size:0.8rem;color:var(--text-muted);margin-top:3px;">${s.group} • ${s.time} • ${s.location}</div>
                  <div style="font-size:0.75rem;color:${daysLeft<=1?'var(--danger)':daysLeft<=3?'var(--warning)':'var(--success)'};margin-top:4px;font-weight:600;">
                    ${daysLeft === 0 ? '🔔 Today!' : daysLeft === 1 ? '⚡ Tomorrow' : `📅 In ${daysLeft} days`}
                  </div>
                </div>
                <button onclick="deleteSession(${origIdx})" style="background:none;border:none;cursor:pointer;color:var(--danger);">🗑️</button>
              </div>`;
          }).join('')
        }
      </div>

      <!-- Past Sessions -->
      ${past.length > 0 ? `
        <div class="card">
          <h3 style="font-size:1rem;font-weight:700;margin-bottom:16px;">✅ Completed Sessions (${past.length})</h3>
          ${past.slice(-3).reverse().map(s => `
            <div style="display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--border-light);align-items:center;opacity:0.7;">
              <div style="font-size:1.2rem;">✅</div>
              <div style="flex:1;">
                <div style="font-weight:600;font-size:0.875rem;">${s.topic}</div>
                <div style="font-size:0.75rem;color:var(--text-muted);">${s.group} • ${s.date}</div>
              </div>
            </div>`).join('')}
        </div>` : ''}
    </div>
  `;
}

function openCreateGroup() {
  openModal(`
    <h3 style="margin-bottom:16px;">👥 Create Study Group</h3>
    <div class="input-group"><label>Group Name *</label><input type="text" id="grp-name" placeholder="e.g. Maths Warriors"/></div>
    <div class="input-group"><label>Subject *</label><input type="text" id="grp-subject" placeholder="e.g. Mathematics"/></div>
    <div class="input-group"><label>Group Icon</label>
      <select id="grp-icon">
        <option value="📚">📚 General</option><option value="🔢">🔢 Maths</option><option value="⚗️">⚗️ Science</option>
        <option value="💻">💻 Programming</option><option value="📖">📖 Literature</option><option value="🎨">🎨 Arts</option>
      </select>
    </div>
    <div class="input-group"><label>Members (comma separated)</label><input type="text" id="grp-members" placeholder="Rahul, Priya, Amit"/></div>
    <div style="display:flex;gap:12px;margin-top:16px;">
      <button class="btn btn-primary" style="flex:1;" onclick="saveGroup(-1)">Create</button>
      <button class="btn" style="flex:1;" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

function editGroup(i) {
  const groups = DB.get('groups', getDefaultGroups());
  const g = groups[i];
  openModal(`
    <h3 style="margin-bottom:16px;">✏️ Edit Group</h3>
    <div class="input-group"><label>Group Name *</label><input type="text" id="grp-name" value="${g.name}"/></div>
    <div class="input-group"><label>Subject *</label><input type="text" id="grp-subject" value="${g.subject}"/></div>
    <div class="input-group"><label>Group Icon</label>
      <select id="grp-icon">
        <option value="📚" ${g.icon==='📚'?'selected':''}>📚 General</option>
        <option value="🔢" ${g.icon==='🔢'?'selected':''}>🔢 Maths</option>
        <option value="⚗️" ${g.icon==='⚗️'?'selected':''}>⚗️ Science</option>
        <option value="💻" ${g.icon==='💻'?'selected':''}>💻 Programming</option>
        <option value="📖" ${g.icon==='📖'?'selected':''}>📖 Literature</option>
      </select>
    </div>
    <div class="input-group"><label>Members</label><input type="text" id="grp-members" value="${(g.members||[]).join(', ')}"/></div>
    <div style="display:flex;gap:12px;margin-top:16px;">
      <button class="btn btn-primary" style="flex:1;" onclick="saveGroup(${i})">Update</button>
      <button class="btn" style="flex:1;" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

function saveGroup(idx) {
  const name = document.getElementById('grp-name').value.trim();
  const subject = document.getElementById('grp-subject').value.trim();
  if (!name || !subject) { showToast('Name and subject required', 'error'); return; }
  const group = {
    name, subject,
    icon: document.getElementById('grp-icon').value,
    members: document.getElementById('grp-members').value.split(',').map(m=>m.trim()).filter(Boolean),
    color: '#6C63FF',
  };
  const groups = DB.get('groups', getDefaultGroups());
  if (idx >= 0) groups[idx] = group;
  else groups.push(group);
  DB.set('groups', groups);
  closeModal();
  renderGroup();
  showToast(idx >= 0 ? 'Group updated!' : 'Group created!', 'success');
}

async function deleteGroup(i) {
  if (!(await uiConfirm('Delete this group?'))) return;
  const groups = DB.get('groups', getDefaultGroups());
  groups.splice(i, 1);
  DB.set('groups', groups);
  renderGroup();
  showToast('Group deleted', 'info');
}

function openScheduleSession() {
  const groups = DB.get('groups', getDefaultGroups());
  openModal(`
    <h3 style="margin-bottom:16px;">📅 Schedule Study Session</h3>
    <div class="input-group"><label>Topic *</label><input type="text" id="sess-topic" placeholder="e.g. Chapter 5 - Integration"/></div>
    <div class="input-group"><label>Group *</label>
      <select id="sess-group">
        ${groups.map(g=>`<option value="${g.name}">${g.icon} ${g.name}</option>`).join('')}
        <option value="Self Study">📖 Self Study</option>
      </select>
    </div>
    <div class="form-row">
      <div class="input-group"><label>Date *</label><input type="date" id="sess-date" value="${new Date().toISOString().split('T')[0]}"/></div>
      <div class="input-group"><label>Time *</label><input type="time" id="sess-time" value="10:00"/></div>
    </div>
    <div class="input-group"><label>Location</label><input type="text" id="sess-loc" placeholder="Library, Room 204, Online"/></div>
    <div style="display:flex;gap:12px;margin-top:16px;">
      <button class="btn btn-primary" style="flex:1;" onclick="saveSession()">Schedule</button>
      <button class="btn" style="flex:1;" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

function saveSession() {
  const topic = document.getElementById('sess-topic').value.trim();
  const date = document.getElementById('sess-date').value;
  if (!topic || !date) { showToast('Topic and date required', 'error'); return; }
  const session = {
    topic,
    group: document.getElementById('sess-group').value,
    date,
    time: document.getElementById('sess-time').value,
    location: document.getElementById('sess-loc').value || 'TBD',
  };
  const sessions = DB.get('study_sessions', getDefaultSessions());
  sessions.push(session);
  DB.set('study_sessions', sessions);
  closeModal();
  renderGroup();
  showToast('Session scheduled!', 'success');
}

function deleteSession(i) {
  const sessions = DB.get('study_sessions', getDefaultSessions());
  sessions.splice(i, 1);
  DB.set('study_sessions', sessions);
  renderGroup();
  showToast('Removed', 'info');
}

function getDefaultGroups() {
  return [
    { name: 'Maths Warriors', subject: 'Mathematics', icon: '🔢', members: ['Rahul', 'Priya', 'Amit'], color: '#6C63FF' },
    { name: 'Code Crew', subject: 'Programming', icon: '💻', members: ['Sneha', 'Arjun', 'Kavya'], color: '#3ECFCF' },
  ];
}

function getDefaultSessions() {
  const future = new Date();
  future.setDate(future.getDate() + 2);
  return [
    { topic: 'Integration Problems', group: 'Maths Warriors', date: future.toISOString().split('T')[0], time: '10:00', location: 'Library' },
  ];
}
