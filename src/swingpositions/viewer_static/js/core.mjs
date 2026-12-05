// Pure logic: frame/time math, effective frames with corrections, tempo, stats, import validation,
// routing. No DOM access here so it runs under `node --test` unchanged.

export const TIMELINE_FPS = 30;
export const P_KEYS = ['P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9', 'P10'];
export const TYPICAL_BAND = [2.5, 3.5];
export const MODES = ['slow-motion', 'real-time'];

export const SHORT_NAMES = {
  P1: 'Address', P2: 'Shaft back', P3: 'Arm back', P4: 'Top', P5: 'Arm down',
  P6: 'Shaft down', P7: 'Impact', P8: 'Shaft through', P9: 'Arm through', P10: 'Finish',
};

export const DEFINITIONS = {
  P1: 'Set up and still, club behind the ball, a moment before it starts back.',
  P2: 'On the way back, the shaft is level with the ground for the first time.',
  P3: 'On the way back, the lead arm is level with the ground.',
  P4: 'The top: the club has finished going back and is about to start down.',
  P5: 'On the way down, the lead arm is level with the ground again.',
  P6: 'On the way down, the shaft is level with the ground, club still behind the hands.',
  P7: 'Impact: the club meets the ball.',
  P8: 'Just after impact, the shaft is level with the ground again.',
  P9: 'In the follow-through, the trail arm is level with the ground.',
  P10: 'The finish: everything has come to rest, balanced on the lead side.',
};

// The analyzer's cues, said plainly. Unknown cues fall back to the raw text.
export const CUE_PLAIN = {
  'hands at rest just before the takeaway': 'The hands were still, in the last frame before they started back.',
  'clubhead passes hand height (shaft end-on, bridged)': 'The clubhead passed the height of the hands. From this camera angle the shaft points almost straight at the lens here, so the tracker filled that moment from the frames either side.',
  'clubhead passes hand height': 'The clubhead passed the height of the hands.',
  'lead wrist rises to lead-shoulder height': 'The lead wrist rose to the height of the lead shoulder.',
  'middle of the pause at the top': 'The hands paused at the top; this is the middle of that pause.',
  'hands drop through lead-arm-parallel height': 'The hands dropped back through the height where the lead arm is level.',
  'hands lowest point': 'The hands reached their lowest point.',
  'shaft points up in the follow-through': 'The shaft pointed up in the follow-through.',
  'trail wrist rises to trail-shoulder height': 'The club could not be read here, so the analyzer used the trail wrist reaching shoulder height.',
  'body and club come to rest': 'The body and the club stopped moving.',
  'clip ends before the finish settles': 'The video ends before the finish settles, so this is the last frame. Check it by eye.',
  'hand height (club not trackable)': 'The club could not be tracked here, so the analyzer used the hand height instead.',
};

export function cuePlain(cue) {
  return CUE_PLAIN[cue] || cue || 'No cue recorded.';
}

export function confidenceWord(c) {
  if (typeof c !== 'number') return 'unknown';
  if (c >= 0.85) return 'high';
  if (c >= 0.75) return 'fair';
  return 'a judgement call';
}

// ---- frame / time math -------------------------------------------------------------------

/** Seek target that lands squarely on frame f: frame f is shown during [f/fps, (f+1)/fps). */
export function frameToTime(f, fps = TIMELINE_FPS) {
  return (f + 0.5) / fps;
}

/** Frame displayed at media time t, clamped to the clip. */
export function timeToFrame(t, frames, fps = TIMELINE_FPS) {
  const f = Math.floor(t * fps + 1e-6);
  return clamp(f, 0, Math.max(0, frames - 1));
}

/**
 * Frame from a requestVideoFrameCallback mediaTime. mediaTime is the frame's own start timestamp
 * (f/fps), but browsers round it to whole microseconds, which can land a hair *below* f/fps (more
 * than the 1e-6 frame slack above allows). Rounding to the nearest frame is exact for timestamps.
 */
export function mediaTimeToFrame(mediaTime, frames, fps = TIMELINE_FPS) {
  return clamp(Math.round(mediaTime * fps), 0, Math.max(0, frames - 1));
}

/** Real elapsed seconds from stored frame a to b (120 fps capture: one stored frame is 1/120 s). */
export function realSeconds(a, b, captureFps) {
  return (b - a) / captureFps;
}

export function clamp(v, lo, hi) {
  return Math.min(hi, Math.max(lo, v));
}

/**
 * Playback rates that make two clips run at the same real-world speed. A clip at rate 1 plays
 * timeline/capture times real speed, so the clip that is slowed down more plays at `speed` and the
 * other one is slowed to match it.
 */
export function syncedRates(speed, captureA, captureB, timelineA = TIMELINE_FPS, timelineB = TIMELINE_FPS) {
  const slowA = captureA / timelineA;
  const slowB = captureB / timelineB;
  const top = Math.max(slowA, slowB);
  return [speed * slowA / top, speed * slowB / top];
}

/** Length of one captured frame in milliseconds (8.3 ms at 120 fps, 33 ms at 30 fps). */
export function frameMs(captureFps) {
  return 1000 / captureFps;
}

/** Decimal places worth showing for real seconds at a capture rate. */
export function secondsDigits(captureFps) {
  return captureFps >= 100 ? 3 : 2;
}

// ---- corrections & effective frames ------------------------------------------------------

/** Frame per P for a swing, corrections winning over the analyzer. */
export function effectiveFrames(swing, corr = {}) {
  const out = {};
  for (const e of swing.events) {
    const c = corr && Number.isInteger(corr[e.p]) ? corr[e.p] : null;
    out[e.p] = c !== null ? clamp(c, 0, swing.frames - 1) : e.frame;
  }
  return out;
}

export function round(v, d) {
  const k = 10 ** d;
  return Math.round(v * k) / k;
}

/** Tempo from (effective) frames; same definitions the analyzer uses. */
export function computeTempo(frames, captureFps) {
  const s = (a, b) => realSeconds(frames[a], frames[b], captureFps);
  const backswing = s('P1', 'P4');
  const downswing = s('P4', 'P7');
  return {
    backswing_s: round(backswing, 4),
    downswing_s: round(downswing, 4),
    ratio: downswing > 0 && backswing > 0 ? round(backswing / downswing, 2) : null,
    takeaway_s: round(s('P1', 'P2'), 4),
    transition_s: round(s('P4', 'P5'), 4),
    delivery_s: round(s('P5', 'P7'), 4),
    release_s: round(s('P7', 'P10'), 4),
  };
}

export function outOfOrder(frames) {
  const bad = [];
  for (let i = 1; i < P_KEYS.length; i++) {
    if (frames[P_KEYS[i]] < frames[P_KEYS[i - 1]]) bad.push(P_KEYS[i]);
  }
  return bad;
}

/** Everything the views need for one swing, with corrections applied. */
export function swingState(swing, corr = {}) {
  const frames = effectiveFrames(swing, corr);
  const corrected = P_KEYS.filter((p) => corr && Number.isInteger(corr[p]) && corr[p] !== analyzerFrame(swing, p));
  const tempo = corrected.length ? computeTempo(frames, swing.capture_fps) : swing.tempo;
  return { frames, tempo, corrected, disorder: outOfOrder(frames) };
}

export function analyzerFrame(swing, p) {
  const e = swing.events.find((x) => x.p === p);
  return e ? e.frame : null;
}

/** A person's reference pick for a position ({frame, label}), or null when there is none. */
export function referencePick(swing, p) {
  const r = swing.reference;
  if (!r || !r.frames || typeof r.frames !== 'object' || !P_KEYS.includes(p)) return null;
  const f = r.frames[p];
  if (!Number.isInteger(f) || f < 0 || f >= swing.frames) return null;
  return { frame: f, label: typeof r.label === 'string' && r.label.trim() ? r.label.trim() : 'Reference pick' };
}

// ---- stats --------------------------------------------------------------------------------

export function median(values) {
  const a = values.filter((v) => typeof v === 'number' && Number.isFinite(v)).sort((x, y) => x - y);
  if (!a.length) return null;
  const m = a.length >> 1;
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

// ---- formatting ---------------------------------------------------------------------------

export function fmtSeconds(s, digits = 2) {
  if (s === null || s === undefined || !Number.isFinite(s)) return '–';
  return `${s.toFixed(digits)} s`;
}

export function fmtSigned(s, digits = 2) {
  if (!Number.isFinite(s)) return '–';
  const sign = s > 0 ? '+' : s < 0 ? '−' : '';
  return `${sign}${Math.abs(s).toFixed(digits)} s`;
}

export function fmtRatio(r, digits = 1) {
  return r === null || r === undefined || !Number.isFinite(r) ? '–' : `${r.toFixed(digits)} : 1`;
}

export function fmtMs(s) {
  return `${Math.round(Math.abs(s) * 1000)} ms`;
}

export function isSlow(swing) {
  return swing.mode === 'slow-motion';
}

/** "in slow motion" / "at normal speed" split of a list of swings, without zero parts. */
export function modeSplit(swings) {
  const n = swings.length;
  const slow = swings.filter(isSlow).length;
  const real = n - slow;
  if (slow && real) return `${slow} in slow motion, ${real} at normal speed`;
  const what = slow ? 'in slow motion' : 'at normal speed';
  return n === 1 ? `filmed ${what}` : `all ${what}`;
}

/** 'Slow-mo 120' / 'Real-time 30' (short: 'Slow-mo' / 'Real-time'). */
export function modeLabel(swing, short = false) {
  const base = isSlow(swing) ? 'Slow-mo' : 'Real-time';
  return short ? base : `${base} ${swing.capture_fps}`;
}

// ---- sorting & filtering ------------------------------------------------------------------

export const SORTS = {
  order: { label: 'Swing order', key: (s) => s.swing.n },
  ratio: { label: 'Tempo ratio', key: (s) => s.tempo.ratio ?? Infinity },
  backswing: { label: 'Backswing time', key: (s) => s.tempo.backswing_s },
  downswing: { label: 'Downswing time', key: (s) => s.tempo.downswing_s },
};
export const FILTERS = { all: 'All swings', 'slow-motion': 'Slow-mo only', 'real-time': 'Real-time only' };

export function listRows(swings, corrections, filter = 'all', sort = 'order') {
  const rows = swings
    .filter((s) => filter === 'all' || s.mode === filter)
    .map((swing) => ({ swing, ...swingState(swing, corrections[swing.id] || {}) }));
  const key = (SORTS[sort] || SORTS.order).key;
  return rows.sort((a, b) => key(a) - key(b) || a.swing.n - b.swing.n);
}

// ---- corrections import / export ----------------------------------------------------------

export const EXPORT_KIND = 'swing-positions-corrections';

export function exportPayload(corrections, now = new Date()) {
  const clean = {};
  for (const id of Object.keys(corrections).sort()) {
    const c = corrections[id];
    if (c && Object.keys(c).length) clean[id] = { ...c };
  }
  return { kind: EXPORT_KIND, version: 1, exported: now.toISOString(), corrections: clean };
}

/**
 * Validate an imported corrections file. Accepts the export wrapper or a bare
 * { swingId: { P4: frame } } map. Returns { ok, corrections, count, error }.
 */
export function validateImport(raw, swings) {
  let obj = raw;
  if (typeof raw === 'string') {
    try { obj = JSON.parse(raw); } catch { return fail('This file is not valid JSON.'); }
  }
  if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return fail('Expected a JSON object of corrections.');
  if ('kind' in obj || 'corrections' in obj) {
    if (obj.kind !== EXPORT_KIND) return fail(`This does not look like a corrections export (kind should be "${EXPORT_KIND}").`);
    if (obj.version !== 1) return fail(`Unsupported corrections version: ${String(obj.version)}.`);
    obj = obj.corrections;
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return fail('The "corrections" field must be an object.');
  }
  const byId = new Map(swings.map((s) => [s.id, s]));
  const out = {};
  let count = 0;
  for (const [id, entry] of Object.entries(obj)) {
    const swing = byId.get(id);
    if (!swing) return fail(`Unknown swing id "${id}". Nothing was imported.`);
    if (!entry || typeof entry !== 'object' || Array.isArray(entry)) return fail(`Corrections for ${id} must be an object like {"P4": 150}.`);
    for (const [p, f] of Object.entries(entry)) {
      if (!P_KEYS.includes(p)) return fail(`"${p}" on ${id} is not a position (use P1 to P10).`);
      if (!Number.isInteger(f) || f < 0 || f >= swing.frames) {
        return fail(`${id} ${p}: frame must be a whole number from 0 to ${swing.frames - 1}.`);
      }
      (out[id] ||= {})[p] = f;
      count++;
    }
  }
  if (!count) return fail('The file has no corrections in it.');
  return { ok: true, corrections: out, count, swings: Object.keys(out).length };

  function fail(error) { return { ok: false, error }; }
}

// ---- routing ------------------------------------------------------------------------------

const ID_RE = /^[A-Za-z0-9_-]{1,64}$/;

export function parseRoute(hash) {
  const h = String(hash || '').replace(/^#/, '');
  const parts = h.split('/').filter(Boolean).map((x) => { try { return decodeURIComponent(x); } catch { return ''; } });
  const [view, a, b] = parts;
  const p = (x) => (P_KEYS.includes(String(x || '').toUpperCase()) ? String(x).toUpperCase() : null);
  if (!view || view === 'swings') return { view: 'list' };
  if (view === 'swing' && ID_RE.test(a || '')) return { view: 'swing', id: a, p: p(b) || 'P1' };
  if (view === 'gallery') return { view: 'gallery', p: p(a) || 'P1' };
  if (view === 'tempo') return { view: 'tempo' };
  if (view === 'about') return { view: 'about' };
  if (view === 'coach') return { view: 'coach' };
  if (view === 'knowledge') return { view: 'knowledge', id: ID_RE.test(a || '') ? a : null };
  if (view === 'compare') {
    return { view: 'compare', a: ID_RE.test(a || '') ? a : null, b: ID_RE.test(b || '') ? b : null, p: p(parts[3]) || null };
  }
  return { view: 'notfound', hash: h };
}

export function formatRoute(r) {
  const e = encodeURIComponent;
  switch (r.view) {
    case 'swing': return `#/swing/${e(r.id)}/${r.p || 'P1'}`;
    case 'gallery': return `#/gallery/${r.p || 'P1'}`;
    case 'tempo': return '#/tempo';
    case 'about': return '#/about';
    case 'coach': return '#/coach';
    case 'knowledge': return r.id ? `#/knowledge/${e(r.id)}` : '#/knowledge';
    case 'compare': {
      if (!r.a || !r.b) return '#/compare';
      return `#/compare/${e(r.a)}/${e(r.b)}${r.p ? `/${r.p}` : ''}`;
    }
    default: return '#/';
  }
}

// ---- site settings ------------------------------------------------------------------------

/** The optional back link from data.site.back_link, only if it is a relative or http(s) URL. */
export function backLink(site) {
  const b = site && site.back_link;
  if (!b || typeof b.href !== 'string' || typeof b.label !== 'string' || !b.label.trim() || !b.href.trim()) return null;
  const href = b.href.trim();
  if (/^[a-z][a-z0-9+.-]*:/i.test(href) && !/^https?:\/\//i.test(href)) return null; // javascript:, data:, ...
  if (/^\/\//.test(href) || /[\s\\]/.test(href)) return null;
  return { href, label: b.label.trim() };
}

/** Site title from data.site.title, defaulting to "Swing positions". */
export function siteTitle(site) {
  const t = site && typeof site.title === 'string' ? site.title.trim() : '';
  return t || 'Swing positions';
}

// ---- accuracy table -----------------------------------------------------------------------

/** Well-formed rows of data.accuracy, or null when the section is absent or empty. */
export function accuracyRows(acc) {
  if (!acc || !Array.isArray(acc.rows)) return null;
  const rows = acc.rows.filter((r) => r && P_KEYS.includes(r.p) && Number.isInteger(r.n) && Number.isFinite(r.mae)
    && Number.isFinite(r.capture_fps) && ['within1', 'within2', 'within3'].every((k) => Number.isFinite(r[k])));
  return rows.length ? rows : null;
}
