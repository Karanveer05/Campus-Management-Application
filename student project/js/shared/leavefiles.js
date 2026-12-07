/* ====== LEAVE DOCUMENTS: the student's proof (certificate, letter, photo) and files the mentor or HOD add to their answer ====== */

const LEAVE_FILE_ACCEPT = '.pdf,.jpg,.jpeg,.png,.doc,.docx';
const LEAVE_FILE_BY = { student: 'student', mentor: 'mentor', hod: 'HOD' };

/** The files of one leave request, as small links (who added each is shown when it was not the student). */
function leaveFilesHtml(r) {
  const fs = r.files || [];
  const missing = r.needs_proof && !fs.some(f => f.by === 'student') && ['pending', 'verified'].includes(r.status);
  if (!fs.length) return missing ? '<span class="chip chip-danger" title="A medical or long leave needs a document before it can be approved">Document needed</span>' : '<span class="muted">—</span>';
  const icon = n => /\.pdf$/i.test(n) ? '📕' : /\.(png|jpe?g)$/i.test(n) ? '🖼️' : '📘';
  return fs.map(f => `<div><button class="ex-link" data-lfile="${f.id}" data-lname="${esc(f.name)}" title="Open ${esc(f.name)}">${icon(f.name)} ${esc(f.name.length > 22 ? f.name.slice(0, 20) + '…' : f.name)}</button>${f.by !== 'student' ? ` <small class="muted">(${LEAVE_FILE_BY[f.by] || f.by})</small>` : ''}</div>`).join('');
}

function bindLeaveFiles(root) {
  root.querySelectorAll('[data-lfile]').forEach(b => b.onclick = () => openFile('/api/leaves/files/' + b.dataset.lfile, b.dataset.lname));
}

/** Send the files chosen in an <input type=file> to a leave request (nothing to do when none were chosen). */
async function uploadLeaveFiles(leaveId, input) {
  const files = input ? [...input.files] : [];
  if (!files.length) return;
  if (files.some(f => f.size > 10 * 1024 * 1024)) throw new Error('Each file can be up to 10 MB.');
  const fd = new FormData(); files.forEach(f => fd.append('files', f));
  await Api.post(`/api/leaves/${leaveId}/files`, fd);
}

const leaveFileField = (id, label) => `<div class="portal-field"><label for="${id}">${label}</label><input id="${id}" type="file" multiple accept="${LEAVE_FILE_ACCEPT}"><span class="portal-hint">PDF, photo or Word document, up to 5 files of 10 MB</span></div>`;
