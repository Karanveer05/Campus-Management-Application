/* ====== TO-DO PAGE (both panels): my own tasks, plus (students) today's self study sessions and gym items from their planners ====== */

const TODO_SRC = { task: ['My task', 'info'], study: ['Self study', 'success'], gym: ['Gym', 'danger'], meal: ['Gym · meal', 'warning'], water: ['Gym · water', 'info'], form: ['Form / quiz', 'danger'] };
const TODO_FILTERS = [['all', 'All'], ['task', 'My tasks'], ['study', 'Self study'], ['gym', 'Gym'], ['form', 'Forms']];
const todoGroup = r => r.src === 'meal' || r.src === 'water' ? 'gym' : r.src;

/** The tick of a planner item (study session, gym, meal, water) is saved in that planner. */
function plannerTick(c, day) {
  const [src, ref, goal] = c.dataset.pl.split('|');
  if (src === 'study') return Api.put('/api/selfstudy/blocks/' + ref, { status: c.checked ? 'done' : 'planned' });
  if (src === 'water') return Api.post(`/api/fitness/day/${day}/water`, { glasses: c.checked ? +goal : 0 });
  return Api.post(`/api/fitness/day/${day}/check`, { key: ref, done: c.checked });
}
/** A planner tick updates its own row in place (no page redraw, so the page does not jump to the top); if it cannot be saved the tick goes back. */
function plannerBind(root, day, reload) {
  root.querySelectorAll('[data-pl]').forEach(c => c.onchange = () => act(c, async () => {
    try { await plannerTick(c, day); } catch (e) { c.checked = !c.checked; throw e; }
    c.closest('.todo-row')?.classList.toggle('done', c.checked);
  }));
}
/** Today's study and gym items as rows for the dashboard To-Do panel. */
function plannerList(plan) {
  if (!plan.items.length) return '';
  return `<div class="todo-plan"><h4>Today’s study and gym</h4><div class="todo-list">${plan.items.map(i => `<div class="todo-row ${i.done ? 'done' : ''}">${i.src === 'form' ? '<span class="muted">📝</span>' : `<input type="checkbox" data-pl="${i.src}|${esc(i.ref)}|${i.goal || ''}" ${i.done ? 'checked' : ''} aria-label="Mark done: ${esc(i.title)}">`}
    <div class="todo-main"><strong>${esc(i.title)}</strong><span class="muted">${i.start ? to12h(i.start) + ' · ' : ''}${esc(i.sub || '')}</span></div>${i.src === 'form' ? `<button class="btn btn-secondary btn-sm" onclick="showPage('forms')">Open</button>` : pill(...TODO_SRC[i.src])}</div>`).join('')}</div></div>`;
}

async function renderTodoPage(el) {
  el.innerHTML = '<div class="page-body"><div id="todo-body" class="mt"></div></div>';
  const host = document.getElementById('todo-body');
  loading(host);
  let filter = 'all', table = null;
  const load = async () => {
    let tasks, plan;
    try { [tasks, plan] = await Promise.all([Api.get('/api/todos'), Api.get('/api/todos/planner').catch(() => ({ items: [] }))]); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    const today = plan.day || new Date().toISOString().slice(0, 10);
    const all = [...tasks.map(t => ({ ...t, src: 'task', done: t.status === 'done' })), ...plan.items.map(i => ({ ...i, due_date: today, due_time: i.start, status: i.done ? 'done' : 'todo' }))]
      .sort((a, b) => (a.done - b.done) || (a.due_date || '9999').localeCompare(b.due_date || '9999') || (a.due_time || '99:99').localeCompare(b.due_time || '99:99'));
    const counts = Object.fromEntries(TODO_FILTERS.map(([k]) => [k, all.filter(r => k === 'all' || todoGroup(r) === k).length]));
    const shown = () => all.filter(r => filter === 'all' || todoGroup(r) === filter);
    const cols = [{ label: 'Done', cell: t => t.src === 'form' ? '<span class="muted" title="Fill it to finish it">—</span>' : `<input type="checkbox" ${t.src === 'task' ? `data-tk="${t.id}"` : `data-pl="${t.src}|${esc(t.ref)}|${t.goal || ''}"`} ${t.done ? 'checked' : ''} aria-label="Mark done: ${esc(t.title)}">` },
      { label: 'Task', cell: t => `<span class="${t.done ? 'struck' : ''}"><strong>${esc(t.title)}</strong>${t.compulsory ? ' <span class="chip chip-danger">Compulsory</span>' : ''}${t.sub ? `<br><small class="muted">${esc(t.sub)}</small>` : ''}</span>` },
      { label: 'Type', cell: t => pill(...TODO_SRC[t.src]) },
      { label: 'Due', cell: t => t.src === 'task' ? (t.due_date ? `${fmtD(t.due_date)}${t.due_time ? ' · ' + to12h(t.due_time) : ''}` : '—') : t.src === 'form' ? (t.closes_at ? 'Closes ' + new Date(t.closes_at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : 'No deadline') : (t.start ? `Today · ${to12h(t.start)}${t.end ? ' – ' + to12h(t.end) : ''}` : 'Today') },
      { label: 'Status', cell: t => t.src === 'task' ? `<select class="dt-size" data-st="${t.id}" aria-label="Status">${[['todo', 'Yet to start'], ['inprogress', 'In progress'], ['done', 'Completed']].map(([v, l]) => `<option value="${v}" ${v === t.status ? 'selected' : ''}>${l}</option>`).join('')}</select>` : pill(...(t.done ? TODO_PILL.done : TODO_PILL.todo)) },
      { label: 'Action', cell: t => t.src === 'task' ? `<button class="icon-btn" data-del="${t.id}" aria-label="Delete task">🗑</button>` : `<button class="btn btn-secondary btn-sm" data-open="${t.page}">Open</button>` }];
    const chips = !plan.items.length ? '' : `<span class="todo-chips">${TODO_FILTERS.map(([k, l]) => `<button type="button" class="ss-daychip" data-tf="${k}">${l} <small>${counts[k]}</small></button>`).join('')}</span>`;
    const opts = { title: 'My tasks', searchText: t => `${t.title} ${t.sub || ''} ${TODO_SRC[t.src][0]}`, toolbar: chips + '<button class="btn btn-primary btn-sm todo-add">+ Add task</button>', columns: cols,
      empty: { icon: '✅', title: 'Nothing to do', hint: filter === 'all' ? 'Add a task to get started.' : 'Nothing in this list today.' },
      onRender: root => {
        root.querySelectorAll('[data-tf]').forEach(b => { b.classList.toggle('on', b.dataset.tf === filter); b.onclick = () => { filter = b.dataset.tf; table.refresh(shown()); }; });
        root.querySelectorAll('[data-tk]').forEach(c => c.onchange = () => act(c, async () => { await Api.put('/api/todos/' + c.dataset.tk, { status: c.checked ? 'done' : 'todo' }); load(); }));
        root.querySelectorAll('[data-st]').forEach(s => s.onchange = () => act(s, async () => { await Api.put('/api/todos/' + s.dataset.st, { status: s.value }); load(); }));
        root.querySelectorAll('[data-del]').forEach(b => b.onclick = () => act(b, async () => { await Api.del('/api/todos/' + b.dataset.del); showToast('Task deleted', 'success'); load(); }));
        root.querySelectorAll('[data-open]').forEach(b => b.onclick = () => showPage(b.dataset.open));
        plannerBind(root, plan.day, load);                                                   // a planner item: the tick is saved in its own planner
        TodoPanel.bind(root, load);   // wires the "+ Add task" button
      } };
    host.innerHTML = '';
    opts.rows = shown();
    table = dataTable(host, opts);
  };
  load();
}
