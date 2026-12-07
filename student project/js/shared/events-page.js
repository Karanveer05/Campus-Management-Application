/* ====== EVENTS PAGE (both panels): calendar + list. Teachers can add / delete events for an audience. ====== */

async function renderEventsPage(el, role) {
  const isT = role === 'teacher';
  el.innerHTML = '<div class="page-body"><div class="ev-layout mt"><div id="ev-list"></div><aside>' + panel('Calendar', '<div id="ev-cal"></div>') + '</aside></div></div>';
  const host = document.getElementById('ev-list');
  loading(host);
  const load = async () => {
    let rows;
    try { rows = await Api.get(isT ? '/api/events/sent' : '/api/events/mine'); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
    const marks = new Map(rows.map(e => [e.start_date, e.title]));
    Calendar.mount(document.getElementById('ev-cal'), marks);
    const today = new Date().toISOString().slice(0, 10);
    rows.sort((a, b) => a.start_date.localeCompare(b.start_date));
    dataTable(host, { title: 'Event List', rows, toolbar: isT ? '<button class="btn btn-primary btn-sm" id="ev-add">+ Add Event</button>' : '', searchText: e => `${e.title} ${e.kind} ${e.location || ''}`,
      columns: [{ label: 'Event', cell: e => `<div class="ev-title">${EVENT_ICON[e.kind][0]} <strong>${esc(e.title)}</strong></div><div class="muted">${esc(e.teacher)}${e.recipients != null ? ` · ${e.recipients} student${e.recipients === 1 ? '' : 's'}` : ''}</div>` },
        { label: 'Type', cell: e => pill(e.kind[0].toUpperCase() + e.kind.slice(1), { event: 'primary', meeting: 'warning', holiday: 'success' }[e.kind]) },
        { label: 'Date', cell: e => `${fmtDShort(e.start_date)}${e.end_date !== e.start_date ? ' – ' + fmtDShort(e.end_date) : ''}` },
        { label: 'Time', cell: e => e.start_time ? `${to12h(e.start_time)}${e.end_time ? ' – ' + to12h(e.end_time) : ''}` : 'All day' },
        { label: 'Where', cell: e => esc(e.location || '—') },
        { label: 'Status', cell: e => e.end_date < today ? pill('Over', 'neutral') : e.start_date <= today ? pill('On now', 'warning') : pill(`In ${daysFrom(e.start_date)} d`, 'info') },
        ...(isT ? [{ label: 'Action', cell: e => `<button class="icon-btn" data-del="${e.id}" aria-label="Delete event">🗑</button>` }] : [])],
      empty: { icon: '🎉', title: 'No events yet' },
      onRender: root => {
        root.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
          if (!(await uiConfirm('Delete this event?'))) return;
          act(b, async () => { await Api.del('/api/events/' + b.dataset.del); showToast('Event deleted', 'success'); load(); });
        });
        document.getElementById('ev-add')?.addEventListener('click', addEvent);
      } });
  };
  const addEvent = () => {
    openModal(`<h3>Add event</h3>
      <div class="portal-field"><label for="ev-title">Title *</label><input id="ev-title" maxlength="200"></div>
      <div class="portal-grid"><div class="portal-field"><label for="ev-kind">Type</label><select id="ev-kind"><option value="event">Event</option><option value="meeting">Meeting</option><option value="holiday">Holiday</option></select></div>
        <div class="portal-field"><label for="ev-loc">Location</label><input id="ev-loc" maxlength="120"></div>
        <div class="portal-field"><label for="ev-sd">From *</label><input id="ev-sd" type="date"></div><div class="portal-field"><label for="ev-ed">To</label><input id="ev-ed" type="date"></div>
        <div class="portal-field"><label for="ev-st">Start time</label><input id="ev-st" type="time"></div><div class="portal-field"><label for="ev-et">End time</label><input id="ev-et" type="time"></div></div>
      <div class="portal-field"><label for="ev-desc">Description</label><textarea id="ev-desc" rows="2" maxlength="3000"></textarea></div>
      <label class="check"><input id="ev-aud-on" type="checkbox" checked> Invite students</label>
      <div id="ev-aud">${audienceHtml('ev')}</div>
      <div class="portal-error" id="ev-err" role="alert"></div>
      <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="ev-save">Save</button></div>`);
    bindAudiencePreview('ev');
    document.getElementById('ev-aud-on').onchange = e => document.getElementById('ev-aud').style.display = e.target.checked ? '' : 'none';
    document.getElementById('ev-save').onclick = ev => {
      const g = id => document.getElementById(id).value.trim() || null, err = document.getElementById('ev-err');
      if (!g('ev-title') || !g('ev-sd')) return void (err.textContent = 'Title and start date are required');
      const withAud = document.getElementById('ev-aud-on').checked, aud = readAudience('ev');
      if (withAud && !Object.keys(aud).length) return void (err.textContent = 'Choose who to invite, or untick "Invite students"');
      act(ev.target, async () => {
        await Api.post('/api/events', { title: g('ev-title'), kind: g('ev-kind'), location: g('ev-loc'), start_date: g('ev-sd'), end_date: g('ev-ed'), start_time: g('ev-st'), end_time: g('ev-et'),
          description: g('ev-desc') || '', audience: withAud ? aud : null });
        closeModal(); showToast('Event saved', 'success'); load();
      }, err);
    };
  };
  load();
}
