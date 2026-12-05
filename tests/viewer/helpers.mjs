import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

export const HERE = dirname(fileURLToPath(import.meta.url));
export const STATIC = join(HERE, '..', '..', 'src', 'swingpositions', 'viewer_static');
// data.json of the synthetic demo (no media); regenerate with tests/viewer/make_fixture.py
export const DATA_PATH = process.env.SWING_VIEWER_DATA || join(HERE, 'fixtures', 'data.json');
export const data = JSON.parse(readFileSync(DATA_PATH, 'utf8'));
export const swings = data.swings;

/** Minimal swing fixture with known frames. */
export function fixture({ capture = 120, frames = 300, ev = [40, 90, 105, 140, 158, 165, 170, 179, 190, 240], reference } = {}) {
  return {
    id: `fx_${capture}`, n: 1, mode: capture >= 100 ? 'slow-motion' : 'real-time', capture_fps: capture, timeline_fps: 30, frames,
    events: ev.map((f, i) => ({ p: `P${i + 1}`, name: `P${i + 1}`, frame: f, cue: 'x', confidence: 0.8 })),
    tempo: {}, ...(reference ? { reference } : {}),
  };
}

export function fakeStorage() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
    removeItem: (k) => m.delete(k),
    key: (i) => [...m.keys()][i] ?? null,
    get length() { return m.size; },
    _map: m,
  };
}
