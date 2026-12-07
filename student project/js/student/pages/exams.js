/* ====== EXAM PLANNER JS ====== */

function renderExams() {
  const exams = DB.get('exams', getDefaultExams());
  document.getElementById('page-exams').innerHTML = `
    <div class="page-hero">
      <h1>📝 Exam Planner</h1>
      <p>Plan your MST, MSE and Final Exam preparation day-by-day</p>
    </div>
    <div class="page-body">
      <div style="display:flex;gap:10px;margin-bottom:20px">
        <button class="btn btn-primary btn-sm" onclick="openAddExamModal()">+ Add Exam</button>
      </div>

      <div class="grid-2">
        ${exams.map((exam, i) => {
          const days = daysLeft(exam.date);
          const plan = generateStudyPlan(exam, days);
          return `
          <div class="exam-card">
            <div class="exam-card-header">
              <div>
                <div style="font-weight:700;font-size:1rem">${exam.name}</div>
                <div style="font-size:0.78rem;color:var(--text-muted)">${exam.subject} · ${formatDate(exam.date)}</div>
              </div>
              <div style="text-align:right">
                <div class="countdown-days ${days !== null && days <= 3 ? 'urgent' : days <= 7 ? 'soon' : ''}" style="font-family:Outfit;font-size:1.8rem;font-weight:800">${days !== null ? days : '—'}</div>
                <div style="font-size:0.7rem;color:var(--text-muted)">days left</div>
              </div>
              <button class="btn btn-danger btn-sm" onclick="deleteExam(${i})">🗑</button>
            </div>
            <div class="exam-card-body">
              <div style="font-weight:600;font-size:0.85rem;margin-bottom:8px">📅 Study Plan</div>
              ${plan.slice(0, 6).map(p => `
                <div class="plan-day">
                  <div class="plan-day-num">D${p.day}</div>
                  <div>
                    <div class="plan-day-task">${p.task}</div>
                    <div class="plan-day-detail">${p.detail}</div>
                  </div>
                </div>
              `).join('')}
            </div>
          </div>`;
        }).join('')}
      </div>

      ${!exams.length ? `<div class="empty-state"><div class="empty-icon">📅</div><h3>No exams scheduled</h3><p>Add your upcoming exams to get a personalized study plan</p><button class="btn btn-primary btn-sm" onclick="openAddExamModal()">Add Exam</button></div>` : ''}

      <!-- Final Exam Long-Term Planner -->
      <div style="margin-top:28px">
        <div class="section-title">🎯 Final Exam Long-Term Strategy</div>
        <div class="card">
          <div class="grid-3" style="margin-bottom:16px">
            ${[
              {icon:'📖',label:'Week 1-2',desc:'Complete all pending units. Focus on weak topics.'},
              {icon:'🔄',label:'Week 3',desc:'Full revision of all subjects. Make notes.'},
              {icon:'📝',label:'Week 4',desc:'PYQ practice, mock tests, important questions.'},
            ].map(s => `
              <div style="padding:14px;background:var(--bg-card2);border-radius:10px;text-align:center">
                <div style="font-size:1.5rem;margin-bottom:6px">${s.icon}</div>
                <div style="font-weight:700;font-size:0.875rem;margin-bottom:4px">${s.label}</div>
                <div style="font-size:0.75rem;color:var(--text-muted)">${s.desc}</div>
              </div>
            `).join('')}
          </div>
          <div style="padding:14px;background:rgba(108,99,255,0.08);border-radius:8px;font-size:0.85rem">
            💡 <strong>Smart Tip:</strong> Spend 60% time on weak subjects, 30% on moderate, 10% on strong subjects.
          </div>
        </div>
      </div>
    </div>`;
}

function generateStudyPlan(exam, days) {
  const syllabus = DB.get('syllabus', getDefaultSyllabus());
  const subj = syllabus.find(s => s.name === exam.subject || exam.subject === 'All Subjects');
  const units = subj ? subj.units : [
    {title:'Unit 1'},{title:'Unit 2'},{title:'Unit 3'},{title:'Unit 4'},{title:'Unit 5'}
  ];
  const plan = [];
  if (!days || days <= 0) {
    return [{ day: '—', task: 'Exam Today!', detail: 'Best of luck! 🍀' }];
  }
  const remaining = Math.min(days, 10);
  units.slice(0, Math.max(1, remaining - 3)).forEach((u, i) => {
    plan.push({ day: i + 1, task: `Study ${u.title}`, detail: 'Read notes, make short summary' });
  });
  if (remaining > 3) plan.push({ day: remaining - 2, task: 'Important Questions', detail: 'Solve PYQs, identify patterns' });
  if (remaining > 2) plan.push({ day: remaining - 1, task: 'Full Revision', detail: 'Quick review of all units' });
  plan.push({ day: remaining, task: 'Mock Test + Rest', detail: 'Solve one full mock, sleep early' });
  return plan;
}

function openAddExamModal() {
  openModal(`
    <div class="modal-title">➕ Add Exam</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="input-group"><label>Exam Name *</label>
        <select id="ex-name">
          <option>MST</option><option>MSE</option><option>Final Exam</option>
          <option>Practical</option><option>Assignment</option><option>Quiz</option>
        </select>
      </div>
      <div class="input-group"><label>Subject</label>
        <input type="text" id="ex-subject" placeholder="e.g. DBMS or All Subjects"/>
      </div>
      <div class="input-group"><label>Exam Date *</label>
        <input type="date" id="ex-date"/>
      </div>
      <div class="input-group"><label>Notes</label>
        <input type="text" id="ex-notes" placeholder="Syllabus coverage, exam details..."/>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveExam()">Add Exam</button>
    </div>`);
}

function saveExam() {
  const name = document.getElementById('ex-name').value;
  const date = document.getElementById('ex-date').value;
  if (!date) { showToast('Please select exam date', 'error'); return; }
  const exams = DB.get('exams', getDefaultExams());
  exams.push({ id: genId(), name, subject: document.getElementById('ex-subject').value || 'All Subjects', date, notes: document.getElementById('ex-notes').value });
  exams.sort((a, b) => new Date(a.date) - new Date(b.date));
  DB.set('exams', exams);
  closeModal(); showToast('Exam added!', 'success');
  addNotification('📝', `${name} exam added — ${daysLeft(date)} days left!`);
  renderExams();
}

function deleteExam(i) {
  const exams = DB.get('exams', getDefaultExams());
  exams.splice(i, 1);
  DB.set('exams', exams); showToast('Exam removed', 'info'); renderExams();
}
