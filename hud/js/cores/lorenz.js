'use strict';
/* <<core:lorenz */
/* 洛伦兹 · Jarvis core (2027-01-01, branch dev). A Lorenz attractor drawn as one long glowing thread: the butterfly
   is traced from the start, its head bright, its tail fading, and the tracing speed follows Jarvis's state.
   idle = slow drift; listening = the trace speeds up and cools; thinking = fastest, colour leans toward the accent;
   speaking = the speed and colour beat with the voice (U.uVib). Drag / palm turns it, wheel zooms, double-click resets. */
SKCORES.lorenz = function () {
  const TAU = Math.PI * 2, lite = typeof small !== 'undefined' && small;
  const grp = new THREE.Group(); scene.add(grp);
  const tilt = new THREE.Group(); grp.add(tilt);
  const N = lite ? 14000 : 34000;
  const ctl = skControl();

  /* ---- the curve: integrate the Lorenz system with RK2 and normalise it into the scene's box ---- */
  const pos = new Float32Array(N * 3), prog = new Float32Array(N);
  { let x = 0.1, y = 0, z = 0; const s = 10, r = 28, b = 8 / 3, h = 0.0035;
    let minx = 1e9, maxx = -1e9, miny = 1e9, maxy = -1e9, minz = 1e9, maxz = -1e9;
    const f = (x, y, z) => [s * (y - x), x * (r - z) - y, x * y - b * z];
    for (let i = 0; i < N; i++) {
      const [dx1, dy1, dz1] = f(x, y, z);
      const [dx2, dy2, dz2] = f(x + h * dx1, y + h * dy1, z + h * dz1);
      x += h * (dx1 + dx2) / 2; y += h * (dy1 + dy2) / 2; z += h * (dz1 + dz2) / 2;
      pos[i * 3] = x; pos[i * 3 + 1] = y; pos[i * 3 + 2] = z;
      prog[i] = i / (N - 1);
      if (x < minx) minx = x; if (x > maxx) maxx = x;
      if (y < miny) miny = y; if (y > maxy) maxy = y;
      if (z < minz) minz = z; if (z > maxz) maxz = z;
    }
    const cx = (minx + maxx) / 2, cy = (miny + maxy) / 2, cz = (minz + maxz) / 2;
    const k = 1.35 / Math.max(maxx - minx, maxy - miny, maxz - minz) * 2;
    for (let i = 0; i < N; i++) {
      pos[i * 3] = (pos[i * 3] - cx) * k; pos[i * 3 + 1] = (pos[i * 3 + 2] - cz) * k; pos[i * 3 + 2] = (pos[i * 3 + 1] - cy) * k;
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('aP', new THREE.BufferAttribute(prog, 1));
  geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 3);

  const FU = { uTime: { value: 0 }, uHead: { value: 0 }, uFade: { value: 0 }, uVib: { value: 0 }, uPixel: U.uPixel,
    uHi: { value: new THREE.Vector3(1.0, 0.66, 0.36) }, uCool: { value: new THREE.Vector3(0.52, 0.86, 1.0) } };
  const mat = skAdd(FU, `
      uniform float uTime, uHead, uFade, uVib, uPixel; uniform vec3 uHi, uCool;
      attribute float aP; varying vec3 vC; varying float vA;
      void main() {
        if (aP > uHead) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); gl_PointSize = 0.0; return; }
        vec3 p = position;
        p += uVib * 0.018 * vec3(sin(aP * 44.0 + uTime * 9.0), cos(aP * 37.0 - uTime * 7.0), sin(aP * 29.0 + uTime * 5.0));
        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;
        float head = smoothstep(uHead - 0.16, uHead, aP);                    /* brightest at the writing point */
        float tail = smoothstep(0.0, 0.35, aP);                              /* fade in from the first stroke */
        gl_PointSize = (1.2 + 3.4 * head) * uPixel * (2.0 / max(0.25, -mv.z));
        vC = mix(uCool, uHi, 0.25 + 0.75 * head);
        vA = (0.16 + 0.84 * head) * tail * uFade;
      }`, SK_SOFT_F);

  const body = new THREE.Points(geo, mat);
  body.frustumCulled = false;
  tilt.add(body);

  /* the bright bead at the writing point */
  const bead = new THREE.Sprite(new THREE.SpriteMaterial({ color: 0xffe2c2, transparent: true, opacity: 0,
    blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false }));
  bead.scale.setScalar(0.16); tilt.add(bead);

  let t = 0, fade = 0, head = 0.0, vx = 0, vy = 0;
  return {
    msg() {},
    frame(dt) {
      dt = Math.min(dt, 0.1);
      const st = typeof state === 'string' ? state : 'idle';
      const vib = st === 'speaking' ? (U.uVib.value || 0) : 0;
      const g = U.uGain.value;
      t += dt; fade = Math.min(1, fade + dt / 0.9);
      const speed = st === 'listening' ? 0.11 : st === 'thinking' ? 0.26 : st === 'speaking' ? 0.10 + vib * 0.16 : 0.055;
      head += dt * speed;
      if (head > 1.06) head = 0;
      const i = Math.max(0, Math.min(N - 2, Math.floor(Math.min(1, head) * (N - 1))));
      bead.position.set(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]);
      bead.material.opacity = 0.85 * fade * g * (0.75 + 0.25 * Math.sin(t * 5.5));
      bead.scale.setScalar(0.13 + 0.05 * vib);
      FU.uHead.value = head; FU.uTime.value = t; FU.uVib.value = vib;
      FU.uFade.value = fade * g;
      FU.uHi.value.set(st === 'thinking' ? 1.0 : 1.0, st === 'thinking' ? 0.82 : 0.66, st === 'thinking' ? 0.5 : 0.36);
      ctl.step(dt); grp.scale.setScalar(ctl.zoom);
      tilt.rotation.set(-0.32 + ctl.pitch + 0.04 * Math.sin(t * 0.11), ctl.yaw + t * 0.06, 0.08 * Math.sin(t * 0.07), 'XYZ');
      grp.visible = g > 0.02;
      skQuiet(0.93);
    },
    dispose() { ctl.dispose(); scene.remove(grp); geo.dispose(); mat.dispose(); bead.material.dispose(); }
  };
};
/* core:lorenz>> */
