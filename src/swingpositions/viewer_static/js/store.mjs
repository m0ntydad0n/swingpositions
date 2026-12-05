// Corrections, saved in this browser only. One localStorage key per swing id.
import { analyzerFrame, P_KEYS } from './core.mjs';

const PREFIX = 'swing-positions:corrections:';
const listeners = new Set();
let memory = null; // fallback when localStorage is unavailable (private mode, blocked storage)

function storage() {
  try {
    const t = '__sp_test__';
    window.localStorage.setItem(t, '1');
    window.localStorage.removeItem(t);
    return window.localStorage;
  } catch {
    memory ||= new Map();
    return {
      getItem: (k) => (memory.has(k) ? memory.get(k) : null),
      setItem: (k, v) => memory.set(k, String(v)),
      removeItem: (k) => memory.delete(k),
      key: (i) => [...memory.keys()][i] ?? null,
      get length() { return memory.size; },
    };
  }
}

export function storageWorks() {
  try { window.localStorage.setItem('__sp_test__', '1'); window.localStorage.removeItem('__sp_test__'); return true; } catch { return false; }
}

export function createStore(swings) {
  const byId = new Map(swings.map((s) => [s.id, s]));
  const st = storage();
  let cache = load();

  function load() {
    const out = {};
    for (let i = 0; i < st.length; i++) {
      const k = st.key(i);
      if (!k || !k.startsWith(PREFIX)) continue;
      const id = k.slice(PREFIX.length);
      const swing = byId.get(id);
      if (!swing) continue;
      try {
        const v = JSON.parse(st.getItem(k));
        const clean = {};
        for (const p of P_KEYS) {
          if (Number.isInteger(v?.[p]) && v[p] >= 0 && v[p] < swing.frames) clean[p] = v[p];
        }
        if (Object.keys(clean).length) out[id] = clean;
      } catch { /* ignore a damaged entry */ }
    }
    return out;
  }

  function write(id) {
    const c = cache[id];
    if (c && Object.keys(c).length) st.setItem(PREFIX + id, JSON.stringify(c));
    else { st.removeItem(PREFIX + id); delete cache[id]; }
    listeners.forEach((fn) => fn());
  }

  return {
    all: () => cache,
    get: (id) => cache[id] || {},
    count() {
      let n = 0;
      for (const c of Object.values(cache)) n += Object.keys(c).length;
      return { positions: n, swings: Object.keys(cache).length };
    },
    set(id, p, frame) {
      const swing = byId.get(id);
      if (!swing) return;
      const c = (cache[id] ||= {});
      if (frame === analyzerFrame(swing, p)) delete c[p];
      else c[p] = frame;
      write(id);
    },
    reset(id, p) {
      if (cache[id]) { delete cache[id][p]; write(id); }
    },
    merge(imported) {
      for (const [id, c] of Object.entries(imported)) {
        for (const [p, f] of Object.entries(c)) {
          const swing = byId.get(id);
          if (f === analyzerFrame(swing, p)) { if (cache[id]) delete cache[id][p]; } else (cache[id] ||= {})[p] = f;
        }
        write(id);
      }
    },
    clearAll() {
      const keys = [];
      for (let i = 0; i < st.length; i++) { const k = st.key(i); if (k && k.startsWith(PREFIX)) keys.push(k); }
      keys.forEach((k) => st.removeItem(k)); // includes damaged entries that never loaded
      cache = {};
      listeners.forEach((fn) => fn());
    },
    subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
    persistent: storageWorks(),
  };
}
