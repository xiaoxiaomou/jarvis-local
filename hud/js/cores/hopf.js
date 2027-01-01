'use strict';
/* <<core:hopf */
/* 霍普夫纤维 · Jarvis core (2027-01-01, branch dev), after 澜's Hopf fibration core.
   Every point lives on a circle that fills all of S³; the fibres are projected back into 3D with a
   stereographic map and slowly turn in 4D, so the rings weave through each other and never cross.
   idle = slow drift; listening = the fibres close in (projection pole moves); thinking = faster swirl;
   speaking = the fibres shiver with the voice (U.uVib). Drag / palm turns it, wheel zooms, double-click resets. */
SKCORES.hopf = function () {
  const TAU = Math.PI * 2, lite = typeof small !== 'undefined' && small;
  const grp = new THREE.Group(); scene.add(grp);
  const tilt = new THREE.Group(); grp.add(tilt);
  const N = lite ? 7000 : 16000;
  const ctl = skControl();

  /* random base points on the 2-sphere (theta, phi) and a parameter t along each fibre */
  const aT = new Float32Array(N), aB = new Float32Array(N * 3);
  let seed = 20270101;
  const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
  for (let i = 0; i < N; i++) {
    const u = rnd(), v = rnd(), w = rnd();
    const th = Math.acos(2 * u - 1) * 2;            // 0..2π
    const ph = v * TAU;
    aT[i] = w * TAU;
    aB[i * 3] = th; aB[i * 3 + 1] = ph; aB[i * 3 + 2] = rnd();
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(N * 3), 3));
  geo.setAttribute('aT', new THREE.BufferAttribute(aT, 1));
  geo.setAttribute('aB', new THREE.BufferAttribute(aB, 3));
  geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 4);

  const FU = { uTime: { value: 0 }, uFade: { value: 0 }, uVib: { value: 0 }, uPixel: U.uPixel, uPole: { value: 1.0 },
    uHi: { value: new THREE.Vector3(1.0, 0.72, 0.42) }, uCool: { value: new THREE.Vector3(0.55, 0.86, 1.0) } };
  const mat = skAdd(FU, `
      uniform float uTime, uFade, uVib, uPixel, uPole; uniform vec3 uHi, uCool;
      attribute float aT; attribute vec3 aB;
      varying vec3 vC; varying float vA;
      void main() {
        float th = aB.x, ph = aB.y, sd = aB.z;
        float c = cos(th * 0.5), s = sin(th * 0.5);
        float a1 = aT + uTime * (0.12 + 0.10 * sd);
        float a2 = aT + ph + uTime * (0.09 + 0.07 * sd);
        vec4 q = vec4(c * cos(a1), c * sin(a1), s * cos(a2), s * sin(a2));
        float r = uTime * 0.06;
        float cr = cos(r), sr = sin(r);
        q = vec4(q.x * cr - q.w * sr, q.y * cr - q.z * sr, q.z * cr + q.y * sr, q.w * cr + q.x * sr);
        float d = max(0.22, (1.0 - q.w) * uPole);
        vec3 p = q.xyz / d * 0.42;
        p += uVib * 0.012 * vec3(sin(aT * 19.0 + uTime * 8.0), cos(aT * 17.0 - uTime * 6.0), sin(aT * 23.0 + uTime * 5.0));
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        gl_PointSize = (1.1 + 1.5 * abs(sin(aT * 3.0 + uTime * 0.8))) * uPixel * (2.0 / max(0.28, -mv.z));
        vC = mix(uCool, uHi, 0.5 + 0.5 * sin(th * 2.0 + ph + uTime * 0.3));
        vA = uFade * (0.28 + 0.34 * abs(sin(aT * 2.0)));
      }`, SK_SOFT_F);

  const body = new THREE.Points(geo, mat);
  body.frustumCulled = false;
  tilt.add(body);

  let t = 0, fade = 0, pole = 1.0;
  return {
    msg() {},
    frame(dt) {
      dt = Math.min(dt, 0.1);
      const st = typeof state === 'string' ? state : 'idle';
      const vib = st === 'speaking' ? (U.uVib.value || 0) : 0;
      const g = U.uGain.value;
      t += dt; fade = Math.min(1, fade + dt / 0.9);
      const wantPole = st === 'listening' ? 0.72 : st === 'thinking' ? 1.32 : 1.0;
      pole += (wantPole - pole) * Math.min(1, dt * 1.6);
      FU.uTime.value = t; FU.uFade.value = fade * g; FU.uVib.value = vib; FU.uPole.value = pole;
      ctl.step(dt); grp.scale.setScalar(ctl.zoom);
      tilt.rotation.set(-0.22 + ctl.pitch + 0.04 * Math.sin(t * 0.1), ctl.yaw + t * 0.05, 0.06 * Math.sin(t * 0.08), 'XYZ');
      grp.visible = g > 0.02;
      skQuiet(0.93);
    },
    dispose() { ctl.dispose(); scene.remove(grp); geo.dispose(); mat.dispose(); }
  };
};
/* core:hopf>> */
