// App shell: load data, route by hash, mount one view at a time.
import { backLink, formatRoute, modeSplit, parseRoute, siteTitle } from './core.mjs';
import { h, fill } from './dom.mjs';
import { createStore } from './store.mjs';
import { listView } from './views/list.mjs';
import { swingView } from './views/swing.mjs';
import { galleryView } from './views/gallery.mjs';
import { compareView } from './views/compare.mjs';
import { tempoView } from './views/tempo.mjs';
import { aboutView } from './views/about.mjs';
import { coachView } from './views/coach.mjs';
import { knowledgeView } from './views/knowledge.mjs';
import { hasCoach } from './coach-data.mjs';

const VIEWS = { list: listView, swing: swingView, gallery: galleryView, compare: compareView, tempo: tempoView, about: aboutView, coach: coachView, knowledge: knowledgeView };
const NAV_FOR = { list: 'list', swing: 'list', gallery: 'gallery', compare: 'compare', tempo: 'tempo', about: 'about', coach: 'coach', knowledge: 'knowledge' };
const TITLES = { list: 'Swings', swing: 'Swing', gallery: 'Gallery', compare: 'Compare', tempo: 'Tempo', about: 'About', coach: 'Coach', knowledge: 'Knowledge' };

const root = document.getElementById('view');
let current = null; // { name, view }
let ctx = null;
let site = 'Swing positions';
const scrollMemory = {};

async function boot() {
  let data;
  try {
    const res = await fetch('data.json');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    data = await res.json();
    if (!Array.isArray(data.swings) || !data.swings.length) throw new Error('data.json has no swings');
  } catch (err) {
    fill(root, h('section', { class: 'load-error' },
      h('h2', {}, 'The swing data did not load'),
      h('p', {}, `Reload the page to try again. (${err.message})`)));
    return;
  }
  const swings = [...data.swings].sort((a, b) => a.n - b.n);
  const byId = new Map(swings.map((s) => [s.id, s]));
  const store = createStore(swings);
  const cache = new Map();
  const fetchJson = (path) => {
    if (!cache.has(path)) {
      cache.set(path, fetch(path).then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
        .catch((e) => { cache.delete(path); throw e; }));
    }
    return cache.get(path);
  };
  const coach = hasCoach(data);
  ctx = {
    data, swings, byId, store, coach,
    loadCoach() { return coach ? fetchJson(data.coach.report) : Promise.resolve(null); },
    loadKnowledge() { return coach ? fetchJson(data.coach.knowledge) : Promise.resolve(null); },
    go(route, { replace = false } = {}) {
      const hash = formatRoute(route);
      if (replace) { history.replaceState(null, '', hash); onRoute(); } else if (location.hash !== hash) location.hash = hash; else onRoute();
    },
    replaceHash(route) { history.replaceState(null, '', formatRoute(route)); markNav(route); },
  };
  fillHeader(data, swings);
  // the Coach tab and knowledge library exist only when the site was built with a coach report
  for (const el of document.querySelectorAll('.nav a[data-nav="coach"], .nav a[data-nav="knowledge"]')) el.hidden = !coach;
  window.addEventListener('hashchange', onRoute);
  document.addEventListener('keydown', (e) => current?.view.keydown?.(e));
  onRoute();
}

function fillHeader(data, swings) {
  site = siteTitle(data.site);
  document.getElementById('site-title').textContent = site;
  const intro = data.site && typeof data.site.intro === 'string' && data.site.intro.trim() ? data.site.intro.trim() : null;
  const videos = new Set(swings.map((s) => s.source?.video).filter(Boolean)).size;
  const counts = `${swings.length} swing${swings.length === 1 ? '' : 's'}${videos ? ` from ${videos} video${videos === 1 ? '' : 's'}` : ''}, `
    + `${modeSplit(swings)}.`;
  document.getElementById('session-line').textContent = intro ? `${intro} ${counts}` : counts;
  const back = backLink(data.site);
  if (back) {
    const crumb = document.getElementById('crumb');
    fill(crumb, h('a', { href: back.href }, back.label), ' ', h('span', { 'aria-hidden': 'true' }, '/'), ` ${site}`);
    crumb.hidden = false;
    document.getElementById('foot-line').append(' ', h('a', { href: back.href }, `Back to ${back.label}`));
  }
}

function markNav(route) {
  const key = NAV_FOR[route.view] || 'list';
  for (const a of document.querySelectorAll('.nav a')) {
    if (a.dataset.nav === key) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
}

function onRoute() {
  const route = parseRoute(location.hash);
  markNav(route);
  if (route.view === 'notfound' || ((route.view === 'coach' || route.view === 'knowledge') && !ctx.coach)) {
    unmount();
    document.title = `Not found · ${site}`;
    fill(root, h('section', { class: 'panel narrow' },
      h('h2', { class: 'view-title', tabindex: '-1' }, 'That page does not exist'),
      h('p', {}, 'The link may be from an older version. '), h('a', { href: '#/' }, 'Go to all swings')));
    return;
  }
  if (current && current.name === route.view && current.view.update?.(route)) {
    finishRender(route, false);
    return;
  }
  if (current) scrollMemory[current.name] = window.scrollY;
  unmount();
  const view = VIEWS[route.view](ctx, route);
  current = { name: route.view, view };
  fill(root, view.el);
  finishRender(route, true);
}

function finishRender(route, fresh) {
  document.title = `${current.view.title?.() || TITLES[route.view]} · ${site}`;
  document.documentElement.dataset.view = route.view;
  if (!fresh) return;
  const y = route.view === 'list' ? scrollMemory.list || 0 : 0;
  window.scrollTo(0, y);
  const head = root.querySelector('.view-title');
  if (head && document.activeElement && document.activeElement !== document.body) head.focus({ preventScroll: true });
}

function unmount() {
  if (current) current.view.destroy?.();
  current = null;
}

boot();
