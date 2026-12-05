// Coach tab: the Coach Brain report (priority, strengths, comparison with your baseline or the research, drills with
// sources, next session, limits). Data: data.coach.report + data.coach.knowledge. All coach wording (a coach's name,
// ball-flight lines) comes from the report, which comes from your own profiles; nothing is hard-coded here.
import { h, s, fill } from '../dom.mjs';
import { bandWords, clubLabel, fmtNum, groupFindings, safeUrl, STATUS_LABEL, trendRows, you } from '../coach-data.mjs';

export function coachView(ctx) {
  const body = h('div', { class: 'coach-body' }, h('p', { class: 'loading' }, 'Loading the coach report…'));
  const sub = h('p', { class: 'view-sub' }, 'One priority at a time, measured from your swings and checked against the research.');
  const el = h('section', { class: 'view coach-view' },
    h('div', { class: 'view-head' }, h('div', {}, h('h2', { class: 'view-title', tabindex: '-1' }, 'Coach'), sub)),
    body);
  let alive = true;
  Promise.all([ctx.loadCoach(), ctx.loadKnowledge()]).then(([rep, kb]) => {
    if (!alive) return;
    if (!rep) { fill(body, h('p', { class: 'panel narrow' }, 'This site has no coach report.')); return; }
    if (rep.wording?.coach_plan) sub.textContent += ` ${rep.wording.coach_plan}`;
    fill(body, render(ctx, rep, kb));
  }).catch((e) => { if (alive) fill(body, h('p', { class: 'load-error' }, `The coach report did not load (${e.message}). Reload to try again.`)); });
  return { el, title: () => 'Coach', destroy() { alive = false; } };
}

function render(ctx, r, kb) {
  const G = groupFindings(r);
  const kbF = new Map((kb?.faults || []).map((f) => [f.id, f]));
  const M = kb?.metrics || {};
  const S = r.session;
  const sw = (id) => ctx.byId.get(id);

  const head = h('div', { class: 'coach-head' },
    h('p', { class: 'coach-headline' }, r.headline),
    S.provisional ? h('p', { class: 'provisional' }, h('strong', {}, 'Provisional. '), S.provisional_note) : null,
    h('dl', { class: 'stat-strip coach-stats' },
      stat('Swings used', String(S.swings_used)),
      stat('Clubs', Object.entries(S.clubs).map(([c, n]) => `${n} ${clubLabel(c === 'unknown' ? null : c).toLowerCase()}`).join(', ')),
      stat('Tempo', `${fmtNum(S.tempo.backswing_s.median, 's')} / ${fmtNum(S.tempo.downswing_s.median, 's')}`),
      stat('Ratio', fmtNum(S.tempo.ratio.median, ':1'))),
    h('p', { class: 'small muted' }, S.comparison));

  const why = r.priority ? h('p', { class: 'coach-why' }, h('strong', {}, 'Why this one: '), you(r.priority_reason)) : null;
  const main = [...G.priority, ...G.supporting].map((f) => focusCard(f, kbF.get(f.id), M, r, sw));

  const strengths = G.strength.length ? h('section', { class: 'coach-sec' },
    h('h3', { class: 'sub-title dark' }, STATUS_LABEL.strength),
    h('ul', { class: 'strength-list' }, G.strength.map((f) => h('li', { class: 'strength' },
      h('div', {}, h('strong', {}, f.name), h('span', { class: 'muted small' }, ` · ${f.flagged} of ${f.of} swing${f.of === 1 ? '' : 's'}`),
        h('p', { class: 'small' }, you(kbF.get(f.id)?.summary || kbF.get(f.id)?.evidence?.[0]?.claim || ''))),
      evidenceLinks(f, sw, 1))))) : null;

  const metrics = [];
  for (const f of [...G.priority, ...G.supporting]) if (!f.metric.startsWith('session:')) metrics.push(f.metric);
  metrics.push('downswing_s', 'ratio');
  for (const p of r.progress || []) if (metrics.length < 7 && !metrics.includes(p.metric)) metrics.push(p.metric);
  const trend = r.bands ? h('section', { class: 'coach-sec' },
    h('h3', { class: 'sub-title dark' }, 'Compared with your baseline'),
    h('p', { class: 'note' }, `Each dot is one swing; the bands are ${r.baseline?.label || 'your baseline swings'} with the same club where there are enough (dark: middle half, light: 8 in 10, line: median).`),
    h('div', { class: 'trend-grid' }, metrics.map((m) => trendCard(r, m, M[m] || {}, ctx.swings))),
    progressList(r, M)) : researchList(r, metrics, M);

  const watch = G.watch.length ? h('section', { class: 'coach-sec' },
    h('h3', { class: 'sub-title dark' }, STATUS_LABEL.watch),
    h('ul', { class: 'watch-list' }, G.watch.map((f) => h('li', {},
      h('a', { href: `#/knowledge/${f.id}` }, f.name), ` · ${f.flagged} of ${f.of} swings · confidence ${f.confidence.level}`,
      f.ball_flight.link === 'opposite' ? h('span', { class: 'muted small' }, ' · opposite of your measured miss, low priority') : null)))) : null;

  const clean = h('section', { class: 'coach-sec two-col' },
    h('div', {},
      h('h3', { class: 'sub-title dark' }, STATUS_LABEL.clear),
      G.clear.length ? h('ul', { class: 'plain-list' }, G.clear.map((f) => h('li', {}, h('a', { href: `#/knowledge/${f.id}` }, f.name),
        f.note ? h('span', { class: 'muted small' }, ` · ${f.note}`) : null))) : h('p', { class: 'small muted' }, 'None this time.')),
    h('div', {},
      h('h3', { class: 'sub-title dark' }, 'Not checked'),
      h('ul', { class: 'plain-list' }, (r.not_checked || []).map((x) => h('li', {}, h('a', { href: `#/knowledge/${x.id}` }, x.name), h('span', { class: 'muted small' }, ` · ${x.reason}`)))),
      h('p', { class: 'small muted' }, S.face_on_note)));

  const next = h('section', { class: 'coach-sec' },
    h('h3', { class: 'sub-title dark' }, 'Next session'),
    h('div', { class: 'two-col' },
      h('div', {}, h('h4', {}, 'How to film it'), h('ul', { class: 'check-list' }, r.next_session.capture.map((c) => h('li', {}, c)))),
      h('div', {}, h('h4', {}, 'What to measure next time'),
        h('ul', { class: 'check-list' }, r.next_session.measure_next.map((m) => h('li', {},
          h('strong', {}, M[m.metric]?.label || m.label), m.baseline_median != null ? ` (your baseline median ${fmtNum(m.baseline_median, M[m.metric]?.unit)})` : '', `. ${m.target}`))),
        h('p', { class: 'small' }, r.next_session.coach))));

  const how = h('section', { class: 'coach-sec how' },
    h('h3', { class: 'sub-title dark' }, 'How Coach Brain works, and its limits'),
    h('ul', { class: 'plain-list' }, r.how_it_works.map((x) => h('li', {}, you(x)))),
    h('p', { class: 'small' }, 'Never claimed from video: ', r.limits.map((x) => x.replace(/\.$/, '')).join('; '), '.'),
    h('p', { class: 'small' }, h('a', { href: '#/knowledge' }, 'Open the knowledge library'), ' for every characteristic, its sources and where coaches disagree.'));

  return [head, why, main.length ? h('div', { class: 'focus-grid' }, main) : null, strengths, trend, watch, clean, next, how];
}

function stat(label, value) {
  return h('div', { class: 'stat' }, h('dt', { class: 'lbl' }, label), h('dd', {}, value));
}

function focusCard(f, kf, M, r, sw) {
  const unit = M[f.metric]?.unit;
  const def = kf?.definition ? kf.definition.split(/(?<=\.)\s/)[0] : '';
  const vsB = f.vs_baseline;
  const W = r.wording || {};
  const facts = [];
  if (f.value_median != null) facts.push(['Measured', `${M[f.metric]?.label || f.metric_label}: ${fmtNum(f.value_median, unit)}${f.approx_inches != null ? ` (about ${f.approx_inches} in)` : ''}`]);
  if (f.research_line) facts.push(['Research line', `${fmtNum(f.research_line.value, unit)} (${f.research_line.source}) · past it on ${f.research_flagged} of ${f.of}`]);
  if (vsB?.percentiles?.length) facts.push(['Vs your baseline', `${f.vs_baseline_word ? `${f.vs_baseline_word} · ` : ''}percentile ${vsB.percentiles.join(', ')} against your ${vsB.group === 'club-matched' ? 'same-club' : vsB.group} swings`]);
  facts.push(['Confidence', `${f.confidence.level} · ${f.confidence.threshold_sources.join(', ')} threshold · ${f.confidence.n_swings} swing${f.confidence.n_swings === 1 ? '' : 's'}`]);
  return h('article', { class: `focus-card status-${f.status}` },
    h('p', { class: 'focus-kicker' }, STATUS_LABEL[f.status], f.provisional ? ' · provisional' : ''),
    h('h3', { class: 'focus-title' }, f.name),
    def ? h('p', { class: 'focus-def' }, def) : null,
    h('dl', { class: 'facts' }, facts.map(([k, v]) => h('div', { class: 'fact' }, h('dt', {}, k), h('dd', {}, v)))),
    h('div', { class: 'evidence' }, h('p', { class: 'lbl' }, 'See it on video'), evidenceLinks(f, sw, 3)),
    f.status === 'priority' ? h('p', { class: 'focus-note' }, h('strong', {}, 'Ball flight: '), you(f.ball_flight.note), W.ball_flight_card ? ` ${W.ball_flight_card}` : '') : null,
    f.coach_link && W.coach_card ? h('p', { class: 'focus-note' }, h('strong', {}, `${W.coach_card.label}: `), `fits ${f.coach_link}. ${W.coach_card.suffix}`) : null,
    f.coach_avoid?.length ? h('p', { class: 'focus-note small' }, h('strong', {}, 'Your coach asked to avoid: '), f.coach_avoid.join('; ')) : null,
    f.upstream_check ? h('p', { class: 'focus-note small' }, f.upstream_check) : null,
    f.drills?.length ? h('div', { class: 'drills' }, h('p', { class: 'lbl' }, 'Drills'), h('ul', { class: 'drill-list' }, f.drills.map(drillCard))) : null,
    f.disagreements?.length ? h('details', { class: 'small' }, h('summary', {}, 'Where coaches disagree'),
      f.disagreements.map((d) => h('p', {}, h('strong', {}, d.topic), `. ${d.how_to_handle}`))) : null,
    f.do_not_conclude?.length ? h('details', { class: 'small' }, h('summary', {}, 'What not to conclude'),
      h('ul', { class: 'plain-list' }, f.do_not_conclude.map((x) => h('li', {}, x)))) : null,
    h('p', { class: 'small' }, h('a', { href: `#/knowledge/${f.id}` }, 'Sources and background')));
}

function evidenceLinks(f, sw, k) {
  return h('div', { class: 'ev-links' }, (f.evidence || []).slice(0, k).map((e) => {
    const s = sw(e.swing_id);
    const label = `Swing ${s ? s.n : e.swing_n}${e.club ? ` · ${clubLabel(e.club)}` : ''} at ${e.p}`;
    if (!s) return h('span', { class: 'btn-link ev' }, label);
    return h('a', { class: 'btn-link ev', href: `#/swing/${encodeURIComponent(e.swing_id)}/${e.p}`, title: `Opens the swing on frame ${e.viewer_frame ?? e.frame}` }, label);
  }));
}

function drillCard(d) {
  const url = safeUrl(d.url);
  return h('li', { class: 'drill' },
    h('p', {}, h('strong', {}, d.name), h('span', { class: 'muted small' }, ` · ${d.source}${d.kind === 'body' ? ' · body work' : ''}`)),
    h('p', { class: 'small' }, d.how),
    url ? h('a', { class: 'small', href: url, target: '_blank', rel: 'noopener noreferrer' }, 'Source ↗') : null);
}

function researchList(r, metrics, M) {
  const F = new Map((r.findings || []).map((f) => [f.metric, f]));
  const rows = [];
  for (const m of metrics) {
    const f = F.get(m);
    const vr = f?.vs_research || r.session.tempo.vs_research?.[m];
    const value = f ? f.value_median : r.session.tempo[m]?.median;
    if (!vr || typeof value !== 'number') continue;
    const where = { inside: 'inside', above: 'above', below: 'below' }[vr.where] || 'compared with';
    rows.push(h('li', {}, h('strong', {}, M[m]?.label || m), `: ${fmtNum(value, M[m]?.unit)}, ${where} the research range. `,
      h('span', { class: 'small muted' }, vr.label)));
  }
  return h('section', { class: 'coach-sec' },
    h('h3', { class: 'sub-title dark' }, 'Compared with the research'),
    h('p', { class: 'note' }, 'No personal baseline was given, so values are compared with research ranges only. Build one from 20-50 of your own swings with `swingpositions baseline`.'),
    rows.length ? h('ul', { class: 'plain-list' }, rows) : null);
}

function trendCard(r, metric, meta, swings) {
  const W = 360; const rowH = 26; const L = 8; const R = 8; const gap = 24;
  const unit = meta.unit;
  const t = trendRows(r, metric, swings);
  if (!t.rows.length) return null;
  const { min, max } = t;
  const rows = t.rows.map((x) => ({ label: `Swing ${x.n} · ${clubLabel(x.club)}`, values: [x.value], band: x.band, words: bandWords(x.value, x.band) }));
  const x = (v) => L + (v - min) / (max - min || 1) * (W - L - R);
  const H = rows.length * (rowH + gap) + 22;
  const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart trend', role: 'img', 'aria-label': `${meta.label || metric} against your baseline band` });
  rows.forEach((row, i) => {
    const y = i * (rowH + gap) + 18;
    svg.append(s('text', { x: L, y: y - 6, class: 'tick-label' }, row.label));
    if (row.band) {
      svg.append(s('rect', { x: x(row.band.p10), y, width: Math.max(1, x(row.band.p90) - x(row.band.p10)), height: rowH, class: 'band-outer' }));
      svg.append(s('rect', { x: x(row.band.q1), y, width: Math.max(1, x(row.band.q3) - x(row.band.q1)), height: rowH, class: 'band-inner' }));
      svg.append(s('line', { x1: x(row.band.median), x2: x(row.band.median), y1: y, y2: y + rowH, class: 'band-median' }));
    }
    for (const v of row.values) svg.append(s('circle', { cx: x(v), cy: y + rowH / 2, r: 6, class: 'dot' }));
  });
  const axisY = H - 4;
  svg.append(s('text', { x: L, y: axisY, class: 'tick-label' }, fmtNum(min, unit)));
  svg.append(s('text', { x: W - R, y: axisY, class: 'tick-label', 'text-anchor': 'end' }, fmtNum(max, unit)));
  return h('figure', { class: 'chart-card trend-card' },
    h('figcaption', { class: 'chart-title' }, meta.label || metric),
    svg,
    rows.some((r2) => r2.words) ? h('p', { class: 'small' }, rows.map((r2) => `${r2.label}: ${fmtNum(r2.values[0], unit)}, ${r2.words}.`).join(' ')) : null,
    meta.meaning ? h('p', { class: 'small muted' }, meta.meaning) : null);
}

function progressList(r, M) {
  const p = r.progress || [];
  if (!p.length) return null;
  return h('div', { class: 'progress' },
    h('h4', {}, 'Changes from your baseline'),
    h('ul', { class: 'plain-list' }, p.slice(0, 6).map((x) => h('li', {},
      h('strong', {}, M[x.metric]?.label || x.label), `: ${x.direction} your middle half on ${x.n} of ${x.n} swing${x.n === 1 ? '' : 's'} `,
      h('span', { class: x.status === 'real' ? 'tag-real' : 'tag-maybe' }, x.status === 'real' ? 'real change' : 'possible, too few swings'),
      h('span', { class: 'small muted' }, ` · ${x.values.map((v) => `${fmtNum(v.value, x.unit)} vs ${fmtNum(v.baseline_median, x.unit)}`).join('; ')}`)))));
}
