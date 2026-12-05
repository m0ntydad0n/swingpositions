// Coach Brain data helpers (pure, no DOM; unit-tested under node --test).
//
// data.json may carry coach: {report, knowledge} (paths written by `swingpositions viewer --coach-report`).

export const CLUB_LABEL = { driver: 'Driver', fairway: 'Fairway wood', iron: 'Iron' };

export function clubLabel(club) {
  return CLUB_LABEL[club] || 'Club unknown';
}

export const STATUS_ORDER = ['priority', 'supporting', 'strength', 'watch', 'clear', 'not_shown'];

export const STATUS_LABEL = {
  priority: 'The one thing', supporting: 'Also worth knowing', strength: "What's working", watch: 'Keep an eye on',
  clear: 'Checked and clean', not_shown: 'Not shown this session',
};

/** True when data.json points at a coach report and its knowledge library. */
export function hasCoach(data) {
  const c = data && data.coach;
  return Boolean(c && typeof c.report === 'string' && typeof c.knowledge === 'string');
}

/** Group findings by status in display order. */
export function groupFindings(report) {
  const out = {};
  for (const st of STATUS_ORDER) out[st] = [];
  for (const f of report.findings || []) (out[f.status] ||= []).push(f);
  return out;
}

/** The band to draw for one swing's value: same-club group if there are enough baseline swings, else all. */
export function bandFor(report, metric, club) {
  const b = report.bands?.[metric];
  if (!b) return null;
  const g = club && b[club] && b[club].n >= 5 ? club : (club && ['driver', 'fairway'].includes(club) && b.long ? 'long' : 'all');
  return b[g] ? { group: g, ...b[g] } : null;
}

/**
 * Rows for a "your value vs your baseline band" strip: one per swing that has the metric.
 * Returns { rows: [{swingId, n, club, value, band}], min, max } with a padded axis.
 */
export function trendRows(report, metric, swings) {
  const rows = [];
  for (const s of report.swings || []) {
    const v = s.metrics?.[metric] ?? s.tempo?.[metric];
    if (typeof v !== 'number') continue;
    const sw = swings.find((x) => x.id === s.id);
    rows.push({ swingId: s.id, n: sw ? sw.n : s.n, club: s.club, value: v, band: bandFor(report, metric, s.club) });
  }
  const xs = rows.flatMap((r) => [r.value, r.band?.p10, r.band?.p90]).filter((x) => typeof x === 'number');
  if (!xs.length) return { rows, min: 0, max: 1 };
  let min = Math.min(...xs); let max = Math.max(...xs);
  const pad = (max - min || Math.abs(max) || 1) * 0.12;
  min -= pad; max += pad;
  return { rows, min, max };
}

/** Plain words for where a value sits against the golfer's own band. */
export function bandWords(value, band) {
  if (!band || typeof value !== 'number') return '';
  if (value > band.p90) return 'above 9 in 10 of your baseline swings';
  if (value < band.p10) return 'below 9 in 10 of your baseline swings';
  if (value > band.q3) return 'above your middle half';
  if (value < band.q1) return 'below your middle half';
  return 'inside your middle half';
}

export function fmtNum(v, unit) {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '–';
  if (unit === 's') return `${v.toFixed(2)} s`;
  if (unit === 'deg') return `${v.toFixed(1)}°`;
  if (unit === 'T') return `${v.toFixed(2)} T`;
  if (unit === ':1') return `${v.toFixed(2)} : 1`;
  if (unit === '%') return `${v.toFixed(1)}%`;
  return String(Math.round(v * 1000) / 1000);
}

/** Knowledge-base filter. */
export function filterFaults(kb, filter) {
  const f = kb.faults || [];
  if (filter === 'dtl') return f.filter((x) => x.kind === 'fault' && x.view_required !== 'face_on' && x.detector);
  if (filter === 'face_on') return f.filter((x) => x.view_required === 'face_on');
  if (filter === 'strengths') return f.filter((x) => x.kind === 'strength');
  if (filter === 'not_measured') return f.filter((x) => !x.detector);
  return f;
}

/** Safe external link check for data-provided URLs (http/https only). */
export function safeUrl(u) {
  return typeof u === 'string' && /^https?:\/\/[^\s"<>]+$/.test(u) ? u : null;
}

/** "his"/"him" in engine text -> "your"/"you" (the page talks to the golfer). */
export function you(t) {
  return String(t || '').replace(/\bhis\b/g, 'your').replace(/\bHis\b/g, 'Your').replace(/\bhim\b/g, 'you');
}
