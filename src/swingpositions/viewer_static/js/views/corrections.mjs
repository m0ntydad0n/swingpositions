// Corrections toolbar: count, export, import, clear-all. Saved in this browser only.
import { exportPayload, validateImport } from '../core.mjs';
import { announce, h, fill } from '../dom.mjs';

export function correctionsPanel(ctx, { compact = false } = {}) {
  const { store, swings } = ctx;
  const summary = h('p', { class: 'corr-summary' });
  const status = h('p', { class: 'corr-status', role: 'status' });
  const file = h('input', { type: 'file', accept: 'application/json,.json', class: 'sr-only', tabindex: '-1', 'aria-hidden': 'true' });
  const btnExport = h('button', { type: 'button', class: 'quiet' }, 'Export');
  const btnImport = h('button', { type: 'button', class: 'quiet' }, 'Import');
  const btnClear = h('button', { type: 'button', class: 'quiet danger' }, 'Clear all');
  const confirmBox = h('div', { class: 'confirm', hidden: true, role: 'alertdialog', 'aria-label': 'Confirm clear all' });
  const el = h('section', { class: `corrections${compact ? ' compact' : ''}`, 'aria-label': 'Your corrections' },
    h('div', { class: 'corr-text' },
      h('h3', { class: 'corr-title' }, 'Your corrections'),
      summary,
      h('p', { class: 'corr-note' }, store.persistent
        ? 'Saved in this browser only. Export a copy to keep them or move them to another device.'
        : 'This browser is blocking storage, so corrections last only until you close the tab. Export them before you leave.')),
    h('div', { class: 'corr-actions' }, btnExport, btnImport, btnClear, file),
    confirmBox, status);

  function refresh() {
    const { positions, swings: n } = store.count();
    summary.textContent = positions
      ? `${positions} position${positions === 1 ? '' : 's'} moved on ${n} swing${n === 1 ? '' : 's'}.`
      : 'None yet. Open a swing, pick a position, step to the frame you want and press the Set button (or S).';
    btnExport.disabled = !positions;
    btnClear.disabled = !positions;
  }

  btnExport.addEventListener('click', () => {
    const payload = exportPayload(store.all());
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = h('a', { href: url, download: `swing-position-corrections-${payload.exported.slice(0, 10)}.json` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    say('Exported. Check your downloads folder.');
  });

  btnImport.addEventListener('click', () => file.click());
  file.addEventListener('change', async () => {
    const f = file.files?.[0];
    file.value = '';
    if (!f) return;
    if (f.size > 1_000_000) { say('That file is too big to be a corrections export.', true); return; }
    const res = validateImport(await f.text(), swings);
    if (!res.ok) { say(`Not imported: ${res.error}`, true); return; }
    store.merge(res.corrections);
    say(`Imported ${res.count} correction${res.count === 1 ? '' : 's'} on ${res.swings} swing${res.swings === 1 ? '' : 's'}.`);
  });

  btnClear.addEventListener('click', () => {
    fill(confirmBox, 
      h('p', {}, `Remove all ${store.count().positions} corrections from this browser? The analyzer's picks come back. This can't be undone unless you exported them.`),
      h('div', { class: 'row' },
        h('button', { type: 'button', class: 'primary danger-fill', onclick: () => { store.clearAll(); confirmBox.hidden = true; say('All corrections cleared.'); } }, 'Yes, clear all'),
        h('button', { type: 'button', class: 'quiet', onclick: () => { confirmBox.hidden = true; btnClear.focus(); } }, 'Keep them')));
    confirmBox.hidden = false;
    confirmBox.querySelector('button')?.focus();
  });

  function say(text, bad = false) {
    status.textContent = text;
    status.classList.toggle('bad', bad);
    announce(text);
  }

  const off = store.subscribe(refresh);
  refresh();
  return { el, destroy: off };
}
