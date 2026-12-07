/* ====== GYM PLANNER JS ====== */

function renderGym() {
  const gym = DB.get('gym', getDefaultGym());
  const days = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];

  document.getElementById('page-gym').innerHTML = `
    <div class="page-hero">
      <h1>🏋️ Gym Planner</h1>
      <p>Schedule your workouts and let the app adjust your study time automatically</p>
    </div>
    <div class="page-body">
      <!-- Gym Settings -->
      <div class="card" style="margin-bottom:20px">
        <div class="section-title">⚙️ Gym Settings</div>
        <div class="form-row" style="margin-bottom:14px">
          <div class="input-group">
            <label>Gym Time</label>
            <input type="time" id="gym-time" value="${gym.time}" onchange="updateGymSetting()"/>
          </div>
          <div class="input-group">
            <label>Duration (minutes)</label>
            <input type="number" id="gym-dur" value="${gym.duration}" min="20" max="180" onchange="updateGymSetting()"/>
          </div>
        </div>
        <div class="input-group">
          <label>Gym Days</label>
          <div class="chip-group" style="margin-top:6px">
            ${days.map(d => `<button class="chip ${gym.days.includes(d) ? 'active' : ''}" onclick="toggleGymDay('${d}')">${d.slice(0,3)}</button>`).join('')}
          </div>
        </div>
      </div>

      <!-- Weekly View -->
      <div class="section-title">📅 Weekly Gym Schedule</div>
      <div class="grid-2" style="margin-bottom:24px">
        ${days.map(d => {
          const isGym = gym.days.includes(d);
          return `
          <div class="gym-day-card ${isGym ? 'active' : 'rest'}">
            <div class="gym-day-icon">${isGym ? '💪' : '😴'}</div>
            <div class="gym-day-info">
              <h4>${d}</h4>
              <p>${isGym ? `${gym.time} · ${gym.duration} min workout` : 'Rest Day'}</p>
            </div>
            ${isGym ? `<span class="badge badge-success">GYM</span>` : `<span class="badge badge-secondary">REST</span>`}
          </div>`;
        }).join('')}
      </div>

      <!-- Workout Log -->
      <div class="section-title">📋 Workout Log</div>
      <div style="display:flex;gap:10px;margin-bottom:14px">
        <button class="btn btn-primary btn-sm" onclick="openLogWorkoutModal()">+ Log Workout</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:8px">
        ${(DB.get('workout_log', getDefaultWorkouts())).map((w, i) => `
          <div class="card" style="padding:14px;display:flex;align-items:center;gap:14px">
            <div style="font-size:1.5rem">${w.type === 'Cardio' ? '🏃' : w.type === 'Yoga' ? '🧘' : '🏋️'}</div>
            <div style="flex:1">
              <div style="font-weight:700">${w.type}</div>
              <div style="font-size:0.78rem;color:var(--text-muted)">${w.date} · ${w.duration} min · ${w.calories} cal</div>
              ${w.notes ? `<div style="font-size:0.75rem;color:var(--text-muted);margin-top:2px">${w.notes}</div>` : ''}
            </div>
            <button class="icon-btn danger" onclick="deleteWorkout(${i})">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
            </button>
          </div>
        `).join('')}
      </div>

      <!-- Study adjustment info -->
      <div class="card" style="margin-top:20px;background:rgba(34,197,94,0.08);border-color:rgba(34,197,94,0.2)">
        <div style="font-size:1rem;font-weight:700;margin-bottom:8px">🧠 Smart Schedule Adjustment</div>
        <p style="font-size:0.85rem;color:var(--text-secondary)">On gym days, your study sessions are automatically moved to after gym time. 
        Evening study (${gym.time} + ${gym.duration} min break) = smart scheduling!</p>
        <div style="margin-top:12px;display:flex;flex-direction:column;gap:6px;font-size:0.82rem">
          <div>🏋️ <strong>${gym.time}</strong> — Gym workout (${gym.duration} min)</div>
          <div>🚿 <strong>${addMinutes(gym.time, gym.duration)}</strong> — Freshen up (30 min)</div>
          <div>📖 <strong>${addMinutes(gym.time, gym.duration + 30)}</strong> — Study session begins</div>
        </div>
      </div>
    </div>`;
}

function addMinutes(timeStr, minutes) {
  const [h, m] = timeStr.split(':').map(Number);
  const total = h * 60 + m + minutes;
  return `${String(Math.floor(total/60)%24).padStart(2,'0')}:${String(total%60).padStart(2,'0')}`;
}

function toggleGymDay(day) {
  const gym = DB.get('gym', getDefaultGym());
  const idx = gym.days.indexOf(day);
  if (idx >= 0) gym.days.splice(idx, 1);
  else gym.days.push(day);
  DB.set('gym', gym);
  renderGym();
}

function updateGymSetting() {
  const gym = DB.get('gym', getDefaultGym());
  gym.time = document.getElementById('gym-time').value;
  gym.duration = parseInt(document.getElementById('gym-dur').value) || 60;
  DB.set('gym', gym);
  showToast('Gym settings updated!', 'success');
}

function openLogWorkoutModal() {
  openModal(`
    <div class="modal-title">💪 Log Workout</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="form-row">
        <div class="input-group"><label>Type</label>
          <select id="wt-type">
            <option>Strength Training</option><option>Cardio</option>
            <option>Yoga</option><option>HIIT</option><option>Mixed</option>
          </select>
        </div>
        <div class="input-group"><label>Date</label>
          <input type="date" id="wt-date" value="${new Date().toISOString().split('T')[0]}"/>
        </div>
      </div>
      <div class="form-row">
        <div class="input-group"><label>Duration (min)</label>
          <input type="number" id="wt-dur" value="60" min="1"/>
        </div>
        <div class="input-group"><label>Calories Burned</label>
          <input type="number" id="wt-cal" value="300" min="0"/>
        </div>
      </div>
      <div class="input-group"><label>Notes</label>
        <input type="text" id="wt-notes" placeholder="e.g. Chest & Back day"/>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveWorkout()">Log It</button>
    </div>`);
}

function saveWorkout() {
  const log = DB.get('workout_log', getDefaultWorkouts());
  log.unshift({
    type: document.getElementById('wt-type').value,
    date: formatDate(document.getElementById('wt-date').value),
    duration: document.getElementById('wt-dur').value,
    calories: document.getElementById('wt-cal').value,
    notes: document.getElementById('wt-notes').value,
  });
  DB.set('workout_log', log);
  closeModal(); showToast('Workout logged! 💪', 'success'); renderGym();
}

function deleteWorkout(i) {
  const log = DB.get('workout_log', getDefaultWorkouts());
  log.splice(i, 1);
  DB.set('workout_log', log); renderGym();
}

function getDefaultGym() {
  return { days: ['Monday','Wednesday','Friday'], time: '17:00', duration: 60 };
}

function getDefaultWorkouts() {
  return [
    { type: 'Strength Training', date: '06 May 2026', duration: 65, calories: 380, notes: 'Chest & Biceps' },
    { type: 'Cardio', date: '04 May 2026', duration: 45, calories: 300, notes: '5km run' },
    { type: 'Mixed', date: '02 May 2026', duration: 60, calories: 350, notes: 'Back & Legs' },
  ];
}
