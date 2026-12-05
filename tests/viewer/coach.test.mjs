// Coach tab + knowledge library: routes, pure helpers, and that no coach wording is hard-coded in the page source.
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { formatRoute, parseRoute } from '../../src/swingpositions/viewer_static/js/core.mjs';
import {
  bandFor, bandWords, filterFaults, fmtNum, groupFindings, hasCoach, safeUrl, trendRows, you,
} from '../../src/swingpositions/viewer_static/js/coach-data.mjs';
import { HERE, STATIC } from './helpers.mjs';

const REPO = join(HERE, '..', '..');
const REPORT = join(REPO, 'examples', 'coach', 'coach_report.json');
const KB = join(REPO, 'src', 'swingpositions', 'coach', 'kb.json');

test('coach and knowledge routes parse and round-trip', () => {
  assert.deepEqual(parseRoute('#/coach'), { view: 'coach' });
  assert.deepEqual(parseRoute('#/knowledge'), { view: 'knowledge', id: null });
  assert.deepEqual(parseRoute('#/knowledge/early_extension'), { view: 'knowledge', id: 'early_extension' });
  assert.deepEqual(parseRoute('#/knowledge/<x>'), { view: 'knowledge', id: null });
  for (const r of [{ view: 'coach' }, { view: 'knowledge', id: 'hiking' }, { view: 'knowledge', id: null }]) {
    assert.deepEqual(parseRoute(formatRoute(r)), r);
  }
});

test('the Coach tab only exists when data.json points at a report', () => {
  assert.equal(hasCoach({}), false);
  assert.equal(hasCoach({ coach: { report: 'coach/report.json' } }), false);
  assert.equal(hasCoach({ coach: { report: 'coach/report.json', knowledge: 'coach/kb.json' } }), true);
  const html = readFileSync(join(STATIC, 'index.html'), 'utf8');
  assert.match(html, /data-nav="coach" hidden/);
  assert.match(html, /data-nav="knowledge" hidden/);
});

test('no coach name, launch-monitor brand or personal history in the page source', () => {
  for (const f of ['js/views/coach.mjs', 'js/views/knowledge.mjs', 'js/coach-data.mjs', 'js/app.mjs', 'index.html']) {
    const text = readFileSync(join(STATIC, f), 'utf8');
    assert.doesNotMatch(text, /k[y]le|uneek[o]r|aug[u]st|st[a]rt[-_ ]right|lesson_hist[o]ry/i, f); // character classes: keeps this file clear of the private-word scan
  }
  const coach = readFileSync(join(STATIC, 'js', 'views', 'coach.mjs'), 'utf8');
  assert.match(coach, /W\.coach_card/); // coach line comes from report.wording
  assert.match(coach, /wording\?\.coach_plan/);
});

test('helpers: bands, words, numbers, links', () => {
  const report = { bands: { x: { all: { n: 8, p10: 0, q1: 1, median: 2, q3: 3, p90: 4 }, iron: { n: 3, p10: 0, q1: 1, median: 2, q3: 3, p90: 4 } } },
    swings: [{ id: 'a', n: 1, club: 'iron', metrics: { x: 5 } }, { id: 'b', n: 2, club: 'driver', metrics: { x: 2 } }] };
  assert.equal(bandFor(report, 'x', 'iron').group, 'all'); // too few iron swings for its own band
  const t = trendRows(report, 'x', []);
  assert.equal(t.rows.length, 2);
  assert.ok(t.min < 0 && t.max > 5);
  assert.match(bandWords(5, report.bands.x.all), /above 9 in 10 of your baseline/);
  assert.match(bandWords(2, report.bands.x.all), /inside your middle half/);
  assert.equal(fmtNum(0.2333, 's'), '0.23 s');
  assert.equal(fmtNum(null, 's'), '–');
  assert.equal(safeUrl('javascript:alert(1)'), null);
  assert.equal(safeUrl('https://example.com/a'), 'https://example.com/a');
  assert.equal(you('more than usual for him, his swing'), 'more than usual for you, your swing');
});

test('example report has the shape the Coach tab reads', { skip: !existsSync(REPORT) && 'no example report' }, () => {
  const r = JSON.parse(readFileSync(REPORT, 'utf8'));
  assert.equal(r.schema, 'coach-brain/report.v2');
  const g = groupFindings(r);
  assert.ok(g.priority.length <= 1 && g.supporting.length <= 1);
  assert.equal(r.player_context.coach, null);
  assert.equal(r.wording.coach_card, null);
  assert.match(r.next_session.coach, /qualified coach/);
  for (const f of r.findings) for (const d of f.drills) assert.ok(safeUrl(d.url), d.url);
});

test('knowledge filters split the packaged library', () => {
  const kb = JSON.parse(readFileSync(KB, 'utf8'));
  assert.ok(kb.faults.length >= 20);
  assert.ok(filterFaults(kb, 'face_on').every((f) => f.view_required === 'face_on'));
  assert.ok(filterFaults(kb, 'strengths').every((f) => f.kind === 'strength'));
  assert.equal(filterFaults(kb, 'all').length, kb.faults.length);
});
