// Knowledge library: every swing characteristic Coach Brain knows (definition, how it shows down the line,
// how it is measured, drills, sources, coach disagreements), plus how Coach Brain works and its limits.
// Data: data.coach.knowledge (the packaged knowledge base).
import { h, fill } from '../dom.mjs';
import { filterFaults, safeUrl } from '../coach-data.mjs';

const SPEC = { personal_p90: 'your 90th percentile', personal_p10: 'your 10th percentile', personal_median: 'your median', personal_q1: 'your 25th percentile', personal_q3: 'your 75th percentile' };

const FILTERS = { all: 'All', dtl: 'Measured down the line', face_on: 'Needs face-on', not_measured: 'Not measured yet', strengths: 'Strengths' };
const state = { filter: 'all' };

export function knowledgeView(ctx, route) {
  const body = h('div', { class: 'kb-body' }, h('p', { class: 'loading' }, 'Loading the knowledge library…'));
  const el = h('section', { class: 'view knowledge-view' },
    h('div', { class: 'view-head' },
      h('div', {},
        h('h2', { class: 'view-title', tabindex: '-1' }, 'Knowledge library'),
        h('p', { class: 'view-sub' }, 'What Coach Brain knows: each swing characteristic, how it shows from down the line, how it is measured, drills from named coaches and TPI, and the sources.'))),
    body);
  let alive = true;
  let kb = null;
  ctx.loadKnowledge().then((k) => { if (!alive) return; kb = k; draw(route); }).catch((e) => {
    if (alive) fill(body, h('p', { class: 'load-error' }, `The knowledge library did not load (${e.message}).`));
  });

  function draw(rt) {
    if (!kb) return;
    const segs = h('div', { class: 'segs', role: 'group', 'aria-label': 'Show' }, Object.entries(FILTERS).map(([k, label]) =>
      h('button', { type: 'button', class: 'seg', 'aria-pressed': String(state.filter === k), dataset: { filter: k }, onclick: () => { state.filter = k; draw({ id: null }); } }, label)));
    const list = filterFaults(kb, state.filter);
    const counts = `${kb.sources.papers.length} papers, ${kb.sources.coaches.length} coaches and systems, ${kb.sources.tpi.characteristics.length} TPI characteristics`;
    fill(body,
      h('p', { class: 'note' }, `Built from ${counts}. Text is paraphrased; links go to the original.`),
      h('div', { class: 'toolbar' }, segs, h('p', { class: 'count' }, `${list.length} shown`)),
      h('div', { class: 'kb-list' }, list.map((f) => faultCard(f, kb, rt.id === f.id))),
      extras(kb));
    if (rt.id) {
      const card = body.querySelector(`#k-${CSS.escape(rt.id)}`);
      if (card) requestAnimationFrame(() => card.scrollIntoView({ block: 'start' }));
    }
  }

  return {
    el, title: () => 'Knowledge',
    update(r) { if (kb) { if (r.id && !filterFaults(kb, state.filter).some((f) => f.id === r.id)) state.filter = 'all'; draw(r); } return true; },
    destroy() { alive = false; },
  };
}

function faultCard(f, kb, open) {
  const M = kb.metrics || {};
  const view = f.view_required === 'face_on' ? 'Needs face-on video' : f.view_required === 'any' ? 'Any view' : 'Down the line';
  const rules = f.detector?.rules || [];
  return h('details', { class: `kb-card kind-${f.kind}`, id: `k-${f.id}`, open: open || null },
    h('summary', {},
      h('span', { class: 'kb-name' }, f.name),
      h('span', { class: 'kb-tags' },
        f.tpi_list ? h('span', { class: 'badge badge-tpi' }, 'TPI') : null,
        h('span', { class: `badge ${f.view_required === 'face_on' ? 'badge-real' : 'badge-slow'}` }, view),
        f.kind === 'strength' ? h('span', { class: 'badge badge-club' }, 'Strength') : null,
        !f.detector ? h('span', { class: 'badge badge-muted' }, 'Not measured') : null)),
    h('div', { class: 'kb-inner' },
      f.aliases?.length ? h('p', { class: 'small muted' }, 'Also called: ', f.aliases.map((a) => `${a.name} (${a.source})`).join(' · ')) : null,
      f.definition ? h('p', {}, f.definition) : null,
      f.how_it_shows_dtl ? h('p', {}, h('strong', {}, 'From down the line: '), f.how_it_shows_dtl) : null,
      f.detector ? h('div', {},
        h('h4', {}, 'How Coach Brain measures it'),
        h('p', { class: 'small' }, f.detector.validity),
        h('div', { class: 'table-scroll' }, h('table', { class: 'data-table' },
          h('thead', {}, h('tr', {}, ['Measurement', 'Rule', 'Threshold from', 'Used'].map((t) => h('th', { scope: 'col' }, t)))),
          h('tbody', {}, rules.map((r) => h('tr', {},
            h('td', {}, M[r.metric]?.label || r.metric.replace('session:', 'session ')),
            h('td', {}, r.value == null && SPEC[r.value_spec] ? `${r.op} ${SPEC[r.value_spec]}` : `${r.op} ${r.value ?? '–'}${M[r.metric]?.unit && M[r.metric].unit !== ':1' ? ` ${M[r.metric].unit}` : ''}`),
            h('td', {}, r.threshold_source),
            h('td', {}, r.usable ? (r.threshold_source === 'personal-baseline' ? 'with your baseline' : 'yes') : `no: ${r.not_used_because || 'not usable'}`))))))) : h('p', { class: 'small' }, h('strong', {}, 'Not measured: '), f.not_measured || ''),
      f.ball_flight_links?.note ? h('p', {}, h('strong', {}, 'Ball flight: '), f.ball_flight_links.note) : null,
      f.drills?.length ? h('div', {}, h('h4', {}, 'Drills'), h('ul', { class: 'drill-list' }, f.drills.slice(0, 6).map((d) => {
        const url = safeUrl(d.url);
        return h('li', { class: 'drill' }, h('p', {}, h('strong', {}, d.name), h('span', { class: 'muted small' }, ` · ${d.source}`)), h('p', { class: 'small' }, d.how),
          url ? h('a', { class: 'small', href: url, target: '_blank', rel: 'noopener noreferrer' }, 'Source ↗') : null);
      }))) : null,
      f.physical_screens?.length ? h('p', { class: 'small' }, h('strong', {}, 'TPI screens that can explain it: '), f.physical_screens.map((x) => x.name).join(', ')) : null,
      f.coach_disagreements?.length ? h('div', {}, h('h4', {}, 'Where coaches disagree'), f.coach_disagreements.map((d) => h('div', { class: 'small dis' },
        h('p', {}, h('strong', {}, d.topic)),
        h('ul', { class: 'plain-list' }, d.positions.map((p) => h('li', {}, `${p.coach}: ${p.view}`))),
        h('p', {}, h('em', {}, 'Coach Brain: '), d.how_to_handle)))) : null,
      h('div', {}, h('h4', {}, 'Sources'), h('ul', { class: 'plain-list small' }, f.evidence.map((e) => {
        const url = safeUrl(e.url);
        return h('li', {}, h('span', { class: 'badge badge-muted' }, e.type), ' ', e.citation || e.source_id, ': ', e.claim, url ? [' ', h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, 'link ↗')] : null);
      }))),
      f.must_not_conclude?.length ? h('p', { class: 'small muted' }, 'Do not conclude from video: ', f.must_not_conclude.join('; '), '.') : null));
}

function extras(kb) {
  return h('div', { class: 'kb-extras' },
    h('section', { class: 'coach-sec how' },
      h('h3', { class: 'sub-title dark' }, 'How Coach Brain works'),
      h('ol', { class: 'plain-list numbered' }, kb.protocol.coaches.map((x) => h('li', {}, x.replace(/^\d+\.\s*/, '')))),
      h('p', { class: 'small' }, kb.protocol.shallowers_steepeners)),
    h('section', { class: 'coach-sec' },
      h('h3', { class: 'sub-title dark' }, "What video can't tell you"),
      h('ul', { class: 'plain-list' }, kb.must_not_claim.map((m) => h('li', {}, h('strong', {}, m.claim), m.why ? `. ${m.why}` : '')))),
    h('details', { class: 'coach-sec' },
      h('summary', { class: 'sub-title dark' }, `Where coaches disagree (${kb.disagreements.length} topics)`),
      kb.disagreements.map((d) => h('div', { class: 'small dis' }, h('p', {}, h('strong', {}, d.topic)),
        h('ul', { class: 'plain-list' }, d.positions.map((p) => h('li', {}, `${p.coach}: ${p.view}`))), h('p', {}, h('em', {}, 'Coach Brain: '), d.how_to_handle)))),
    h('details', { class: 'coach-sec' },
      h('summary', { class: 'sub-title dark' }, 'Checkpoints by position (what several coaches agree on)'),
      Object.entries(kb.checkpoints).map(([p, list]) => h('div', { class: 'small' }, h('h4', {}, p),
        h('ul', { class: 'plain-list' }, list.map((c) => h('li', {}, c.check, c.caveat ? h('span', { class: 'muted' }, ` (${c.caveat})`) : null)))))),
    h('details', { class: 'coach-sec' },
      h('summary', { class: 'sub-title dark' }, 'Measurements and how much to trust them'),
      h('div', { class: 'table-scroll' }, h('table', { class: 'data-table' },
        h('thead', {}, h('tr', {}, ['Measurement', 'Meaning', 'Visual check'].map((t) => h('th', { scope: 'col' }, t)))),
        h('tbody', {}, Object.entries(kb.metrics).map(([, m]) => h('tr', {}, h('td', {}, m.label), h('td', {}, m.meaning), h('td', {}, `${m.verdict}${m.verdict_note ? `: ${m.verdict_note}` : ''}`))))))));
}
