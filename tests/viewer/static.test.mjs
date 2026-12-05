// Checks on the viewer's static source (what `swingpositions viewer` copies into every site).
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join, relative } from 'node:path';
import { test } from 'node:test';
import { STATIC } from './helpers.mjs';

const walk = (d) => readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(d, e.name)) : [join(d, e.name)]));
const js = walk(join(STATIC, 'js')).filter((f) => f.endsWith('.mjs'));

test('source never builds DOM from HTML strings', () => {
  assert.ok(js.length >= 10);
  for (const f of js) {
    const t = readFileSync(f, 'utf8');
    assert.doesNotMatch(t, /innerHTML|outerHTML|insertAdjacentHTML|document\.write/, relative(STATIC, f));
  }
});

test('source makes no network calls beyond its own files', () => {
  for (const f of js) {
    const t = readFileSync(f, 'utf8').replace(/http:\/\/www\.w3\.org\/2000\/svg/g, '');
    assert.doesNotMatch(t, /https?:\/\//, `${relative(STATIC, f)} references an absolute URL`);
  }
});

test('index.html has noindex, a strict CSP and only relative asset URLs', () => {
  const html = readFileSync(join(STATIC, 'index.html'), 'utf8');
  assert.match(html, /<meta name="robots" content="noindex">/);
  const csp = (html.match(/http-equiv="Content-Security-Policy" content="([^"]+)"/) || [])[1] || '';
  const dirs = csp.split(';').map((d) => d.trim());
  assert.equal(dirs[0], "default-src 'self'");
  for (const d of ["script-src 'self'", "media-src 'self'", "img-src 'self' data:", "object-src 'none'"]) assert.ok(dirs.includes(d), `CSP has ${d}`);
  for (const m of html.matchAll(/(?:src|href)="([^"]+)"/g)) {
    assert.ok(!/^(https?:)?\/\//.test(m[1]) && !m[1].startsWith('/'), `asset URL must be relative: ${m[1]}`);
  }
  const css = readFileSync(join(STATIC, 'app.css'), 'utf8');
  for (const m of css.matchAll(/url\('([^']+)'\)/g)) assert.ok(!/^(\/|https?:)/.test(m[1]), `css url relative: ${m[1]}`);
});

test('every module import resolves to a shipped file', () => {
  for (const f of js) {
    for (const m of readFileSync(f, 'utf8').matchAll(/from '(\.[^']+)'/g)) {
      const target = join(f, '..', m[1]);
      assert.ok(walk(STATIC).includes(target), `${relative(STATIC, f)} imports missing ${m[1]}`);
    }
  }
});

test('the font licence ships with the fonts', () => {
  const fonts = readdirSync(join(STATIC, 'fonts'));
  assert.ok(fonts.includes('OFL.txt'));
  assert.match(readFileSync(join(STATIC, 'fonts', 'OFL.txt'), 'utf8'), /SIL OPEN FONT LICENSE Version 1\.1/);
});
