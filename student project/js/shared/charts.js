/* ====== SVG CHARTS (no library): progress ring, area/line chart with hover tooltip, bar chart ====== */

const ChartColors = { blue: '#3D5EE1', cyan: '#05C3FB', green: '#1ABE17', red: '#E41F07', yellow: '#EAB300', rose: '#E82646' };

/** Small circular progress indicator with the percentage in the middle. */
function ring(percent, color = 'var(--primary)', size = 42) {
  const r = 16, c = 2 * Math.PI * r, p = Math.max(0, Math.min(100, percent || 0));
  return `<span class="ring" style="width:${size}px;height:${size}px"><svg viewBox="0 0 40 40" role="img" aria-label="${p}%">
    <circle cx="20" cy="20" r="${r}" fill="none" stroke="var(--bg-card2)" stroke-width="4"/>
    <circle cx="20" cy="20" r="${r}" fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round" stroke-dasharray="${(p / 100) * c} ${c}" transform="rotate(-90 20 20)"/></svg><b>${p}</b></span>`;
}

/** Smooth path through the non-null points of a series. */
function _smooth(points) {
  if (!points.length) return '';
  let d = `M${points[0][0]},${points[0][1]}`;
  for (let i = 1; i < points.length; i++) {
    const [x0, y0] = points[i - 1], [x1, y1] = points[i], mx = (x0 + x1) / 2;
    d += ` C${mx},${y0} ${mx},${y1} ${x1},${y1}`;
  }
  return d;
}

/**
 * Area chart (0-100 scale). series: [{name, color, values:[number|null]}]. Call AreaChart.bind(host) after inserting the returned HTML.
 * Months/points with no data (null) are skipped, never drawn as zero.
 */
const AreaChart = {
  html(labels, series, id = 'ac' + Math.random().toString(36).slice(2, 7)) {
    const W = 640, H = 250, L = 40, R = 14, T = 12, B = 30, plotW = W - L - R, plotH = H - T - B;
    const x = i => L + (labels.length === 1 ? plotW / 2 : (i * plotW) / (labels.length - 1)), y = v => T + ((100 - v) / 100) * plotH;
    const grid = [0, 25, 50, 75, 100].map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--border-light)" stroke-dasharray="3 4"/>
      <text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" class="ac-t">${v}</text>`).join('');
    const xt = labels.map((l, i) => `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" class="ac-t">${esc(l)}</text>`).join('');
    const paths = series.map((s, k) => {
      const pts = s.values.map((v, i) => (v == null ? null : [x(i), y(v)])).filter(Boolean);
      if (!pts.length) return '';
      const line = _smooth(pts), area = pts.length > 1 ? `${line} L${pts[pts.length - 1][0]},${y(0)} L${pts[0][0]},${y(0)} Z` : '';
      return `<defs><linearGradient id="${id}g${k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${s.color}" stop-opacity=".22"/><stop offset="1" stop-color="${s.color}" stop-opacity="0"/></linearGradient></defs>
        ${area ? `<path d="${area}" fill="url(#${id}g${k})"/>` : ''}<path d="${line}" fill="none" stroke="${s.color}" stroke-width="2.2" stroke-linecap="round"/>
        ${pts.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="3.4" fill="var(--bg-card)" stroke="${s.color}" stroke-width="2"/>`).join('')}`;
    }).join('');
    const cols = labels.map((l, i) => `<rect class="ac-col" data-i="${i}" x="${x(i) - plotW / labels.length / 2}" y="${T}" width="${plotW / labels.length}" height="${plotH}" fill="transparent"/>`).join('');
    const avg = s => { const v = s.values.filter(n => n != null); return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) + '%' : '—'; };
    return `<div class="chart" data-labels='${esc(JSON.stringify(labels))}' data-series='${esc(JSON.stringify(series))}'>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Line chart">${grid}${xt}<rect class="ac-band" x="0" y="${T}" width="${plotW / labels.length}" height="${plotH}" fill="var(--primary)" opacity="0" />${paths}${cols}</svg>
      <div class="ac-tip" hidden></div>
      <div class="chart-legend">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.name)} : <b>${avg(s)}</b></span>`).join('')}</div></div>`;
  },
  bind(host) {
    host.querySelectorAll('.chart').forEach(ch => {
      const labels = JSON.parse(ch.dataset.labels), series = JSON.parse(ch.dataset.series), tip = ch.querySelector('.ac-tip'), band = ch.querySelector('.ac-band');
      ch.querySelectorAll('.ac-col').forEach(r => {
        r.addEventListener('mouseenter', () => {
          const i = +r.dataset.i;
          band.setAttribute('x', r.getAttribute('x')); band.setAttribute('width', r.getAttribute('width')); band.setAttribute('opacity', '.07');
          tip.hidden = false;
          tip.innerHTML = `<strong>${esc(labels[i])}</strong>` + series.map(s => `<div><i style="background:${s.color}"></i>${esc(s.name)}: <b>${s.values[i] == null ? 'no data' : s.values[i] + '%'}</b></div>`).join('');
          const box = ch.getBoundingClientRect(), rr = r.getBoundingClientRect();
          tip.style.left = Math.min(box.width - 150, Math.max(0, rr.left - box.left + rr.width / 2 - 70)) + 'px';
        });
      });
      ch.addEventListener('mouseleave', () => { tip.hidden = true; band.setAttribute('opacity', '0'); });
    });
  },
};

/** Vertical bar chart of percentages (0-100). items: [{label, percent, title}]; the tallest bar is highlighted. */
function barChart(items, height = 200) {
  const W = 420, H = height, L = 34, B = 26, T = 8, plotH = H - T - B, bw = Math.min(34, (W - L) / items.length * 0.55);
  const step = (W - L) / items.length, top = Math.max(...items.map(i => i.percent ?? -1));
  const grid = [0, 25, 50, 75, 100].map(v => { const yy = T + ((100 - v) / 100) * plotH; return `<line x1="${L}" x2="${W}" y1="${yy}" y2="${yy}" stroke="var(--border-light)" stroke-dasharray="3 4"/><text x="${L - 6}" y="${yy + 4}" text-anchor="end" class="ac-t">${v}</text>`; }).join('');
  const bars = items.map((it, i) => {
    const cx = L + step * i + step / 2, h = it.percent == null ? 0 : (it.percent / 100) * plotH;
    return `<g><title>${esc(it.title || it.label)}</title><rect x="${cx - bw / 2}" y="${T + plotH - h}" width="${bw}" height="${Math.max(h, 0)}" rx="4" fill="${it.percent === top && top >= 0 ? 'var(--primary)' : 'var(--border)'}"/>
      <text x="${cx}" y="${H - 8}" text-anchor="middle" class="ac-t">${esc(it.label)}</text></g>`;
  }).join('');
  return `<svg class="barchart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Bar chart">${grid}${bars}</svg>`;
}

/**
 * Grouped bar chart: one group per label, one bar per series, all on one axis.
 * series: [{name, color, values:[number|null]}]; max fixes the axis (100 for percentages), otherwise it fits the data. Hovering a bar shows its value.
 */
/** Labels under the bars: straight when they fit their column, otherwise tilted 45° (the chart grows downwards to make room) so whole names show. */
const CHART_CH = 6.6;                                                               // about how wide one label letter is, in chart units
function axisLabels(labels, step) {
  const longest = Math.max(1, ...labels.map(l => String(l).length));
  const tilt = longest * CHART_CH > step - 4;
  return { tilt, room: tilt ? Math.ceil(longest * CHART_CH * 0.71) + 14 : 0 };
}
function axisText(x, y, label, tilt) {
  return tilt ? `<text x="${x}" y="${y}" text-anchor="end" transform="rotate(-45 ${x} ${y})" class="ac-t">${esc(label)}</text>`
    : `<text x="${x}" y="${y + 18}" text-anchor="middle" class="ac-t">${esc(label)}</text>`;
}
function groupBarChart(labels, series, { max = null, unit = '', height = 220 } = {}) {
  if (!series.some(s => s.values.some(v => v != null))) return empty('📊', 'No numbers yet', 'This fills in once attendance or exam marks are recorded.');
  const W = 520, R = 6, T = 10;
  let L = 34, plotW = W - L - R;
  const ax = axisLabels(labels, plotW / Math.max(1, labels.length));
  if (ax.tilt) {                                                                    // the first tilted label leans left: leave room for it inside the chart
    const lean = ax.room - 14, half = plotW / Math.max(1, labels.length) / 2;
    L = Math.max(34, Math.ceil(lean - half - 4)); plotW = W - L - R;
  }
  const B = ax.tilt ? ax.room : 28, H = height - 28 + B, plotH = H - T - B;
  const top = max ?? Math.max(4, ...series.flatMap(s => s.values.filter(v => v != null)));
  const nice = max ?? Math.ceil(top / 4) * 4, y = v => T + plotH - (v / nice) * plotH;
  const ticks = [0, .25, .5, .75, 1].map(f => Math.round(f * nice));
  const grid = ticks.map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--border-light)" stroke-dasharray="3 4"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" class="ac-t">${v}</text>`).join('');
  const step = plotW / Math.max(1, labels.length), bw = Math.min(22, (step * 0.7) / series.length - 2);
  const bars = labels.map((lab, i) => {
    const x0 = L + step * i + (step - (bw + 2) * series.length) / 2;
    return series.map((s, k) => {
      const v = s.values[i], x = x0 + k * (bw + 2), h = v == null ? 0 : Math.max((v / nice) * plotH, v > 0 ? 2 : 0);
      const tip = `${lab} · ${s.name}: ${v == null ? 'no data' : v + unit}`;
      return `<g class="gb-bar"><title>${esc(tip)}</title><rect x="${x - 1}" y="${T}" width="${bw + 2}" height="${plotH}" fill="transparent"/>
        ${h ? `<path d="M${x},${T + plotH} V${T + plotH - h + Math.min(4, h)} q0,-${Math.min(4, h)} ${Math.min(4, bw / 2)},-${Math.min(4, h)} H${x + bw - Math.min(4, bw / 2)} q${Math.min(4, bw / 2)},0 ${Math.min(4, bw / 2)},${Math.min(4, h)} V${T + plotH} Z" fill="${s.color}"/>` : ''}</g>`;
    }).join('') + axisText(L + step * i + step / 2 + (ax.tilt ? 4 : 0), T + plotH + (ax.tilt ? 12 : 0), lab, ax.tilt);
  }).join('');
  const legend = series.length > 1 ? `<div class="chart-legend">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join('')}</div>` : '';
  return `<svg class="barchart gb" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(series.map(s => s.name).join(', '))} by ${esc(labels.join(', '))}">${grid}${bars}</svg>${legend}`;
}
