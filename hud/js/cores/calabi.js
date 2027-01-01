'use strict';
/* <<core:calabi */
/* 卡拉比-丘 · Jarvis core (2027-01-01, branch dev), after 澜's Calabi-Yau core.
   A cross-section of the quintic threefold, x^5 + y^5 + z^5 - 5xyz = 1, sampled as a point cloud and
   slowly turned in 4D (so the three lobes braid through one another).
   idle = gentle turn; listening = points pull inward and colour cools; thinking = the 4D turn speeds up;
   speaking = the cloud shivers with the voice (U.uVib). Drag / palm turns it, wheel zooms, double-click resets. */
SKCORES.calabi = function () {
  const TAU = Math.PI * 2, lite = typeof small !== 'undefined' && small;
  const grp = new THREE.Group(); scene.add(grp);
  const tilt = new THREE.Group(); grp.add(tilt);
  const ctl = skControl();

  /* rejection-sample the implicit surface: keep points whose polynomial is nearly zero */
  const MAX = lite ? 900000 : 2600000, TOL = 0.055, R = 1.62;
  const pos = [], col = [];
  let seed = 20270101;
  const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
  for (let i = 0; i < MAX && pos.length < (lite ? 12000 : 26000) * 3; i++) {
    const x = (rnd() * 2 - 1) * R, y = (rnd() * 2 - 1) * R, z = (rnd() * 2 - 1) * R;
    const f = x * x * x * x * x + y * y * y * y * y + z * z * z * z * z - 5 * x * y * z - 1;
    if (Math.abs(f) < TOL) {
      pos.push(x, y, z);
      const r = Math.hypot(x, y, z) / R;
      col.push(0.55 + 0.45 * (1 - r), 0.72 + 0.25 * (1 - r), 1.0);
    }
  }
  const N = pos.length / 3;
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 3));
  geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(col), 3));
  geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 3);

  const FU = { uTime: { value: 0 }, uFade: { value: 0 }, uVib: { value: 0 }, uPixel: U.uPixel, uSpin: { value: 0.12 },
    uPull: { value: 1.0 }, uHi: { value: new THREE.Vector3(1.0, 0.74, 0.44) }, uCool: { value: new THREE.Vector3(0.55, 0.86, 1.0) } };
  const mat = skAdd(FU, `
      uniform float uTime, uFade, uVib, uPixel, uSpin, uPull; uniform vec3 uHi, uCool;
      attribute vec3 color; varying vec3 vC; varying float vA;
      void main() {
        vec3 p = position * uPull;
        /* a 4D turn: the point leaves with a fourth coordinate, mixed back in below */
        float a = uTime * uSpin;
        float w = length(p) * 0.35;
        float cw = cos(w + a), sw = sin(w + a);
        p = vec3(p.x * cw - p.y * sw, p.x * sw + p.y * cw, p.z) * (0.9 + 0.1 * sin(a * 0.7));
        p += uVib * 0.014 * vec3(sin(p.y * 9.0 + uTime * 8.0), cos(p.z * 8.0 - uTime * 6.0), sin(p.x * 7.0 + uTime * 5.0));
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        gl_PointSize = 1.25 * uPixel * (2.4 / max(0.25, -mv.z));
        vC = mix(uCool, uHi, color.r);
        vA = uFade * (0.25 + 0.55 * color.g);
      }`, SK_SOFT_F);

  const body = new THREE.Points(geo, mat);
  body.frustumCulled = false;
  tilt.add(body);

  let t = 0, fade = 0, spin = 0.12;
  return {
    msg() {},
    frame(dt) {
      dt = Math.min(dt, 0.1);
      const st = typeof state === 'string' ? state : 'idle';
      const vib = st === 'speaking' ? (U.uVib.value || 0) : 0;
      const g = U.uGain.value;
      t += dt; fade = Math.min(1, fade + dt / 0.9);
      const sp = st === 'thinking' ? 0.42 : st === 'listening' ? 0.08 : 0.12;
      spin += (sp - spin) * Math.min(1, dt * 1.5);
      FU.uTime.value = t; FU.uFade.value = fade * g; FU.uVib.value = vib; FU.uSpin.value = spin;
      FU.uPull.value = st === 'listening' ? 0.86 : 1.0;
      ctl.step(dt); grp.scale.setScalar(ctl.zoom);
      tilt.rotation.set(-0.25 + ctl.pitch + 0.04 * Math.sin(t * 0.11), ctl.yaw + t * 0.05, 0.05 * Math.sin(t * 0.07), 'XYZ');
      grp.visible = g > 0.02;
      skQuiet(0.93);
    },
    dispose() { ctl.dispose(); scene.remove(grp); geo.dispose(); mat.dispose(); }
  };
};
/* core:calabi>> */
