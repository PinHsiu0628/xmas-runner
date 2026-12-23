'use strict';
// Look-and-rules variants of the game, used only to test whether the AI copes with a runner
// game it was not tuned on, and to make varied training pictures for its vision network.
// Nothing changes unless the URL asks for it:
//   ?skin=desert (or 1)  sand, yellow-black barriers, green Santa, lower and flatter camera, faster
//   ?skin=night  (or 2)  dark blue, glowing obstacles, purple Santa, steep camera, narrow road,
//                        energy bar at the bottom
//   ?skin=neon   (or 3)  the whole picture inverted (bright road, dark snow), yellow Santa
//   ?skin=rand           a new random look, camera, road width and speed on every page load;
//                        &seed=N repeats one
//   ?skin=orig           the game's own look (useful with &xtra=1)
//   &xtra=1              also HUD pieces, pop-up banners, goal lines and roadside signs of the kind
//                        other games of this genre show (see setupExtras)
//   &close=P             with chance P (0..1) a close, steep camera like phone runners: the road
//                        fills the picture's width at Santa's feet, the horizon is above the top
//                        edge, Santa is big; faster runs, stronger skate rushes, denser obstacles
//                        (see closeCam)
(function (XR) {
  const P = new URLSearchParams(location.search);
  const ask = (P.get('skin') || '').toLowerCase();
  if (!ask) return;
  const NAMES = { 1: 'desert', 2: 'night', 3: 'neon' };
  const name = NAMES[ask] || ask;
  const { C, mat, tex: T, models: md } = XR;

  // seeded random numbers (mulberry32)
  const seed0 = (+P.get('seed') || Math.floor(Math.random() * 1e9)) >>> 0;
  let s = seed0;
  const rnd = () => {
    s = (s + 0x6D2B79F5) >>> 0;
    let t = Math.imul(s ^ (s >>> 15), s | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const rr = (a, b) => a + (b - a) * rnd();
  const chance = (p) => rnd() < p;
  const pick = (a) => a[Math.floor(rnd() * a.length)];
  const hsl = (h, sat, l) => new THREE.Color().setHSL(((h % 1) + 1) % 1, sat, l);
  const css = (c) => '#' + c.getHexString();

  const S = (XR.skin = { name, seed: seed0, cam: null, fovMul: 1, filter: '', scene: null, after: [] });

  // ------------------------------------------------------------ helpers
  function refilter(t, f) {                 // redraw a canvas texture through a CSS filter
    if (!f) return;
    const c = t.image, tmp = document.createElement('canvas');
    tmp.width = c.width; tmp.height = c.height;
    tmp.getContext('2d').drawImage(c, 0, 0);
    const g = c.getContext('2d');
    g.save(); g.clearRect(0, 0, c.width, c.height); g.filter = f; g.drawImage(tmp, 0, 0); g.restore();
    t.needsUpdate = true;
  }
  function stripes(a, b) {                  // barrier boards in two colours
    const c = T.stripes.image, g = c.getContext('2d');
    g.fillStyle = a; g.fillRect(0, 0, 256, 128);
    g.fillStyle = b;
    for (let x = -128; x < 256 + 128; x += 64) {
      g.beginPath(); g.moveTo(x, 128); g.lineTo(x + 32, 128); g.lineTo(x + 32 + 64, 0); g.lineTo(x + 64, 0); g.fill();
    }
    const gr = g.createLinearGradient(0, 0, 0, 128);
    gr.addColorStop(0, 'rgba(255,255,255,0.3)'); gr.addColorStop(0.25, 'rgba(255,255,255,0)'); gr.addColorStop(1, 'rgba(0,0,0,0.25)');
    g.fillStyle = gr; g.fillRect(0, 0, 256, 128);
    T.stripes.needsUpdate = true;
  }
  function canLabel(a, b, bolt) {           // the energy can's wrapper
    const c = T.can.image, g = c.getContext('2d');
    const gr = g.createLinearGradient(0, 0, 256, 0);
    gr.addColorStop(0, a); gr.addColorStop(0.25, b); gr.addColorStop(0.5, a); gr.addColorStop(0.75, b); gr.addColorStop(1, a);
    g.fillStyle = gr; g.fillRect(0, 0, 256, 128);
    g.fillStyle = 'rgba(255,255,255,0.7)'; g.fillRect(0, 0, 256, 12); g.fillRect(0, 116, 256, 12);
    for (const cx of [64, 192]) {
      g.save(); g.translate(cx, 64); g.rotate(0.12);
      g.fillStyle = bolt; g.strokeStyle = 'rgba(0,0,0,0.5)'; g.lineWidth = 4;
      g.beginPath();
      g.moveTo(6, -46); g.lineTo(-20, 6); g.lineTo(-2, 6); g.lineTo(-10, 46); g.lineTo(22, -10); g.lineTo(4, -10); g.lineTo(14, -46);
      g.closePath(); g.stroke(); g.fill();
      g.restore();
    }
    T.can.needsUpdate = true;
  }
  const col = (m, c, emis, k) => {
    if (c != null) m.color.set(c);
    if (emis != null) { m.emissive.set(emis); if (k != null) m.emissiveIntensity = k; }
    m.needsUpdate = true;
  };
  function style(text) { const el = document.createElement('style'); el.textContent = text; document.head.appendChild(el); }
  const glowMat0 = XR.glowMat;
  function glowHue(fn) { XR.glowMat = (color, opacity) => glowMat0(fn(new THREE.Color(color)), opacity); }

  // obstacle models: taller or flatter, or swapped for other shapes with the same footprint
  const G = { box: new THREE.BoxGeometry(1, 1, 1), cone: new THREE.ConeGeometry(0.5, 1, 10), cyl: new THREE.CylinderGeometry(0.5, 0.5, 1, 14),
    rock: new THREE.IcosahedronGeometry(0.5, 0), ball: new THREE.SphereGeometry(0.5, 14, 10), oct: new THREE.OctahedronGeometry(0.5, 0),
    tor: new THREE.TorusGeometry(0.32, 0.12, 10, 20), disc: new THREE.CylinderGeometry(0.4, 0.4, 0.1, 20) };
  const randMat = (opt = {}) => new THREE.MeshStandardMaterial(Object.assign({
    color: hsl(rnd(), rr(0, 0.9), rr(0.15, 0.8)), roughness: rr(0.2, 0.95), metalness: chance(0.3) ? rr(0.3, 0.9) : 0 }, opt));
  const part = (geo, m, x, y, z, sx, sy, sz) => {
    const o = new THREE.Mesh(geo, m); o.position.set(x, y, z); o.scale.set(sx, sy, sz); o.castShadow = true; return o;
  };
  function junkRow(width, depth, hmin, hmax) {   // something else that blocks [-width/2, width/2]
    const g = new THREE.Group(), kind = pick(['crates', 'cones', 'log', 'rocks', 'wall', 'balls']);
    const m = randMat(), m2 = chance(0.5) ? randMat() : m;
    const h = rr(hmin, hmax);
    if (kind === 'log') { const o = part(G.cyl, m, 0, h * 0.45, 0, h * 0.9, width, h * 0.9); o.rotation.z = Math.PI / 2; g.add(o); }
    else if (kind === 'wall') g.add(part(G.box, m, 0, h / 2, 0, width, h, depth * rr(0.4, 1)));
    else {
      const n = Math.max(1, Math.round(width / rr(0.55, 1.1)));
      for (let i = 0; i < n; i++) {
        const x = -width / 2 + (i + 0.5) * width / n, w = width / n * rr(0.75, 1.05), hh = h * rr(0.75, 1.15);
        const geo = kind === 'crates' ? G.box : kind === 'cones' ? G.cone : kind === 'rocks' ? G.rock : G.ball;
        g.add(part(geo, i % 2 ? m2 : m, x, hh / 2, rr(-0.1, 0.1), w, hh, Math.min(depth, w * rr(0.8, 1.3))));
      }
    }
    return g;
  }
  function wrapShapes(pSwap, hk) {
    const barrier0 = md.barrier, spikes0 = md.spikes;
    md.barrier = (len) => {
      if (chance(pSwap)) return junkRow(len, 0.9, 0.7, 1.6);
      const g = barrier0(len); g.scale.y = hk(); return g;
    };
    md.spikes = (width) => {
      if (chance(pSwap)) return junkRow(width, 1.2, 0.3, 0.9);
      const g = spikes0(width); g.scale.y = hk(); return g;
    };
  }
  function wrapPickups(pSwap) {             // the pickup itself (the spinning part) swapped for a token
    for (const k of ['can', 'skate', 'magnet', 'shield']) {
      const f0 = md[k];
      if (!f0) continue;
      const look = chance(pSwap) ? { geo: pick([G.tor, G.disc, G.oct, G.ball, G.box, G.rock]), m: randMat({ emissive: hsl(rnd(), 0.9, 0.5), emissiveIntensity: rr(0.2, 0.9) }), sc: rr(0.6, 1.1) } : null;
      md[k] = function () {
        const g = f0.apply(this, arguments);
        if (!look) return g;
        const spin = g.userData.spin;
        if (spin) { spin.clear(); const o = part(look.geo, look.m, 0, 0, 0, look.sc, look.sc, look.sc); if (look.geo === G.disc || look.geo === G.tor) o.rotation.x = Math.PI / 2; spin.add(o); }
        return g;
      };
    }
  }

  // ------------------------------------------------------------ the presets
  const presets = {
    desert() {
      Object.assign(C, { RW: 5.6, PX: 4.9, SPEED: 21 });
      S.cam = { y: 9.5, z: 10, lookZ: -11 }; S.fovMul = 0.92;
      S.scene = { bg: 0xe9c48f, fog: [30, 130], sky: 0xfff0d0, ground: 0x9a7650, hemi: 1.6, sun: 0xffd9a0, sunK: 2.4, exposure: 1.0, snowfall: false,
        road: 'sepia(0.7) saturate(1.5) hue-rotate(-12deg) brightness(0.9)', snow: 'sepia(1) saturate(2.4) hue-rotate(-14deg) brightness(0.9)' };
      col(mat.snow, 0xe2c08a); stripes('#1d1d1d', '#f2c230');
      col(mat.ice, 0x8b6b4f, 0x000000, 0); mat.ice.roughness = 0.9; col(mat.concrete, 0x9c8a70);
      col(mat.steel, 0xd0a060); col(mat.darkSteel, 0x4a3a2a); col(mat.canister, 0x2f7d32);
      col(mat.santaRed, 0x1e7a3c); col(mat.fur, 0xfff3d6);
      canLabel('#ff7a10', '#ffc070', '#ffffff');
      col(mat.skateGlass, 0xffa0e0, 0xff3aa0); col(mat.magnetRed, 0x2a6cff, 0x001a60); col(mat.shieldBlue, 0x22aa55, 0x0a4020);
      mat.vcol.color.set(0xd8b878); mat.vcolSmooth.color.set(0xe0c090);
      glowHue((c) => c.offsetHSL(-0.08, 0, 0));
      style('#energy .bar i{background:linear-gradient(#ffe070,#ffb020 55%,#d08000)}');
    },
    night() {
      Object.assign(C, { RW: 4.6, PX: 3.9, SPEED: 16.5 });
      S.cam = { y: 15, z: 8, lookZ: -5 }; S.fovMul = 1.05;
      S.scene = { bg: 0x141b2e, fog: [22, 105], sky: 0x8090c0, ground: 0x202838, hemi: 0.75, sun: 0xa0b8ff, sunK: 0.9, exposure: 0.9, snowfall: true,
        road: 'brightness(0.5) saturate(0.6)', snow: 'brightness(0.45) sepia(0.4) hue-rotate(180deg) saturate(1.6)' };
      col(mat.snow, 0x5a6a90); stripes('#0d1530', '#19c3ff');
      col(mat.ice, 0x60ff90, 0x20ff60, 0.8); col(mat.concrete, 0x384058);
      col(mat.steel, 0xff5050, 0x801010, 0.6); col(mat.canister, 0xffcc00);
      col(mat.santaRed, 0x8a3cff); col(mat.fur, 0xd0f0ff);
      canLabel('#10a050', '#90ffb0', '#ffffff');
      col(mat.skateGlass, 0xfff070, 0xffc000); col(mat.magnetRed, 0x00e0d0, 0x004040);
      mat.vcol.color.set(0x506080); mat.vcolSmooth.color.set(0x6070a0);
      style('#topbar{top:auto;bottom:24px}#energy .bar i{background:linear-gradient(#a0f8ff,#19c3ff 55%,#0a80c0)}');
    },
    neon() {
      Object.assign(C, { RW: 5.0, PX: 4.3, SPEED: 19.5 });
      S.cam = { y: 11, z: 11, lookZ: -9 }; S.fovMul = 1.0;
      S.filter = 'invert(0.92) hue-rotate(180deg) saturate(1.3)';
      stripes('#ffffff', '#e020c0');
      col(mat.ice, 0xff5050, 0x400000, 0.3);
      col(mat.santaRed, 0xffaa00); col(mat.fur, 0x202020);
      canLabel('#c03030', '#ff9090', '#ffff40');
      style('#topbar{left:24px;transform:none;width:min(360px,50vw)}');
    },
    orig() {},                            // the game's own look (to go with &xtra=1)
    rand() {
      const RW = rr(4.2, 6.0);
      Object.assign(C, { RW, PX: RW - rr(0.6, 0.9), SPEED: rr(15, 23) });
      S.cam = { y: rr(8.5, 16), z: rr(7, 12), lookZ: rr(-12, -4) }; S.fovMul = rr(0.86, 1.12);
      const tex = () => {
        const f = [];
        if (chance(0.5)) f.push(`sepia(${rr(0, 1).toFixed(2)})`);
        if (chance(0.7)) f.push(`hue-rotate(${rr(0, 360).toFixed(0)}deg)`);
        f.push(`saturate(${rr(0.2, 2.2).toFixed(2)})`, `brightness(${rr(0.45, 1.3).toFixed(2)})`);
        if (chance(0.12)) f.push('invert(1)');
        return f.join(' ');
      };
      const bg = hsl(rnd(), rr(0, 0.6), rr(0.12, 0.85));
      S.scene = { bg: bg.getHex(), fog: (() => { const n = rr(18, 50); return [n, n + rr(55, 130)]; })(),
        sky: hsl(rnd(), rr(0, 0.5), rr(0.6, 0.95)).getHex(), ground: hsl(rnd(), rr(0, 0.5), rr(0.2, 0.6)).getHex(), hemi: rr(0.6, 2.0),
        sun: hsl(rnd(), rr(0, 0.5), rr(0.7, 1)).getHex(), sunK: rr(0.5, 2.8), exposure: rr(0.75, 1.25), snowfall: chance(0.45),
        road: tex(), snow: tex(),
        roadTint: chance(0.55) ? hsl(rnd(), rr(0, 0.8), rr(0.35, 1)).getHex() : null,
        groundTint: chance(0.6) ? hsl(rnd(), rr(0, 0.9), rr(0.25, 1)).getHex() : null,
        trees: chance(0.8), decor: chance(0.7), berms: chance(0.75),
        lanes: pick([[], [], [0], [-1 / 3, 1 / 3], [-1 / 3, 1 / 3], [-0.5, 0, 0.5], [-0.25, 0.25]]),
        keepCenter: chance(0.45), solid: chance(0.4), edgeLines: chance(0.35) };
      const rc = (sMin = 0, sMax = 0.95, lMin = 0.12, lMax = 0.85) => hsl(rnd(), rr(sMin, sMax), rr(lMin, lMax));
      for (const k of ['snow', 'concrete', 'steel', 'darkSteel', 'canister', 'brass', 'santaRed', 'fur', 'black', 'skin', 'gold',
        'skateBlade', 'magnetRed', 'magnetTip', 'shieldGold', 'shieldBlue', 'wood', 'woodDark', 'pine', 'coal', 'carrot']) {
        if (mat[k] && chance(0.75)) col(mat[k], rc());
      }
      if (chance(0.8)) { const c = rc(); col(mat.ice, c, chance(0.5) ? c.clone().multiplyScalar(0.5) : 0x000000, rr(0, 0.9)); }
      if (chance(0.8)) { const c = rc(0.3, 1, 0.4, 0.8); col(mat.skateGlass, c, c.clone().multiplyScalar(0.6), rr(0.3, 1)); }
      if (chance(0.8)) stripes(css(rc()), css(rc()));
      if (chance(0.8)) canLabel(css(rc()), css(rc()), css(rc()));
      if (chance(0.7)) { mat.vcol.color.copy(rc(0, 0.6, 0.35, 1)); mat.vcolSmooth.color.copy(rc(0, 0.6, 0.4, 1)); }
      for (const t of [T.wood, T.cane]) if (chance(0.5)) refilter(t, tex());
      if (chance(0.6)) { const dh = rr(-0.5, 0.5); glowHue((c) => c.offsetHSL(dh, 0, 0)); }
      wrapShapes(rr(0, 0.6), () => rr(0.6, 1.7));
      wrapPickups(0.35);
      // the whole picture through a colour filter now and then (another phone, another screen)
      if (chance(0.45)) {
        const f = [`hue-rotate(${rr(0, 360).toFixed(0)}deg)`, `saturate(${rr(0.35, 1.8).toFixed(2)})`,
          `brightness(${rr(0.75, 1.2).toFixed(2)})`, `contrast(${rr(0.75, 1.35).toFixed(2)})`];
        if (chance(0.2)) f.unshift(`invert(${rr(0.85, 1).toFixed(2)})`);
        if (chance(0.12)) f.push('grayscale(1)');
        if (chance(0.15)) f.push(`blur(${rr(0.3, 0.9).toFixed(1)}px)`);
        S.filter = f.join(' ');
      }
      const fill = rc(0.5, 1, 0.4, 0.65), fill2 = fill.clone().offsetHSL(0, 0, -0.15);
      style(`#energy .bar i{background:linear-gradient(${css(fill.clone().offsetHSL(0, 0, 0.15))},${css(fill)} 55%,${css(fill2)})}` +
        (chance(0.35) ? '#topbar{top:auto;bottom:24px}' : '') + (chance(0.3) ? '#topbar{left:24px;transform:none;width:min(360px,50vw)}' : ''));
    },
  };
  (presets[name] || presets.rand)();
  closeCam();
  appCam();
  cfgOverride();

  // &app=1: the camera and pacing measured from the phone App this AI is meant for (only where
  // things land in the picture and how fast they come; the look stays the skin's own):
  // feet at 0.70 of the height, the road ~0.94 of the width there, the horizon above the top,
  // obstacles narrower than the road and close together, and the same hard mix all game long
  // (no easy start).
  // &fit=feet,vp,road,fovMul overrides the camera part
  function appCam() {
    if (P.get('app') !== '1' && !P.get('fit')) return;
    // measured on the phone recording (bot/imitate/measure.py): an obstacle takes ~2.2 s from a
    // quarter of the way down to the feet, ~0.9 s from half way and ~0.3 s from three quarters;
    // there Santa can run on all of the asphalt (the human's Santa went from 0.06 to 0.96 of the width)
    const f = (P.get('fit') || '0.70,-0.10,0.94,0.80').split(',').map(Number);
    S.camFit = { feet: f[0], vp: f[1], road: f[2] };
    S.fovMul = f[3] || 0.8;
    S.close = true;
    if (P.get('app') === '1') {
      Object.assign(C, { RW: 7, PX: 6.2, ROAD_PAD: 1.16, SPEED: 26, GAP_MUL: 0.25, LEAD: 8, SP_MUL: 0.65, D_OFF: 3000 });
    }
  }
  // &cfg=SPEED:24,GAP_MUL:0.7 sets any game number (core.js XR.C) by name
  function cfgOverride() {
    for (const kv of (P.get('cfg') || '').split(',')) {
      const [k, v] = kv.split(':');
      if (k && v !== undefined && isFinite(+v)) C[k] = +v;
    }
  }
  if (S.filter) style(`#stage,#fx{filter:${S.filter}}`);

  // &close=P: with chance P per page load, a close, steep camera of the kind phone runners use:
  // the road as wide as the picture (or wider) at Santa's feet, the horizon above the top edge,
  // a big Santa, a faster run and harder skate rushes. It is set as where things land in the
  // picture, so it fits any window shape (game.js works the camera out from it). Its numbers
  // come from their own random sequence: the rest of the look stays what the seed gives.
  function closeCam() {
    const p = +(P.get('close') || 0);
    if (!(p > 0)) return;
    let s2 = (seed0 ^ 0x5bd1e995) >>> 0;
    const r2 = () => {
      s2 = (s2 + 0x6D2B79F5) >>> 0;
      let t = Math.imul(s2 ^ (s2 >>> 15), s2 | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    const q = (a, b) => a + (b - a) * r2();
    if (r2() >= p) return;
    const RW = q(4.2, 7), road = q(0.85, 1.3);
    // Santa's middle stays inside the picture (x within 0.11..0.89 of its width); obstacles
    // closer together and harder from the start
    Object.assign(C, { RW, PX: Math.min(RW - q(0.6, 0.9), (RW * 0.78) / road), SPEED: q(15, 27),
      RUSH_MUL: q(1.25, 1.7), SKATE_NEED: [1, 2, 3, 6][Math.floor(r2() * 4)], GAP_MUL: q(0.55, 1), D_OFF: q(0, 3000) });
    // from a narrow lens far back (Santa seen from behind, as in the App this was made for)
    // to a wide one close above him (seen from the top)
    S.camFit = { feet: q(0.6, 0.78), vp: q(-0.32, 0.06), road };
    S.fovMul = q(0.45, 1.05);
    S.close = true;
  }
  // &fence=P: each barrier is, with chance P, a see-through fence (md.hollowFence) instead of a solid
  // block. Same place and same collision box: only the look changes.
  {
    const pf = +(P.get('fence') || 0);
    if (pf > 0) {
      const b0 = md.barrier;
      md.barrier = (len) => {
        if (!chance(pf)) return b0(len);
        const g = md.hollowFence(len); g.scale.y = rr(0.8, 1.35); return g;
      };
    }
  }
  if (P.get('xtra') === '1') setupExtras();

  // ------------------------------------------------------------ extras seen in other games of this kind
  // (&xtra=1) HUD pieces with pictures of pickups, pop-up banners with an animal and a slogan,
  // glowing goal lines across the road, snow on the barriers, signs at the roadside, glows at
  // Santa's feet. None of it is an obstacle or a pickup: the vision network has to learn to look
  // past it. The 2-D parts go on their own canvas (#xtra), which the test harness paints into
  // its pictures and marks as background in the answers.
  function setupExtras() {
    const X = (S.xtra = { canvas: null, t: 0 });
    const cv = document.createElement('canvas');
    cv.id = 'xtra';
    cv.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;pointer-events:none';
    const fxEl = document.getElementById('fx');      // above the 3-D view, below the HUD and menus
    if (fxEl) fxEl.after(cv); else document.body.appendChild(cv);
    X.canvas = cv;
    const g = cv.getContext('2d');
    const shade = (c, dl) => css(new THREE.Color(c).offsetHSL(0, 0, dl));
    const FONTS = ['system-ui', '"Arial Black"', 'Impact', '"Avenir Next"', '"Trebuchet MS"', 'Verdana', 'Futura', '"Helvetica Neue"', '"Arial Rounded MT Bold"'];
    const font = pick(FONTS), weight = pick([700, 800, 900]);
    const textCol = chance(0.8) ? '#ffffff' : css(hsl(rnd(), 0.8, 0.75));
    const outline = chance(0.75) ? rr(0.08, 0.16) : 0;
    function text(str, x, y, size, align = 'center', col = textCol, italic = false) {
      g.font = `${italic ? 'italic ' : ''}${weight} ${Math.round(size)}px ${font}`;
      g.textAlign = align; g.textBaseline = 'middle';
      if (outline) { g.lineJoin = 'round'; g.lineWidth = size * outline; g.strokeStyle = 'rgba(0,0,0,0.85)'; g.strokeText(str, x, y); }
      g.fillStyle = col; g.fillText(str, x, y);
    }
    const dot = (x, y, r) => { g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); };
    const ball = (x, y, r, base, dl = 0.18) => {      // a shaded round shape
      const gr = g.createRadialGradient(x - r * 0.35, y - r * 0.4, r * 0.1, x, y, r);
      gr.addColorStop(0, shade(base, dl)); gr.addColorStop(1, shade(base, -dl));
      g.fillStyle = gr; dot(x, y, r);
    };

    // ---- small pictures of pickups and such, drawn flat (centred on 0,0, about s tall)
    const ICON = {
      can(s, a, b, bolt) {
        const w = s * 0.6;
        const gr = g.createLinearGradient(-w / 2, 0, w / 2, 0);
        gr.addColorStop(0, shade(a, -0.2)); gr.addColorStop(0.35, b); gr.addColorStop(0.6, a); gr.addColorStop(1, shade(a, -0.3));
        g.fillStyle = gr; g.beginPath(); g.roundRect(-w / 2, -s / 2, w, s, w * 0.2); g.fill();
        g.fillStyle = '#dfe4ea'; g.beginPath(); g.roundRect(-w * 0.45, -s * 0.54, w * 0.9, s * 0.1, s * 0.05); g.fill();
        const k = s / 100;
        g.fillStyle = bolt; g.beginPath();
        g.moveTo(4 * k, -34 * k); g.lineTo(-14 * k, 4 * k); g.lineTo(-1 * k, 4 * k); g.lineTo(-7 * k, 34 * k);
        g.lineTo(16 * k, -8 * k); g.lineTo(3 * k, -8 * k); g.lineTo(10 * k, -34 * k); g.closePath(); g.fill();
      },
      gift(s, a, b) {
        const w = s * 0.84;
        g.fillStyle = a; g.beginPath(); g.roundRect(-w / 2, -s * 0.18, w, s * 0.62, s * 0.06); g.fill();
        g.fillStyle = shade(a, 0.12); g.beginPath(); g.roundRect(-w / 2 - s * 0.05, -s * 0.34, w + s * 0.1, s * 0.2, s * 0.05); g.fill();
        g.fillStyle = b; g.fillRect(-s * 0.08, -s * 0.34, s * 0.16, s * 0.78);
        g.beginPath(); g.ellipse(-s * 0.15, -s * 0.42, s * 0.15, s * 0.08, -0.5, 0, 7); g.fill();
        g.beginPath(); g.ellipse(s * 0.15, -s * 0.42, s * 0.15, s * 0.08, 0.5, 0, 7); g.fill();
      },
      skate(s, a, b) {
        g.fillStyle = a; g.beginPath();
        g.moveTo(-s * 0.3, -s * 0.45); g.lineTo(s * 0.05, -s * 0.45); g.lineTo(s * 0.08, -s * 0.05); g.lineTo(s * 0.42, s * 0.08);
        g.quadraticCurveTo(s * 0.48, s * 0.25, s * 0.3, s * 0.25); g.lineTo(-s * 0.32, s * 0.25); g.closePath(); g.fill();
        g.strokeStyle = b; g.lineWidth = s * 0.07; g.lineCap = 'round';
        g.beginPath(); g.moveTo(-s * 0.4, s * 0.4); g.lineTo(s * 0.42, s * 0.4); g.quadraticCurveTo(s * 0.52, s * 0.38, s * 0.5, s * 0.3); g.stroke();
        g.beginPath(); g.moveTo(-s * 0.2, s * 0.25); g.lineTo(-s * 0.2, s * 0.4); g.moveTo(s * 0.2, s * 0.25); g.lineTo(s * 0.2, s * 0.4); g.stroke();
      },
      magnet(s, a, b) {
        const r = s * 0.27;
        g.lineCap = 'butt'; g.lineWidth = s * 0.2; g.strokeStyle = a;
        g.beginPath(); g.moveTo(-r, -s * 0.22); g.lineTo(-r, s * 0.04); g.arc(0, s * 0.04, r, Math.PI, 0, true); g.lineTo(r, -s * 0.22); g.stroke();
        g.strokeStyle = b; g.beginPath(); g.moveTo(-r, -s * 0.22); g.lineTo(-r, -s * 0.42); g.moveTo(r, -s * 0.22); g.lineTo(r, -s * 0.42); g.stroke();
      },
      shield(s, a, b) {
        g.fillStyle = a; g.beginPath();
        g.moveTo(0, -s * 0.45); g.lineTo(s * 0.38, -s * 0.32); g.quadraticCurveTo(s * 0.38, s * 0.22, 0, s * 0.46);
        g.quadraticCurveTo(-s * 0.38, s * 0.22, -s * 0.38, -s * 0.32); g.closePath(); g.fill();
        g.strokeStyle = b; g.lineWidth = s * 0.08; g.lineJoin = 'round'; g.lineCap = 'round';
        g.beginPath(); g.moveTo(-s * 0.13, -s * 0.15); g.lineTo(s * 0.13, -s * 0.15); g.lineTo(-s * 0.13, s * 0.17); g.lineTo(s * 0.13, s * 0.17); g.stroke();
      },
      star(s, a) {
        g.fillStyle = a; g.beginPath();
        for (let i = 0; i < 10; i++) { const r = i % 2 ? s * 0.22 : s * 0.5, an = -Math.PI / 2 + i * Math.PI / 5; g.lineTo(r * Math.cos(an), r * Math.sin(an)); }
        g.closePath(); g.fill();
      },
      coin(s, a, b) { ball(0, 0, s * 0.45, a, 0.2); g.strokeStyle = b; g.lineWidth = s * 0.06; g.beginPath(); g.arc(0, 0, s * 0.3, 0, 7); g.stroke(); },
    };
    const iconCols = {
      can: [css(hsl(chance(0.6) ? 0.6 : rnd(), 0.8, 0.5)), css(hsl(rnd(), 0.5, 0.8)), chance(0.7) ? '#ffd21a' : '#ffffff'],
      gift: [chance(0.6) ? '#d32f2f' : css(hsl(rnd(), 0.75, 0.5)), chance(0.6) ? '#ffd54a' : css(hsl(rnd(), 0.8, 0.7))],
      skate: [css(hsl(chance(0.6) ? 0.53 : rnd(), 0.9, 0.65)), '#e8f4ff'],
      magnet: [chance(0.7) ? '#e53935' : css(hsl(rnd(), 0.8, 0.5)), '#cfd8dc'],
      shield: [chance(0.6) ? '#f2b630' : css(hsl(rnd(), 0.8, 0.55)), chance(0.5) ? '#8a5a00' : '#ffffff'],
      star: ['#ffd54a'], coin: ['#f6c343', '#b8860b'],
    };
    const glowy = chance(0.5);
    let thumbs = {};                       // pictures of the game's own pickup models (made in init)
    const useThumbs = chance(0.5);
    function icon(k, x, y, s, glowCol) {
      g.save(); g.translate(x, y);
      if (glowy && glowCol) { g.shadowColor = glowCol; g.shadowBlur = s * 0.35; }
      if (useThumbs && thumbs[k]) g.drawImage(thumbs[k], -s * 0.65, -s * 0.65, s * 1.3, s * 1.3);
      else if (ICON[k]) ICON[k](s, ...(iconCols[k] || ['#fff', '#888', '#ff0']));
      g.restore();
    }

    // ---- pieces of a HUD, each one there or not, here or there
    const parts = [];
    const panel = `rgba(${Math.round(rr(0, 40))},${Math.round(rr(0, 40))},${Math.round(rr(10, 60))},${rr(0.35, 0.8).toFixed(2)})`;
    const edge = chance(0.6) ? `rgba(255,255,255,${rr(0.15, 0.7).toFixed(2)})` : null;
    const box = (x, y, w, h, r) => {
      g.fillStyle = panel; g.beginPath(); g.roundRect(x, y, w, h, r); g.fill();
      if (edge) { g.strokeStyle = edge; g.lineWidth = Math.max(1, h * 0.06); g.stroke(); }
    };
    const glossy = (x, y, w, h, base) => {
      const gr = g.createLinearGradient(0, y, 0, y + h);
      gr.addColorStop(0, shade(base, 0.2)); gr.addColorStop(0.5, base); gr.addColorStop(1, shade(base, -0.15));
      g.fillStyle = gr; g.beginPath(); g.roundRect(x, y, w, h, h / 2); g.fill();
    };
    const right = chance(0.75);            // the side the gauge and the power-up boxes go on
    if (chance(0.75)) {                    // energy bar with a can and "33/50"
      const top = chance(0.8), y0 = top ? rr(0.025, 0.13) : rr(0.86, 0.95), wf = rr(0.45, 0.8), hf = rr(0.022, 0.04);
      const fill = chance(0.6) ? '#3fd04a' : css(hsl(rnd(), 0.8, 0.5)), max = chance(0.7) ? 50 : pick([100, 30, 20]);
      const cx = chance(0.7) ? 0.5 : rr(0.3, 0.6), shown = chance(0.85);
      parts.push((w, h, G, U) => {
        const bw = wf * w, bh = Math.max(10, Math.min(36, hf * h)), x = cx * w - bw / 2, y = y0 * h;
        box(x, y, bw, bh, bh / 2);
        const e = G ? Math.max(0, Math.min(1, G.energy / 50)) : 0.6;
        glossy(x + 2, y + 2, Math.max(bh - 4, (bw - 4) * e), bh - 4, fill);
        if (shown) text(`${Math.round(e * max)}/${max}`, x + bw / 2, y + bh / 2 + 1, bh * 0.85);
        icon('can', x, y + bh / 2, bh * 2.0, 'rgba(255,170,40,0.9)');
      });
      if (chance(0.8)) {                   // distance under it
        const word = pick(['Meters', 'METERS', 'Distance', 'Score', 'SCORE', '公尺', '距離', 'm', 'Run']);
        const dy = rr(1.6, 2.6), big = rr(1.1, 1.8);
        parts.push((w, h, G) => {
          const bh = Math.max(10, Math.min(36, hf * h)), y = y0 * h + (top ? bh * dy : -bh * dy * 1.6);
          text(word, cx * w, y, bh * 0.85);
          text(String(Math.floor(G ? G.dist : 0)), cx * w, y + bh * big, bh * big);
        });
      }
    }
    if (chance(0.6)) {                     // the goal: a gift and how far
      const left = chance(0.25), y0 = rr(0.03, 0.09), sz = rr(0.09, 0.15), lab = pick(['Goal', 'GOAL', 'Next', '目標', 'Gift']);
      parts.push((w, h, G, U) => {
        const s = sz * U, x = left ? s * 0.8 : w - s * 0.8, y = y0 * h + s * 0.5;
        icon('gift', x, y, s, 'rgba(255,220,120,0.8)');
        text(lab, x, y + s * 0.75, s * 0.28);
        text(`${Math.ceil(((G ? G.dist : 0) + 1) / 500) * 500}m`, x, y + s * 1.05, s * 0.26);
      });
    }
    if (chance(0.6)) {                     // a tall gauge with a skate under it
      const xf = rr(0.88, 0.95), y0 = rr(0.4, 0.55), y1 = rr(0.76, 0.86), wf = rr(0.028, 0.05), fill = css(hsl(chance(0.6) ? 0.52 : rnd(), 0.9, 0.6));
      const ph = rr(0, 6);
      parts.push((w, h, G, U) => {
        const bw = Math.max(8, wf * U * 1.4), x = (right ? xf : 1 - xf) * w - bw / 2, ya = y0 * h, yb = y1 * h;
        box(x, ya, bw, yb - ya, bw / 2);
        const f = 0.15 + 0.85 * (0.5 + 0.5 * Math.sin(X.t * 0.35 + ph));
        g.save(); g.shadowColor = fill; g.shadowBlur = bw * 0.8;
        glossy(x + 2, yb - 2 - (yb - ya - 4) * f, bw - 4, (yb - ya - 4) * f, fill);
        g.restore();
        icon('skate', x + bw / 2, yb + bw * 1.1, bw * 1.8, fill);
      });
    }
    if (chance(0.6)) {                     // boxes with the power-ups that are on, and seconds left
      const n = 1 + Math.floor(rnd() * 3), xf = rr(0.86, 0.95), y0 = rr(0.2, 0.36), sz = rr(0.07, 0.11);
      const kinds = [pick(['skate', 'magnet', 'shield']), pick(['magnet', 'shield', 'skate']), pick(['shield', 'skate', 'magnet'])];
      const ph = rr(0, 10);
      parts.push((w, h, G, U) => {
        const s = sz * U;
        for (let i = 0; i < n; i++) {
          const x = (right ? xf : 1 - xf) * w - s / 2, y = y0 * h + i * s * 1.35;
          box(x, y, s, s, s * 0.2);
          icon(kinds[i], x + s / 2, y + s * 0.42, s * 0.62, null);
          text(`${Math.max(0, Math.floor(9 - ((X.t + ph + i * 3) % 9)))}s`, x + s * 0.72, y + s * 0.82, s * 0.3);
        }
      });
    }
    if (chance(0.6)) {                     // a round button in a corner
      const top = chance(0.3), left = chance(0.75), sz = rr(0.035, 0.055), sym = pick(['←', '‹', '❚❚', '✕', '⚙']);
      parts.push((w, h, G, U) => {
        const r = sz * U, x = left ? r * 1.6 : w - r * 1.6, y = top ? r * 1.6 : h - r * 1.6;
        g.fillStyle = panel; dot(x, y, r);
        if (edge) { g.strokeStyle = edge; g.lineWidth = r * 0.12; g.beginPath(); g.arc(x, y, r, 0, 7); g.stroke(); }
        text(sym, x, y, r * 1.1);
      });
    }
    if (chance(0.3)) {                     // a counter of something with its picture
      const k = pick(['coin', 'star', 'gift', 'can']), xf = rr(0.04, 0.3), y0 = rr(0.03, 0.12), sz = rr(0.05, 0.08), n0 = Math.floor(rr(0, 900));
      parts.push((w, h, G, U) => {
        const s = sz * U, x = xf * w, y = y0 * h;
        box(x - s * 0.2, y - s * 0.6, s * 3.2, s * 1.2, s * 0.6);
        icon(k, x + s * 0.4, y, s, null);
        text(String(n0 + Math.floor((G ? G.dist : 0) / 37)), x + s * 1.7, y, s * 0.7);
      });
    }
    const hideHud = chance(0.5);
    if (hideHud) style('#hud{display:none}');           // the game's own HUD away: only these

    // ---- pop-up banners: an animal and a slogan that slide in over the road
    const POP = [];
    const nextPop = () => X.t + rr(popGap[0], popGap[1]) * (0.5 + Math.random());
    const popGap = chance(0.5) ? [2.5, 6] : [5, 14];
    let popAt = 0;
    const SLOGANS = ['Shields Up!', 'Magnet!', 'Skates On!', 'Great!', 'Bonus x2', 'Goal!', 'Speed Up!', 'Perfect!', 'Combo x3',
      'Watch out!', 'Nice Dodge!', 'Power Up!', '護盾啟動！', '加速！', '好厲害！', 'ゴール！', 'Level Up', 'Frenzy!'];
    const CHAR = {
      bear(s) {
        const base = '#e9e4d8';
        ball(0, s * 0.3, s * 0.45, base, 0.12);
        ball(-s * 0.22, -s * 0.33, s * 0.09, base); ball(s * 0.22, -s * 0.33, s * 0.09, base);
        ball(0, -s * 0.1, s * 0.28, base, 0.12);
        ball(0, s * 0.03, s * 0.13, '#f4f0e6', 0.08);
        g.fillStyle = '#111'; dot(-s * 0.1, -s * 0.15, s * 0.026); dot(s * 0.1, -s * 0.15, s * 0.026);
        g.beginPath(); g.ellipse(0, -s * 0.02, s * 0.05, s * 0.034, 0, 0, 7); g.fill();
        for (let i = 0; i < 40; i++) {     // fur
          g.strokeStyle = `rgba(${Math.random() < 0.5 ? '255,255,255' : '150,140,120'},0.25)`; g.lineWidth = 1;
          const a = Math.random() * 7, r = s * (0.2 + Math.random() * 0.25), x = Math.cos(a) * r, y = s * 0.1 + Math.sin(a) * r;
          g.beginPath(); g.moveTo(x, y); g.lineTo(x + s * 0.03 * Math.cos(a), y + s * 0.03 * Math.sin(a)); g.stroke();
        }
      },
      penguin(s) {
        ball(0, s * 0.1, s * 0.42, '#20242c', 0.1);
        ball(0, s * 0.2, s * 0.3, '#f2f2f2', 0.08);
        ball(0, -s * 0.24, s * 0.22, '#20242c', 0.1);
        g.fillStyle = '#fff'; dot(-s * 0.08, -s * 0.27, s * 0.05); dot(s * 0.08, -s * 0.27, s * 0.05);
        g.fillStyle = '#111'; dot(-s * 0.08, -s * 0.27, s * 0.022); dot(s * 0.08, -s * 0.27, s * 0.022);
        g.fillStyle = '#ff9800'; g.beginPath(); g.moveTo(-s * 0.06, -s * 0.18); g.lineTo(s * 0.06, -s * 0.18); g.lineTo(0, -s * 0.1); g.fill();
      },
      deer(s) {
        g.strokeStyle = '#6d4c2f'; g.lineWidth = s * 0.05; g.lineCap = 'round';
        for (const sg of [-1, 1]) { g.beginPath(); g.moveTo(sg * s * 0.12, -s * 0.3); g.lineTo(sg * s * 0.3, -s * 0.55); g.moveTo(sg * s * 0.22, -s * 0.42); g.lineTo(sg * s * 0.38, -s * 0.4); g.stroke(); }
        ball(0, s * 0.32, s * 0.4, '#8d6040', 0.12);
        ball(0, -s * 0.1, s * 0.25, '#9b6b47', 0.12);
        ball(0, s * 0.06, s * 0.13, '#b88760', 0.1);
        g.fillStyle = '#111'; dot(-s * 0.1, -s * 0.15, s * 0.028); dot(s * 0.1, -s * 0.15, s * 0.028);
        ball(0, s * 0.06, s * 0.055, '#e53935', 0.2);
      },
      snowman(s) {
        ball(0, s * 0.3, s * 0.36, '#f4f7fb', 0.1); ball(0, -s * 0.14, s * 0.24, '#f4f7fb', 0.1);
        g.fillStyle = '#1b1b1b'; g.fillRect(-s * 0.2, -s * 0.42, s * 0.4, s * 0.06); g.fillRect(-s * 0.13, -s * 0.62, s * 0.26, s * 0.22);
        dot(-s * 0.08, -s * 0.18, s * 0.025); dot(s * 0.08, -s * 0.18, s * 0.025);
        g.fillStyle = '#ff7a1a'; g.beginPath(); g.moveTo(0, -s * 0.12); g.lineTo(s * 0.18, -s * 0.09); g.lineTo(0, -s * 0.07); g.fill();
      },
      blob(s, p) {
        ball(0, s * 0.05, s * 0.42, p.col, 0.15);
        g.fillStyle = '#fff'; dot(-s * 0.13, -s * 0.08, s * 0.08); dot(s * 0.13, -s * 0.08, s * 0.08);
        g.fillStyle = '#111'; dot(-s * 0.12, -s * 0.07, s * 0.035); dot(s * 0.14, -s * 0.07, s * 0.035);
      },
    };
    const charKinds = Object.keys(CHAR);
    const ribbonCol = chance(0.5) ? '#ff6a10' : css(hsl(rnd(), 0.8, 0.5)), striped = chance(0.6);
    const popOn = chance(0.8);
    function drawPop(p, w, h, U) {
      const life = X.t - p.t0, k = Math.min(1, life / 0.25, (p.dur - life) / 0.25);
      if (k <= 0) return;
      const s = p.size * U, y = p.y * h, rw = Math.min(w * 0.75, s * 2.4), rh = s * 0.32;
      const xIn = p.left ? p.x * w : w - p.x * w, xOff = p.left ? -rw - s : w + rw + s;
      const x = xOff + (xIn - xOff) * (1 - Math.pow(1 - Math.max(0, k), 3));
      const dir = p.left ? 1 : -1;
      g.save(); g.translate(x, y);
      // the ribbon
      g.save(); g.transform(1, -0.12 * dir, 0, 1, 0, 0);
      const rx = dir > 0 ? s * 0.2 : -s * 0.2 - rw;
      const gr = g.createLinearGradient(0, -rh / 2, 0, rh / 2);
      gr.addColorStop(0, shade(ribbonCol, 0.12)); gr.addColorStop(1, shade(ribbonCol, -0.15));
      g.fillStyle = gr; g.fillRect(rx, -rh / 2, rw, rh);
      if (striped) {
        g.fillStyle = 'rgba(0,0,0,0.13)';
        for (let i = 0; i < rw; i += rh * 0.7) { g.beginPath(); g.moveTo(rx + i, rh / 2); g.lineTo(rx + i + rh * 0.3, rh / 2); g.lineTo(rx + i + rh * 0.6, -rh / 2); g.lineTo(rx + i + rh * 0.3, -rh / 2); g.fill(); }
      }
      text(p.text, rx + rw * 0.55, 0, rh * 0.5, 'center', '#ffffff', true);
      g.restore();
      // the animal
      g.translate(0, -s * 0.05);
      CHAR[p.kind](s, p);
      g.restore();
    }

    // ---- glows at Santa's feet (skating jets, a ring)
    const feet = chance(0.35) ? { col: css(hsl(chance(0.5) ? 0.07 : rnd(), 1, 0.6)), ring: chance(0.4), jets: chance(0.7) } : null;
    const _v = new THREE.Vector3();
    let W = null;
    function scr(x, y, z, w, h) { _v.set(x, y, z).project(W.camera); return [(_v.x + 1) / 2 * w, (1 - _v.y) / 2 * h]; }
    function drawFeet(G, w, h) {
      if (!feet || !G || G.state !== 'playing') return;
      const [x, y] = scr(G.px, 0.15, 0, w, h), [x1] = scr(G.px + 0.6, 0.15, 0, w, h), r = Math.abs(x1 - x);
      g.save(); g.globalCompositeOperation = 'lighter';
      if (feet.ring) {
        const gr = g.createRadialGradient(x, y, r * 0.5, x, y, r * 1.4);
        gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(0.6, feet.col); gr.addColorStop(1, 'rgba(0,0,0,0)');
        g.fillStyle = gr; g.beginPath(); g.ellipse(x, y, r * 1.4, r * 0.55, 0, 0, 7); g.fill();
      }
      if (feet.jets) for (const sg of [-1, 1]) {
        const fx = x + sg * r * 0.9, L = r * (1.1 + 0.4 * Math.sin(X.t * 37 + sg));
        const gr = g.createRadialGradient(fx, y, 0, fx, y + L * 0.4, L);
        gr.addColorStop(0, 'rgba(255,255,230,0.95)'); gr.addColorStop(0.35, feet.col); gr.addColorStop(1, 'rgba(0,0,0,0)');
        g.fillStyle = gr; g.beginPath(); g.ellipse(fx, y + L * 0.4, r * 0.35, L, 0, 0, 7); g.fill();
      }
      g.restore();
    }

    X.draw = function (dt) {
      X.t += dt;
      const G = XR.game, w = innerWidth, h = innerHeight, U = Math.min(w, h);
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
      g.clearRect(0, 0, w, h);
      if (W) { bands.update(G); signs.update(G); }
      drawFeet(G, w, h);
      for (const p of parts) { g.save(); p(w, h, G, U); g.restore(); }
      if (popOn && G && G.state === 'playing') {
        if (X.t > popAt) {
          if (popAt) POP.push({ t0: X.t, dur: rr(1.1, 2.6), y: rr(0.22, 0.66), size: rr(0.2, 0.36), left: Math.random() < 0.7, x: rr(0.12, 0.3),
            kind: charKinds[Math.floor(Math.random() * charKinds.length)], text: SLOGANS[Math.floor(Math.random() * SLOGANS.length)],
            col: hsl(Math.random(), 0.6, 0.6).getHex() });
          popAt = nextPop();
        }
        for (let i = POP.length - 1; i >= 0; i--) { if (X.t - POP[i].t0 > POP[i].dur) POP.splice(i, 1); else drawPop(POP[i], w, h, U); }
      }
    };

    // ---- 3-D: goal lines across the road, signs at the roadside, snow on the barriers
    const none = { update() {} };
    let bands = none, signs = none;
    X.has = {};
    if (chance(0.45)) {
      X.has.snowCaps = true;
      const capM = new THREE.MeshStandardMaterial({ color: 0xf2f6fb, roughness: 1 });
      const b0 = md.barrier;
      md.barrier = (len) => {
        const o = b0(len);
        if (!o.userData.fence && chance(0.9)) {
          const sy = o.scale.y; o.scale.y = 1; o.updateMatrixWorld(true);
          const bb = new THREE.Box3().setFromObject(o), sz = bb.getSize(new THREE.Vector3());
          o.scale.y = sy;
          const hh = rr(0.06, 0.2), cap = new THREE.Mesh(G.box, capM);
          cap.scale.set(sz.x * rr(0.96, 1.04), hh, Math.max(0.15, sz.z * rr(0.9, 1.3)));
          cap.position.set((bb.min.x + bb.max.x) / 2, bb.max.y + hh * 0.25, (bb.min.z + bb.max.z) / 2);
          cap.castShadow = true;
          o.add(cap);
        }
        return o;
      };
    }
    function makeBands() {
      const hue = chance(0.65) ? 0.36 : rnd(), add = chance(0.5), op = rr(0.7, 1), gap = [rr(40, 120), rr(150, 400)];
      const depth = rr(1.2, 3.5), chev = chance(0.6), num = chance(0.75);
      const list = [];
      for (let i = 0; i < 3; i++) {
        const c = document.createElement('canvas'); c.width = 512; c.height = 64;
        const tx = new THREE.CanvasTexture(c); tx.colorSpace = THREE.SRGBColorSpace;
        const m = new THREE.MeshBasicMaterial({ map: tx, transparent: true, depthWrite: false, toneMapped: false, opacity: op,
          blending: add ? THREE.AdditiveBlending : THREE.NormalBlending });
        const o = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), m);
        o.rotation.x = -Math.PI / 2; o.position.y = 0.035; o.renderOrder = 1;
        W.world.add(o);
        list.push({ o, c, tx, d: -1e9 });
      }
      const paint = (b) => {
        const x = b.c.getContext('2d'), col = hsl(hue, 0.9, 0.55);
        x.clearRect(0, 0, 512, 64);
        const gr = x.createLinearGradient(0, 0, 0, 64);
        gr.addColorStop(0, 'rgba(0,0,0,0)'); gr.addColorStop(0.5, css(col)); gr.addColorStop(1, 'rgba(0,0,0,0)');
        x.fillStyle = gr; x.fillRect(0, 0, 512, 64);
        x.fillStyle = css(col.clone().offsetHSL(0, 0, 0.3)); x.fillRect(0, 28, 512, 8);
        if (chev) { x.fillStyle = css(col.clone().offsetHSL(0, 0, 0.2)); for (let i = 0; i < 6; i++) for (const sg of [-1, 1]) { const cx = 256 + sg * (120 + i * 22); x.beginPath(); x.moveTo(cx, 16); x.lineTo(cx + sg * 10, 32); x.lineTo(cx, 48); x.lineTo(cx - sg * 6, 48); x.lineTo(cx + sg * 4, 32); x.lineTo(cx - sg * 6, 16); x.fill(); } }
        if (num) { x.font = `${weight} 46px ${font}`; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillStyle = 'rgba(255,255,255,0.85)'; x.fillText(String(Math.round(b.d / 100) * 100), 256, 33); }
        b.tx.needsUpdate = true;
      };
      return {
        update(G) {
          if (!G) return;
          let far = G.dist;
          for (const b of list) far = Math.max(far, b.d);
          for (const b of list) {
            if (b.d < G.dist - 8 || b.d > G.dist + 900) {
              b.d = (far > G.dist + 900 ? G.dist : far) + rr(gap[0], gap[1]);
              far = b.d;
              b.o.scale.set(2 * C.RW + rr(0, 1.5), depth, 1);
              b.o.position.z = -b.d;
              paint(b);
            }
          }
        },
      };
    }
    function makeSigns() {
      const col = chance(0.6) ? '#c8202a' : css(hsl(rnd(), 0.75, 0.45)), word = pick(['2027', '2026', 'XMAS', 'NOEL', '★★', 'GO!', 'SLOW', 'JOY']);
      const c = document.createElement('canvas'); c.width = 128; c.height = 256;
      const x = c.getContext('2d');
      x.fillStyle = col; x.fillRect(0, 0, 128, 256);
      x.strokeStyle = '#ffffff'; x.lineWidth = 8; x.strokeRect(10, 10, 108, 236);
      x.save(); x.translate(64, 128); x.rotate(-Math.PI / 2); x.fillStyle = '#ffffff'; x.font = `${weight} 62px ${font}`;
      x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(word, 0, 0); x.restore();
      const tx = new THREE.CanvasTexture(c); tx.colorSpace = THREE.SRGBColorSpace;
      const m = new THREE.MeshStandardMaterial({ map: tx, roughness: 0.85 }), geo = new THREE.BoxGeometry(0.8, 1.5, 0.05);
      const gapM = [rr(5, 12), rr(14, 40)], off = [rr(0.3, 1.0), rr(1.2, 3.0)], list = [], big = rr(1.1, 1.7);
      for (let i = 0; i < 14; i++) {
        const grp = new THREE.Group();
        const a = new THREE.Mesh(geo, m); a.position.set(0, 0.7, 0.22); a.rotation.x = 0.3;
        const b = new THREE.Mesh(geo, m); b.position.set(0, 0.7, -0.22); b.rotation.x = -0.3;
        a.castShadow = b.castShadow = true;
        grp.add(a, b); grp.scale.setScalar(big); W.world.add(grp);
        list.push({ grp, d: -1e9, side: i % 2 ? 1 : -1 });
      }
      return {
        update(G) {
          if (!G) return;
          for (const sg of [-1, 1]) {
            let far = G.dist;
            for (const it of list) if (it.side === sg) far = Math.max(far, it.d);
            for (const it of list) {
              if (it.side !== sg || (it.d > G.dist - 8 && it.d < G.dist + 600)) continue;
              it.d = (far > G.dist + 600 ? G.dist - 6 : far) + rr(gapM[0], gapM[1]);
              far = it.d;
              it.grp.position.set(sg * (C.RW + rr(off[0], off[1])), 0, -it.d);
              it.grp.rotation.y = sg * rr(0.25, 0.9);
            }
          }
        },
      };
    }
    function makeThumbs() {
      const out = {}, N = 96, r = W.renderer, rt = new THREE.WebGLRenderTarget(N, N);
      const sc = new THREE.Scene();
      sc.add(new THREE.HemisphereLight(0xffffff, 0x445566, 2.4));
      const dl = new THREE.DirectionalLight(0xffffff, 2.6); dl.position.set(2, 4, 5); sc.add(dl);
      const cam = new THREE.PerspectiveCamera(30, 1, 0.05, 50);
      const px = new Uint8Array(N * N * 4), lut = new Uint8Array(256);
      for (let i = 0; i < 256; i++) lut[i] = Math.round(255 * Math.pow(i / 255, 1 / 2.2));
      const cc = new THREE.Color(); r.getClearColor(cc); const ca = r.getClearAlpha();
      for (const k of ['can', 'skate', 'magnet', 'shield']) {
        if (!md[k]) continue;
        const o = md[k]();
        o.traverse((m) => {
          if (m.isSprite || m.isPoints) m.visible = false;
          else if (m.isMesh && !Array.isArray(m.material) && m.material.transparent && (m.material.opacity < 0.7 || m.material.blending === THREE.AdditiveBlending)) m.visible = false;
        });
        sc.add(o); o.updateMatrixWorld(true);
        const bb = new THREE.Box3();
        o.traverse((m) => { if (m.isMesh && m.visible) bb.expandByObject(m); });
        const c = bb.getCenter(new THREE.Vector3()), size = bb.getSize(new THREE.Vector3()).length() || 1, a = rr(-0.6, 0.6);
        cam.position.set(c.x + size * 1.7 * Math.sin(a), c.y + size * 0.55, c.z + size * 1.7 * Math.cos(a)); cam.lookAt(c);
        r.setRenderTarget(rt); r.setClearColor(0x000000, 0); r.clear(); r.render(sc, cam);
        r.readRenderTargetPixels(rt, 0, 0, N, N, px);
        r.setRenderTarget(null);
        sc.remove(o);
        const cvs = document.createElement('canvas'); cvs.width = cvs.height = N;
        const x2 = cvs.getContext('2d'), id = x2.createImageData(N, N);
        for (let y = 0; y < N; y++) for (let i = 0; i < N * 4; i++) {
          const v = px[(N - 1 - y) * N * 4 + i];
          id.data[y * N * 4 + i] = (i & 3) === 3 ? v : lut[v];
        }
        x2.putImageData(id, 0, 0);
        out[k] = cvs;
      }
      r.setClearColor(cc, ca);
      rt.dispose();
      return out;
    }
    X.init = function (w0) {
      W = w0;
      try { thumbs = makeThumbs(); } catch (e) { console.warn('xtra thumbs', e); thumbs = {}; }
      Object.assign(X.has, { pop: popOn, hideHud, feet: !!feet, parts: parts.length, thumbs: useThumbs });
      if (chance(0.55)) { bands = makeBands(); X.has.bands = true; }
      if (chance(0.5)) { signs = makeSigns(); X.has.signs = true; }
      const fx0 = W.fx2d.update.bind(W.fx2d);
      W.fx2d.update = (dt, k) => { fx0(dt, k); X.draw(dt); };
    };
  }


  // after the scene exists (called from game.js once the world is built)
  S.afterInit = function (W) {
    if (S.xtra) S.xtra.init(W);
    const o = S.scene;
    if (!o) return;
    W.scene.background = new THREE.Color(o.bg);
    W.scene.fog.color.set(o.bg); W.scene.fog.near = o.fog[0]; W.scene.fog.far = o.fog[1];
    for (const ch of W.scene.children) if (ch.isHemisphereLight) { ch.color.set(o.sky); ch.groundColor.set(o.ground); ch.intensity = o.hemi; }
    W.sun.color.set(o.sun); W.sun.intensity = o.sunK;
    W.renderer.toneMappingExposure = o.exposure;
    if (o.lanes) {                          // other lane markings: none, two, three lanes, edge lines
      const c = T.road.image, g = c.getContext('2d'), w = c.width, h = c.height;
      if (!o.keepCenter) { g.fillStyle = '#41454d'; g.fillRect(w / 2 - 9, 0, 18, h); }
      g.fillStyle = 'rgba(236,238,240,0.9)';
      const line = (x) => { if (o.solid) g.fillRect(x - 6, 0, 12, h); else for (const y0 of [60, 572]) g.fillRect(x - 6, y0, 12, 307); };
      for (const u of o.lanes) line(w / 2 + u * (w / 2 - 70));
      if (o.edgeLines) { g.fillRect(70, 0, 8, h); g.fillRect(w - 78, 0, 8, h); }
      T.road.needsUpdate = true;
    }
    refilter(T.road, o.road); refilter(T.snow, o.snow);
    if (o.roadTint != null) W.road.material.color.set(o.roadTint);
    if (o.groundTint != null) W.ground.material.color.set(o.groundTint);
    if (o.trees === false) W.trees.visible = false;
    if (o.berms === false) W.berms.visible = false;
    if (o.decor === false) for (const d of W.decor) d.obj.visible = false;
    if (W.snow) W.snow.visible = o.snowfall;
  };
})(window.XR);
