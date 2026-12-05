import assert from 'node:assert/strict';
import { test } from 'node:test';
import { EXPORT_KIND, exportPayload, validateImport } from '../../src/swingpositions/viewer_static/js/core.mjs';
import { createStore } from '../../src/swingpositions/viewer_static/js/store.mjs';
import { fakeStorage, swings } from './helpers.mjs';

const s1 = swings[0];
const sN = swings[swings.length - 1];

test('export round-trips through import', () => {
  const corr = { [s1.id]: { P4: 50, P10: 60 }, [sN.id]: { P1: 21 }, empty: {} };
  const payload = exportPayload(corr, new Date('2026-12-04T12:00:00Z'));
  assert.equal(payload.kind, EXPORT_KIND);
  assert.equal(payload.version, 1);
  assert.equal(payload.exported, '2026-12-04T12:00:00.000Z');
  assert.ok(!('empty' in payload.corrections));
  const res = validateImport(JSON.stringify(payload), swings);
  assert.equal(res.ok, true);
  assert.equal(res.count, 3);
  assert.equal(res.swings, 2);
  assert.deepEqual(res.corrections, { [s1.id]: { P4: 50, P10: 60 }, [sN.id]: { P1: 21 } });
});

test('a bare {id: {P: frame}} map is accepted', () => {
  const res = validateImport({ [s1.id]: { P7: 30 } }, swings);
  assert.equal(res.ok, true);
  assert.equal(res.count, 1);
});

const bad = [
  ['not json', 'not valid JSON', '{nope'],
  ['array', 'JSON object', '[]'],
  ['null', 'JSON object', 'null'],
  ['wrong kind', 'does not look like a corrections export', JSON.stringify({ kind: 'other', version: 1, corrections: {} })],
  ['wrong version', 'Unsupported corrections version', JSON.stringify({ kind: EXPORT_KIND, version: 2, corrections: {} })],
  ['corrections not object', '"corrections" field must be an object', JSON.stringify({ kind: EXPORT_KIND, version: 1, corrections: [1] })],
  ['unknown swing', 'Unknown swing id', JSON.stringify({ nope_123: { P1: 3 } })],
  ['bad position', 'is not a position', JSON.stringify({ [s1.id]: { P11: 3 } })],
  ['lowercase position', 'is not a position', JSON.stringify({ [s1.id]: { p4: 3 } })],
  ['negative frame', 'frame must be a whole number', JSON.stringify({ [s1.id]: { P4: -1 } })],
  ['frame past end', 'frame must be a whole number', JSON.stringify({ [s1.id]: { P4: s1.frames } })],
  ['fractional frame', 'frame must be a whole number', JSON.stringify({ [s1.id]: { P4: 1.5 } })],
  ['string frame', 'frame must be a whole number', JSON.stringify({ [s1.id]: { P4: '50' } })],
  ['entry is array', 'must be an object', JSON.stringify({ [s1.id]: [50] })],
  ['empty', 'no corrections', JSON.stringify({ kind: EXPORT_KIND, version: 1, corrections: {} })],
];
for (const [name, msg, input] of bad) {
  test(`rejects ${name} with a clear message`, () => {
    const res = validateImport(input, swings);
    assert.equal(res.ok, false);
    assert.ok(res.error.includes(msg), `${res.error} should mention "${msg}"`);
  });
}

test('one bad entry rejects the whole file (nothing partial)', () => {
  const res = validateImport({ [s1.id]: { P4: 50 }, [sN.id]: { P4: 99999 } }, swings);
  assert.equal(res.ok, false);
  assert.equal(res.corrections, undefined);
});

test('store saves one key per swing, resets, merges and clears', () => {
  const ls = fakeStorage();
  globalThis.window = { localStorage: ls };
  const key = (id) => `swing-positions:corrections:${id}`;
  try {
    const store = createStore(swings);
    assert.equal(store.persistent, true);
    const p4 = s1.events.find((e) => e.p === 'P4').frame;
    store.set(s1.id, 'P4', p4 + 3);
    assert.deepEqual(JSON.parse(ls.getItem(key(s1.id))), { P4: p4 + 3 });
    store.set(s1.id, 'P4', p4); // back to the analyzer frame removes it
    assert.equal(ls.getItem(key(s1.id)), null);
    store.set(s1.id, 'P2', 10);
    store.reset(s1.id, 'P2');
    assert.deepEqual(store.count(), { positions: 0, swings: 0 });
    store.merge({ [s1.id]: { P4: p4 + 1 }, [sN.id]: { P1: 2, P2: 3 } });
    assert.deepEqual(store.count(), { positions: 3, swings: 2 });
    // a new store reads what was saved
    assert.deepEqual(createStore(swings).all(), { [s1.id]: { P4: p4 + 1 }, [sN.id]: { P1: 2, P2: 3 } });
    // damaged or out-of-range entries are ignored on load
    ls.setItem(key(sN.id), '{bad json');
    ls.setItem(key('not_a_swing'), '{"P1":1}');
    assert.deepEqual(createStore(swings).all(), { [s1.id]: { P4: p4 + 1 } });
    const st2 = createStore(swings);
    st2.clearAll();
    assert.deepEqual(st2.all(), {});
    assert.equal([...ls._map.keys()].filter((k) => k.startsWith('swing-positions:corrections:') && k !== key('not_a_swing')).length, 0);
  } finally {
    delete globalThis.window;
  }
});

test('without localStorage the store still works in memory', () => {
  globalThis.window = { get localStorage() { throw new Error('blocked'); } };
  try {
    const store = createStore(swings);
    assert.equal(store.persistent, false);
    store.set(s1.id, 'P1', 1);
    assert.deepEqual(store.get(s1.id), s1.events[0].frame === 1 ? {} : { P1: 1 });
  } finally {
    delete globalThis.window;
  }
});
