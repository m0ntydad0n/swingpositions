// Frame-accurate video player with its own controls below the picture (no native overlay).
import { clamp, frameToTime, mediaTimeToFrame, P_KEYS, realSeconds, secondsDigits, timeToFrame, fmtSigned, TIMELINE_FPS } from './core.mjs';
import { h } from './dom.mjs';

export const SPEEDS = [0.25, 0.5, 1];

/**
 * opts: { swing, frames(): {P1..P10}, selected(): 'P4', onFrame(f), compact, label, rateScale }
 */
export function createPlayer(opts) {
  const { swing } = opts;
  const total = swing.frames;
  const tl = swing.timeline_fps || TIMELINE_FPS; // media frames per second of playback
  const st = { frame: 0, target: null, speed: opts.speed || 1, rateScale: opts.rateScale || 1, alive: true, raf: 0 };

  const video = h('video', {
    class: 'video', muted: true, playsInline: true, preload: 'auto', disablePictureInPicture: true,
    'aria-label': opts.label || `Swing ${swing.n} video`, width: swing.width || 432, height: swing.height || 576,
  });
  video.setAttribute('playsinline', '');
  video.setAttribute('disableremoteplayback', '');
  video.muted = true;
  video.src = swing.video;

  const status = h('p', { class: 'stage-status', hidden: true });
  const stage = h('div', { class: 'stage' }, video, status);

  const btnBack = h('button', { type: 'button', class: 'ctl', 'aria-label': 'Back one frame', title: 'Back one frame (Left arrow)' }, '◀︎ 1');
  const btnPlay = h('button', { type: 'button', class: 'ctl ctl-play', 'aria-label': 'Play' }, 'Play');
  const btnFwd = h('button', { type: 'button', class: 'ctl', 'aria-label': 'Forward one frame', title: 'Forward one frame (Right arrow)' }, '1 ▶︎');
  const speedBtns = SPEEDS.map((sp) => h('button', {
    type: 'button', class: 'ctl ctl-speed', 'aria-pressed': String(sp === st.speed), dataset: { speed: String(sp) },
    onclick: () => setSpeed(sp),
  }, `${sp}×`));
  const speedGroup = h('div', { class: 'speed', role: 'group', 'aria-label': 'Playback speed' }, speedBtns);

  const range = h('input', {
    type: 'range', class: 'scrub', min: '0', max: String(total - 1), step: '1', value: '0',
    'aria-label': 'Frame', 'aria-valuetext': 'Frame 0',
  });
  const ticks = h('div', { class: 'ticks', 'aria-hidden': 'true' });
  const tickEls = {};
  for (const p of P_KEYS) {
    tickEls[p] = h('span', { class: 'tick', title: p });
    ticks.append(tickEls[p]);
  }
  const scrubWrap = h('div', { class: 'scrub-wrap' }, range, ticks);
  const readFrame = h('span', { class: 'read-frame' });
  const readTime = h('span', { class: 'read-time' });
  const readP = h('span', { class: 'read-p' });
  const readout = h('p', { class: 'readout', 'aria-live': 'off' }, readFrame, readTime, readP);

  const transport = h('div', { class: 'transport' },
    opts.compact ? null : h('div', { class: 'transport-main' }, btnBack, btnPlay, btnFwd),
    opts.compact ? h('div', { class: 'transport-main' }, btnBack, btnFwd) : null,
    opts.compact ? null : speedGroup);
  const controls = h('div', { class: 'controls' }, transport, scrubWrap, readout);
  const el = h('div', { class: `player${opts.compact ? ' compact' : ''}` }, stage, controls);

  btnBack.addEventListener('click', () => step(-1));
  btnFwd.addEventListener('click', () => step(1));
  btnPlay.addEventListener('click', () => toggle());
  range.addEventListener('input', () => { pause(); seekFrame(Number(range.value)); });
  video.addEventListener('click', () => toggle());

  video.addEventListener('loadedmetadata', () => { video.playbackRate = rate(); if (st.target !== null) seekFrame(st.target); });
  video.addEventListener('seeked', () => { if (video.paused) { setFrame(timeToFrame(video.currentTime, total, tl)); } el.dataset.seeked = String(st.frame); });
  video.addEventListener('play', () => { syncPlay(); loopStart(); });
  video.addEventListener('pause', () => { syncPlay(); });
  video.addEventListener('ended', () => { syncPlay(); });
  video.addEventListener('timeupdate', () => { if (!hasRVFC) setFrame(timeToFrame(video.currentTime, total, tl)); });
  video.addEventListener('error', () => {
    status.hidden = false;
    status.textContent = 'This video did not load. Check your connection and reload the page.';
  });

  const hasRVFC = typeof video.requestVideoFrameCallback === 'function';
  if (hasRVFC) {
    const onVF = (_now, meta) => {
      if (!st.alive) return;
      // mediaTime is the exact presentation time of the frame on screen.
      if (!video.seeking) setFrame(mediaTimeToFrame(meta.mediaTime, total, tl));
      video.requestVideoFrameCallback(onVF);
    };
    video.requestVideoFrameCallback(onVF);
  }

  function loopStart() {
    if (hasRVFC) return;
    cancelAnimationFrame(st.raf);
    const tick = () => {
      if (!st.alive || video.paused) return;
      setFrame(timeToFrame(video.currentTime, total, tl));
      st.raf = requestAnimationFrame(tick);
    };
    st.raf = requestAnimationFrame(tick);
  }

  function rate() { return clamp(st.speed * st.rateScale, 0.0625, 4); }

  function setSpeed(sp) {
    st.speed = sp;
    video.playbackRate = rate();
    for (const b of speedBtns) b.setAttribute('aria-pressed', String(Number(b.dataset.speed) === sp));
    opts.onSpeed?.(sp);
  }

  function setRateScale(k) { st.rateScale = k; video.playbackRate = rate(); }

  function setFrame(f) {
    if (f === st.frame) return;
    st.frame = f;
    render();
    opts.onFrame?.(f);
  }

  function seekFrame(f) {
    f = clamp(Math.round(f), 0, total - 1);
    st.target = f;
    st.frame = f;
    if (video.readyState >= 1) video.currentTime = frameToTime(f, tl);
    render();
    opts.onFrame?.(f);
  }

  function step(n) { pause(); seekFrame(st.frame + n); }

  function play() {
    if (st.frame >= total - 1) seekFrame(0);
    video.playbackRate = rate();
    const p = video.play();
    if (p && p.catch) p.catch(() => {});
  }
  function pause() {
    if (video.paused) return;
    video.pause();
    seekFrame(timeToFrame(video.currentTime, total, tl)); // settle on a clean frame boundary
  }
  function toggle() { if (video.paused || video.ended) play(); else pause(); }

  function syncPlay() {
    const playing = !video.paused && !video.ended;
    btnPlay.textContent = playing ? 'Pause' : 'Play';
    btnPlay.setAttribute('aria-label', playing ? 'Pause' : 'Play');
    el.classList.toggle('is-playing', playing);
  }

  function render() {
    const frames = opts.frames();
    const sel = opts.selected?.();
    const f = st.frame;
    range.value = String(f);
    range.setAttribute('aria-valuetext', `Frame ${f}`);
    readFrame.textContent = `Frame ${f} / ${total - 1}`;
    readTime.textContent = `${fmtSigned(realSeconds(frames.P1, f, swing.capture_fps), secondsDigits(swing.capture_fps))} from address`;
    const atP = P_KEYS.filter((p) => frames[p] === f);
    readP.textContent = atP.length ? atP.join(' · ') : '';
    el.dataset.frame = String(f);
    const corrected = opts.corrected?.() || [];
    for (const p of P_KEYS) {
      const pct = total > 1 ? frames[p] / (total - 1) : 0;
      tickEls[p].style.left = `calc(10px + (100% - 20px) * ${pct.toFixed(5)})`;
      tickEls[p].classList.toggle('sel', p === sel);
      tickEls[p].classList.toggle('fixed', corrected.includes(p));
    }
  }

  render();

  return {
    el, video, stage,
    seekFrame, step, play, pause, toggle, setSpeed, setRateScale, render,
    get frame() { return st.frame; },
    get speed() { return st.speed; },
    get playing() { return !video.paused && !video.ended; },
    destroy() {
      st.alive = false;
      cancelAnimationFrame(st.raf);
      video.pause();
      video.removeAttribute('src');
      video.load();
    },
  };
}
