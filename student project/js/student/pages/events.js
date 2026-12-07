/* ====== EVENTS & ACTIVITIES JS ====== */

function renderEvents() {
  const events = DB.get('events', getDefaultEvents());
  const upcoming = events.filter(e => new Date(e.date) >= new Date());
  const past = events.filter(e => new Date(e.date) < new Date());

  document.getElementById('page-events').innerHTML = `
    <div class="page-hero">
      <h1>🎉 Events & Activities</h1>
      <p>Manage college fests, seminars, hackathons and cultural activities</p>
    </div>
    <div class="page-body">
      <div style="display:flex;gap:10px;margin-bottom:20px">
        <button class="btn btn-primary btn-sm" onclick="openAddEventModal()">+ Add Event</button>
      </div>

      <div class="tabs" id="evt-tabs">
        <button class="tab-btn active" onclick="switchTab('evt','upcoming',this)">📅 Upcoming (${upcoming.length})</button>
        <button class="tab-btn" onclick="switchTab('evt','past',this)">🕐 Past (${past.length})</button>
      </div>

      <div class="tab-content active" id="evt-tab-upcoming">
        <div style="display:flex;flex-direction:column;gap:12px">
          ${upcoming.length ? upcoming.map((e, i) => renderEventCard(e, events.indexOf(e))).join('')
            : `<div class="empty-state"><div class="empty-icon">📭</div><h3>No upcoming events</h3><button class="btn btn-primary btn-sm" onclick="openAddEventModal()">Add Event</button></div>`}
        </div>
      </div>
      <div class="tab-content" id="evt-tab-past">
        <div style="display:flex;flex-direction:column;gap:12px">
          ${past.length ? past.map((e, i) => renderEventCard(e, events.indexOf(e))).join('')
            : `<div class="empty-state"><div class="empty-icon">📭</div><h3>No past events</h3></div>`}
        </div>
      </div>
    </div>`;
}

function renderEventCard(e, i) {
  const d = new Date(e.date);
  const days = daysLeft(e.date);
  const typeColors = { fest:'#6C63FF', sports:'#22C55E', cultural:'#EC4899', seminar:'#3B82F6', hackathon:'#F59E0B', club:'#3ECFCF', workshop:'#8B5CF6' };
  return `
    <div class="event-card">
      <div class="event-date-box" style="background:rgba(108,99,255,0.12)">
        <div class="event-date-day">${d.getDate()}</div>
        <div class="event-date-mon">${d.toLocaleString('en-IN',{month:'short'})}</div>
      </div>
      <div class="event-info" style="flex:1">
        <div class="event-title">${e.title}</div>
        <div class="event-details">🕐 ${e.startTime}${e.endTime ? ' – '+e.endTime : ''} · 📍 ${e.venue || 'College'}</div>
        ${e.description ? `<div style="font-size:0.78rem;color:var(--text-muted);margin-top:4px">${e.description}</div>` : ''}
        <div class="event-badges">
          <span class="badge" style="background:${typeColors[e.type]||'rgba(108,99,255,0.2)'}22;color:${typeColors[e.type]||'var(--primary-light)'}">${e.type}</span>
          ${days !== null && days >= 0 ? `<span class="badge badge-${days <= 1 ? 'danger' : days <= 3 ? 'warning' : 'secondary'}">${days === 0 ? 'Today!' : days + 'd left'}</span>` : '<span class="badge badge-secondary">Past</span>'}
        </div>
      </div>
      <button class="icon-btn danger" onclick="deleteEvent(${i})" style="align-self:flex-start">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
      </button>
    </div>`;
}

function openAddEventModal() {
  openModal(`
    <div class="modal-title">➕ Add Event</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="input-group"><label>Event Title *</label>
        <input type="text" id="ev-title" placeholder="e.g. Annual College Fest"/>
      </div>
      <div class="form-row">
        <div class="input-group"><label>Type</label>
          <select id="ev-type">
            <option value="fest">🎪 College Fest</option>
            <option value="sports">🏅 Sports</option>
            <option value="cultural">🎭 Cultural</option>
            <option value="seminar">🎤 Seminar</option>
            <option value="hackathon">💻 Hackathon</option>
            <option value="club">👥 Club Meeting</option>
            <option value="workshop">🔧 Workshop</option>
          </select>
        </div>
        <div class="input-group"><label>Date *</label>
          <input type="date" id="ev-date"/>
        </div>
      </div>
      <div class="form-row">
        <div class="input-group"><label>Start Time</label>
          <input type="time" id="ev-start"/>
        </div>
        <div class="input-group"><label>End Time</label>
          <input type="time" id="ev-end"/>
        </div>
      </div>
      <div class="input-group"><label>Venue</label>
        <input type="text" id="ev-venue" placeholder="e.g. Auditorium, Ground"/>
      </div>
      <div class="input-group"><label>Description</label>
        <textarea id="ev-desc" placeholder="Event details..."></textarea>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveEvent()">Add Event</button>
    </div>`);
}

function saveEvent() {
  const title = document.getElementById('ev-title').value.trim();
  const date = document.getElementById('ev-date').value;
  if (!title || !date) { showToast('Please fill required fields', 'error'); return; }
  const events = DB.get('events', getDefaultEvents());
  events.push({
    id: genId(), title, type: document.getElementById('ev-type').value,
    date, startTime: document.getElementById('ev-start').value,
    endTime: document.getElementById('ev-end').value,
    venue: document.getElementById('ev-venue').value,
    description: document.getElementById('ev-desc').value
  });
  events.sort((a, b) => new Date(a.date) - new Date(b.date));
  DB.set('events', events);
  closeModal(); showToast('Event added! Schedule adjusted automatically.', 'success');
  addNotification('🎉', `Event added: ${title} on ${formatDate(date)}`);
  renderEvents();
}

function deleteEvent(i) {
  const events = DB.get('events', getDefaultEvents());
  events.splice(i, 1);
  DB.set('events', events); showToast('Event removed', 'info'); renderEvents();
}

function getDefaultEvents() {
  const d1 = new Date(); d1.setDate(d1.getDate() + 5);
  const d2 = new Date(); d2.setDate(d2.getDate() + 12);
  const d3 = new Date(); d3.setDate(d3.getDate() + 20);
  return [
    { id: genId(), title: 'Annual College Fest — Technovation', type: 'fest', date: d1.toISOString().split('T')[0], startTime: '10:00', endTime: '18:00', venue: 'College Campus', description: 'Annual cultural and technical fest' },
    { id: genId(), title: 'AI/ML Workshop', type: 'workshop', date: d2.toISOString().split('T')[0], startTime: '09:00', endTime: '13:00', venue: 'Seminar Hall', description: 'Hands-on workshop on ML basics' },
    { id: genId(), title: 'Hackathon 2026', type: 'hackathon', date: d3.toISOString().split('T')[0], startTime: '08:00', endTime: '20:00', venue: 'Lab Block', description: '24-hour hackathon — register now!' },
  ];
}
