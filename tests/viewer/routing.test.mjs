import assert from 'node:assert/strict';
import { test } from 'node:test';
import { accuracyRows, backLink, formatRoute, parseRoute, siteTitle } from '../../src/swingpositions/viewer_static/js/core.mjs';
import { data } from './helpers.mjs';

test('routes parse', () => {
  assert.deepEqual(parseRoute(''), { view: 'list' });
  assert.deepEqual(parseRoute('#/'), { view: 'list' });
  assert.deepEqual(parseRoute('#/swing/swing_01/P4'), { view: 'swing', id: 'swing_01', p: 'P4' });
  assert.deepEqual(parseRoute('#/swing/swing_01'), { view: 'swing', id: 'swing_01', p: 'P1' });
  assert.deepEqual(parseRoute('#/swing/swing_01/p10'), { view: 'swing', id: 'swing_01', p: 'P10' });
  assert.deepEqual(parseRoute('#/gallery/P7'), { view: 'gallery', p: 'P7' });
  assert.deepEqual(parseRoute('#/gallery'), { view: 'gallery', p: 'P1' });
  assert.deepEqual(parseRoute('#/gallery/P11'), { view: 'gallery', p: 'P1' });
  assert.deepEqual(parseRoute('#/tempo'), { view: 'tempo' });
  assert.deepEqual(parseRoute('#/about'), { view: 'about' });
  assert.deepEqual(parseRoute('#/compare/a_1/b_2'), { view: 'compare', a: 'a_1', b: 'b_2', p: null });
  assert.deepEqual(parseRoute('#/compare/a_1/b_2/P6'), { view: 'compare', a: 'a_1', b: 'b_2', p: 'P6' });
  assert.deepEqual(parseRoute('#/compare'), { view: 'compare', a: null, b: null, p: null });
});

test('bad routes are safe', () => {
  assert.equal(parseRoute('#/nope').view, 'notfound');
  assert.equal(parseRoute('#/swing/<script>/P4').view, 'notfound');
  assert.equal(parseRoute('#/swing/%E0%A4%A/P4').view, 'notfound');
  assert.deepEqual(parseRoute('#/compare/<x>/y'), { view: 'compare', a: null, b: 'y', p: null });
});

test('format and parse round-trip', () => {
  const routes = [
    { view: 'list' },
    { view: 'swing', id: 'range-pair-2', p: 'P10' },
    { view: 'gallery', p: 'P7' },
    { view: 'tempo' },
    { view: 'about' },
    { view: 'compare', a: 'swing_a', b: 'swing-b', p: 'P4' },
  ];
  for (const r of routes) assert.deepEqual(parseRoute(formatRoute(r)), r);
  assert.equal(formatRoute({ view: 'swing', id: 'x1', p: 'P4' }), '#/swing/x1/P4');
  assert.equal(formatRoute({ view: 'gallery', p: 'P4' }), '#/gallery/P4');
  assert.equal(formatRoute({ view: 'compare', a: 'x', b: 'y' }), '#/compare/x/y');
  assert.equal(formatRoute({ view: 'compare' }), '#/compare');
  assert.equal(formatRoute({ view: 'list' }), '#/');
});

test('every swing id in the data is routable', () => {
  for (const s of data.swings) assert.deepEqual(parseRoute(formatRoute({ view: 'swing', id: s.id, p: 'P4' })), { view: 'swing', id: s.id, p: 'P4' });
});

test('back link is optional and only relative or http(s)', () => {
  assert.equal(backLink({}), null);
  assert.equal(backLink(undefined), null);
  assert.deepEqual(backLink({ back_link: { href: '../', label: 'My site' } }), { href: '../', label: 'My site' });
  assert.deepEqual(backLink({ back_link: { href: 'https://example.com/', label: ' Home ' } }), { href: 'https://example.com/', label: 'Home' });
  for (const href of ['javascript:alert(1)', 'JavaScript:x', 'data:text/html,x', '//evil.example', 'a b', '']) {
    assert.equal(backLink({ back_link: { href, label: 'x' } }), null, href);
  }
  assert.equal(backLink({ back_link: { href: '../', label: '' } }), null);
});

test('site title defaults to a generic one', () => {
  assert.equal(siteTitle({}), 'Swing positions');
  assert.equal(siteTitle({ title: '  ' }), 'Swing positions');
  assert.equal(siteTitle({ title: 'Range day' }), 'Range day');
});

test('accuracy rows come from data.json and bad rows are dropped', () => {
  assert.equal(accuracyRows(undefined), null);
  assert.equal(accuracyRows({ rows: [] }), null);
  const rows = accuracyRows(data.accuracy);
  assert.ok(rows && rows.length >= 10);
  assert.ok(rows.every((r) => /^P\d+$/.test(r.p) && Number.isInteger(r.n) && r.within1 <= r.within2 && r.within2 <= r.within3));
  const mixed = accuracyRows({ rows: [{ p: 'P1', n: 2, mae: 1, capture_fps: 120, within1: 0.5, within2: 1, within3: 1 }, { p: 'P99' }, null] });
  assert.equal(mixed.length, 1);
});
