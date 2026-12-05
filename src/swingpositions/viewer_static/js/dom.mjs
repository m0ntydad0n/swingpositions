// Tiny DOM builder. Text always goes through textContent / createTextNode, never HTML strings.

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  setAttrs(el, attrs);
  append(el, children);
  return el;
}

const SVG_NS = 'http://www.w3.org/2000/svg';
export function s(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  setAttrs(el, attrs);
  append(el, children);
  return el;
}

function setAttrs(el, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.setAttribute('class', v);
    else if (k === 'text') el.textContent = v;
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (k === 'style') Object.assign(el.style, v);
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k in el && typeof v !== 'string' && !(el instanceof SVGElement)) el[k] = v;
    else el.setAttribute(k, v === true ? '' : String(v));
  }
}

export function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function clear(el) {
  while (el.firstChild) el.firstChild.remove();
  return el;
}

/** Replace an element's children (null/false skipped, arrays flattened). */
export function fill(el, ...children) {
  return append(clear(el), children);
}

/** Capture-mode badge for a swing: "Slow-mo 120" or "Real-time" (short: "Slow-mo"). */
export function badge(swing, short = false) {
  const slow = swing.mode === 'slow-motion';
  const fps = swing.capture_fps;
  return h('span', { class: `badge badge-${slow ? 'slow' : 'real'}`, title: slow ? `Filmed in slow motion at ${fps} fps` : `Filmed at normal speed, ${fps} fps` },
    slow ? (short ? 'Slow-mo' : `Slow-mo ${fps}`) : 'Real-time');
}

export function announce(text) {
  const el = document.getElementById('announcer');
  if (!el) return;
  el.textContent = '';
  requestAnimationFrame(() => { el.textContent = text; });
}
