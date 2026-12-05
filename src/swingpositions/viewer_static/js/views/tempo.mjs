// Tempo across all swings: scatter, ratio strip, a plain reading, and an accessible table.
import { TYPICAL_BAND, fmtRatio, fmtSeconds, median, modeLabel, swingState } from '../core.mjs';
import { h, s, fill } from '../dom.mjs';
import { tempoReading } from '../reading.mjs';

export function tempoView(ctx) {
  const { swings, store } = ctx;
  const reading = h('div', { class: 'reading' });
  const scatterHost = h('div', { class: 'chart-card' });
  const stripHost = h('div', { class: 'chart-card' });
  const tableHost = h('div', { class: 'table-scroll tall' });
  const el = h('section', { class: 'view tempo-view' },
    h('div', { class: 'view-head' },
      h('div', {},
        h('h2', { class: 'view-title', tabindex: '-1' }, 'Tempo'),
        h('p', { class: 'view-sub' }, 'Backswing is address to top (P1 to P4). Downswing is top to impact (P4 to P7). The ratio is one divided by the other. All times are real seconds.'))),
    reading,
    h('div', { class: 'chart-grid' }, stripHost, scatterHost),
    h('h3', { class: 'sub-title dark' }, 'Every swing'),
    tableHost);

  const narrowQuery = window.matchMedia('(max-width: 600px)');
  const onResize = () => draw();
  narrowQuery.addEventListener('change', onResize);

  function draw() {
    const narrow = narrowQuery.matches;
    const all = store.all();
    const rows = swings.map((sw) => ({ sw, ...swingState(sw, all[sw.id] || {}) }));
    const nCorr = rows.reduce((n, r) => n + r.corrected.length, 0);
    fill(reading, ...tempoReading(rows, nCorr).map((p) => h('p', {}, p)));
    fill(stripHost, ratioStrip(rows, narrow));
    fill(scatterHost, scatter(rows, narrow));
    fill(tableHost, table(rows));
  }

  const off = store.subscribe(draw);
  draw();
  return { el, title: () => 'Tempo', destroy() { off(); narrowQuery.removeEventListener('change', onResize); } };
}

const shape = (mode, x, y, r, cls, extra = {}) => (mode === 'slow-motion'
  ? s('circle', { cx: x, cy: y, r, class: cls, ...extra })
  : s('path', { d: `M${x} ${y - r * 1.25}L${x + r * 1.25} ${y}L${x} ${y + r * 1.25}L${x - r * 1.25} ${y}Z`, class: cls, ...extra }));

function legend() {
  return h('ul', { class: 'legend' },
    h('li', {}, svgIcon('slow-motion'), 'Slow motion'),
    h('li', {}, svgIcon('real-time'), 'Real time'));
}
function svgIcon(mode) {
  return s('svg', { width: 14, height: 14, viewBox: '0 0 14 14', 'aria-hidden': 'true' }, shape(mode, 7, 7, 5, `pt pt-${mode}`));
}

function ratioStrip(rows, narrow) {
  const W = narrow ? 360 : 640; const H = 210; const L = 14; const R = 14;
  const ratios = rows.map((r) => r.tempo.ratio).filter(Number.isFinite);
  const lo = Math.min(2.5, Math.floor(Math.min(...ratios) * 2) / 2);
  const hi = Math.max(5, Math.ceil(Math.max(...ratios) * 2) / 2);
  const x = (v) => L + (v - lo) / (hi - lo) * (W - L - R);
  const med = median(ratios);
  const lanes = { 'slow-motion': 78, 'real-time': 150 };
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart', role: 'img', 'aria-labelledby': 'strip-t strip-d' },
    s('title', { id: 'strip-t' }, 'Tempo ratio for each swing'),
    s('desc', { id: 'strip-d' }, `Each mark is one swing. The shaded band is 2.5 to 3.5, the line is 3 to 1, and the median is ${fmtRatio(med, 2)}.`));
  svg.append(s('rect', { x: x(TYPICAL_BAND[0]), y: 24, width: x(TYPICAL_BAND[1]) - x(TYPICAL_BAND[0]), height: H - 58, class: 'band' }));
  svg.append(s('text', { x: (x(TYPICAL_BAND[0]) + x(TYPICAL_BAND[1])) / 2, y: 18, class: 'band-label', 'text-anchor': 'middle' }, 'typical 2.5 to 3.5'));
  svg.append(s('line', { x1: x(3), x2: x(3), y1: 24, y2: H - 34, class: 'ref-line' }));
  for (let i = Math.round(lo * 2); i <= Math.round(hi * 2); i++) {
    const v = i / 2;
    svg.append(s('line', { x1: x(v), x2: x(v), y1: H - 34, y2: H - 29, class: 'axis' }));
    svg.append(s('text', { x: x(v), y: H - 16, class: 'tick-label', 'text-anchor': 'middle' }, v === 3 ? '3 : 1' : v.toFixed(1)));
  }
  svg.append(s('line', { x1: L, x2: W - R, y1: H - 34, y2: H - 34, class: 'axis' }));
  for (const [mode, y] of Object.entries(lanes)) {
    svg.append(s('text', { x: W - R, y: y - 30, class: 'lane-label', 'text-anchor': 'end' }, mode === 'slow-motion' ? 'Slow-mo' : 'Real-time'));
    const stack = new Map();
    for (const r of rows.filter((q) => q.sw.mode === mode && Number.isFinite(q.tempo.ratio)).sort((a, b) => a.tempo.ratio - b.tempo.ratio)) {
      const bin = Math.round(r.tempo.ratio * 20) / 20; // 0.05 bins
      const k = stack.get(bin) || 0;
      stack.set(bin, k + 1);
      const yy = y + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * (narrow ? 8 : 9);
      const a = s('a', { href: `#/swing/${r.sw.id}/P4`, 'aria-label': `Swing ${r.sw.n}: ${fmtRatio(r.tempo.ratio, 2)}` },
        s('title', {}, `Swing ${r.sw.n}: ${fmtRatio(r.tempo.ratio, 2)}`),
        shape(mode, x(r.tempo.ratio), yy, narrow ? 3.8 : 4.6, `pt pt-${mode}`));
      svg.append(a);
    }
  }
  svg.append(s('line', { x1: x(med), x2: x(med), y1: 30, y2: H - 34, class: 'median-line' }));
  svg.append(s('text', { x: x(med) + 5, y: 38, class: 'median-label' }, `median ${med.toFixed(2)}`));
  return [h('h3', { class: 'chart-title' }, 'Ratio, swing by swing'), svg, legend()];
}

function scatter(rows, narrow) {
  const W = narrow ? 360 : 640; const H = narrow ? 320 : 420; const L = 50; const R = 12; const T = 14; const B = 44;
  const pts = rows.filter((r) => Number.isFinite(r.tempo.backswing_s) && Number.isFinite(r.tempo.downswing_s));
  const bx = pts.map((r) => r.tempo.backswing_s); const dy = pts.map((r) => r.tempo.downswing_s);
  const x0 = Math.min(...bx) - 0.05; const x1 = Math.max(...bx) + 0.04;
  const y0 = Math.min(...dy) - 0.02; const y1 = Math.max(...dy) + 0.02;
  const x = (v) => L + (v - x0) / (x1 - x0) * (W - L - R);
  const y = (v) => H - B - (v - y0) / (y1 - y0) * (H - T - B);
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart', role: 'img', 'aria-labelledby': 'sc-t sc-d' },
    s('title', { id: 'sc-t' }, 'Backswing against downswing, in seconds'),
    s('desc', { id: 'sc-d' }, 'Each mark is one swing. The shaded wedge is where the ratio is between 2.5 and 3.5; the line is exactly 3 to 1. The cross marks the medians.'));
  const clip = s('clipPath', { id: 'plot-clip' }, s('rect', { x: L, y: T, width: W - L - R, height: H - T - B }));
  svg.append(s('defs', {}, clip));
  // band between downswing = back/3.5 and back/2.5
  const band = s('path', { class: 'band', 'clip-path': 'url(#plot-clip)', d: `M${x(x0)} ${y(x0 / 3.5)}L${x(x1)} ${y(x1 / 3.5)}L${x(x1)} ${y(x1 / 2.5)}L${x(x0)} ${y(x0 / 2.5)}Z` });
  svg.append(band);
  svg.append(s('line', { class: 'ref-line', 'clip-path': 'url(#plot-clip)', x1: x(x0), y1: y(x0 / 3), x2: x(x1), y2: y(x1 / 3) }));
  for (let i = Math.ceil(x0 * 10 - 1e-9); i <= Math.floor(x1 * 10 + 1e-9); i++) {
    const v = i / 10;
    const X = x(v);
    svg.append(s('line', { x1: X, x2: X, y1: T, y2: H - B, class: 'grid' }));
    svg.append(s('text', { x: X, y: H - B + 18, class: 'tick-label', 'text-anchor': 'middle' }, v.toFixed(1)));
  }
  for (let i = Math.ceil(y0 * 20 - 1e-9); i <= Math.floor(y1 * 20 + 1e-9); i++) {
    const v = i / 20;
    const Y = y(v);
    svg.append(s('line', { x1: L, x2: W - R, y1: Y, y2: Y, class: 'grid' }));
    svg.append(s('text', { x: L - 8, y: Y + 4, class: 'tick-label', 'text-anchor': 'end' }, v.toFixed(2)));
  }
  svg.append(s('text', { x: (L + W - R) / 2, y: H - 8, class: 'axis-label', 'text-anchor': 'middle' }, 'Backswing (s)'));
  svg.append(s('text', { x: 14, y: (T + H - B) / 2, class: 'axis-label', 'text-anchor': 'middle', transform: `rotate(-90 14 ${(T + H - B) / 2})` }, 'Downswing (s)'));
  // label the 3:1 line just inside the plot, where it leaves through the top or right edge
  const lx = Math.min(x1, 3 * y1) - (x1 - x0) * 0.08;
  if (lx > x0 && lx / 3 > y0) svg.append(s('text', { x: x(lx) + 8, y: y(lx / 3) + 14, class: 'ref-label', 'text-anchor': 'start' }, '3 : 1'));
  for (const r of pts) {
    svg.append(s('a', { href: `#/swing/${r.sw.id}/P4`, 'aria-label': `Swing ${r.sw.n}` },
      s('title', {}, `Swing ${r.sw.n}: back ${fmtSeconds(r.tempo.backswing_s)}, down ${fmtSeconds(r.tempo.downswing_s)}`),
      shape(r.sw.mode, x(r.tempo.backswing_s), y(r.tempo.downswing_s), narrow ? 4 : 5, `pt pt-${r.sw.mode}`)));
  }
  const mb = median(bx); const md = median(dy);
  const MX = x(mb); const MY = y(md);
  svg.append(s('path', { d: `M${MX - 11} ${MY}H${MX + 11}M${MX} ${MY - 11}V${MY + 11}`, class: 'median-cross' }));
  svg.append(s('text', { x: MX - 12, y: MY - 12, class: 'median-label', 'text-anchor': 'end' }, 'median'));
  return [h('h3', { class: 'chart-title' }, 'Backswing vs downswing'), svg,
    rows.some((r) => r.sw.mode === 'real-time') ? h('p', { class: 'small muted' }, 'Real-time clips measure in whole-frame steps (33 ms at 30 fps), so several can land on exactly the same spot.') : null, legend()];
}

function table(rows) {
  return h('table', { class: 'data-table' },
    h('caption', {}, 'Tempo for every swing. Back is the backswing and Down the downswing, both in real seconds.'),
    h('thead', {}, h('tr', {},
      ['Swing', 'Ratio', 'Back', 'Down', 'Filmed', 'Corrected'].map((t, i) => h('th', { scope: 'col', class: i >= 1 && i <= 3 ? 'num' : null }, t)))),
    h('tbody', {}, rows.map((r) => h('tr', {},
      h('th', { scope: 'row' }, h('a', { href: `#/swing/${r.sw.id}/P4` }, `Swing ${r.sw.n}`)),
      h('td', { class: 'num' }, fmtRatio(r.tempo.ratio, 2)),
      h('td', { class: 'num' }, fmtSeconds(r.tempo.backswing_s)),
      h('td', { class: 'num' }, fmtSeconds(r.tempo.downswing_s)),
      h('td', {}, modeLabel(r.sw)),
      h('td', {}, r.corrected.length ? r.corrected.join(', ') : '–')))));
}
