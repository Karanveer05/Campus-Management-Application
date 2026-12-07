/* ====== FORM TYPES: each kind of form has its own look (icon, colour, words) for teachers and students ====== */

const FORM_KINDS = {
  form: { icon: '📝', label: 'Form', tone: 'info', word: 'form', desc: 'Collect answers and files' },
  quiz: { icon: '🧠', label: 'Quiz', tone: 'warning', word: 'quiz', desc: 'Marks, answer key, timer and automatic marking' },
  feedback: { icon: '⭐', label: 'Feedback', tone: 'success', word: 'feedback form', desc: 'Ratings and comments; can be anonymous' },
  submission: { icon: '📤', label: 'Submission', tone: 'primary', word: 'submission', desc: 'Collect files: projects, reports, certificates' },
  survey: { icon: '📊', label: 'Survey / Poll', tone: 'danger', word: 'survey', desc: 'Choice questions; students can see the results' },
};
const formKind = k => FORM_KINDS[k] || FORM_KINDS.form;
const kindPill = (k, extra = '') => { const m = formKind(k); return `<span class="chip chip-${m.tone} kind-chip k-${k}">${m.icon} ${m.label}${extra}</span>`; };

/** Everyone's answers counted together (a survey's results, or the statistics of any form): bars for choices and ratings, numbers for the rest. */
function surveyBars(stats) {
  return stats.map((s, i) => {
    const total = Object.values(s.counts || {}).reduce((a, b) => a + b, 0);
    const avg = s.qtype === 'scale' && total ? (Object.entries(s.counts).reduce((a, [k, v]) => a + (+k) * v, 0) / total).toFixed(1) : null;
    return `<div class="card ss-card"><b>${i + 1}. ${esc(s.text)}</b> <small class="muted">${s.answered} answered${avg ? ` · average ${avg}` : ''}</small>
      ${s.counts ? Object.entries(s.counts).map(([k, v]) => `<div class="ex-cat"><div style="flex:1"><div class="ex-cattop"><span>${esc(k)}</span><span class="muted">${v} (${total ? Math.round(100 * v / total) : 0}%)</span></div>
        <div class="ex-prog thin"><i style="width:${total ? Math.round(100 * v / total) : 0}%"></i></div></div></div>`).join('')
        : s.avg != null ? `<p class="small">Smallest ${s.min} · average ${s.avg} · largest ${s.max}</p>` : '<p class="muted small">Written answers are not shown here.</p>'}</div>`;
  }).join('');
}
