// Test harness, loaded only when the game is opened through bot/testbench.py with ?bot=1.
// The AI gets nothing but pixels: each frame is the 3-D view plus the HUD, banners and the red
// hit flash, painted roughly as a screen capture would show them. The AI answers with mouse
// actions, which become pointer events on the game canvas (the same drag a person would do).
// Game state is read only for the score report sent to /bot/telemetry.
const P = new URLSearchParams(location.search);
// &ts=0.5: the game and the AI's clock run at half speed (the AI still gets pictures as fast as it
// can take them): a slow computer then plays like a fast one, e.g. ~20 pictures per game second
// like the Mac does with the phone, and &lag= (real ms) makes up the phone's delay
const TS = +(P.get('ts') || 1);
const gnow = () => (P.get('step') ? fakeNow : performance.now() * TS);
const LAG = +(P.get('lag') || 0);        // extra input delay in ms (to imitate iPhone Mirroring)
const AUTO = P.get('auto') !== '0';      // start the next run automatically
const FW = +(P.get('fw') || 480);        // width of the frames sent to the AI
const SHOW = P.get('show') !== '0';      // draw what the AI sees on top of the game
const FPS = +(P.get('fps') || 40);
const TICK = P.get('tick') !== '0';      // drive the game from a timer (see below)
const DATA = P.get('data') === '1';      // no AI: steer by the game's own state and save labelled pictures
const DATA_HZ = +(P.get('hz') || 3);     // pictures per second in data mode
// hazard mode (?haz=1, served by bot/hazard/collect.py): no AI. The game runs as fast as the
// machine allows on its own clock, a teacher steers from the game's state, and every 0.1 s of
// game time one picture goes out together with the answer the hazard network has to learn:
// for each column of the picture and each moment of the next 2 s, would Santa get hurt there,
// and would he pick something up there.
const HAZ = P.get('haz') === '1';
const HSTEPS = Math.max(1, +(P.get('steps') || 6));   // game ticks of 1/60 s per picture
// &step=50: the game's clock stands still while the AI thinks. Every picture is then exactly this many
// ms of game time (+- &stepj=) after the last one, and every move takes effect &lag= (+- &lagj=) ms of
// game time later, however fast or busy the computer is: results repeat, several can run at once.
const STEP = +(P.get('step') || 0), STEPJ = +(P.get('stepj') || 0), LAGJ = +(P.get('lagj') || 0);
let fakeNow = STEP ? 1000 : performance.now(), stepShoot = false, stepWait = null, stepActs = [], stepTick = null, stepHold = !!STEP;
const stepTimers = [];
if (STEP) {   // the game's own timers and chance follow the game's clock too
  const st0 = window.setTimeout.bind(window);
  window.setTimeout = (f, ms, ...a) => (ms >= 60 ? (stepTimers.push({ at: fakeNow + ms, f: () => f(...a) }), 0) : st0(f, ms, ...a));
}
let stepRnd = null, lagRnd = null;   // the clock's own numbers, and the delay's
function stepSeed(n) {
  let b = (n * 104729 + 7) >>> 0;
  stepRnd = () => { b = (Math.imul(b, 1664525) + 1013904223) >>> 0; return (b >>> 8) / 16777216; };
  let c = (n * 15485863 + 11) >>> 0;
  lagRnd = () => { c = (Math.imul(c, 1664525) + 1013904223) >>> 0; return (c >>> 8) / 16777216; };
  let a = (n * 7919 + 12345) >>> 0;
  Math.random = () => { a = (a + 0x6D2B79F5) >>> 0; let t = Math.imul(a ^ (a >>> 15), a | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const clock = () => (HAZ || STEP ? fakeNow : performance.now());

// A preview window that is not on screen may get requestAnimationFrame only a few times a
// second, which slows the whole game down. Timers keep running, so drive the frames from one.
if (TICK && !HAZ) {
  let queue = [];
  window.requestAnimationFrame = (cb) => { queue.push(cb); return queue.length; };
  const run = () => { const cbs = queue; queue = []; const now = gnow(); for (const cb of cbs) cb(now); };
  if (!STEP) setInterval(run, 1000 / 60);
  else (async () => {
    for (let k = 0; ; k++) {
      if (stepHold) { stepShoot = false; await new Promise((r) => setTimeout(r, 5)); k = -1; run(); continue; }
      const len = STEP + STEPJ * (2 * stepRnd() - 1), n = Math.max(1, Math.round(len / 12.5));
      for (let i = 0; i < n; i++) {
        fakeNow += len / n;
        while (stepActs.length && stepActs[0].at <= fakeNow) stepActs.shift().run();
        for (let j = stepTimers.length - 1; j >= 0; j--) if (stepTimers[j].at <= fakeNow) stepTimers.splice(j, 1)[0].f();
        stepShoot = i === n - 1;
        run();
      }
      if (stepWait) {
        const w = stepWait, lag = LAG + LAGJ * (2 * lagRnd() - 1), t0 = fakeNow; stepWait = null;
        const acts = await w;
        if (acts) stepActs.push({ at: Math.max(t0 + lag, stepActs.length ? stepActs[stepActs.length - 1].at : 0), run: () => apply(acts) });
      } else await new Promise((r) => setTimeout(r, 0));
      if (stepTick && k % 5 === 4) await stepTick();
    }
  })();
}

const until = (fn) => new Promise((res) => { const id = setInterval(() => { if (fn()) { clearInterval(id); res(); } }, 50); });
await fetch('/bot/reset', { method: 'POST' }).catch(() => {});   // a fresh page starts a fresh AI (memory kept)
await until(() => window.XR && XR.world && XR.world.renderer && XR.game && document.getElementById('startBtn'));
const W = XR.world, G = XR.game;
const gl = W.renderer.domElement;
const fxc = document.getElementById('fx');

// keep the game from pausing itself when the test window is not focused
for (const ev of ['blur', 'visibilitychange']) {
  window.addEventListener(ev, (e) => e.stopImmediatePropagation(), true);
  document.addEventListener(ev, (e) => e.stopImmediatePropagation(), true);
}

let flashT = -1e9;
const flashEl = document.getElementById('flash');
new MutationObserver(() => { if (flashEl.style.opacity === '1') flashT = clock(); })
  .observe(flashEl, { attributes: true, attributeFilter: ['style'] });

const cap = document.createElement('canvas');
const ctx = cap.getContext('2d', { willReadFrequently: true });
const ov = document.createElement('canvas');
ov.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:9999';
document.body.appendChild(ov);
const octx = ov.getContext('2d');

// ---------------------------------------------------------------- painting the HTML layer
const SEL = ['#energy .can', '#energy .bar', '#energy .bar i', '#energy .bar span', '#meters small', '#meters strong',
  '#goal svg', '#goal .gift', '#goal .count', '#goal .label', '#powers > *', '#gauge .tube', '#gauge .tube i',
  '#skateBtn', '#pauseBtn', '#muteBtn', '#banner .ribbon', '#banner .ribbon b', '#banner .ribbon span', '#bigText', '.float'];
const COL = /rgba?\([^)]*\)/g;
function colourOf(cs) {
  const g = cs.backgroundImage && cs.backgroundImage !== 'none' ? cs.backgroundImage.match(COL) : null;
  if (g && g.length) return g[Math.floor(g.length / 2)];
  const c = cs.backgroundColor;
  return c && c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent' ? c : null;
}
function opacityOf(el) {
  let o = 1;
  for (let e = el; e && e !== document.body; e = e.parentElement) {
    const cs = getComputedStyle(e);
    if (cs.display === 'none' || cs.visibility === 'hidden') return 0;
    o *= +cs.opacity;
  }
  return o;
}
function ownText(el) {
  let s = '';
  for (const n of el.childNodes) if (n.nodeType === 3) s += n.textContent;
  return s.trim();
}
function paintDOM(c, noFlash) {
  for (const sel of SEL) {
    for (const el of document.querySelectorAll(sel)) {
      const rects = el.getClientRects();
      if (!rects.length) continue;
      const o = opacityOf(el);
      if (o < 0.03) continue;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      c.globalAlpha = o;
      if (el.tagName === 'svg') {
        c.fillStyle = 'rgba(14,22,38,0.65)';
        c.beginPath(); c.arc(r.x + r.width / 2, r.y + r.height / 2, r.width * 0.44, 0, 7); c.fill();
        c.strokeStyle = '#3ddc84'; c.lineWidth = r.width * 0.08; c.stroke();
        continue;
      }
      const bg = colourOf(cs);
      const rad = Math.min(parseFloat(cs.borderTopLeftRadius) || 0, r.height / 2, r.width / 2);
      if (bg) {
        c.fillStyle = bg;
        c.beginPath(); c.roundRect(r.x, r.y, r.width, r.height, rad); c.fill();
      }
      const bw = parseFloat(cs.borderTopWidth) || 0;
      if (bw > 0 && cs.borderTopStyle !== 'none') {
        c.strokeStyle = cs.borderTopColor; c.lineWidth = bw;
        c.beginPath(); c.roundRect(r.x, r.y, r.width, r.height, rad); c.stroke();
      }
      const txt = ownText(el);
      if (txt) {
        c.fillStyle = cs.color;
        c.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
        c.textAlign = 'center'; c.textBaseline = 'middle';
        c.fillText(txt, r.x + r.width / 2, r.y + r.height / 2);
      }
    }
  }
  // CSS transitions stand still while the preview window is off screen, so the red flash is
  // faded by our own clock: full when the game sets it, gone 0.55 s later
  const fo = Math.max(0, 1 - (clock() - flashT) / 550);
  if (fo > 0.02 && !noFlash) {
    c.globalAlpha = fo * 0.55;
    c.fillStyle = '#ff1e2d';
    c.fillRect(0, 0, innerWidth, innerHeight);
  }
  c.globalAlpha = 1;
}

// ---------------------------------------------------------------- frames out, actions in
let busy = false, last = 0, pressed = false, mx = 0, my = 0, fw = FW, fh = 300;
let dbg = null, info = {}, sent = 0, rtt = [];
const render0 = W.renderer.render.bind(W.renderer);
let hitSeen = G.lastHitT;
W.renderer.render = function (scene, camera) {
  if (HAZ) {
    // between pictures nothing needs drawing: that is most of the speed-up
    if (!hazShoot || scene !== W.scene) return;
    render0(scene, camera);
    hazCapture(camera);
    return;
  }
  if (STEP && !stepShoot) return;
  render0(scene, camera);
  const now = gnow();
  if (G.lastHitT !== hitSeen) {
    hitSeen = G.lastHitT;
    if (G.state === 'playing' || G.state === 'dying') {
      // report what was hit (for the test log only; the AI never sees this)
      let best = null;
      for (const o of XR.ent.obstacles) {
        const dd = Math.abs(o.d - G.dist);
        if (dd > 3) continue;
        const score = (o.hit || o.burned ? 0 : 10) + Math.max(0, Math.abs(o.x - G.px) - o.hw) + dd * 0.2;
        if (!best || score < best.score) best = { score, o };
      }
      if (best) {
        const o = best.o;
        fetch('/bot/hit', { method: 'POST', body: JSON.stringify({ now: now / 1000, kind: o.kind, x: o.x, hw: o.hw, rw: XR.C.RW, px: G.px, energy: G.energy, speed: G.speed, cans: XR.ent.pickups.filter((p) => p.alive && p.type === 'can' && Math.abs(p.d - G.dist) < 45).map((p) => [p.d - G.dist, p.x]), took: G.acct ? G.acct.took.slice(-4).map((c) => [c[0] - G.dist, c[2]]) : [], sh: XR.lastShield ? [XR.playT - XR.lastShield[0], XR.lastShield[1], XR.lastShield[2]] : null }) }).catch(() => {});
      }
    }
  }
  if (scene !== W.scene) return;
  if (DATA) {
    if (busy || now - last < 1000 / DATA_HZ || (G.state !== 'playing' && G.state !== 'dying')) return;
    last = now;
    sample(now, scene, camera);
    return;
  }
  if (busy || (!STEP && now - last < 1000 / FPS)) return;
  last = now;
  const w = grab(now);
  if (STEP) stepWait = w;
};

// CSS transitions and animations stand still while the preview window is off screen (the HUD
// fading in would stay invisible). Move each one along by our own clock instead.
const animSeen = new WeakMap();
function advanceCSS(now) {
  for (const a of document.getAnimations()) {
    if (!animSeen.has(a)) animSeen.set(a, now);
    try { a.currentTime = now - animSeen.get(a); } catch (e) { /* some cannot be moved */ }
  }
}

function compose(vw, vh) {
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  const f = XR.skin && XR.skin.filter;
  if (f) ctx.filter = f;
  ctx.drawImage(gl, 0, 0, fw, fh);
  ctx.drawImage(fxc, 0, 0, fw, fh);
  if (f) ctx.filter = 'none';
  const xc = XR.skin && XR.skin.xtra && XR.skin.xtra.canvas;   // HUD pieces and banners of &xtra=1
  if (xc && xc.width) ctx.drawImage(xc, 0, 0, fw, fh);
  ctx.setTransform(fw / vw, 0, 0, fw / vw, 0, 0);
  paintDOM(ctx);
}

function grab(now) {
  advanceCSS(now);
  const vw = innerWidth, vh = innerHeight;
  fw = FW; fh = Math.round(FW * vh / vw);
  if (cap.width !== fw || cap.height !== fh) { cap.width = fw; cap.height = fh; }
  const tc0 = performance.now();
  compose(vw, vh);
  const tc1 = performance.now();
  const img = ctx.getImageData(0, 0, fw, fh);
  const tc2 = performance.now();
  busy = true;
  const t0 = performance.now();
  // px and the object list (the truth) only go into the bench's accuracy report, never to the AI
  const truth = [];
  for (const o of XR.ent.obstacles) {
    const z = o.d - G.dist;
    if (o.alive && z > -3 && z < 70) truth.push([o.kind, +o.x.toFixed(2), +o.hw.toFixed(2), +z.toFixed(2), o.amp || 0, o.cx == null ? o.x : o.cx]);
  }
  for (const p of XR.ent.pickups) {
    const z = p.d - G.dist;
    if (p.alive && z > -3 && z < 70) truth.push([p.type, +p.x.toFixed(2), p.r, +z.toFixed(2), 0, p.x]);
  }
  // sx: where Santa's body centre really is in this picture (for the bench's aim report only)
  const sxTrue = scr(W.camera, G.px, 0.9, 0, fw, fh)[0];
  // where ice blocks are in the picture (testbench.py ice_as_app: seen as obstacles, as in the App)
  const ice = iceBoxes(W.camera, fw, fh);
  // the hazard answer for this picture, to measure the hazard network while it plays (bench only)
  let hzHex = '';
  if (G.state === 'playing') {
    const L = hazLabels(W.camera, fw, fh);
    const bytes = new Uint8Array((HK * HJ) / 8 + 8);
    for (let i = 0; i < HK * HJ; i++) if (L.Hm[i]) bytes[i >> 3] |= 1 << (i & 7);
    let ja = HJ, jb = -1;                         // the columns on the road
    for (let j = 0; j < HJ; j++) if (Math.abs(L.X[j]) <= XR.C.PX) { ja = Math.min(ja, j); jb = Math.max(jb, j); }
    bytes[(HK * HJ) / 8] = Math.max(0, ja); bytes[(HK * HJ) / 8 + 1] = Math.max(0, jb);
    hzHex = Array.from(bytes, (v) => v.toString(16).padStart(2, '0')).join('');
  }
  // how long each part of a capture takes (read by bot/imitate/probe.py)
  const ct = (window.__capT = window.__capT || [0, 0, 0, 0]);
  ct[0]++; ct[1] += tc1 - tc0; ct[2] += tc2 - tc1; ct[3] += performance.now() - tc2;
  return fetch(`/bot/frame?w=${fw}&h=${fh}&t=${(now / 1000).toFixed(4)}&dbg=${SHOW ? 1 : 0}&px=${G.px.toFixed(3)}&sx=${sxTrue.toFixed(2)}&vx=${G.vx.toFixed(2)}`,
    { method: 'POST', body: img.data.buffer, headers: { 'X-Truth': JSON.stringify({ o: truth, sp: +G.speed.toFixed(2), sh: G.timers.shield > 0 ? 1 : 0 }), 'X-Hz': hzHex, 'X-Ice': JSON.stringify(ice) } })
    .then((r) => r.json())
    .then((res) => {
      busy = false; sent++;
      rtt.push(performance.now() - t0); if (rtt.length > 60) rtt.shift();
      const run = () => apply(res.a || []);
      if (STEP) { /* the stepper applies them */ } else if (LAG > 0) setTimeout(run, LAG); else run();
      dbg = res.d; info = res.i || {};
      return res.a || [];
    })
    .catch(() => { busy = false; });
}

function pointer(type, x, y) {
  const cx = x * innerWidth / fw, cy = y * innerHeight / fh;
  const down = type === 'pointerdown' || (type === 'pointermove' && pressed);
  gl.dispatchEvent(new PointerEvent(type, {
    clientX: cx, clientY: cy, pointerId: 7, pointerType: 'mouse', isPrimary: true, bubbles: true, cancelable: true,
    button: type === 'pointermove' ? -1 : 0, buttons: down ? 1 : 0,
  }));
}
function apply(acts) {
  for (const a of acts) {
    if (a.x != null) { mx = a.x; my = a.y; }
    if (a.type === 'down') { pressed = true; pointer('pointerdown', mx, my); }
    else if (a.type === 'move') pointer('pointermove', mx, my);
    else if (a.type === 'up') { pointer('pointerup', mx, my); pressed = false; }
  }
}

// ---------------------------------------------------------------- data mode: labelled pictures
// Each picture comes with a class map drawn from the same camera in the same frame:
// 0 background (road, snow, scenery, sky), 1 obstacle, 2 pickup, 3 the player, 255 unknown
// (glows, rings, the shield bubble and the HUD, which the network is not graded on).
const LBL = [0, 60, 120, 180, 255].map((v) => new THREE.MeshBasicMaterial({ color: new THREE.Color(v / 255, 0, 0), fog: false, toneMapped: false }));
const LBL_SPRITE = new THREE.SpriteMaterial({ map: XR.tex.glow, color: new THREE.Color(1, 0, 0), fog: false, toneMapped: false,
  alphaTest: 0.3, transparent: false, depthWrite: false });
const flameGeo = new THREE.SphereGeometry(1, 10, 8);
const flames = [];
let lblRT = null, lblPix = null, hudC = null, hudX = null;
function labelPass(scene, camera, w, h) {
  const r = W.renderer, E = XR.ent;
  if (!lblRT || lblRT.width !== w || lblRT.height !== h) {
    if (lblRT) lblRT.dispose();
    lblRT = new THREE.WebGLRenderTarget(w, h, { samples: 0, depthBuffer: true });
    lblPix = new Uint8Array(w * h * 4);
  }
  const saved = [], orig = new Map();
  scene.traverse((o) => {
    if (!(o.isPoints || o.isLine || o.isSprite || o.isMesh)) return;
    saved.push([o, o.material, o.visible, o.renderOrder]); orig.set(o, o.material);
    if (o.isMesh) o.material = LBL[0]; else o.visible = false;
  });
  const see = (m) => !Array.isArray(m) && m && m.transparent && (m.opacity < 0.7 || m.blending === THREE.AdditiveBlending);   // rings, bubbles: unknown
  const tag = (root, k) => root.traverse((o) => {
    if (o.isSprite) { o.material = LBL_SPRITE; o.visible = true; o.renderOrder = -1; }
    else if (o.isMesh) o.material = see(orig.get(o)) ? LBL[4] : LBL[k];
  });
  for (const ob of E.obstacles) {
    if (!ob.alive) continue;
    tag(ob.obj, 1);
    if (ob.kind === 'saw') ob.obj.children.forEach((c) => { if (c !== ob.obj.userData.cart && c.isMesh) c.material = LBL[0]; });  // groove and rails are road
  }
  for (const p of E.pickups) if (p.alive) tag(p.obj, 2);
  if (W.santa) tag(W.santa, 3);
  // flames are particles: label the jets as a chain of balls along their real path
  let nf = 0;
  for (const ob of E.obstacles) {
    if (!ob.alive || ob.kind !== 'flamer' || (ob.START && ob.t0 === undefined)) continue;
    const ahead = ob.d - G.dist;
    if (ahead < -6 || ahead > 70) continue;
    const R1 = 0.7 + ob.L;
    for (const sg of [-1, 1]) for (let k = 0; k <= 8; k++) {
      const rr = 0.9 + ((R1 - 0.9) * k) / 8, a = ob.ang - (ob.omega * (rr - 0.7)) / 10.5;
      let m = flames[nf];
      if (!m) { m = flames[nf] = new THREE.Mesh(flameGeo, LBL[1]); W.world.add(m); }
      m.visible = true; m.material = LBL[1];
      m.position.set(ob.x + sg * rr * Math.cos(a), 1.25 + 0.25 * k / 8, -(ob.d + sg * rr * Math.sin(a)));
      const rad = 0.18 + 0.62 * k / 8; m.scale.set(rad, rad, rad);
      nf++;
    }
  }
  const bg = scene.background, fog = scene.fog, auto = r.shadowMap.autoUpdate, tm = r.toneMapping;
  scene.background = new THREE.Color(0, 0, 0); scene.fog = null; r.shadowMap.autoUpdate = false;
  r.setRenderTarget(lblRT);
  r.clear();
  render0(scene, camera);
  r.readRenderTargetPixels(lblRT, 0, 0, w, h, lblPix);
  r.setRenderTarget(null);
  scene.background = bg; scene.fog = fog; r.shadowMap.autoUpdate = auto; r.toneMapping = tm;
  for (let i = saved.length - 1; i >= 0; i--) { const [o, m, v, ro] = saved[i]; o.material = m; o.visible = v; o.renderOrder = ro; }
  for (let i = 0; i < flames.length; i++) flames[i].visible = false;
  // RGBA, bottom row first -> one class byte per pixel, top row first
  const out = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) {
    const src = (h - 1 - y) * w * 4, dst = y * w;
    for (let x = 0; x < w; x++) {
      const v = lblPix[src + x * 4];
      out[dst + x] = v < 30 ? 0 : v < 90 ? 1 : v < 150 ? 2 : v < 210 ? 3 : 255;
    }
  }
  // the HUD, banners and texts sit on top of the 3-D view: where they are painted, the picture
  // shows them, and they are background for the network (whatever they look like)
  const sx = w / innerWidth;
  if (!hudC) { hudC = document.createElement('canvas'); hudX = hudC.getContext('2d', { willReadFrequently: true }); }
  if (hudC.width !== w || hudC.height !== h) { hudC.width = w; hudC.height = h; }
  hudX.setTransform(1, 0, 0, 1, 0, 0); hudX.clearRect(0, 0, w, h);
  hudX.setTransform(sx, 0, 0, sx, 0, 0);
  paintDOM(hudX, true);
  const xc = XR.skin && XR.skin.xtra && XR.skin.xtra.canvas;
  if (xc && xc.width) { hudX.setTransform(1, 0, 0, 1, 0, 0); hudX.drawImage(xc, 0, 0, w, h); }
  const hud = hudX.getImageData(0, 0, w, h).data;
  for (let i = 0, n = w * h; i < n; i++) if (hud[i * 4 + 3] > 40) out[i] = 0;
  return out;
}
let nSamples = 0;
function sample(now, scene, camera) {
  advanceCSS(now);
  const vw = innerWidth, vh = innerHeight;
  fw = Math.max(64, Math.round(Math.sqrt(72000 * vw / vh))); fh = Math.round(fw * vh / vw);
  if (cap.width !== fw || cap.height !== fh) { cap.width = fw; cap.height = fh; }
  const lab = labelPass(scene, camera, fw, fh);
  compose(vw, vh);
  const img = ctx.getImageData(0, 0, fw, fh);
  const body = new Uint8Array(fw * fh * 5);
  body.set(img.data, 0); body.set(lab, fw * fh * 4);
  busy = true;
  const sk = XR.skin ? `${XR.skin.name}-${XR.skin.seed}` : 'orig';
  fetch(`/bot/sample?w=${fw}&h=${fh}&skin=${sk}&st=${G.state}&sh=${G.timers.shield > 0 ? 1 : 0}`, { method: 'POST', body })
    .then(() => { busy = false; nSamples++; }).catch(() => { busy = false; });
}

// steering in data mode: dodge most obstacles (seen from the game's own state), drift about,
// pick up things now and then; drags the pointer the way a player would
let apDown = false, apMX = 0, apPref = 0, apNext = 0, apLast = performance.now();
const apSkip = new WeakMap();
const _va = new THREE.Vector3(), _vb = new THREE.Vector3();
function ptr(type, x, y) {
  gl.dispatchEvent(new PointerEvent(type, { clientX: x, clientY: y, pointerId: 9, pointerType: 'mouse', isPrimary: true,
    bubbles: true, cancelable: true, button: type === 'pointermove' ? -1 : 0, buttons: type === 'pointerup' ? 0 : 1 }));
}
function autopilot() {
  const now = performance.now(), dt = Math.min(0.05, (now - apLast) / 1000); apLast = now;
  const C = XR.C, E = XR.ent;
  if (G.state !== 'playing') { if (apDown) { ptr('pointerup', apMX, innerHeight * 0.75); apDown = false; } return; }
  if (!apDown) { apMX = innerWidth / 2; ptr('pointerdown', apMX, innerHeight * 0.75); apDown = true; }
  if (now > apNext) { apPref = (Math.random() * 2 - 1) * C.PX; apNext = now + 600 + Math.random() * 2200; }
  const blocks = [], PH = 0.85;
  for (const o of E.obstacles) {
    const z = o.d - G.dist;
    if (!o.alive || z < -0.6 || z > 16) continue;
    if (!apSkip.has(o)) apSkip.set(o, Math.random() < 0.12);   // now and then miss one, so hits happen too
    if (apSkip.get(o)) continue;
    let a = o.x - o.hw, b = o.x + o.hw;
    if (o.kind === 'saw') { a = o.cx - o.amp - o.hw; b = o.cx + o.amp + o.hw; }
    if (o.kind === 'flamer') { a = o.x - o.L - 1; b = o.x + o.L + 1; }
    blocks.push([a - PH, b + PH]);
  }
  const cands = [apPref, G.px];
  for (const [a, b] of blocks) cands.push(a - 0.05, b + 0.05);
  for (const p of E.pickups) { const z = p.d - G.dist; if (p.alive && z > 1 && z < 18) cands.push(p.x); }
  let best = G.px, bc = 1e9;
  for (let x of cands) {
    x = Math.max(-C.PX, Math.min(C.PX, x));
    let c = Math.abs(x - apPref) * 0.3 + Math.abs(x - G.px);
    for (const [a, b] of blocks) if (x > a && x < b) c += 100;
    if (c < bc) { bc = c; best = x; }
  }
  const dx = Math.max(-14 * dt, Math.min(14 * dt, best - G.px));
  _va.set(-1, 1, 0).project(W.camera); _vb.set(1, 1, 0).project(W.camera);
  apMX += dx * Math.max(1, ((_vb.x - _va.x) / 4) * innerWidth);
  ptr('pointermove', apMX, innerHeight * 0.75);
}
// more pickups than the game itself spawns, singly and in files, so the network sees plenty
let extraNext = 0;
function extraPickups() {
  const now = performance.now();
  if (G.state !== 'playing' || now < extraNext) return;
  extraNext = now + 1000 + Math.random() * 1800;
  const types = ['can', 'skate', 'magnet', 'shield'].filter((k) => XR.models[k]);
  const type = types[Math.floor(Math.random() * types.length)];
  const n = Math.random() < 0.5 ? 1 : 2 + Math.floor(Math.random() * 5);
  const lim = XR.C.RW - 1.2, x0 = (Math.random() * 2 - 1) * lim, dx = (Math.random() - 0.5) * 1.6;
  const d0 = G.dist + 52 + Math.random() * 14;
  for (let i = 0; i < n; i++) XR.ent.addPickup(type, Math.max(-lim, Math.min(lim, x0 + dx * i)), d0 + i * 3.6);
}
if (DATA) setInterval(() => { autopilot(); extraPickups(); }, 1000 / 60);

// ---------------------------------------------------------------- hazard mode
// The answer grid: HK moments (0.1 s apart, up to 2 s ahead) x HJ columns of the picture. A
// column means "Santa's body centre at this x of the picture", at his own depth (the camera
// does not move, so that x maps to the same road position all the time).
const HK = 20, HJ = 64, HDT = 0.1, FLAME_V = 10.5;
let hazShoot = false, hazSeq = 0, hazIdx = 0, hazEnd = 0, hazRunOn = false;
const hazPending = [];
const hazBlind = new WeakMap();           // obstacles the teacher pretends not to see (so hits happen)
let tch = null;                           // the teacher's habits for this run
let tchTarget = 0, tchNextPref = 0, tchPref = 0;
const _hp = new THREE.Vector3();
function scr(camera, x, y, z, fw_, fh_) {
  _hp.set(x, y, z).project(camera);
  return [((_hp.x + 1) / 2) * fw_, ((1 - _hp.y) / 2) * fh_];
}
function iceBoxes(camera, fw_, fh_) {
  const ice = [];
  for (const o of XR.ent.obstacles) {
    const z = o.d - G.dist;
    if (o.kind !== 'ice' || !o.alive || z < -8 || z > 90) continue;
    const w2 = o.hw / 0.85, a = scr(camera, o.x - w2, 0, -z, fw_, fh_), b = scr(camera, o.x + w2, 0, -z, fw_, fh_), c = scr(camera, o.x, w2 * 1.3, -z, fw_, fh_), e = scr(camera, o.x, 0, -z + 1.2, fw_, fh_);
    ice.push([a[0], c[1], b[0], e[1]].map((v) => Math.round(v)));
  }
  return ice;
}
function newRun() {
  hazSeq = Math.floor(Math.random() * 2 ** 31); hazIdx = 0;
  // half the runs go far: past ~8 km the obstacles come thickest, and that is where the AI
  // still gets caught, so those stretches should not be rare in the data
  hazEnd = Math.random() < 0.5 ? 1500 + Math.random() * 9000 : 8000 + Math.random() * 10000;
  tch = { vmax: 6 + Math.random() * 9, blind: Math.random() * 0.16, wq: Math.random() * 3, wpref: Math.random() * 0.3,
    look: 0.15 + Math.random() * 0.15 };
  tchTarget = 0; tchNextPref = 0;
}
function hazLabels(camera, fw_, fh_) {
  const C = XR.C, E = XR.ent;
  const [xa0, ybody] = scr(camera, -1, 0.9, 0, fw_, fh_), [xa1] = scr(camera, 1, 0.9, 0, fw_, fh_);
  const a = (xa1 - xa0) / 2, b = (xa1 + xa0) / 2;          // picture x = a * road x + b
  const [sx, yfeet] = scr(camera, G.px, 0, 0, fw_, fh_);
  const [sxb] = scr(camera, G.px, 0.9, 0, fw_, fh_);
  const X = new Float32Array(HJ);
  for (let j = 0; j < HJ; j++) X[j] = (((j + 0.5) * fw_) / HJ - b) / a;
  // how far Santa will have run after k steps (skating changes the speed)
  const sAt = new Float32Array(HK + 1);
  let v = G.speed, s = 0, rushT = G.timers.rush;
  for (let k = 1; k <= HK; k++) {
    for (let i = 0; i < 4; i++) {
      const h = HDT / 4, tgt = C.SPEED * (rushT > 0 ? C.RUSH_MUL : 1);
      v += (tgt - v) * (1 - Math.exp(-(rushT > 0 ? 3 : 2) * h));
      s += v * h; rushT = Math.max(0, rushT - h);
    }
    sAt[k] = s;
  }
  const Hm = new Uint8Array(HK * HJ), Ht = new Uint8Array(HK * HJ), Qm = new Uint8Array(HK * HJ);
  const mark = (arr, k, x0, x1) => {
    const ja = Math.max(0, Math.ceil(((a * x0 + b) * HJ) / fw_ - 0.5));
    const jb = Math.min(HJ - 1, Math.floor(((a * x1 + b) * HJ) / fw_ - 0.5));
    for (let j = ja; j <= jb; j++) arr[(k - 1) * HJ + j] = 1;
  };
  for (let k = 1; k <= HK; k++) {
    const half = (sAt[k] - sAt[k - 1]) / 2;
    const z0 = G.dist + sAt[k] - half - C.PD, z1 = G.dist + sAt[k] + half + C.PD;
    const tau = k * HDT;
    for (const o of E.obstacles) {
      if (!o.alive || o.hit) continue;
      if (o.d > z1 + 6 || o.d < z0 - 6) continue;
      let blind = hazBlind.get(o);
      if (blind === undefined) { blind = !!tch && Math.random() < tch.blind; hazBlind.set(o, blind); }
      const both = (x0, x1) => { mark(Hm, k, x0, x1); if (!blind) mark(Ht, k, x0, x1); };
      const body = !(o.d + o.hd < z0 || o.d - o.hd > z1);
      if (o.kind === 'saw') {
        if (!body) continue;
        let lo = 1e9, hi = -1e9;
        for (const dt_ of [-0.05, 0, 0.05]) {
          const x = o.cx + o.at(G.time + tau + dt_);
          lo = Math.min(lo, x); hi = Math.max(hi, x);
        }
        both(lo - o.hw - C.PH, hi + o.hw + C.PH);
      } else if (o.kind === 'flamer') {
        if (body) both(o.x - o.hw - C.PH, o.x + o.hw + C.PH);
        const R1 = 0.7 + o.L, th = 0.3;
        for (const dt_ of [-0.05, 0, 0.05]) {
          const ang = o.angAt(tau + dt_);
          for (const sg of [-1, 1]) for (let p = 0; p <= 8; p++) {
            const r = 0.9 + ((R1 - 0.9) * p) / 8, aa = ang - (o.omega * (r - 0.7)) / FLAME_V;
            const fx = o.x + sg * r * Math.cos(aa), fd = o.d + sg * r * Math.sin(aa);
            if (fd > z0 - th && fd < z1 + th) both(fx - th - C.PH, fx + th + C.PH);
          }
        }
      } else if (body) both(o.x - o.hw - C.PH, o.x + o.hw + C.PH);
    }
    for (const p of E.pickups) {
      if (!p.alive || p.d + p.r < z0 || p.d - p.r > z1) continue;
      mark(Qm, k, p.x - p.r - C.PH, p.x + p.r + C.PH);
    }
  }
  // Santa cannot get past PX: those columns are as good as a wall
  for (let j = 0; j < HJ; j++) {
    if (Math.abs(X[j]) <= C.PX + 0.15) continue;
    for (let k = 0; k < HK; k++) { Hm[k * HJ + j] = 1; Ht[k * HJ + j] = 1; }
  }
  return { Hm, Ht, Qm, X, a, b, meta: { px: +G.px.toFixed(3), sx: +sxb.toFixed(2), sxf: +sx.toFixed(2), yb: +ybody.toFixed(2),
    yf: +yfeet.toFixed(2), a: +a.toFixed(4), b: +b.toFixed(3), v: +G.speed.toFixed(2), d: Math.round(G.dist), t: +G.time.toFixed(3),
    en: Math.round(G.energy), rush: G.timers.rush > 0 ? 1 : 0, sh: G.timers.shield > 0 ? 1 : 0, mg: G.timers.magnet > 0 ? 1 : 0,
    pw: XR.C.PX, rw: XR.C.RW, skin: XR.skin ? `${XR.skin.name}-${XR.skin.seed}` : 'orig',
    // for checking the answers against the picture: camera matrix and how far ahead each step is
    pv: Array.from(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).elements, (e) => +e.toFixed(5)),
    sk: Array.from(sAt.slice(1), (e) => +e.toFixed(2)) } };
}
// the teacher: plans over the same grid (minus the obstacles it "missed"), likes batteries as
// much as this run's habit says, wanders towards a preferred side now and then
function teacherPlan(L) {
  const C = XR.C;
  const mpb = Math.abs(L.X[1] - L.X[0]);                       // metres per column
  const m = Math.max(1, Math.round((tch.vmax * HDT) / mpb));
  if (G.time > tchNextPref) { tchPref = (Math.random() * 2 - 1) * C.PX; tchNextPref = G.time + 0.6 + Math.random() * 2.5; }
  const cost = new Float32Array(HK * HJ);
  for (let k = 0; k < HK; k++) for (let j = 0; j < HJ; j++) {
    const i = k * HJ + j;
    cost[i] = 60 * L.Ht[i] - tch.wq * L.Qm[i] + tch.wpref * Math.abs(L.X[j] - tchPref) / C.PX;
  }
  const lam = 0.04;
  let V = new Float32Array(HJ);
  const pol = new Int16Array(HK * HJ);
  for (let k = HK - 1; k >= 0; k--) {
    const W2 = new Float32Array(HJ);
    for (let j = 0; j < HJ; j++) {
      let best = 1e9, bj = j;
      for (let d = -m; d <= m; d++) {
        const jj = j + d;
        if (jj < 0 || jj >= HJ) continue;
        const c = V[jj] + lam * Math.abs(d);
        if (c < best) { best = c; bj = jj; }
      }
      W2[j] = cost[k * HJ + j] + best;
      pol[k * HJ + j] = bj;
    }
    V = W2;
  }
  // start from Santa's column now; step 0 of the grid is 0.1 s ahead
  let j = Math.max(0, Math.min(HJ - 1, Math.round(((L.a * G.px + L.b) * HJ) / cap.width - 0.5)));
  let best = 1e9, bj = j;
  for (let d = -m; d <= m; d++) {
    const jj = j + d;
    if (jj < 0 || jj >= HJ) continue;
    const c = V[jj] + lam * Math.abs(d);
    if (c < best) { best = c; bj = jj; }
  }
  // V here is the value of step 0; follow the policy to the look-ahead step
  const path = [bj];
  for (let k = 0; k < HK - 1; k++) path.push(pol[k * HJ + path[path.length - 1]]);
  const ks = Math.max(0, Math.min(HK - 1, Math.round(tch.look / HDT) - 1));
  tchTarget = L.X[path[ks]];
}
function hazControl(dt) {
  const C = XR.C;
  if (G.state !== 'playing') {
    if (apDown) { ptr('pointerup', apMX, innerHeight * 0.75); apDown = false; }
    hazRunOn = false;
    return;
  }
  if (!hazRunOn) { hazRunOn = true; newRun(); }
  if (!apDown) { apMX = innerWidth / 2; ptr('pointerdown', apMX, innerHeight * 0.75); apDown = true; }
  if (G.energy < 6) G.energy = 15 + Math.random() * 35;     // no running out: the pictures are what matters
  if (G.dist > hazEnd) { G.energy = 0; return; }             // ends the run; the next one starts from 0 m
  const dx = Math.max(-tch.vmax * dt, Math.min(tch.vmax * dt, tchTarget - G.px));
  _va.set(-1, 1, 0).project(W.camera); _vb.set(1, 1, 0).project(W.camera);
  apMX += dx * Math.max(1, ((_vb.x - _va.x) / 4) * innerWidth);
  ptr('pointermove', apMX, innerHeight * 0.75);
}
function hazCapture(camera) {
  if (G.state !== 'playing' || !tch) return;
  advanceCSS(clock());
  const vw = innerWidth, vh = innerHeight;
  fw = Math.max(64, Math.round(Math.sqrt(72000 * vw / vh))); fh = Math.round(fw * vh / vw);
  if (cap.width !== fw || cap.height !== fh) { cap.width = fw; cap.height = fh; }
  compose(vw, vh);
  const img = ctx.getImageData(0, 0, fw, fh);
  const L = hazLabels(camera, fw, fh);
  teacherPlan(L);
  const n = fw * fh * 4, body = new Uint8Array(n + 2 * HK * HJ);
  body.set(img.data, 0); body.set(L.Hm, n); body.set(L.Qm, n + HK * HJ);
  const p = fetch(`/hz/sample?w=${fw}&h=${fh}&seq=${hazSeq}&i=${hazIdx}&k=${HK}&j=${HJ}`,
    { method: 'POST', body, headers: { 'X-Meta': JSON.stringify(L.meta), 'X-Ice': JSON.stringify(iceBoxes(camera, fw, fh)) } })
    .then((r) => r.json()).catch(() => null);
  hazPending.push(p);
  hazIdx++;
}
async function hazDrive() {
  let queue = [];
  window.requestAnimationFrame = (cb) => { queue.push(cb); return queue.length; };
  const ch = new MessageChannel();
  let wake = null;
  ch.port1.onmessage = () => { const w = wake; wake = null; if (w) w(); };
  const yieldNow = () => new Promise((r) => { wake = r; ch.port2.postMessage(0); });
  for (;;) {
    if (G.state === 'menu') document.getElementById('startBtn').click();
    else if (G.state === 'over') document.getElementById('againBtn').click();
    for (let i = 0; i < HSTEPS; i++) {
      fakeNow += 1000 / 60;
      hazShoot = i === HSTEPS - 1;
      hazControl(1 / 60);
      const cbs = queue; queue = [];
      for (const cb of cbs) { try { cb(fakeNow); } catch (e) { console.error(e); } }
    }
    hazShoot = false;
    // at most two pictures on their way to the collector at a time
    if (hazPending.length >= 2) await hazPending.shift(); else await yieldNow();
  }
}
if (HAZ) hazDrive();

// ---------------------------------------------------------------- what the AI sees
const KIND = { bad: '#ff3344', good: '#38ff7a', maybe: '#ffb020', line: '#9aa3ad' };
function draw() {
  requestAnimationFrame(draw);
  if (ov.width !== innerWidth || ov.height !== innerHeight) { ov.width = innerWidth; ov.height = innerHeight; }
  octx.clearRect(0, 0, ov.width, ov.height);
  if (!SHOW || !dbg) return;
  const s = innerWidth / fw;
  octx.lineWidth = 2;
  const poly = (pts, close) => { octx.beginPath(); pts.forEach((p, i) => (i ? octx.lineTo(p[0] * s, p[1] * s) : octx.moveTo(p[0] * s, p[1] * s))); if (close) octx.closePath(); octx.stroke(); };
  if (dbg.edges) { octx.strokeStyle = 'rgba(255,230,0,0.8)'; dbg.edges.forEach((e) => poly(e)); }
  if (dbg.santa) { const b = dbg.santa; octx.strokeStyle = '#00e5ff'; octx.strokeRect(b[0] * s, b[1] * s, (b[2] - b[0]) * s, (b[3] - b[1]) * s); }
  if (dbg.bar) { const b = dbg.bar; octx.strokeStyle = '#fff'; octx.strokeRect(b[0] * s, b[1] * s, (b[2] - b[0]) * s, (b[3] - b[1]) * s); }
  for (const bx of dbg.boxes || []) { octx.strokeStyle = KIND[bx.k] || '#fff'; poly(bx.p, true); }
  if (dbg.path) { octx.strokeStyle = '#ff40ff'; octx.lineWidth = 3; poly(dbg.path); }
  if (dbg.mouse) { octx.fillStyle = '#fff'; octx.beginPath(); octx.arc(dbg.mouse[0] * s, dbg.mouse[1] * s, 5, 0, 7); octx.fill(); }
  const avg = rtt.length ? rtt.reduce((a, b) => a + b, 0) / rtt.length : 0;
  octx.font = '600 14px system-ui'; octx.fillStyle = '#fff'; octx.strokeStyle = '#000'; octx.lineWidth = 3;
  const line = `AI ${dbg.state || info.state || '-'}  flow ${dbg.rate ?? '-'}  energy ${dbg.energy ?? '-'}  gain ${dbg.gain ?? '-'}  lag ${dbg.lat ?? '-'}s  mem ${dbg.mem ?? 0}  rtt ${avg.toFixed(0)}ms`;
  octx.strokeText(line, 12, innerHeight - 14); octx.fillText(line, 12, innerHeight - 14);
}
draw();

// ---------------------------------------------------------------- score report + auto restart
let hits = 0, lastHit = G.lastHitT, overSince = 0, games = 0;
function report() {
  if (G.lastHitT !== lastHit) { if (G.state === 'playing' || G.state === 'dying') hits++; lastHit = G.lastHitT; }
  if (!STEP && G.state === 'menu' && AUTO) document.getElementById('startBtn').click();
  if (G.state === 'playing' && G.time < 0.5) hits = 0;
  if (!STEP && G.state === 'over') {
    overSince = overSince || performance.now();
    if (AUTO && performance.now() - overSince > 2500) { overSince = 0; document.getElementById('againBtn').click(); }
  } else overSince = 0;
  return fetch('/bot/telemetry', {
    method: 'POST',
    body: JSON.stringify({ st: G.state, dist: G.dist, en: G.energy, hits, acct: G.acct || null, cans: G.cans, gifts: G.gifts, reason: G.overReason, pieces: XR.ent.spawner.names || null, built: XR.ent.spawner.built || null, course: XR.ent.spawner.plan ? XR.ent.spawner.plan.hash : null, game: games, missed: XR.missed || null }),
  }).catch(() => {});
}
if (!STEP) setInterval(report, 250);
else {
  // every game starts from the same state: a fresh AI, its own chance numbers
  const next = async () => {
    stepHold = true; stepActs.length = 0; stepWait = null; if (pressed) apply([{ type: 'up' }]);
    const nx = await fetch('/bot/reset?next=1', { method: 'POST' }).then((r) => r.json()).catch(() => ({}));
    if (nx.done) return;                 // no games left: stand still
    const first = games === 0; games = XR.gameNo = nx.game || games + 1; fakeNow = Math.ceil(fakeNow / 1000) * 1000 + 1000;
    stepSeed((+(XR.C.CSEED) || 1) * 1000 + games);
    document.getElementById(first ? 'startBtn' : 'againBtn').click();
    stepHold = false;
  };
  stepTick = async () => { await report(); if (G.state === 'over') await next(); };
  next();
}
window.__bot = { info: () => ({ dbg, info, sent, rtt: rtt.slice(-5) }) };
