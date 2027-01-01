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
