'use strict';
// Models: Santa, obstacles, pickups and roadside decorations, built from primitives.
(function (XR) {
  const { U, mat, tex, M } = XR;
  const G = {}; // shared geometries
  const md = (XR.models = {});

  function mesh(geo, material, x = 0, y = 0, z = 0, shadow = true) {
    const m = new THREE.Mesh(geo, material);
    m.position.set(x, y, z);
    m.castShadow = shadow;
    return m;
  }

  // ------------------------------------------------------------ Santa
  md.santa = function () {
    const root = new THREE.Group();
    const body = new THREE.Group(); root.add(body);
    const sphere = new THREE.SphereGeometry(1, 24, 18);
    const cap = (r, l) => new THREE.CapsuleGeometry(r, l, 6, 12);

    // legs (pivot at hip)
    const legs = [];
    for (const s of [-1, 1]) {
      const hip = new THREE.Group(); hip.position.set(s * 0.24, 0.98, 0); body.add(hip);
      hip.add(mesh(cap(0.18, 0.42), mat.santaRed, 0, -0.32, 0));
      const cuff = mesh(new THREE.CylinderGeometry(0.21, 0.21, 0.13, 16), mat.fur, 0, -0.62, 0); hip.add(cuff);
      const boot = mesh(new THREE.BoxGeometry(0.3, 0.26, 0.46), mat.black, 0, -0.82, -0.07); hip.add(boot);
      const toe = mesh(new THREE.SphereGeometry(0.15, 12, 10), mat.black, 0, -0.84, -0.28); toe.scale.set(1, 0.8, 1); hip.add(toe);
      const blade = mesh(new THREE.BoxGeometry(0.05, 0.08, 0.62), mat.skateBlade, 0, -1.0, -0.08, false);
      blade.visible = false; hip.add(blade);
      legs.push({ hip, blade });
    }
    // torso
    const torso = new THREE.Group(); torso.position.y = 1.0; body.add(torso);
    const belly = mesh(sphere, mat.santaRed, 0, 0.42, 0); belly.scale.set(0.62, 0.62, 0.55); torso.add(belly);
    const chest = mesh(sphere, mat.santaRed, 0, 0.82, 0.02); chest.scale.set(0.52, 0.42, 0.45); torso.add(chest);
    const hem = mesh(new THREE.TorusGeometry(0.5, 0.11, 12, 28), mat.fur, 0, 0.02, 0); hem.rotation.x = Math.PI / 2; hem.scale.set(1.08, 1, 1); torso.add(hem);
    const belt = mesh(new THREE.CylinderGeometry(0.6, 0.6, 0.13, 28), mat.black, 0, 0.3, 0); belt.scale.set(1, 1, 0.9); torso.add(belt);
    const buckle = mesh(new THREE.BoxGeometry(0.22, 0.17, 0.05), mat.gold, 0, 0.3, -0.55); torso.add(buckle);
    const placket = mesh(new THREE.BoxGeometry(0.14, 0.7, 0.05), mat.fur, 0, 0.6, -0.52); torso.add(placket);
    // arms (pivot at shoulder)
    const arms = [];
    for (const s of [-1, 1]) {
      const sh = new THREE.Group(); sh.position.set(s * 0.5, 0.92, 0); torso.add(sh);
      sh.add(mesh(cap(0.14, 0.42), mat.santaRed, 0, -0.28, 0));
      const cuff = mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.1, 14), mat.fur, 0, -0.56, 0); sh.add(cuff);
      const glove = mesh(new THREE.SphereGeometry(0.14, 14, 12), mat.black, 0, -0.68, 0); sh.add(glove);
      sh.rotation.z = s * 0.18;
      arms.push(sh);
    }
    // head
    const head = new THREE.Group(); head.position.set(0, 2.18, 0); body.add(head);
    const face = mesh(new THREE.SphereGeometry(0.28, 20, 16), mat.skin, 0, 0, -0.02); head.add(face);
    const hair = mesh(sphere, mat.fur, 0, -0.03, 0.06); hair.scale.set(0.31, 0.27, 0.27); head.add(hair);
    const beard = mesh(sphere, mat.fur, 0, -0.2, -0.16); beard.scale.set(0.3, 0.34, 0.2); head.add(beard);
    const nose = mesh(new THREE.SphereGeometry(0.06, 10, 8), mat.skin, 0, 0, -0.3); head.add(nose);
    // hat (tip flops backwards so it reads well from behind)
    const hatG = new THREE.Group(); hatG.position.set(0, 0.16, 0.02); hatG.rotation.x = 0.55; head.add(hatG);
    hatG.add(mesh(new THREE.ConeGeometry(0.29, 0.6, 20), mat.santaRed, 0, 0.3, 0));
    const trim = mesh(new THREE.TorusGeometry(0.28, 0.08, 10, 24), mat.fur, 0, 0.02, 0); trim.rotation.x = Math.PI / 2; hatG.add(trim);
    hatG.add(mesh(new THREE.SphereGeometry(0.1, 12, 10), mat.fur, 0, 0.62, 0));

    root.userData = { body, torso, legs, arms, head, hatG };
    root.traverse((o) => { if (o.isMesh) o.castShadow = true; });
    return root;
  };

  // Shield bubble around Santa (fresnel glow)
  md.shieldBubble = function () {
    const m = new THREE.ShaderMaterial({
      uniforms: { time: { value: 0 }, color: { value: new THREE.Color(0xffd65a) }, opacity: { value: 1 } },
      vertexShader: `varying vec3 vN; varying vec3 vV; varying float vY;
        void main(){ vec4 mv = modelViewMatrix * vec4(position,1.0); vN = normalize(normalMatrix*normal); vV = normalize(-mv.xyz); vY = position.y;
        gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `uniform float time; uniform vec3 color; uniform float opacity; varying vec3 vN; varying vec3 vV; varying float vY;
        void main(){ float f = pow(1.0 - abs(dot(vN, vV)), 2.2);
        float band = smoothstep(0.85, 1.0, sin(vY*9.0 - time*5.0));
        gl_FragColor = vec4(color, (f*0.85 + band*0.25 + 0.05) * opacity); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const s = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 24), m);
    s.scale.set(1.25, 1.55, 1.25); s.position.y = 1.3;
    return s;
  };

  // ------------------------------------------------------------ obstacles
  // Jersey barrier with snow on top. len = size across the road.
  G.barrier = (function () {
    const sh = new THREE.Shape();
    sh.moveTo(-0.45, 0); sh.lineTo(0.45, 0); sh.lineTo(0.3, 0.25); sh.lineTo(0.18, 0.95); sh.lineTo(-0.18, 0.95); sh.lineTo(-0.3, 0.25); sh.closePath();
    const g = new THREE.ExtrudeGeometry(sh, { depth: 1, bevelEnabled: false });
    g.translate(0, 0, -0.5); g.rotateY(Math.PI / 2); // length now along X, profile in Z
    // planar UVs so the stripes run along the barrier
    const p = g.attributes.position, uv = g.attributes.uv;
    for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) * 1.0 + p.getZ(i) * 0.3, p.getY(i) * 1.05);
    return g;
  })();
  G.snowCap = new THREE.CapsuleGeometry(0.2, 1, 4, 10).rotateZ(Math.PI / 2);
  md.barrier = function (len) {
    const g = new THREE.Group();
    const b = mesh(G.barrier, mat.stripes); b.scale.set(len, 1, 1); b.receiveShadow = true; g.add(b);
    const s = mesh(G.snowCap, mat.snow, 0, 0.98, 0); s.scale.set((len - 0.3) / 1.4, 1, 1.15); g.add(s);
    for (let i = 0; i < 3; i++) {
      const lump = mesh(G.lump || (G.lump = new THREE.SphereGeometry(1, 10, 8)), mat.snow, U.rand(-len / 2, len / 2), 0.05, U.rand(-0.6, 0.6));
      lump.scale.set(U.rand(0.3, 0.6), U.rand(0.12, 0.22), U.rand(0.25, 0.4)); g.add(lump);
    }
    return g;
  };

  // See-through fence (sawhorse rows of the kind some runner games use): thin posts, one or
  // two rails, crossed legs and snow at the feet; most of it is gaps the road shows through.
  // len = size across the road. Proportions, counts and colours vary from fence to fence.
  md.hollowFence = function (len) {
    const g = new THREE.Group();
    g.userData.fence = true;
    const R = U.rand, segL = R(0.9, 1.7), nSeg = Math.max(1, Math.round(len / segL)), sl = len / nSeg;
    const h = R(0.75, 1.25), th = R(0.05, 0.14);
    const postM = Math.random() < 0.75 ? mat.snow : mat.steel;
    const railM = Math.random() < 0.6 ? mat.darkSteel : Math.random() < 0.5 ? mat.woodDark : mat.snow;
    const twoRails = Math.random() < 0.6, cross = Math.random() < 0.5, spiky = Math.random() < 0.5;
    const box = (m, x, y, z, sx, sy, sz, rz = 0, rx = 0) => {
      const o = mesh(G.box, m, x, y, z); o.scale.set(sx, sy, sz); o.rotation.z = rz; o.rotation.x = rx; g.add(o); return o;
    };
    for (let s = 0; s < nSeg; s++) {
      const x0 = -len / 2 + s * sl, gap = R(0.04, 0.18), a = x0 + gap, b = x0 + sl - gap, w = b - a;
      box(railM, (a + b) / 2, h, 0, w, th * 1.6, th * 1.2);                       // top rail
      if (twoRails) box(railM, (a + b) / 2, h * R(0.45, 0.65), 0, w, th * 1.3, th);
      const nPost = 2 + (w > 1.2 && Math.random() < 0.6 ? 1 : 0);
      for (let k = 0; k < nPost; k++) {
        const x = a + th + (w - 2 * th) * (nPost === 1 ? 0.5 : k / (nPost - 1));
        box(postM, x, h / 2, 0, th, h, th);
        for (const sz of [-1, 1]) box(postM, x, h * 0.45, sz * h * 0.2, th * 0.8, h * 0.95, th * 0.8, 0, sz * 0.45); // splayed legs
        const lump = mesh(G.lump || (G.lump = new THREE.SphereGeometry(1, 10, 8)), mat.snow, x, 0.03, 0);
        lump.scale.set(R(0.12, 0.25), R(0.06, 0.14), R(0.15, 0.35)); g.add(lump);
        if (spiky) for (let j = 0; j < 2; j++) box(postM, x + R(-0.12, 0.12), h + R(0.08, 0.2), 0, th * 0.5, R(0.15, 0.35), th * 0.5, R(-0.8, 0.8));
      }
      if (cross) for (const sg of [-1, 1]) {                                        // an X between the posts
        const ang = Math.atan2(h * 0.8, w) * sg;
        box(railM, (a + b) / 2, h * 0.5, 0, Math.hypot(w, h * 0.8) * 0.95, th * 0.8, th * 0.8, ang);
      }
    }
    return g;
  };

  // Strip of ice spikes from x0 to x1 (local, centered)
  G.spike = new THREE.ConeGeometry(0.17, 0.85, 6);
  G.box = new THREE.BoxGeometry(1, 1, 1);
  md.spikes = function (width) {
    const g = new THREE.Group();
    const base = mesh(G.box, mat.concrete, 0, 0.06, 0); base.scale.set(width, 0.12, 1.3); base.receiveShadow = true; g.add(base);
    const snowB = mesh(G.box, mat.snow, 0, 0.13, 0); snowB.scale.set(width - 0.1, 0.04, 1.2); g.add(snowB);
    const cols = Math.max(2, Math.round(width / 0.4)), rows = 3;
    const inst = new THREE.InstancedMesh(G.spike, mat.ice, cols * rows);
    let k = 0;
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const x = -width / 2 + (c + 0.5) * (width / cols) + (r % 2 ? 0.1 : -0.1);
      const sy = U.rand(0.75, 1.15);
      inst.setMatrixAt(k++, M(x, 0.15 + 0.42 * sy, -0.4 + r * 0.4, U.rand(-0.12, 0.12), 0, U.rand(-0.12, 0.12), 1, sy, 1));
    }
    inst.castShadow = true;
    g.add(inst);
    return g;
  };

  // Saw blade in a groove that runs across the road
  G.saw = (function () {
    const sh = new THREE.Shape(), teeth = 18, R = 0.92, r = 0.78;
    for (let i = 0; i < teeth; i++) {
      const a0 = (i / teeth) * Math.PI * 2, a1 = ((i + 0.6) / teeth) * Math.PI * 2;
      const f = i === 0 ? 'moveTo' : 'lineTo';
      sh[f](Math.cos(a0) * r, Math.sin(a0) * r);
      sh.lineTo(Math.cos(a1) * R, Math.sin(a1) * R);
    }
    sh.closePath();
    const hole = new THREE.Path(); hole.absarc(0, 0, 0.16, 0, Math.PI * 2, true); sh.holes.push(hole);
    const g = new THREE.ExtrudeGeometry(sh, { depth: 0.09, bevelEnabled: true, bevelThickness: 0.02, bevelSize: 0.02, bevelSegments: 1 });
    g.translate(0, 0, -0.045);
    return g;
  })();
  md.saw = function (trackWidth) {
    const g = new THREE.Group();
    const groove = mesh(G.box, mat.groove, 0, 0.01, 0, false); groove.scale.set(trackWidth, 0.03, 0.32); groove.receiveShadow = true; g.add(groove);
    for (const s of [-1, 1]) {
      const rail = mesh(G.box, mat.darkSteel, 0, 0.03, s * 0.2, false); rail.scale.set(trackWidth, 0.05, 0.07); g.add(rail);
    }
    const cart = new THREE.Group(); g.add(cart);
    const blade = mesh(G.saw, mat.steel, 0, 0.55, 0); cart.add(blade);
    const hub = mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.2, 16), mat.darkSteel, 0, 0.55, 0); hub.rotation.x = Math.PI / 2; cart.add(hub);
    const housing = mesh(G.box, mat.darkSteel, 0, 0.05, 0); housing.scale.set(1.0, 0.14, 0.5); cart.add(housing);
    g.userData = { cart, blade };
    return g;
  };

  // a lump of ice on a heap of snow, about `w` across
  // as in the App: one tall cut block of pale ice, its foot in a wide heap of snow (the first version, low
  // and saturated, was taken for a blue pickup by the picture network, which reads the App's own right)
  md.iceRock = function (w) {
    const V = md.ICE || {}, g = new THREE.Group();
    const heap = mesh(G.lump || (G.lump = new THREE.SphereGeometry(1, 10, 8)), mat.snow, 0, 0.02, 0); heap.scale.set(w / 2, V.heap || 0.4, 1.15); g.add(heap);
    const m = md.iceMat || (md.iceMat = new THREE.MeshStandardMaterial({ color: V.c || 0x6fbdf0, roughness: 0.15, metalness: 0.05, emissive: V.e || 0x1f6aa8, emissiveIntensity: V.ei || 0.3, flatShading: true }));
    const e = md.iceEdge || (md.iceEdge = new THREE.MeshStandardMaterial({ color: 0xf2faff, roughness: 0.4, emissive: 0xbfe4fa, emissiveIntensity: 0.35, flatShading: true }));
    const blk = G.iceBlk || (G.iceBlk = (() => { const q = new THREE.CylinderGeometry(0.42, 0.62, 1, 4, 1); q.rotateY(Math.PI / 4); q.translate(0, 0.5, 0); return q; })());
    const one = (x, z, sx, sy, sz, ry) => {
      const q = mesh(blk, m, x, 0.05, z); q.scale.set(sx, sy, sz); q.rotation.y = ry; g.add(q);
      const c = mesh(blk, e, x, 0.05 + sy * 0.98, z); c.scale.set(sx * 0.66, 0.1, sz * 0.66); c.rotation.y = ry; g.add(c);
      for (const [a, b] of [[-1, 1], [1, 1]]) {                       // the pale edges between its faces
        const l = mesh(G.iceBar || (G.iceBar = new THREE.BoxGeometry(0.12, 1, 0.12)), e, 0, sy * 0.5, 0); l.scale.y = sy * 1.02;
        l.position.set(a * 0.37 * sx, sy * 0.5, b * 0.37 * sz); l.rotation.z = a * 0.14 * sx / sy; const h = new THREE.Group(); h.add(l); h.position.set(x, 0.05, z); h.rotation.y = ry; g.add(h);
      }
    };
    const bh = w * (V.h || 0.6) * U.rand(0.9, 1.1);
    one(0, 0, w * 0.68, bh, 1.5, U.rand(-0.35, 0.35));
    one(U.sign() * w * 0.26, 0.6, w * 0.3, bh * 0.5, 0.8, U.rand(-0.4, 0.4));
    return g;
  };
  // Gas canister flamethrower
  md.flamer = function () {
    const g = new THREE.Group();
    const tank = mesh(new THREE.CylinderGeometry(0.34, 0.36, 0.85, 20), mat.canister, 0, 0.43, 0); g.add(tank);
    const dome = mesh(new THREE.SphereGeometry(0.34, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2), mat.canister, 0, 0.85, 0); g.add(dome);
    const band = mesh(new THREE.CylinderGeometry(0.37, 0.37, 0.08, 20), mat.darkSteel, 0, 0.2, 0); g.add(band);
    const neck = mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.25, 10), mat.brass, 0, 1.1, 0); g.add(neck);
    const pipe = mesh(new THREE.CylinderGeometry(0.07, 0.07, 1.1, 12), mat.brass, 0, 1.22, 0); pipe.rotation.z = Math.PI / 2; g.add(pipe);
    for (const s of [-1, 1]) {
      const noz = mesh(new THREE.CylinderGeometry(0.1, 0.07, 0.16, 12), mat.darkSteel, s * 0.6, 1.22, 0); noz.rotation.z = Math.PI / 2; g.add(noz);
    }
    const wheel = mesh(new THREE.TorusGeometry(0.11, 0.025, 6, 16), mat.darkSteel, 0, 1.33, 0); wheel.rotation.x = Math.PI / 2; g.add(wheel);
    const warn = new THREE.Sprite(XR.glowMat(0xff5a1a, 0)); warn.position.set(0, 1.22, 0); warn.scale.set(1.8, 1.8, 1); g.add(warn);
    g.userData = { warn };
    return g;
  };

  // ------------------------------------------------------------ pickups
  G.can = new THREE.CylinderGeometry(0.3, 0.3, 0.72, 22);
  G.ringPlane = new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2);
  function groundRing(color, size) {
    const m = new THREE.Mesh(G.ringPlane, new THREE.MeshBasicMaterial({
      map: tex.ring, color, transparent: true, opacity: 0.8, depthWrite: false, blending: THREE.AdditiveBlending,
    }));
    m.scale.set(size, 1, size); m.position.y = 0.03;
    return m;
  }
  md.can = function () {
    const g = new THREE.Group();
    const spin = new THREE.Group(); spin.position.y = 0.85; g.add(spin);
    const c = new THREE.Mesh(G.can, [mat.canLabel, mat.canTop, mat.canTop]);
    c.rotation.z = 0.35; c.castShadow = true; spin.add(c);
    const glow = new THREE.Sprite(XR.glowMat(0xffd04a, 0.75)); glow.scale.set(1.8, 1.8, 1); glow.position.y = 0.85; g.add(glow);
    g.userData = { spin };
    return g;
  };
  md.skate = function () {
    const g = new THREE.Group();
    const spin = new THREE.Group(); spin.position.y = 0.9; g.add(spin);
    const s = new THREE.Group(); spin.add(s); s.rotation.z = -0.15;
    const ankle = mesh(G.box, mat.skateGlass, 0, 0.18, 0.1); ankle.scale.set(0.34, 0.62, 0.36); s.add(ankle);
    const foot = mesh(G.box, mat.skateGlass, 0, -0.06, -0.12); foot.scale.set(0.34, 0.2, 0.66); s.add(foot);
    const toe = mesh(new THREE.SphereGeometry(0.17, 12, 10), mat.skateGlass, 0, -0.07, -0.42); toe.scale.set(1, 0.6, 1); s.add(toe);
    const blade = mesh(G.box, mat.skateBlade, 0, -0.28, -0.12); blade.scale.set(0.04, 0.05, 0.86); s.add(blade);
    for (const z of [0.12, -0.38]) { const p = mesh(G.box, mat.skateBlade, 0, -0.21, z); p.scale.set(0.04, 0.12, 0.05); s.add(p); }
    g.add(groundRing(0x55d6ff, 1.9));
    const glow = new THREE.Sprite(XR.glowMat(0x6fdcff, 0.6)); glow.scale.set(1.9, 1.9, 1); glow.position.y = 0.9; g.add(glow);
    g.userData = { spin };
    return g;
  };
  md.magnet = function () {
    const g = new THREE.Group();
    const spin = new THREE.Group(); spin.position.y = 1.0; g.add(spin);
    const arc = mesh(new THREE.TorusGeometry(0.32, 0.12, 12, 24, Math.PI), mat.magnetRed, 0, 0.05, 0); spin.add(arc);
    for (const s of [-1, 1]) {
      const leg = mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.3, 14), mat.magnetRed, s * 0.32, -0.1, 0); spin.add(leg);
      const tip = mesh(new THREE.CylinderGeometry(0.125, 0.125, 0.16, 14), mat.magnetTip, s * 0.32, -0.32, 0); spin.add(tip);
    }
    g.add(groundRing(0xff6a7e, 2));
    const glow = new THREE.Sprite(XR.glowMat(0xff7a8a, 0.55)); glow.scale.set(2, 2, 1); glow.position.y = 1.0; g.add(glow);
    g.userData = { spin };
    return g;
  };
  G.shield = (function () {
    const sh = new THREE.Shape();
    sh.moveTo(0, 0.5); sh.quadraticCurveTo(0.22, 0.42, 0.4, 0.44); sh.quadraticCurveTo(0.42, -0.1, 0, -0.5);
    sh.quadraticCurveTo(-0.42, -0.1, -0.4, 0.44); sh.quadraticCurveTo(-0.22, 0.42, 0, 0.5);
    const g = new THREE.ExtrudeGeometry(sh, { depth: 0.1, bevelEnabled: true, bevelThickness: 0.04, bevelSize: 0.04, bevelSegments: 2 });
    g.translate(0, 0, -0.05);
    return g;
  })();
  G.star = (function () {
    const sh = new THREE.Shape();
    for (let i = 0; i < 10; i++) {
      const a = Math.PI / 2 + (i / 10) * Math.PI * 2, r = i % 2 ? 0.08 : 0.2;
      sh[i ? 'lineTo' : 'moveTo'](Math.cos(a) * r, Math.sin(a) * r);
    }
    const g = new THREE.ExtrudeGeometry(sh, { depth: 0.06, bevelEnabled: false });
    return g;
  })();
  md.shield = function () {
    const g = new THREE.Group();
    const spin = new THREE.Group(); spin.position.y = 1.0; g.add(spin);
    spin.add(mesh(G.shield, mat.shieldGold));
    const inner = mesh(G.shield, mat.shieldBlue, 0, 0, 0.03); inner.scale.set(0.72, 0.72, 1); spin.add(inner);
    const st = mesh(G.star, mat.shieldGold, 0, 0.02, 0.1); spin.add(st);
    g.add(groundRing(0xffd24a, 2));
    const glow = new THREE.Sprite(XR.glowMat(0xffd65a, 0.6)); glow.scale.set(2, 2, 1); glow.position.y = 1.0; g.add(glow);
    g.userData = { spin };
    return g;
  };

  // Goal arch with a banner + glowing line on the road
  const BULB_MAT = new THREE.MeshBasicMaterial({ vertexColors: true });
  md.goalArch = function (meters) {
    const g = new THREE.Group();
    const RW = XR.C.RW;
    G.post = G.post || new THREE.CylinderGeometry(0.16, 0.16, 4.6, 12);
    G.postBall = G.postBall || new THREE.SphereGeometry(0.28, 14, 12);
    G.banner = G.banner || new THREE.PlaneGeometry(2 * RW + 0.6, 1.3);
    for (const s of [-1, 1]) {
      g.add(mesh(G.post, mat.cane, s * (RW + 0.6), 2.3, 0));
      g.add(mesh(G.postBall, mat.gold, s * (RW + 0.6), 4.7, 0));
    }
    const banner = new THREE.Mesh(G.banner, new THREE.MeshStandardMaterial({
      map: tex.text([`GOAL  ${U.fmt(meters)} m`], { w: 1024, h: 128, bg: '#c8102e', border: '#ffd23f', size: 84, color: '#fff' }),
      roughness: 0.7, side: THREE.DoubleSide, emissive: 0x330000, emissiveIntensity: 0.3,
    }));
    banner.position.set(0, 3.9, 0); g.add(banner);
    const bulbGeo = G.bulb || (G.bulb = new THREE.SphereGeometry(0.09, 8, 6));
    const colors = [0xff3b3b, 0x3bff6e, 0xffd23f, 0x3bb8ff];
    const sets = [[], [], []];
    for (let i = 0; i <= 22; i++) {
      sets[i % 3].push({ geo: bulbGeo, color: colors[i % 4], m: M(-RW - 0.3 + (i / 22) * (2 * RW + 0.6), 4.62, 0.02) });
    }
    const bulbs = sets.map((s) => { const b = new THREE.Mesh(XR.merge(s), BULB_MAT); b.userData.own = true; g.add(b); return b; });
    const line = new THREE.Mesh(G.ringPlane, new THREE.MeshBasicMaterial({
      map: tex.text([U.fmt(meters)], { w: 1024, h: 128, size: 96, color: '#eafff0', stroke: 'rgba(0,90,40,0.6)' }),
      color: 0x9dffb5, transparent: true, opacity: 0.85, depthWrite: false,
    }));
    line.scale.set(2 * RW, 1, 1.25); line.position.y = 0.04; g.add(line);
    const glowLine = new THREE.Mesh(G.ringPlane, new THREE.MeshBasicMaterial({
      color: 0x3dff7a, transparent: true, opacity: 0.35, depthWrite: false, blending: THREE.AdditiveBlending,
    }));
    glowLine.scale.set(2 * RW, 1, 1.6); glowLine.position.y = 0.035; g.add(glowLine);
    g.userData = { bulbs, banner };
    return g;
  };

  // ------------------------------------------------------------ scenery
  md.treeGeometry = function () {
    const parts = [{ geo: new THREE.CylinderGeometry(0.14, 0.2, 0.9, 7), color: 0x5a3b26, m: M(0, 0.45, 0) }];
    const layers = [[1.25, 1.5, 0.95], [1.0, 1.3, 1.75], [0.72, 1.1, 2.45], [0.42, 0.85, 3.05]];
    for (const [r, h, y] of layers) {
      parts.push({ geo: new THREE.ConeGeometry(r, h, 8), color: 0x2a5a45, m: M(0, y, 0) });
      parts.push({ geo: new THREE.ConeGeometry(r * 0.82, h * 0.55, 8), color: 0xf3f7fc, m: M(0, y + h * 0.26, 0, 0, 0.3) });
    }
    return XR.merge(parts);
  };
  md.bermGeometry = new THREE.SphereGeometry(1, 10, 6, 0, Math.PI * 2, 0, Math.PI / 2);

  md.snowman = function () {
    const g = new THREE.Group();
    const s = new THREE.SphereGeometry(1, 18, 14);
    const a = mesh(s, mat.snow, 0, 0.55, 0); a.scale.setScalar(0.62); g.add(a);
    const b = mesh(s, mat.snow, 0, 1.35, 0); b.scale.setScalar(0.45); g.add(b);
    const c = mesh(s, mat.snow, 0, 1.98, 0); c.scale.setScalar(0.32); g.add(c);
    for (const x of [-0.11, 0.11]) g.add(mesh(new THREE.SphereGeometry(0.04, 8, 6), mat.coal, x, 2.06, 0.29, false));
    const nose = mesh(new THREE.ConeGeometry(0.06, 0.35, 10), mat.carrot, 0, 1.98, 0.42); nose.rotation.x = Math.PI / 2; g.add(nose);
    g.add(mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.04, 16), mat.coal, 0, 2.24, 0));
    g.add(mesh(new THREE.CylinderGeometry(0.2, 0.22, 0.36, 16), mat.coal, 0, 2.42, 0));
    const scarf = mesh(new THREE.TorusGeometry(0.3, 0.08, 8, 18), mat.santaRed, 0, 1.72, 0); scarf.rotation.x = Math.PI / 2; g.add(scarf);
    for (const s2 of [-1, 1]) {
      const arm = mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.9, 6), mat.woodDark, s2 * 0.75, 1.55, 0); arm.rotation.z = s2 * -1.0; g.add(arm);
    }
    for (let i = 0; i < 3; i++) g.add(mesh(new THREE.SphereGeometry(0.045, 8, 6), mat.coal, 0, 1.25 + i * 0.16, 0.44, false));
    return g;
  };

  const giftColors = [0xd7263d, 0x1f9e55, 0x2a64e8, 0xf1b92a, 0x8a3ad8, 0xf3f3f3];
  const giftMats = giftColors.map((c) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.6 }));
  md.gifts = function () {
    const g = new THREE.Group();
    const n = U.randi(2, 4);
    for (let i = 0; i < n; i++) {
      const w = U.rand(0.5, 0.9), h = U.rand(0.4, 0.8), d = U.rand(0.5, 0.9);
      const box = new THREE.Group();
      const ci = U.randi(0, giftMats.length - 1);
      const m = mesh(G.box, giftMats[ci]); m.scale.set(w, h, d); m.position.y = h / 2; box.add(m);
      const rm = giftMats[(ci + 3) % giftMats.length];
      const r1 = mesh(G.box, rm, 0, h / 2, 0); r1.scale.set(w + 0.02, h + 0.02, 0.1); box.add(r1);
      const r2 = mesh(G.box, rm, 0, h / 2, 0); r2.scale.set(0.1, h + 0.02, d + 0.02); box.add(r2);
      const bow = mesh(new THREE.TorusGeometry(0.1, 0.035, 6, 12), rm, 0, h + 0.08, 0); box.add(bow);
      box.position.set(U.rand(-0.7, 0.7), 0, U.rand(-0.7, 0.7)); box.rotation.y = Math.random() * 3;
      g.add(box);
    }
    return g;
  };

  md.lamp = function () {
    const g = new THREE.Group();
    g.add(mesh(new THREE.CylinderGeometry(0.08, 0.12, 3.6, 10), mat.darkSteel, 0, 1.8, 0));
    const arm = mesh(G.box, mat.darkSteel, -0.35, 3.55, 0); arm.scale.set(0.8, 0.07, 0.07); g.add(arm);
    const head = mesh(new THREE.CylinderGeometry(0.12, 0.25, 0.25, 10), mat.darkSteel, -0.7, 3.42, 0); g.add(head);
    const bulb = mesh(new THREE.SphereGeometry(0.14, 12, 10), mat.lampGlow, -0.7, 3.27, 0, false); g.add(bulb);
    const glow = new THREE.Sprite(XR.glowMat(0xffc46a, 0.7)); glow.scale.set(2.6, 2.6, 1); glow.position.set(-0.7, 3.25, 0); g.add(glow);
    const wreath = mesh(new THREE.TorusGeometry(0.28, 0.1, 8, 16), mat.pine, 0, 2.5, 0.12); g.add(wreath);
    const bow = mesh(new THREE.SphereGeometry(0.09, 8, 6), mat.santaRed, 0, 2.25, 0.2); g.add(bow);
    g.userData = { flipX: true };
    return g;
  };

  md.cane = function () {
    const g = new THREE.Group();
    const path = new THREE.CurvePath();
    path.add(new THREE.LineCurve3(new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, 2.1, 0)));
    const arc = new THREE.EllipseCurve(0.35, 2.1, 0.35, 0.35, Math.PI, 0, true);
    const pts = arc.getPoints(12).map((p) => new THREE.Vector3(p.x, p.y, 0));
    path.add(new THREE.CatmullRomCurve3(pts));
    const geo = new THREE.TubeGeometry(path, 40, 0.11, 10, false);
    const m = mesh(geo, mat.cane);
    mat.cane.map.repeat.set(10, 1);
    g.add(m);
    return g;
  };

  md.cabin = function () {
    const g = new THREE.Group();
    const walls = mesh(G.box, mat.wood, 0, 1.25, 0); walls.scale.set(4, 2.5, 3.2); walls.receiveShadow = true; g.add(walls);
    const roofShape = new THREE.Shape(); roofShape.moveTo(-2.4, 0); roofShape.lineTo(0, 1.6); roofShape.lineTo(2.4, 0); roofShape.closePath();
    const roofGeo = new THREE.ExtrudeGeometry(roofShape, { depth: 3.6, bevelEnabled: false }); roofGeo.translate(0, 0, -1.8);
    const roof = mesh(roofGeo, mat.woodDark, 0, 2.5, 0); g.add(roof);
    const snowRoof = mesh(roofGeo, mat.snow, 0, 2.62, 0); snowRoof.scale.set(1.02, 0.9, 1.04); g.add(snowRoof);
    for (const x of [-1.1, 1.1]) {
      const w = mesh(G.box, mat.window, x, 1.35, 1.61, false); w.scale.set(0.7, 0.6, 0.04); g.add(w);
    }
    const door = mesh(G.box, mat.woodDark, 0, 0.75, 1.62, false); door.scale.set(0.8, 1.5, 0.05); g.add(door);
    const chim = mesh(G.box, mat.concrete, 1.2, 3.6, -0.5); chim.scale.set(0.5, 1.2, 0.5); g.add(chim);
    const wreath = mesh(new THREE.TorusGeometry(0.22, 0.07, 8, 14), mat.pine, 0, 1.25, 1.66, false); g.add(wreath);
    return g;
  };

  md.xmasTree = function () {
    const g = new THREE.Group();
    const t = mesh(md.xmasTreeGeo || (md.xmasTreeGeo = md.treeGeometry()), mat.vcol); t.scale.setScalar(1.25); g.add(t);
    const colors = [0xff4040, 0xffd23f, 0x40a8ff, 0xff6ad5, 0x6aff8a];
    const bg = G.bulb || (G.bulb = new THREE.SphereGeometry(0.09, 8, 6));
    const parts = [];
    for (let i = 0; i < 26; i++) {
      const y = U.rand(0.9, 3.6), r = (1 - (y - 0.6) / 3.6) * 1.45 + 0.05, a = Math.random() * Math.PI * 2;
      parts.push({ geo: bg, color: U.pick(colors), m: M(Math.cos(a) * r, y * 1.25, Math.sin(a) * r) });
    }
    g.add(new THREE.Mesh(XR.merge(parts), BULB_MAT));
    const star = mesh(G.star, mat.lampGlow, 0, 4.75, -0.03, false); star.scale.setScalar(1.6); g.add(star);
    const glow = new THREE.Sprite(XR.glowMat(0xffd96a, 0.8)); glow.scale.set(1.6, 1.6, 1); glow.position.set(0, 4.95, 0); g.add(glow);
    return g;
  };

  md.sign = function () {
    const g = new THREE.Group();
    const texts = [['MERRY XMAS'], ['HO HO HO'], ['NORTH POLE', '→ 1,000 km'], ['HAPPY 2027'], ['SANTA LANE']];
    const t = U.pick(texts);
    for (const x of [-0.9, 0.9]) g.add(mesh(new THREE.CylinderGeometry(0.07, 0.07, 2.2, 8), mat.woodDark, x, 1.1, 0));
    const board = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.9, 0.1), [
      mat.woodDark, mat.woodDark, mat.woodDark, mat.woodDark,
      new THREE.MeshStandardMaterial({ map: tex.text(t, { w: 512, h: 192, bg: 'wood', size: 70, color: '#fff6dc', stroke: 'rgba(40,20,0,0.8)' }), roughness: 0.9 }),
      mat.woodDark,
    ]);
    board.position.y = 1.75; board.castShadow = true; g.add(board);
    const sn = mesh(G.box, mat.snow, 0, 2.23, 0); sn.scale.set(2.45, 0.08, 0.16); g.add(sn);
    return g;
  };

  md.fence = function () {
    const g = new THREE.Group();
    for (let i = 0; i < 5; i++) {
      const p = mesh(G.box, mat.woodDark, -2 + i, 0.5, 0); p.scale.set(0.12, 1, 0.12); g.add(p);
      const cap = mesh(G.box, mat.snow, -2 + i, 1.02, 0); cap.scale.set(0.18, 0.06, 0.18); g.add(cap);
    }
    for (const y of [0.35, 0.75]) { const r = mesh(G.box, mat.woodDark, 0, y, 0.02); r.scale.set(4.2, 0.1, 0.05); g.add(r); }
    const s = mesh(G.box, mat.snow, 0, 0.82, 0.02); s.scale.set(4.2, 0.04, 0.09); g.add(s);
    return g;
  };
})(window.XR);
