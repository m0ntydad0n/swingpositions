// Position gallery: one position across every swing, as stills at the analyzer's frame.
import { DEFINITIONS, P_KEYS, SHORT_NAMES } from '../core.mjs';
import { badge, clear, h } from '../dom.mjs';
import { stillFor } from './list.mjs';

export function galleryView(ctx, route) {
  const { swings, store } = ctx;
  const names = Object.fromEntries(ctx.data.positions.map((x) => [x.p, x.name]));
  let p = route.p;

  const pBtns = P_KEYS.map((k) => h('a', { class: 'seg', href: `#/gallery/${k}`, dataset: { p: k } },
    h('strong', {}, k), h('span', { class: 'seg-name' }, ` ${SHORT_NAMES[k]}`)));
  const title = h('h2', { class: 'view-title', tabindex: '-1' });
  const def = h('p', { class: 'view-sub' });
  const grid = h('ul', { class: 'gallery', 'aria-label': 'Stills' });
  const el = h('section', { class: 'view gallery-view' },
    h('div', { class: 'view-head' }, h('div', {}, title, def)),
    h('nav', { class: 'segs p-segs', 'aria-label': 'Choose a position' }, pBtns),
    h('p', { class: 'note' }, 'Each picture is the analyzer’s frame for that swing. If you corrected a position, the tile says so, but the picture still shows the analyzer’s frame. Tap a picture to open that swing at this position.'),
    grid);

  function draw() {
    const all = store.all();
    title.textContent = `${p} · ${names[p]}`;
    def.textContent = DEFINITIONS[p];
    for (const b of pBtns) {
      if (b.dataset.p === p) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    }
    clear(grid);
    for (const s of swings) {
      const fixed = Number.isInteger(all[s.id]?.[p]);
      grid.append(h('li', {},
        h('a', { class: 'tile', href: `#/swing/${encodeURIComponent(s.id)}/${p}` },
          h('img', { src: stillFor(s, p), alt: `Swing ${s.n} at ${p}, analyzer frame`, loading: 'lazy', decoding: 'async', width: 360, height: 480 }),
          h('span', { class: 'tile-cap' },
            h('strong', {}, `Swing ${s.n}`), badge(s, true),
            fixed ? h('span', { class: 'tag-fixed' }, 'corrected') : null))));
    }
  }

  const off = store.subscribe(draw);
  draw();
  return {
    el,
    title: () => `Gallery ${p}`,
    update(r) { if (r.p !== p) { p = r.p; draw(); } return true; },
    keydown(e) {
      if (e.metaKey || e.ctrlKey || e.altKey || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return;
      if (/^[0-9]$/.test(e.key)) { e.preventDefault(); ctx.go({ view: 'gallery', p: e.key === '0' ? 'P10' : `P${e.key}` }); }
    },
    destroy: off,
  };
}
