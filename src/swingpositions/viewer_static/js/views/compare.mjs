// Side by side: two swings, synced by position. Choosing a P seeks both.
import { P_KEYS, SHORT_NAMES, TIMELINE_FPS, fmtRatio, fmtSeconds, fmtSigned, isSlow, realSeconds, swingState, syncedRates } from '../core.mjs';
import { badge, h, fill } from '../dom.mjs';
import { SPEEDS, createPlayer } from '../player.mjs';

export function compareView(ctx, route) {
  const { swings, byId, store } = ctx;
  const A = byId.get(route.a) || swings[0];
  const B = byId.get(route.b) || swings.find((s) => s !== A);
  if (!B) return onlyOne();
  let selected = route.p || 'P4';
  let speed = 1;
  if (route.a !== A.id || route.b !== B.id || !route.p) ctx.replaceHash({ view: 'compare', a: A.id, b: B.id, p: selected });

  const states = () => [swingState(A, store.get(A.id)), swingState(B, store.get(B.id))];
  const syncRates = () => syncedRates(1, A.capture_fps, B.capture_fps, A.timeline_fps || TIMELINE_FPS, B.timeline_fps || TIMELINE_FPS);
  const rates = syncRates();

  const players = [A, B].map((sw, i) => createPlayer({
    swing: sw, compact: true, label: `Swing ${sw.n} (${i ? 'B' : 'A'})`,
    frames: () => states()[i].frames, corrected: () => states()[i].corrected, selected: () => selected,
    rateScale: rates[i], onFrame: () => syncChips(),
  }));

  const pick = (which, sw) => h('select', { id: `pick-${which}`, onchange: (e) => go(which, e.target.value) },
    swings.map((s) => h('option', { value: s.id, selected: s === sw }, `Swing ${s.n} · ${isSlow(s) ? 'slow-mo' : 'real-time'}`)));

  const chipEls = {};
  const chips = h('div', { class: 'chips light', role: 'group', 'aria-label': 'Position for both swings' });
  for (const p of P_KEYS) {
    chipEls[p] = h('button', { type: 'button', class: 'chip', dataset: { p }, onclick: () => select(p) },
      h('span', { class: 'chip-p' }, p), h('span', { class: 'chip-name' }, SHORT_NAMES[p]));
    chips.append(chipEls[p]);
  }

  const btnPlay = h('button', { type: 'button', class: 'primary', onclick: () => toggle() }, 'Play both');
  const speedBtns = SPEEDS.map((sp) => h('button', { type: 'button', class: 'ctl ctl-speed', 'aria-pressed': String(sp === speed), onclick: () => setSpeed(sp) }, `${sp}×`));
  const table = h('div', { class: 'table-scroll' });

  const mixed = Math.abs(rates[0] - rates[1]) > 1e-9;
  const slower = rates[0] < rates[1] ? A : B;
  const rateWord = (k) => (Math.abs(k - 0.25) < 1e-9 ? 'a quarter of' : Math.abs(k - 0.5) < 1e-9 ? 'half' : `${Math.round(k * 100)}% of`);
  const el = h('section', { class: 'view compare-view' },
    h('div', { class: 'view-head' },
      h('div', {},
        h('h2', { class: 'view-title', tabindex: '-1' }, 'Compare two swings'),
        h('p', { class: 'view-sub' }, 'Pick a position and both videos jump to it. Play runs both at the same real-world speed.'))),
    h('div', { class: 'compare-pickers' },
      h('div', { class: 'field' }, h('label', { for: 'pick-a' }, 'Swing A'), pick('a', A)),
      h('button', { type: 'button', class: 'quiet swap', onclick: () => ctx.go({ view: 'compare', a: B.id, b: A.id, p: selected }), 'aria-label': 'Swap A and B' }, '⇄', h('span', { class: 'hide-sm' }, ' Swap')),
      h('div', { class: 'field' }, h('label', { for: 'pick-b' }, 'Swing B'), pick('b', B))),
    chips,
    h('div', { class: 'compare-bar' }, btnPlay, h('div', { class: 'speed', role: 'group', 'aria-label': 'Playback speed' }, speedBtns),
      mixed ? h('p', { class: 'small muted' }, `The two clips were filmed at different frame rates, so swing ${slower.n} plays at ${rateWord(Math.min(...rates))} the rate to keep pace.`) : null),
    h('div', { class: 'compare-main' },
      h('div', { class: 'compare-grid' }, side('A', A, players[0]), side('B', B, players[1])),
      h('div', { class: 'compare-table' }, h('h3', { class: 'sub-title dark' }, 'Positions and tempo'), table)));

  function side(letter, sw, pl) {
    return h('figure', { class: 'compare-side' },
      h('figcaption', {}, h('span', { class: `ab ab-${letter.toLowerCase()}` }, letter), h('a', { href: `#/swing/${sw.id}/${selected}`, class: 'open-swing' }, `Swing ${sw.n}`), badge(sw)),
      pl.el);
  }

  function go(which, id) {
    ctx.go({ view: 'compare', a: which === 'a' ? id : A.id, b: which === 'b' ? id : B.id, p: selected });
  }

  function select(p) {
    selected = p;
    const s = states();
    players.forEach((pl, i) => pl.seekFrame(s[i].frames[p]));
    ctx.replaceHash({ view: 'compare', a: A.id, b: B.id, p });
    for (const a of el.querySelectorAll('.open-swing')) a.setAttribute('href', a.getAttribute('href').replace(/P\d+$/, p));
    syncChips();
    btnPlay.textContent = 'Play both';
  }

  function toggle() {
    const playing = players.some((pl) => pl.playing);
    if (playing) { players.forEach((pl) => pl.pause()); btnPlay.textContent = 'Play both'; } else {
      players.forEach((pl, i) => { pl.setRateScale(syncRates()[i]); pl.setSpeed(speed); pl.play(); });
      btnPlay.textContent = 'Pause both';
    }
  }

  function setSpeed(sp) {
    speed = sp;
    speedBtns.forEach((b, i) => b.setAttribute('aria-pressed', String(SPEEDS[i] === sp)));
    players.forEach((pl) => pl.setSpeed(sp));
  }

  function syncChips() {
    const s = states();
    for (const p of P_KEYS) {
      chipEls[p].setAttribute('aria-pressed', String(p === selected));
      chipEls[p].classList.toggle('here', s[0].frames[p] === players[0].frame && s[1].frames[p] === players[1].frame);
    }
    if (!players.some((pl) => pl.playing)) btnPlay.textContent = 'Play both';
  }

  function drawTable() {
    const [sa, sb] = states();
    const t = (s, sw, p) => fmtSigned(realSeconds(s.frames.P1, s.frames[p], sw.capture_fps), 2);
    const rows = P_KEYS.map((p) => h('tr', {}, h('th', { scope: 'row' }, `${p} ${SHORT_NAMES[p]}`), h('td', { class: 'num' }, t(sa, A, p)), h('td', { class: 'num' }, t(sb, B, p))));
    const tr = (label, f) => h('tr', { class: 'tempo-row' }, h('th', { scope: 'row' }, label), h('td', { class: 'num' }, f(sa.tempo)), h('td', { class: 'num' }, f(sb.tempo)));
    fill(table, h('table', { class: 'data-table' },
      h('caption', { class: 'sr-only' }, 'Time from address for each position, and tempo, for swing A and swing B'),
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Time from address'), h('th', { scope: 'col', class: 'num' }, `A · Swing ${A.n}`), h('th', { scope: 'col', class: 'num' }, `B · Swing ${B.n}`))),
      h('tbody', {}, rows,
        tr('Backswing', (x) => fmtSeconds(x.backswing_s)),
        tr('Downswing', (x) => fmtSeconds(x.downswing_s)),
        tr('Ratio', (x) => fmtRatio(x.ratio, 2)))));
  }

  const off = store.subscribe(() => { drawTable(); syncChips(); });
  drawTable();
  select(selected);

  return {
    el,
    title: () => `Swing ${A.n} vs ${B.n}`,
    update(r) {
      if (r.a !== A.id || r.b !== B.id) return false;
      if (r.p && r.p !== selected) select(r.p);
      return true;
    },
    keydown(e) {
      const t = e.target;
      if (e.metaKey || e.ctrlKey || e.altKey || /TEXTAREA|SELECT/.test(t.tagName) || (t.tagName === 'INPUT' && t.type !== 'range')) return;
      if (/^[0-9]$/.test(e.key)) { e.preventDefault(); select(e.key === '0' ? 'P10' : `P${e.key}`); } else if (e.key === ' ') { e.preventDefault(); toggle(); } else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        const n = (e.key === 'ArrowLeft' ? -1 : 1) * (e.shiftKey ? 10 : 1);
        players.forEach((pl) => pl.step(n));
      }
    },
    destroy() { off(); players.forEach((p) => p.destroy()); },
  };
}

function onlyOne() {
  return {
    el: h('section', { class: 'panel narrow' },
      h('h2', { class: 'view-title', tabindex: '-1' }, 'Compare needs two swings'),
      h('p', {}, 'This site has a single swing. Build it from more videos or results to compare them side by side. '),
      h('a', { href: '#/' }, 'Back to the swing')),
    title: () => 'Compare',
  };
}
