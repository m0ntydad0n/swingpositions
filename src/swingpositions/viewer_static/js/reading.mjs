// Plain-language reading of the tempo numbers, computed from data (pure; unit-tested).
import { TYPICAL_BAND, median } from './core.mjs';

const r2 = (v) => v.toFixed(2);
const r1 = (v) => v.toFixed(1);

function quartiles(values) {
  const a = [...values].sort((x, y) => x - y);
  const q = (p) => {
    const i = (a.length - 1) * p;
    const lo = Math.floor(i); const hi = Math.ceil(i);
    return a[lo] + (a[hi] - a[lo]) * (i - lo);
  };
  return [q(0.25), q(0.75)];
}

/** rows: [{ sw: {mode, capture_fps}, tempo: {backswing_s, downswing_s, ratio} }] */
export function tempoSummary(rows) {
  const ok = rows.filter((r) => Number.isFinite(r.tempo.ratio));
  const ratios = ok.map((r) => r.tempo.ratio);
  const by = (mode) => ok.filter((r) => r.sw.mode === mode);
  const group = (list) => ({
    n: list.length,
    ratio: median(list.map((r) => r.tempo.ratio)),
    back: median(list.map((r) => r.tempo.backswing_s)),
    down: median(list.map((r) => r.tempo.downswing_s)),
  });
  const [q1, q3] = ratios.length ? quartiles(ratios) : [null, null];
  return {
    n: ok.length,
    all: group(ok),
    slow: group(by('slow-motion')),
    real: group(by('real-time')),
    realFps: median(by('real-time').map((r) => r.sw.capture_fps)),
    inBand: ratios.filter((v) => v >= TYPICAL_BAND[0] && v <= TYPICAL_BAND[1]).length,
    above: ratios.filter((v) => v > TYPICAL_BAND[1]).length,
    below: ratios.filter((v) => v < TYPICAL_BAND[0]).length,
    q1, q3,
    min: Math.min(...ratios), max: Math.max(...ratios),
  };
}

export function tempoReading(rows, nCorrections = 0) {
  const t = tempoSummary(rows);
  if (!t.n) return ['There are no complete swings to read tempo from.'];
  const out = [];
  if (t.n === 1) {
    const where = t.inBand ? 'inside' : t.above ? 'above' : 'below';
    out.push(`The backswing takes ${r2(t.all.back)} s and the downswing ${r2(t.all.down)} s, about ${r1(t.all.ratio)} to 1. `
      + `That is ${where} the typical 2.5 to 3.5 band.`);
    if (nCorrections) out.push(`These numbers include your ${nCorrections} correction${nCorrections === 1 ? '' : 's'}.`);
    return out;
  }
  out.push(`Across all ${t.n} swings the median backswing is ${r2(t.all.back)} s and the median downswing is ${r2(t.all.down)} s. `
    + `That works out to about ${r1(t.all.ratio)} to 1.`);

  let band = `${t.inBand} of ${t.n} swings sit inside the 2.5 to 3.5 band`;
  if (t.above > t.n / 2) {
    band += `, and ${t.above} are above it. Above the band means the backswing takes longer compared with the downswing. `
      + 'The downswing is quick; the backswing is the unhurried part.';
  } else if (t.below > t.n / 2) {
    band += `, and ${t.below} are below it. Below the band means a short backswing compared with the downswing.`;
  } else {
    band += t.above || t.below ? `; ${t.above} are above it and ${t.below} below.` : '.';
  }
  out.push(band + (t.n >= 4 ? ` The middle half of the swings run from ${r1(t.q1)} to ${r1(t.q3)} to 1 (all of them: ${r1(t.min)} to ${r1(t.max)}).`
    : ` They range from ${r1(t.min)} to ${r1(t.max)} to 1.`));

  if (t.slow.n && t.real.n) {
    const d = Math.abs(t.slow.ratio - t.real.ratio);
    const verdict = d < 0.15 ? 'agree closely' : d < 0.4 ? 'roughly agree' : 'disagree noticeably';
    const step = 1 / (t.realFps || 30);
    out.push(`Slow-mo and real-time clips ${verdict}: a median of ${r2(t.slow.ratio)} to 1 from the ${t.slow.n} slow-mo swing${t.slow.n === 1 ? '' : 's'} `
      + `and ${r2(t.real.ratio)} to 1 from the ${t.real.n} real-time one${t.real.n === 1 ? '' : 's'}. Real-time clips can only measure in ${Math.round(step * 1000)} ms steps, `
      + `so a ${r2(t.real.down)} s downswing there could really be anywhere from about ${r2(t.real.down - step)} to ${r2(t.real.down + step)} s. `
      + 'For fine detail, trust the slow-mo swings more.');
  }
  if (nCorrections) out.push(`These numbers include your ${nCorrections} correction${nCorrections === 1 ? '' : 's'}.`);
  return out;
}
