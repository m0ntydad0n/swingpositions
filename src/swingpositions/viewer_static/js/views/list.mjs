// Swings list: all swings with mode, tempo ratio, backswing and downswing; filter + sort.
import { FILTERS, SORTS, fmtRatio, fmtSeconds, isSlow, listRows, median, swingState } from '../core.mjs';
import { badge, clear, h, fill } from '../dom.mjs';
import { correctionsPanel } from './corrections.mjs';

const state = { filter: 'all', sort: 'order' }; // kept while the page is open

export function listView(ctx) {
  const { swings, store } = ctx;
  const filterBtns = Object.entries(FILTERS).map(([k, label]) => h('button', {
    type: 'button', class: 'seg', 'aria-pressed': String(state.filter === k), dataset: { filter: k },
    onclick: () => { state.filter = k; draw(); },
  }, label));
  const sortSel = h('select', { id: 'sort', onchange: () => { state.sort = sortSel.value; draw(); } },
    Object.entries(SORTS).map(([k, v]) => h('option', { value: k, selected: k === state.sort }, v.label)));
  const count = h('p', { class: 'count', 'aria-live': 'polite' });
  const stats = h('dl', { class: 'stat-strip' });
  const list = h('ol', { class: 'swing-list', 'aria-label': 'Swings' });
  const corr = correctionsPanel(ctx);

  const el = h('section', { class: 'view list-view', 'aria-labelledby': 'list-title' },
    h('div', { class: 'view-head' },
      h('div', {},
        h('h2', { class: 'view-title', id: 'list-title', tabindex: '-1' }, 'All swings'),
        h('p', { class: 'view-sub' }, 'Open a swing to check each position frame by frame and move any the analyzer got wrong.')),
      stats),
    h('div', { class: 'toolbar' },
      h('div', { class: 'segs', role: 'group', 'aria-label': 'Show' }, filterBtns),
      h('div', { class: 'field inline' }, h('label', { for: 'sort' }, 'Sort by'), sortSel),
      count),
    list,
    corr.el);

  function draw() {
    const all = store.all();
    for (const b of filterBtns) b.setAttribute('aria-pressed', String(b.dataset.filter === state.filter));
    const rows = listRows(swings, all, state.filter, state.sort);
    count.textContent = rows.length === swings.length ? `Showing all ${rows.length} swings` : `Showing ${rows.length} of ${swings.length} swings`;

    const everyone = swings.map((s) => swingState(s, all[s.id] || {}).tempo);
    fill(stats,
      stat('Median ratio', fmtRatio(median(everyone.map((t) => t.ratio)))),
      stat('Backswing', fmtSeconds(median(everyone.map((t) => t.backswing_s)))),
      stat('Downswing', fmtSeconds(median(everyone.map((t) => t.downswing_s)))));

    clear(list);
    for (const r of rows) {
      const s = r.swing;
      list.append(h('li', {},
        h('a', { class: 'swing-row', href: `#/swing/${encodeURIComponent(s.id)}/P1`, 'aria-label': `Swing ${s.n}, ${isSlow(s) ? 'slow motion' : 'real time'}, ratio ${fmtRatio(r.tempo.ratio)}` },
          h('img', { class: 'thumb', src: stillFor(s, 'P4'), alt: '', loading: 'lazy', decoding: 'async', width: 360, height: 480 }),
          h('span', { class: 'row-main' },
            h('span', { class: 'row-title' }, h('strong', {}, `Swing ${s.n}`), badge(s)),
            h('span', { class: 'row-sub' }, sourceLine(s)),
            r.corrected.length ? h('span', { class: 'tag-fixed' }, `${r.corrected.length} corrected`) : null),
          h('span', { class: 'row-ratio' }, h('span', { class: 'big' }, fmtRatio(r.tempo.ratio)), h('span', { class: 'lbl' }, 'ratio')),
          h('span', { class: 'row-times' },
            h('span', {}, h('span', { class: 'lbl' }, 'Back '), fmtSeconds(r.tempo.backswing_s)),
            h('span', {}, h('span', { class: 'lbl' }, 'Down '), fmtSeconds(r.tempo.downswing_s))))));
    }
  }

  const off = store.subscribe(draw);
  draw();
  return { el, title: () => 'All swings', destroy() { off(); corr.destroy(); } };
}

function stat(label, value) {
  return h('div', { class: 'stat' }, h('dt', {}, label), h('dd', {}, value));
}

/** "video.mp4 · 0:12 into the video" (or just the file name when the clip starts at 0). */
export function sourceLine(s) {
  const src = s.source || {};
  const name = src.video || s.id;
  const t = Number(src.start_s);
  return Number.isFinite(t) && t >= 1 ? `${name} · ${fmtClock(t)}` : name;
}

export function stillFor(s, p) {
  return (s.stills && s.stills[p]) || `stills/${s.id}_${p}.jpg`;
}

function fmtClock(sec) {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, '0')} into the video`;
}
