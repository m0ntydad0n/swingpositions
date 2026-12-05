// About: what the positions mean, how the analyzer finds them, how accurate it is (from data.json), limits.
import { DEFINITIONS, accuracyRows, frameMs, isSlow } from '../core.mjs';
import { h } from '../dom.mjs';

export function aboutView(ctx) {
  const { data, swings } = ctx;
  const names = Object.fromEntries(data.positions.map((x) => [x.p, x.name]));
  const slow = swings.filter(isSlow).length;
  const real = swings.length - slow;
  const rates = [...new Set(swings.map((s) => s.capture_fps))].sort((a, b) => b - a);

  const el = h('article', { class: 'view about-view prose' },
    h('h2', { class: 'view-title', tabindex: '-1' }, 'How it works'),
    h('p', { class: 'lede' }, `This site shows ${swings.length} swing${swings.length === 1 ? '' : 's'} (${slow} in slow motion, ${real} at normal speed), `
      + 'each with ten checkpoints marked by the swingpositions analyzer. Everything here is worked out from the video alone.'),

    h('section', {},
      h('h3', {}, 'What P1 to P10 mean'),
      h('p', {}, 'The P system splits a swing into ten checkpoints, from setting up to holding the finish. Each one is a single frame you can compare from swing to swing.'),
      h('dl', { class: 'p-list' }, data.positions.map((x) => [
        h('dt', {}, h('span', { class: 'pos-p' }, x.p), ' ', names[x.p]),
        h('dd', {}, DEFINITIONS[x.p]),
      ]))),

    h('section', {},
      h('h3', {}, 'How the analyzer finds them'),
      h('p', {}, 'For each video, a pose model finds the shoulders, elbows, wrists and hips in every frame. A second pass finds the club shaft from the pixels that move between frames.'),
      h('p', {}, 'Each position then has its own cue. Address is the last frame where the hands are still before they move back. The top is the middle of the pause where the hands stop going back. Impact is where the hands reach their lowest point. The shaft-parallel positions are where the clubhead passes the height of the hands. Every pick gets a confidence score, and the swing page tells you which cue was used.'),
      h('p', {}, 'Tempo comes straight from those frames: backswing is P1 to P4, downswing is P4 to P7. '
        + `Times are real seconds, using the rate each video was filmed at (${rates.map((r) => `${r} fps: one frame is ${frameMs(r).toFixed(1)} ms`).join('; ')}).`)),

    accuracySection(data.accuracy),

    h('section', {},
      h('h3', {}, 'Limits'),
      h('ul', {},
        h('li', {}, 'It is 2D. One camera sees depth poorly, so anything moving toward or away from the lens (the shaft at P2 and P6, for example) is harder to pin down.'),
        h('li', {}, 'One camera angle, down the line, and a right-handed golfer. There is no face-on view, so nothing here measures weight shift or ball position.'),
        h('li', {}, 'P1 and P10 are judgement calls. When does address end, and when has the finish settled? Reasonable people pick different frames.'),
        h('li', {}, 'No ball data. These are positions and timing only, not ball speed, spin or where the ball went.'),
        h('li', {}, 'Real-time clips only see one frame every 33 ms (at 30 fps), so their positions and tempo are coarser than slow-motion ones.'))),

    h('section', {},
      h('h3', {}, 'Your corrections'),
      h('p', {}, 'When you move a position, it is saved in this browser only. Nothing is sent anywhere. Corrected positions replace the analyzer’s pick everywhere on the site, and tempo is worked out again from them. Use Export on the swings page to keep a copy or move them to another device.')),

    h('p', { class: 'small muted' }, `Built ${data.generated ? data.generated.slice(0, 10) : ''} with ${data.tool?.name || 'swingpositions'} ${data.tool?.version || ''}.`.replace(/\s+\./, '.')));

  return { el, title: () => 'About' };
}

const pct = (v) => `${Math.round(v * 100)}%`;

function accuracySection(acc) {
  const rows = accuracyRows(acc);
  if (!rows) {
    return h('section', {},
      h('h3', {}, 'How close it gets'),
      h('p', {}, 'No accuracy figures were included with this site. Run swingpositions evaluate on your own labelled swings to measure it.'));
  }
  const refs = acc.reference_labels || {};
  const many = new Set(rows.map((r) => r.reference)).size > 1;
  const rates = [...new Set(rows.map((r) => r.capture_fps))].sort((a, b) => b - a);
  return h('section', {},
    h('h3', {}, acc.title || 'How close it gets'),
    acc.note ? h('p', {}, acc.note) : null,
    h('div', { class: 'table-scroll' },
      h('table', { class: 'data-table acc' },
        h('caption', {}, acc.caption || 'Analyzer vs hand-marked positions (frames)'),
        h('thead', {}, h('tr', {},
          h('th', { scope: 'col' }, 'Position'), many ? h('th', { scope: 'col' }, 'Compared with') : null, h('th', { scope: 'col' }, 'Video'),
          h('th', { scope: 'col', class: 'num' }, 'Swings'), h('th', { scope: 'col', class: 'num' }, 'Average miss'),
          h('th', { scope: 'col', class: 'num' }, 'Within 1'), h('th', { scope: 'col', class: 'num' }, 'Within 2'), h('th', { scope: 'col', class: 'num' }, 'Within 3'))),
        h('tbody', {}, rows.map((r) => h('tr', { class: many && r.reference === rows[0].reference ? 'primary-ref' : null },
          h('th', { scope: 'row' }, r.p), many ? h('td', {}, refs[r.reference] || r.reference || '–') : null,
          h('td', {}, `${r.capture_fps >= 100 ? 'Slow-mo' : 'Real-time'} ${r.capture_fps}`),
          h('td', { class: 'num' }, String(r.n)), h('td', { class: 'num' }, r.mae.toFixed(2)),
          h('td', { class: 'num' }, pct(r.within1)), h('td', { class: 'num' }, pct(r.within2)), h('td', { class: 'num' }, pct(r.within3))))))),
    h('p', { class: 'small muted' }, `Average miss is in video frames (${rates.map((r) => `${frameMs(r).toFixed(1)} ms at ${r} fps`).join(', ')}). `
      + '“Within 2” is the share of swings where the analyzer was no more than 2 frames away.'),
    acc.caveat ? h('p', {}, acc.caveat) : null);
}
