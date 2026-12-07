/* ====== STUDENT PANEL: Leaves (apply + status) ====== */

const dayCount = (a, b) => Math.round((new Date(b) - new Date(a)) / 864e5) + 1;

Object.assign(ServerPages, {
  async leaves() {
    const el = document.getElementById('page-leaves');
    el.innerHTML = pageHead('Leaves', ['Dashboard', 'Management', 'Leaves'], '<button class="btn btn-primary btn-sm" id="lv-apply">+ Apply Leave</button>') +
      '<div class="page-body"><div id="lv-sum"></div><div id="lv-body" class="mt"></div></div>';
    const host = document.getElementById('lv-body'); loading(host);
    const load = async () => {
      let rows;
      try { rows = await Api.get('/api/leaves/mine'); } catch (e) { host.innerHTML = `<p class="portal-error">${esc(e.message)}</p>`; return; }
      const days = st => rows.filter(r => r.status === st).reduce((n, r) => n + dayCount(r.from_date, r.to_date), 0);
      document.getElementById('lv-sum').innerHTML = `<div class="portal-cards kpis">
        ${kpiCard({ icon: '⏳', tone: 'blue', title: 'Pending', value: rows.filter(r => r.status === 'pending' || r.status === 'verified').length, sub: `${rows.filter(r => r.status === 'verified').length} verified, waiting for the HOD` })}
        ${kpiCard({ icon: '✅', tone: 'green', title: 'Approved', value: rows.filter(r => r.status === 'approved').length, sub: `${days('approved')} day(s) in total` })}
        ${kpiCard({ icon: '🚫', tone: 'rose', title: 'Declined', value: rows.filter(r => r.status === 'declined').length, sub: `${days('declined')} day(s) in total` })}</div>`;
      dataTable(host, { title: 'Leave Requests', rows, searchText: r => `${r.kind} ${r.reason} ${r.status}`,
        columns: [{ label: 'Type', cell: r => `<strong>${esc(r.kind)}</strong>` }, { label: 'Dates', cell: r => `${fmtDShort(r.from_date)}${r.to_date !== r.from_date ? ' – ' + fmtDShort(r.to_date) : ''}` },
          { label: 'Days', cell: r => dayCount(r.from_date, r.to_date) }, { label: 'Reason', cell: r => esc(r.reason || '—') },
          { label: 'Status', cell: r => pill(...LEAVE_PILL[r.status]) }, { label: 'Note', cell: r => esc(r.decision_note || r.mentor_note || '—') },
          { label: 'Documents', cell: r => leaveFilesHtml(r) },
          { label: 'Action', cell: r => ['pending', 'verified'].includes(r.status) ? `<button class="btn btn-secondary btn-sm" data-addf="${r.id}">+ File</button> <button class="btn btn-secondary btn-sm" data-cancel="${r.id}">Cancel</button>` : '' }],
        empty: { icon: '🌴', title: 'No leave requests', hint: 'Use "Apply Leave" to ask your mentor.' },
        onRender: root => {
          bindLeaveFiles(root);
          root.querySelectorAll('[data-cancel]').forEach(b => b.onclick = async () => {
            if (!(await uiConfirm('Cancel this leave request?', { ok: 'Cancel the request', cancel: 'Keep it' }))) return;
            act(b, async () => { await Api.del('/api/leaves/' + b.dataset.cancel); showToast('Request cancelled', 'success'); load(); });
          });
          root.querySelectorAll('[data-addf]').forEach(b => b.onclick = () => {
            const inp = Object.assign(document.createElement('input'), { type: 'file', multiple: true, accept: LEAVE_FILE_ACCEPT });
            inp.onchange = () => act(b, async () => { await uploadLeaveFiles(b.dataset.addf, inp); showToast('Document added', 'success'); load(); });
            inp.click();
          });
        } });
    };
    load();
    document.getElementById('lv-apply').onclick = () => {
      const t = new Date().toISOString().slice(0, 10);
      openModal(`<h3>Apply for leave</h3><p class="muted">Your mentor teacher will approve or decline it.</p>
        <div class="portal-field"><label for="lv-kind">Type</label><select id="lv-kind"><option>Medical</option><option>Casual</option><option>Emergency</option><option>Other</option></select></div>
        <div class="portal-grid"><div class="portal-field"><label for="lv-from">From</label><input id="lv-from" type="date" value="${t}"></div><div class="portal-field"><label for="lv-to">To</label><input id="lv-to" type="date" value="${t}"></div></div>
        <div class="portal-field"><label for="lv-reason">Reason</label><textarea id="lv-reason" rows="3" maxlength="1000"></textarea></div>
        ${leaveFileField('lv-files', 'Documents: medical certificate, letter, photo…')}<p class="muted small" id="lv-proof"></p>
        <div class="portal-error" id="lv-err" role="alert"></div>
        <div class="modal-actions"><button class="btn btn-secondary" onclick="closeModal()">Cancel</button><button class="btn btn-primary" id="lv-send">Send request</button></div>`);
      const proofNote = async () => {
        let pol = {}; try { pol = await Api.get('/api/policy'); } catch (e) { /* the note is a help only */ }
        const days = pol.leave_proof_required_days || 3, k = document.getElementById('lv-kind').value, f = document.getElementById('lv-from').value, t = document.getElementById('lv-to').value;
        const n = f && t ? Math.round((new Date(t) - new Date(f)) / 864e5) + 1 : 1;
        const el = document.getElementById('lv-proof'); if (!el) return;
        el.textContent = k === 'Medical' || n >= days ? `📎 This leave needs a document (a medical leave, or ${days} days or more): it cannot be approved without one.` : '';
      };
      ['lv-kind', 'lv-from', 'lv-to'].forEach(id => document.getElementById(id).addEventListener('change', proofNote)); proofNote();
      document.getElementById('lv-send').onclick = ev => act(ev.target, async () => {
        const files = document.getElementById('lv-files');
        if ([...files.files].length > 5) throw new Error('Attach at most 5 files.');
        const r = await Api.post('/api/leaves', { kind: document.getElementById('lv-kind').value, from_date: document.getElementById('lv-from').value, to_date: document.getElementById('lv-to').value,
          reason: document.getElementById('lv-reason').value });
        try { await uploadLeaveFiles(r.id, files); }
        catch (e) { closeModal(); load(); showToast('The request was sent, but the documents could not be added: ' + e.message + ' Use "+ File" to try again.', 'warning', 9000); return; }
        closeModal(); showToast('Leave request sent to your mentor', 'success'); load();
      }, document.getElementById('lv-err'));
    };
  },
});
