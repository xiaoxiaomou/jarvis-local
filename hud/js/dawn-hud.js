'use strict';
/* DawnUI bits for the Jarvis HUD (added 2027-01-01, branch dev)
   - 'segment-ring' style progress: the report gauge circle is redrawn as 40 lit/unlit ticks
   - 'toast-stack' style notices: window.jarvisToast(title, body, kind) shows a glass card top-right
     (the live link also calls it for {type:'toast'|'notice'} messages)
   Revert: delete this file's line from hex boot.js PARTS and the #toasts CSS in css/dawn.css. */

/* ---------- 1. segmented progress ring over #gaugeArc ---------- */
(function () {
  const arc = document.querySelector('#gaugeArc');
  const svg = arc && arc.ownerSVGElement;
  if (!svg) return;
  arc.style.opacity = '0';                       // keep the old arc for its dash animation, just hide it
  const NS = 'http://www.w3.org/2000/svg';
  const g = document.createElementNS(NS, 'g');
  const N = 40, r1 = 30.5, r2 = 37.4, cx = 42, cy = 42;
  const segs = [];
  for (let i = 0; i < N; i++) {
    const a = (-90 + i * (360 / N)) * Math.PI / 180;
    const ln = document.createElementNS(NS, 'line');
    ln.setAttribute('x1', (cx + r1 * Math.cos(a)).toFixed(2));
    ln.setAttribute('y1', (cy + r1 * Math.sin(a)).toFixed(2));
    ln.setAttribute('x2', (cx + r2 * Math.cos(a)).toFixed(2));
    ln.setAttribute('y2', (cy + r2 * Math.sin(a)).toFixed(2));
    ln.setAttribute('stroke-width', '3.4');
    ln.setAttribute('stroke-linecap', 'round');
    ln.setAttribute('stroke', 'rgba(170,200,215,.16)');
    g.appendChild(ln);
    segs.push(ln);
  }
  svg.appendChild(g);
  let last = -1;
  setInterval(() => {
    const num = document.querySelector('#gaugeNum');
    const pct = num ? (+num.textContent || 0) : 0;
    if (pct === last) return;
    last = pct;
    const lit = Math.round(pct / 100 * N);
    segs.forEach((ln, i) => ln.setAttribute('stroke', i < lit ? '#7FDBFF' : 'rgba(170,200,215,.16)'));
  }, 120);
})();

/* ---------- 2. toast stack ---------- */
(function () {
  let box = null;
  function ensure() {
    if (!box) {
      box = document.createElement('div');
      box.id = 'toasts';
      box.setAttribute('aria-live', 'polite');
      document.body.appendChild(box);
    }
    return box;
  }
  window.jarvisToast = function (title, body, kind) {
    const b = ensure();
    const t = document.createElement('div');
    t.className = 'toast' + (kind ? ' kind-' + kind : '');
    t.innerHTML = '<i></i><div><b></b><span></span></div>';
    t.querySelector('b').textContent = title || '贾维斯';
    t.querySelector('span').textContent = body || '';
    b.appendChild(t);
    requestAnimationFrame(() => t.classList.add('in'));
    const kill = () => { t.classList.remove('in'); setTimeout(() => t.remove(), 320); };
    t.addEventListener('click', kill);
    setTimeout(kill, kind === 'warn' ? 9000 : 6000);
    while (b.children.length > 4) b.firstChild.remove();
    return t;
  };
})();

/* ---------- 3. now-playing card, DawnUI vinyl-scrub style (jarvis/plugins/music.py pushes {type:'music'}) ---------- */
(function () {
  let audio = null, card = null, el = {}, dragging = false;
  const fmt = s => { s = Math.floor(s || 0); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  function ensure() {
    if (audio) return;
    audio = new Audio();
    audio.preload = 'auto';
    audio.addEventListener('play', () => card.classList.add('playing'));
    audio.addEventListener('pause', () => card.classList.remove('playing'));
    audio.addEventListener('ended', () => { card.classList.remove('on', 'playing'); el.pp.textContent = '▶'; });
    audio.addEventListener('timeupdate', () => {
      if (audio.duration > 0) {
        if (!dragging) el.bar.style.width = (audio.currentTime / audio.duration * 100).toFixed(1) + '%';
        el.time.textContent = fmt(audio.currentTime) + ' / ' + fmt(audio.duration);
      }
    });
    card = document.createElement('div');
    card.id = 'jvMusic';
    card.innerHTML = '<div class="disc" title="拖动进度条可以搓碟"><img alt=""></div>' +
      '<div class="m"><b></b><span></span><div class="mbar"><i></i></div></div>' +
      '<em class="t"></em><button type="button" class="pp" aria-label="播放/暂停">⏸</button>' +
      '<button type="button" class="x" aria-label="停止">✕</button>';
    document.body.appendChild(card);
    el.img = card.querySelector('img'); el.title = card.querySelector('b'); el.artist = card.querySelector('span');
    el.bar = card.querySelector('.mbar i'); el.time = card.querySelector('.t');
    el.pp = card.querySelector('.pp'); el.x = card.querySelector('.x');
    const mbar = card.querySelector('.mbar');
    const seekAt = ev => {
      const r = mbar.getBoundingClientRect();
      const k = Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width));
      if (audio.duration > 0) { audio.currentTime = k * audio.duration; el.bar.style.width = (k * 100).toFixed(1) + '%'; }
    };
    mbar.addEventListener('pointerdown', ev => { dragging = true; try { mbar.setPointerCapture(ev.pointerId); } catch (_) {} seekAt(ev); });
    mbar.addEventListener('pointermove', ev => { if (dragging) seekAt(ev); });
    mbar.addEventListener('pointerup', () => { dragging = false; });
    mbar.addEventListener('pointercancel', () => { dragging = false; });
    el.pp.addEventListener('click', () => { if (audio.paused) { audio.play(); el.pp.textContent = '⏸'; } else { audio.pause(); el.pp.textContent = '▶'; } });
    el.x.addEventListener('click', () => { audio.pause(); audio.currentTime = 0; card.classList.remove('on', 'playing'); });
  }
  window.jvMusic = function (m) {
    ensure();
    const a = m.action || 'play';
    if (a === 'play') {
      if (m.url) audio.src = m.url; else if (m.file) audio.src = 'file:///' + String(m.file).replace(/\\/g, '/');
      audio.play().catch(() => {});
      el.title.textContent = m.title || ''; el.artist.textContent = m.artist || '';
      if (m.cover) { el.img.src = m.cover; el.img.style.display = ''; } else { el.img.style.display = 'none'; }
      el.bar.style.width = '0%'; el.time.textContent = '';
      el.pp.textContent = '⏸';
      card.classList.add('on');
    } else if (a === 'pause') { audio.pause(); el.pp.textContent = '▶'; }
    else if (a === 'resume') { audio.play().catch(() => {}); el.pp.textContent = '⏸'; }
    else if (a === 'stop') { audio.pause(); audio.currentTime = 0; card.classList.remove('on', 'playing'); el.pp.textContent = '▶'; }
  };
  window.jvMusicStop = () => { if (audio) { audio.pause(); audio.currentTime = 0; } if (card) card.classList.remove('on', 'playing'); };
})();
