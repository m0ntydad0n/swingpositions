// Screenshots of a built viewer site with headless Google Chrome over CDP (Node 22+, no dependencies).
//
//   swingpositions viewer --demo --out demo-site --serve 8931 &
//   node scripts/screenshots.mjs --base http://127.0.0.1:8931/ --out docs/images            # README shots
//   node scripts/screenshots.mjs --base http://127.0.0.1:8931/ --out /tmp/shots --sweep     # every page, 390 + 1440
//
// Options: --chrome PATH (default: Google Chrome on macOS, else $CHROME or google-chrome), --cdp-port N.
// Prints console errors and any element that overflows the page horizontally; exits 1 if there are any.
import { spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const args = Object.fromEntries(process.argv.slice(2).reduce((a, v, i, all) => (v.startsWith('--')
  ? [...a, [v.slice(2), all[i + 1] && !all[i + 1].startsWith('--') ? all[i + 1] : true]] : a), []));
const BASE = String(args.base || 'http://127.0.0.1:8931/').replace(/\/?$/, '/');
const OUT = args.out || 'docs/images';
const CDP_PORT = Number(args['cdp-port'] || 9342);
const CHROME = args.chrome || process.env.CHROME || (process.platform === 'darwin'
  ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' : 'google-chrome');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

class CDP {
  constructor(url) { this.url = url; this.id = 0; this.pending = new Map(); this.handlers = []; }
  open() {
    return new Promise((res, rej) => {
      this.ws = new WebSocket(this.url);
      this.ws.onopen = () => res();
      this.ws.onerror = (e) => rej(new Error(`ws error ${e.message || ''}`));
      this.ws.onmessage = (ev) => {
        const m = JSON.parse(ev.data);
        if (m.id && this.pending.has(m.id)) {
          const { resolve, reject } = this.pending.get(m.id);
          this.pending.delete(m.id);
          if (m.error) reject(new Error(`${m.error.message} ${m.error.data || ''}`)); else resolve(m.result);
        } else if (m.method) this.handlers.forEach((h) => h(m));
      };
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => this.pending.set(id, { resolve, reject }));
  }
  on(fn) { this.handlers.push(fn); }
  close() { try { this.ws.close(); } catch { /* ignore */ } }
}

async function evaluate(cdp, expr) {
  const r = await cdp.send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(`eval failed: ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}`);
  return r.result.value;
}

// Wait until the view is rendered, fonts and visible images are loaded and every video sits on its frame.
const SETTLE = `(async () => {
  const t0 = performance.now();
  const until = async (fn, ms = 15000) => { while (!(await fn())) { if (performance.now() - t0 > ms) return false; await new Promise(r => setTimeout(r, 50)); } return true; };
  await until(() => document.querySelector('#view .view, #view .panel, #view .load-error'));
  await document.fonts.ready;
  await until(() => [...document.images].filter(i => { const r = i.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; }).every(i => i.complete));
  const ok = await until(() => [...document.querySelectorAll('.player')].every(p => { const v = p.querySelector('video'); return v.readyState >= 2 && !v.seeking && p.dataset.seeked === p.dataset.frame; }));
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return ok;
})()`;

const OVERFLOW = `(() => { const W = document.documentElement.clientWidth; return [...document.querySelectorAll('body *')]
  .filter(e => { const r = e.getBoundingClientRect(); return r.width && r.right > W + 1 && !e.closest('.table-scroll'); })
  .slice(0, 5).map(e => (e.className && e.className.baseVal === undefined ? e.className : e.tagName)); })()`;

async function main() {
  const data = await (await fetch(`${BASE}data.json`)).json();
  const [a, b] = data.swings;
  const readme = [
    ['swing-desktop-1440', 1440, 900, 1, false, `#/swing/${(data.swings[1] || a).id}/P4`],
    ['gallery-phone-390', 390, 844, 2, true, '#/gallery/P7'],
  ];
  const pages = [['list', '#/'], ['swing-P4', `#/swing/${a.id}/P4`], ['gallery-P7', '#/gallery/P7'], ['tempo', '#/tempo'],
    ['compare', b ? `#/compare/${a.id}/${b.id}/P4` : '#/compare'], ['about', '#/about'],
    ...(data.coach ? [['coach', '#/coach'], ['knowledge', '#/knowledge/early_extension']] : [])];
  const shots = args.sweep
    ? [[390, 844, 2, true], [1024, 768, 1, false], [1440, 900, 1, false]].flatMap(([w, h, d, m]) => pages.map(([n, hash]) => [`${w}-${n}`, w, h, d, m, hash]))
    : readme;

  mkdirSync(OUT, { recursive: true });
  const profile = mkdtempSync(join(tmpdir(), 'swingpositions-chrome-'));
  const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--hide-scrollbars', '--mute-audio', 'about:blank'], { stdio: 'ignore' });
  const problems = [];
  let cdp;
  try {
    let ver;
    for (let i = 0; i < 100 && !ver; i++) { try { ver = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/version`)).json(); } catch { await sleep(100); } }
    if (!ver) throw new Error('Chrome did not start');
    const target = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/new?about:blank`, { method: 'PUT' })).json();
    cdp = new CDP(target.webSocketDebuggerUrl);
    await cdp.open();
    cdp.on((m) => {
      if (m.method === 'Runtime.exceptionThrown') problems.push(`exception: ${m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text}`);
      if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') problems.push(`console.error: ${m.params.args.map((x) => x.value ?? x.description).join(' ')}`);
      if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') problems.push(`log: ${m.params.entry.text} ${m.params.entry.url || ''}`);
    });
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Log.enable');
    console.log(`${ver.Browser}; ${BASE}`);
    let nav = 0;
    for (const [name, w, h, dpr, mobile, hash] of shots) {
      await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: dpr, mobile });
      await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: mobile });
      await cdp.send('Page.navigate', { url: `${BASE}?n=${++nav}${hash}` });
      await sleep(200);
      const settled = await evaluate(cdp, SETTLE);
      await evaluate(cdp, 'window.scrollTo(0, 0)');
      const overflow = await evaluate(cdp, OVERFLOW);
      if (overflow.length) problems.push(`${name}: horizontal overflow ${overflow.join(', ')}`);
      const shot = await cdp.send('Page.captureScreenshot', { format: 'png' });
      writeFileSync(join(OUT, `${name}.png`), Buffer.from(shot.data, 'base64'));
      console.log(`${name}.png settled=${settled}${overflow.length ? ` OVERFLOW ${overflow.join(',')}` : ''}`);
    }
  } finally {
    cdp?.close();
    chrome.kill();
    await sleep(300);
    rmSync(profile, { recursive: true, force: true });
  }
  for (const p of problems) console.log(`PROBLEM ${p}`);
  process.exit(problems.length ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(2); });
