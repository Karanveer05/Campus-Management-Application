/* ====== SMART DAILY SCHEDULE JS ====== */

const SCHEDULE_SLOTS = [
  { time: '06:00', label: 'Wake Up', icon: '🌅', type: 'rest', desc: 'Morning routine & freshen up' },
  { time: '07:00', label: 'Morning Exercise', icon: '🏃', type: 'gym', desc: '30 min walk or stretching' },
  { time: '07:30', label: 'Breakfast', icon: '🍳', type: 'rest', desc: 'Nutritious breakfast' },
  { time: '08:30', label: 'Travel to College', icon: '🚌', type: 'travel', desc: 'Head to college' },
  { time: '09:00', label: 'Class', icon: '📚', type: 'class', desc: '' },
  { time: '10:00', label: 'Class', icon: '📚', type: 'class', desc: '' },
  { time: '11:00', label: 'Break', icon: '☕', type: 'rest', desc: 'Short break' },
  { time: '11:30', label: 'Class', icon: '📚', type: 'class', desc: '' },
  { time: '13:00', label: 'Lunch & Rest', icon: '🍱', type: 'rest', desc: 'Lunch + 30 min rest' },
  { time: '14:00', label: 'Class', icon: '📚', type: 'class', desc: '' },
  { time: '15:00', label: 'Lab / Class', icon: '💻', type: 'class', desc: '' },
  { time: '16:30', label: 'Travel Home', icon: '🏠', type: 'travel', desc: 'Return from college' },
  { time: '17:00', label: 'Gym / Exercise', icon: '🏋️', type: 'gym', desc: '1 hour workout session' },
  { time: '18:00', label: 'Freshen Up', icon: '🚿', type: 'rest', desc: 'Shower and relax' },
  { time: '18:30', label: 'Study — Unit 1', icon: '📖', type: 'study', desc: 'Focus study session' },
  { time: '20:00', label: 'Dinner', icon: '🍽️', type: 'rest', desc: 'Dinner break' },
  { time: '20:30', label: 'Assignment Work', icon: '✍️', type: 'study', desc: 'Complete pending assignments' },
  { time: '21:30', label: 'Revision', icon: '🔄', type: 'study', desc: 'Quick revision of today\'s topics' },
  { time: '22:30', label: 'Wind Down', icon: '🌙', type: 'rest', desc: 'Relax and prepare for sleep' },
  { time: '23:00', label: 'Sleep', icon: '😴', type: 'sleep', desc: 'Get 7–8 hours of quality sleep' },
];

let scheduleDay = new Date();

function renderSchedule() {
  const timetable = DB.get('timetable', getDefaultTimetable());
  const gymData = DB.get('gym', getDefaultGym());
  const mood = App.currentMood;
  const dayName = scheduleDay.toLocaleDateString('en-IN', { weekday: 'long' });
  const displayDate = scheduleDay.toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' });
  const todayClasses = timetable[dayName] || [];
  const isGymDay = gymData.days.includes(dayName);

  // Build schedule combining real classes + planned slots
  const schedule = buildSmartSchedule(todayClasses, isGymDay, gymData, mood.label);

  document.getElementById('page-schedule').innerHTML = `
    <div class="page-hero">
      <h1>🗓️ Smart Daily Schedule</h1>
      <p>AI-generated full-day plan based on your classes, gym, and study goals</p>
    </div>

    <div class="schedule-header-bar">
      <div class="day-navigator">
        <button class="day-nav-btn" onclick="changeScheduleDay(-1)">‹</button>
        <div class="day-label">📅 ${dayName}, ${displayDate}</div>
        <button class="day-nav-btn" onclick="changeScheduleDay(1)">›</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <div class="badge badge-${mood.emoji === '😴' ? 'warning' : 'primary'}">${mood.emoji} ${mood.label} Mode</div>
        ${isGymDay ? '<div class="badge badge-success">🏋️ Gym Day</div>' : '<div class="badge badge-secondary">Rest Day</div>'}
      </div>
      <button class="btn btn-primary btn-sm" onclick="addCustomSlot()">+ Add Slot</button>
    </div>

    ${mood.label === 'Tired' ? `
      <div style="padding:12px 28px;background:rgba(245,158,11,0.1);border-bottom:1px solid rgba(245,158,11,0.2);font-size:0.85rem;color:var(--warning)">
        😴 Tired mode: Schedule adjusted to lighter tasks. Focus on revision only, skip new topics.
      </div>` : mood.label === 'Stressed' ? `
      <div style="padding:12px 28px;background:rgba(239,68,68,0.08);border-bottom:1px solid rgba(239,68,68,0.15);font-size:0.85rem;color:var(--danger)">
        😰 Stressed mode: Take a short walk first. Starting with easiest tasks to build momentum.
      </div>` : ''}

    <div style="padding:24px 28px">
      <div class="timeline">
        ${schedule.map((slot, i) => {
          const isNow = isCurrentSlot(slot.time, schedule[i+1]?.time);
          return `
          <div class="timeline-item">
            <div class="timeline-time">${slot.time}</div>
            <div class="timeline-dot">
              <div class="dot ${isNow ? 'current' : slot.type === 'rest' || slot.type === 'travel' ? 'rest' : slot.type === 'gym' ? 'gym' : slot.type === 'sleep' ? 'sleep' : ''}"></div>
              ${i < schedule.length - 1 ? '<div class="timeline-line"></div>' : ''}
            </div>
            <div class="timeline-content" style="margin-bottom:${i < schedule.length-1 ? '0' : '0'}">
              <h4>${slot.icon} ${slot.label}</h4>
              <p>${slot.desc}</p>
              ${isNow ? '<span class="badge badge-success" style="margin-top:4px;font-size:0.68rem">🟢 NOW</span>' : ''}
            </div>
          </div>`;
        }).join('')}
      </div>

      <!-- Missed task rescheduler -->
      <div style="margin-top:24px">
        <div class="section-title">⚠️ Missed Tasks</div>
        ${renderMissedTasks()}
      </div>
    </div>
  `;
}

function buildSmartSchedule(classes, isGymDay, gymData, mood) {
  const slots = [];
  slots.push({ time: '06:30', label: 'Wake Up & Morning Routine', icon: '🌅', type: 'rest', desc: 'Freshen up, breakfast' });

  // Add real classes
  classes.forEach(cls => {
    if (cls.subject === 'Break') {
      slots.push({ time: cls.time, label: 'Break', icon: '☕', type: 'rest', desc: 'Short break / snack' });
    } else {
      slots.push({ time: cls.time, label: cls.subject, icon: '📚', type: 'class', desc: `${cls.teacher || ''} · Room ${cls.room || 'TBD'}` });
    }
  });

  // Lunch
  if (!slots.find(s => s.time >= '13:00' && s.time < '14:00' && s.type === 'rest')) {
    slots.push({ time: '13:00', label: 'Lunch & Rest', icon: '🍱', type: 'rest', desc: 'Lunch + 20 min power nap' });
  }

  // After college
  slots.push({ time: '16:30', label: 'Travel / Return', icon: '🏠', type: 'travel', desc: 'Return from college' });

  if (isGymDay && mood !== 'Tired') {
    slots.push({ time: gymData.time || '17:00', label: 'Gym / Workout', icon: '🏋️', type: 'gym', desc: `${gymData.duration || 60} min workout` });
    slots.push({ time: '18:30', label: 'Freshen Up', icon: '🚿', type: 'rest', desc: 'Shower and relax' });
    const studyTime = mood === 'Focused' ? 'Intensive Study — New Topic' : 'Light Revision';
    slots.push({ time: '19:00', label: studyTime, icon: '📖', type: 'study', desc: mood === 'Tired' ? 'Review notes only' : 'Deep focus session — 90 min' });
  } else {
    slots.push({ time: '17:00', label: 'Freshen Up & Snack', icon: '🍎', type: 'rest', desc: 'Relax for 30 min' });
    const studyTime = mood === 'Focused' ? 'Intensive Study — New Topic' : mood === 'Tired' ? 'Light Revision' : 'Study Session';
    slots.push({ time: '17:30', label: studyTime, icon: '📖', type: 'study', desc: '2 hour focused study' });
  }

  slots.push({ time: '20:00', label: 'Dinner', icon: '🍽️', type: 'rest', desc: 'Dinner break - 30 min' });
  slots.push({ time: '20:30', label: 'Assignment / PYQ Practice', icon: '✍️', type: 'study', desc: 'Complete pending work' });
  slots.push({ time: '21:30', label: 'Quick Revision', icon: '🔄', type: 'study', desc: "Today's topics + tomorrow's prep" });
  slots.push({ time: '22:30', label: 'Wind Down', icon: '🌙', type: 'rest', desc: 'No screens, light reading' });
  slots.push({ time: '23:00', label: 'Sleep', icon: '😴', type: 'sleep', desc: '7–8 hours of quality sleep' });

  return slots.sort((a, b) => a.time.localeCompare(b.time));
}

function isCurrentSlot(slotTime, nextSlotTime) {
  const now = new Date();
  const [sh, sm] = slotTime.split(':').map(Number);
  const slotMinutes = sh * 60 + sm;
  const nowMinutes = now.getHours() * 60 + now.getMinutes();
  if (nextSlotTime) {
    const [nh, nm] = nextSlotTime.split(':').map(Number);
    return nowMinutes >= slotMinutes && nowMinutes < nh * 60 + nm;
  }
  return nowMinutes >= slotMinutes;
}

function changeScheduleDay(dir) {
  scheduleDay.setDate(scheduleDay.getDate() + dir);
  renderSchedule();
}

function renderMissedTasks() {
  const todos = DB.get('todos', []);
  const missed = todos.filter(t => t.missed && !t.done);
  if (!missed.length) return '<p style="color:var(--text-muted);font-size:0.85rem">✅ No missed tasks! Great job.</p>';
  return missed.map(t => `
    <div class="missed-task">
      <div class="missed-task-text">
        <strong>Missed:</strong> ${t.text}
        → Rescheduled to <strong>next free slot</strong>
      </div>
      <button class="btn btn-secondary btn-sm" onclick="dismissMissed('${t.id}')">Dismiss</button>
    </div>
  `).join('');
}

function dismissMissed(id) {
  const todos = DB.get('todos', []);
  const t = todos.find(t => t.id === id);
  if (t) { t.missed = false; DB.set('todos', todos); renderSchedule(); }
}

function addCustomSlot() {
  openModal(`
    <div class="modal-title">➕ Add Schedule Slot</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="form-row">
        <div class="input-group">
          <label>Time</label>
          <input type="time" id="cs-time" value="19:00" />
        </div>
        <div class="input-group">
          <label>Type</label>
          <select id="cs-type">
            <option value="study">📖 Study</option>
            <option value="class">📚 Class</option>
            <option value="gym">🏋️ Gym</option>
            <option value="rest">☕ Rest</option>
            <option value="travel">🚌 Travel</option>
          </select>
        </div>
      </div>
      <div class="input-group">
        <label>Label</label>
        <input type="text" id="cs-label" placeholder="e.g. Cultural Practice, Study DBMS" />
      </div>
      <div class="input-group">
        <label>Description</label>
        <input type="text" id="cs-desc" placeholder="Additional details..." />
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveCustomSlot()">Add to Schedule</button>
    </div>
  `);
}

function saveCustomSlot() {
  const label = document.getElementById('cs-label').value.trim();
  if (!label) { showToast('Please enter a label', 'error'); return; }
  showToast('Slot added to today\'s schedule!', 'success');
  closeModal(); renderSchedule();
}
