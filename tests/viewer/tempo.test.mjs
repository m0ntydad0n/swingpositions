import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  P_KEYS, computeTempo, effectiveFrames, listRows, median, modeLabel, modeSplit, outOfOrder, referencePick, swingState,
} from '../../src/swingpositions/viewer_static/js/core.mjs';
import { tempoReading, tempoSummary } from '../../src/swingpositions/viewer_static/js/reading.mjs';
import { fixture, swings } from './helpers.mjs';

const slow = swings.filter((s) => s.mode === 'slow-motion');
const real = swings.filter((s) => s.mode === 'real-time');

test('recomputed tempo matches the analyzer for every swing when nothing is corrected', () => {
  assert.ok(swings.length >= 2);
  for (const s of swings) {
    const t = computeTempo(effectiveFrames(s, {}), s.capture_fps);
    for (const k of Object.keys(s.tempo)) {
      // ratio: Python rounds half-to-even (3.125 -> 3.12), JS rounds half up, so allow one step
      const tol = k === 'ratio' ? 0.0100001 : 0.0006;
      assert.ok(Math.abs(t[k] - s.tempo[k]) <= tol, `${s.id} ${k}: ${t[k]} vs ${s.tempo[k]}`);
    }
  }
});

test('a correction overrides the analyzer frame and tempo is recomputed', () => {
  const s = fixture(); // P1 40, P4 140, P7 170 at 120 fps
  const base = swingState(s, {});
  assert.equal(base.tempo, s.tempo, 'uncorrected swings use the stored tempo');
  const st = swingState(s, { P4: 150 });
  assert.equal(st.frames.P4, 150);
  assert.deepEqual(st.corrected, ['P4']);
  assert.equal(st.tempo.backswing_s, round4(110 / 120));
  assert.equal(st.tempo.downswing_s, round4(20 / 120));
  assert.equal(st.tempo.ratio, 5.5);
  assert.equal(st.tempo.transition_s, round4((158 - 150) / 120));
});

test('real-time swings use their own capture rate for seconds', () => {
  const s = fixture({ capture: 30, frames: 100, ev: [20, 34, 38, 48, 52, 53, 55, 56, 58, 73] });
  const st = swingState(s, { P1: 18 });
  assert.equal(st.tempo.backswing_s, round4(30 / 30));
  assert.equal(st.tempo.downswing_s, round4(7 / 30));
  assert.equal(st.tempo.ratio, 4.29);
  const s240 = fixture({ capture: 240, frames: 600 });
  assert.equal(swingState(s240, { P4: 150 }).tempo.backswing_s, round4(110 / 240));
});

test('a correction equal to the analyzer frame does not count as corrected', () => {
  const s = fixture();
  const st = swingState(s, { P4: 140 });
  assert.deepEqual(st.corrected, []);
});

test('corrections out of range are clamped; non-integers ignored', () => {
  const s = fixture({ frames: 200 });
  assert.equal(effectiveFrames(s, { P10: 999 }).P10, 199);
  assert.equal(effectiveFrames(s, { P10: 12.5 }).P10, 240);
});

test('out-of-order positions are reported and a non-positive downswing gives no ratio', () => {
  const s = fixture();
  const st = swingState(s, { P7: 130 });
  assert.ok(st.disorder.includes('P7'));
  assert.equal(st.tempo.ratio, null);
  assert.deepEqual(outOfOrder(effectiveFrames(s, {})), []);
});

test('reference picks: only whole frames inside the clip, label defaults', () => {
  const s = fixture({ reference: { label: 'Coach', frames: { P1: 41, P2: 9999, P3: 1.5, P4: -1, P7: 171 } } });
  assert.deepEqual(referencePick(s, 'P1'), { frame: 41, label: 'Coach' });
  assert.equal(referencePick(s, 'P2'), null, 'past the end');
  assert.equal(referencePick(s, 'P3'), null, 'not a whole frame');
  assert.equal(referencePick(s, 'P4'), null, 'negative');
  assert.equal(referencePick(s, 'P5'), null, 'absent');
  assert.deepEqual(referencePick(fixture({ reference: { frames: { P7: 171 } } }), 'P7'), { frame: 171, label: 'Reference pick' });
  assert.equal(referencePick(fixture(), 'P7'), null, 'no reference at all');
  // the demo data carries the planted positions as its reference
  for (const sw of swings) {
    for (const p of P_KEYS) {
      const r = referencePick(sw, p);
      if (r) assert.ok(r.frame >= 0 && r.frame < sw.frames);
    }
  }
});

test('list rows filter, sort, and reflect corrections', () => {
  const all = listRows(swings, {}, 'all', 'order');
  assert.equal(all.length, swings.length);
  assert.deepEqual(all.map((r) => r.swing.n), swings.map((s) => s.n).sort((a, b) => a - b));
  assert.equal(listRows(swings, {}, 'slow-motion').length, slow.length);
  assert.equal(listRows(swings, {}, 'real-time').length, real.length);
  const byRatio = listRows(swings, {}, 'all', 'ratio').map((r) => r.tempo.ratio);
  assert.deepEqual(byRatio, [...byRatio].sort((a, b) => a - b));
  const byDown = listRows(swings, {}, 'all', 'downswing').map((r) => r.tempo.downswing_s);
  assert.deepEqual(byDown, [...byDown].sort((a, b) => a - b));
  const s1 = swings[0];
  const p4 = s1.events.find((e) => e.p === 'P4').frame;
  const corrected = listRows(swings, { [s1.id]: { P4: p4 + 12 } }, 'all', 'order')[0];
  assert.ok(corrected.tempo.backswing_s > s1.tempo.backswing_s);
  assert.deepEqual(corrected.corrected, ['P4']);
});

test('mode labels carry the capture rate', () => {
  assert.equal(modeLabel(fixture()), 'Slow-mo 120');
  assert.equal(modeLabel(fixture({ capture: 240 })), 'Slow-mo 240');
  assert.equal(modeLabel(fixture({ capture: 30 })), 'Real-time 30');
  assert.equal(modeLabel(fixture(), true), 'Slow-mo');
});

test('median', () => {
  assert.equal(median([3, 1, 2]), 2);
  assert.equal(median([4, 1, 2, 3]), 2.5);
  assert.equal(median([]), null);
  assert.equal(median([null, 5, NaN]), 5);
});

test('tempo reading is computed from the data', () => {
  const rows = swings.map((sw) => ({ sw, tempo: sw.tempo }));
  const t = tempoSummary(rows);
  const n = swings.length;
  assert.equal(t.n, n);
  assert.equal(t.slow.n + t.real.n, n);
  assert.equal(t.inBand + t.above + t.below, n);
  const text = tempoReading(rows, 0).join(' ');
  assert.match(text, new RegExp(`median backswing is ${t.all.back.toFixed(2)} s`));
  assert.match(text, new RegExp(`${t.inBand} of ${n} swings`));
  assert.match(text, new RegExp(`${slow.length} slow-mo swing`));
  assert.match(text, /33 ms steps/);
  assert.doesNotMatch(text, /correction/);
  assert.match(tempoReading(rows, 2).join(' '), /include your 2 corrections/);
});

test('tempo reading uses the real-time clips\' own frame step', () => {
  const a = fixture();
  const b = fixture({ capture: 60, frames: 200, ev: [10, 40, 50, 64, 68, 70, 72, 74, 78, 110] });
  const rows = [a, b].map((sw) => ({ sw, tempo: computeTempo(effectiveFrames(sw), sw.capture_fps) }));
  assert.match(tempoReading(rows).join(' '), /17 ms steps/);
});

test('a single swing reads as one swing, not a median', () => {
  const sw = fixture();
  const rows = [{ sw, tempo: computeTempo(effectiveFrames(sw), sw.capture_fps) }];
  const text = tempoReading(rows).join(' ');
  assert.match(text, /^The backswing takes 0\.83 s and the downswing 0\.25 s, about 3\.3 to 1\. That is inside the typical/);
  assert.doesNotMatch(text, /median|all 1|middle half/);
  const few = [fixture(), fixture({ ev: [40, 90, 105, 150, 158, 165, 170, 179, 190, 240] })].map((s) => ({ sw: s, tempo: computeTempo(effectiveFrames(s), s.capture_fps) }));
  assert.match(tempoReading(few).join(' '), /They range from 3\.3 to 5\.5 to 1\./);
});

test('mode split leaves out empty groups', () => {
  assert.equal(modeSplit([fixture()]), 'filmed in slow motion');
  assert.equal(modeSplit([fixture(), fixture()]), 'all in slow motion');
  assert.equal(modeSplit([fixture({ capture: 30 })]), 'filmed at normal speed');
  assert.equal(modeSplit([fixture(), fixture({ capture: 30 }), fixture()]), '2 in slow motion, 1 at normal speed');
});

function round4(v) { return Math.round(v * 1e4) / 1e4; }
