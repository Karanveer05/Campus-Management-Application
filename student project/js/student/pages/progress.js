/* ====== STUDY PROGRESS TRACKER JS ====== */

function renderProgress() {
  const progress = DB.get('progress', getDefaultProgress());
  const profile = DB.get('profile', {});
  const target = parseInt(profile.target || 75);
  const overall = calcOverall(progress.subjects);
  const gpa = calcGPA(overall);

  document.getElementById('page-progress').innerHTML = `
    <div class="page-hero">
      <h1>📈 Study Progress</h1>
      <p>Track your marks, GPA, and academic performance</p>
    </div>
    <div style="padding:0 24px 24px;">
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:16px;margin-bottom:24px;">
        <div class="card" style="text-align:center;padding:20px;">
          <div style="font-size:2rem;font-weight:800;color:var(--primary);">${overall}%</div>
          <div style="font-size:0.8rem;color:var(--text-muted);margin-top:4px;">Overall Score</div>
        </div>
        <div class="card" style="text-align:center;padding:20px;">
          <div style="font-size:2rem;font-weight:800;color:var(--success);">${gpa}</div>
          <div style="font-size:0.8rem;color:var(--text-muted);margin-top:4px;">CGPA (10 pt)</div>
        </div>
        <div class="card" style="text-align:center;padding:20px;">
          <div style="font-size:2rem;font-weight:800;color:${overall>=target?'var(--success)':'var(--danger)'};">${overall>=target?'✅':'⚠️'}</div>
          <div style="font-size:0.8rem;color:var(--text-muted);margin-top:4px;">Target: ${target}%</div>
        </div>
      </div>

      <div class="card" style="margin-bottom:24px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
          <h3 style="font-size:1rem;font-weight:700;">📚 Subject Marks</h3>
          <button class="btn btn-primary" style="padding:8px 16px;font-size:0.85rem;" onclick="openAddSubjectProgress()">+ Update</button>
        </div>
        ${progress.subjects.map((s,i) => {
          const avg = s.marks.length ? Math.round(s.marks.reduce((a,b)=>a+b,0)/s.marks.length) : 0;
          const c = avg>=75?'var(--success)':avg>=50?'var(--warning)':'var(--danger)';
          return `
            <div style="display:flex;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--border-light);">
              <div style="font-size:1.4rem;">${s.icon||'📖'}</div>
              <div style="flex:1;">
                <div style="font-weight:600;font-size:0.9rem;">${s.name}</div>
                <div style="display:flex;align-items:center;gap:8px;margin-top:6px;">
                  <div style="flex:1;background:var(--border-light);border-radius:10px;height:6px;overflow:hidden;">
                    <div style="height:100%;width:${avg}%;background:${c};border-radius:10px;"></div>
                  </div>
                  <span style="font-size:0.8rem;font-weight:700;color:${c};">${avg}%</span>
                </div>
              </div>
              <button onclick="editSubjectProgress(${i})" style="background:none;border:none;cursor:pointer;color:var(--text-muted);">✏️</button>
            </div>`;
        }).join('')}
      </div>

      <div class="card">
        <h3 style="font-size:1rem;font-weight:700;margin-bottom:16px;">📊 Grade Summary</h3>
        <div style="overflow-x:auto;">
          <table style="width:100%;border-collapse:collapse;font-size:0.875rem;">
            <thead>
              <tr style="border-bottom:2px solid var(--border-light);">
                <th style="padding:10px;text-align:left;color:var(--text-muted);">Subject</th>
                <th style="padding:10px;text-align:center;color:var(--text-muted);">T1</th>
                <th style="padding:10px;text-align:center;color:var(--text-muted);">T2</th>
                <th style="padding:10px;text-align:center;color:var(--text-muted);">T3</th>
                <th style="padding:10px;text-align:center;color:var(--text-muted);">Avg</th>
                <th style="padding:10px;text-align:center;color:var(--text-muted);">Grade</th>
              </tr>
            </thead>
            <tbody>
              ${progress.subjects.map(s=>{
                const avg=s.marks.length?Math.round(s.marks.reduce((a,b)=>a+b,0)/s.marks.length):0;
                const grade=getLetterGrade(avg);
                const c=avg>=75?'var(--success)':avg>=50?'var(--warning)':'var(--danger)';
                return `<tr style="border-bottom:1px solid var(--border-light);">
                  <td style="padding:10px;font-weight:600;">${s.name}</td>
                  <td style="padding:10px;text-align:center;">${s.marks[0]!==undefined?s.marks[0]+'%':'-'}</td>
                  <td style="padding:10px;text-align:center;">${s.marks[1]!==undefined?s.marks[1]+'%':'-'}</td>
                  <td style="padding:10px;text-align:center;">${s.marks[2]!==undefined?s.marks[2]+'%':'-'}</td>
                  <td style="padding:10px;text-align:center;font-weight:700;color:${c};">${avg||'-'}%</td>
                  <td style="padding:10px;text-align:center;"><span style="background:${avg>=75?'rgba(16,185,129,0.15)':avg>=50?'rgba(245,158,11,0.15)':'rgba(239,68,68,0.15)'};color:${c};padding:3px 10px;border-radius:12px;font-weight:700;">${grade}</span></td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

function calcOverall(subjects) {
  const w = subjects.filter(s=>s.marks.length>0);
  if (!w.length) return 0;
  return Math.round(w.reduce((sum,s)=>sum+(s.marks.reduce((a,b)=>a+b,0)/s.marks.length),0)/w.length);
}

function calcGPA(pct) {
  if (pct>=90) return '10.0';
  if (pct>=80) return '9.0';
  if (pct>=70) return '8.0';
  if (pct>=60) return '7.0';
  if (pct>=50) return '6.0';
  return '5.0';
}

function getLetterGrade(pct) {
  if (pct>=90) return 'O';
  if (pct>=80) return 'A+';
  if (pct>=70) return 'A';
  if (pct>=60) return 'B+';
  if (pct>=50) return 'B';
  return pct>0?'C':'-';
}

function openAddSubjectProgress() {
  const progress = DB.get('progress', getDefaultProgress());
  openModal(`
    <h3 style="margin-bottom:16px;">📝 Update Subject Marks</h3>
    <div class="input-group">
      <label>Select Subject</label>
      <select id="prog-subj-sel">
        ${progress.subjects.map((s,i)=>`<option value="${i}">${s.name}</option>`).join('')}
      </select>
    </div>
    <div class="input-group"><label>Test 1 (%)</label><input type="number" id="prog-t1" min="0" max="100" placeholder="e.g. 78"/></div>
    <div class="input-group"><label>Test 2 (%)</label><input type="number" id="prog-t2" min="0" max="100" placeholder="e.g. 82"/></div>
    <div class="input-group"><label>Test 3 (%)</label><input type="number" id="prog-t3" min="0" max="100" placeholder="e.g. 85"/></div>
    <div style="display:flex;gap:12px;margin-top:16px;">
      <button class="btn btn-primary" style="flex:1;" onclick="saveProgressMarks()">Save</button>
      <button class="btn" style="flex:1;" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

function editSubjectProgress(i) {
  const progress = DB.get('progress', getDefaultProgress());
  const s = progress.subjects[i];
  openModal(`
    <h3 style="margin-bottom:16px;">✏️ ${s.name}</h3>
    <div class="input-group"><label>Test 1 (%)</label><input type="number" id="prog-t1" value="${s.marks[0]||''}" min="0" max="100"/></div>
    <div class="input-group"><label>Test 2 (%)</label><input type="number" id="prog-t2" value="${s.marks[1]||''}" min="0" max="100"/></div>
    <div class="input-group"><label>Test 3 (%)</label><input type="number" id="prog-t3" value="${s.marks[2]||''}" min="0" max="100"/></div>
    <input type="hidden" id="prog-subj-sel" value="${i}"/>
    <div style="display:flex;gap:12px;margin-top:16px;">
      <button class="btn btn-primary" style="flex:1;" onclick="saveProgressMarks()">Update</button>
      <button class="btn" style="flex:1;" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

function saveProgressMarks() {
  const i = parseInt(document.getElementById('prog-subj-sel').value);
  const t1 = document.getElementById('prog-t1').value;
  const t2 = document.getElementById('prog-t2').value;
  const t3 = document.getElementById('prog-t3').value;
  const progress = DB.get('progress', getDefaultProgress());
  const marks = [];
  if (t1!=='') marks.push(parseInt(t1));
  if (t2!=='') marks.push(parseInt(t2));
  if (t3!=='') marks.push(parseInt(t3));
  progress.subjects[i].marks = marks;
  DB.set('progress', progress);
  closeModal();
  renderProgress();
  showToast('Marks updated!', 'success');
}

function getDefaultProgress() {
  return {
    subjects: [
      { name: 'Mathematics', icon: '📐', marks: [72, 78] },
      { name: 'Physics', icon: '⚡', marks: [65, 70, 68] },
      { name: 'Chemistry', icon: '🧪', marks: [80] },
      { name: 'Programming', icon: '💻', marks: [90, 88, 92] },
      { name: 'English', icon: '📝', marks: [75, 80] },
    ]
  };
}
