import assert from 'node:assert/strict';
import { test } from 'node:test';
import { clamp, frameMs, frameToTime, mediaTimeToFrame, realSeconds, secondsDigits, syncedRates, timeToFrame } from '../../src/swingpositions/viewer_static/js/core.mjs';
import { swings } from './helpers.mjs';

test('frameToTime seeks to the middle of the frame', () => {
  assert.equal(frameToTime(0), 0.5 / 30);
  assert.equal(frameToTime(147), 147.5 / 30);
  assert.equal(frameToTime(10, 60), 10.5 / 60);
});

test('seek target maps back to the same frame for every frame of every clip', () => {
  let checked = 0;
  for (const s of swings) {
    for (let f = 0; f < s.frames; f++) {
      assert.equal(timeToFrame(frameToTime(f, s.timeline_fps), s.frames, s.timeline_fps), f, `${s.id} frame ${f}`);
      checked++;
    }
  }
  assert.ok(checked > 1000);
});

test('the same holds on other timelines (copied, not re-encoded, videos)', () => {
  for (const fps of [24, 25, 29.97, 30, 60, 120, 240]) {
    for (let f = 0; f < 2000; f++) assert.equal(timeToFrame(frameToTime(f, fps), 5000, fps), f, `${fps} fps frame ${f}`);
  }
});

test('frame start times (presentation timestamps) map to that frame despite float error', () => {
  for (let f = 0; f < 400; f++) {
    assert.equal(timeToFrame(f / 30, 1000), f, `pts of frame ${f}`);
    assert.equal(timeToFrame((f * 512) / 15360, 1000), f, `tbn 15360 pts of frame ${f}`);
    assert.equal(timeToFrame((f + 1) / 30 - 1e-4, 1000), f, `end of frame ${f}`);
  }
});

test('rVFC mediaTime (microsecond-rounded frame start) maps to its frame', () => {
  let floorWouldMiss = 0;
  for (let f = 0; f < 400; f++) {
    for (const mt of [Math.floor((f / 30) * 1e6) / 1e6, Math.round((f / 30) * 1e6) / 1e6, Math.ceil((f / 30) * 1e6) / 1e6]) {
      assert.equal(mediaTimeToFrame(mt, 1000), f, `mediaTime ${mt} for frame ${f}`);
      if (timeToFrame(mt, 1000) !== f) floorWouldMiss++;
    }
  }
  // the reason mediaTime needs its own conversion: floor(t*30 + 1e-6) misses some of these
  assert.ok(floorWouldMiss > 0);
  assert.equal(mediaTimeToFrame(-0.01, 100), 0);
  assert.equal(mediaTimeToFrame(99, 100), 99);
});

test('timeToFrame clamps to the clip', () => {
  assert.equal(timeToFrame(-1, 100), 0);
  assert.equal(timeToFrame(0, 100), 0);
  assert.equal(timeToFrame(99.9 / 30, 100), 99);
  assert.equal(timeToFrame(100 / 30, 100), 99);
  assert.equal(timeToFrame(1e6, 100), 99);
  assert.equal(timeToFrame(5, 0), 0);
});

test('real seconds use the capture rate, not the timeline rate', () => {
  assert.equal(realSeconds(47, 147, 120), 100 / 120);
  assert.equal(realSeconds(20, 48, 30), 28 / 30);
  assert.equal(realSeconds(10, 5, 120), -5 / 120);
  // 120 fps slow motion: one stored frame is 1/120 s, so 4 stored frames = one real-time frame
  assert.equal(realSeconds(0, 4, 120), realSeconds(0, 1, 30));
  assert.equal(realSeconds(0, 8, 240), realSeconds(0, 1, 30));
  assert.equal(secondsDigits(120), 3);
  assert.equal(secondsDigits(30), 2);
  assert.equal(Math.round(frameMs(120) * 10) / 10, 8.3);
});

test('synced rates play both clips at the same real speed', () => {
  assert.deepEqual(syncedRates(1, 120, 120), [1, 1]);
  assert.deepEqual(syncedRates(0.5, 30, 30), [0.5, 0.5]);
  assert.deepEqual(syncedRates(1, 120, 30), [1, 0.25]);
  assert.deepEqual(syncedRates(0.25, 30, 120), [0.0625, 0.25]);
  assert.deepEqual(syncedRates(1, 240, 120), [1, 0.5]);
  const [a, b] = syncedRates(1, 120, 30);
  assert.equal(a * 30 / 120, b * 30 / 30, 'real-world speed equal');
  // a copied 60 fps real-time video (timeline 60) next to a 120 fps slow-mo clip on a 30 fps timeline
  const [c, d] = syncedRates(1, 120, 60, 30, 60);
  assert.equal(c * 30 / 120, d * 60 / 60);
});

test('clamp', () => {
  assert.equal(clamp(5, 0, 3), 3);
  assert.equal(clamp(-1, 0, 3), 0);
  assert.equal(clamp(2, 0, 3), 2);
});
