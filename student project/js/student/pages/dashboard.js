/* ====== DASHBOARD JS ====== */

function renderDashboard() {
  const profile = DB.get('profile', {});
  const timetable = DB.get('timetable', getDefaultTimetable());
  const attendance = DB.get('attendance', getDefaultAttendance());
  const todos = DB.get('todos', getDefaultTodos());
  const exams = DB.get('exams', getDefaultExams());
  const progress = DB.get('study_progress', getDefaultDashboardProgress());
  const streak = DB.get('streak', 5);
  const mood = App.currentMood;

  const today = getTodayName();
  const todayClasses = timetable[today] || [];
  const now = new Date();
  const currentHour = now.getHours() + now.getMinutes() / 60;

  // Find current and next class
  let currentClass = null, nextClass = null;
  for (const cls of todayClasses) {
    const [h, m] = cls.time.split(':').map(Number);
    const clsTime = h + m / 60;
    if (clsTime <= currentHour && currentHour < clsTime + 1) currentClass = cls;
    else if (clsTime > currentHour && !nextClass) nextClass = cls;
  }

  const pendingTodos = todos.filter(t => !t.done).slice(0, 5);
  const warningAtt = attendance.filter(a => (a.attended / a.total * 100) < 75);

  const moodAdvice = {
    Tired: 'Light revision only today 😴',
    Normal: 'Follow your full schedule 😊',
    Focused: 'Perfect time for hard topics! 🎯',
    Stressed: 'Start with easy tasks first 😰'
  };

  document.getElementById('page-dashboard').innerHTML = `
    <div class="dashboard-grid">
      <!-- Welcome Banner -->
      <div class="welcome-banner">
        <div class="welcome-text">
          <h2>Good ${getTimeGreeting()}, ${profile.name || 'Student'}! 👋</h2>
          <p>${new Date().toLocaleDateString('en-IN', {weekday:'long',day:'numeric',month:'long',year:'numeric'})}</p>
          ${warningAtt.length ? `<p style="color:var(--danger);font-size:0.82rem;margin-top:6px">⚠️ Low attendance in ${warningAtt.map(a=>a.subject).join(', ')}</p>` : ''}
        </div>
        <div class="mood-advice">${mood.emoji} ${moodAdvice[mood.label] || ''}</div>
      </div>

      ${nextClass ? `
      <!-- Next Class -->
      <div class="next-class-banner">
        <div class="next-class-icon">🏫</div>
        <div class="next-class-info">
          <h3>Next: ${nextClass.subject}</h3>
          <p>${nextClass.teacher || ''} · Room ${nextClass.room || 'TBD'} · ${nextClass.time}</p>
        </div>
        <div class="next-class-timer">${nextClass.time}</div>
      </div>
      ` : ''}

      <!-- Stats Row -->
      <div class="stat-card">
        <div class="stat-icon purple">📚</div>
        <div class="stat-info">
          <div class="stat-value">${todayClasses.length}</div>
          <div class="stat-label">Classes Today</div>
          <div class="stat-change up">↑ On schedule</div>
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon amber">📝</div>
        <div class="stat-info">
          <div class="stat-value">${todos.filter(t=>!t.done).length}</div>
          <div class="stat-label">Pending Tasks</div>
          ${todos.filter(t=>!t.done&&t.priority==='high').length ? `<div class="stat-change down">⚠ ${todos.filter(t=>!t.done&&t.priority==='high').length} high priority</div>` : '<div class="stat-change up">✓ On track</div>'}
        </div>
      </div>
      <div class="stat-card">
        <div class="stat-icon green">✅</div>
        <div class="stat-info">
          <div class="stat-value">${getAvgAttendance(attendance)}%</div>
          <div class="stat-label">Avg Attendance</div>
          <div class="stat-change ${getAvgAttendance(attendance) >= 75 ? 'up' : 'down'}">${getAvgAttendance(attendance) >= 75 ? '✓ Safe' : '⚠ Below 75%'}</div>
        </div>
      </div>

      <!-- Today Classes -->
      <div class="card today-classes">
        <div class="section-title">📅 Today's Classes — ${today}</div>
        ${todayClasses.length ? todayClasses.map((cls, i) => `
          <div class="class-item ${currentClass && currentClass.subject === cls.subject ? 'current' : ''}">
            <span class="class-time">${cls.time}</span>
            <div class="class-dot" style="background:${subjectColor(i)}"></div>
            <div class="class-info">
              <h4>${cls.subject}</h4>
              <p>${cls.teacher || 'Teacher TBD'} · Room ${cls.room || 'TBD'}</p>
            </div>
          </div>
        `).join('') : `<div class="empty-state"><div class="empty-icon">🎉</div><h3>No classes today!</h3><p>Enjoy your free day or use it for self-study</p></div>`}
      </div>

      <!-- Exam Countdown -->
      <div class="card exam-countdown">
        <div class="section-title">⏳ Exam Countdown</div>
        <div class="countdown-items">
          ${exams.map(ex => {
            const days = daysLeft(ex.date);
            return `<div class="countdown-item">
              <div class="countdown-item-left">
                <span>${ex.name}</span>
                <span>${ex.subject}</span>
              </div>
              <div class="countdown-days ${days <= 3 ? 'urgent' : days <= 7 ? 'soon' : ''}">${days !== null ? days+'d' : '—'}</div>
            </div>`;
          }).join('')}
          ${!exams.length ? '<p style="color:var(--text-muted);font-size:0.85rem">No exams scheduled. <a href="#" onclick="showPage(\'exams\')" style="color:var(--primary)">Add exam →</a></p>' : ''}
        </div>
      </div>

      <!-- Attendance Overview -->
      <div class="card attendance-widget">
        <div class="section-title">📊 Attendance</div>
        <div class="attendance-list">
          ${attendance.slice(0, 4).map(a => {
            const pct = Math.round(a.attended / a.total * 100);
            return `<div class="att-item">
              <div class="att-header">
                <span>${a.subject}</span>
                <span class="att-pct ${pct < 65 ? 'danger' : pct < 75 ? 'warning' : 'good'}">${pct}%</span>
              </div>
              <div class="progress-bar">
                <div class="progress-fill ${pct < 65 ? 'danger' : pct < 75 ? 'warning' : ''}" style="width:${pct}%"></div>
              </div>
            </div>`;
          }).join('')}
        </div>
        <button class="btn btn-secondary btn-sm" style="margin-top:12px;width:100%" onclick="showPage('attendance')">View All →</button>
      </div>

      <!-- To-Do Widget -->
      <div class="card todo-widget">
        <div class="section-title" style="justify-content:space-between">
          <span>☑️ Today's Tasks</span>
          <button class="btn btn-sm btn-primary" onclick="showPage('todo')">View All</button>
        </div>
        ${pendingTodos.map(t => `
          <div class="todo-quick-item">
            <div class="todo-check ${t.done ? 'done' : ''}" onclick="toggleTodoDashboard('${t.id}')"></div>
            <span class="todo-label ${t.done ? 'done' : ''}">${t.text}</span>
            <div class="todo-priority-dot ${t.priority}"></div>
          </div>
        `).join('')}
        ${!pendingTodos.length ? '<div style="color:var(--text-muted);font-size:0.85rem;text-align:center;padding:16px">🎉 All tasks done!</div>' : ''}
      </div>

      <!-- Streak Card -->
      <div class="card streak-card">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px">
          <span class="streak-fire">🔥</span>
          <div>
            <div class="streak-number">${streak}</div>
            <div class="streak-label">Day Study Streak</div>
          </div>
        </div>
        <p style="font-size:0.78rem;color:var(--text-muted)">Keep going! You're on fire!</p>
      </div>

      <!-- Study Progress -->
      <div class="card">
        <div class="section-title">📈 Study Progress</div>
        <div class="progress-items">
          ${progress.map(p => `
            <div class="prog-item">
              <div class="prog-item-header">
                <span>${p.subject}</span>
                <span class="prog-pct">${p.pct}%</span>
              </div>
              <div class="progress-bar">
                <div class="progress-fill ${p.pct >= 70 ? 'success' : p.pct >= 40 ? '' : 'danger'}" style="width:${p.pct}%"></div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>

      <!-- Quick Actions -->
      <div class="card quick-actions">
        <div class="section-title">⚡ Quick Actions</div>
        <div class="qa-grid">
          ${[
            ['📅','Add Class','timetable'],['📝','New Task','todo'],['📊','Mark Attendance','attendance'],
            ['📁','Upload Notes','notes'],['🏋','Gym Log','gym'],['🎉','Add Event','events'],
            ['💸','Log Expense','expense'],['📖','Add Exam','exams']
          ].map(([icon,label,page]) => `
            <button class="qa-btn" onclick="showPage('${page}')">
              <span class="qa-icon">${icon}</span>
              <span class="qa-label">${label}</span>
            </button>
          `).join('')}
        </div>
      </div>
    </div>
  `;
}

function toggleTodoDashboard(id) {
  const todos = DB.get('todos', []);
  const todo = todos.find(t => t.id === id);
  if (todo) { todo.done = !todo.done; DB.set('todos', todos); renderDashboard(); }
}

function getTimeGreeting() {
  const h = new Date().getHours();
  if (h < 12) return 'Morning';
  if (h < 17) return 'Afternoon';
  return 'Evening';
}
function getAvgAttendance(att) {
  if (!att.length) return 0;
  return Math.round(att.reduce((s,a) => s + a.attended/a.total*100, 0) / att.length);
}
function subjectColor(i) {
  const colors = ['#6C63FF','#3ECFCF','#FF6584','#F59E0B','#22C55E','#EC4899','#8B5CF6','#3B82F6'];
  return colors[i % colors.length];
}

// Default data
function getDefaultTimetable() {
  return {
    Monday: [
      { time: '09:00', subject: 'DBMS', teacher: 'Dr. Sharma', room: '101' },
      { time: '10:00', subject: 'Operating System', teacher: 'Prof. Gupta', room: '102' },
      { time: '11:00', subject: 'Break', teacher: '', room: '' },
      { time: '12:00', subject: 'Computer Networks', teacher: 'Dr. Singh', room: '103' },
      { time: '14:00', subject: 'Software Engineering', teacher: 'Prof. Mehta', room: '104' },
    ],
    Tuesday: [
      { time: '09:00', subject: 'DBMS Lab', teacher: 'Dr. Sharma', room: 'Lab-1' },
      { time: '11:00', subject: 'Theory of Computation', teacher: 'Dr. Rao', room: '105' },
      { time: '13:00', subject: 'Break', teacher: '', room: '' },
      { time: '14:00', subject: 'Computer Networks', teacher: 'Dr. Singh', room: '103' },
    ],
    Wednesday: [
      { time: '09:00', subject: 'Operating System', teacher: 'Prof. Gupta', room: '102' },
      { time: '10:00', subject: 'DBMS', teacher: 'Dr. Sharma', room: '101' },
      { time: '11:00', subject: 'Break', teacher: '', room: '' },
      { time: '12:00', subject: 'Software Engineering', teacher: 'Prof. Mehta', room: '104' },
    ],
    Thursday: [
      { time: '09:00', subject: 'Theory of Computation', teacher: 'Dr. Rao', room: '105' },
      { time: '10:00', subject: 'Computer Networks Lab', teacher: 'Dr. Singh', room: 'Lab-2' },
      { time: '13:00', subject: 'Break', teacher: '', room: '' },
      { time: '14:00', subject: 'DBMS', teacher: 'Dr. Sharma', room: '101' },
    ],
    Friday: [
      { time: '09:00', subject: 'Operating System', teacher: 'Prof. Gupta', room: '102' },
      { time: '10:00', subject: 'Software Engineering', teacher: 'Prof. Mehta', room: '104' },
      { time: '11:00', subject: 'Break', teacher: '', room: '' },
      { time: '12:00', subject: 'Computer Networks', teacher: 'Dr. Singh', room: '103' },
    ],
    Saturday: [
      { time: '09:00', subject: 'Extra Class / Seminar', teacher: 'Various', room: 'Seminar Hall' },
    ],
    Sunday: []
  };
}
function getDefaultAttendance() {
  return [
    { subject: 'DBMS', total: 25, attended: 18 },
    { subject: 'Operating System', total: 24, attended: 20 },
    { subject: 'Computer Networks', total: 22, attended: 17 },
    { subject: 'Software Engineering', total: 20, attended: 16 },
    { subject: 'Theory of Computation', total: 18, attended: 15 },
  ];
}
function getDefaultTodos() {
  return [
    { id: genId(), text: 'Attend CN class at 12 PM', done: false, priority: 'high', category: 'class' },
    { id: genId(), text: 'Complete DBMS assignment', done: false, priority: 'high', category: 'assignment' },
    { id: genId(), text: 'Revise OS Unit 2', done: false, priority: 'medium', category: 'study' },
    { id: genId(), text: 'Gym at 5 PM', done: false, priority: 'low', category: 'gym' },
    { id: genId(), text: 'Group study DBMS at 7 PM', done: false, priority: 'medium', category: 'study' },
  ];
}
function getDefaultExams() {
  const now = new Date();
  const d1 = new Date(now); d1.setDate(d1.getDate() + 12);
  const d2 = new Date(now); d2.setDate(d2.getDate() + 45);
  const d3 = new Date(now); d3.setDate(d3.getDate() + 3);
  return [
    { id: genId(), name: 'MST', subject: 'All Subjects', date: d1.toISOString().split('T')[0] },
    { id: genId(), name: 'Final Exam', subject: 'All Subjects', date: d2.toISOString().split('T')[0] },
    { id: genId(), name: 'Assignment', subject: 'DBMS', date: d3.toISOString().split('T')[0] },
  ];
}
function getDefaultDashboardProgress() {
  return [
    { subject: 'DBMS', pct: 65 },
    { subject: 'Operating System', pct: 40 },
    { subject: 'Computer Networks', pct: 75 },
    { subject: 'Software Engineering', pct: 30 },
  ];
}
