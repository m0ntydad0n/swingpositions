// One swing: frame-accurate video, P1-P10 chips, position detail, corrections, tempo.
import {
  DEFINITIONS, P_KEYS, SHORT_NAMES, analyzerFrame, confidenceWord, cuePlain, fmtMs, fmtRatio,
  fmtSeconds, fmtSigned, realSeconds, referencePick, secondsDigits, swingState,
} from '../core.mjs';
import { announce, badge, h, fill } from '../dom.mjs';
import { createPlayer } from '../player.mjs';
import { correctionsPanel } from './corrections.mjs';

export function swingView(ctx, route) {
  const { byId, store, swings } = ctx;
  const swing = byId.get(route.id);
  if (!swing) return missing(route.id);

  let selected = route.p || 'P1';
  const names = Object.fromEntries(ctx.data.positions.map((x) => [x.p, x.name]));
  const st = () => swingState(swing, store.get(swing.id));

  const player = createPlayer({
    swing,
    frames: () => st().frames,
    corrected: () => st().corrected,
    selected: () => selected,
    onFrame: () => { syncChips(); syncActions(); },
    label: `Swing ${swing.n} video`,
  });

  // --- head ---
  const idx = swings.indexOf(swing);
  const prev = swings[idx - 1];
  const next = swings[idx + 1];
  const head = h('div', { class: 'swing-head' },
    h('a', { class: 'back', href: '#/' }, '← All swings'),
    h('div', { class: 'swing-title' },
      h('h2', { class: 'view-title', tabindex: '-1' }, `Swing ${swing.n}`), badge(swing),
      h('span', { class: 'muted small hide-sm' }, `${swing.source?.video || swing.id} · ${swing.capture_fps} fps`)),
    h('nav', { class: 'prevnext', 'aria-label': 'Other swings' },
      prev ? h('a', { class: 'btn-link', href: `#/swing/${prev.id}/${selected}`, dataset: { rel: 'prev' }, 'aria-label': `Previous: swing ${prev.n}` }, '← ', h('span', { class: 'hide-sm' }, 'Swing '), String(prev.n)) : null,
      next ? h('a', { class: 'btn-link', href: `#/swing/${next.id}/${selected}`, dataset: { rel: 'next' }, 'aria-label': `Next: swing ${next.n}` }, h('span', { class: 'hide-sm' }, 'Swing '), String(next.n), ' →') : null));

  // --- chips ---
  const chipEls = {};
  const chips = h('div', { class: 'chips', role: 'group', 'aria-label': 'Positions' });
  for (const p of P_KEYS) {
    const time = h('span', { class: 'chip-time' });
    chipEls[p] = { btn: h('button', { type: 'button', class: 'chip', dataset: { p }, onclick: () => select(p, true) },
      h('span', { class: 'chip-p' }, p), h('span', { class: 'chip-name' }, SHORT_NAMES[p]), time), time };
    chips.append(chipEls[p].btn);
  }

  // --- detail ---
  const detail = h('div', { class: 'pos-detail', 'aria-live': 'polite' });
  const btnSet = h('button', { type: 'button', class: 'primary', onclick: () => setHere() });
  const btnReset = h('button', { type: 'button', class: 'quiet', onclick: () => resetSel() });
  const actionNote = h('p', { class: 'action-note' });
  const actions = h('div', { class: 'pos-actions' }, h('div', { class: 'row' }, btnSet, btnReset), actionNote);
  const tempoBox = h('div', { class: 'swing-tempo' });
  const corr = correctionsPanel(ctx, { compact: true });

  const keys = h('p', { class: 'keys' },
    'Keys: ', kbd('1'), '–', kbd('9'), ' and ', kbd('0'), ' jump to P1–P10 · ', kbd('←'), ' ', kbd('→'), ' one frame · ',
    kbd('Shift'), ' + arrows ten frames · ', kbd('Space'), ' play or pause · ', kbd('S'), ' sets the selected position to this frame');

  const bench = h('aside', { class: 'bench', 'aria-label': 'Positions and corrections' },
    chips, detail, actions, tempoBox);
  const el = h('section', { class: 'view swing-view' },
    head,
    h('div', { class: 'swing-grid' },
      h('div', { class: 'swing-media' }, player.el, keys),
      bench),
    corr.el);

  function select(p, seek) {
    selected = p;
    if (seek) player.seekFrame(st().frames[p]);
    ctx.replaceHash({ view: 'swing', id: swing.id, p });
    for (const a of head.querySelectorAll('.prevnext a')) {
      const target = a.dataset.rel === 'prev' ? prev : next;
      a.setAttribute('href', `#/swing/${target.id}/${p}`);
    }
    draw();
  }

  function setHere() {
    const f = player.frame;
    store.set(swing.id, selected, f);
    const s = st();
    const msg = f === analyzerFrame(swing, selected)
      ? `${selected} is back on the analyzer's frame ${f}.`
      : `${selected} moved to frame ${f}. Tempo updated.`;
    actionNote.textContent = msg + (s.disorder.length ? ` Note: ${s.disorder.join(', ')} now come${s.disorder.length === 1 ? 's' : ''} before the position ahead of it.` : '');
    announce(msg);
  }

  function resetSel() {
    store.reset(swing.id, selected);
    player.seekFrame(st().frames[selected]);
    actionNote.textContent = `${selected} reset to the analyzer's frame ${analyzerFrame(swing, selected)}.`;
    announce(actionNote.textContent);
  }

  function syncChips() {
    const s = st();
    for (const p of P_KEYS) {
      const c = chipEls[p];
      c.btn.setAttribute('aria-pressed', String(p === selected));
      c.btn.classList.toggle('fixed', s.corrected.includes(p));
      c.btn.classList.toggle('here', s.frames[p] === player.frame);
      c.time.textContent = fmtSigned(realSeconds(s.frames.P1, s.frames[p], swing.capture_fps), 2);
      c.btn.setAttribute('aria-label', `${p} ${names[p]}, frame ${s.frames[p]}${s.corrected.includes(p) ? ', corrected' : ''}`);
    }
  }

  function syncActions() {
    const s = st();
    const f = player.frame;
    btnSet.textContent = `Set ${selected} to this frame`;
    btnSet.disabled = f === s.frames[selected];
    btnSet.title = btnSet.disabled ? `${selected} is already on frame ${f}` : `Move ${selected} to frame ${f} (S)`;
    btnReset.textContent = 'Reset to analyzer';
    btnReset.disabled = !s.corrected.includes(selected);
  }

  function draw() {
    const s = st();
    const ev = swing.events.find((e) => e.p === selected);
    const fr = s.frames[selected];
    const isFixed = s.corrected.includes(selected);
    const ref = referencePick(swing, selected);
    const hasRef = Boolean(swing.reference);
    const fps = swing.capture_fps;

    const rows = [
      row('Frame', isFixed
        ? [h('strong', {}, String(fr)), ` your correction (analyzer: ${ev.frame})`]
        : [h('strong', {}, String(fr)), ' analyzer pick'],
      `${fmtSigned(realSeconds(s.frames.P1, fr, fps), secondsDigits(fps))} from address`),
      row('How it was found', cuePlain(ev.cue), ev.cue !== cuePlain(ev.cue) ? `Cue: ${ev.cue}` : null),
      row('Confidence', `${ev.confidence.toFixed(2)} · ${confidenceWord(ev.confidence)}`, 'The analyzer’s own score from 0 to 1.'),
    ];
    if (ref) {
      const diff = fr - ref.frame;
      const what = isFixed ? 'Your correction' : 'The analyzer';
      const txt = diff === 0
        ? `${what} matches this pick exactly.`
        : `${what} is ${Math.abs(diff)} frame${Math.abs(diff) === 1 ? '' : 's'} ${diff < 0 ? 'earlier' : 'later'} (${fmtMs(diff / fps)}).`;
      rows.push(row(ref.label,
        h('strong', {}, `Frame ${ref.frame}`),
        txt,
        h('button', { type: 'button', class: 'link-btn', onclick: () => player.seekFrame(ref.frame) }, 'Show that frame')));
    } else if (hasRef) {
      rows.push(row(swing.reference.label || 'Reference pick', 'None for this position', 'There is no reference pick for this position, so there is nothing to compare.'));
    }

    fill(detail,
      h('h3', { class: 'pos-title' }, h('span', { class: 'pos-p' }, selected), ' ', names[selected]),
      h('p', { class: 'pos-def' }, DEFINITIONS[selected]),
      h('dl', { class: 'metric-list' }, rows));

    const t = s.tempo;
    fill(tempoBox,
      h('h3', { class: 'sub-title' }, 'Tempo for this swing'),
      s.corrected.length ? h('p', { class: 'small accent' }, `Includes your ${s.corrected.length} correction${s.corrected.length === 1 ? '' : 's'}.`) : null,
      s.disorder.length ? h('p', { class: 'warn' }, `${s.disorder.join(', ')} ${s.disorder.length === 1 ? 'is' : 'are'} earlier than the position before. Check your corrections.`) : null,
      h('dl', { class: 'metric-list tight' },
        row('Ratio', h('strong', {}, fmtRatio(t.ratio, 2)), 'backswing ÷ downswing'),
        row('Backswing', fmtSeconds(t.backswing_s), 'P1 to P4'),
        row('Downswing', fmtSeconds(t.downswing_s), 'P4 to P7'),
        row('Takeaway', fmtSeconds(t.takeaway_s), 'P1 to P2'),
        row('Transition', fmtSeconds(t.transition_s), 'P4 to P5'),
        row('Delivery', fmtSeconds(t.delivery_s), 'P5 to P7'),
        row('Release', fmtSeconds(t.release_s), 'P7 to P10')));

    syncChips();
    syncActions();
    player.render();
  }

  function keydown(e) {
    const t = e.target;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (t instanceof HTMLElement && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName)) && !(t.tagName === 'INPUT' && t.type === 'range')) return;
    const k = e.key;
    if (/^[0-9]$/.test(k)) { e.preventDefault(); select(k === '0' ? 'P10' : `P${k}`, true); return; }
    if (k === 'ArrowLeft' || k === 'ArrowRight') { e.preventDefault(); player.step((k === 'ArrowLeft' ? -1 : 1) * (e.shiftKey ? 10 : 1)); return; }
    if (k === ' ' || k === 'Spacebar') { e.preventDefault(); player.toggle(); return; }
    if (k === 's' || k === 'S') { e.preventDefault(); if (player.frame !== st().frames[selected]) setHere(); }
  }

  const off = store.subscribe(draw);
  draw();
  player.seekFrame(st().frames[selected]);

  return {
    el,
    title: () => `Swing ${swing.n} · ${selected}`,
    keydown,
    update(r) {
      if (r.id !== swing.id) return false;
      if (r.p !== selected) select(r.p, true);
      return true;
    },
    destroy() { off(); corr.destroy(); player.destroy(); },
  };
}

function row(label, value, note, extra) {
  return h('div', { class: 'metric-row' },
    h('dt', {}, label),
    h('dd', {}, h('span', { class: 'metric-value' }, value), note ? h('span', { class: 'metric-note' }, note) : null, extra || null));
}

function kbd(k) { return h('kbd', {}, k); }

function missing(id) {
  return {
    el: h('section', { class: 'panel narrow' },
      h('h2', { class: 'view-title', tabindex: '-1' }, 'Swing not found'),
      h('p', {}, `There is no swing called “${id}”. `), h('a', { href: '#/' }, 'See all swings')),
    title: () => 'Swing not found',
  };
}
