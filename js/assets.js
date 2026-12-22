'use strict';
// Assets: procedurally drawn canvas textures, shared materials and geometry helpers.
(function (XR) {
  const { U } = XR;
  const T = (XR.tex = {});

  function canvas(w, h) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    return [c, c.getContext('2d')];
  }
  function toTex(c, repeat) {
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; }
    t.anisotropy = 8;
    return t;
  }
  function speckle(g, w, h, n, colors, size = 2) {
    for (let i = 0; i < n; i++) {
      g.fillStyle = U.pick(colors);
      const s = Math.random() * size + 0.5;
      g.fillRect(Math.random() * w, Math.random() * h, s, s);
    }
  }
  function blotch(g, x, y, r, color, h) {
    // draws a soft circle, wrapped vertically so the texture tiles
    for (const oy of [0, -h, h]) {
      const gr = g.createRadialGradient(x, y + oy, 0, x, y + oy, r);
      gr.addColorStop(0, color); gr.addColorStop(1, 'rgba(0,0,0,0)');
      g.fillStyle = gr; g.beginPath(); g.arc(x, y + oy, r, 0, Math.PI * 2); g.fill();
    }
  }

  // Road: 10 m wide x 20 m long per tile, repeats along the road.
  T.road = (function () {
    const W = 512, H = 1024;
    const [c, g] = canvas(W, H);
    g.fillStyle = '#41454d'; g.fillRect(0, 0, W, H);
    for (let i = 0; i < 70; i++) blotch(g, Math.random() * W, Math.random() * H, U.rand(20, 90),
      Math.random() < 0.5 ? 'rgba(255,255,255,0.035)' : 'rgba(0,0,0,0.06)', H);
    speckle(g, W, H, 26000, ['rgba(255,255,255,0.07)', 'rgba(0,0,0,0.18)', 'rgba(180,190,205,0.08)'], 2);
    // tire tracks
    for (const x of [150, 362]) {
      const gr = g.createLinearGradient(x - 40, 0, x + 40, 0);
      gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(0.5, 'rgba(0,0,0,0.13)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
      g.fillStyle = gr; g.fillRect(x - 40, 0, 80, H);
    }
    // cracks
    g.lineCap = 'round';
    for (let i = 0; i < 9; i++) {
      let x = U.rand(60, W - 60), y = U.rand(80, H - 80);
      g.strokeStyle = `rgba(200,210,225,${U.rand(0.12, 0.25)})`; g.lineWidth = U.rand(1, 2.2);
      g.beginPath(); g.moveTo(x, y);
      const ang = Math.random() * Math.PI * 2;
      for (let k = 0; k < 9; k++) { x += Math.cos(ang + U.rand(-0.9, 0.9)) * 14; y += Math.sin(ang + U.rand(-0.9, 0.9)) * 14; g.lineTo(x, y); }
      g.stroke();
    }
    // snowy edges
    for (const side of [0, 1]) {
      const gr = g.createLinearGradient(side ? W : 0, 0, side ? W - 70 : 70, 0);
      gr.addColorStop(0, 'rgba(235,240,248,0.95)'); gr.addColorStop(0.35, 'rgba(225,232,242,0.5)'); gr.addColorStop(1, 'rgba(220,228,240,0)');
      g.fillStyle = gr; g.fillRect(side ? W - 70 : 0, 0, 70, H);
      for (let i = 0; i < 60; i++) {
        const x = side ? W - U.rand(0, 60) : U.rand(0, 60);
        blotch(g, x, Math.random() * H, U.rand(8, 34), 'rgba(240,244,250,0.55)', H);
      }
    }
    // frosty patches on the asphalt
    for (let i = 0; i < 14; i++) blotch(g, U.rand(60, W - 60), Math.random() * H, U.rand(15, 45), 'rgba(220,230,245,0.16)', H);
    // center dashes: 6 m dash, 4 m gap
    for (const y0 of [60, 572]) {
      g.fillStyle = 'rgba(236,238,240,0.92)'; g.fillRect(W / 2 - 7, y0, 14, 307);
      speckle(g, 14, 307, 0, []);
      g.fillStyle = 'rgba(60,64,72,0.35)';
      for (let i = 0; i < 160; i++) g.fillRect(W / 2 - 7 + Math.random() * 14, y0 + Math.random() * 307, 2, 2);
    }
    return toTex(c, true);
  })();

  // Snow ground: 16 m tile
  T.snow = (function () {
    const W = 512, H = 512;
    const [c, g] = canvas(W, H);
    g.fillStyle = '#e4eaf3'; g.fillRect(0, 0, W, H);
    for (let i = 0; i < 90; i++) blotch(g, Math.random() * W, Math.random() * H, U.rand(20, 80),
      Math.random() < 0.5 ? 'rgba(255,255,255,0.35)' : 'rgba(150,170,200,0.10)', H);
    speckle(g, W, H, 9000, ['rgba(255,255,255,0.6)', 'rgba(170,185,210,0.25)'], 2);
    return toTex(c, true);
  })();

  T.stripes = (function () {
    const [c, g] = canvas(256, 128);
    g.fillStyle = '#f3f1ee'; g.fillRect(0, 0, 256, 128);
    g.fillStyle = '#d42a35';
    for (let x = -128; x < 256 + 128; x += 64) {
      g.beginPath(); g.moveTo(x, 128); g.lineTo(x + 32, 128); g.lineTo(x + 32 + 64, 0); g.lineTo(x + 64, 0); g.fill();
    }
    speckle(g, 256, 128, 1500, ['rgba(0,0,0,0.08)', 'rgba(255,255,255,0.25)'], 2);
    const gr = g.createLinearGradient(0, 0, 0, 128);
    gr.addColorStop(0, 'rgba(255,255,255,0.35)'); gr.addColorStop(0.25, 'rgba(255,255,255,0)'); gr.addColorStop(1, 'rgba(60,40,40,0.25)');
    g.fillStyle = gr; g.fillRect(0, 0, 256, 128);
    return toTex(c, true);
  })();

  T.can = (function () {
    const [c, g] = canvas(256, 128);
    const gr = g.createLinearGradient(0, 0, 256, 0);
    gr.addColorStop(0, '#3a6cff'); gr.addColorStop(0.25, '#7fb0ff'); gr.addColorStop(0.5, '#3f7dff');
    gr.addColorStop(0.75, '#7fb0ff'); gr.addColorStop(1, '#3a6cff');
    g.fillStyle = gr; g.fillRect(0, 0, 256, 128);
    g.fillStyle = 'rgba(255,255,255,0.7)'; g.fillRect(0, 0, 256, 12); g.fillRect(0, 116, 256, 12);
    // two bolts so one always faces the camera
    for (const cx of [64, 192]) {
      g.save(); g.translate(cx, 64); g.rotate(0.12);
      g.fillStyle = '#ffd21f'; g.strokeStyle = '#a86b00'; g.lineWidth = 4;
      g.beginPath();
      g.moveTo(6, -46); g.lineTo(-20, 6); g.lineTo(-2, 6); g.lineTo(-10, 46); g.lineTo(22, -10); g.lineTo(4, -10); g.lineTo(14, -46);
      g.closePath(); g.stroke(); g.fill();
      g.restore();
    }
    return toTex(c, false);
  })();

  T.glow = (function () {
    const [c, g] = canvas(128, 128);
    const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.25, 'rgba(255,255,255,0.55)');
    gr.addColorStop(0.6, 'rgba(255,255,255,0.12)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
    const t = new THREE.CanvasTexture(c); return t;
  })();

  T.ring = (function () {
    const [c, g] = canvas(128, 128);
    const gr = g.createRadialGradient(64, 64, 30, 64, 64, 62);
    gr.addColorStop(0, 'rgba(255,255,255,0)'); gr.addColorStop(0.55, 'rgba(255,255,255,0.9)');
    gr.addColorStop(0.7, 'rgba(255,255,255,0.5)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
    return new THREE.CanvasTexture(c);
  })();

  T.cane = (function () {
    const [c, g] = canvas(64, 64);
    g.fillStyle = '#fbfbfb'; g.fillRect(0, 0, 64, 64);
    g.fillStyle = '#d0202f';
    g.beginPath(); g.moveTo(0, 0); g.lineTo(24, 0); g.lineTo(64, 40); g.lineTo(64, 64); g.closePath(); g.fill();
    g.beginPath(); g.moveTo(0, 40); g.lineTo(24, 64); g.lineTo(0, 64); g.closePath(); g.fill();
    return toTex(c, true);
  })();

  T.wood = (function () {
    const [c, g] = canvas(256, 256);
    g.fillStyle = '#7a4a2a'; g.fillRect(0, 0, 256, 256);
    for (let y = 0; y < 256; y += 32) {
      g.fillStyle = `rgba(${U.randi(90, 130)},${U.randi(55, 75)},${U.randi(30, 45)},1)`;
      g.fillRect(0, y + 2, 256, 28);
      for (let i = 0; i < 40; i++) {
        g.strokeStyle = 'rgba(40,20,10,0.25)'; g.lineWidth = 1;
        const yy = y + 4 + Math.random() * 24;
        g.beginPath(); g.moveTo(0, yy); g.bezierCurveTo(80, yy + U.rand(-3, 3), 170, yy + U.rand(-3, 3), 256, yy); g.stroke();
      }
    }
    return toTex(c, true);
  })();

  // Text on a board (signs, goal banner)
  T.text = function (lines, opt = {}) {
    const W = opt.w || 512, H = opt.h || 128;
    const [c, g] = canvas(W, H);
    if (opt.bg) {
      if (opt.bg === 'wood') { g.drawImage(T.wood.image, 0, 0, W, H); }
      else { g.fillStyle = opt.bg; g.fillRect(0, 0, W, H); }
    }
    if (opt.border) { g.strokeStyle = opt.border; g.lineWidth = 10; g.strokeRect(5, 5, W - 10, H - 10); }
    g.textAlign = 'center'; g.textBaseline = 'middle';
    const size = opt.size || 64;
    lines.forEach((ln, i) => {
      g.font = `bold ${i === 0 ? size : size * 0.6}px Fredoka, "Arial Rounded MT Bold", Arial, sans-serif`;
      const y = H / 2 + (i - (lines.length - 1) / 2) * size * 0.95;
      g.lineWidth = size / 7; g.strokeStyle = opt.stroke || 'rgba(0,0,0,0.55)'; g.strokeText(ln, W / 2, y);
      g.fillStyle = opt.color || '#fff'; g.fillText(ln, W / 2, y);
    });
    return toTex(c, false);
  };

  // ------------------------------------------------------------ materials
  const std = (o) => new THREE.MeshStandardMaterial(Object.assign({ roughness: 0.8, metalness: 0 }, o));
  XR.mat = {
    santaRed: std({ color: 0xc8102e, roughness: 0.75 }),
    fur: std({ color: 0xf6f6f2, roughness: 1 }),
    black: std({ color: 0x1b1b1f, roughness: 0.5 }),
    skin: std({ color: 0xf0c3a0, roughness: 0.9 }),
    gold: std({ color: 0xf1b92a, metalness: 0.85, roughness: 0.3 }),
    snow: std({ color: 0xf2f6fb, roughness: 0.95 }),
    stripes: std({ map: T.stripes, roughness: 0.7 }),
    concrete: std({ color: 0xb9c0c9, roughness: 0.95 }),
    ice: std({ color: 0xd8f3ff, roughness: 0.15, metalness: 0.1, emissive: 0x3a7fa8, emissiveIntensity: 0.25 }),
    steel: std({ color: 0xc9d0d8, metalness: 0.9, roughness: 0.28 }),
    darkSteel: std({ color: 0x3a3f47, metalness: 0.7, roughness: 0.45 }),
    canister: std({ color: 0xc92a1c, roughness: 0.45, metalness: 0.3 }),
    brass: std({ color: 0xc8a04a, metalness: 0.9, roughness: 0.35 }),
    groove: std({ color: 0x1b1d22, roughness: 1 }),
    canLabel: std({ map: T.can, metalness: 0.15, roughness: 0.35, emissive: 0xffffff, emissiveMap: T.can, emissiveIntensity: 0.7 }),
    canTop: std({ color: 0xd9dee6, metalness: 0.9, roughness: 0.25 }),
    skateGlass: std({ color: 0x9fe8ff, emissive: 0x2aa9ff, emissiveIntensity: 0.9, roughness: 0.2, transparent: true, opacity: 0.88 }),
    skateBlade: std({ color: 0xffffff, emissive: 0x8fe3ff, emissiveIntensity: 1.2, metalness: 0.6, roughness: 0.2 }),
    magnetRed: std({ color: 0xe0283c, roughness: 0.4, metalness: 0.2, emissive: 0x5a0010, emissiveIntensity: 0.4 }),
    magnetTip: std({ color: 0xe8eef5, metalness: 0.9, roughness: 0.2 }),
    shieldGold: std({ color: 0xffc93a, metalness: 0.75, roughness: 0.28, emissive: 0x6a4500, emissiveIntensity: 0.5 }),
    shieldBlue: std({ color: 0x2b6cff, metalness: 0.4, roughness: 0.35, emissive: 0x0a2a80, emissiveIntensity: 0.5 }),
    wood: std({ map: T.wood, roughness: 0.9 }),
    woodDark: std({ color: 0x5b3a22, roughness: 0.9 }),
    pine: std({ color: 0x24533f, roughness: 0.9, flatShading: true }),
    cane: std({ map: T.cane, roughness: 0.45 }),
    coal: std({ color: 0x15151a, roughness: 0.6 }),
    carrot: std({ color: 0xff7a1a, roughness: 0.6 }),
    lampGlow: std({ color: 0xfff1c4, emissive: 0xffc860, emissiveIntensity: 2.2 }),
    window: std({ color: 0xffd27a, emissive: 0xffa53a, emissiveIntensity: 1.6 }),
    vcol: std({ vertexColors: true, roughness: 0.9, flatShading: true }),
    vcolSmooth: std({ vertexColors: true, roughness: 0.85 }),
  };
  XR.glowMat = (color, opacity = 0.8) => new THREE.SpriteMaterial({
    map: T.glow, color, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending, fog: true,
  });

  // ------------------------------------------------------------ geometry
  const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _e = new THREE.Euler(), _p = new THREE.Vector3(), _s = new THREE.Vector3();
  XR.M = function (x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = sx, sz = sx) {
    return new THREE.Matrix4().compose(_p.set(x, y, z), _q.setFromEuler(_e.set(rx, ry, rz)), _s.set(sx, sy, sz));
  };
  // Merge [{geo, color, m}] into one vertex-colored geometry (one draw call).
  XR.merge = function (parts) {
    let total = 0;
    const items = parts.map((p) => {
      const g = p.geo.index ? p.geo.toNonIndexed() : p.geo.clone();
      if (p.m) g.applyMatrix4(p.m);
      total += g.attributes.position.count;
      return [g, new THREE.Color(p.color)];
    });
    const pos = new Float32Array(total * 3), nor = new Float32Array(total * 3), col = new Float32Array(total * 3);
    let o = 0;
    for (const [g, c] of items) {
      const n = g.attributes.position.count;
      pos.set(g.attributes.position.array, o * 3);
      nor.set(g.attributes.normal.array, o * 3);
      for (let i = 0; i < n; i++) { col[(o + i) * 3] = c.r; col[(o + i) * 3 + 1] = c.g; col[(o + i) * 3 + 2] = c.b; }
      o += n; g.dispose();
    }
    const out = new THREE.BufferGeometry();
    out.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    out.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
    out.setAttribute('color', new THREE.BufferAttribute(col, 3));
    out.computeBoundingSphere();
    return out;
  };
  // Merge every plain-colored mesh inside a group into one vertex-colored mesh
  // (textured, emissive, transparent meshes and sprites stay as they are).
  XR.bake = function (group) {
    group.updateMatrixWorld(true);
    const inv = new THREE.Matrix4().copy(group.matrixWorld).invert();
    const parts = [], drop = [];
    group.traverse((o) => {
      const m = o.material;
      if (!o.isMesh || o.isInstancedMesh || Array.isArray(m) || !m.isMeshStandardMaterial) return;
      if (m.map || m.transparent || m.vertexColors || m.emissive.getHex() !== 0) return;
      parts.push({ geo: o.geometry, color: m.color, m: new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld) });
      drop.push(o);
    });
    if (parts.length < 2) return group;
    for (const o of drop) o.parent.remove(o);
    const merged = new THREE.Mesh(XR.merge(parts), XR.mat.vcolSmooth);
    merged.castShadow = true; merged.receiveShadow = true;
    group.add(merged);
    return group;
  };
  _m.identity();
})(window.XR);
