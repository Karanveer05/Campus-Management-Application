/* ====== TO-DO LIST JS ====== */

function renderTodo() {
  const todos = DB.get('todos', getDefaultTodos());
  const categories = ['all', 'class', 'study', 'assignment', 'gym', 'event', 'personal'];
  const activeCat = DB.get('todo_cat', 'all');
  const filtered = activeCat === 'all' ? todos : todos.filter(t => t.category === activeCat);
  const pending = filtered.filter(t => !t.done);
  const done = filtered.filter(t => t.done);

  document.getElementById('page-todo').innerHTML = `
    <div class="page-hero">
      <h1>☑️ Daily To-Do List</h1>
      <p>Smart task manager with priority system and missed task rescheduler</p>
    </div>
    <div class="page-body">
      <div style="display:flex;gap:10px;margin-bottom:16px;flex-wrap:wrap">
        <button class="btn btn-primary btn-sm" onclick="openAddTodoModal()">+ Add Task</button>
        <button class="btn btn-secondary btn-sm" onclick="clearDoneTasks()">🗑 Clear Done</button>
        <button class="btn btn-secondary btn-sm" onclick="autoScheduleMissed()">⚡ Auto-Reschedule</button>
      </div>

      <!-- Category filter -->
      <div class="chip-group" style="margin-bottom:16px">
        ${categories.map(c => `<button class="chip ${activeCat === c ? 'active' : ''}" onclick="filterTodo('${c}')">${getCatIcon(c)} ${c.charAt(0).toUpperCase()+c.slice(1)}</button>`).join('')}
      </div>

      <!-- Priority legend -->
      <div style="display:flex;gap:12px;margin-bottom:16px;font-size:0.78rem;flex-wrap:wrap">
        <span><span style="color:var(--danger)">●</span> High Priority</span>
        <span><span style="color:var(--warning)">●</span> Medium Priority</span>
        <span><span style="color:var(--success)">●</span> Low Priority</span>
        <span style="margin-left:auto;color:var(--text-muted)">${done.length}/${filtered.length} done</span>
      </div>

      <!-- Progress bar -->
      <div class="progress-bar" style="margin-bottom:20px;height:6px">
        <div class="progress-fill success" style="width:${filtered.length ? Math.round(done.length/filtered.length*100) : 0}%"></div>
      </div>

      <!-- Pending tasks -->
      <div class="section-title">⏳ Pending (${pending.length})</div>
      <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:20px">
        ${pending.sort((a,b) => {const p={high:0,medium:1,low:2}; return p[a.priority]-p[b.priority];}).map(t => renderTodoItem(t, todos.indexOf(t))).join('')}
        ${!pending.length ? '<div class="empty-state" style="padding:24px"><div class="empty-icon">🎉</div><h3>All tasks done!</h3></div>' : ''}
      </div>

      <!-- Done tasks -->
      ${done.length ? `
        <div class="section-title">✅ Completed (${done.length})</div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${done.map(t => renderTodoItem(t, todos.indexOf(t))).join('')}
        </div>` : ''}
    </div>`;
}

function renderTodoItem(t, i) {
  return `
    <div class="todo-item ${t.done ? 'completed' : ''}">
      <button class="todo-checkbox ${t.done ? 'checked' : ''}" onclick="toggleTodo(${i})">
        ${t.done ? `<svg width="12" height="12" viewBox="0 0 24 24" fill="none"><path d="M5 13l4 4L19 7" stroke="white" stroke-width="3" stroke-linecap="round"/></svg>` : ''}
      </button>
      <div style="flex:1">
        <div class="todo-text ${t.done ? 'done' : ''}">${t.text}</div>
        <div style="font-size:0.72rem;color:var(--text-muted);margin-top:2px">${getCatIcon(t.category)} ${t.category}${t.time ? ' · ' + t.time : ''}</div>
      </div>
      <div class="todo-meta">
        <div class="todo-priority-dot ${t.priority}" title="${t.priority} priority"></div>
      </div>
      <div class="todo-actions">
        ${!t.done ? `<button class="icon-btn" onclick="markMissed(${i})" title="Mark as missed">⚠️</button>` : ''}
        <button class="icon-btn danger" onclick="deleteTodo(${i})">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
        </button>
      </div>
    </div>`;
}

function getCatIcon(cat) {
  const icons = { all:'📋', class:'📚', study:'📖', assignment:'📄', gym:'🏋️', event:'🎉', personal:'👤' };
  return icons[cat] || '📌';
}

function filterTodo(cat) {
  DB.set('todo_cat', cat);
  renderTodo();
}

function toggleTodo(i) {
  const todos = DB.get('todos', getDefaultTodos());
  todos[i].done = !todos[i].done;
  if (todos[i].done) {
    const streak = DB.get('streak', 0);
    DB.set('streak', streak + 0.1);
    showToast('Task completed! 🎉', 'success');
  }
  DB.set('todos', todos);
  renderTodo();
}

function deleteTodo(i) {
  const todos = DB.get('todos', getDefaultTodos());
  todos.splice(i, 1);
  DB.set('todos', todos);
  renderTodo();
}

function markMissed(i) {
  const todos = DB.get('todos', getDefaultTodos());
  todos[i].missed = true;
  DB.set('todos', todos);
  showToast(`Task "${todos[i].text}" marked missed. Will reschedule to next free slot.`, 'warning', 4000);
  renderTodo();
}

function autoScheduleMissed() {
  const todos = DB.get('todos', getDefaultTodos());
  const missed = todos.filter(t => t.missed && !t.done);
  if (!missed.length) { showToast('No missed tasks to reschedule!', 'info'); return; }
  missed.forEach(t => { t.missed = false; t.rescheduled = true; });
  DB.set('todos', todos);
  showToast(`${missed.length} task(s) rescheduled to next free slot!`, 'success');
  renderTodo();
}

function clearDoneTasks() {
  const todos = DB.get('todos', getDefaultTodos()).filter(t => !t.done);
  DB.set('todos', todos);
  showToast('Completed tasks cleared', 'info');
  renderTodo();
}

function openAddTodoModal() {
  openModal(`
    <div class="modal-title">➕ Add Task</div>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div class="input-group"><label>Task *</label>
        <input type="text" id="todo-text" placeholder="e.g. Complete DBMS assignment"/>
      </div>
      <div class="form-row">
        <div class="input-group"><label>Priority</label>
          <select id="todo-priority">
            <option value="high">🔴 High</option>
            <option value="medium" selected>🟡 Medium</option>
            <option value="low">🟢 Low</option>
          </select>
        </div>
        <div class="input-group"><label>Category</label>
          <select id="todo-cat">
            <option value="study">📖 Study</option>
            <option value="class">📚 Class</option>
            <option value="assignment">📄 Assignment</option>
            <option value="gym">🏋️ Gym</option>
            <option value="event">🎉 Event</option>
            <option value="personal">👤 Personal</option>
          </select>
        </div>
      </div>
      <div class="input-group"><label>Time (optional)</label>
        <input type="time" id="todo-time"/>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveTodo()">Add Task</button>
    </div>`);
}

function saveTodo() {
  const text = document.getElementById('todo-text').value.trim();
  if (!text) { showToast('Enter task text', 'error'); return; }
  const todos = DB.get('todos', getDefaultTodos());
  todos.push({
    id: genId(), text,
    priority: document.getElementById('todo-priority').value,
    category: document.getElementById('todo-cat').value,
    time: document.getElementById('todo-time').value,
    done: false, missed: false
  });
  DB.set('todos', todos);
  closeModal(); showToast('Task added!', 'success'); renderTodo();
}
